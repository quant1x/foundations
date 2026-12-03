// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT
//go:build arm64

package simd

// arm64 的 NEON 核声明；实现见 simd_arm64.s。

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
func minF32(dst, a, b *float32, n int)

//go:noescape
func maxF32(dst, a, b *float32, n int)

//go:noescape
func absF32(dst, a *float32, n int)

//go:noescape
func negF32(dst, a *float32, n int)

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
func minF64(dst, a, b *float64, n int)

//go:noescape
func maxF64(dst, a, b *float64, n int)

//go:noescape
func absF64(dst, a *float64, n int)

//go:noescape
func negF64(dst, a *float64, n int)

//go:noescape
func reduceAddF64(a *float64, n int) float64
