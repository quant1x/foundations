// Copyright (C) 2026 Quant1X <wangfengxy@sina.com>
// SPDX-License-Identifier: MIT

package wal

import (
	"encoding/binary"
	"errors"
	"os"
	"path/filepath"
	"testing"
)

// appendBatch 手工往 WAL 里追加一批只含指定载荷的记录并提交。
func appendBatch(t *testing.T, root string, id [StoreIDSize]byte, payloads [][]byte, pageCount uint32) {
	t.Helper()
	walDir := filepath.Join(root, "wal")
	scanner, err := NewWalReader(walDir, 512, 1<<20, id)
	if err != nil {
		t.Fatal(err)
	}
	scan, err := scanner.Scan(0)
	if err != nil {
		t.Fatal(err)
	}
	log, err := openWalLog(walDir, 512, 1<<20, id, 1)
	if err != nil {
		t.Fatal(err)
	}
	if err := log.resume(scan.EndLSN); err != nil {
		t.Fatal(err)
	}
	batch := log.nextLSN
	prev := scan.LastRecordLSN()
	for _, payload := range payloads {
		prev, err = log.append(KindPageDelta, prev, batch, payload)
		if err != nil {
			t.Fatal(err)
		}
	}
	count := make([]byte, 4)
	binary.LittleEndian.PutUint32(count, pageCount)
	if _, err := log.append(KindCommit, prev, batch, count); err != nil {
		t.Fatal(err)
	}
	if err := log.sync(); err != nil {
		t.Fatal(err)
	}
	if err := log.close(); err != nil {
		t.Fatal(err)
	}
}

func readerFixture(t *testing.T, name string) (string, [StoreIDSize]byte, uint32) {
	t.Helper()
	root := workspace(t, name)
	var id [StoreIDSize]byte
	id[0] = 7
	store, err := Open(root, testConfig(), &id)
	if err != nil {
		t.Fatal(err)
	}
	tx, err := store.Begin()
	if err != nil {
		t.Fatal(err)
	}
	page, err := tx.Allocate()
	if err != nil {
		t.Fatal(err)
	}
	fillTx(t, tx, page, 0x71)
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	if _, err := store.Checkpoint(); err != nil {
		t.Fatal(err)
	}
	if err := store.Close(); err != nil {
		t.Fatal(err)
	}
	return root, id, page
}

func TestStoreReaderDeltaWithoutBase(t *testing.T) {
	root, id, page := readerFixture(t, "store-reader-delta")
	payload, err := encodeDeltaPayload(page, 0, []byte{0x72})
	if err != nil {
		t.Fatal(err)
	}
	appendBatch(t, root, id, [][]byte{payload}, 2)

	reader, err := OpenReader(root)
	if err != nil {
		t.Fatal(err)
	}
	data, err := reader.Get(page)
	if err != nil {
		t.Fatal(err)
	}
	if data[0] != 0x72 || data[1] != 0x71 {
		t.Fatalf("无基线增量重放不符: %v", data[:2])
	}
}

func TestStoreReaderDeltaBeyondFile(t *testing.T) {
	root, id, _ := readerFixture(t, "store-reader-delta-file")
	payload, err := encodeDeltaPayload(999, 0, []byte{0x01})
	if err != nil {
		t.Fatal(err)
	}
	appendBatch(t, root, id, [][]byte{payload}, 1000)
	if _, err := OpenReader(root); !errors.Is(err, ErrCorrupt) {
		t.Fatalf("基线页缺页未报错: %v", err)
	}
}

func TestStoreReaderSegmentMismatch(t *testing.T) {
	root, id, _ := readerFixture(t, "store-reader-segment")
	header, err := encodeSegmentHeader(SegmentHeader{
		Segno:       0,
		Generation:  1,
		SegmentSize: 1 << 20,
		PageSize:    1024,
		StoreID:     id,
	})
	if err != nil {
		t.Fatal(err)
	}
	if err := osWriteFile(filepath.Join(root, "wal", segmentName(0)), header, 0o644); err != nil {
		t.Fatal(err)
	}
	if _, err := OpenReader(root); !errors.Is(err, ErrFormat) {
		t.Fatalf("段身份不符未报错: %v", err)
	}
}

func TestStoreReaderMissingDataAfterOpen(t *testing.T) {
	root, _, page := readerFixture(t, "store-reader-vanished")
	reader, err := OpenReader(root)
	if err != nil {
		t.Fatal(err)
	}
	if err := os.Remove(filepath.Join(root, "store.data")); err != nil {
		t.Fatal(err)
	}
	if _, err := reader.Get(page); err == nil {
		t.Fatal("数据文件消失后仍能读页")
	}
}
