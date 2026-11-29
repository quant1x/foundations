// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package wal

import (
	"errors"
	"path/filepath"
	"testing"
)

func TestDeltaFormat(t *testing.T) {
	payload, err := encodeDeltaPayload(3, 10, []byte("abcd"))
	if err != nil {
		t.Fatal(err)
	}
	pgno, offset, chunk, err := decodeDelta(payload, 512)
	if err != nil || pgno != 3 || offset != 10 || string(chunk) != "abcd" {
		t.Fatalf("增量往返: %v %v %v %v", pgno, offset, chunk, err)
	}
	if _, _, _, err := decodeDelta([]byte("short"), 512); !errors.Is(err, ErrFormat) {
		t.Fatal("增量长度不足")
	}
	bad := append([]byte(nil), payload...)
	bad[8], bad[9], bad[10], bad[11] = 3, 0, 0, 0
	if _, _, _, err := decodeDelta(bad, 512); !errors.Is(err, ErrFormat) {
		t.Fatal("增量长度不符")
	}
	bad = append([]byte(nil), payload...)
	bad[4], bad[5], bad[6], bad[7] = 0xFE, 0x01, 0, 0
	if _, _, _, err := decodeDelta(bad, 512); !errors.Is(err, ErrFormat) {
		t.Fatal("增量越界")
	}
	big, _ := encodeDeltaPayload(1, 0, make([]byte, 510))
	if _, _, _, err := decodeDelta(big, 512); !errors.Is(err, ErrFormat) {
		t.Fatal("增量不小于整页")
	}
	if _, err := encodeDeltaPayload(1, 0, nil); !errors.Is(err, ErrSize) {
		t.Fatal("空增量")
	}
	if _, err := encodeDeltaPayload(1, MaxPageSize, []byte("x")); !errors.Is(err, ErrSize) {
		t.Fatal("偏移越界")
	}
}

func TestDeltaReaderTorn(t *testing.T) {
	root := workspace(t, "delta-reader")
	log := mustOpenLog(t, root)
	payload := make([]byte, 12)
	payload[0] = 1
	if _, err := log.append(KindPageDelta, 0, log.nextLSN, payload); err != nil {
		t.Fatal(err)
	}
	log.sync()
	reader, _ := NewWalReader(filepath.Join(root, "wal"), 512, 1<<20, [StoreIDSize]byte{})
	scan, err := reader.Scan(0)
	if err != nil {
		t.Fatal(err)
	}
	if !scan.Torn || len(scan.Records) != 0 {
		t.Fatal("坏增量未记撕裂")
	}
	log.close()
}

func TestDeltaPagerBranches(t *testing.T) {
	root := workspace(t, "delta-pager")
	dataPath := filepath.Join(root, "store.data")
	if err := osWriteFile(dataPath, make([]byte, 2*512), 0o644); err != nil {
		t.Fatal(err)
	}
	p, err := openPager(dataPath, 512, 1024)
	if err != nil {
		t.Fatal(err)
	}
	if err := p.ensureCrcs(2); err != nil {
		t.Fatal(err)
	}
	if err := p.replayPatch(0, 5, []byte{0xAB}); err != nil {
		t.Fatal(err)
	}
	if data, err := p.read(nil, 0); err != nil || data[5] != 0xAB {
		t.Fatalf("增量覆盖: %v", err)
	}
	if err := p.replayPatch(0, 6, []byte{0xAC}); err != nil {
		t.Fatal(err)
	}
	if err := p.replayPatch(5, 3, []byte{0xAA}); err != nil {
		t.Fatal(err)
	}
	if data, err := p.read(nil, 5); err != nil || data[3] != 0xAA {
		t.Fatalf("增量扩展: %v", err)
	}
	p.close()
}

