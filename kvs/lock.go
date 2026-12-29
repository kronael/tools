package main

import (
	"errors"
	"fmt"
	"os"
	"os/exec"
	"os/signal"
	"path/filepath"
	"syscall"
	"time"
)

const exitHeld = 75

var errHeld = errors.New("lock is held")

// acquire takes an exclusive flock on the first free of count slot files, so a
// lock has up to count holders: path itself, then path\2 to path\count. A lock
// name cannot hold a backslash, so a slot file never collides with another lock.
// It waits up to wait for a free slot (0 = do not wait, negative = forever); the
// slot is held as long as the returned file.
func acquire(path string, count int, wait time.Duration) (*os.File, error) {
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		return nil, err
	}
	deadline := time.Now().Add(wait)
	for {
		for slot := 1; slot <= count; slot++ {
			name := path
			if slot > 1 {
				name = fmt.Sprintf(`%s\%d`, path, slot)
			}
			file, err := os.OpenFile(name, os.O_CREATE|os.O_RDWR, 0o644)
			if err != nil {
				return nil, err
			}
			err = syscall.Flock(int(file.Fd()), syscall.LOCK_EX|syscall.LOCK_NB)
			if err == nil {
				return file, nil
			}
			// slot busy or flock failed; the descriptor is useless
			_ = file.Close()
			if !errors.Is(err, syscall.EWOULDBLOCK) {
				return nil, err
			}
		}
		if wait >= 0 && !time.Now().Before(deadline) {
			return nil, errHeld
		}
		time.Sleep(10 * time.Millisecond)
	}
}

// runLocked runs argv while holding one of count slots of the lock at path and
// returns the command's exit code. SIGTERM, SIGINT and SIGHUP go on to the
// command, so the slot stays held until the command ends; the kernel drops it
// when this process dies.
func runLocked(path string, count int, wait time.Duration, argv []string) (int, error) {
	file, err := acquire(path, count, wait)
	if err != nil {
		return 0, err
	}
	// closing releases the lock; the error changes nothing after the command ran
	defer file.Close() //nolint:errcheck
	cmd := exec.Command(argv[0], argv[1:]...)
	cmd.Stdin = os.Stdin
	cmd.Stdout = os.Stdout
	cmd.Stderr = os.Stderr
	term := make(chan os.Signal, 1)
	signal.Notify(term, syscall.SIGTERM, syscall.SIGINT, syscall.SIGHUP)
	if err := cmd.Start(); err != nil {
		return 0, err
	}
	go func() {
		for sig := range term {
			// the command may have ended already
			_ = cmd.Process.Signal(sig)
		}
	}()
	err = cmd.Wait()
	var exit *exec.ExitError
	if errors.As(err, &exit) {
		return exit.ExitCode(), nil
	}
	return 0, err
}
