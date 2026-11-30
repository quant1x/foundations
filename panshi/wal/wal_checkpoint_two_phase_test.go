// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package wal

import (
	"errors"
	"os"
	"path/filepath"
	"testing"
)

func TestBackgroundCheckpointTwoPhase(t *testing.T) {
	root := workspace(t, "two-phase")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	tx, _ := store.Begin()
	page, _ := tx.Allocate()
	fillTx(t, tx, page, 0x7A)
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	if err := store.backgroundCheckpointTwoPhase(0); err != nil {
		t.Fatal(err)
	}
	if store.Stats().CheckpointLSN == 0 {
		t.Fatal("未写 checkpoint 记录")
	}
	data, err := store.Get(page)
	if err != nil || data[0] != 0x7A {
		t.Fatalf("内容: %v %v", data, err)
	}
	if err := store.backgroundCheckpointTwoPhase(0); err != nil {
		t.Fatal(err)
	}
	if err := store.Close(); err != nil {
		t.Fatal(err)
	}
}

func TestBackgroundCheckpointSkips(t *testing.T) {
	root := workspace(t, "two-phase-skip")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	store.mu.Lock()
	store.txOpen = true
	store.mu.Unlock()
	if err := store.backgroundCheckpointTwoPhase(0); err != nil {
		t.Fatal(err)
	}
	store.mu.Lock()
	store.txOpen = false
	store.syncing = true
	store.mu.Unlock()
	if err := store.backgroundCheckpointTwoPhase(0); err != nil {
		t.Fatal(err)
	}
	store.mu.Lock()
	store.syncing = false
	store.flushErr = errBoom
	store.mu.Unlock()
	if err := store.backgroundCheckpointTwoPhase(0); !errors.Is(err, errBoom) {
		t.Fatalf("刷脏失败: %v", err)
	}
	store.mu.Lock()
	store.flushErr = nil
	store.mu.Unlock()
	if err := store.Close(); err != nil {
		t.Fatal(err)
	}
}

func TestCheckpointRejectsFlushError(t *testing.T) {
	root := workspace(t, "checkpoint-flush-error")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	store.mu.Lock()
	store.flushErr = errBoom
	store.mu.Unlock()
	if _, err := store.Checkpoint(); !errors.Is(err, errBoom) {
		t.Fatalf("checkpoint: %v", err)
	}
	store.mu.Lock()
	store.flushErr = nil
	store.mu.Unlock()
	if err := store.Close(); err != nil {
		t.Fatal(err)
	}
}

func TestWriteSnapshotPagesErrors(t *testing.T) {
	root := workspace(t, "snapshot-write")
	pages := []pageSnapshot{{pgno: 1, data: make([]byte, 512)}}
	if err := writeSnapshotPages(filepath.Join(root, "missing.data"), filepath.Join(root, "missing.crc"), pages, 512); err == nil {
		t.Fatal("缺数据文件未报错")
	}
	data := filepath.Join(root, "store.data")
	if err := os.WriteFile(data, make([]byte, 1024), 0o644); err != nil {
		t.Fatal(err)
	}
	if err := writeSnapshotPages(data, filepath.Join(root, "missing.crc"), pages, 512); err == nil {
		t.Fatal("缺校验表未报错")
	}
	crc := filepath.Join(root, "store.crc")
	if err := os.WriteFile(crc, make([]byte, 8), 0o644); err != nil {
		t.Fatal(err)
	}
	breakFileWriteAt(t)
	if err := writeSnapshotPages(data, crc, pages, 512); !errors.Is(err, errBoom) {
		t.Fatalf("写入失败: %v", err)
	}
}

func TestBackgroundCheckpointTwoPhaseErrors(t *testing.T) {
	t.Run("sync", func(t *testing.T) {
		root := workspace(t, "two-phase-sync-error")
		store, err := Open(root, testConfig(), nil)
		if err != nil {
			t.Fatal(err)
		}
		breakFileSync(t)
		if err := store.backgroundCheckpointTwoPhase(0); !errors.Is(err, errBoom) {
			t.Fatalf("phase1 同步: %v", err)
		}
		_ = store.Close()
	})
	t.Run("append", func(t *testing.T) {
		root := workspace(t, "two-phase-append-error")
		store, err := Open(root, testConfig(), nil)
		if err != nil {
			t.Fatal(err)
		}
		breakFileWriteAt(t)
		if err := store.backgroundCheckpointTwoPhase(0); !errors.Is(err, errBoom) {
			t.Fatalf("append: %v", err)
		}
		_ = store.Close()
	})
	t.Run("record-sync", func(t *testing.T) {
		root := workspace(t, "two-phase-record-sync")
		store, err := Open(root, testConfig(), nil)
		if err != nil {
			t.Fatal(err)
		}
		original := fileSync
		walSyncs := 0
		fileSync = func(file *os.File) error {
			if file == store.log.file {
				walSyncs++
				if walSyncs == 2 {
					return errBoom
				}
			}
			return original(file)
		}
		t.Cleanup(func() { fileSync = original })
		if err := store.backgroundCheckpointTwoPhase(0); !errors.Is(err, errBoom) {
			t.Fatalf("记录同步: %v", err)
		}
		_ = store.Close()
	})
}
