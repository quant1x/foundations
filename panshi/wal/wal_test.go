// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package wal

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"testing"
)

func workspace(t *testing.T, name string) string {
	t.Helper()
	root := filepath.Join("..", "..", "temp", "wal", "go-"+name)
	if err := os.RemoveAll(root); err != nil {
		t.Fatal(err)
	}
	if err := os.MkdirAll(root, 0o755); err != nil {
		t.Fatal(err)
	}
	return root
}

func testConfig() StoreConfig {
	return StoreConfig{PageSize: 512, SegmentSize: 1 << 20, PoolBytes: 64 * 512, Sync: true}
}

func fill(page []byte, value byte) {
	for index := range page {
		page[index] = value
	}
}

func sha(path string) string {
	bytes, err := os.ReadFile(path)
	if err != nil {
		panic(err)
	}
	sum := sha256.Sum256(bytes)
	return hex.EncodeToString(sum[:])
}

func TestGolden(t *testing.T) {
	raw, err := os.ReadFile(filepath.Join("fixtures", "golden.json"))
	if err != nil {
		t.Fatal(err)
	}
	var expected struct {
		PageSize    uint32 `json:"page_size"`
		SegmentSize uint64 `json:"segment_size"`
		PoolBytes   int    `json:"pool_bytes"`
		StoreID     string `json:"store_id"`
		DataSHA     string `json:"data_sha256"`
		DataSize    int    `json:"data_size"`
		Segments    []struct {
			Name string `json:"name"`
			SHA  string `json:"sha256"`
		} `json:"segments"`
		HeaderSample string `json:"wal_header_sample"`
	}
	if err := json.Unmarshal(raw, &expected); err != nil {
		t.Fatal(err)
	}
	var storeID [StoreIDSize]byte
	decoded, err := hex.DecodeString(expected.StoreID)
	if err != nil || len(decoded) != StoreIDSize {
		t.Fatalf("store_id 非法: %v", err)
	}
	copy(storeID[:], decoded)
	root := workspace(t, "golden")
	config := StoreConfig{PageSize: expected.PageSize, SegmentSize: expected.SegmentSize, PoolBytes: expected.PoolBytes, Sync: true}
	store, err := Open(root, config, &storeID)
	if err != nil {
		t.Fatal(err)
	}
	steps := []func() error{
		func() error {
			tx := begin(t, store)
			page, err := tx.Allocate()
			if err != nil {
				return err
			}
			data, err := tx.Get(page)
			if err != nil {
				return err
			}
			fill(data, 0x11)
			_, err = tx.Commit()
			return err
		},
		func() error {
			tx := begin(t, store)
			page, err := tx.Allocate()
			if err != nil {
				return err
			}
			data, err := tx.Get(page)
			if err != nil {
				return err
			}
			fill(data, 0x22)
			_, err = tx.Commit()
			return err
		},
		func() error {
			tx := begin(t, store)
			page, err := tx.Allocate()
			if err != nil {
				return err
			}
			data, err := tx.Get(page)
			if err != nil {
				return err
			}
			fill(data, 0x33)
			_, err = tx.Commit()
			return err
		},
		func() error {
			tx := begin(t, store)
			if err := tx.Free(2); err != nil {
				return err
			}
			_, err := tx.Commit()
			return err
		},
		func() error {
			tx := begin(t, store)
			data, err := tx.Get(1)
			if err != nil {
				return err
			}
			fill(data, 0x44)
			_, err = tx.Commit()
			return err
		},
		func() error {
			tx := begin(t, store)
			data, err := tx.Get(1)
			if err != nil {
				return err
			}
			data[0] = 0x45
			_, err = tx.Commit()
			return err
		},
	}
	for index, step := range steps {
		if err := step(); err != nil {
			t.Fatalf("步骤 %d: %v", index, err)
		}
	}
	if _, err := store.Checkpoint(); err != nil {
		t.Fatal(err)
	}
	if err := store.Close(); err != nil {
		t.Fatal(err)
	}

	dataPath := filepath.Join(root, "store.data")
	info, err := os.Stat(dataPath)
	if err != nil {
		t.Fatal(err)
	}
	if int(info.Size()) != expected.DataSize {
		t.Fatalf("data_size = %d, want %d", info.Size(), expected.DataSize)
	}
	if got := sha(dataPath); got != expected.DataSHA {
		t.Fatalf("data sha = %s, want %s", got, expected.DataSHA)
	}
	for _, segment := range expected.Segments {
		got := sha(filepath.Join(root, "wal", segment.Name))
		if got != segment.SHA {
			t.Fatalf("%s sha = %s, want %s", segment.Name, got, segment.SHA)
		}
	}
	first, err := os.ReadFile(filepath.Join(root, "wal", expected.Segments[0].Name))
	if err != nil {
		t.Fatal(err)
	}
	if got := hex.EncodeToString(first[:120]); got != expected.HeaderSample {
		t.Fatalf("段头样本 = %s, want %s", got, expected.HeaderSample)
	}
}

