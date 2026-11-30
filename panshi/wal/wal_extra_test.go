// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package wal

import (
	"encoding/binary"
	"errors"
	"os"
	"path/filepath"
	"testing"
	"time"
)

func mustOpenLog(t *testing.T, root string) *walLog {
	t.Helper()
	log, err := openWalLog(filepath.Join(root, "wal"), 512, 1<<20, [StoreIDSize]byte{}, 1)
	if err != nil {
		t.Fatal(err)
	}
	return log
}

func emptyWAL(t *testing.T, name string) string {
	t.Helper()
	root := workspace(t, name)
	log := mustOpenLog(t, root)
	if err := log.close(); err != nil {
		t.Fatal(err)
	}
	return filepath.Join(root, "wal")
}

func writeRaw(t *testing.T, walDir string, data []byte) {
	t.Helper()
	path := filepath.Join(walDir, segmentName(0))
	file, err := os.OpenFile(path, os.O_RDWR, 0o644)
	if err != nil {
		t.Fatal(err)
	}
	defer file.Close()
	if _, err := file.WriteAt(data, SegmentHeaderSize); err != nil {
		t.Fatal(err)
	}
}

func resealSegment(buf []byte) {
	binary.LittleEndian.PutUint32(buf[56:], crc32c(buf[:56]))
}

func TestFormatCoverage(t *testing.T) {
	if got := (&Error{Kind: ErrFormat, Msg: "x"}).Error(); got != "wal: format: x" {
		t.Fatalf("Error() = %s", got)
	}
	if cfg := DefaultConfig(); cfg.PageSize != DefaultPageSize || cfg.AutoCheckpointBytes == nil {
		t.Fatal("默认配置不符")
	}
	bad := DefaultConfig()
	bad.PoolBytes = 0
	if !errors.Is(bad.validate(), ErrSize) {
		t.Fatal("pool_bytes 校验")
	}
	zero := uint64(0)
	bad = DefaultConfig()
	bad.AutoCheckpointBytes = &zero
	if !errors.Is(bad.validate(), ErrSize) {
		t.Fatal("auto_checkpoint 校验")
	}
	if _, ok := parseSegmentName("bad"); ok {
		t.Fatal("非法段名")
	}
	if _, ok := parseSegmentName("000000000000000G.wal"); ok {
		t.Fatal("非法十六进制")
	}
	if align(9) != 16 {
		t.Fatal("align")
	}

	header := SegmentHeader{SegmentSize: 1 << 20, PageSize: 4096}
	blob, err := encodeSegmentHeader(header)
	if err != nil {
		t.Fatal(err)
	}
	badPage := header
	badPage.PageSize = 1000
	if _, err := encodeSegmentHeader(badPage); !errors.Is(err, ErrSize) {
		t.Fatal("页大小")
	}
	if err := validateSegmentSize(1<<20, 3000); !errors.Is(err, ErrSize) {
		t.Fatal("段页整数倍")
	}
	if _, err := decodeSegmentHeader(blob[:10]); !errors.Is(err, ErrFormat) {
		t.Fatal("段头长度")
	}
	cases := []func([]byte){
		func(buf []byte) { buf[0] ^= 0xFF },
		func(buf []byte) { binary.LittleEndian.PutUint16(buf[4:], FormatVersion+1) },
		func(buf []byte) { binary.LittleEndian.PutUint16(buf[6:], 32) },
		func(buf []byte) { binary.LittleEndian.PutUint64(buf[24:], 1) },
		func(buf []byte) { buf[20] ^= 0xFF },
	}
	for index, mutate := range cases {
		buf := append([]byte(nil), blob...)
		mutate(buf)
		if index == 3 {
			resealSegment(buf)
		}
		if _, err := decodeSegmentHeader(buf); !errors.Is(err, ErrFormat) {
			t.Fatalf("段头错误 %d 未识别", index)
		}
	}

	page := Page0Header{PageSize: 4096, SegmentSize: 1 << 20}
	pageBlob, err := encodePage0(page)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := decodePage0(pageBlob[:10]); !errors.Is(err, ErrFormat) {
		t.Fatal("页 0 长度")
	}
	for index, mutate := range []func([]byte){
		func(buf []byte) { buf[0] ^= 0xFF },
		func(buf []byte) { binary.LittleEndian.PutUint16(buf[4:], FormatVersion+1) },
		func(buf []byte) { buf[20] ^= 0xFF },
	} {
		buf := append([]byte(nil), pageBlob...)
		mutate(buf)
		if index != 2 {
			resealSegment(buf)
		}
		if _, err := decodePage0(buf); !errors.Is(err, ErrFormat) {
			t.Fatalf("页 0 错误 %d 未识别", index)
		}
	}

	record := encodeRecord(KindPage, 0, 0, []byte{1, 2, 3})
	if _, _, err := decodeRecord(record[:10]); !errors.Is(err, ErrFormat) {
		t.Fatal("记录长度")
	}
	if _, _, err := decodeRecord(record[:RecordHeaderSize]); !errors.Is(err, ErrFormat) {
		t.Fatal("记录越界")
	}
	buf := append([]byte(nil), record...)
	binary.LittleEndian.PutUint32(buf[28:], 0)
	binary.LittleEndian.PutUint32(buf[4:], 0)
	binary.LittleEndian.PutUint32(buf[4:], crc32c(buf[:RecordHeaderSize+3]))
	if _, _, err := decodeRecord(buf); !errors.Is(err, ErrFormat) {
		t.Fatal("载荷长度")
	}
	buf = append([]byte(nil), record...)
	buf[32] ^= 0xFF
	if _, _, err := decodeRecord(buf); !errors.Is(err, ErrFormat) {
		t.Fatal("记录 CRC")
	}
}

