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

func failNthReadDir(t *testing.T, nth int) {
	old := osReadDir
	count := 0
	osReadDir = func(path string) ([]os.DirEntry, error) {
		count++
		if count == nth {
			return nil, errBoom
		}
		return old(path)
	}
	t.Cleanup(func() { osReadDir = old })
}

func failNthOpenFile(t *testing.T, nth int) {
	old := osOpenFile
	count := 0
	osOpenFile = func(name string, flag int, perm os.FileMode) (*os.File, error) {
		count++
		if count == nth {
			return nil, errBoom
		}
		return old(name, flag, perm)
	}
	t.Cleanup(func() { osOpenFile = old })
}

func TestLogOpenValidation(t *testing.T) {
	root := workspace(t, "log-validate")
	if _, err := openWalLog(filepath.Join(root, "wal"), 1000, 1<<20, [StoreIDSize]byte{}, 1); !errors.Is(err, ErrSize) {
		t.Fatal(err)
	}
	if _, err := openWalLog(filepath.Join(root, "wal2"), 512, 3<<20, [StoreIDSize]byte{}, 1); !errors.Is(err, ErrSize) {
		t.Fatal(err)
	}
}

func TestLogOpenListError(t *testing.T) {
	root := workspace(t, "log-list-error")
	breakReadDir(t)
	if _, err := openWalLog(filepath.Join(root, "wal"), 512, 1<<20, [StoreIDSize]byte{}, 1); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
}

func TestLogOpenExisting(t *testing.T) {
	root := workspace(t, "log-existing")
	log := mustOpenLog(t, root)
	log.close()
	breakOpenFile(t)
	if _, err := openWalLog(filepath.Join(root, "wal"), 512, 1<<20, [StoreIDSize]byte{}, 1); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
}

func TestLogPadError(t *testing.T) {
	root := workspace(t, "log-pad-error")
	log := mustOpenLog(t, root)
	if _, err := log.append(KindPage, 0, 0, make([]byte, 600*1024)); err != nil {
		t.Fatal(err)
	}
	breakFileWriteAt(t)
	if _, err := log.append(KindPage, 0, 0, make([]byte, 600*1024)); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
}

func TestLogPadChunks(t *testing.T) {
	root := workspace(t, "log-pad-chunks")
	log, err := openWalLog(filepath.Join(root, "wal"), 512, 16<<20, [StoreIDSize]byte{}, 1)
	if err != nil {
		t.Fatal(err)
	}
	if err := log.padToSegmentEnd(); err != nil {
		t.Fatal(err)
	}
	if log.offset != 16<<20 {
		t.Fatalf("offset = %d", log.offset)
	}
	log.close()
}

func TestLogRecycleListError(t *testing.T) {
	root := workspace(t, "log-recycle-errors")
	log := mustOpenLog(t, root)
	log.append(KindPage, 0, 0, make([]byte, 1<<20-96))
	log.append(KindPage, 0, 0, []byte{1})
	log.close()
	breakReadDir(t)
	if _, err := log.recycle(1); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
}

func TestLogRecycleSecondListError(t *testing.T) {
	root := workspace(t, "log-recycle-second")
	log := mustOpenLog(t, root)
	log.append(KindPage, 0, 0, make([]byte, 1<<20-96))
	log.append(KindPage, 0, 0, []byte{1})
	failNthReadDir(t, 2)
	if _, err := log.recycle(1); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
}

func TestLogResumeListError(t *testing.T) {
	root := workspace(t, "log-resume-list")
	log := mustOpenLog(t, root)
	log.append(KindPage, 0, 0, []byte{1})
	breakReadDir(t)
	if err := log.resume(64); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
}

func TestLogResumeCloseError(t *testing.T) {
	root := workspace(t, "log-resume-close")
	log := mustOpenLog(t, root)
	breakFileClose(t)
	if err := log.resume(64); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
	log.file = nil
}

func TestLogResumeOpenError(t *testing.T) {
	root := workspace(t, "log-resume-open")
	log := mustOpenLog(t, root)
	log.close()
	breakOpenFile(t)
	if err := log.resume(64); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
}

func TestLogResumeSecondListError(t *testing.T) {
	root := workspace(t, "log-resume-second-list")
	log := mustOpenLog(t, root)
	failNthReadDir(t, 2)
	if err := log.resume(64); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
}

func TestLogRotateCreateError(t *testing.T) {
	root := workspace(t, "log-rotate-create")
	log := mustOpenLog(t, root)
	if _, err := log.append(KindPage, 0, 0, make([]byte, 1<<20-96)); err != nil {
		t.Fatal(err)
	}
	breakOpenFile(t)
	if _, err := log.append(KindPage, 0, 0, []byte{1}); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
}

