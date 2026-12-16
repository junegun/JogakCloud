package main

import (
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"os"
	"path/filepath"
	"regexp"
	"strconv"
	"sync"
	"time"

	"golang.org/x/crypto/ssh"
	"golang.org/x/sys/unix"
)

var ownerPanel = regexp.MustCompile(`^http://127[.]0[.]0[.]1:([1-9][0-9]{3,4})/[a-f0-9]{64}/$`)

// Only the Android parent supplies commands and environment entries.
type shellSpec struct {
	Argv []string `json:"argv"`
	Env  []string `json:"env"`
}

type keyEndpoint struct {
	panel  string
	port   uint32
	config *ssh.ServerConfig
	argv   []string
	shells map[string]shellSpec
}

// Android synchronizes starts and places this host identity outside the workspace.
// A partial file is never accepted and failed reads never rotate existing keys.
func hostIdentity(name string) (ed25519.PrivateKey, error) {
	if !filepath.IsAbs(name) {
		return nil, os.ErrInvalid
	}
	seed := make([]byte, ed25519.SeedSize)
	defer clear(seed)
	in, err := os.OpenFile(name, os.O_RDONLY|unix.O_NOFOLLOW|unix.O_NONBLOCK, 0)
	if err == nil {
		defer in.Close()
		info, err := in.Stat()
		if err != nil {
			return nil, err
		}
		if !ordinary(info) || info.Mode().Perm() != 0600 || info.Size() != int64(len(seed)) {
			return nil, os.ErrInvalid
		}
		if _, err := io.ReadFull(in, seed); err != nil {
			return nil, err
		}
		return ed25519.NewKeyFromSeed(seed), nil
	}
	if !errors.Is(err, os.ErrNotExist) {
		return nil, err
	}
	if _, err = rand.Read(seed); err != nil {
		return nil, err
	}
	tmp, err := os.CreateTemp(filepath.Dir(name), ".host-")
	if err != nil {
		return nil, err
	}
	defer os.Remove(tmp.Name())
	defer tmp.Close()
	if _, err = tmp.Write(seed); err != nil {
		return nil, err
	}
	if err = tmp.Sync(); err != nil {
		return nil, err
	}
	if err = tmp.Close(); err != nil {
		return nil, err
	}
	if err = os.Rename(tmp.Name(), name); err != nil {
		return nil, err
	}
	return ed25519.NewKeyFromSeed(seed), nil
}

func serveKeys(ctx context.Context, hostFile, encoded, panel string, argv []string) error {
	match := ownerPanel.FindStringSubmatch(panel)
	if match == nil {
		return os.ErrInvalid
	}
	port, err := strconv.ParseUint(match[1], 10, 16)
	if err != nil || port < 1024 {
		return os.ErrInvalid
	}
	owner, err := base64.RawURLEncoding.Strict().DecodeString(encoded)
	if err != nil || len(encoded) != 68 {
		return os.ErrInvalid
	}
	private, err := hostIdentity(hostFile)
	if err != nil {
		return err
	}
	var shells map[string]shellSpec
	if raw := os.Getenv("JOGAK_KEY_SHELLS"); raw != "" {
		if os.Unsetenv("JOGAK_KEY_SHELLS") != nil || json.Unmarshal([]byte(raw), &shells) != nil {
			return os.ErrInvalid
		}
		for name, command := range shells {
			if (name != "jogak-ubuntu" && name != "jogak-debian" && name != "jogak-alpine") ||
				len(command.Argv) == 0 || !filepath.IsAbs(command.Argv[0]) || len(command.Env) == 0 {
				return os.ErrInvalid
			}
		}
	}
	cfg, host, err := serverConfig(owner, private, shells)
	if err != nil {
		return err
	}
	k := &keyEndpoint{panel: panel, port: uint32(port), config: cfg, argv: argv, shells: shells}
	l, err := net.ListenTCP("tcp4", &net.TCPAddr{IP: net.IPv4(127, 0, 0, 1)})
	if err != nil {
		return err
	}
	defer l.Close()
	ctx, cancel := context.WithCancel(ctx)
	var workers sync.WaitGroup
	defer workers.Wait()
	defer cancel()
	stop := context.AfterFunc(ctx, func() { l.Close() })
	defer stop()
	if _, err = fmt.Printf("%d.%s\n", l.Addr().(*net.TCPAddr).Port, base64.StdEncoding.EncodeToString(host.Marshal())); err != nil {
		return err
	}
	clients := make(chan struct{}, 8)
	for {
		sock, err := l.AcceptTCP()
		if err != nil {
			if ctx.Err() != nil {
				return nil
			}
			return err
		}
		select {
		case clients <- struct{}{}:
			workers.Add(1)
			go func() {
				defer workers.Done()
				defer func() { <-clients }()
				k.handle(ctx, sock)
			}()
		default:
			sock.Close()
		}
	}
}

