// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package wal

import (
	"encoding/binary"
	"errors"
	"os"
	"path/filepath"
	"testing"
)

func failNthWriteAt(t *testing.T, nth int) {
	old := fileWriteAt
	count := 0
	fileWriteAt = func(file *os.File, data []byte, offset int64) (int, error) {
		count++
		if count == nth {
			return 0, errBoom
		}
		return old(file, data, offset)
	}
	t.Cleanup(func() { fileWriteAt = old })
}

func failNthSync(t *testing.T, nth int) {
	old := fileSync
	count := 0
	fileSync = func(file *os.File) error {
		count++
		if count == nth {
			return errBoom
		}
		return old(file)
	}
	t.Cleanup(func() { fileSync = old })
}

func failNthTruncate(t *testing.T, nth int) {
	old := fileTruncate
	count := 0
	fileTruncate = func(file *os.File, size int64) error {
		count++
		if count == nth {
			return errBoom
		}
		return old(file, size)
	}
	t.Cleanup(func() { fileTruncate = old })
}

func TestFormatBranches(t *testing.T) {
	badSegment := DefaultConfig()
	badSegment.SegmentSize = 3 << 20
	if !errors.Is(badSegment.validate(), ErrSize) {
		t.Fatal("段大小")
	}
	if _, ok := parseSegmentName("abcdef0123456789.wal"); !ok {
		t.Fatal("a-f 段名")
	}
	if _, err := encodeSegmentHeader(SegmentHeader{SegmentSize: 3 << 20, PageSize: 4096}); !errors.Is(err, ErrSize) {
		t.Fatal("段头段大小")
	}
	if _, err := encodePage0(Page0Header{SegmentSize: 3 << 20, PageSize: 4096}); !errors.Is(err, ErrSize) {
		t.Fatal("页 0 段大小")
	}
	if _, err := encodePage0(Page0Header{SegmentSize: 1 << 20, PageSize: 1000}); !errors.Is(err, ErrSize) {
		t.Fatal("页 0 页大小")
	}

	valid, err := encodeSegmentHeader(SegmentHeader{SegmentSize: 1 << 20, PageSize: 4096})
	if err != nil {
		t.Fatal(err)
	}
	for _, mutate := range []func([]byte){
		func(buf []byte) { binary.LittleEndian.PutUint32(buf[36:], 1000) },
		func(buf []byte) { binary.LittleEndian.PutUint32(buf[32:], 3<<20) },
	} {
		buf := append([]byte(nil), valid...)
		mutate(buf)
		resealSegment(buf)
		if _, err := decodeSegmentHeader(buf); !errors.Is(err, ErrSize) {
			t.Fatal("段头字段")
		}
	}

	page, err := encodePage0(Page0Header{PageSize: 4096, SegmentSize: 1 << 20})
	if err != nil {
		t.Fatal(err)
	}
	for _, mutate := range []func([]byte){
		func(buf []byte) { binary.LittleEndian.PutUint32(buf[8:], 1000) },
		func(buf []byte) { binary.LittleEndian.PutUint64(buf[32:], 3<<20) },
	} {
		buf := append([]byte(nil), page...)
		mutate(buf)
		resealSegment(buf)
		if _, err := decodePage0(buf); !errors.Is(err, ErrSize) {
			t.Fatal("页 0 字段")
		}
	}
}

func TestOpenStageErrors(t *testing.T) {
	root := workspace(t, "open-pager")
	setup, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	id := setup.StoreID()
	setup.Close()
	failNthOpenFile(t, 2)
	if _, err := Open(root, testConfig(), &id); !errors.Is(err, errBoom) {
		t.Fatal("pager open")
	}
}

func TestOpenReplayError(t *testing.T) {
	root := workspace(t, "open-replay")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	tx, _ := store.Begin()
	if _, err := tx.Allocate(); err != nil {
		t.Fatal(err)
	}
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	id := store.StoreID()
	store.Close()
	breakFileWriteAt(t)
	if _, err := Open(root, testConfig(), &id); !errors.Is(err, errBoom) {
		t.Fatal("replay")
	}
}

func TestOpenTruncateError(t *testing.T) {
	root := workspace(t, "open-truncate")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	id := store.StoreID()
	store.Close()
	breakFileTruncate(t)
	if _, err := Open(root, testConfig(), &id); !errors.Is(err, errBoom) {
		t.Fatal("truncate")
	}
}

