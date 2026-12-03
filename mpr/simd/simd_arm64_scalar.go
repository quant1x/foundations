// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT
//go:build arm64

package simd

import "unsafe"

// swizzleF32 在 arm64 上走标量。NEON 的 VTBL 双寄存器表在本机 qemu 上未能取到正确数据
// （索引与表寄存器都核对过），先保证语义，向量化版本待真机复核后再补。
func swizzleF32(dst, a *float32, idx *uint32, n int) {
	d, x, ix := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(idx, 8)
	for i := 0; i < n; i += 8 {
		for k := 0; k < 8; k++ {
			d[i+k] = x[i+int(ix[k]&7)]
		}
	}
}