func TestLogCoverage(t *testing.T) {
	root := workspace(t, "log-corrupt")
	if err := os.MkdirAll(filepath.Join(root, "wal"), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(root, "wal", segmentName(0)), []byte{0, 1, 2}, 0o644); err != nil {
		t.Fatal(err)
	}
	if _, err := openWalLog(filepath.Join(root, "wal"), 512, 1<<20, [StoreIDSize]byte{}, 1); !errors.Is(err, ErrCorrupt) {
		t.Fatal("短段头")
	}

	root = workspace(t, "log-rotate")
	log := mustOpenLog(t, root)
	payload := make([]byte, 1<<20-64-32)
	first, err := log.append(KindPage, 0, 0, payload)
	if err != nil {
		t.Fatal(err)
	}
	if log.nextLSN != 1<<20 {
		t.Fatalf("next = %d", log.nextLSN)
	}
	if _, err := log.append(KindPage, first, first, []byte{1}); err != nil {
		t.Fatal(err)
	}
	if log.segno != 1 {
		t.Fatal("未轮转")
	}
	if _, err := log.append(KindPage, first, first, make([]byte, 1<<20)); !errors.Is(err, ErrSize) {
		t.Fatal("超大记录")
	}
	if _, err := log.recycle(9); !errors.Is(err, ErrState) {
		t.Fatal("回收越界")
	}
	if removed, err := log.recycle(1); err != nil || removed != 1 {
		t.Fatalf("回收: %d %v", removed, err)
	}
	if log.oldestLSN() != 1<<20 {
		t.Fatal("oldest")
	}
	if err := log.resume(64); err != nil {
		t.Fatal(err)
	}
	if err := log.resume(1 << 20); err != nil {
		t.Fatal(err)
	}
	if log.nextLSN != 1<<20+SegmentHeaderSize {
		t.Fatalf("边界复位: %d", log.nextLSN)
	}
	if err := log.close(); err != nil {
		t.Fatal(err)
	}
	if err := log.close(); err != nil {
		t.Fatal(err)
	}

	dir := filepath.Join(root, "wal")
	os.Mkdir(filepath.Join(dir, "nested"), 0o755)
	os.WriteFile(filepath.Join(dir, "notes.txt"), []byte("x"), 0o644)
	segments, err := listSegments(dir)
	if err != nil || len(segments) != 2 {
		t.Fatalf("列表: %v %v", segments, err)
	}
	if segments, err := listSegments(filepath.Join(root, "missing")); err != nil || len(segments) != 0 {
		t.Fatal("缺失目录")
	}
	if err := createSegment(dir, 2, 512, 1<<20, [StoreIDSize]byte{}, 1); err != nil {
		t.Fatal(err)
	}
	if err := createSegment(dir, 2, 512, 1<<20, [StoreIDSize]byte{}, 1); err == nil {
		t.Fatal("重复建段未报错")
	}
}

