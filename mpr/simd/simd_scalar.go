// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT
//go:build !amd64.v3 && !arm64

package simd

import (
	"math"
	"unsafe"
)

// 没有原生核的构建上的标量实现；arm64 的同名函数由 simd_arm64.s 的 NEON 核提供，
// amd64 的由 simd_amd64.s 提供。覆盖 f32 / f64 的加减乘除、FMA、开方、最值、归约、
// 绝对值与取负，以及整数的加减乘、最值、取负、绝对值与 32 位截断。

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

func addI8(dst, a, b *int8, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] + y[i]
	}
}

func subI8(dst, a, b *int8, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] - y[i]
	}
}

func minI8(dst, a, b *int8, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] < x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func maxI8(dst, a, b *int8, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] > x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func addU8(dst, a, b *uint8, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] + y[i]
	}
}

func subU8(dst, a, b *uint8, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] - y[i]
	}
}

func minU8(dst, a, b *uint8, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] < x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func maxU8(dst, a, b *uint8, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] > x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func addI16(dst, a, b *int16, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] + y[i]
	}
}

func subI16(dst, a, b *int16, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] - y[i]
	}
}

func mulI16(dst, a, b *int16, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] * y[i]
	}
}

func minI16(dst, a, b *int16, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] < x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func maxI16(dst, a, b *int16, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] > x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func addU16(dst, a, b *uint16, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] + y[i]
	}
}

func subU16(dst, a, b *uint16, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] - y[i]
	}
}

func mulU16(dst, a, b *uint16, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] * y[i]
	}
}

func minU16(dst, a, b *uint16, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] < x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func maxU16(dst, a, b *uint16, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] > x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func addI32(dst, a, b *int32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] + y[i]
	}
}

func subI32(dst, a, b *int32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] - y[i]
	}
}

func mulI32(dst, a, b *int32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] * y[i]
	}
}

func minI32(dst, a, b *int32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] < x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func maxI32(dst, a, b *int32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] > x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func addU32(dst, a, b *uint32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] + y[i]
	}
}

func subU32(dst, a, b *uint32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] - y[i]
	}
}

func mulU32(dst, a, b *uint32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] * y[i]
	}
}

func minU32(dst, a, b *uint32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] < x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func maxU32(dst, a, b *uint32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] > x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func addI64(dst, a, b *int64, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] + y[i]
	}
}

func subI64(dst, a, b *int64, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] - y[i]
	}
}

func addU64(dst, a, b *uint64, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] + y[i]
	}
}

func subU64(dst, a, b *uint64, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] - y[i]
	}
}

func negI8(dst, a *int8, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = -x[i]
	}
}

func negU8(dst, a *uint8, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = -x[i]
	}
}

func negI16(dst, a *int16, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = -x[i]
	}
}

func negU16(dst, a *uint16, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = -x[i]
	}
}

func negI32(dst, a *int32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = -x[i]
	}
}

func negU32(dst, a *uint32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = -x[i]
	}
}

func negI64(dst, a *int64, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = -x[i]
	}
}

func negU64(dst, a *uint64, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = -x[i]
	}
}

func absIntI8(dst, a *int8, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		if x[i] < 0 {
			d[i] = -x[i]
		} else {
			d[i] = x[i]
		}
	}
}

func absIntI16(dst, a *int16, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		if x[i] < 0 {
			d[i] = -x[i]
		} else {
			d[i] = x[i]
		}
	}
}

func absIntI32(dst, a *int32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		if x[i] < 0 {
			d[i] = -x[i]
		} else {
			d[i] = x[i]
		}
	}
}

func minI64(dst, a, b *int64, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] < x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func maxI64(dst, a, b *int64, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] > x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func absIntI64(dst, a *int64, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		if x[i] < 0 {
			d[i] = -x[i]
		} else {
			d[i] = x[i]
		}
	}
}

