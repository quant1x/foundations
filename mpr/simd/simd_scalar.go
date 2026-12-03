// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT
//go:build !amd64.v3 && !arm64

package simd

import (
	"math"
	"unsafe"
)

// 没有原生核的构建上的标量实现；arm64 的同名函数由 simd_arm64.s 的 NEON 核提供，
// amd64 的由 simd_amd64.s 提供。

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

func minF32(dst, a, b *float32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] < x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func maxF32(dst, a, b *float32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] > x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func reduceAddF32(a *float32, n int) float32 {
	x := unsafe.Slice(a, n)
	var acc [8]float32
	for i := 0; i < n; i += 8 {
		for j := range acc {
			acc[j] += x[i+j]
		}
	}
	l := (acc[0] + acc[4]) + (acc[2] + acc[6])
	h := (acc[1] + acc[5]) + (acc[3] + acc[7])
	return l + h
}

func absF32(dst, a *float32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = math.Float32frombits(math.Float32bits(x[i]) &^ (1 << 31))
	}
}

func negF32(dst, a *float32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = math.Float32frombits(math.Float32bits(x[i]) ^ (1 << 31))
	}
}

func addF64(dst, a, b *float64, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] + y[i]
	}
}

func subF64(dst, a, b *float64, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] - y[i]
	}
}

func mulF64(dst, a, b *float64, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] * y[i]
	}
}

func divF64(dst, a, b *float64, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] / y[i]
	}
}

func fmaF64(dst, a, b, c *float64, n int) {
	d, x, y, z := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n), unsafe.Slice(c, n)
	for i := range d {
		d[i] = math.FMA(x[i], y[i], z[i])
	}
}

func sqrtF64(dst, a *float64, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = math.Sqrt(x[i])
	}
}

func minF64(dst, a, b *float64, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] < x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func maxF64(dst, a, b *float64, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] > x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func reduceAddF64(a *float64, n int) float64 {
	x := unsafe.Slice(a, n)
	var acc [4]float64
	for i := 0; i < n; i += 4 {
		for j := range acc {
			acc[j] += x[i+j]
		}
	}
	return (acc[0] + acc[2]) + (acc[1] + acc[3])
}

func absF64(dst, a *float64, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = math.Float64frombits(math.Float64bits(x[i]) &^ (1 << 63))
	}
}

func negF64(dst, a *float64, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = math.Float64frombits(math.Float64bits(x[i]) ^ (1 << 63))
	}
}
