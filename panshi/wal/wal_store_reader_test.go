// Copyright (C) 2026 Quant1X <wangfengxy@sina.com>
// SPDX-License-Identifier: MIT

package wal

import (
	"errors"
	"os"
	"path/filepath"
	"runtime"
	"sync"
	"testing"
	"time"
)

func TestStoreReader(t *testing.T) {
	root := workspace(t, "store-reader")
	store, err := Open(root, testConfig(), nil)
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
	fillTx(t, tx, page, 0x31)
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}

	reader, err := OpenReader(root)
	if err != nil {
		t.Fatal(err)
	}
	if reader.PageCount() != store.PageCount() {
		t.Fatalf("页数不一致: %d != %d", reader.PageCount(), store.PageCount())
	}
	data, err := reader.Get(page)
	if err != nil {
		t.Fatal(err)
	}
	if data[0] != 0x31 {
		t.Fatalf("读者未看到已提交页: %d", data[0])
	}

	tx, err = store.Begin()
	if err != nil {
		t.Fatal(err)
	}
	view, err := tx.Get(page)
	if err != nil {
		t.Fatal(err)
	}
	copy(view[:4], []byte{0x11, 0x22, 0x33, 0x44})
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	reader, err = OpenReader(root)
	if err != nil {
		t.Fatal(err)
	}
	data, err = reader.Get(page)
	if err != nil {
		t.Fatal(err)
	}
	if data[0] != 0x11 || data[1] != 0x22 || data[2] != 0x33 || data[3] != 0x44 || data[4] != 0x31 {
		t.Fatalf("增量重放不符: %v", data[:5])
	}
	if _, err := reader.Get(0); !errors.Is(err, ErrCorrupt) {
		t.Fatal("页号越界未报错")
	}
	if _, err := reader.Get(99); !errors.Is(err, ErrCorrupt) {
		t.Fatal("未分配页未报错")
	}

	if _, err := store.Checkpoint(); err != nil {
		t.Fatal(err)
	}
	reader, err = OpenReader(root)
	if err != nil {
		t.Fatal(err)
	}
	data, err = reader.Get(page)
	if err != nil {
		t.Fatal(err)
	}
	if data[0] != 0x11 {
		t.Fatalf("数据文件页不符: %d", data[0])
	}
	reader.Close()
	if reader.pages != nil {
		t.Fatal("关闭后应释放重放页")
	}
	if err := store.Close(); err != nil {
		t.Fatal(err)
	}
}

