// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package wal

import (
	"errors"
	"os"
	"path/filepath"
	"testing"
)

// TestTornTailEveryOffset 把最后一段逐字节截断后重开, 断言只出现已提交的可见状态。
func TestTornTailEveryOffset(t *testing.T) {
	base := workspace(t, "tear-base")
	store, err := Open(base, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	tx, _ := store.Begin()
	first, _ := tx.Allocate()
	data, _ := tx.Get(first)
	fill(data, 0x11)
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	tx, _ = store.Begin()
	data, _ = tx.Get(first)
	data[5] = 0x12
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	tx, _ = store.Begin()
	second, _ := tx.Allocate()
	data, _ = tx.Get(second)
	fill(data, 0x22)
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	if err := store.Close(); err != nil {
		t.Fatal(err)
	}

	entries, err := os.ReadDir(filepath.Join(base, "wal"))
	if err != nil {
		t.Fatal(err)
	}
	name := ""
	for _, entry := range entries {
		if entry.Name() > name {
			name = entry.Name()
		}
	}
	blob, err := os.ReadFile(filepath.Join(base, "wal", name))
	if err != nil {
		t.Fatal(err)
	}
	baseData, err := os.ReadFile(filepath.Join(base, "store.data"))
	if err != nil {
		t.Fatal(err)
	}
	baseCRC, err := os.ReadFile(filepath.Join(base, "store.crc"))
	if err != nil {
		t.Fatal(err)
	}

	work := workspace(t, "tear-work")
	if err := os.MkdirAll(filepath.Join(work, "wal"), 0o755); err != nil {
		t.Fatal(err)
	}
	lastCount := uint32(1)
	visible := make(map[byte]struct{})
	for cut := 0; cut <= len(blob); cut++ {
		if err := os.WriteFile(filepath.Join(work, "store.data"), baseData, 0o644); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(filepath.Join(work, "store.crc"), baseCRC, 0o644); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(filepath.Join(work, "wal", name), blob[:cut], 0o644); err != nil {
			t.Fatal(err)
		}
		reopened, err := Open(work, testConfig(), nil)
		if err != nil {
			if !errors.Is(err, ErrFormat) && !errors.Is(err, ErrCorrupt) {
				t.Fatalf("截断 %d: 未预期错误 %v", cut, err)
			}
			continue
		}
		count := reopened.PageCount()
		if count < lastCount {
			t.Fatalf("截断 %d: 页数回退 %d < %d", cut, count, lastCount)
		}
		lastCount = count
		for page := uint32(1); page < count; page++ {
			pageData, getErr := reopened.Get(page)
			if getErr != nil {
				t.Fatalf("截断 %d: 读页 %d: %v", cut, page, getErr)
			}
			if len(pageData) != int(reopened.config.PageSize) {
				t.Fatalf("截断 %d: 页 %d 长度 %d", cut, page, len(pageData))
			}
		}
		if count > 1 {
			pageData, _ := reopened.Get(1)
			visible[pageData[5]] = struct{}{}
		}
		if cut == len(blob) && count != 3 {
			t.Fatalf("完整段页数 = %d", count)
		}
		if err := reopened.Close(); err != nil {
			t.Fatal(err)
		}
	}
	if len(visible) != 2 {
		t.Fatalf("可见值 = %v", visible)
	}
	if _, ok := visible[0x11]; !ok {
		t.Fatalf("可见值缺少 0x11: %v", visible)
	}
	if _, ok := visible[0x12]; !ok {
		t.Fatalf("可见值缺少 0x12: %v", visible)
	}
}
