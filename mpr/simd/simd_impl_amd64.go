// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT
//go:build amd64

package simd

// 分派层，由 dispatch_gen.py 按 simd_amd64.go 的 *AVX2 声明生成；新增核时同步声明后重跑。

func addF32(dst, a, b *float32, n int) {
	if avx2() {
		addF32AVX2(dst, a, b, n)
		return
	}
	addF32Go(dst, a, b, n)
}

func subF32(dst, a, b *float32, n int) {
	if avx2() {
		subF32AVX2(dst, a, b, n)
		return
	}
	subF32Go(dst, a, b, n)
}

func mulF32(dst, a, b *float32, n int) {
	if avx2() {
		mulF32AVX2(dst, a, b, n)
		return
	}
	mulF32Go(dst, a, b, n)
}

func divF32(dst, a, b *float32, n int) {
	if avx2() {
		divF32AVX2(dst, a, b, n)
		return
	}
	divF32Go(dst, a, b, n)
}

func fmaF32(dst, a, b, c *float32, n int) {
	if avx2() {
		fmaF32AVX2(dst, a, b, c, n)
		return
	}
	fmaF32Go(dst, a, b, c, n)
}

func sqrtF32(dst, a *float32, n int) {
	if avx2() {
		sqrtF32AVX2(dst, a, n)
		return
	}
	sqrtF32Go(dst, a, n)
}

func rsqrtF32(dst, a *float32, n int) {
	if avx2() {
		rsqrtF32AVX2(dst, a, n)
		return
	}
	rsqrtF32Go(dst, a, n)
}

func rcpF32(dst, a *float32, n int) {
	if avx2() {
		rcpF32AVX2(dst, a, n)
		return
	}
	rcpF32Go(dst, a, n)
}

func minF32(dst, a, b *float32, n int) {
	if avx2() {
		minF32AVX2(dst, a, b, n)
		return
	}
	minF32Go(dst, a, b, n)
}

func maxF32(dst, a, b *float32, n int) {
	if avx2() {
		maxF32AVX2(dst, a, b, n)
		return
	}
	maxF32Go(dst, a, b, n)
}

func reduceAddF32(a *float32, n int) float32 {
	if avx2() {
		return reduceAddF32AVX2(a, n)
	}
	return reduceAddF32Go(a, n)
}

func addF64(dst, a, b *float64, n int) {
	if avx2() {
		addF64AVX2(dst, a, b, n)
		return
	}
	addF64Go(dst, a, b, n)
}

func subF64(dst, a, b *float64, n int) {
	if avx2() {
		subF64AVX2(dst, a, b, n)
		return
	}
	subF64Go(dst, a, b, n)
}

func mulF64(dst, a, b *float64, n int) {
	if avx2() {
		mulF64AVX2(dst, a, b, n)
		return
	}
	mulF64Go(dst, a, b, n)
}

func divF64(dst, a, b *float64, n int) {
	if avx2() {
		divF64AVX2(dst, a, b, n)
		return
	}
	divF64Go(dst, a, b, n)
}

func fmaF64(dst, a, b, c *float64, n int) {
	if avx2() {
		fmaF64AVX2(dst, a, b, c, n)
		return
	}
	fmaF64Go(dst, a, b, c, n)
}

func sqrtF64(dst, a *float64, n int) {
	if avx2() {
		sqrtF64AVX2(dst, a, n)
		return
	}
	sqrtF64Go(dst, a, n)
}

func rsqrtF64(dst, a *float64, n int) {
	if avx2() {
		rsqrtF64AVX2(dst, a, n)
		return
	}
	rsqrtF64Go(dst, a, n)
}

func rcpF64(dst, a *float64, n int) {
	if avx2() {
		rcpF64AVX2(dst, a, n)
		return
	}
	rcpF64Go(dst, a, n)
}

func minF64(dst, a, b *float64, n int) {
	if avx2() {
		minF64AVX2(dst, a, b, n)
		return
	}
	minF64Go(dst, a, b, n)
}

func maxF64(dst, a, b *float64, n int) {
	if avx2() {
		maxF64AVX2(dst, a, b, n)
		return
	}
	maxF64Go(dst, a, b, n)
}

func reduceAddF64(a *float64, n int) float64 {
	if avx2() {
		return reduceAddF64AVX2(a, n)
	}
	return reduceAddF64Go(a, n)
}

