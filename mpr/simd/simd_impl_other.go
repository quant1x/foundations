// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT
//go:build !amd64 && !arm64

package simd

// 分派层，由 dispatch_gen.py 按 simd_amd64.go 的 *AVX2 声明生成；新增核时同步声明后重跑。

func addF32(dst, a, b *float32, n int) {
	addF32Go(dst, a, b, n)
}

func subF32(dst, a, b *float32, n int) {
	subF32Go(dst, a, b, n)
}

func mulF32(dst, a, b *float32, n int) {
	mulF32Go(dst, a, b, n)
}

func divF32(dst, a, b *float32, n int) {
	divF32Go(dst, a, b, n)
}

func fmaF32(dst, a, b, c *float32, n int) {
	fmaF32Go(dst, a, b, c, n)
}

func sqrtF32(dst, a *float32, n int) {
	sqrtF32Go(dst, a, n)
}

func rsqrtF32(dst, a *float32, n int) {
	rsqrtF32Go(dst, a, n)
}

func rcpF32(dst, a *float32, n int) {
	rcpF32Go(dst, a, n)
}

func minF32(dst, a, b *float32, n int) {
	minF32Go(dst, a, b, n)
}

func maxF32(dst, a, b *float32, n int) {
	maxF32Go(dst, a, b, n)
}

func reduceAddF32(a *float32, n int) float32 {
	return reduceAddF32Go(a, n)
}

func addF64(dst, a, b *float64, n int) {
	addF64Go(dst, a, b, n)
}

func subF64(dst, a, b *float64, n int) {
	subF64Go(dst, a, b, n)
}

func mulF64(dst, a, b *float64, n int) {
	mulF64Go(dst, a, b, n)
}

func divF64(dst, a, b *float64, n int) {
	divF64Go(dst, a, b, n)
}

func fmaF64(dst, a, b, c *float64, n int) {
	fmaF64Go(dst, a, b, c, n)
}

func sqrtF64(dst, a *float64, n int) {
	sqrtF64Go(dst, a, n)
}

func rsqrtF64(dst, a *float64, n int) {
	rsqrtF64Go(dst, a, n)
}

func rcpF64(dst, a *float64, n int) {
	rcpF64Go(dst, a, n)
}

func minF64(dst, a, b *float64, n int) {
	minF64Go(dst, a, b, n)
}

func maxF64(dst, a, b *float64, n int) {
	maxF64Go(dst, a, b, n)
}

func reduceAddF64(a *float64, n int) float64 {
	return reduceAddF64Go(a, n)
}

func addI8(dst, a, b *int8, n int) {
	addI8Go(dst, a, b, n)
}

func subI8(dst, a, b *int8, n int) {
	subI8Go(dst, a, b, n)
}

func minI8(dst, a, b *int8, n int) {
	minI8Go(dst, a, b, n)
}

func maxI8(dst, a, b *int8, n int) {
	maxI8Go(dst, a, b, n)
}

func addU8(dst, a, b *uint8, n int) {
	addU8Go(dst, a, b, n)
}

func subU8(dst, a, b *uint8, n int) {
	subU8Go(dst, a, b, n)
}

func minU8(dst, a, b *uint8, n int) {
	minU8Go(dst, a, b, n)
}

func maxU8(dst, a, b *uint8, n int) {
	maxU8Go(dst, a, b, n)
}

func addI16(dst, a, b *int16, n int) {
	addI16Go(dst, a, b, n)
}

func subI16(dst, a, b *int16, n int) {
	subI16Go(dst, a, b, n)
}

func mulI16(dst, a, b *int16, n int) {
	mulI16Go(dst, a, b, n)
}

func minI16(dst, a, b *int16, n int) {
	minI16Go(dst, a, b, n)
}

func maxI16(dst, a, b *int16, n int) {
	maxI16Go(dst, a, b, n)
}

func addU16(dst, a, b *uint16, n int) {
	addU16Go(dst, a, b, n)
}

func subU16(dst, a, b *uint16, n int) {
	subU16Go(dst, a, b, n)
}

func mulU16(dst, a, b *uint16, n int) {
	mulU16Go(dst, a, b, n)
}

func minU16(dst, a, b *uint16, n int) {
	minU16Go(dst, a, b, n)
}

func maxU16(dst, a, b *uint16, n int) {
	maxU16Go(dst, a, b, n)
}

func addI32(dst, a, b *int32, n int) {
	addI32Go(dst, a, b, n)
}

func subI32(dst, a, b *int32, n int) {
	subI32Go(dst, a, b, n)
}

