// Copyright (C) 2026 Quant1X <wangfengxy@sina.com>
// SPDX-License-Identifier: MIT

package wal

import (
	"os"
	"path/filepath"
	"sync"
)

// 同进程按路径登记持有者; 跨进程交给平台锁。Windows 的字节范围锁按进程记账,
// 同一进程换个句柄再锁不会失败, 不登记就会让第二个写者自己放行自己。
var lockRegistry = struct {
	mu      sync.Mutex
	writers map[string]bool
	readers map[string]int
}{
	writers: make(map[string]bool),
	readers: make(map[string]int),
}

// FileLock 持有一把整文件锁; 由 AcquireLock 返回, Release 释放。
type FileLock struct {
	path   string
	file   *os.File
	shared bool
}

// AcquireLock 取整文件锁。
//
// path 为锁文件路径(不存在时创建); shared 为 true 取共享锁(读者), 否则取排它锁(写者);
// blocking 为 false 时不等待, 冲突立即返回 ErrState。同进程冲突不等待, 一律直接失败。
func AcquireLock(path string, shared, blocking bool) (*FileLock, error) {
	key := filepath.Clean(path)
	if err := reserveLock(key, shared); err != nil {
		return nil, err
	}
	file, err := osOpenFile(path, os.O_RDWR|os.O_CREATE, 0o644)
	if err != nil {
		dropLockRegistry(key, shared)
		return nil, err
	}
	if err := lockFile(file, shared, blocking); err != nil {
		_ = fileClose(file)
		dropLockRegistry(key, shared)
		return nil, lockFailure(err, shared)
	}
	return &FileLock{path: key, file: file, shared: shared}, nil
}

// Release 释放锁并关闭句柄; 重复调用无副作用。
func (l *FileLock) Release() error {
	if l == nil || l.file == nil {
		return nil
	}
	file := l.file
	l.file = nil
	unlockErr := unlockFile(file)
	closeErr := fileClose(file)
	dropLockRegistry(l.path, l.shared)
	if unlockErr != nil {
		return unlockErr
	}
	return closeErr
}

// IsOpen 报告锁是否仍持有。
func (l *FileLock) IsOpen() bool {
	return l != nil && l.file != nil
}

// lockFailure 把锁冲突折成 ErrState; 其余系统错误原样返回。
func lockFailure(err error, shared bool) error {
	if lockedByPeer(err) {
		return errf(ErrState, "%s", lockConflictMessage(shared))
	}
	return err
}

func lockConflictMessage(shared bool) string {
	if shared {
		return "库正在被写入"
	}
	return "库已被其他写者占用"
}

func reserveLock(key string, shared bool) error {
	lockRegistry.mu.Lock()
	defer lockRegistry.mu.Unlock()
	if shared {
		if lockRegistry.writers[key] {
			return errf(ErrState, "%s", lockConflictMessage(true))
		}
		lockRegistry.readers[key]++
		return nil
	}
	if lockRegistry.writers[key] || lockRegistry.readers[key] > 0 {
		return errf(ErrState, "%s", lockConflictMessage(false))
	}
	lockRegistry.writers[key] = true
	return nil
}

func dropLockRegistry(key string, shared bool) {
	lockRegistry.mu.Lock()
	defer lockRegistry.mu.Unlock()
	if !shared {
		delete(lockRegistry.writers, key)
		return
	}
	if lockRegistry.readers[key] > 1 {
		lockRegistry.readers[key]--
		return
	}
	delete(lockRegistry.readers, key)
}