func addI8(dst, a, b *int8, n int) {
	if avx2() {
		addI8AVX2(dst, a, b, n)
		return
	}
	addI8Go(dst, a, b, n)
}

func subI8(dst, a, b *int8, n int) {
	if avx2() {
		subI8AVX2(dst, a, b, n)
		return
	}
	subI8Go(dst, a, b, n)
}

func minI8(dst, a, b *int8, n int) {
	if avx2() {
		minI8AVX2(dst, a, b, n)
		return
	}
	minI8Go(dst, a, b, n)
}

func maxI8(dst, a, b *int8, n int) {
	if avx2() {
		maxI8AVX2(dst, a, b, n)
		return
	}
	maxI8Go(dst, a, b, n)
}

func addU8(dst, a, b *uint8, n int) {
	if avx2() {
		addU8AVX2(dst, a, b, n)
		return
	}
	addU8Go(dst, a, b, n)
}

func subU8(dst, a, b *uint8, n int) {
	if avx2() {
		subU8AVX2(dst, a, b, n)
		return
	}
	subU8Go(dst, a, b, n)
}

func minU8(dst, a, b *uint8, n int) {
	if avx2() {
		minU8AVX2(dst, a, b, n)
		return
	}
	minU8Go(dst, a, b, n)
}

func maxU8(dst, a, b *uint8, n int) {
	if avx2() {
		maxU8AVX2(dst, a, b, n)
		return
	}
	maxU8Go(dst, a, b, n)
}

func addI16(dst, a, b *int16, n int) {
	if avx2() {
		addI16AVX2(dst, a, b, n)
		return
	}
	addI16Go(dst, a, b, n)
}

func subI16(dst, a, b *int16, n int) {
	if avx2() {
		subI16AVX2(dst, a, b, n)
		return
	}
	subI16Go(dst, a, b, n)
}

func mulI16(dst, a, b *int16, n int) {
	if avx2() {
		mulI16AVX2(dst, a, b, n)
		return
	}
	mulI16Go(dst, a, b, n)
}

func minI16(dst, a, b *int16, n int) {
	if avx2() {
		minI16AVX2(dst, a, b, n)
		return
	}
	minI16Go(dst, a, b, n)
}

func maxI16(dst, a, b *int16, n int) {
	if avx2() {
		maxI16AVX2(dst, a, b, n)
		return
	}
	maxI16Go(dst, a, b, n)
}

func addU16(dst, a, b *uint16, n int) {
	if avx2() {
		addU16AVX2(dst, a, b, n)
		return
	}
	addU16Go(dst, a, b, n)
}

func subU16(dst, a, b *uint16, n int) {
	if avx2() {
		subU16AVX2(dst, a, b, n)
		return
	}
	subU16Go(dst, a, b, n)
}

func mulU16(dst, a, b *uint16, n int) {
	if avx2() {
		mulU16AVX2(dst, a, b, n)
		return
	}
	mulU16Go(dst, a, b, n)
}

func minU16(dst, a, b *uint16, n int) {
	if avx2() {
		minU16AVX2(dst, a, b, n)
		return
	}
	minU16Go(dst, a, b, n)
}

func maxU16(dst, a, b *uint16, n int) {
	if avx2() {
		maxU16AVX2(dst, a, b, n)
		return
	}
	maxU16Go(dst, a, b, n)
}

func addI32(dst, a, b *int32, n int) {
	if avx2() {
		addI32AVX2(dst, a, b, n)
		return
	}
	addI32Go(dst, a, b, n)
}

func subI32(dst, a, b *int32, n int) {
	if avx2() {
		subI32AVX2(dst, a, b, n)
		return
	}
	subI32Go(dst, a, b, n)
}

func mulI32(dst, a, b *int32, n int) {
	if avx2() {
		mulI32AVX2(dst, a, b, n)
		return
	}
	mulI32Go(dst, a, b, n)
}

func minI32(dst, a, b *int32, n int) {
	if avx2() {
		minI32AVX2(dst, a, b, n)
		return
	}
	minI32Go(dst, a, b, n)
}

func maxI32(dst, a, b *int32, n int) {
	if avx2() {
		maxI32AVX2(dst, a, b, n)
		return
	}
	maxI32Go(dst, a, b, n)
}