func TestGoldenMatrix(t *testing.T) {
	raw, err := os.ReadFile(filepath.Join("fixtures", "golden_matrix.json"))
	if err != nil {
		t.Fatal(err)
	}
	var expected struct {
		PageSize    uint32 `json:"page_size"`
		SegmentSize uint64 `json:"segment_size"`
		PoolBytes   int    `json:"pool_bytes"`
		StoreID     string `json:"store_id"`
		DataSHA     string `json:"data_sha256"`
		Segments    []struct {
			Name string `json:"name"`
			SHA  string `json:"sha256"`
		} `json:"segments"`
		CrashKeep       int64  `json:"crash_keep_bytes"`
		RecoveredSHA    string `json:"recovered_data_sha256"`
		RecoveredCount  uint32 `json:"recovered_page_count"`
		RecoveredPrefix []int  `json:"recovered_page_1_prefix"`
	}
	if err := json.Unmarshal(raw, &expected); err != nil {
		t.Fatal(err)
	}
	var storeID [StoreIDSize]byte
	decoded, err := hex.DecodeString(expected.StoreID)
	if err != nil || len(decoded) != StoreIDSize {
		t.Fatalf("store_id 非法: %v", err)
	}
	copy(storeID[:], decoded)
	root := workspace(t, "golden-matrix")
	config := StoreConfig{PageSize: expected.PageSize, SegmentSize: expected.SegmentSize, PoolBytes: expected.PoolBytes, Sync: true}
	store, err := Open(root, config, &storeID)
	if err != nil {
		t.Fatal(err)
	}
	for _, value := range []byte{0x11, 0x22, 0x33} {
		tx := begin(t, store)
		for index := 0; index < 700; index++ {
			page, err := tx.Allocate()
			if err != nil {
				t.Fatal(err)
			}
			fill(mustGet(t, tx, page), value)
		}
		if _, err := tx.Commit(); err != nil {
			t.Fatal(err)
		}
	}
	tx := begin(t, store)
	for _, page := range []uint32{1, 10, 700} {
		mustGet(t, tx, page)[0] = 0x44
	}
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	if _, err := store.Checkpoint(); err != nil {
		t.Fatal(err)
	}
	tx = begin(t, store)
	mustGet(t, tx, 1)[1] = 0x55
	extra, err := tx.Allocate()
	if err != nil {
		t.Fatal(err)
	}
	fill(mustGet(t, tx, extra), 0x66)
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	if err := store.Close(); err != nil {
		t.Fatal(err)
	}

	dataPath := filepath.Join(root, "store.data")
	if got := sha(dataPath); got != expected.DataSHA {
		t.Fatalf("组合数据 sha = %s, want %s", got, expected.DataSHA)
	}
	segments, err := listSegments(filepath.Join(root, "wal"))
	if err != nil {
		t.Fatal(err)
	}
	if len(segments) != len(expected.Segments) {
		t.Fatalf("段数 = %d, want %d", len(segments), len(expected.Segments))
	}
	for index, segno := range segments {
		name := segmentName(segno)
		if name != expected.Segments[index].Name || sha(filepath.Join(root, "wal", name)) != expected.Segments[index].SHA {
			t.Fatalf("段 %s 不符", name)
		}
	}
	last := filepath.Join(root, "wal", expected.Segments[len(expected.Segments)-1].Name)
	lastBytes, err := os.ReadFile(last)
	if err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(last, lastBytes[:expected.CrashKeep], 0o644); err != nil {
		t.Fatal(err)
	}
	store, err = Open(root, config, &storeID)
	if err != nil {
		t.Fatal(err)
	}
	if store.PageCount() != expected.RecoveredCount {
		t.Fatalf("恢复页数 = %d, want %d", store.PageCount(), expected.RecoveredCount)
	}
	prefix, err := store.Get(1)
	if err != nil {
		t.Fatal(err)
	}
	for index, want := range expected.RecoveredPrefix {
		if prefix[index] != byte(want) {
			t.Fatalf("恢复首页前缀 = %v, want %v", prefix[:len(expected.RecoveredPrefix)], expected.RecoveredPrefix)
		}
	}
	if err := store.Close(); err != nil {
		t.Fatal(err)
	}
	if got := sha(dataPath); got != expected.RecoveredSHA {
		t.Fatalf("恢复数据 sha = %s, want %s", got, expected.RecoveredSHA)
	}
}

