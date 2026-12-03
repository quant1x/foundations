// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//go:build !amd64.v3

package simd

import (
	"math"
	"unsafe"
)

// 非 AVX2 构建的标量兜底；参数与汇编版同形，n 为 8 的倍数。

func addF32(dst, a, b *float32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] + y[i]
	}
}

func subF32(dst, a, b *float32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] - y[i]
	}
}

func mulF32(dst, a, b *float32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] * y[i]
	}
}

func divF32(dst, a, b *float32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] / y[i]
	}
}

func fmaF32(dst, a, b, c *float32, n int) {
	d, x, y, z := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n), unsafe.Slice(c, n)
	for i := range d {
		d[i] = float32(math.FMA(float64(x[i]), float64(y[i]), float64(z[i])))
	}
}

func sqrtF32(dst, a *float32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = float32(math.Sqrt(float64(x[i])))
	}
}

func rsqrtF32(dst, a *float32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = 1 / float32(math.Sqrt(float64(x[i])))
	}
}

func rcpF32(dst, a *float32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = 1 / x[i]
	}
}