func addU32(dst, a, b *uint32, n int) {
	if avx2() {
		addU32AVX2(dst, a, b, n)
		return
	}
	addU32Go(dst, a, b, n)
}

func subU32(dst, a, b *uint32, n int) {
	if avx2() {
		subU32AVX2(dst, a, b, n)
		return
	}
	subU32Go(dst, a, b, n)
}

func mulU32(dst, a, b *uint32, n int) {
	if avx2() {
		mulU32AVX2(dst, a, b, n)
		return
	}
	mulU32Go(dst, a, b, n)
}

func minU32(dst, a, b *uint32, n int) {
	if avx2() {
		minU32AVX2(dst, a, b, n)
		return
	}
	minU32Go(dst, a, b, n)
}

func maxU32(dst, a, b *uint32, n int) {
	if avx2() {
		maxU32AVX2(dst, a, b, n)
		return
	}
	maxU32Go(dst, a, b, n)
}

func addI64(dst, a, b *int64, n int) {
	if avx2() {
		addI64AVX2(dst, a, b, n)
		return
	}
	addI64Go(dst, a, b, n)
}

func subI64(dst, a, b *int64, n int) {
	if avx2() {
		subI64AVX2(dst, a, b, n)
		return
	}
	subI64Go(dst, a, b, n)
}

func addU64(dst, a, b *uint64, n int) {
	if avx2() {
		addU64AVX2(dst, a, b, n)
		return
	}
	addU64Go(dst, a, b, n)
}

func subU64(dst, a, b *uint64, n int) {
	if avx2() {
		subU64AVX2(dst, a, b, n)
		return
	}
	subU64Go(dst, a, b, n)
}

func absF32(dst, a *float32, n int) {
	if avx2() {
		absF32AVX2(dst, a, n)
		return
	}
	absF32Go(dst, a, n)
}

func negF32(dst, a *float32, n int) {
	if avx2() {
		negF32AVX2(dst, a, n)
		return
	}
	negF32Go(dst, a, n)
}

func cmpEqF32(mask *uint32, a, b *float32, n int) {
	if avx2() {
		cmpEqF32AVX2(mask, a, b, n)
		return
	}
	cmpEqF32Go(mask, a, b, n)
}

func cmpNeF32(mask *uint32, a, b *float32, n int) {
	if avx2() {
		cmpNeF32AVX2(mask, a, b, n)
		return
	}
	cmpNeF32Go(mask, a, b, n)
}

func cmpLtF32(mask *uint32, a, b *float32, n int) {
	if avx2() {
		cmpLtF32AVX2(mask, a, b, n)
		return
	}
	cmpLtF32Go(mask, a, b, n)
}

func cmpLeF32(mask *uint32, a, b *float32, n int) {
	if avx2() {
		cmpLeF32AVX2(mask, a, b, n)
		return
	}
	cmpLeF32Go(mask, a, b, n)
}

func cmpGtF32(mask *uint32, a, b *float32, n int) {
	if avx2() {
		cmpGtF32AVX2(mask, a, b, n)
		return
	}
	cmpGtF32Go(mask, a, b, n)
}

func cmpGeF32(mask *uint32, a, b *float32, n int) {
	if avx2() {
		cmpGeF32AVX2(mask, a, b, n)
		return
	}
	cmpGeF32Go(mask, a, b, n)
}

func selectF32(dst, a, b *float32, mask *uint32, n int) {
	if avx2() {
		selectF32AVX2(dst, a, b, mask, n)
		return
	}
	selectF32Go(dst, a, b, mask, n)
}

func absF64(dst, a *float64, n int) {
	if avx2() {
		absF64AVX2(dst, a, n)
		return
	}
	absF64Go(dst, a, n)
}

func negF64(dst, a *float64, n int) {
	if avx2() {
		negF64AVX2(dst, a, n)
		return
	}
	negF64Go(dst, a, n)
}

func cmpEqF64(mask *uint64, a, b *float64, n int) {
	if avx2() {
		cmpEqF64AVX2(mask, a, b, n)
		return
	}
	cmpEqF64Go(mask, a, b, n)
}

func cmpNeF64(mask *uint64, a, b *float64, n int) {
	if avx2() {
		cmpNeF64AVX2(mask, a, b, n)
		return
	}
	cmpNeF64Go(mask, a, b, n)
}

