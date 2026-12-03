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
