// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package simd

import (
	"math"
	"unsafe"
)

// Go 兜底，函数名带 Go 后缀；参数与汇编核同形，n 为 lane 宽度的倍数。
// 有原生核的运算(f32/f64 的加减乘除、FMA、开方、最值、归约、绝对值与取负)
// 在 simd_scalar.go(标量)与 simd_arm64.s(NEON)里, 这里只保留其余部分;
// 选路见 simd_impl_*.go。

func rsqrtF32Go(dst, a *float32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = 1 / float32(math.Sqrt(float64(x[i])))
	}
}

func rcpF32Go(dst, a *float32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = 1 / x[i]
	}
}

func rsqrtF64Go(dst, a *float64, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = 1 / math.Sqrt(x[i])
	}
}

func rcpF64Go(dst, a *float64, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = 1 / x[i]
	}
}

// f32ToI32 复现 vcvttps2dq：向零截断，NaN 与越界值取 math.MinInt32。
func f32ToI32(x float32) int32 {
	if math.IsNaN(float64(x)) || x >= 2147483648 || x < -2147483648 {
		return math.MinInt32
	}
	return int32(x)
}

func dotF32Go(a, b *float32, n int) float32 {
	x, y := unsafe.Slice(a, n), unsafe.Slice(b, n)
	var acc [8]float32
	for i := 0; i < n; i += 8 {
		for j := range acc {
			acc[j] = float32(math.FMA(float64(x[i+j]), float64(y[i+j]), float64(acc[j])))
		}
	}
	return ((acc[0] + acc[4]) + (acc[2] + acc[6])) + ((acc[1] + acc[5]) + (acc[3] + acc[7]))
}

func dotF64Go(a, b *float64, n int) float64 {
	x, y := unsafe.Slice(a, n), unsafe.Slice(b, n)
	var acc [4]float64
	for i := 0; i < n; i += 4 {
		for j := range acc {
			acc[j] = math.FMA(x[i+j], y[i+j], acc[j])
		}
	}
	return (acc[0] + acc[2]) + (acc[1] + acc[3])
}

func hypotF32Go(dst, a, b *float32, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		sum := float32(math.FMA(float64(x[i]), float64(x[i]), float64(y[i]*y[i])))
		d[i] = float32(math.Sqrt(float64(sum)))
	}
}

func hypotF64Go(dst, a, b *float64, n int) {
	d, x, y := unsafe.Slice(dst, n), unsafe.Slice(a, n), unsafe.Slice(b, n)
	for i := range d {
		d[i] = math.Sqrt(math.FMA(x[i], x[i], y[i]*y[i]))
	}
}

func floorF32Go(dst, a *float32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = float32(math.Floor(float64(x[i])))
	}
}

func floorF64Go(dst, a *float64, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = math.Floor(x[i])
	}
}

func ceilF32Go(dst, a *float32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = float32(math.Ceil(float64(x[i])))
	}
}

func ceilF64Go(dst, a *float64, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = math.Ceil(x[i])
	}
}

func truncF32Go(dst, a *float32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = float32(math.Trunc(float64(x[i])))
	}
}

func truncF64Go(dst, a *float64, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = math.Trunc(x[i])
	}
}

func nearbyintF32Go(dst, a *float32, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = float32(math.RoundToEven(float64(x[i])))
	}
}

func nearbyintF64Go(dst, a *float64, n int) {
	d, x := unsafe.Slice(dst, n), unsafe.Slice(a, n)
	for i := range d {
		d[i] = math.RoundToEven(x[i])
	}
}

func reduceMulF32Go(a *float32, n int) float32 {
	x := unsafe.Slice(a, n)
	var acc [8]float32
	for i := range acc {
		acc[i] = 1
	}
	for i := 0; i < n; i += 8 {
		for j := range acc {
			acc[j] *= x[i+j]
		}
	}
	return ((acc[0] * acc[4]) * (acc[2] * acc[6])) * ((acc[1] * acc[5]) * (acc[3] * acc[7]))
}

func reduceMulF64Go(a *float64, n int) float64 {
	x := unsafe.Slice(a, n)
	var acc [4]float64
	for i := range acc {
		acc[i] = 1
	}
	for i := 0; i < n; i += 4 {
		for j := range acc {
			acc[j] *= x[i+j]
		}
	}
	return (acc[0] * acc[2]) * (acc[1] * acc[3])
}

func trigMediumF64Go(n, xr, ax *float64, length int) {
	nn := unsafe.Slice(n, length)
	x := unsafe.Slice(xr, length)
	a := unsafe.Slice(ax, length)
	for i := range nn {
		fnv := math.RoundToEven(a[i] * trig2OverPid)
		nn[i] = quadrantF64(fnv)
		r := a[i] - fnv*trigPio2d1
		t := r
		w := fnv * trigPio2d2
		r = t - w
		w = fnv*trigPio2d2t - ((t - r) - w)
		t = r
		w = fnv * trigPio2d3
		r = t - w
		w = fnv*trigPio2d3t - ((t - r) - w)
		x[i] = r - w
	}
}

func trig20PiF64Go(n, xr, ax *float64, length int) {
	nn := unsafe.Slice(n, length)
	x := unsafe.Slice(xr, length)
	a := unsafe.Slice(ax, length)
	for i := range nn {
		xi := math.RoundToEven(a[i] * trig2OverPid)
		nn[i] = quadrantF64(xi)
		x[i] = math.FMA(-xi, trigPio2d1, a[i]) - xi*trigPio2d2 - xi*trigPio2d3
	}
}

// trigReduceBlockF32 / trigReduceBlockF64 的标量兜底: 取绝对值后走整段归约,
// 恒返回 0(已处理)。
