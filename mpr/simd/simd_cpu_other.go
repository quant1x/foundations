// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT
//go:build !amd64

package simd

// avx2 报告本机是否支持 AVX2 + FMA；非 amd64 恒为 false。
func avx2() bool { return false }

// nativeTrig 报告 f32 / f64 三角求值是否走本机汇编核。
func nativeTrig() bool { return false }