func mulI32(dst, a, b *int32, n int) {
	mulI32Go(dst, a, b, n)
}

func minI32(dst, a, b *int32, n int) {
	minI32Go(dst, a, b, n)
}

func maxI32(dst, a, b *int32, n int) {
	maxI32Go(dst, a, b, n)
}

func addU32(dst, a, b *uint32, n int) {
	addU32Go(dst, a, b, n)
}

func subU32(dst, a, b *uint32, n int) {
	subU32Go(dst, a, b, n)
}

func mulU32(dst, a, b *uint32, n int) {
	mulU32Go(dst, a, b, n)
}

func minU32(dst, a, b *uint32, n int) {
	minU32Go(dst, a, b, n)
}

func maxU32(dst, a, b *uint32, n int) {
	maxU32Go(dst, a, b, n)
}

func addI64(dst, a, b *int64, n int) {
	addI64Go(dst, a, b, n)
}

func subI64(dst, a, b *int64, n int) {
	subI64Go(dst, a, b, n)
}

func addU64(dst, a, b *uint64, n int) {
	addU64Go(dst, a, b, n)
}

func subU64(dst, a, b *uint64, n int) {
	subU64Go(dst, a, b, n)
}

func absF32(dst, a *float32, n int) {
	absF32Go(dst, a, n)
}

func negF32(dst, a *float32, n int) {
	negF32Go(dst, a, n)
}

func cmpEqF32(mask *uint32, a, b *float32, n int) {
	cmpEqF32Go(mask, a, b, n)
}

func cmpNeF32(mask *uint32, a, b *float32, n int) {
	cmpNeF32Go(mask, a, b, n)
}

func cmpLtF32(mask *uint32, a, b *float32, n int) {
	cmpLtF32Go(mask, a, b, n)
}

func cmpLeF32(mask *uint32, a, b *float32, n int) {
	cmpLeF32Go(mask, a, b, n)
}

func cmpGtF32(mask *uint32, a, b *float32, n int) {
	cmpGtF32Go(mask, a, b, n)
}

func cmpGeF32(mask *uint32, a, b *float32, n int) {
	cmpGeF32Go(mask, a, b, n)
}

func selectF32(dst, a, b *float32, mask *uint32, n int) {
	selectF32Go(dst, a, b, mask, n)
}

func absF64(dst, a *float64, n int) {
	absF64Go(dst, a, n)
}

func negF64(dst, a *float64, n int) {
	negF64Go(dst, a, n)
}

func cmpEqF64(mask *uint64, a, b *float64, n int) {
	cmpEqF64Go(mask, a, b, n)
}

func cmpNeF64(mask *uint64, a, b *float64, n int) {
	cmpNeF64Go(mask, a, b, n)
}

func cmpLtF64(mask *uint64, a, b *float64, n int) {
	cmpLtF64Go(mask, a, b, n)
}

func cmpLeF64(mask *uint64, a, b *float64, n int) {
	cmpLeF64Go(mask, a, b, n)
}

func cmpGtF64(mask *uint64, a, b *float64, n int) {
	cmpGtF64Go(mask, a, b, n)
}

func cmpGeF64(mask *uint64, a, b *float64, n int) {
	cmpGeF64Go(mask, a, b, n)
}

func selectF64(dst, a, b *float64, mask *uint64, n int) {
	selectF64Go(dst, a, b, mask, n)
}

func toInt32(dst *int32, a *float32, n int) {
	toInt32Go(dst, a, n)
}

func toFloat32(dst *float32, a *int32, n int) {
	toFloat32Go(dst, a, n)
}

func widenF32(dst *float64, a *float32, n int) {
	widenF32Go(dst, a, n)
}

func narrowF64(dst *float32, a *float64, n int) {
	narrowF64Go(dst, a, n)
}

func swizzleF32(dst, a *float32, idx *uint32, n int) {
	swizzleF32Go(dst, a, idx, n)
}

func clipF32(dst, a, lo, hi *float32, n int) {
	clipF32Go(dst, a, lo, hi, n)
}

func clipF64(dst, a, lo, hi *float64, n int) {
	clipF64Go(dst, a, lo, hi, n)
}

func dotF32(a, b *float32, n int) float32 {
	return dotF32Go(a, b, n)
}

func dotF64(a, b *float64, n int) float64 {
	return dotF64Go(a, b, n)
}

func expF32(dst, a *float32, n int) {
	expF32Go(dst, a, n)
}

func expF64(dst, a *float64, n int) {
	expF64Go(dst, a, n)
}

