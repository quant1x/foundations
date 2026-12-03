// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT
//go:build amd64.v3

package simd

// avx2Build 标记当前构建是否走 AVX2 汇编路径。
const avx2Build = true

// nativeTrig 标记 f32 三角求值是否走本架构的汇编核。
const nativeTrig = true

//go:noescape
func addF32(dst, a, b *float32, n int)

//go:noescape
func subF32(dst, a, b *float32, n int)

//go:noescape
func mulF32(dst, a, b *float32, n int)

//go:noescape
func divF32(dst, a, b *float32, n int)

//go:noescape
func fmaF32(dst, a, b, c *float32, n int)

//go:noescape
func sqrtF32(dst, a *float32, n int)

//go:noescape
func rsqrtF32(dst, a *float32, n int)

//go:noescape
func rcpF32(dst, a *float32, n int)

//go:noescape
func minF32(dst, a, b *float32, n int)

//go:noescape
func maxF32(dst, a, b *float32, n int)

//go:noescape
func reduceAddF32(a *float32, n int) float32

//go:noescape
func addF64(dst, a, b *float64, n int)

//go:noescape
func subF64(dst, a, b *float64, n int)

//go:noescape
func mulF64(dst, a, b *float64, n int)

//go:noescape
func divF64(dst, a, b *float64, n int)

//go:noescape
func fmaF64(dst, a, b, c *float64, n int)

//go:noescape
func sqrtF64(dst, a *float64, n int)

//go:noescape
func rsqrtF64(dst, a *float64, n int)

//go:noescape
func rcpF64(dst, a *float64, n int)

//go:noescape
func minF64(dst, a, b *float64, n int)

//go:noescape
func maxF64(dst, a, b *float64, n int)

//go:noescape
func reduceAddF64(a *float64, n int) float64

//go:noescape
func addI8(dst, a, b *int8, n int)

//go:noescape
func subI8(dst, a, b *int8, n int)

//go:noescape
func minI8(dst, a, b *int8, n int)

//go:noescape
func maxI8(dst, a, b *int8, n int)

//go:noescape
func addU8(dst, a, b *uint8, n int)

//go:noescape
func subU8(dst, a, b *uint8, n int)

//go:noescape
func minU8(dst, a, b *uint8, n int)

//go:noescape
func maxU8(dst, a, b *uint8, n int)

//go:noescape
func addI16(dst, a, b *int16, n int)

//go:noescape
func subI16(dst, a, b *int16, n int)

//go:noescape
func mulI16(dst, a, b *int16, n int)

//go:noescape
func minI16(dst, a, b *int16, n int)

//go:noescape
func maxI16(dst, a, b *int16, n int)

//go:noescape
func addU16(dst, a, b *uint16, n int)

//go:noescape
func subU16(dst, a, b *uint16, n int)

//go:noescape
func mulU16(dst, a, b *uint16, n int)

//go:noescape
func minU16(dst, a, b *uint16, n int)

//go:noescape
func maxU16(dst, a, b *uint16, n int)

//go:noescape
func addI32(dst, a, b *int32, n int)

//go:noescape
func subI32(dst, a, b *int32, n int)

//go:noescape
func mulI32(dst, a, b *int32, n int)

//go:noescape
func minI32(dst, a, b *int32, n int)

//go:noescape
func maxI32(dst, a, b *int32, n int)

//go:noescape
func addU32(dst, a, b *uint32, n int)

//go:noescape
func subU32(dst, a, b *uint32, n int)

//go:noescape
func mulU32(dst, a, b *uint32, n int)

//go:noescape
func minU32(dst, a, b *uint32, n int)

//go:noescape
func maxU32(dst, a, b *uint32, n int)

//go:noescape
func addI64(dst, a, b *int64, n int)

//go:noescape
func subI64(dst, a, b *int64, n int)

//go:noescape
func addU64(dst, a, b *uint64, n int)

//go:noescape
func subU64(dst, a, b *uint64, n int)

//go:noescape
func absF32(dst, a *float32, n int)

//go:noescape
func negF32(dst, a *float32, n int)

//go:noescape
func cmpEqF32(mask *uint32, a, b *float32, n int)

//go:noescape
func cmpNeF32(mask *uint32, a, b *float32, n int)

//go:noescape
func cmpLtF32(mask *uint32, a, b *float32, n int)

//go:noescape
func cmpLeF32(mask *uint32, a, b *float32, n int)

//go:noescape
func cmpGtF32(mask *uint32, a, b *float32, n int)

//go:noescape
func cmpGeF32(mask *uint32, a, b *float32, n int)

//go:noescape
func selectF32(dst, a, b *float32, mask *uint32, n int)

//go:noescape
func absF64(dst, a *float64, n int)

//go:noescape
func negF64(dst, a *float64, n int)