func minU64(dst, a, b *uint64, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] < x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func maxU64(dst, a, b *uint64, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] > x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func clipI32(dst, a, lo, hi *int32, n int) {
	d, x, l, h := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(lo, n), unsafe.Slice(hi, n)
	for i := range d {
		t := x[i]
		if l[i] > t {
			t = l[i]
		}
		if t < h[i] {
			d[i] = t
		} else {
			d[i] = h[i]
		}
	}
}

func clipU32(dst, a, lo, hi *uint32, n int) {
	d, x, l, h := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(lo, n), unsafe.Slice(hi, n)
	for i := range d {
		t := x[i]
		if l[i] > t {
			t = l[i]
		}
		if t < h[i] {
			d[i] = t
		} else {
			d[i] = h[i]
		}
	}
}

func cmpEqF32(mask *uint32, a, b *float32, n int) {
	m, x, y := unsafe.Slice(mask, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range m {
		if x[i] == y[i] {
			m[i] = ^uint32(0)
		} else {
			m[i] = 0
		}
	}
}

func cmpNeF32(mask *uint32, a, b *float32, n int) {
	m, x, y := unsafe.Slice(mask, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range m {
		if x[i] != y[i] {
			m[i] = ^uint32(0)
		} else {
			m[i] = 0
		}
	}
}

func cmpLtF32(mask *uint32, a, b *float32, n int) {
	m, x, y := unsafe.Slice(mask, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range m {
		if x[i] < y[i] {
			m[i] = ^uint32(0)
		} else {
			m[i] = 0
		}
	}
}

func cmpLeF32(mask *uint32, a, b *float32, n int) {
	m, x, y := unsafe.Slice(mask, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range m {
		if x[i] <= y[i] {
			m[i] = ^uint32(0)
		} else {
			m[i] = 0
		}
	}
}

func cmpGtF32(mask *uint32, a, b *float32, n int) {
	m, x, y := unsafe.Slice(mask, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range m {
		if x[i] > y[i] {
			m[i] = ^uint32(0)
		} else {
			m[i] = 0
		}
	}
}

func cmpGeF32(mask *uint32, a, b *float32, n int) {
	m, x, y := unsafe.Slice(mask, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range m {
		if x[i] >= y[i] {
			m[i] = ^uint32(0)
		} else {
			m[i] = 0
		}
	}
}

func cmpEqF64(mask *uint64, a, b *float64, n int) {
	m, x, y := unsafe.Slice(mask, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range m {
		if x[i] == y[i] {
			m[i] = ^uint64(0)
		} else {
			m[i] = 0
		}
	}
}

func cmpNeF64(mask *uint64, a, b *float64, n int) {
	m, x, y := unsafe.Slice(mask, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range m {
		if x[i] != y[i] {
			m[i] = ^uint64(0)
		} else {
			m[i] = 0
		}
	}
}

func cmpLtF64(mask *uint64, a, b *float64, n int) {
	m, x, y := unsafe.Slice(mask, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range m {
		if x[i] < y[i] {
			m[i] = ^uint64(0)
		} else {
			m[i] = 0
		}
	}
}

func cmpLeF64(mask *uint64, a, b *float64, n int) {
	m, x, y := unsafe.Slice(mask, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range m {
		if x[i] <= y[i] {
			m[i] = ^uint64(0)
		} else {
			m[i] = 0
		}
	}
}

func cmpGtF64(mask *uint64, a, b *float64, n int) {
	m, x, y := unsafe.Slice(mask, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range m {
		if x[i] > y[i] {
			m[i] = ^uint64(0)
		} else {
			m[i] = 0
		}
	}
}

func cmpGeF64(mask *uint64, a, b *float64, n int) {
	m, x, y := unsafe.Slice(mask, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range m {
		if x[i] >= y[i] {
			m[i] = ^uint64(0)
		} else {
			m[i] = 0
		}
	}
}

func selectF32(dst, a, b *float32, mask *uint32, n int) {
	d, x, y, m := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n), unsafe.Slice(mask, n)
	for i := range d {
		if m[i]>>31 != 0 {
			d[i] = x[i]
		} else {
			d[i] = y[i]
		}
	}
}

func selectF64(dst, a, b *float64, mask *uint64, n int) {
	d, x, y, m := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n), unsafe.Slice(mask, n)
	for i := range d {
		if m[i]>>63 != 0 {
			d[i] = x[i]
		} else {
			d[i] = y[i]
		}
	}
}

func toInt32(dst *int32, a *float32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = f32ToI32(x[i])
	}
}

func toFloat32(dst *float32, a *int32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = float32(x[i])
	}
}

func widenF32(dst *float64, a *float32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = float64(x[i])
	}
}

func narrowF64(dst *float32, a *float64, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = float32(x[i])
	}
}

func swizzleF32(dst, a *float32, idx *uint32, n int) {
	d, x, ix := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(idx, 8)
	for i := 0; i < n; i += 8 {
		for k := 0; k < 8; k++ {
			d[i+k] = x[i+int(ix[k]&7)]
		}
	}
}

func clipF32(dst, a, lo, hi *float32, n int) {
	d, x, l, h := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(lo, n), unsafe.Slice(hi, n)
	for i := range d {
		t := x[i]
		if l[i] > t {
			t = l[i]
		}
		if t < h[i] {
			d[i] = t
		} else {
			d[i] = h[i]
		}
	}
}

func clipF64(dst, a, lo, hi *float64, n int) {
	d, x, l, h := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(lo, n), unsafe.Slice(hi, n)
	for i := range d {
		t := x[i]
		if l[i] > t {
			t = l[i]
		}
		if t < h[i] {
			d[i] = t
		} else {
			d[i] = h[i]
		}
	}
}

func expF32(dst, a *float32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = expScalarF32(x[i])
	}
}

func expF64(dst, a *float64, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = expScalarF64(x[i])
	}
}

func exp2F32(dst, a *float32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = exp2ScalarF32(x[i])
	}
}

func exp2F64(dst, a *float64, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = exp2ScalarF64(x[i])
	}
}

func logF32(dst, a *float32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = logScalarF32(x[i])
	}
}

func logF64(dst, a *float64, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = logScalarF64(x[i])
	}
}

