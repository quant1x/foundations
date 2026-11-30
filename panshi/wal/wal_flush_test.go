// Copyright (C) 2026 Quant1X <wangfengxy@sina.com>
// SPDX-License-Identifier: MIT

package wal

import (
	"errors"
	"testing"
	"time"
)

func TestFlushIntervalValidation(t *testing.T) {
	cfg := testConfig()
	cfg.FlushIntervalMS = -1
	if err := cfg.validate(); !errors.Is(err, ErrSize) {
		t.Fatal("负间隔")
	}
}

func TestBackgroundFlush(t *testing.T) {
	root := workspace(t, "flush-thread")
	cfg := testConfig()
	cfg.FlushIntervalMS = 1
	store, err := Open(root, cfg, nil)
	if err != nil {
		t.Fatal(err)
	}
	tx, _ := store.Begin()
	page, _ := tx.Allocate()
	fillTx(t, tx, page, 0x5A)
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	deadline := time.Now().Add(2 * time.Second)
	for store.Stats().DirtyPages > 0 && time.Now().Before(deadline) {
		time.Sleep(5 * time.Millisecond)
	}
	if store.Stats().DirtyPages != 0 {
		t.Fatal("后台未刷脏")
	}
	if err := store.Close(); err != nil {
		t.Fatal(err)
	}
	store, err = Open(root, cfg, nil)
	if err != nil {
		t.Fatal(err)
	}
	defer store.Close()
	data, err := store.Get(page)
	if err != nil || data[0] != 0x5A {
		t.Fatalf("后台刷脏内容: %v", err)
	}
}

func TestBackgroundFlushError(t *testing.T) {
	root := workspace(t, "flush-thread-error")
	cfg := testConfig()
	cfg.FlushIntervalMS = 1
	store, err := Open(root, cfg, nil)
	if err != nil {
		t.Fatal(err)
	}
	tx, _ := store.Begin()
	page, _ := tx.Allocate()
	fillTx(t, tx, page, 0x5B)
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	breakFileWriteAt(t)
	store.mu.Lock()
	dirty := make([]byte, int(store.config.PageSize))
	dirty[0] = 0x5B
	_ = store.pager.write(store.log, page, dirty, 0)
	store.mu.Unlock()
	deadline := time.Now().Add(2 * time.Second)
	for store.flushErr == nil && time.Now().Before(deadline) {
		time.Sleep(5 * time.Millisecond)
	}
	if !errors.Is(store.flushErr, errBoom) {
		t.Fatalf("后台刷脏错误: %v", store.flushErr)
	}
	if err := store.Close(); err != nil {
		t.Fatal(err)
	}
}

func TestFlushErrorRejectsCommit(t *testing.T) {
	root := workspace(t, "flush-error-commit")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	defer func() { _ = store.Close() }()
	tx, _ := store.Begin()
	page, _ := tx.Allocate()
	fillTx(t, tx, page, 0x5C)
	store.mu.Lock()
	store.flushErr = errBoom
	store.mu.Unlock()
	if _, err := tx.Commit(); !errors.Is(err, errBoom) {
		t.Fatalf("刷脏失败后提交: %v", err)
	}
}

func TestTxPageCount(t *testing.T) {
	root := workspace(t, "tx-page-count")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	defer store.Close()
	tx, err := store.Begin()
	if err != nil {
		t.Fatal(err)
	}
	if tx.PageCount() != 1 {
		t.Fatalf("页数 = %d", tx.PageCount())
	}
	tx.Rollback()
}
