// Copyright (C) 2026 Quant1X <wangfengxy@sina.com>
// SPDX-License-Identifier: MIT

package wal

import (
	"bufio"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"testing"
	"time"
)

func TestWriterLock(t *testing.T) {
	root := workspace(t, "writer-lock")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := Open(root, testConfig(), nil); !errors.Is(err, ErrState) {
		t.Fatal("第二个写者未被拒")
	}
	if err := store.Close(); err != nil {
		t.Fatal(err)
	}
	again, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	if err := again.Close(); err != nil {
		t.Fatal(err)
	}
}

func TestLockErrorBranches(t *testing.T) {
	root := workspace(t, "lock-errors")
	if _, err := acquireWriterLock(filepath.Join(root, "missing", "store.lock")); err == nil {
		t.Fatal("打开失败未报错")
	}

	path := filepath.Join(root, "probe.lock")
	file, err := osOpenFile(path, os.O_RDWR|os.O_CREATE, 0o644)
	if err != nil {
		t.Fatal(err)
	}
	_ = fileClose(file)
	if err := lockFile(file); err == nil {
		t.Fatal("已关闭句柄不应加锁成功")
	}
	if err := releaseWriterLock(path, file); err == nil {
		t.Fatal("已关闭句柄不应解锁成功")
	}

	locked, err := osOpenFile(path, os.O_RDWR, 0o644)
	if err != nil {
		t.Fatal(err)
	}
	if err := lockFile(locked); err != nil {
		t.Fatal(err)
	}
	breakFileClose(t)
	if err := releaseWriterLock(path, locked); !errors.Is(err, errBoom) {
		t.Fatal("关闭失败未上报")
	}
}

func TestWriterLockCrossProcess(t *testing.T) {
	if os.Getenv("WAL_LOCK_HELPER") == "1" {
		path := os.Getenv("WAL_LOCK_PATH")
		file, err := acquireWriterLock(path)
		if err != nil {
			t.Fatal(err)
		}
		defer func() { _ = releaseWriterLock(path, file) }()
		fmt.Println("ready")
		time.Sleep(3 * time.Second)
		return
	}

	root := workspace(t, "writer-lock-cross")
	path := filepath.Join(root, "store.lock")
	cmd := exec.Command(os.Args[0], "-test.run=TestWriterLockCrossProcess")
	cmd.Env = append(os.Environ(), "WAL_LOCK_HELPER=1", "WAL_LOCK_PATH="+path)
	stdout, err := cmd.StdoutPipe()
	if err != nil {
		t.Fatal(err)
	}
	if err := cmd.Start(); err != nil {
		t.Fatal(err)
	}
	defer func() {
		_ = cmd.Process.Kill()
		_ = cmd.Wait()
	}()
	line, err := bufio.NewReader(stdout).ReadString('\n')
	if err != nil || line == "" {
		t.Fatalf("子进程未就绪: %v %q", err, line)
	}
	if _, err := acquireWriterLock(path); !errors.Is(err, ErrState) {
		t.Fatal("跨进程写者未被拒")
	}
}
