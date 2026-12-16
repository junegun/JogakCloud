package main

import (
	"errors"
	"io"
	"os"
	"path"
	"strings"
	"syscall"
	"unicode"
	"unicode/utf8"

	"github.com/pkg/sftp"
	"golang.org/x/crypto/ssh"
	"golang.org/x/sys/unix"
)

// SFTP is a view of the same app-owned workspace as the browser. It is not
// the unrestricted process filesystem. The owner shell remains privileged.
type workspace struct{ root *os.Root }

func files(ch ssh.Channel) error {
	root, err := os.OpenRoot(".")
	if err != nil {
		return err
	}
	defer root.Close()
	ws := workspace{root: root}
	server := sftp.NewRequestServer(ch, sftp.Handlers{
		FileGet: ws, FilePut: ws, FileCmd: ws, FileList: ws,
	})
	err = server.Serve()
	if errors.Is(err, io.EOF) {
		err = nil
	}
	var status uint32
	if err != nil {
		status = 1
	}
	ch.SendRequest("exit-status", false, ssh.Marshal(struct{ Status uint32 }{status}))
	return err
}
func ordinary(info os.FileInfo) bool {
	if info == nil || !info.Mode().IsRegular() {
		return false
	}
	st, ok := info.Sys().(*syscall.Stat_t)
	return ok && st.Nlink == 1
}

func visible(name string) bool {
	if name == "" || strings.HasPrefix(name, ".") || strings.ContainsAny(name, "/\\") || !utf8.ValidString(name) {
		return false
	}
	for _, r := range name {
		if unicode.IsControl(r) || r >= 0x202a && r <= 0x202e || r >= 0x2066 && r <= 0x2069 {
			return false
		}
	}
	return true
}

// The SFTP library resolves virtual paths relative to "/". Pin the real root
// by descriptor throughout the session. Even an overlapping local shell
// rename cannot cause os.Root to follow a link out of the workspace.
func (w workspace) resolve(name string, create bool) (string, os.FileInfo, error) {
	if name == "/" {
		info, err := w.root.Lstat(".")
		return ".", info, err
	}
	if len(name) > 2049 || !strings.HasPrefix(name, "/") {
		return "", nil, os.ErrPermission
	}
	parts := strings.Split(name[1:], "/")
	if len(parts) > 32 {
		return "", nil, os.ErrPermission
	}
	relative := ""
	var info os.FileInfo
	for i, part := range parts {
		if !visible(part) {
			return "", nil, os.ErrPermission
		}
		relative = path.Join(relative, part)
		var err error
		info, err = w.root.Lstat(relative)
		if err != nil {
			if create && i == len(parts)-1 && errors.Is(err, os.ErrNotExist) {
				return relative, nil, nil
			}
			return "", nil, err
		}
		if !info.IsDir() && (i != len(parts)-1 || !ordinary(info)) {
			return "", nil, os.ErrPermission
		}
	}
	return relative, info, nil
}

func (w workspace) open(r *sftp.Request) (*os.File, error) {
	flags := r.Pflags()
	name, info, err := w.resolve(r.Filepath, flags.Creat)
	if err != nil {
		return nil, err
	}
	if info != nil && !ordinary(info) {
		return nil, os.ErrPermission
	}
	if info != nil && flags.Creat && flags.Excl {
		return nil, os.ErrExist
	}
	mode := unix.O_NONBLOCK
	if flags.Read && flags.Write {
		mode |= os.O_RDWR
	} else if flags.Write {
		mode |= os.O_WRONLY
	} else if !flags.Read || flags.Trunc || flags.Creat {
		return nil, os.ErrInvalid
	}
	// RequestServer uses positional I/O. Refuse append rather than honoring
	// positional writes that might accidentally replace existing data.
	if flags.Append {
		return nil, os.ErrInvalid
	}
	if info == nil {
		mode |= os.O_CREATE | os.O_EXCL
	}
	f, err := w.root.OpenFile(name, mode, 0600)
	if err != nil {
		return nil, err
	}
	current, err := f.Stat()
	if err != nil || !ordinary(current) || info != nil && !os.SameFile(info, current) {
		f.Close()
		return nil, os.ErrPermission
	}
	// Defer truncation until we verify that the same regular file was opened.
	if flags.Trunc {
		if err := f.Truncate(0); err != nil {
			f.Close()
			return nil, err
		}
	}
	return f, nil
}
func (w workspace) Fileread(r *sftp.Request) (io.ReaderAt, error)           { return w.open(r) }
func (w workspace) Filewrite(r *sftp.Request) (io.WriterAt, error)          { return w.open(r) }
func (w workspace) OpenFile(r *sftp.Request) (sftp.WriterAtReaderAt, error) { return w.open(r) }

func (w workspace) Filecmd(r *sftp.Request) error {
	name, info, err := w.resolve(r.Filepath, r.Method == "Mkdir")
	if err != nil {
		return err
	}
	if name == "." {
		return os.ErrPermission
	}
	switch r.Method {
	case "Mkdir":
		return w.root.Mkdir(name, 0700)
	case "Remove", "Rmdir":
		if (r.Method == "Rmdir") != info.IsDir() {
			return os.ErrInvalid
		}
		return w.root.Remove(name)
	case "Rename":
		dest, existing, err := w.resolve(r.Target, true)
		if err != nil {
			return err
		}
		if existing != nil {
			return os.ErrExist
		}
		return w.root.Rename(name, dest)
	default:
		// No ownership changes, permission changes, links, or special files.
		return os.ErrPermission
	}
}

type listing []os.FileInfo

func (l listing) ListAt(out []os.FileInfo, offset int64) (int, error) {
	if offset < 0 {
		return 0, os.ErrInvalid
	}
	if offset >= int64(len(l)) {
		return 0, io.EOF
	}
	n := copy(out, l[offset:])
	if n < len(out) {
		return n, io.EOF
	}
	return n, nil
}
func (w workspace) Filelist(r *sftp.Request) (sftp.ListerAt, error) {
	name, info, err := w.resolve(r.Filepath, false)
	if err != nil {
		return nil, err
	}
	switch r.Method {
	case "Stat", "Lstat":
		return listing{info}, nil
	case "List":
		if !info.IsDir() {
			return nil, os.ErrInvalid
		}
		f, err := w.root.OpenFile(name, os.O_RDONLY|unix.O_DIRECTORY|unix.O_NONBLOCK, 0)
		if err != nil {
			return nil, err
		}
		defer f.Close()
		out := listing{}
		for {
			names, err := f.Readdirnames(128)
			if errors.Is(err, io.EOF) {
				return out, nil
			}
			if err != nil {
				return nil, err
			}
			for _, entry := range names {
				if !visible(entry) {
					continue
				}
				s, err := w.root.Lstat(path.Join(name, entry))
				if err != nil || !s.IsDir() && !ordinary(s) {
					continue
				}
				if len(out) >= 4096 {
					return nil, os.ErrInvalid
				}
				out = append(out, s)
			}
		}
	}
	return nil, os.ErrPermission
}