func logF32(dst, a *float32, n int) {
	logF32Go(dst, a, n)
}

func logF64(dst, a *float64, n int) {
	logF64Go(dst, a, n)
}

func exp2F32(dst, a *float32, n int) {
	exp2F32Go(dst, a, n)
}

func exp2F64(dst, a *float64, n int) {
	exp2F64Go(dst, a, n)
}

func log2F32(dst, a *float32, n int) {
	log2F32Go(dst, a, n)
}

func log2F64(dst, a *float64, n int) {
	log2F64Go(dst, a, n)
}

func log10F32(dst, a *float32, n int) {
	log10F32Go(dst, a, n)
}

func log10F64(dst, a *float64, n int) {
	log10F64Go(dst, a, n)
}

func hypotF32(dst, a, b *float32, n int) {
	hypotF32Go(dst, a, b, n)
}

func hypotF64(dst, a, b *float64, n int) {
	hypotF64Go(dst, a, b, n)
}

func sinEvalBlockF32(dst, xr, n, a *float32, length int) {
	sinEvalBlockF32Go(dst, xr, n, a, length)
}

func cosEvalBlockF32(dst, xr, n, a *float32, length int) {
	cosEvalBlockF32Go(dst, xr, n, a, length)
}

func sinEvalBlockF64(dst, xr, n, a *float64, length int) {
	sinEvalBlockF64Go(dst, xr, n, a, length)
}

func cosEvalBlockF64(dst, xr, n, a *float64, length int) {
	cosEvalBlockF64Go(dst, xr, n, a, length)
}

func tanEvalBlockF32(dst, xr, n, a *float32, length int) {
	tanEvalBlockF32Go(dst, xr, n, a, length)
}

func tanEvalBlockF64(dst, xr, n, a *float64, length int) {
	tanEvalBlockF64Go(dst, xr, n, a, length)
}

func trig20PiF64(n, xr, ax *float64, length int) {
	trig20PiF64Go(n, xr, ax, length)
}

func trigMediumF64(n, xr, ax *float64, length int) {
	trigMediumF64Go(n, xr, ax, length)
}

func trigReduceBlockF32(ax, n, xr, a *float32) int {
	return trigReduceBlockF32Go(ax, n, xr, a)
}

func trigReduceBlockF64(ax, n, xr, a *float64) int {
	return trigReduceBlockF64Go(ax, n, xr, a)
}

func powF32(dst, a, b *float32, n int) {
	powF32Go(dst, a, b, n)
}

func powF64(dst, a, b *float64, n int) {
	powF64Go(dst, a, b, n)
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

func negI8(dst, a *int8, n int) {
	negI8Go(dst, a, n)
}

func negU8(dst, a *uint8, n int) {
	negU8Go(dst, a, n)
}

func negI16(dst, a *int16, n int) {
	negI16Go(dst, a, n)
}

func negU16(dst, a *uint16, n int) {
	negU16Go(dst, a, n)
}

func negI32(dst, a *int32, n int) {
	negI32Go(dst, a, n)
}

func negU32(dst, a *uint32, n int) {
	negU32Go(dst, a, n)
}

func negI64(dst, a *int64, n int) {
	negI64Go(dst, a, n)
}

func negU64(dst, a *uint64, n int) {
	negU64Go(dst, a, n)
}

func absIntI8(dst, a *int8, n int) {
	absIntI8Go(dst, a, n)
}

func absIntI16(dst, a *int16, n int) {
	absIntI16Go(dst, a, n)
}

func absIntI32(dst, a *int32, n int) {
	absIntI32Go(dst, a, n)
}

func minI64(dst, a, b *int64, n int) {
	minI64Go(dst, a, b, n)
}

func maxI64(dst, a, b *int64, n int) {
	maxI64Go(dst, a, b, n)
}

func absIntI64(dst, a *int64, n int) {
	absIntI64Go(dst, a, n)
}

func minU64(dst, a, b *uint64, n int) {
	minU64Go(dst, a, b, n)
}

func maxU64(dst, a, b *uint64, n int) {
	maxU64Go(dst, a, b, n)
}

func clipI32(dst, a, lo, hi *int32, n int) {
	clipI32Go(dst, a, lo, hi, n)
}

func clipU32(dst, a, lo, hi *uint32, n int) {
	clipU32Go(dst, a, lo, hi, n)
}

func reduceMulF32(a *float32, n int) float32 {
	return reduceMulF32Go(a, n)
}

func reduceMulF64(a *float64, n int) float64 {
	return reduceMulF64Go(a, n)
}
