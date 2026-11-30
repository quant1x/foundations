// Copyright (C) 2026 Quant1X <wangfengxy@sina.com>
// SPDX-License-Identifier: MIT

package wal

import (
	"errors"
	"os"
	"path/filepath"
	"testing"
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
