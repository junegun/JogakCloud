package main

import (
	"context"
	"io"
	"os"
	"os/exec"
	"syscall"
	"time"

	"github.com/creack/pty"
	"golang.org/x/sys/unix"
)

// The web console uses a private PTY. Its pipes are already local to the
// Android process. This mode never listens on a socket or creates SSH keys.
func webTerminal(ctx context.Context, argv []string) int {
	master, slave, err := pty.Open()
	if err != nil {
		return 125
	}
	defer master.Close()
	if modes, e := unix.IoctlGetTermios(int(slave.Fd()), getTermios); e == nil {
		// The browser has a separate input field. Keep ISIG for Ctrl+C.
		modes.Lflag &^= unix.ECHO | unix.ECHONL
		modes.Lflag |= unix.ISIG
		unix.IoctlSetTermios(int(slave.Fd()), setTermios, modes)
	}
	pty.Setsize(master, &pty.Winsize{Rows: 32, Cols: 100})
	cmd := exec.Command(argv[0], argv[1:]...)
	cmd.Stdin, cmd.Stdout, cmd.Stderr = slave, slave, slave
	cmd.SysProcAttr = &syscall.SysProcAttr{Setsid: true, Setctty: true}
	err = cmd.Start()
	slave.Close()
	if err != nil {
		return 126
	}

	idle := make(chan struct{})
	outputDone := make(chan struct{})
	done := make(chan struct{})
	go func() { io.Copy(master, os.Stdin); close(idle) }()
	go func() { io.Copy(os.Stdout, master); close(outputDone) }()
	go func() { cmd.Wait(); close(done) }()
	select {
	case <-done:
		// Drain the shell's final bytes without waiting for background jobs.
		select {
		case <-outputDone:
		case <-time.After(400 * time.Millisecond):
		}
		if n := cmd.ProcessState.ExitCode(); n >= 0 {
			return n
		}
		return 1
	case <-ctx.Done():
	case <-idle:
	case <-outputDone:
	}
	// The foreground job may have a process group separate from the shell.
	// Address only groups bound to this fresh private PTY and shell session.
	stopShell(cmd, master)
	<-done
	return 0
}

func stopShell(cmd *exec.Cmd, terminal *os.File) {
	if terminal != nil {
		group, err := unix.IoctlGetInt(int(terminal.Fd()), unix.TIOCGPGRP)
		if err == nil && group > 1 && group != cmd.Process.Pid && group != syscall.Getpgrp() {
			syscall.Kill(-group, syscall.SIGKILL)
		}
	}
	syscall.Kill(-cmd.Process.Pid, syscall.SIGKILL)
}