func cmpLtF64(mask *uint64, a, b *float64, n int) {
	if avx2() {
		cmpLtF64AVX2(mask, a, b, n)
		return
	}
	cmpLtF64Go(mask, a, b, n)
}

func cmpLeF64(mask *uint64, a, b *float64, n int) {
	if avx2() {
		cmpLeF64AVX2(mask, a, b, n)
		return
	}
	cmpLeF64Go(mask, a, b, n)
}

func cmpGtF64(mask *uint64, a, b *float64, n int) {
	if avx2() {
		cmpGtF64AVX2(mask, a, b, n)
		return
	}
	cmpGtF64Go(mask, a, b, n)
}

func cmpGeF64(mask *uint64, a, b *float64, n int) {
	if avx2() {
		cmpGeF64AVX2(mask, a, b, n)
		return
	}
	cmpGeF64Go(mask, a, b, n)
}

func selectF64(dst, a, b *float64, mask *uint64, n int) {
	if avx2() {
		selectF64AVX2(dst, a, b, mask, n)
		return
	}
	selectF64Go(dst, a, b, mask, n)
}

func toInt32(dst *int32, a *float32, n int) {
	if avx2() {
		toInt32AVX2(dst, a, n)
		return
	}
	toInt32Go(dst, a, n)
}

func toFloat32(dst *float32, a *int32, n int) {
	if avx2() {
		toFloat32AVX2(dst, a, n)
		return
	}
	toFloat32Go(dst, a, n)
}

func widenF32(dst *float64, a *float32, n int) {
	if avx2() {
		widenF32AVX2(dst, a, n)
		return
	}
	widenF32Go(dst, a, n)
}

func narrowF64(dst *float32, a *float64, n int) {
	if avx2() {
		narrowF64AVX2(dst, a, n)
		return
	}
	narrowF64Go(dst, a, n)
}

func swizzleF32(dst, a *float32, idx *uint32, n int) {
	if avx2() {
		swizzleF32AVX2(dst, a, idx, n)
		return
	}
	swizzleF32Go(dst, a, idx, n)
}

func clipF32(dst, a, lo, hi *float32, n int) {
	if avx2() {
		clipF32AVX2(dst, a, lo, hi, n)
		return
	}
	clipF32Go(dst, a, lo, hi, n)
}

func clipF64(dst, a, lo, hi *float64, n int) {
	if avx2() {
		clipF64AVX2(dst, a, lo, hi, n)
		return
	}
	clipF64Go(dst, a, lo, hi, n)
}

func dotF32(a, b *float32, n int) float32 {
	if avx2() {
		return dotF32AVX2(a, b, n)
	}
	return dotF32Go(a, b, n)
}

func dotF64(a, b *float64, n int) float64 {
	if avx2() {
		return dotF64AVX2(a, b, n)
	}
	return dotF64Go(a, b, n)
}

func expF32(dst, a *float32, n int) {
	if avx2() {
		expF32AVX2(dst, a, n)
		return
	}
	expF32Go(dst, a, n)
}

func expF64(dst, a *float64, n int) {
	if avx2() {
		expF64AVX2(dst, a, n)
		return
	}
	expF64Go(dst, a, n)
}

func logF32(dst, a *float32, n int) {
	if avx2() {
		logF32AVX2(dst, a, n)
		return
	}
	logF32Go(dst, a, n)
}

func logF64(dst, a *float64, n int) {
	if avx2() {
		logF64AVX2(dst, a, n)
		return
	}
	logF64Go(dst, a, n)
}

func exp2F32(dst, a *float32, n int) {
	if avx2() {
		exp2F32AVX2(dst, a, n)
		return
	}
	exp2F32Go(dst, a, n)
}

func exp2F64(dst, a *float64, n int) {
	if avx2() {
		exp2F64AVX2(dst, a, n)
		return
	}
	exp2F64Go(dst, a, n)
}

func log2F32(dst, a *float32, n int) {
	if avx2() {
		log2F32AVX2(dst, a, n)
		return
	}
	log2F32Go(dst, a, n)
}

func log2F64(dst, a *float64, n int) {
	if avx2() {
		log2F64AVX2(dst, a, n)
		return
	}
	log2F64Go(dst, a, n)
}