func TestOpenResumeError(t *testing.T) {
	root := workspace(t, "open-resume")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	id := store.StoreID()
	store.Close()
	failNthTruncate(t, 2)
	if _, err := Open(root, testConfig(), &id); !errors.Is(err, errBoom) {
		t.Fatal("resume")
	}
}

func TestOpenSyncDirError(t *testing.T) {
	root := workspace(t, "open-syncdir")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	id := store.StoreID()
	store.Close()
	old := syncDirectory
	syncDirectory = func(string) error { return errBoom }
	t.Cleanup(func() { syncDirectory = old })
	if _, err := Open(root, testConfig(), &id); !errors.Is(err, errBoom) {
		t.Fatal("syncDir")
	}
}

func TestCheckpointTxOpen(t *testing.T) {
	root := workspace(t, "checkpoint-tx")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := store.Begin(); err != nil {
		t.Fatal(err)
	}
	if _, err := store.Checkpoint(); !errors.Is(err, ErrState) {
		t.Fatal("tx open")
	}
}

func TestCheckpointFlushError(t *testing.T) {
	root := workspace(t, "checkpoint-flush")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	tx, _ := store.Begin()
	if _, err := tx.Allocate(); err != nil {
		t.Fatal(err)
	}
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	breakFileWriteAt(t)
	if _, err := store.Checkpoint(); !errors.Is(err, errBoom) {
		t.Fatal("flush")
	}
}

func TestCheckpointSyncError(t *testing.T) {
	root := workspace(t, "checkpoint-sync")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	tx, _ := store.Begin()
	if _, err := tx.Allocate(); err != nil {
		t.Fatal(err)
	}
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	failNthSync(t, 3)
	if _, err := store.Checkpoint(); !errors.Is(err, errBoom) {
		t.Fatal("sync")
	}
}

func TestCheckpointRecycleError(t *testing.T) {
	root := workspace(t, "checkpoint-recycle")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	filler := make([]byte, 1<<20-96)
	if _, err := store.log.append(KindPage, 0, 0, filler); err != nil {
		t.Fatal(err)
	}
	if _, err := store.log.append(KindPage, 0, 0, []byte{1}); err != nil {
		t.Fatal(err)
	}
	breakRemove(t)
	if _, err := store.Checkpoint(); !errors.Is(err, errBoom) {
		t.Fatal("recycle")
	}
}

func TestTxDoneErrors(t *testing.T) {
	root := workspace(t, "tx-done")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	tx, _ := store.Begin()
	page, err := tx.Allocate()
	if err != nil {
		t.Fatal(err)
	}
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	if _, err := tx.Allocate(); !errors.Is(err, ErrState) {
		t.Fatal("done allocate")
	}
	if err := tx.Free(page); !errors.Is(err, ErrState) {
		t.Fatal("done free")
	}
}

func TestTxEnsurePage0Error(t *testing.T) {
	root := workspace(t, "tx-page0")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	tx, _ := store.Begin()
	delete(store.pager.frames, 0)
	breakFileReadAt(t)
	if _, err := tx.Allocate(); !errors.Is(err, errBoom) {
		t.Fatal("ensure page0")
	}
}

func TestTxFreePageReadError(t *testing.T) {
	root := workspace(t, "tx-free-read")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	tx, _ := store.Begin()
	page, err := tx.Allocate()
	if err != nil {
		t.Fatal(err)
	}
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	if _, err := store.Flush(); err != nil {
		t.Fatal(err)
	}
	tx, _ = store.Begin()
	if err := tx.Free(page); err != nil {
		t.Fatal(err)
	}
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	tx, _ = store.Begin()
	delete(store.pager.frames, page)
	breakFileReadAt(t)
	if _, err := tx.Allocate(); !errors.Is(err, errBoom) {
		t.Fatalf("free page read: %v", err)
	}
}

func TestFreeBounds(t *testing.T) {
	root := workspace(t, "free-bounds")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	tx, _ := store.Begin()
	if err := tx.Free(0); !errors.Is(err, ErrCorrupt) {
		t.Fatal("free 0")
	}
	if err := tx.Free(99); !errors.Is(err, ErrCorrupt) {
		t.Fatal("free 99")
	}
}

