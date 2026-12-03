// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT
//go:build !amd64.v3

package simd

import (
	"math"
	"unsafe"
)

// 非 AVX2 构建的标量兜底；参数与汇编版同形，n 为 lane 宽度的倍数。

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

func rsqrtF64(dst, a *float64, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = 1 / math.Sqrt(x[i])
	}
}

func rcpF64(dst, a *float64, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = 1 / x[i]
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