func TestStoreReaderOpenErrors(t *testing.T) {
	missing := workspace(t, "store-reader-missing")
	if _, err := OpenReader(missing); err == nil {
		t.Fatal("缺数据文件未报错")
	}

	short := workspace(t, "store-reader-short")
	if err := osWriteFile(filepath.Join(short, "store.data"), []byte("0123456789"), 0o644); err != nil {
		t.Fatal(err)
	}
	if _, err := OpenReader(short); !errors.Is(err, ErrFormat) {
		t.Fatalf("页 0 头不足未报错: %v", err)
	}

	headerOnly := workspace(t, "store-reader-header-only")
	header, err := encodePage0(Page0Header{PageSize: 512, PageCount: 2, SegmentSize: 1 << 20})
	if err != nil {
		t.Fatal(err)
	}
	if err := osWriteFile(filepath.Join(headerOnly, "store.data"), header, 0o644); err != nil {
		t.Fatal(err)
	}
	if _, err := OpenReader(headerOnly); !errors.Is(err, ErrCorrupt) {
		t.Fatalf("页 0 不足一页未报错: %v", err)
	}

	statRoot := workspace(t, "store-reader-stat-error")
	store, err := Open(statRoot, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	if err := store.Close(); err != nil {
		t.Fatal(err)
	}
	breakStat(t)
	if _, err := OpenReader(statRoot); !errors.Is(err, errBoom) {
		t.Fatalf("数据文件 stat 失败未上报: %v", err)
	}
}

func TestStoreReaderReadErrors(t *testing.T) {
	root := workspace(t, "store-reader-read-errors")
	store, err := Open(root, testConfig(), nil)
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
	fillTx(t, tx, page, 0x51)
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	if _, err := store.Checkpoint(); err != nil {
		t.Fatal(err)
	}
	reader, err := OpenReader(root)
	if err != nil {
		t.Fatal(err)
	}
	if err := store.Close(); err != nil {
		t.Fatal(err)
	}

	breakFileReadAt(t)
	if _, err := reader.Get(page); !errors.Is(err, errBoom) {
		t.Fatalf("读盘失败未上报: %v", err)
	}
}

func TestStoreReaderShortPage(t *testing.T) {
	root := workspace(t, "store-reader-truncated")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	tx, err := store.Begin()
	if err != nil {
		t.Fatal(err)
	}
	first, err := tx.Allocate()
	if err != nil {
		t.Fatal(err)
	}
	second, err := tx.Allocate()
	if err != nil {
		t.Fatal(err)
	}
	fillTx(t, tx, first, 0x61)
	fillTx(t, tx, second, 0x62)
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	if _, err := store.Checkpoint(); err != nil {
		t.Fatal(err)
	}
	if err := store.Close(); err != nil {
		t.Fatal(err)
	}
	dataPath := filepath.Join(root, "store.data")
	if err := os.Truncate(dataPath, 2*int64(testConfig().PageSize)); err != nil {
		t.Fatal(err)
	}
	reader, err := OpenReader(root)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := reader.Get(second); !errors.Is(err, ErrCorrupt) {
		t.Fatalf("缺页未报错: %v", err)
	}
}

func TestStoreReaderHeaderReadError(t *testing.T) {
	root := workspace(t, "store-reader-header-error")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	if err := store.Close(); err != nil {
		t.Fatal(err)
	}
	breakFileReadAt(t)
	if _, err := OpenReader(root); !errors.Is(err, errBoom) {
		t.Fatalf("页 0 读失败未上报: %v", err)
	}
}

func TestStoreReaderFollowErrorsAndPurge(t *testing.T) {
	root := workspace(t, "store-reader-follow-errors")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	tx, _ := store.Begin()
	page, _ := tx.Allocate()
	fillTx(t, tx, page, 0x44)
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	reader, err := OpenReader(root)
	if err != nil {
		t.Fatal(err)
	}
	tx, _ = store.Begin()
	view, _ := tx.Get(page)
	view[1] = 0x48
	second, err := tx.Commit()
	if err != nil {
		t.Fatal(err)
	}
	if reached, err := reader.WaitForLSN(second, time.Second); err != nil || !reached {
		t.Fatalf("等待刷新: %v %v", reached, err)
	}
	if err := store.log.rotate(); err != nil {
		t.Fatal(err)
	}
	oldEnd := reader.EndLSN()
	if _, err := store.Checkpoint(); err != nil {
		t.Fatal(err)
	}
	if _, err := reader.Refresh(); err != nil {
		t.Fatal(err)
	}
	if reader.EndLSN() <= oldEnd {
		t.Fatal("回收后水位未前进")
	}
	if data, err := reader.Get(page); err != nil || data[0] != 0x44 {
		t.Fatalf("回收后内容: %v %d", err, data[0])
	}
	store.Close()
	reader.Close()

	corrupt := workspace(t, "store-reader-wal-corrupt")
	store, err = Open(corrupt, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	tx, _ = store.Begin()
	page, _ = tx.Allocate()
	fillTx(t, tx, page, 0x45)
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	reader, err = OpenReader(corrupt)
	if err != nil {
		t.Fatal(err)
	}
	store.Close()
	segment, err := os.ReadFile(filepath.Join(corrupt, "wal", segmentName(0)))
	if err != nil {
		t.Fatal(err)
	}
	segment[0] ^= 0xFF
	if err := os.WriteFile(filepath.Join(corrupt, "wal", segmentName(0)), segment, 0o644); err != nil {
		t.Fatal(err)
	}
	if _, err := reader.Refresh(); !errors.Is(err, ErrFormat) {
		t.Fatalf("损坏段未上报: %v", err)
	}
	if _, err := reader.WaitForLSN(reader.EndLSN()+1, 20*time.Millisecond); !errors.Is(err, ErrFormat) {
		t.Fatalf("等待时损坏段未上报: %v", err)
	}
	reader.Close()

	shortCRC := workspace(t, "store-reader-crc-short")
	store, err = Open(shortCRC, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	tx, _ = store.Begin()
	page, _ = tx.Allocate()
	fillTx(t, tx, page, 0x46)
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	if _, err := store.Checkpoint(); err != nil {
		t.Fatal(err)
	}
	store.Close()
	if err := os.Truncate(filepath.Join(shortCRC, "store.crc"), 0); err != nil {
		t.Fatal(err)
	}
	reader, err = OpenReader(shortCRC)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := reader.Get(page); !errors.Is(err, ErrCorrupt) {
		t.Fatalf("短校验表未上报: %v", err)
	}

	crcRead := workspace(t, "store-reader-crc-read")
	store, err = Open(crcRead, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	tx, _ = store.Begin()
	page, _ = tx.Allocate()
	fillTx(t, tx, page, 0x47)
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	if _, err := store.Checkpoint(); err != nil {
		t.Fatal(err)
	}
	store.Close()
	reader, err = OpenReader(crcRead)
	if err != nil {
		t.Fatal(err)
	}
	original := fileReadAt
	calls := 0
	fileReadAt = func(file *os.File, data []byte, offset int64) (int, error) {
		calls++
		if calls == 2 {
			return 0, errBoom
		}
		return original(file, data, offset)
	}
	if _, err := reader.Get(page); !errors.Is(err, errBoom) {
		t.Fatalf("校验表读失败未上报: %v", err)
	}
	fileReadAt = original
}

func TestConcurrentReaderStress(t *testing.T) {
	root := workspace(t, "store-stress")
	cfg := testConfig()
	cfg.PoolBytes = 4096 * 512
	cfg.FlushIntervalMS = 1
	store, err := Open(root, cfg, nil)
	if err != nil {
		t.Fatal(err)
	}
	tx, _ := store.Begin()
	pages := make([]uint32, 32)
	for index := range pages {
		pages[index], _ = tx.Allocate()
	}
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}

	stop := make(chan struct{})
	readerErr := make(chan error, 1)
	go func() {
		reader, err := OpenReader(root)
		if err != nil {
			readerErr <- err
			return
		}
		defer reader.Close()
		for {
			select {
			case <-stop:
				_, err := reader.Refresh()
				readerErr <- err
				return
			default:
			}
			if _, err := reader.Refresh(); err != nil {
				readerErr <- err
				return
			}
			for page := uint32(1); page <= 32; page++ {
				if page >= reader.PageCount() {
					continue
				}
				data, err := reader.Get(page)
				if err != nil {
					readerErr <- err
					return
				}
				if data[0] > 4 {
					readerErr <- errors.New("读者看到未提交值")
					return
				}
			}
			time.Sleep(2 * time.Millisecond)
		}
	}()

	var wait sync.WaitGroup
	writerErrs := make(chan error, 4)
	for thread := 0; thread < 4; thread++ {
		wait.Add(1)
		go func(index int) {
			defer wait.Done()
			for round := 0; round < 40; round++ {
				var tx *PageTx
				for {
					var beginErr error
					tx, beginErr = store.Begin()
					if beginErr == nil {
						break
					}
					if !errors.Is(beginErr, ErrState) {
						writerErrs <- beginErr
						return
					}
					runtime.Gosched()
				}
				for _, page := range pages[index*8 : (index+1)*8] {
					data, err := tx.Get(page)
					if err != nil {
						writerErrs <- err
						return
					}
					data[0] = byte(index + 1)
					data[1] = byte(round)
				}
				if _, err := tx.Commit(); err != nil {
					writerErrs <- err
					return
				}
				time.Sleep(time.Millisecond)
			}
		}(thread)
	}
	wait.Wait()
	close(stop)
	if err := <-readerErr; err != nil {
		t.Fatal(err)
	}
	close(writerErrs)
	for err := range writerErrs {
		if err != nil {
			t.Fatal(err)
		}
	}
	for _, page := range pages {
		data, err := store.Get(page)
		if err != nil {
			t.Fatal(err)
		}
		if data[0] != byte((page-1)/8+1) || data[1] != 39 {
			t.Fatalf("页 %d 终值 = %v", page, data[:2])
		}
	}
	if err := store.Close(); err != nil {
		t.Fatal(err)
	}
}

func TestStoreReaderFollowAndCRC(t *testing.T) {
	root := workspace(t, "store-reader-follow")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	tx, _ := store.Begin()
	page, _ := tx.Allocate()
	fillTx(t, tx, page, 0x41)
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	reader, err := OpenReader(root)
	if err != nil {
		t.Fatal(err)
	}
	firstEnd := reader.EndLSN()
	if firstEnd == 0 {
		t.Fatal("水位未前进")
	}
	if data, _ := reader.Get(page); data[0] != 0x41 {
		t.Fatalf("初始内容: %d", data[0])
	}
	tx, _ = store.Begin()
	view, _ := tx.Get(page)
	view[0] = 0x42
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	if data, _ := reader.Get(page); data[0] != 0x41 {
		t.Fatalf("刷新前内容: %d", data[0])
	}
	if applied, err := reader.Refresh(); err != nil || applied < 1 {
		t.Fatalf("刷新: %d %v", applied, err)
	}
	if reader.EndLSN() <= firstEnd {
		t.Fatal("刷新后水位未前进")
	}
	if data, _ := reader.Get(page); data[0] != 0x42 {
		t.Fatalf("刷新后内容: %d", data[0])
	}
	if reached, err := reader.WaitForLSN(reader.EndLSN(), time.Second); err != nil || !reached {
		t.Fatalf("等待已到达: %v %v", reached, err)
	}
	if reached, err := reader.WaitForLSN(^uint64(0), 20*time.Millisecond); err != nil || reached {
		t.Fatalf("等待超时: %v %v", reached, err)
	}
	if _, err := store.Checkpoint(); err != nil {
		t.Fatal(err)
	}
	store.Close()
	reader.Close()

	dataPath := filepath.Join(root, "store.data")
	raw, err := os.ReadFile(dataPath)
	if err != nil {
		t.Fatal(err)
	}
	raw[testConfig().PageSize] ^= 0xFF
	if err := os.WriteFile(dataPath, raw, 0o644); err != nil {
		t.Fatal(err)
	}
	broken, err := OpenReader(root)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := broken.Get(page); !errors.Is(err, ErrCorrupt) {
		t.Fatalf("页 CRC 未报错: %v", err)
	}

	missing := workspace(t, "store-reader-crc-missing")
	store, err = Open(missing, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	tx, _ = store.Begin()
	page, _ = tx.Allocate()
	fillTx(t, tx, page, 0x43)
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	if _, err := store.Checkpoint(); err != nil {
		t.Fatal(err)
	}
	store.Close()
	if err := os.Remove(filepath.Join(missing, "store.crc")); err != nil {
		t.Fatal(err)
	}
	reader, err = OpenReader(missing)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := reader.Get(page); !errors.Is(err, ErrCorrupt) {
		t.Fatalf("缺校验表未报错: %v", err)
	}
}