func TestFreeEnsurePage0Error(t *testing.T) {
	root := workspace(t, "free-page0")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	store.pageCount = 2
	tx, _ := store.Begin()
	delete(store.pager.frames, 0)
	breakFileReadAt(t)
	if err := tx.Free(1); !errors.Is(err, errBoom) {
		t.Fatal("free page0")
	}
}

func TestCommitBaseReadError(t *testing.T) {
	root := workspace(t, "commit-read")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	tx, _ := store.Begin()
	page, _ := tx.Allocate()
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	if _, err := store.Flush(); err != nil {
		t.Fatal(err)
	}
	tx, _ = store.Begin()
	if _, err := tx.Get(page); err != nil {
		t.Fatal(err)
	}
	delete(store.pager.frames, page)
	breakFileReadAt(t)
	if _, err := tx.Commit(); !errors.Is(err, errBoom) {
		t.Fatalf("base read: %v", err)
	}
}

func TestCommitAppendError(t *testing.T) {
	root := workspace(t, "commit-append")
	store, _ := Open(root, testConfig(), nil)
	tx, _ := store.Begin()
	tx.Allocate()
	breakFileWriteAt(t)
	if _, err := tx.Commit(); !errors.Is(err, errBoom) {
		t.Fatal("append")
	}
}

func TestCommitSyncError(t *testing.T) {
	root := workspace(t, "commit-sync")
	store, _ := Open(root, testConfig(), nil)
	tx, _ := store.Begin()
	tx.Allocate()
	breakFileSync(t)
	if _, err := tx.Commit(); !errors.Is(err, errBoom) {
		t.Fatal("sync")
	}
}

func TestCommitPagerWriteError(t *testing.T) {
	root := workspace(t, "commit-pager")
	store, _ := Open(root, testConfig(), nil)
	store.pager.maxPages = 1
	tx, _ := store.Begin()
	tx.Allocate()
	tx.Allocate()
	failNthWriteAt(t, 5)
	if _, err := tx.Commit(); !errors.Is(err, errBoom) {
		t.Fatal("pager write")
	}
}

func TestAutoCheckpointError(t *testing.T) {
	root := workspace(t, "auto-error")
	auto := uint64(1)
	config := testConfig()
	config.AutoCheckpointBytes = &auto
	store, _ := Open(root, config, nil)
	tx, _ := store.Begin()
	tx.Allocate()
	tx.Allocate()
	failNthWriteAt(t, 5)
	if _, err := tx.Commit(); !errors.Is(err, errBoom) {
		t.Fatal("auto checkpoint")
	}
}

func TestOpenDataCorrupt(t *testing.T) {
	root := workspace(t, "data-corrupt")
	header, _ := encodePage0(Page0Header{PageSize: 512, PageCount: 1, SegmentSize: 1 << 20})
	buf := make([]byte, 512)
	copy(buf, header)
	buf[0] ^= 0xFF
	osWriteFile(filepath.Join(root, "store.data"), buf, 0o644)
	if _, err := Open(root, testConfig(), nil); !errors.Is(err, ErrFormat) {
		t.Fatal("页 0 解码")
	}
}

func TestOpenDataSyncError(t *testing.T) {
	root := workspace(t, "data-sync")
	breakFileSync(t)
	if _, err := Open(root, testConfig(), nil); !errors.Is(err, errBoom) {
		t.Fatal("数据 sync")
	}
}

func TestOpenDataDirSyncError(t *testing.T) {
	root := workspace(t, "data-dirsync")
	old := syncDirectory
	syncDirectory = func(string) error { return errBoom }
	t.Cleanup(func() { syncDirectory = old })
	if _, err := Open(root, testConfig(), nil); !errors.Is(err, errBoom) {
		t.Fatal("目录 sync")
	}
}

func TestPagerBranches(t *testing.T) {
	root := workspace(t, "pager-min")
	dataPath := filepath.Join(root, "store.data")
	osWriteFile(dataPath, make([]byte, 70*512), 0o644)
	log := mustOpenLog(t, root)
	p, err := openPager(dataPath, 512, 1024)
	if err != nil {
		t.Fatal(err)
	}
	if p.maxPages != 64 {
		t.Fatalf("maxPages = %d", p.maxPages)
	}
	p.maxPages = 0
	p.frames[1] = &frame{data: make([]byte, 512), dirty: true}
	p.order.PushBack(uint32(1))
	breakFileWriteAt(t)
	if err := p.evict(log); !errors.Is(err, errBoom) {
		t.Fatalf("evict error: %v", err)
	}
	p.maxPages = 64
	p.close()
	log.close()
}

