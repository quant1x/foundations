// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT
//go:build amd64

package simd

//go:noescape
func addF32AVX2(dst, a, b *float32, n int)

//go:noescape
func subF32AVX2(dst, a, b *float32, n int)

//go:noescape
func mulF32AVX2(dst, a, b *float32, n int)

//go:noescape
func divF32AVX2(dst, a, b *float32, n int)

//go:noescape
func fmaF32AVX2(dst, a, b, c *float32, n int)

//go:noescape
func sqrtF32AVX2(dst, a *float32, n int)

//go:noescape
func rsqrtF32AVX2(dst, a *float32, n int)

//go:noescape
func rcpF32AVX2(dst, a *float32, n int)

//go:noescape
func minF32AVX2(dst, a, b *float32, n int)

//go:noescape
func maxF32AVX2(dst, a, b *float32, n int)

//go:noescape
func reduceAddF32AVX2(a *float32, n int) float32

//go:noescape
func addF64AVX2(dst, a, b *float64, n int)

//go:noescape
func subF64AVX2(dst, a, b *float64, n int)

//go:noescape
func mulF64AVX2(dst, a, b *float64, n int)

//go:noescape
func divF64AVX2(dst, a, b *float64, n int)

//go:noescape
func fmaF64AVX2(dst, a, b, c *float64, n int)

//go:noescape
func sqrtF64AVX2(dst, a *float64, n int)

//go:noescape
func rsqrtF64AVX2(dst, a *float64, n int)

//go:noescape
func rcpF64AVX2(dst, a *float64, n int)

//go:noescape
func minF64AVX2(dst, a, b *float64, n int)

//go:noescape
func maxF64AVX2(dst, a, b *float64, n int)

//go:noescape
func reduceAddF64AVX2(a *float64, n int) float64

//go:noescape
func addI8AVX2(dst, a, b *int8, n int)

//go:noescape
func subI8AVX2(dst, a, b *int8, n int)

//go:noescape
func minI8AVX2(dst, a, b *int8, n int)

//go:noescape
func maxI8AVX2(dst, a, b *int8, n int)

//go:noescape
func addU8AVX2(dst, a, b *uint8, n int)

//go:noescape
func subU8AVX2(dst, a, b *uint8, n int)

//go:noescape
func minU8AVX2(dst, a, b *uint8, n int)

//go:noescape
func maxU8AVX2(dst, a, b *uint8, n int)

//go:noescape
func addI16AVX2(dst, a, b *int16, n int)

//go:noescape
func subI16AVX2(dst, a, b *int16, n int)

//go:noescape
func mulI16AVX2(dst, a, b *int16, n int)

//go:noescape
func minI16AVX2(dst, a, b *int16, n int)

//go:noescape
func maxI16AVX2(dst, a, b *int16, n int)

//go:noescape
func addU16AVX2(dst, a, b *uint16, n int)

//go:noescape
func subU16AVX2(dst, a, b *uint16, n int)

//go:noescape
func mulU16AVX2(dst, a, b *uint16, n int)

//go:noescape
func minU16AVX2(dst, a, b *uint16, n int)

//go:noescape
func maxU16AVX2(dst, a, b *uint16, n int)

//go:noescape
func addI32AVX2(dst, a, b *int32, n int)

//go:noescape
func subI32AVX2(dst, a, b *int32, n int)

//go:noescape
func mulI32AVX2(dst, a, b *int32, n int)

//go:noescape
func minI32AVX2(dst, a, b *int32, n int)

//go:noescape
func maxI32AVX2(dst, a, b *int32, n int)

//go:noescape
func addU32AVX2(dst, a, b *uint32, n int)

//go:noescape
func subU32AVX2(dst, a, b *uint32, n int)

//go:noescape
func mulU32AVX2(dst, a, b *uint32, n int)

//go:noescape
func minU32AVX2(dst, a, b *uint32, n int)

//go:noescape
func maxU32AVX2(dst, a, b *uint32, n int)

//go:noescape
func addI64AVX2(dst, a, b *int64, n int)

//go:noescape
func subI64AVX2(dst, a, b *int64, n int)

//go:noescape
func addU64AVX2(dst, a, b *uint64, n int)

//go:noescape
func subU64AVX2(dst, a, b *uint64, n int)

//go:noescape
func absF32AVX2(dst, a *float32, n int)

//go:noescape
func negF32AVX2(dst, a *float32, n int)

//go:noescape
func cmpEqF32AVX2(mask *uint32, a, b *float32, n int)

//go:noescape
func cmpNeF32AVX2(mask *uint32, a, b *float32, n int)

//go:noescape
func cmpLtF32AVX2(mask *uint32, a, b *float32, n int)

//go:noescape
func cmpLeF32AVX2(mask *uint32, a, b *float32, n int)

//go:noescape
func cmpGtF32AVX2(mask *uint32, a, b *float32, n int)

//go:noescape
func cmpGeF32AVX2(mask *uint32, a, b *float32, n int)

//go:noescape
func selectF32AVX2(dst, a, b *float32, mask *uint32, n int)

//go:noescape
func absF64AVX2(dst, a *float64, n int)

//go:noescape
func negF64AVX2(dst, a *float64, n int)

//go:noescape
func cmpEqF64AVX2(mask *uint64, a, b *float64, n int)

//go:noescape
func cmpNeF64AVX2(mask *uint64, a, b *float64, n int)