func log2F32(dst, a *float32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = log2ScalarF32(x[i])
	}
}

func log2F64(dst, a *float64, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = log2ScalarF64(x[i])
	}
}

func log10F32(dst, a *float32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = log10ScalarF32(x[i])
	}
}

func log10F64(dst, a *float64, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = log10ScalarF64(x[i])
	}
}

func powF32(dst, a, b *float32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = powScalarF32(x[i], y[i])
	}
}

func powF64(dst, a, b *float64, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = powScalarF64(x[i], y[i])
	}
}

func sinEvalBlockF32(dst, xr, n, a *float32, length int) {
	d := unsafe.Slice(dst, length)
	x := unsafe.Slice(xr, length)
	nn := unsafe.Slice(n, length)
	aa := unsafe.Slice(a, length)
	for i := range d {
		tmp := float32(0)
		if nn[i] >= 2 {
			tmp = 1
		}
		swap := fma32(-2, tmp, nn[i])
		sign := math.Float32bits(aa[i]) & 0x80000000
		if tmp != 0 {
			sign ^= 0x80000000
		}
		z := x[i] * x[i]
		se := sinEvalF32Scalar(z, x[i])
		ce := cosEvalF32Scalar(z)
		z1 := se
		if swap != 0 {
			z1 = ce
		}
		d[i] = math.Float32frombits(math.Float32bits(z1) ^ sign)
	}
}

func cosEvalBlockF32(dst, xr, n, a *float32, length int) {
	d := unsafe.Slice(dst, length)
	x := unsafe.Slice(xr, length)
	nn := unsafe.Slice(n, length)
	for i := range d {
		tmp := float32(0)
		if nn[i] >= 2 {
			tmp = 1
		}
		swap := fma32(-2, tmp, nn[i])
		z := x[i] * x[i]
		se := sinEvalF32Scalar(z, x[i])
		ce := cosEvalF32Scalar(z)
		z1 := ce
		if swap != 0 {
			z1 = se
		}
		var sign uint32
		if math.Float32bits(swap)^math.Float32bits(tmp) != 0 {
			sign = 0x80000000
		}
		d[i] = math.Float32frombits(math.Float32bits(z1) ^ sign)
	}
}

