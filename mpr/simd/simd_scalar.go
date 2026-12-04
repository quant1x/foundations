// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT
//go:build !arm64

package simd

import (
	"math"
	"unsafe"
)

// 标量兜底，函数名带 Go 后缀；汇编核不可用时由分派层选到这里。arm64 不走这条路径，
// 它的原生核由 simd_arm64.s 提供。覆盖 f32 / f64 的加减乘除、FMA、开方、最值、归约、
// 绝对值与取负，以及整数的加减乘、最值、取负、绝对值与 32 位截断。

func addF32Go(dst, a, b *float32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] + y[i]
	}
}

func subF32Go(dst, a, b *float32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] - y[i]
	}
}

func mulF32Go(dst, a, b *float32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] * y[i]
	}
}

func divF32Go(dst, a, b *float32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] / y[i]
	}
}

func fmaF32Go(dst, a, b, c *float32, n int) {
	d, x, y, z := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n), unsafe.Slice(c, n)
	for i := range d {
		d[i] = float32(math.FMA(float64(x[i]), float64(y[i]), float64(z[i])))
	}
}

func sqrtF32Go(dst, a *float32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = float32(math.Sqrt(float64(x[i])))
	}
}

func minF32Go(dst, a, b *float32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] < x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func maxF32Go(dst, a, b *float32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] > x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func reduceAddF32Go(a *float32, n int) float32 {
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

func absF32Go(dst, a *float32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = math.Float32frombits(math.Float32bits(x[i]) &^ (1 << 31))
	}
}

func negF32Go(dst, a *float32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = math.Float32frombits(math.Float32bits(x[i]) ^ (1 << 31))
	}
}

func addF64Go(dst, a, b *float64, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] + y[i]
	}
}

func subF64Go(dst, a, b *float64, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] - y[i]
	}
}

func mulF64Go(dst, a, b *float64, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] * y[i]
	}
}

func divF64Go(dst, a, b *float64, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] / y[i]
	}
}

func fmaF64Go(dst, a, b, c *float64, n int) {
	d, x, y, z := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n), unsafe.Slice(c, n)
	for i := range d {
		d[i] = math.FMA(x[i], y[i], z[i])
	}
}

func sqrtF64Go(dst, a *float64, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = math.Sqrt(x[i])
	}
}

func minF64Go(dst, a, b *float64, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] < x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func maxF64Go(dst, a, b *float64, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] > x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func reduceAddF64Go(a *float64, n int) float64 {
	x := unsafe.Slice(a, n)
	var acc [4]float64
	for i := 0; i < n; i += 4 {
		for j := range acc {
			acc[j] += x[i+j]
		}
	}
	return (acc[0] + acc[2]) + (acc[1] + acc[3])
}

func absF64Go(dst, a *float64, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = math.Float64frombits(math.Float64bits(x[i]) &^ (1 << 63))
	}
}

func negF64Go(dst, a *float64, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = math.Float64frombits(math.Float64bits(x[i]) ^ (1 << 63))
	}
}

func addI8Go(dst, a, b *int8, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] + y[i]
	}
}

func subI8Go(dst, a, b *int8, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] - y[i]
	}
}

func minI8Go(dst, a, b *int8, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] < x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func maxI8Go(dst, a, b *int8, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] > x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func addU8Go(dst, a, b *uint8, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] + y[i]
	}
}

func subU8Go(dst, a, b *uint8, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] - y[i]
	}
}

func minU8Go(dst, a, b *uint8, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] < x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func maxU8Go(dst, a, b *uint8, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] > x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func addI16Go(dst, a, b *int16, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] + y[i]
	}
}

func subI16Go(dst, a, b *int16, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] - y[i]
	}
}

func mulI16Go(dst, a, b *int16, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] * y[i]
	}
}

func minI16Go(dst, a, b *int16, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] < x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func maxI16Go(dst, a, b *int16, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] > x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func addU16Go(dst, a, b *uint16, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] + y[i]
	}
}

func subU16Go(dst, a, b *uint16, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] - y[i]
	}
}

func mulU16Go(dst, a, b *uint16, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] * y[i]
	}
}

func minU16Go(dst, a, b *uint16, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] < x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func maxU16Go(dst, a, b *uint16, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] > x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func addI32Go(dst, a, b *int32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] + y[i]
	}
}

func subI32Go(dst, a, b *int32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] - y[i]
	}
}