func TestDeltaPagerErrors(t *testing.T) {
	root := workspace(t, "delta-pager-errors")
	dataPath := filepath.Join(root, "store.data")
	if err := osWriteFile(dataPath, make([]byte, 2*512), 0o644); err != nil {
		t.Fatal(err)
	}
	open := func(t *testing.T) *pager {
		p, err := openPager(dataPath, 512, 1024)
		if err != nil {
			t.Fatal(err)
		}
		if err := p.ensureCrcs(2); err != nil {
			t.Fatal(err)
		}
		t.Cleanup(func() { _ = p.close() })
		return p
	}
	t.Run("stat", func(t *testing.T) {
		p := open(t)
		breakFileStat(t)
		if err := p.replayPatch(0, 0, []byte{1}); !errors.Is(err, errBoom) {
			t.Fatal("stat")
		}
	})
	t.Run("read", func(t *testing.T) {
		p := open(t)
		failNthReadAt(t, 1)
		if err := p.replayPatch(0, 0, []byte{1}); !errors.Is(err, errBoom) {
			t.Fatal("read")
		}
	})
	t.Run("write", func(t *testing.T) {
		p := open(t)
		failNthWriteAt(t, 1)
		if err := p.replayPatch(0, 0, []byte{1}); !errors.Is(err, errBoom) {
			t.Fatal("write")
		}
	})
	t.Run("crc", func(t *testing.T) {
		p := open(t)
		failNthWriteAt(t, 2)
		if err := p.replayPatch(0, 0, []byte{1}); !errors.Is(err, errBoom) {
			t.Fatal("crc")
		}
	})
}

func TestDeltaStore(t *testing.T) {
	root := workspace(t, "delta-store")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	tx, _ := store.Begin()
	page, _ := tx.Allocate()
	fillTx(t, tx, page, 0x11)
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	tx, _ = store.Begin()
	data, _ := tx.Get(page)
	data[7] = 0x12
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	reader, _ := NewWalReader(store.walDir, 512, 1<<20, store.StoreID())
	scan, err := reader.Scan(0)
	if err != nil {
		t.Fatal(err)
	}
	found := false
	for _, record := range scan.Records {
		if record.Kind == KindPageDelta {
			found = true
		}
	}
	if !found {
		t.Fatal("没有增量记录")
	}
	if err := store.Close(); err != nil {
		t.Fatal(err)
	}

	store, err = Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	data, _ = store.Get(page)
	if data[0] != 0x11 || data[7] != 0x12 {
		t.Fatal("增量重放")
	}

	// 页与上次镜像一致: 不写记录
	tx, _ = store.Begin()
	copyData, _ := tx.Get(page)
	copyData[0] = 0x22
	store.images[page] = append([]byte(nil), copyData...)
	before := store.log.nextLSN
	if lsn, err := tx.Commit(); err != nil || lsn != before {
		t.Fatalf("无差异提交: %v %v", lsn, err)
	}
	if err := store.Close(); err != nil {
		t.Fatal(err)
	}
}

func fillTx(t *testing.T, tx *PageTx, pgno uint32, value byte) {
	t.Helper()
	data, err := tx.Get(pgno)
	if err != nil {
		t.Fatal(err)
	}
	for i := range data {
		data[i] = value
	}
}

func TestOpenReplayPatchError(t *testing.T) {
	root := workspace(t, "delta-replay-error")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	tx, _ := store.Begin()
	page, _ := tx.Allocate()
	fillTx(t, tx, page, 0x11)
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	if _, err := store.Checkpoint(); err != nil {
		t.Fatal(err)
	}
	tx, _ = store.Begin()
	data, _ := tx.Get(page)
	data[7] = 0x12
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	tx, _ = store.Begin()
	data, _ = tx.Get(page)
	data[8] = 0x13
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	if err := store.Close(); err != nil {
		t.Fatal(err)
	}
	failNthWriteAt(t, 2)
	if _, err := Open(root, testConfig(), nil); !errors.Is(err, errBoom) {
		t.Fatal("重放增量写失败")
	}
}