//go:noescape
func cmpLtF64AVX2(mask *uint64, a, b *float64, n int)

//go:noescape
func cmpLeF64AVX2(mask *uint64, a, b *float64, n int)

//go:noescape
func cmpGtF64AVX2(mask *uint64, a, b *float64, n int)

//go:noescape
func cmpGeF64AVX2(mask *uint64, a, b *float64, n int)

//go:noescape
func selectF64AVX2(dst, a, b *float64, mask *uint64, n int)

//go:noescape
func toInt32AVX2(dst *int32, a *float32, n int)

//go:noescape
func toFloat32AVX2(dst *float32, a *int32, n int)

//go:noescape
func widenF32AVX2(dst *float64, a *float32, n int)

//go:noescape
func narrowF64AVX2(dst *float32, a *float64, n int)

//go:noescape
func swizzleF32AVX2(dst, a *float32, idx *uint32, n int)

//go:noescape
func clipF32AVX2(dst, a, lo, hi *float32, n int)

//go:noescape
func clipF64AVX2(dst, a, lo, hi *float64, n int)

//go:noescape
func dotF32AVX2(a, b *float32, n int) float32

//go:noescape
func dotF64AVX2(a, b *float64, n int) float64

//go:noescape
func expF32AVX2(dst, a *float32, n int)

//go:noescape
func expF64AVX2(dst, a *float64, n int)

//go:noescape
func logF32AVX2(dst, a *float32, n int)

//go:noescape
func logF64AVX2(dst, a *float64, n int)

//go:noescape
func exp2F32AVX2(dst, a *float32, n int)

//go:noescape
func exp2F64AVX2(dst, a *float64, n int)

//go:noescape
func log2F32AVX2(dst, a *float32, n int)

//go:noescape
func log2F64AVX2(dst, a *float64, n int)

//go:noescape
func log10F32AVX2(dst, a *float32, n int)

//go:noescape
func log10F64AVX2(dst, a *float64, n int)

//go:noescape
func hypotF32AVX2(dst, a, b *float32, n int)

//go:noescape
func hypotF64AVX2(dst, a, b *float64, n int)

//go:noescape
func sinEvalBlockF32AVX2(dst, xr, n, a *float32, length int)

//go:noescape
func cosEvalBlockF32AVX2(dst, xr, n, a *float32, length int)

//go:noescape
func sinEvalBlockF64AVX2(dst, xr, n, a *float64, length int)

//go:noescape
func cosEvalBlockF64AVX2(dst, xr, n, a *float64, length int)

//go:noescape
func tanEvalBlockF32AVX2(dst, xr, n, a *float32, length int)

//go:noescape
func tanEvalBlockF64AVX2(dst, xr, n, a *float64, length int)

//go:noescape
func trig20PiF64AVX2(n, xr, ax *float64, length int)

//go:noescape
func trigMediumF64AVX2(n, xr, ax *float64, length int)

//go:noescape
func trigReduceBlockF32AVX2(ax, n, xr, a *float32) int

//go:noescape
func trigReduceBlockF64AVX2(ax, n, xr, a *float64) int

//go:noescape
func powF32AVX2(dst, a, b *float32, n int)

//go:noescape
func powF64AVX2(dst, a, b *float64, n int)

//go:noescape
func floorF32AVX2(dst, a *float32, n int)

//go:noescape
func floorF64AVX2(dst, a *float64, n int)

//go:noescape
func ceilF32AVX2(dst, a *float32, n int)

//go:noescape
func ceilF64AVX2(dst, a *float64, n int)

//go:noescape
func truncF32AVX2(dst, a *float32, n int)

//go:noescape
func truncF64AVX2(dst, a *float64, n int)

//go:noescape
func nearbyintF32AVX2(dst, a *float32, n int)

//go:noescape
func nearbyintF64AVX2(dst, a *float64, n int)

//go:noescape
func negI8AVX2(dst, a *int8, n int)

//go:noescape
func negU8AVX2(dst, a *uint8, n int)

//go:noescape
func negI16AVX2(dst, a *int16, n int)

//go:noescape
func negU16AVX2(dst, a *uint16, n int)

//go:noescape
func negI32AVX2(dst, a *int32, n int)

//go:noescape
func negU32AVX2(dst, a *uint32, n int)

//go:noescape
func negI64AVX2(dst, a *int64, n int)

//go:noescape
func negU64AVX2(dst, a *uint64, n int)

//go:noescape
func absIntI8AVX2(dst, a *int8, n int)

//go:noescape
func absIntI16AVX2(dst, a *int16, n int)

//go:noescape
func absIntI32AVX2(dst, a *int32, n int)

//go:noescape
func minI64AVX2(dst, a, b *int64, n int)

//go:noescape
func maxI64AVX2(dst, a, b *int64, n int)

//go:noescape
func absIntI64AVX2(dst, a *int64, n int)

//go:noescape
func minU64AVX2(dst, a, b *uint64, n int)

//go:noescape
func maxU64AVX2(dst, a, b *uint64, n int)

//go:noescape
func clipI32AVX2(dst, a, lo, hi *int32, n int)

//go:noescape
func clipU32AVX2(dst, a, lo, hi *uint32, n int)

//go:noescape
func reduceMulF32AVX2(a *float32, n int) float32

//go:noescape
func reduceMulF64AVX2(a *float64, n int) float64