func mulI32Go(dst, a, b *int32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] * y[i]
	}
}

func minI32Go(dst, a, b *int32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] < x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func maxI32Go(dst, a, b *int32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] > x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func addU32Go(dst, a, b *uint32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] + y[i]
	}
}

func subU32Go(dst, a, b *uint32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] - y[i]
	}
}

func mulU32Go(dst, a, b *uint32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] * y[i]
	}
}

func minU32Go(dst, a, b *uint32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] < x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func maxU32Go(dst, a, b *uint32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] > x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func addI64Go(dst, a, b *int64, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] + y[i]
	}
}

func subI64Go(dst, a, b *int64, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] - y[i]
	}
}

func addU64Go(dst, a, b *uint64, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] + y[i]
	}
}

func subU64Go(dst, a, b *uint64, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = x[i] - y[i]
	}
}

func negI8Go(dst, a *int8, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = -x[i]
	}
}

func negU8Go(dst, a *uint8, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = -x[i]
	}
}

func negI16Go(dst, a *int16, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = -x[i]
	}
}

func negU16Go(dst, a *uint16, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = -x[i]
	}
}

func negI32Go(dst, a *int32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = -x[i]
	}
}

func negU32Go(dst, a *uint32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = -x[i]
	}
}

func negI64Go(dst, a *int64, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = -x[i]
	}
}

func negU64Go(dst, a *uint64, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = -x[i]
	}
}

func absIntI8Go(dst, a *int8, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		if x[i] < 0 {
			d[i] = -x[i]
		} else {
			d[i] = x[i]
		}
	}
}

func absIntI16Go(dst, a *int16, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		if x[i] < 0 {
			d[i] = -x[i]
		} else {
			d[i] = x[i]
		}
	}
}

func absIntI32Go(dst, a *int32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		if x[i] < 0 {
			d[i] = -x[i]
		} else {
			d[i] = x[i]
		}
	}
}

func minI64Go(dst, a, b *int64, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] < x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func maxI64Go(dst, a, b *int64, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] > x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func absIntI64Go(dst, a *int64, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		if x[i] < 0 {
			d[i] = -x[i]
		} else {
			d[i] = x[i]
		}
	}
}

func minU64Go(dst, a, b *uint64, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] < x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func maxU64Go(dst, a, b *uint64, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		if y[i] > x[i] {
			d[i] = y[i]
		} else {
			d[i] = x[i]
		}
	}
}