func TestReaderCoverage(t *testing.T) {
	walDir := emptyWAL(t, "reader-empty")
	reader, err := NewWalReader(walDir, 512, 1<<20, [StoreIDSize]byte{})
	if err != nil {
		t.Fatal(err)
	}
	if scan, err := reader.Scan(0); err != nil || scan.EndLSN != SegmentHeaderSize {
		t.Fatalf("空日志: %+v %v", scan, err)
	}
	if _, err := NewWalReader(walDir, 1000, 1<<20, [StoreIDSize]byte{}); !errors.Is(err, ErrSize) {
		t.Fatal("扫描器参数")
	}

	walDir = emptyWAL(t, "reader-torn")
	writeRaw(t, walDir, encodeRecord(KindPage, 0, 0, make([]byte, 8+512)))
	scan, err := readerScan(t, walDir, 0, [StoreIDSize]byte{})
	if err != nil || len(scan.Batches) != 0 {
		t.Fatal("未提交批次")
	}

	walDir = emptyWAL(t, "reader-bad-crc")
	bad := encodeRecord(KindPage, 0, 0, make([]byte, 8+512))
	bad[40] ^= 0xFF
	writeRaw(t, walDir, bad)
	scan, _ = readerScan(t, walDir, 0, [StoreIDSize]byte{})
	if !scan.Torn {
		t.Fatal("CRC 未识别")
	}

	walDir = emptyWAL(t, "reader-orphan")
	writeRaw(t, walDir, encodeRecord(KindCommit, 0, 64, uint32LE(1)))
	if _, err := readerScan(t, walDir, 0, [StoreIDSize]byte{}); !errors.Is(err, ErrCorrupt) {
		t.Fatal("孤立提交")
	}

	walDir = emptyWAL(t, "reader-short")
	os.WriteFile(filepath.Join(walDir, segmentName(0)), []byte{0, 1, 2}, 0o644)
	scan, _ = readerScan(t, walDir, 0, [StoreIDSize]byte{})
	if !scan.Torn || scan.Reason != "段头不完整" {
		t.Fatal("短段头")
	}

	walDir = emptyWAL(t, "reader-header")
	path := filepath.Join(walDir, segmentName(0))
	data, _ := os.ReadFile(path)
	data[0] ^= 0xFF
	os.WriteFile(path, data, 0o644)
	if _, err := readerScan(t, walDir, 0, [StoreIDSize]byte{}); !errors.Is(err, ErrFormat) {
		t.Fatal("magic")
	}
	data[0] ^= 0xFF
	binary.LittleEndian.PutUint16(data[4:], FormatVersion+1)
	os.WriteFile(path, data, 0o644)
	if _, err := readerScan(t, walDir, 0, [StoreIDSize]byte{}); !errors.Is(err, ErrFormat) {
		t.Fatal("版本")
	}
}

func readerScan(t *testing.T, walDir string, from uint64, storeID [StoreIDSize]byte) (WalScan, error) {
	t.Helper()
	reader, err := NewWalReader(walDir, 512, 1<<20, storeID)
	if err != nil {
		t.Fatal(err)
	}
	return reader.Scan(from)
}