func TestPagerReadEvictError(t *testing.T) {
	root := workspace(t, "pager-read-evict")
	dataPath := filepath.Join(root, "store.data")
	osWriteFile(dataPath, make([]byte, 3*512), 0o644)
	log := mustOpenLog(t, root)
	p, _ := openPager(dataPath, 512, 1<<20)
	p.maxPages = 1
	p.frames[0] = &frame{data: make([]byte, 512), dirty: true}
	p.order.PushBack(uint32(0))
	breakFileWriteAt(t)
	if _, err := p.read(log, 2); !errors.Is(err, errBoom) {
		t.Fatalf("read evict: %v", err)
	}
}

func TestPagerFlushSyncError(t *testing.T) {
	root := workspace(t, "pager-flush-sync")
	dataPath := filepath.Join(root, "store.data")
	osWriteFile(dataPath, make([]byte, 2*512), 0o644)
	log := mustOpenLog(t, root)
	p, _ := openPager(dataPath, 512, 1<<20)
	p.write(log, 0, make([]byte, 512), 0)
	breakFileSync(t)
	if _, err := p.flush(log, true); !errors.Is(err, errBoom) {
		t.Fatal("sync")
	}
	p.close()
	log.close()
}

func TestPagerPersistSyncError(t *testing.T) {
	root := workspace(t, "pager-persist-sync")
	dataPath := filepath.Join(root, "store.data")
	osWriteFile(dataPath, make([]byte, 512), 0o644)
	log := mustOpenLog(t, root)
	p, _ := openPager(dataPath, 512, 1<<20)
	p.write(log, 0, make([]byte, 512), log.nextLSN+1)
	breakFileSync(t)
	if _, err := p.flush(log, false); !errors.Is(err, errBoom) {
		t.Fatal("persist sync")
	}
	p.close()
	log.close()
}

func TestCreateSegmentEncodeError(t *testing.T) {
	root := workspace(t, "segment-encode")
	dir := filepath.Join(root, "wal")
	osMkdirAll(dir, 0o755)
	if err := createSegment(dir, 0, 1000, 1<<20, [StoreIDSize]byte{}, 1); !errors.Is(err, ErrSize) {
		t.Fatal(err)
	}
}

func TestCreateSegmentSyncError(t *testing.T) {
	root := workspace(t, "segment-sync")
	dir := filepath.Join(root, "wal")
	osMkdirAll(dir, 0o755)
	breakFileSync(t)
	if err := createSegment(dir, 0, 512, 1<<20, [StoreIDSize]byte{}, 1); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
}

func TestCreateSegmentCloseError(t *testing.T) {
	root := workspace(t, "segment-close")
	dir := filepath.Join(root, "wal")
	osMkdirAll(dir, 0o755)
	breakFileClose(t)
	if err := createSegment(dir, 0, 512, 1<<20, [StoreIDSize]byte{}, 1); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
}

func TestLogCreateSegmentError(t *testing.T) {
	root := workspace(t, "log-create")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	id := store.StoreID()
	store.Close()
	os.RemoveAll(filepath.Join(root, "wal"))
	breakOpenFile(t)
	if _, err := Open(root, testConfig(), &id); !errors.Is(err, errBoom) {
		t.Fatal("create segment")
	}
}

func TestReaderPadding(t *testing.T) {
	walDir := emptyWAL(t, "rd-padding")
	record := encodeRecord(KindPage, 0, 0, make([]byte, 8+512))
	payload := append(append([]byte(nil), record...), make([]byte, 64)...)
	writeRaw(t, walDir, payload)
	scan, err := readerScan(t, walDir, 0, [StoreIDSize]byte{})
	if err != nil || scan.Torn || len(scan.Records) != 1 {
		t.Fatalf("padding: %+v %v", scan, err)
	}
}

func TestCommitRecordError(t *testing.T) {
	root := workspace(t, "commit-record")
	store, _ := Open(root, testConfig(), nil)
	tx, _ := store.Begin()
	tx.Allocate()
	failNthWriteAt(t, 3)
	if _, err := tx.Commit(); !errors.Is(err, errBoom) {
		t.Fatal("commit record")
	}
}
