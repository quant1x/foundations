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

func TestFileLock(t *testing.T) {
	root := workspace(t, "file-lock")
	path := filepath.Join(root, "store.lock")

	writer, err := AcquireLock(path, false, true)
	if err != nil {
		t.Fatal(err)
	}
	if !writer.IsOpen() {
		t.Fatal("排它锁应处于持有状态")
	}
	if _, err := AcquireLock(path, false, false); !errors.Is(err, ErrState) {
		t.Fatal("第二个写者未被拒")
	}
	if _, err := AcquireLock(path, true, false); !errors.Is(err, ErrState) {
		t.Fatal("写者期间读者未被拒")
	}
	if err := writer.Release(); err != nil {
		t.Fatal(err)
	}
	if writer.IsOpen() {
		t.Fatal("释放后仍报告持有")
	}
	if err := writer.Release(); err != nil {
		t.Fatalf("重复释放应无副作用: %v", err)
	}

	first, err := AcquireLock(path, true, true)
	if err != nil {
		t.Fatal(err)
	}
	second, err := AcquireLock(path, true, false)
	if err != nil {
		t.Fatal(err)
	}
	if !second.IsOpen() {
		t.Fatal("两个读者应可并存")
	}
	if _, err := AcquireLock(path, false, false); !errors.Is(err, ErrState) {
		t.Fatal("读者期间写者未被拒")
	}
	if err := second.Release(); err != nil {
		t.Fatal(err)
	}
	if err := first.Release(); err != nil {
		t.Fatal(err)
	}
	reopened, err := AcquireLock(path, false, false)
	if err != nil {
		t.Fatal(err)
	}
	if err := reopened.Release(); err != nil {
		t.Fatal(err)
	}

	var empty *FileLock
	if empty.IsOpen() {
		t.Fatal("空句柄不应报告持有")
	}
	if err := empty.Release(); err != nil {
		t.Fatalf("空句柄释放应无副作用: %v", err)
	}

	if _, err := AcquireLock(filepath.Join(root, "missing", "store.lock"), false, false); err == nil {
		t.Fatal("打开失败未报错")
	}
	if _, err := AcquireLock(root, false, false); err == nil {
		t.Fatal("锁到目录未报错")
	}
}

func TestLockErrorBranches(t *testing.T) {
	root := workspace(t, "lock-errors")
	path := filepath.Join(root, "probe.lock")
	file, err := osOpenFile(path, os.O_RDWR|os.O_CREATE, 0o644)
	if err != nil {
		t.Fatal(err)
	}
	_ = fileClose(file)

	closedErr := lockFile(file, false, false)
	if closedErr == nil {
		t.Fatal("已关闭句柄不应加锁成功")
	}
	if got := lockFailure(closedErr, false); !errors.Is(got, closedErr) {
		t.Fatal("非锁冲突错误被改写")
	}
	closedHandle := &FileLock{path: path, file: file}
	if err := closedHandle.Release(); err == nil {
		t.Fatal("已关闭句柄不应解锁成功")
	}

	locked, err := osOpenFile(path, os.O_RDWR, 0o644)
	if err != nil {
		t.Fatal(err)
	}
	if err := lockFile(locked, false, true); err != nil {
		t.Fatal(err)
	}
	handle := &FileLock{path: path, file: locked}
	breakFileClose(t)
	if err := handle.Release(); !errors.Is(err, errBoom) {
		t.Fatal("关闭失败未上报")
	}
}

func TestFileLockCrossProcess(t *testing.T) {
	if os.Getenv("WAL_LOCK_HELPER") == "1" {
		shared := os.Getenv("WAL_LOCK_SHARED") == "1"
		lock, err := AcquireLock(os.Getenv("WAL_LOCK_PATH"), shared, true)
		if err != nil {
			t.Fatal(err)
		}
		defer func() { _ = lock.Release() }()
		fmt.Println("ready")
		time.Sleep(3 * time.Second)
		return
	}

	root := workspace(t, "file-lock-cross")
	path := filepath.Join(root, "store.lock")
	for _, shared := range []bool{false, true} {
		child := startLockHelper(t, path, shared)
		if _, err := AcquireLock(path, false, false); !errors.Is(err, ErrState) {
			t.Fatalf("helper(shared=%v): 跨进程写者未被拒: %v", shared, err)
		}
		reader, err := AcquireLock(path, true, false)
		if shared {
			if err != nil {
				t.Fatalf("helper(shared=true): 读者应可并存: %v", err)
			}
			if err := reader.Release(); err != nil {
				t.Fatal(err)
			}
		} else if !errors.Is(err, ErrState) {
			t.Fatalf("helper(shared=false): 跨进程读者未被拒: %v", err)
		}
		_ = child.Process.Kill()
		_ = child.Wait()
	}
}

func startLockHelper(t *testing.T, path string, shared bool) *exec.Cmd {
	t.Helper()
	cmd := exec.Command(os.Args[0], "-test.run=TestFileLockCrossProcess")
	cmd.Env = append(os.Environ(), "WAL_LOCK_HELPER=1", "WAL_LOCK_PATH="+path)
	if shared {
		cmd.Env = append(cmd.Env, "WAL_LOCK_SHARED=1")
	}
	stdout, err := cmd.StdoutPipe()
	if err != nil {
		t.Fatal(err)
	}
	if err := cmd.Start(); err != nil {
		t.Fatal(err)
	}
	line, err := bufio.NewReader(stdout).ReadString('\n')
	if err != nil || line == "" {
		_ = cmd.Process.Kill()
		_ = cmd.Wait()
		t.Fatalf("子进程未就绪: %v %q", err, line)
	}
	return cmd
}
