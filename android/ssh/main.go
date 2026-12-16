// JogakCloud's USB and keyed loopback SSH endpoints. The Android parent supplies
// one public key and the trusted shell argv. USB keeps a one-shot host key.
package main

import (
	"bytes"
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"encoding/base64"
	"errors"
	"fmt"
	"io"
	"net"
	"os"
	"os/exec"
	"os/signal"
	"regexp"
	"syscall"
	"time"

	"github.com/creack/pty"
	"golang.org/x/crypto/ssh"
)

func main() {
	if len(os.Args) < 3 {
		os.Exit(1)
	}
	ctx, cancel := signal.NotifyContext(context.Background(), syscall.SIGTERM, syscall.SIGINT)
	defer cancel()
	if os.Args[1] == "--pty" {
		os.Exit(webTerminal(ctx, os.Args[2:]))
	}
	if os.Args[1] == "--key-server" {
		address := os.Getenv("JOGAK_PANEL_URL")
		if err := os.Unsetenv("JOGAK_PANEL_URL"); err != nil || len(os.Args) < 5 {
			os.Exit(1)
		}
		go func() { io.Copy(io.Discard, os.Stdin); cancel() }()
		if err := serveKeys(ctx, os.Args[2], os.Args[3], address, os.Args[4:]); err != nil {
			os.Exit(1)
		}
		return
	}
	owner, err := base64.RawURLEncoding.DecodeString(os.Args[1])
	if err != nil {
		os.Exit(1)
	}
	// Java keeps this pipe open until app shutdown, including during a live session.
	go func() { io.Copy(io.Discard, os.Stdin); cancel() }()
	if serve(ctx, owner, os.Args[2:]) != nil {
		os.Exit(1)
	}
}

func serverConfig(owner []byte, private ed25519.PrivateKey, shells map[string]shellSpec) (*ssh.ServerConfig, ssh.PublicKey, error) {
	key, err := ssh.ParsePublicKey(owner)
	denied := errors.New("invalid owner key")
	if err != nil || key.Type() != ssh.KeyAlgoED25519 {
		return nil, nil, denied
	}
	if private == nil {
		_, private, err = ed25519.GenerateKey(rand.Reader)
		if err != nil {
			return nil, nil, err
		}
	}
	signer, err := ssh.NewSignerFromKey(private)
	if err != nil {
		return nil, nil, err
	}
	config := &ssh.ServerConfig{
		MaxAuthTries:            2,
		PublicKeyAuthAlgorithms: []string{ssh.KeyAlgoED25519},
		PublicKeyCallback: func(c ssh.ConnMetadata, proposed ssh.PublicKey) (*ssh.Permissions, error) {
			if (c.User() != "jogak" && len(shells[c.User()].Argv) == 0) || proposed.Type() != ssh.KeyAlgoED25519 || !bytes.Equal(owner, proposed.Marshal()) {
				return nil, denied
			}
			return nil, nil
		},
	}
	config.AddHostKey(signer)
	return config, signer.PublicKey(), nil
}

func serve(ctx context.Context, owner []byte, argv []string) error {
	config, host, err := serverConfig(owner, nil, nil)
	if err != nil {
		return err
	}
	listener, err := net.ListenTCP("tcp4", &net.TCPAddr{IP: net.IPv4(127, 0, 0, 1)})
	if err != nil {
		return err
	}
	defer listener.Close()
	stop := context.AfterFunc(ctx, func() { listener.Close() })
	defer stop()
	listener.SetDeadline(time.Now().Add(30 * time.Second))
	fmt.Printf("%d.%s\n", listener.Addr().(*net.TCPAddr).Port, base64.StdEncoding.EncodeToString(host.Marshal()))
	conn, err := listener.AcceptTCP()
	if err != nil {
		return err
	}
	listener.Close()
	defer conn.Close()
	closeConn := context.AfterFunc(ctx, func() { conn.Close() })
	defer closeConn()
	// One connection, one session. No additional channel types or forwarding.
	conn.SetDeadline(time.Now().Add(15 * time.Second))
	server, channels, requests, err := ssh.NewServerConn(conn, config)
	if err != nil {
		return err
	}
	defer server.Close()
	go ssh.DiscardRequests(requests)
	incoming, ok := <-channels
	if !ok {
		return io.EOF
	}
	if incoming.ChannelType() != "session" {
		return incoming.Reject(ssh.Prohibited, "session required")
	}
	ch, reqs, err := incoming.Accept()
	if err != nil {
		return err
	}
	go func() {
		for other := range channels {
			other.Reject(ssh.Prohibited, "one session only")
		}
	}()
	err = session(conn, ch, reqs, shellSpec{Argv: argv}, nil)
	// Let the client receive exit-status, close the channel and acknowledge
	// cleanly before the one-shot server closes the transport.
	conn.SetDeadline(time.Now().Add(time.Second))
	ch.CloseWrite()
	ch.Close()
	server.Wait()
	return err
}