func sinEvalBlockF64(dst, xr, n, a *float64, length int) {
	d := unsafe.Slice(dst, length)
	x := unsafe.Slice(xr, length)
	nn := unsafe.Slice(n, length)
	aa := unsafe.Slice(a, length)
	for i := range d {
		tmp := 0.0
		if nn[i] >= 2 {
			tmp = 1
		}
		swap := math.FMA(-2, tmp, nn[i])
		sign := math.Float64bits(aa[i]) & 0x8000000000000000
		if tmp != 0 {
			sign ^= 0x8000000000000000
		}
		z := x[i] * x[i]
		se := sinEvalF64Scalar(z, x[i])
		ce := cosEvalF64Scalar(z)
		z1 := se
		if swap != 0 {
			z1 = ce
		}
		d[i] = math.Float64frombits(math.Float64bits(z1) ^ sign)
	}
}

func cosEvalBlockF64(dst, xr, n, a *float64, length int) {
	d := unsafe.Slice(dst, length)
	x := unsafe.Slice(xr, length)
	nn := unsafe.Slice(n, length)
	for i := range d {
		tmp := 0.0
		if nn[i] >= 2 {
			tmp = 1
		}
		swap := math.FMA(-2, tmp, nn[i])
		z := x[i] * x[i]
		se := sinEvalF64Scalar(z, x[i])
		ce := cosEvalF64Scalar(z)
		z1 := ce
		if swap != 0 {
			z1 = se
		}
		var sign uint64
		if math.Float64bits(swap)^math.Float64bits(tmp) != 0 {
			sign = 0x8000000000000000
		}
		d[i] = math.Float64frombits(math.Float64bits(z1) ^ sign)
	}
}

func tanEvalBlockF32(dst, xr, n, a *float32, length int) {
	d := unsafe.Slice(dst, length)
	x := unsafe.Slice(xr, length)
	nn := unsafe.Slice(n, length)
	aa := unsafe.Slice(a, length)
	for i := range d {
		tmp := float32(0)
		if nn[i] >= 2 {
			tmp = 1
		}
		swap := fma32(-2, tmp, nn[i])
		y := tancotEvalF32(x[i])
		res := y
		if swap != 0 {
			res = -1 / y
		}
		d[i] = math.Float32frombits(math.Float32bits(res) ^ (math.Float32bits(aa[i]) & 0x80000000))
	}
}

func tanEvalBlockF64(dst, xr, n, a *float64, length int) {
	d := unsafe.Slice(dst, length)
	x := unsafe.Slice(xr, length)
	nn := unsafe.Slice(n, length)
	aa := unsafe.Slice(a, length)
	for i := range d {
		tmp := 0.0
		if nn[i] >= 2 {
			tmp = 1
		}
		swap := math.FMA(-2, tmp, nn[i])
		y := tancotEvalF64(x[i])
		res := y
		if swap != 0 {
			res = -1 / y
		}
		d[i] = math.Float64frombits(math.Float64bits(res) ^ (math.Float64bits(aa[i]) & 0x8000000000000000))
	}
}

func trigReduceBlockF32(ax, n, xr, a *float32) int {
	xs := unsafe.Slice(ax, 8)
	ns := unsafe.Slice(n, 8)
	rs := unsafe.Slice(xr, 8)
	as := unsafe.Slice(a, 8)
	for i := range as {
		xs[i] = abs32(as[i])
	}
	trigReduceF32(xs, ns, rs)
	return 0
}

func trigReduceBlockF64(ax, n, xr, a *float64) int {
	xs := unsafe.Slice(ax, 4)
	ns := unsafe.Slice(n, 4)
	rs := unsafe.Slice(xr, 4)
	as := unsafe.Slice(a, 4)
	for i := range as {
		xs[i] = math.Abs(as[i])
	}
	trigReduceF64(xs, ns, rs)
	return 0
}