func TestPagerCoverage(t *testing.T) {
	root := workspace(t, "pager")
	dataPath := filepath.Join(root, "store.data")
	buf := make([]byte, 70*512)
	for index := 0; index < 70; index++ {
		for offset := 0; offset < 512; offset++ {
			buf[index*512+offset] = byte(index)
		}
	}
	if err := os.WriteFile(dataPath, buf, 0o644); err != nil {
		t.Fatal(err)
	}
	log := mustOpenLog(t, root)
	p, err := openPager(dataPath, 512, 64*512)
	if err != nil {
		t.Fatal(err)
	}
	if err := p.ensureCrcs(70); err != nil {
		t.Fatal(err)
	}
	if _, err := openPager(dataPath, 512, 0); !errors.Is(err, ErrSize) {
		t.Fatal("池大小")
	}
	if _, err := p.read(log, 0); err != nil {
		t.Fatal(err)
	}
	if _, err := p.read(log, 0); err != nil {
		t.Fatal(err)
	}
	if _, err := p.read(log, 99); !errors.Is(err, ErrCorrupt) {
		t.Fatal("越界读")
	}
	if err := p.write(log, 1, []byte{1}, 0); !errors.Is(err, ErrSize) {
		t.Fatal("写入长度")
	}
	if err := p.replayWrite(1, []byte{1}); !errors.Is(err, ErrSize) {
		t.Fatal("恢复长度")
	}
	if _, err := p.flush(log, false); err != nil {
		t.Fatal(err)
	}
	if _, err := p.flush(log, true); err != nil {
		t.Fatal(err)
	}
	if runs := p.runs(nil); len(runs) != 0 {
		t.Fatal("空 runs")
	}
	if runs := p.runs([]uint32{1, 2, 3, 7}); len(runs) != 2 {
		t.Fatal("拆分 runs")
	}
	for pgno := 0; pgno < 70; pgno++ {
		if _, err := p.read(log, uint32(pgno)); err != nil {
			t.Fatal(err)
		}
	}
	if p.cachedPages() > p.maxPages {
		t.Fatal("淘汰未生效")
	}
	if err := p.persistRun(log, []uint32{99}); err != nil {
		t.Fatal(err)
	}
	if err := p.replayWrite(0, make([]byte, 512)); err != nil {
		t.Fatal(err)
	}
	if err := p.truncatePages(3); err != nil {
		t.Fatal(err)
	}
	if p.dirtyPages() != 0 {
		t.Fatal("脏页")
	}
	if err := p.close(); err != nil {
		t.Fatal(err)
	}
	if err := log.close(); err != nil {
		t.Fatal(err)
	}
}

func TestStoreCoverage(t *testing.T) {
	root := workspace(t, "store")
	storeID := [StoreIDSize]byte{9, 9, 9}
	store, err := Open(root, testConfig(), &storeID)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := store.Get(0); !errors.Is(err, ErrCorrupt) {
		t.Fatal("页 0")
	}
	if _, err := store.Get(9); !errors.Is(err, ErrCorrupt) {
		t.Fatal("越界")
	}
	tx, err := store.Begin()
	if err != nil {
		t.Fatal(err)
	}
	if _, err := store.Begin(); !errors.Is(err, ErrState) {
		t.Fatal("重复事务")
	}
	if _, err := tx.Get(0); !errors.Is(err, ErrCorrupt) {
		t.Fatal("事务页 0")
	}
	if _, err := tx.Get(9); !errors.Is(err, ErrCorrupt) {
		t.Fatal("事务越界")
	}
	page, err := tx.Allocate()
	if err != nil {
		t.Fatal(err)
	}
	if err := tx.Free(page); err != nil {
		t.Fatal(err)
	}
	if _, err := tx.Get(page); !errors.Is(err, ErrState) {
		t.Fatal("读已释放页")
	}
	if err := tx.Free(page); !errors.Is(err, ErrState) {
		t.Fatal("重复释放")
	}
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	if _, err := tx.Commit(); !errors.Is(err, ErrState) {
		t.Fatal("重复提交")
	}
	if tx, err = store.Begin(); err != nil {
		t.Fatal(err)
	}
	before := store.Stats().NextLSN
	if lsn, err := tx.Commit(); err != nil || lsn != before {
		t.Fatalf("空事务: %d %v", lsn, err)
	}
	if _, err := store.Flush(); err != nil {
		t.Fatal(err)
	}
	tx, _ = store.Begin()
	if _, err := store.Checkpoint(); !errors.Is(err, ErrState) {
		t.Fatal("事务中 checkpoint")
	}
	tx.Rollback()
	if _, err := store.Checkpoint(); err != nil {
		t.Fatal(err)
	}
	if err := store.Close(); err != nil {
		t.Fatal(err)
	}
	if err := store.Close(); err != nil {
		t.Fatal(err)
	}
}