var termName = regexp.MustCompile("^[a-zA-Z0-9_.+-]{1,64}$")

type geometry struct{ Cols, Rows, Width, Height uint32 }

func size(g geometry) *pty.Winsize {
	return &pty.Winsize{Rows: uint16(min(max(1, g.Rows), 4096)), Cols: uint16(min(max(1, g.Cols), 4096))}
}

func session(conn net.Conn, ch ssh.Channel, reqs <-chan *ssh.Request, spec shellSpec, keys *keyEndpoint) error {
	var dimensions *pty.Winsize
	var term string
	for req := range reqs {
		switch req.Type {
		case "pty-req":
			var r struct {
				Term                      string
				Cols, Rows, Width, Height uint32
				Modes                     string
			}
			if dimensions != nil || ssh.Unmarshal(req.Payload, &r) != nil || (r.Term != "" && !termName.MatchString(r.Term)) {
				req.Reply(false, nil)
				continue
			}
			dimensions = size(geometry{r.Cols, r.Rows, r.Width, r.Height})
			term = r.Term
			if term == "" {
				term = "xterm"
			}
			req.Reply(true, nil)
		case "subsystem":
			var r struct{ Name string }
			if keys == nil || dimensions != nil || ssh.Unmarshal(req.Payload, &r) != nil || r.Name != "sftp" {
				req.Reply(false, nil)
				return errors.New("unsupported subsystem")
			}
			if err := req.Reply(true, nil); err != nil {
				return err
			}
			go ssh.DiscardRequests(reqs)
			return files(ch)
		case "exec", "shell":
			if req.Type == "exec" {
				var r struct{ Command string }
				if ssh.Unmarshal(req.Payload, &r) != nil || len(r.Command) > 65536 {
					req.Reply(false, nil)
					return errors.New("invalid exec")
				}
				if keys != nil && r.Command == "jogak:files" {
					if dimensions != nil {
						req.Reply(false, nil)
						return errors.New("unexpected pty")
					}
					if err := req.Reply(true, nil); err != nil {
						return err
					}
					// Keep the tunnel up even if the local client uses /dev/null on stdin.
					if _, err := fmt.Fprintln(ch, keys.panel); err != nil {
						return err
					}
					ssh.DiscardRequests(reqs)
					return nil
				}
				spec.Argv = append(spec.Argv, "-c", r.Command)
			} else if len(req.Payload) != 0 {
				req.Reply(false, nil)
				return errors.New("invalid shell")
			} else if dimensions != nil {
				spec.Argv = append(spec.Argv, "-i")
			}
			if keys == nil {
				conn.SetDeadline(time.Time{})
			}
			return run(ch, req, reqs, spec, term, dimensions)
		default:
			req.Reply(false, nil)
		}
	}
	return io.EOF
}

func run(ch ssh.Channel, req *ssh.Request, reqs <-chan *ssh.Request, spec shellSpec, term string, dimensions *pty.Winsize) error {
	cmd := exec.Command(spec.Argv[0], spec.Argv[1:]...)
	cmd.Env = spec.Env
	cmd.WaitDelay = 2 * time.Second
	var terminal *os.File
	var input io.WriteCloser
	var err error
	outputDone := make(chan struct{})
	if dimensions != nil {
		cmd.Env = append(cmd.Environ(), "TERM="+term)
		terminal, err = pty.StartWithSize(cmd, dimensions)
		if err == nil {
			defer terminal.Close()
			go func() { io.Copy(ch, terminal); close(outputDone) }()
			go io.Copy(terminal, ch)
		}
	} else {
		cmd.SysProcAttr = &syscall.SysProcAttr{Setpgid: true}
		cmd.Stdout = ch
		cmd.Stderr = ch.Stderr()
		input, err = cmd.StdinPipe()
		if err == nil {
			err = cmd.Start()
		}
		if err == nil {
			go func() { io.Copy(input, ch); input.Close() }()
		}
		close(outputDone)
	}
	if err != nil {
		req.Reply(false, nil)
		return err
	}
	req.Reply(true, nil)
	done := make(chan error, 1)
	go func() { done <- cmd.Wait() }()
	for {
		select {
		case err := <-done:
			status := cmd.ProcessState.ExitCode()
			if status < 0 {
				status = 1
			}
			select {
			case <-outputDone:
			case <-time.After(2 * time.Second):
			}
			ch.SendRequest("exit-status", false, ssh.Marshal(struct{ Status uint32 }{uint32(status)}))
			return err
		case r, open := <-reqs:
			if !open {
				// Both PTY and non-PTY commands have a private process group.
				stopShell(cmd, terminal)
				<-done
				return io.EOF
			}
			if r.Type == "window-change" && terminal != nil {
				var g geometry
				if ssh.Unmarshal(r.Payload, &g) == nil {
					r.Reply(pty.Setsize(terminal, size(g)) == nil, nil)
					continue
				}
			}
			r.Reply(false, nil)
		}
	}
}