//go:noescape
func cmpEqF64(mask *uint64, a, b *float64, n int)

//go:noescape
func cmpNeF64(mask *uint64, a, b *float64, n int)

//go:noescape
func cmpLtF64(mask *uint64, a, b *float64, n int)

//go:noescape
func cmpLeF64(mask *uint64, a, b *float64, n int)

//go:noescape
func cmpGtF64(mask *uint64, a, b *float64, n int)

//go:noescape
func cmpGeF64(mask *uint64, a, b *float64, n int)

//go:noescape
func selectF64(dst, a, b *float64, mask *uint64, n int)

//go:noescape
func toInt32(dst *int32, a *float32, n int)

//go:noescape
func toFloat32(dst *float32, a *int32, n int)

//go:noescape
func widenF32(dst *float64, a *float32, n int)

//go:noescape
func narrowF64(dst *float32, a *float64, n int)

//go:noescape
func swizzleF32(dst, a *float32, idx *uint32, n int)

//go:noescape
func clipF32(dst, a, lo, hi *float32, n int)

//go:noescape
func clipF64(dst, a, lo, hi *float64, n int)

//go:noescape
func dotF32(a, b *float32, n int) float32

//go:noescape
func dotF64(a, b *float64, n int) float64

//go:noescape
func expF32(dst, a *float32, n int)

//go:noescape
func expF64(dst, a *float64, n int)

//go:noescape
func logF32(dst, a *float32, n int)

//go:noescape
func logF64(dst, a *float64, n int)

//go:noescape
func exp2F32(dst, a *float32, n int)

//go:noescape
func exp2F64(dst, a *float64, n int)

//go:noescape
func log2F32(dst, a *float32, n int)

//go:noescape
func log2F64(dst, a *float64, n int)

//go:noescape
func log10F32(dst, a *float32, n int)

//go:noescape
func log10F64(dst, a *float64, n int)

//go:noescape
func hypotF32(dst, a, b *float32, n int)

//go:noescape
func hypotF64(dst, a, b *float64, n int)

//go:noescape
func sinEvalBlockF32(dst, xr, n, a *float32, length int)

//go:noescape
func cosEvalBlockF32(dst, xr, n, a *float32, length int)

//go:noescape
func sinEvalBlockF64(dst, xr, n, a *float64, length int)

//go:noescape
func cosEvalBlockF64(dst, xr, n, a *float64, length int)

//go:noescape
func tanEvalBlockF32(dst, xr, n, a *float32, length int)

//go:noescape
func tanEvalBlockF64(dst, xr, n, a *float64, length int)

//go:noescape
func trig20PiF64(n, xr, ax *float64, length int)

//go:noescape
func trigMediumF64(n, xr, ax *float64, length int)

//go:noescape
func trigReduceBlockF32(ax, n, xr, a *float32) int

//go:noescape
func trigReduceBlockF64(ax, n, xr, a *float64) int

//go:noescape
func powF32(dst, a, b *float32, n int)

//go:noescape
func powF64(dst, a, b *float64, n int)

//go:noescape
func floorF32(dst, a *float32, n int)

//go:noescape
func floorF64(dst, a *float64, n int)

//go:noescape
func ceilF32(dst, a *float32, n int)

//go:noescape
func ceilF64(dst, a *float64, n int)

//go:noescape
func truncF32(dst, a *float32, n int)

//go:noescape
func truncF64(dst, a *float64, n int)

//go:noescape
func nearbyintF32(dst, a *float32, n int)

//go:noescape
func nearbyintF64(dst, a *float64, n int)

//go:noescape
func negI8(dst, a *int8, n int)

//go:noescape
func negU8(dst, a *uint8, n int)

//go:noescape
func negI16(dst, a *int16, n int)

//go:noescape
func negU16(dst, a *uint16, n int)

//go:noescape
func negI32(dst, a *int32, n int)

//go:noescape
func negU32(dst, a *uint32, n int)

//go:noescape
func negI64(dst, a *int64, n int)

//go:noescape
func negU64(dst, a *uint64, n int)

//go:noescape
func absIntI8(dst, a *int8, n int)

//go:noescape
func absIntI16(dst, a *int16, n int)

//go:noescape
func absIntI32(dst, a *int32, n int)

//go:noescape
func minI64(dst, a, b *int64, n int)

//go:noescape
func maxI64(dst, a, b *int64, n int)

//go:noescape
func absIntI64(dst, a *int64, n int)

//go:noescape
func minU64(dst, a, b *uint64, n int)

//go:noescape
func maxU64(dst, a, b *uint64, n int)

//go:noescape
func clipI32(dst, a, lo, hi *int32, n int)

//go:noescape
func clipU32(dst, a, lo, hi *uint32, n int)

//go:noescape
func reduceMulF32(a *float32, n int) float32

//go:noescape
func reduceMulF64(a *float64, n int) float64
