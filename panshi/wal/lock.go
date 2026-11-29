// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package wal

import (
	"os"
	"path/filepath"
	"sync"
)

var writerLocks = struct {
	mu   sync.Mutex
	held map[string]bool
}{held: make(map[string]bool)}

// acquireWriterLock 取写者排它锁; 同进程按路径登记, 跨进程交给平台锁。
func acquireWriterLock(path string) (*os.File, error) {
	key := filepath.Clean(path)
	writerLocks.mu.Lock()
	if writerLocks.held[key] {
		writerLocks.mu.Unlock()
		return nil, errf(ErrState, "库已被其他写者占用")
	}
	writerLocks.held[key] = true
	writerLocks.mu.Unlock()

	release := func() {
		writerLocks.mu.Lock()
		delete(writerLocks.held, key)
		writerLocks.mu.Unlock()
	}
	file, err := osOpenFile(path, os.O_RDWR|os.O_CREATE, 0o644)
	if err != nil {
		release()
		return nil, err
	}
	if err := lockFile(file); err != nil {
		_ = fileClose(file)
		release()
		return nil, errf(ErrState, "库已被其他写者占用")
	}
	return file, nil
}

// releaseWriterLock 释放写者锁并关闭句柄。
func releaseWriterLock(path string, file *os.File) error {
	key := filepath.Clean(path)
	if file != nil {
		if unlockErr := unlockFile(file); unlockErr != nil {
			_ = fileClose(file)
			return unlockErr
		}
		if closeErr := fileClose(file); closeErr != nil {
			return closeErr
		}
	}
	writerLocks.mu.Lock()
	delete(writerLocks.held, key)
	writerLocks.mu.Unlock()
	return nil
}
