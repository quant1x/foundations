// Copyright (C) 2026 Quant1X <wangfengxy@sina.com>
// SPDX-License-Identifier: MIT

//go:build windows

package wal

import (
	"errors"
	"os"
	"syscall"
	"unsafe"
)

const (
	lockfileFailImmediately = 0x00000001
	lockfileExclusiveLock   = 0x00000002
	lockBytesLow            = 0xFFFFFFFF
	lockBytesHigh           = 0xFFFFFFFF
	errorLockViolation      = syscall.Errno(33)
)

var (
	kernel32         = syscall.NewLazyDLL("kernel32.dll")
	procLockFileEx   = kernel32.NewProc("LockFileEx")
	procUnlockFileEx = kernel32.NewProc("UnlockFileEx")
)

func lockFile(file *os.File, shared, blocking bool) error {
	var overlapped syscall.Overlapped
	flags := uintptr(0)
	if !shared {
		flags |= lockfileExclusiveLock
	}
	if !blocking {
		flags |= lockfileFailImmediately
	}
	status, _, err := procLockFileEx.Call(
		file.Fd(),
		flags,
		0,
		lockBytesLow,
		lockBytesHigh,
		uintptr(unsafe.Pointer(&overlapped)),
	)
	if status == 0 {
		return err
	}
	return nil
}

func unlockFile(file *os.File) error {
	var overlapped syscall.Overlapped
	status, _, err := procUnlockFileEx.Call(
		file.Fd(),
		0,
		lockBytesLow,
		lockBytesHigh,
		uintptr(unsafe.Pointer(&overlapped)),
	)
	if status == 0 {
		return err
	}
	return nil
}

func lockedByPeer(err error) bool {
	return errors.Is(err, errorLockViolation)
}
