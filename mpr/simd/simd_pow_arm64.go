// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT
//go:build arm64

package simd

import "unsafe"

// powF32 在 arm64 上复用 log / exp 的 NEON 核: |base| 走 log, 乘指数后再走 exp,
// 最后逐 lane 处理单位元、正零底数与负底数的奇偶。两步与逐标量实现完全同序,
// 与 xsimd 的 exp(y·log|x|) 逐位一致。
func powF32(dst, a, b *float32, n int) {
	if n == 0 {
		return
	}
	buf := make([]float32, n)
	absF32(&buf[0], a, n)
	logF32(&buf[0], &buf[0], n)
	mulF32(&buf[0], &buf[0], b, n)
	expF32(dst, &buf[0], n)
	x, y, d := unsafe.Slice(a, n), unsafe.Slice(b, n), unsafe.Slice(dst, n)
	for i := range d {
		d[i] = powFixF32(x[i], y[i], d[i])
	}
}

// powF64 的 f64 版本, 语义同 powF32。
func powF64(dst, a, b *float64, n int) {
	if n == 0 {
		return
	}
	buf := make([]float64, n)
	absF64(&buf[0], a, n)
	logF64(&buf[0], &buf[0], n)
	mulF64(&buf[0], &buf[0], b, n)
	expF64(dst, &buf[0], n)
	x, y, d := unsafe.Slice(a, n), unsafe.Slice(b, n), unsafe.Slice(dst, n)
	for i := range d {
		d[i] = powFixF64(x[i], y[i], d[i])
	}
}