func clipI32Go(dst, a, lo, hi *int32, n int) {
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

func clipU32Go(dst, a, lo, hi *uint32, n int) {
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

func cmpEqF32Go(mask *uint32, a, b *float32, n int) {
	m, x, y := unsafe.Slice(mask, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range m {
		if x[i] == y[i] {
			m[i] = ^uint32(0)
		} else {
			m[i] = 0
		}
	}
}

func cmpNeF32Go(mask *uint32, a, b *float32, n int) {
	m, x, y := unsafe.Slice(mask, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range m {
		if x[i] != y[i] {
			m[i] = ^uint32(0)
		} else {
			m[i] = 0
		}
	}
}

func cmpLtF32Go(mask *uint32, a, b *float32, n int) {
	m, x, y := unsafe.Slice(mask, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range m {
		if x[i] < y[i] {
			m[i] = ^uint32(0)
		} else {
			m[i] = 0
		}
	}
}

func cmpLeF32Go(mask *uint32, a, b *float32, n int) {
	m, x, y := unsafe.Slice(mask, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range m {
		if x[i] <= y[i] {
			m[i] = ^uint32(0)
		} else {
			m[i] = 0
		}
	}
}

func cmpGtF32Go(mask *uint32, a, b *float32, n int) {
	m, x, y := unsafe.Slice(mask, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range m {
		if x[i] > y[i] {
			m[i] = ^uint32(0)
		} else {
			m[i] = 0
		}
	}
}

func cmpGeF32Go(mask *uint32, a, b *float32, n int) {
	m, x, y := unsafe.Slice(mask, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range m {
		if x[i] >= y[i] {
			m[i] = ^uint32(0)
		} else {
			m[i] = 0
		}
	}
}

func cmpEqF64Go(mask *uint64, a, b *float64, n int) {
	m, x, y := unsafe.Slice(mask, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range m {
		if x[i] == y[i] {
			m[i] = ^uint64(0)
		} else {
			m[i] = 0
		}
	}
}

func cmpNeF64Go(mask *uint64, a, b *float64, n int) {
	m, x, y := unsafe.Slice(mask, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range m {
		if x[i] != y[i] {
			m[i] = ^uint64(0)
		} else {
			m[i] = 0
		}
	}
}

func cmpLtF64Go(mask *uint64, a, b *float64, n int) {
	m, x, y := unsafe.Slice(mask, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range m {
		if x[i] < y[i] {
			m[i] = ^uint64(0)
		} else {
			m[i] = 0
		}
	}
}

func cmpLeF64Go(mask *uint64, a, b *float64, n int) {
	m, x, y := unsafe.Slice(mask, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range m {
		if x[i] <= y[i] {
			m[i] = ^uint64(0)
		} else {
			m[i] = 0
		}
	}
}

func cmpGtF64Go(mask *uint64, a, b *float64, n int) {
	m, x, y := unsafe.Slice(mask, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range m {
		if x[i] > y[i] {
			m[i] = ^uint64(0)
		} else {
			m[i] = 0
		}
	}
}

func cmpGeF64Go(mask *uint64, a, b *float64, n int) {
	m, x, y := unsafe.Slice(mask, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range m {
		if x[i] >= y[i] {
			m[i] = ^uint64(0)
		} else {
			m[i] = 0
		}
	}
}

func selectF32Go(dst, a, b *float32, mask *uint32, n int) {
	d, x, y, m := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n), unsafe.Slice(mask, n)
	for i := range d {
		if m[i]>>31 != 0 {
			d[i] = x[i]
		} else {
			d[i] = y[i]
		}
	}
}

func selectF64Go(dst, a, b *float64, mask *uint64, n int) {
	d, x, y, m := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n), unsafe.Slice(mask, n)
	for i := range d {
		if m[i]>>63 != 0 {
			d[i] = x[i]
		} else {
			d[i] = y[i]
		}
	}
}

func toInt32Go(dst *int32, a *float32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = f32ToI32(x[i])
	}
}

func toFloat32Go(dst *float32, a *int32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = float32(x[i])
	}
}

func widenF32Go(dst *float64, a *float32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = float64(x[i])
	}
}

func narrowF64Go(dst *float32, a *float64, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = float32(x[i])
	}
}

func swizzleF32Go(dst, a *float32, idx *uint32, n int) {
	d, x, ix := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(idx, 8)
	for i := 0; i < n; i += 8 {
		for k := 0; k < 8; k++ {
			d[i+k] = x[i+int(ix[k]&7)]
		}
	}
}

func clipF32Go(dst, a, lo, hi *float32, n int) {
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

func clipF64Go(dst, a, lo, hi *float64, n int) {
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

func expF32Go(dst, a *float32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = expScalarF32(x[i])
	}
}

func expF64Go(dst, a *float64, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = expScalarF64(x[i])
	}
}

func exp2F32Go(dst, a *float32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = exp2ScalarF32(x[i])
	}
}

func exp2F64Go(dst, a *float64, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = exp2ScalarF64(x[i])
	}
}

func logF32Go(dst, a *float32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = logScalarF32(x[i])
	}
}

func logF64Go(dst, a *float64, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = logScalarF64(x[i])
	}
}

func log2F32Go(dst, a *float32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = log2ScalarF32(x[i])
	}
}

func log2F64Go(dst, a *float64, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = log2ScalarF64(x[i])
	}
}

func log10F32Go(dst, a *float32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = log10ScalarF32(x[i])
	}
}

func log10F64Go(dst, a *float64, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = log10ScalarF64(x[i])
	}
}

func powF32Go(dst, a, b *float32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = powScalarF32(x[i], y[i])
	}
}

func powF64Go(dst, a, b *float64, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = powScalarF64(x[i], y[i])
	}
}

func sinEvalBlockF32Go(dst, xr, n, a *float32, length int) {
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

func cosEvalBlockF32Go(dst, xr, n, a *float32, length int) {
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

func sinEvalBlockF64Go(dst, xr, n, a *float64, length int) {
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

func cosEvalBlockF64Go(dst, xr, n, a *float64, length int) {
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

func tanEvalBlockF32Go(dst, xr, n, a *float32, length int) {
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

func tanEvalBlockF64Go(dst, xr, n, a *float64, length int) {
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

func trigReduceBlockF32Go(ax, n, xr, a *float32) int {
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

func trigReduceBlockF64Go(ax, n, xr, a *float64) int {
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
