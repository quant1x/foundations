// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package wal

import (
	"errors"
	"os"
	"path/filepath"
	"testing"
)

func truncateWAL(t *testing.T, root string, durable uint64, segmentSize uint64) {
	t.Helper()
	segments, err := listSegments(filepath.Join(root, "wal"))
	if err != nil {
		t.Fatal(err)
	}
	for _, segno := range segments {
		path := filepath.Join(root, "wal", segmentName(segno))
		base := segno * segmentSize
		if base >= durable {
			if err := os.Remove(path); err != nil {
				t.Fatal(err)
			}
			continue
		}
		if err := os.Truncate(path, int64(durable-base)); err != nil {
			t.Fatal(err)
		}
	}
}

func TestCrashMatrix(t *testing.T) {
	storeID := [StoreIDSize]byte{1, 2, 3}
	var page uint32
	for _, item := range []struct {
		stage    string
		expected byte
	}{
		{"after_wal_append", 0x11},
		{"after_wal_sync", 0x22},
		{"after_pool_apply", 0x22},
	} {
		root := workspace(t, "crash-"+item.stage)
		store, err := Open(root, testConfig(), &storeID)
		if err != nil {
			t.Fatal(err)
		}
		tx := begin(t, store)
		page, _ = tx.Allocate()
		fill(mustGet(t, tx, page), 0x11)
		if _, err := tx.Commit(); err != nil {
			t.Fatal(err)
		}
		if _, err := store.Checkpoint(); err != nil {
			t.Fatal(err)
		}
		store.Close()

		crashing, err := OpenWithCrash(root, testConfig(), &storeID, item.stage)
		if err != nil {
			t.Fatal(err)
		}
		tx = begin(t, crashing)
		fill(mustGet(t, tx, page), 0x22)
		if _, err := tx.Commit(); !errors.Is(err, ErrInjected) {
			t.Fatalf("%s 未注入: %v", item.stage, err)
		}
		durable := crashing.Stats().DurableLSN
		crashing.Close()
		truncateWAL(t, root, durable, testConfig().SegmentSize)

		reopened, err := Open(root, testConfig(), &storeID)
		if err != nil {
			t.Fatal(err)
		}
		data, err := reopened.Get(page)
		if err != nil || data[0] != item.expected {
			t.Fatalf("%s 恢复内容: %v %d", item.stage, err, data[0])
		}
		if reopened.PageCount() != 2 {
			t.Fatalf("%s 恢复页数: %d", item.stage, reopened.PageCount())
		}
		reopened.Close()
	}

	for _, stage := range []string{"after_data_flush", "after_checkpoint_record"} {
		root := workspace(t, "crash-"+stage)
		store, err := Open(root, testConfig(), &storeID)
		if err != nil {
			t.Fatal(err)
		}
		tx := begin(t, store)
		page, _ = tx.Allocate()
		fill(mustGet(t, tx, page), 0x11)
		if _, err := tx.Commit(); err != nil {
			t.Fatal(err)
		}
		if _, err := store.Checkpoint(); err != nil {
			t.Fatal(err)
		}
		tx = begin(t, store)
		fill(mustGet(t, tx, page), 0x22)
		if _, err := tx.Commit(); err != nil {
			t.Fatal(err)
		}
		store.Close()

		crashing, err := OpenWithCrash(root, testConfig(), &storeID, stage)
		if err != nil {
			t.Fatal(err)
		}
		if _, err := crashing.Checkpoint(); !errors.Is(err, ErrInjected) {
			t.Fatalf("%s 未注入: %v", stage, err)
		}
		crashing.Close()

		reopened, err := Open(root, testConfig(), &storeID)
		if err != nil {
			t.Fatal(err)
		}
		data, err := reopened.Get(page)
		if err != nil || data[0] != 0x22 {
			t.Fatalf("%s 恢复内容: %v %d", stage, err, data[0])
		}
		if _, err := reopened.Checkpoint(); err != nil {
			t.Fatal(err)
		}
		reopened.Close()
	}
}
