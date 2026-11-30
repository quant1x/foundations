// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package wal

import (
	"errors"
	"os"
	"runtime"
	"testing"
	"time"
)

func TestGroupCommitConcurrent(t *testing.T) {
	root := workspace(t, "group-commit")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	defer store.Close()
	tx, _ := store.Begin()
	pages := make([]uint32, 4)
	for index := range pages {
		pages[index], _ = tx.Allocate()
	}
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}

	done := make(chan error, len(pages))
	for index, pgno := range pages {
		go func(index int, pgno uint32) {
			for round := 0; round < 3; round++ {
				var tx *PageTx
				for {
					var beginErr error
					tx, beginErr = store.Begin()
					if beginErr == nil {
						break
					}
					if !errors.Is(beginErr, ErrState) {
						done <- beginErr
						return
					}
					runtime.Gosched()
				}
				data, _ := tx.Get(pgno)
				data[0] = byte((index+1)*10 + round)
				if _, err := tx.Commit(); err != nil {
					done <- err
					return
				}
			}
			done <- nil
		}(index, pgno)
	}
	for range pages {
		if err := <-done; err != nil {
			t.Fatal(err)
		}
	}
	for index, pgno := range pages {
		data, err := store.Get(pgno)
		if err != nil || data[0] != byte((index+1)*10+2) {
			t.Fatalf("页 %d: %v %d", pgno, err, data[0])
		}
	}
}

func TestGroupCommitSyncFailure(t *testing.T) {
	root := workspace(t, "group-sync-failure")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	defer store.Close()
	tx, _ := store.Begin()
	page, _ := tx.Allocate()
	fillTx(t, tx, page, 0x61)
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}

	old := fileSync
	fileSync = func(*os.File) error { return errBoom }
	t.Cleanup(func() { fileSync = old })
	tx, _ = store.Begin()
	data, _ := tx.Get(page)
	data[0] = 0x62
	if _, err := tx.Commit(); !errors.Is(err, errBoom) {
		t.Fatalf("提交应报告 fsync 失败: %v", err)
	}
	store.mu.Lock()
	next := store.log.nextLSN
	store.mu.Unlock()
	if err := store.awaitDurable(next + 1); !errors.Is(err, errBoom) {
		t.Fatalf("等待持久化应报告失败: %v", err)
	}
	tx, _ = store.Begin()
	data, _ = tx.Get(page)
	data[0] = 0x63
	if _, err := tx.Commit(); !errors.Is(err, errBoom) {
		t.Fatalf("失败后应拒绝提交: %v", err)
	}
	tx.Rollback()
}

func TestGroupCommitWaitAndCheckpoint(t *testing.T) {
	root := workspace(t, "group-wait")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	store.mu.Lock()
	store.syncing = true
	target := store.log.nextLSN + 100
	store.mu.Unlock()
	go func() {
		time.Sleep(20 * time.Millisecond)
		store.mu.Lock()
		store.log.markDurable(target)
		store.syncing = false
		store.syncCond.Broadcast()
		store.mu.Unlock()
	}()
	if err := store.awaitDurable(target); err != nil {
		t.Fatal(err)
	}
	store.mu.Lock()
	store.syncing = true
	store.mu.Unlock()
	go func() {
		time.Sleep(20 * time.Millisecond)
		store.mu.Lock()
		store.syncing = false
		store.syncCond.Broadcast()
		store.mu.Unlock()
	}()
	if _, err := store.Checkpoint(); err != nil {
		t.Fatal(err)
	}
	_ = store.Close()

	root = workspace(t, "group-sync-handle")
	store, err = Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	old := osOpenFile
	osOpenFile = func(string, int, os.FileMode) (*os.File, error) { return nil, errBoom }
	t.Cleanup(func() { osOpenFile = old })
	store.mu.Lock()
	next := store.log.nextLSN
	store.mu.Unlock()
	if err := store.awaitDurable(next + 1); !errors.Is(err, errBoom) {
		t.Fatalf("同步句柄打开失败应上报: %v", err)
	}
	_ = store.Close()
}

func TestGroupCommitCloseWaits(t *testing.T) {
	root := workspace(t, "group-close")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	store.mu.Lock()
	store.syncing = true
	store.mu.Unlock()
	go func() {
		time.Sleep(20 * time.Millisecond)
		store.mu.Lock()
		store.syncing = false
		store.syncCond.Broadcast()
		store.mu.Unlock()
	}()
	if err := store.Close(); err != nil {
		t.Fatal(err)
	}
}

func TestAutoCheckpointSkipsBusy(t *testing.T) {
	root := workspace(t, "group-auto-checkpoint")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	defer store.Close()
	store.mu.Lock()
	store.txOpen = true
	if _, err := store.backgroundCheckpointLocked(0); err != nil {
		t.Fatal(err)
	}
	store.txOpen = false
	store.syncing = true
	if _, err := store.backgroundCheckpointLocked(0); err != nil {
		t.Fatal(err)
	}
	store.syncing = false
	store.mu.Unlock()
}

func TestCommitWithoutSync(t *testing.T) {
	root := workspace(t, "group-no-sync")
	cfg := testConfig()
	cfg.Sync = false
	store, err := Open(root, cfg, nil)
	if err != nil {
		t.Fatal(err)
	}
	defer store.Close()
	tx, _ := store.Begin()
	page, _ := tx.Allocate()
	fillTx(t, tx, page, 0x64)
	durable := store.Stats().DurableLSN
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	if store.Stats().DurableLSN != durable {
		t.Fatal("不同步提交不应推进持久点")
	}
}
