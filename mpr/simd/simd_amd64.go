// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT
//go:build amd64.v3

package simd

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