func (k *keyEndpoint) handle(ctx context.Context, conn net.Conn) {
	defer conn.Close()
	stop := context.AfterFunc(ctx, func() { conn.Close() })
	defer stop()
	conn.SetDeadline(time.Now().Add(15 * time.Second))
	server, chans, reqs, err := ssh.NewServerConn(conn, k.config)
	if err != nil {
		return
	}
	defer server.Close()
	conn.SetDeadline(time.Time{})
	go ssh.DiscardRequests(reqs)
	sessions := make(chan struct{}, 4)
	tunnels := make(chan struct{}, 12)
	var jobs sync.WaitGroup
	defer jobs.Wait()
	for c := range chans {
		var group chan struct{}
		switch c.ChannelType() {
		case "session":
			group = sessions
		case "direct-tcpip":
			if k.panelRequest(c.ExtraData()) {
				group = tunnels
			}
		}
		if group == nil {
			c.Reject(ssh.Prohibited, "not allowed")
			continue
		}
		select {
		case group <- struct{}{}:
			jobs.Add(1)
			go func() {
				defer jobs.Done()
				defer func() { <-group }()
				if group == tunnels {
					k.forward(ctx, c)
					return
				}
				ch, r, err := c.Accept()
				if err != nil {
					return
				}
				defer ch.Close()
				// An exec request appends its arguments. Never mutate the argv
				// backing array shared by concurrent sessions.
				spec, ok := k.shells[server.User()]
				if !ok {
					spec.Argv = k.argv
				}
				spec.Argv = append([]string(nil), spec.Argv...)
				session(conn, ch, r, spec, k)
				ch.CloseWrite()
			}()
		default:
			c.Reject(ssh.ResourceShortage, "busy")
		}
	}
}

type directTCP struct {
	Host       string
	Port       uint32
	Origin     string
	OriginPort uint32
}

func (k *keyEndpoint) panelRequest(data []byte) bool {
	var request directTCP
	return ssh.Unmarshal(data, &request) == nil && request.Host == "127.0.0.1" && request.Port == k.port
}

// Never dial the client's supplied address. Only the owner listener advertised
// by the Android service can be reached, including by multiplexed SSH clients.
func (k *keyEndpoint) forward(ctx context.Context, c ssh.NewChannel) {
	sock, err := net.DialTimeout("tcp4", fmt.Sprintf("127.0.0.1:%d", k.port), 3*time.Second)
	if err != nil {
		c.Reject(ssh.ConnectionFailed, "panel unavailable")
		return
	}
	defer sock.Close()
	stop := context.AfterFunc(ctx, func() { sock.Close() })
	defer stop()
	ch, requests, err := c.Accept()
	if err != nil {
		return
	}
	defer ch.Close()
	go ssh.DiscardRequests(requests)
	sock.SetDeadline(time.Now().Add(45 * time.Second))
	go func() {
		io.Copy(sock, ch)
		sock.(*net.TCPConn).CloseWrite()
	}()
	io.Copy(ch, sock)
	ch.CloseWrite()
}