func TestOpenDataCoverage(t *testing.T) {
	root := workspace(t, "open-short")
	os.WriteFile(filepath.Join(root, "store.data"), []byte{1, 2, 3}, 0o644)
	if _, err := Open(root, testConfig(), nil); !errors.Is(err, ErrCorrupt) {
		t.Fatal("短数据文件")
	}

	root = workspace(t, "open-orphan")
	os.Mkdir(filepath.Join(root, "wal"), 0o755)
	if err := createSegment(filepath.Join(root, "wal"), 0, 512, 1<<20, [StoreIDSize]byte{}, 1); err != nil {
		t.Fatal(err)
	}
	if _, err := Open(root, testConfig(), nil); !errors.Is(err, ErrCorrupt) {
		t.Fatal("孤儿 WAL")
	}

	root = workspace(t, "open-mismatch")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	storeID := store.StoreID()
	store.Close()
	if _, err := Open(root, StoreConfig{PageSize: 1024, SegmentSize: 1 << 20, PoolBytes: 1, Sync: true}, nil); !errors.Is(err, ErrFormat) {
		t.Fatal("页大小不一致")
	}
	if _, err := Open(root, StoreConfig{PageSize: 512, SegmentSize: 2 << 20, PoolBytes: 1, Sync: true}, nil); !errors.Is(err, ErrFormat) {
		t.Fatal("段大小不一致")
	}
	other := [StoreIDSize]byte{1}
	if _, err := Open(root, testConfig(), &other); !errors.Is(err, ErrFormat) {
		t.Fatal("store_id 不一致")
	}
	path := filepath.Join(root, "store.data")
	data, _ := os.ReadFile(path)
	os.WriteFile(path, data[:100], 0o644)
	if _, err := Open(root, testConfig(), nil); !errors.Is(err, ErrCorrupt) {
		t.Fatal("不足一页")
	}
	_ = storeID
}

func TestAutoCheckpoint(t *testing.T) {
	root := workspace(t, "auto")
	auto := uint64(2048)
	config := testConfig()
	config.AutoCheckpointBytes = &auto
	store, err := Open(root, config, nil)
	if err != nil {
		t.Fatal(err)
	}
	for index := 0; index < 8; index++ {
		tx, err := store.Begin()
		if err != nil {
			t.Fatal(err)
		}
		page, err := tx.Allocate()
		if err != nil {
			t.Fatal(err)
		}
		fill(mustGet(t, tx, page), byte(index+1))
		if _, err := tx.Commit(); err != nil {
			t.Fatal(err)
		}
	}
	deadline := time.Now().Add(2 * time.Second)
	for store.Stats().CheckpointLSN == 0 && time.Now().Before(deadline) {
		time.Sleep(10 * time.Millisecond)
	}
	if store.Stats().CheckpointLSN == 0 {
		t.Fatal("自动 checkpoint 未触发")
	}
	store.mu.Lock()
	if _, err := store.backgroundCheckpointLocked(0); err != nil {
		store.mu.Unlock()
		t.Fatal(err)
	}
	store.mu.Unlock()
	if err := store.Close(); err != nil {
		t.Fatal(err)
	}
}

func TestFreeListCorruption(t *testing.T) {
	root := workspace(t, "free-corrupt")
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
	if _, err := store.Checkpoint(); err != nil {
		t.Fatal(err)
	}
	store.Close()

	path := filepath.Join(root, "store.data")
	data, _ := os.ReadFile(path)
	header, _ := decodePage0(data[:Page0HeaderSize])
	header.FreeHead = 99
	raw, _ := encodePage0(header)
	copy(data[:Page0HeaderSize], raw)
	os.WriteFile(path, data, 0o644)

	store, err = Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	tx, _ = store.Begin()
	if _, err := tx.Allocate(); !errors.Is(err, ErrCorrupt) {
		t.Fatal("空闲页损坏")
	}
	tx.Rollback()
	store.Close()
}

func TestCloseWithTx(t *testing.T) {
	root := workspace(t, "close-tx")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	tx, _ := store.Begin()
	if err := store.Close(); err != nil {
		t.Fatal(err)
	}
	if _, err := tx.Get(0); !errors.Is(err, ErrState) {
		t.Fatal("关闭后事务")
	}
}

func TestRollbackDiscard(t *testing.T) {
	root := workspace(t, "rollback")
	store, _ := Open(root, testConfig(), nil)
	tx, _ := store.Begin()
	page, _ := tx.Allocate()
	fill(mustGet(t, tx, page), 0x55)
	tx.Rollback()
	if store.PageCount() != 1 {
		t.Fatal("回滚改了页数")
	}
	if _, err := store.Get(page); !errors.Is(err, ErrCorrupt) {
		t.Fatal("回滚后读到页")
	}
	store.Close()
}

func TestCheckpointRedo(t *testing.T) {
	payload := encodeCheckpointPayload(1234, 7)
	if got := checkpointRedo(payload); got != 1234 {
		t.Fatalf("redo = %d", got)
	}
	if got := checkpointRedo(payload[:4]); got != 0 {
		t.Fatalf("短载荷 redo = %d", got)
	}
}