func TestLargeTransactionEvicts(t *testing.T) {
	root := workspace(t, "large-evict")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	tx := begin(t, store)
	pages := make([]uint32, 100)
	for index := range pages {
		pages[index], err = tx.Allocate()
		if err != nil {
			t.Fatal(err)
		}
		fill(mustGet(t, tx, pages[index]), byte(index))
	}
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	for index, page := range pages {
		data, err := store.Get(page)
		if err != nil || data[0] != byte(index) {
			t.Fatalf("页 %d: %v %d", page, err, data[0])
		}
	}
	if err := store.Close(); err != nil {
		t.Fatal(err)
	}
}

func TestCommitAndReopen(t *testing.T) {
	root := workspace(t, "basic")
	storeID := [StoreIDSize]byte{1, 2, 3}
	store, err := Open(root, testConfig(), &storeID)
	if err != nil {
		t.Fatal(err)
	}
	if store.PageCount() != 1 || store.StoreID() != storeID {
		t.Fatalf("新库状态不符")
	}
	tx := begin(t, store)
	first, err := tx.Allocate()
	if err != nil {
		t.Fatal(err)
	}
	second, err := tx.Allocate()
	if err != nil {
		t.Fatal(err)
	}
	fill(mustGet(t, tx, first), 0x11)
	fill(mustGet(t, tx, second), 0x22)
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	if store.PageCount() != 3 {
		t.Fatalf("页数 = %d", store.PageCount())
	}
	data, err := store.Get(first)
	if err != nil || data[0] != 0x11 {
		t.Fatalf("读回失败: %v", err)
	}
	if err := store.Close(); err != nil {
		t.Fatal(err)
	}

	store, err = Open(root, testConfig(), &storeID)
	if err != nil {
		t.Fatal(err)
	}
	if store.PageCount() != 3 || store.Recovery().ReplayedBatches == 0 {
		t.Fatalf("重开状态不符: %+v", store.Recovery())
	}
	data, err = store.Get(second)
	if err != nil || data[0] != 0x22 {
		t.Fatalf("重开读回失败: %v", err)
	}
}

func begin(t *testing.T, store *PageStore) *PageTx {
	t.Helper()
	tx, err := store.Begin()
	if err != nil {
		t.Fatal(err)
	}
	return tx
}