func TestLogRotateOpenError(t *testing.T) {
	root := workspace(t, "log-rotate-open")
	log := mustOpenLog(t, root)
	if _, err := log.append(KindPage, 0, 0, make([]byte, 1<<20-96)); err != nil {
		t.Fatal(err)
	}
	failNthOpenFile(t, 2)
	if _, err := log.append(KindPage, 0, 0, []byte{1}); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
}

func TestCreateSegmentErrors(t *testing.T) {
	root := workspace(t, "segment")
	dir := filepath.Join(root, "wal")
	os.MkdirAll(dir, 0o755)
	if err := createSegment(dir, 0, 1000, 1<<20, [StoreIDSize]byte{}, 1); !errors.Is(err, ErrSize) {
		t.Fatal(err)
	}
	breakFileSync(t)
	if err := createSegment(dir, 1, 512, 1<<20, [StoreIDSize]byte{}, 1); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
	osRemove(filepath.Join(dir, segmentName(1)))
	breakFileClose(t)
	if err := createSegment(dir, 2, 512, 1<<20, [StoreIDSize]byte{}, 1); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
}

func TestReaderBranches(t *testing.T) {
	walDir := emptyWAL(t, "rd-branches")
	reader, err := NewWalReader(walDir, 512, 1<<20, [StoreIDSize]byte{})
	if err != nil {
		t.Fatal(err)
	}
	if scan, err := reader.Scan(0); err != nil || scan.EndLSN != SegmentHeaderSize {
		t.Fatal("空日志")
	}
	if _, err := NewWalReader(walDir, 1000, 1<<20, [StoreIDSize]byte{}); !errors.Is(err, ErrSize) {
		t.Fatal("页大小")
	}
	if _, err := NewWalReader(walDir, 512, 3<<20, [StoreIDSize]byte{}); !errors.Is(err, ErrSize) {
		t.Fatal("段大小")
	}

	writeRaw(t, walDir, encodeRecord(KindPage, 0, 0, make([]byte, 8+512)))
	scan, err := reader.Scan(0)
	if err != nil || len(scan.Batches) != 0 {
		t.Fatal("未提交")
	}
	if scan.Records[0].TotalLen() == 0 {
		t.Fatal("TotalLen")
	}

	purged := filepath.Join(workspace(t, "rd-purged"), "wal")
	os.MkdirAll(purged, 0o755)
	if err := createSegment(purged, 1, 512, 1<<20, [StoreIDSize]byte{}, 1); err != nil {
		t.Fatal(err)
	}
	if _, err := readerScan(t, purged, 1, [StoreIDSize]byte{}); !errors.Is(err, ErrPurged) {
		t.Fatal("Purged")
	}

	gap := filepath.Join(workspace(t, "rd-gap"), "wal")
	os.MkdirAll(gap, 0o755)
	for segno := uint64(0); segno < 3; segno++ {
		if err := createSegment(gap, segno, 512, 1<<20, [StoreIDSize]byte{}, 1); err != nil {
			t.Fatal(err)
		}
	}
	osRemove(filepath.Join(gap, segmentName(1)))
	if _, err := readerScan(t, gap, 0, [StoreIDSize]byte{}); !errors.Is(err, ErrCorrupt) {
		t.Fatal("gap")
	}

	short := emptyWAL(t, "rd-short")
	osWriteFile(filepath.Join(short, segmentName(0)), []byte{1, 2, 3}, 0o644)
	scan, _ = readerScan(t, short, 0, [StoreIDSize]byte{})
	if !scan.Torn {
		t.Fatal("短段头")
	}

	length := emptyWAL(t, "rd-length")
	writeRaw(t, length, append(uint32LE(10), make([]byte, 28)...))
	scan, _ = readerScan(t, length, 0, [StoreIDSize]byte{})
	if !scan.Torn {
		t.Fatal("记录长度")
	}

	kind := emptyWAL(t, "rd-kind")
	writeRaw(t, kind, encodeRecord(9, 0, 0, nil))
	scan, _ = readerScan(t, kind, 0, [StoreIDSize]byte{})
	if !scan.Torn {
		t.Fatal("未知类型")
	}

	batch := emptyWAL(t, "rd-batch")
	writeRaw(t, batch, encodeRecord(KindPage, 0, 72, make([]byte, 8+512)))
	scan, _ = readerScan(t, batch, 0, [StoreIDSize]byte{})
	if !scan.Torn {
		t.Fatal("批次起点")
	}

	checkpoint := emptyWAL(t, "rd-checkpoint")
	writeRaw(t, checkpoint, encodeRecord(KindCheckpoint, 0, 64, encodeCheckpointPayload(0, 1)))
	scan, _ = readerScan(t, checkpoint, 0, [StoreIDSize]byte{})
	if !scan.Torn {
		t.Fatal("checkpoint")
	}

	checkpoint_batch := emptyWAL(t, "rd-checkpoint-batch")
	writeRaw(t, checkpoint_batch, encodeRecord(KindCheckpoint, 0, 64, encodeCheckpointPayload(0, 1)))
	scan, _ = readerScan(t, checkpoint_batch, 0, [StoreIDSize]byte{})
	if !scan.Torn || scan.Reason != "checkpoint 不是独立记录" {
		t.Fatalf("checkpoint 批次: %+v", scan)
	}

	chain := emptyWAL(t, "rd-chain")
	first := encodeRecord(KindPage, 0, 0, make([]byte, 8+512))
	second := encodeRecord(KindPage, 999, 0, make([]byte, 8+512))
	writeRaw(t, chain, append(first, second...))
	scan, _ = readerScan(t, chain, 0, [StoreIDSize]byte{})
	if !scan.Torn {
		t.Fatal("链断")
	}

	emptyFirst := filepath.Join(workspace(t, "rd-empty-first"), "wal")
	os.MkdirAll(emptyFirst, 0o755)
	for segno := uint64(0); segno < 2; segno++ {
		if err := createSegment(emptyFirst, segno, 512, 1<<20, [StoreIDSize]byte{}, 1); err != nil {
			t.Fatal(err)
		}
	}
	osMkdirAll(filepath.Join(emptyFirst, "nested"), 0o755)
	osWriteFile(filepath.Join(emptyFirst, "notes.txt"), []byte("x"), 0o644)
	scan, _ = readerScan(t, emptyFirst, 0, [StoreIDSize]byte{})
	if !scan.Torn || scan.Reason != "空段之后还有段" {
		t.Fatal("空段")
	}
}

