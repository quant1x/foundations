// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package base

import "testing"

func TestOSPageSize(t *testing.T) {
	size, err := OSPageSize()
	if err != nil {
		t.Fatalf("OSPageSize() 失败: %v", err)
	}
	if size < 512 {
		t.Fatalf("页大小过小: %d", size)
	}
	if size&(size-1) != 0 {
		t.Fatalf("页大小不是 2 的幂: %d", size)
	}
}

func TestOSPageSizeInvalid(t *testing.T) {
	original := getpagesize
	defer func() { getpagesize = original }()
	for _, size := range []int{-1, 0, 3} {
		getpagesize = func() int { return size }
		if _, err := OSPageSize(); err == nil {
			t.Fatalf("size=%d 未报错", size)
		}
	}
}