func log10F32(dst, a *float32, n int) {
	if avx2() {
		log10F32AVX2(dst, a, n)
		return
	}
	log10F32Go(dst, a, n)
}

func log10F64(dst, a *float64, n int) {
	if avx2() {
		log10F64AVX2(dst, a, n)
		return
	}
	log10F64Go(dst, a, n)
}

func hypotF32(dst, a, b *float32, n int) {
	if avx2() {
		hypotF32AVX2(dst, a, b, n)
		return
	}
	hypotF32Go(dst, a, b, n)
}

func hypotF64(dst, a, b *float64, n int) {
	if avx2() {
		hypotF64AVX2(dst, a, b, n)
		return
	}
	hypotF64Go(dst, a, b, n)
}

func sinEvalBlockF32(dst, xr, n, a *float32, length int) {
	if avx2() {
		sinEvalBlockF32AVX2(dst, xr, n, a, length)
		return
	}
	sinEvalBlockF32Go(dst, xr, n, a, length)
}

func cosEvalBlockF32(dst, xr, n, a *float32, length int) {
	if avx2() {
		cosEvalBlockF32AVX2(dst, xr, n, a, length)
		return
	}
	cosEvalBlockF32Go(dst, xr, n, a, length)
}

func sinEvalBlockF64(dst, xr, n, a *float64, length int) {
	if avx2() {
		sinEvalBlockF64AVX2(dst, xr, n, a, length)
		return
	}
	sinEvalBlockF64Go(dst, xr, n, a, length)
}

func cosEvalBlockF64(dst, xr, n, a *float64, length int) {
	if avx2() {
		cosEvalBlockF64AVX2(dst, xr, n, a, length)
		return
	}
	cosEvalBlockF64Go(dst, xr, n, a, length)
}

func tanEvalBlockF32(dst, xr, n, a *float32, length int) {
	if avx2() {
		tanEvalBlockF32AVX2(dst, xr, n, a, length)
		return
	}
	tanEvalBlockF32Go(dst, xr, n, a, length)
}

func tanEvalBlockF64(dst, xr, n, a *float64, length int) {
	if avx2() {
		tanEvalBlockF64AVX2(dst, xr, n, a, length)
		return
	}
	tanEvalBlockF64Go(dst, xr, n, a, length)
}

func trig20PiF64(n, xr, ax *float64, length int) {
	if avx2() {
		trig20PiF64AVX2(n, xr, ax, length)
		return
	}
	trig20PiF64Go(n, xr, ax, length)
}

func trigMediumF64(n, xr, ax *float64, length int) {
	if avx2() {
		trigMediumF64AVX2(n, xr, ax, length)
		return
	}
	trigMediumF64Go(n, xr, ax, length)
}

func trigReduceBlockF32(ax, n, xr, a *float32) int {
	if avx2() {
		return trigReduceBlockF32AVX2(ax, n, xr, a)
	}
	return trigReduceBlockF32Go(ax, n, xr, a)
}

func trigReduceBlockF64(ax, n, xr, a *float64) int {
	if avx2() {
		return trigReduceBlockF64AVX2(ax, n, xr, a)
	}
	return trigReduceBlockF64Go(ax, n, xr, a)
}

func powF32(dst, a, b *float32, n int) {
	if avx2() {
		powF32AVX2(dst, a, b, n)
		return
	}
	powF32Go(dst, a, b, n)
}

func powF64(dst, a, b *float64, n int) {
	if avx2() {
		powF64AVX2(dst, a, b, n)
		return
	}
	powF64Go(dst, a, b, n)
}

func floorF32(dst, a *float32, n int) {
	if avx2() {
		floorF32AVX2(dst, a, n)
		return
	}
	floorF32Go(dst, a, n)
}

func floorF64(dst, a *float64, n int) {
	if avx2() {
		floorF64AVX2(dst, a, n)
		return
	}
	floorF64Go(dst, a, n)
}

func ceilF32(dst, a *float32, n int) {
	if avx2() {
		ceilF32AVX2(dst, a, n)
		return
	}
	ceilF32Go(dst, a, n)
}

func ceilF64(dst, a *float64, n int) {
	if avx2() {
		ceilF64AVX2(dst, a, n)
		return
	}
	ceilF64Go(dst, a, n)
}