func TestReaderIdentity(t *testing.T) {
	cases := []struct {
		name   string
		mutate func([]byte)
	}{
		{"segno", func(buf []byte) { binary.LittleEndian.PutUint64(buf[8:], 1) }},
		{"page", func(buf []byte) { binary.LittleEndian.PutUint32(buf[36:], 1024) }},
		{"segment", func(buf []byte) { binary.LittleEndian.PutUint32(buf[32:], 2<<20) }},
		{"store", func(buf []byte) { buf[40] ^= 0xFF }},
	}
	for _, c := range cases {
		walDir := emptyWAL(t, "rd-identity-"+c.name)
		path := filepath.Join(walDir, segmentName(0))
		data, _ := os.ReadFile(path)
		c.mutate(data)
		os.WriteFile(path, data, 0o644)
		if _, err := readerScan(t, walDir, 0, [StoreIDSize]byte{}); err == nil {
			t.Fatalf("%s 未报错", c.name)
		}
	}
}

func TestReaderFromLSN(t *testing.T) {
	root := workspace(t, "rd-from")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	for index := 0; index < 2; index++ {
		tx, err := store.Begin()
		if err != nil {
			t.Fatal(err)
		}
		if _, err := tx.Allocate(); err != nil {
			t.Fatal(err)
		}
		if _, err := tx.Commit(); err != nil {
			t.Fatal(err)
		}
	}
	if _, err := store.Checkpoint(); err != nil {
		t.Fatal(err)
	}
	store.Close()

	id := store.StoreID()
	walDir := filepath.Join(root, "wal")
	scan, err := readerScan(t, walDir, 0, id)
	if err != nil || len(scan.Batches) != 2 || len(scan.Checkpoints) != 1 {
		t.Fatalf("全量扫描: %+v %v", scan, err)
	}
	second := scan.Batches[1].StartLSN
	filtered, err := readerScan(t, walDir, second, id)
	if err != nil || len(filtered.Batches) != 1 {
		t.Fatalf("from 过滤: %+v %v", filtered, err)
	}
	middle, err := readerScan(t, walDir, second+1, id)
	if err != nil || len(middle.Batches) != 1 || middle.Batches[0].StartLSN != second {
		t.Fatalf("from 批次中点: %+v %v", middle, err)
	}
	none, err := readerScan(t, walDir, scan.EndLSN, id)
	if err != nil || len(none.Batches) != 0 || len(none.Checkpoints) != 0 {
		t.Fatalf("from 末尾: %+v %v", none, err)
	}
}