func mustGet(t *testing.T, tx *PageTx, pgno uint32) []byte {
	t.Helper()
	data, err := tx.Get(pgno)
	if err != nil {
		t.Fatal(err)
	}
	return data
}

func TestFreeListAndCheckpoint(t *testing.T) {
	root := workspace(t, "free")
	storeID := [StoreIDSize]byte{4, 5, 6}
	store, err := Open(root, testConfig(), &storeID)
	if err != nil {
		t.Fatal(err)
	}
	tx := begin(t, store)
	first, _ := tx.Allocate()
	second, _ := tx.Allocate()
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	tx = begin(t, store)
	if err := tx.Free(first); err != nil {
		t.Fatal(err)
	}
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	if store.Stats().FreePages != 1 {
		t.Fatalf("空闲页 = %d", store.Stats().FreePages)
	}
	tx = begin(t, store)
	reused, err := tx.Allocate()
	if err != nil || reused != first {
		t.Fatalf("复用失败: %d %v", reused, err)
	}
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	stats, err := store.Checkpoint()
	if err != nil || stats.PagesWritten < 2 || stats.RedoLSN == 0 {
		t.Fatalf("checkpoint 失败: %+v %v", stats, err)
	}
	if store.PageCount() != 3 || second == 0 {
		t.Fatalf("页数 = %d", store.PageCount())
	}
	if err := store.Close(); err != nil {
		t.Fatal(err)
	}
	store, err = Open(root, testConfig(), &storeID)
	if err != nil {
		t.Fatal(err)
	}
	if store.Recovery().ReplayedBatches != 0 || store.PageCount() != 3 {
		t.Fatalf("checkpoint 后重开: %+v", store.Recovery())
	}
}

func TestReaderErrorsAndTorn(t *testing.T) {
	root := workspace(t, "reader")
	storeID := [StoreIDSize]byte{7, 8, 9}
	store, err := Open(root, testConfig(), &storeID)
	if err != nil {
		t.Fatal(err)
	}
	tx := begin(t, store)
	page, _ := tx.Allocate()
	fill(mustGet(t, tx, page), 0x33)
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	if err := store.Close(); err != nil {
		t.Fatal(err)
	}

	reader, err := NewWalReader(filepath.Join(root, "wal"), testConfig().PageSize, testConfig().SegmentSize, storeID)
	if err != nil {
		t.Fatal(err)
	}
	scan, err := reader.Scan(0)
	if err != nil || len(scan.Batches) != 1 || len(scan.Batches[0].Records) != 2 || len(scan.Records) != 3 {
		t.Fatalf("扫描失败: %+v %v", scan, err)
	}
	if scan.LastRecordLSN() != scan.Records[len(scan.Records)-1].LSN {
		t.Fatal("last record lsn")
	}
	if _, ok := scan.LastCheckpoint(); ok {
		t.Fatal("不应有 checkpoint")
	}

	path := filepath.Join(root, "wal", segmentName(0))
	data, _ := os.ReadFile(path)
	_ = os.WriteFile(path, data[:len(data)-5], 0o644)
	scan, err = reader.Scan(0)
	if err != nil {
		t.Fatal(err)
	}
	if !scan.Torn {
		t.Fatal("撕裂未识别")
	}
}

func TestErrors(t *testing.T) {
	if err := validatePageSize(1000); !errors.Is(err, ErrSize) {
		t.Fatal("页大小校验")
	}
	if err := validateSegmentSize(3<<20, 4096); !errors.Is(err, ErrSize) {
		t.Fatal("段大小校验")
	}
	if _, err := Open(workspace(t, "bad-config"), StoreConfig{PageSize: 1000, SegmentSize: 1 << 20, PoolBytes: 1, Sync: true}, nil); !errors.Is(err, ErrSize) {
		t.Fatal("配置校验")
	}
}
