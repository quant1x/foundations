// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT
//go:build amd64

package simd

import (
	"math"
	"testing"
)

// TestGoFallbackMatchesNative 核对 Go 兜底与分派入口逐位一致。
//
// 在支持 AVX2 的机器上, 分派入口走汇编核, 这个用例就变成「汇编核 vs Go 兜底」;
// 不支持时两边都是 Go, 用例仍然成立。Go 兜底平时跑不到, 靠它兜住回归。
func TestGoFallbackMatchesNative(t *testing.T) {
	a32 := []float32{0.5, -1.25, 3, 1e-8, -7.5, 2.25, 1e8, -0.0}
	b32 := []float32{1.5, 2, -0.5, 3, 0.25, -4, 1e-8, 1}
	c32 := []float32{0.25, -1, 2, 0.5, 1, 3, -2.5, 0.75}
	a64 := []float64{0.5, -1.25, 3, 1e-8, -7.5, 2.25, 1e8, math.Copysign(0, -1)}
	b64 := []float64{1.5, 2, -0.5, 3, 0.25, -4, 1e-8, 1}
	c64 := []float64{0.25, -1, 2, 0.5, 1, 3, -2.5, 0.75}

	binary32 := []struct {
		name string
		call func(dst, a, b *float32, n int)
	}{
		{"add", addF32}, {"sub", subF32}, {"mul", mulF32}, {"div", divF32},
		{"min", minF32}, {"max", maxF32},
	}
	for _, tc := range binary32 {
		got, want := make([]float32, 8), make([]float32, 8)
		tc.call(&got[0], &a32[0], &b32[0], 8)
		switch tc.name {
		case "add":
			addF32Go(&want[0], &a32[0], &b32[0], 8)
		case "sub":
			subF32Go(&want[0], &a32[0], &b32[0], 8)
		case "mul":
			mulF32Go(&want[0], &a32[0], &b32[0], 8)
		case "div":
			divF32Go(&want[0], &a32[0], &b32[0], 8)
		case "min":
			minF32Go(&want[0], &a32[0], &b32[0], 8)
		case "max":
			maxF32Go(&want[0], &a32[0], &b32[0], 8)
		}
		for i := range got {
			if math.Float32bits(got[i]) != math.Float32bits(want[i]) {
				t.Fatalf("f32 %s lane %d: 分派 %v, Go 兜底 %v", tc.name, i, got[i], want[i])
			}
		}
	}

	binary64 := []struct {
		name string
		call func(dst, a, b *float64, n int)
	}{
		{"add", addF64}, {"sub", subF64}, {"mul", mulF64}, {"div", divF64},
		{"min", minF64}, {"max", maxF64},
	}
	for _, tc := range binary64 {
		got, want := make([]float64, 8), make([]float64, 8)
		tc.call(&got[0], &a64[0], &b64[0], 8)
		switch tc.name {
		case "add":
			addF64Go(&want[0], &a64[0], &b64[0], 8)
		case "sub":
			subF64Go(&want[0], &a64[0], &b64[0], 8)
		case "mul":
			mulF64Go(&want[0], &a64[0], &b64[0], 8)
		case "div":
			divF64Go(&want[0], &a64[0], &b64[0], 8)
		case "min":
			minF64Go(&want[0], &a64[0], &b64[0], 8)
		case "max":
			maxF64Go(&want[0], &a64[0], &b64[0], 8)
		}
		for i := range got {
			if math.Float64bits(got[i]) != math.Float64bits(want[i]) {
				t.Fatalf("f64 %s lane %d: 分派 %v, Go 兜底 %v", tc.name, i, got[i], want[i])
			}
		}
	}

	got32, want32 := make([]float32, 8), make([]float32, 8)
	fmaF32(&got32[0], &a32[0], &b32[0], &c32[0], 8)
	fmaF32Go(&want32[0], &a32[0], &b32[0], &c32[0], 8)
	for i := range got32 {
		if math.Float32bits(got32[i]) != math.Float32bits(want32[i]) {
			t.Fatalf("f32 fma lane %d: 分派 %v, Go 兜底 %v", i, got32[i], want32[i])
		}
	}

	got64, want64 := make([]float64, 8), make([]float64, 8)
	fmaF64(&got64[0], &a64[0], &b64[0], &c64[0], 8)
	fmaF64Go(&want64[0], &a64[0], &b64[0], &c64[0], 8)
	for i := range got64 {
		if math.Float64bits(got64[i]) != math.Float64bits(want64[i]) {
			t.Fatalf("f64 fma lane %d: 分派 %v, Go 兜底 %v", i, got64[i], want64[i])
		}
	}

	if got, want := reduceAddF32(&a32[0], 8), reduceAddF32Go(&a32[0], 8); got != want {
		t.Fatalf("f32 reduceAdd: 分派 %v, Go 兜底 %v", got, want)
	}
	if got, want := reduceAddF64(&a64[0], 8), reduceAddF64Go(&a64[0], 8); got != want {
		t.Fatalf("f64 reduceAdd: 分派 %v, Go 兜底 %v", got, want)
	}
	if got, want := dotF32(&a32[0], &b32[0], 8), dotF32Go(&a32[0], &b32[0], 8); got != want {
		t.Fatalf("f32 dot: 分派 %v, Go 兜底 %v", got, want)
	}
}
