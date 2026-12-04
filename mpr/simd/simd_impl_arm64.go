// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT
//go:build arm64

package simd

// 分派层，由 dispatch_gen.py 按 simd_amd64.go 的 *AVX2 声明生成；新增核时同步声明后重跑。

func rsqrtF32(dst, a *float32, n int) {
	rsqrtF32Go(dst, a, n)
}

func rcpF32(dst, a *float32, n int) {
	rcpF32Go(dst, a, n)
}

func rsqrtF64(dst, a *float64, n int) {
	rsqrtF64Go(dst, a, n)
}

func rcpF64(dst, a *float64, n int) {
	rcpF64Go(dst, a, n)
}

func dotF32(a, b *float32, n int) float32 {
	return dotF32Go(a, b, n)
}

func dotF64(a, b *float64, n int) float64 {
	return dotF64Go(a, b, n)
}

func hypotF32(dst, a, b *float32, n int) {
	hypotF32Go(dst, a, b, n)
}

func hypotF64(dst, a, b *float64, n int) {
	hypotF64Go(dst, a, b, n)
}

func trig20PiF64(n, xr, ax *float64, length int) {
	trig20PiF64Go(n, xr, ax, length)
}

func trigMediumF64(n, xr, ax *float64, length int) {
	trigMediumF64Go(n, xr, ax, length)
}

func floorF32(dst, a *float32, n int) {
	floorF32Go(dst, a, n)
}

func floorF64(dst, a *float64, n int) {
	floorF64Go(dst, a, n)
}

func ceilF32(dst, a *float32, n int) {
	ceilF32Go(dst, a, n)
}

func ceilF64(dst, a *float64, n int) {
	ceilF64Go(dst, a, n)
}

func truncF32(dst, a *float32, n int) {
	truncF32Go(dst, a, n)
}

func truncF64(dst, a *float64, n int) {
	truncF64Go(dst, a, n)
}

func nearbyintF32(dst, a *float32, n int) {
	nearbyintF32Go(dst, a, n)
}

func nearbyintF64(dst, a *float64, n int) {
	nearbyintF64Go(dst, a, n)
}

func reduceMulF32(a *float32, n int) float32 {
	return reduceMulF32Go(a, n)
}

func reduceMulF64(a *float64, n int) float64 {
	return reduceMulF64Go(a, n)
}