func truncF32(dst, a *float32, n int) {
	if avx2() {
		truncF32AVX2(dst, a, n)
		return
	}
	truncF32Go(dst, a, n)
}

func truncF64(dst, a *float64, n int) {
	if avx2() {
		truncF64AVX2(dst, a, n)
		return
	}
	truncF64Go(dst, a, n)
}

func nearbyintF32(dst, a *float32, n int) {
	if avx2() {
		nearbyintF32AVX2(dst, a, n)
		return
	}
	nearbyintF32Go(dst, a, n)
}

func nearbyintF64(dst, a *float64, n int) {
	if avx2() {
		nearbyintF64AVX2(dst, a, n)
		return
	}
	nearbyintF64Go(dst, a, n)
}

func negI8(dst, a *int8, n int) {
	if avx2() {
		negI8AVX2(dst, a, n)
		return
	}
	negI8Go(dst, a, n)
}

func negU8(dst, a *uint8, n int) {
	if avx2() {
		negU8AVX2(dst, a, n)
		return
	}
	negU8Go(dst, a, n)
}

func negI16(dst, a *int16, n int) {
	if avx2() {
		negI16AVX2(dst, a, n)
		return
	}
	negI16Go(dst, a, n)
}

func negU16(dst, a *uint16, n int) {
	if avx2() {
		negU16AVX2(dst, a, n)
		return
	}
	negU16Go(dst, a, n)
}

func negI32(dst, a *int32, n int) {
	if avx2() {
		negI32AVX2(dst, a, n)
		return
	}
	negI32Go(dst, a, n)
}

func negU32(dst, a *uint32, n int) {
	if avx2() {
		negU32AVX2(dst, a, n)
		return
	}
	negU32Go(dst, a, n)
}

func negI64(dst, a *int64, n int) {
	if avx2() {
		negI64AVX2(dst, a, n)
		return
	}
	negI64Go(dst, a, n)
}

func negU64(dst, a *uint64, n int) {
	if avx2() {
		negU64AVX2(dst, a, n)
		return
	}
	negU64Go(dst, a, n)
}

func absIntI8(dst, a *int8, n int) {
	if avx2() {
		absIntI8AVX2(dst, a, n)
		return
	}
	absIntI8Go(dst, a, n)
}

func absIntI16(dst, a *int16, n int) {
	if avx2() {
		absIntI16AVX2(dst, a, n)
		return
	}
	absIntI16Go(dst, a, n)
}

func absIntI32(dst, a *int32, n int) {
	if avx2() {
		absIntI32AVX2(dst, a, n)
		return
	}
	absIntI32Go(dst, a, n)
}

func minI64(dst, a, b *int64, n int) {
	if avx2() {
		minI64AVX2(dst, a, b, n)
		return
	}
	minI64Go(dst, a, b, n)
}

func maxI64(dst, a, b *int64, n int) {
	if avx2() {
		maxI64AVX2(dst, a, b, n)
		return
	}
	maxI64Go(dst, a, b, n)
}

func absIntI64(dst, a *int64, n int) {
	if avx2() {
		absIntI64AVX2(dst, a, n)
		return
	}
	absIntI64Go(dst, a, n)
}

func minU64(dst, a, b *uint64, n int) {
	if avx2() {
		minU64AVX2(dst, a, b, n)
		return
	}
	minU64Go(dst, a, b, n)
}

func maxU64(dst, a, b *uint64, n int) {
	if avx2() {
		maxU64AVX2(dst, a, b, n)
		return
	}
	maxU64Go(dst, a, b, n)
}

func clipI32(dst, a, lo, hi *int32, n int) {
	if avx2() {
		clipI32AVX2(dst, a, lo, hi, n)
		return
	}
	clipI32Go(dst, a, lo, hi, n)
}

func clipU32(dst, a, lo, hi *uint32, n int) {
	if avx2() {
		clipU32AVX2(dst, a, lo, hi, n)
		return
	}
	clipU32Go(dst, a, lo, hi, n)
}

func reduceMulF32(a *float32, n int) float32 {
	if avx2() {
		return reduceMulF32AVX2(a, n)
	}
	return reduceMulF32Go(a, n)
}

func reduceMulF64(a *float64, n int) float64 {
	if avx2() {
		return reduceMulF64AVX2(a, n)
	}
	return reduceMulF64Go(a, n)
}
