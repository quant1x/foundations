// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package simd

import (
	"math"
	"testing"
)

func TestAddF32(t *testing.T) {
	a := []float32{1, 2, 3, 4, 5, 6, 7, 8, 9}
	b := []float32{8, 7, 6, 5, 4, 3, 2, 1, 0}
	out := make([]float32, len(a))
	AddF32(out, a, b)
	for i := range out {
		if out[i] != 9 {
			t.Fatalf("out[%d]=%v", i, out[i])
		}
	}
}

func TestMulAndFMA(t *testing.T) {
	a := []float32{1, 2, 3, 4, 5, 6, 7, 8}
	b := []float32{2, 2, 2, 2, 2, 2, 2, 2}
	out := make([]float32, 8)
	MulF32(out, a, b)
	for i := range out {
		if out[i] != a[i]*2 {
			t.Fatalf("mul out[%d]=%v", i, out[i])
		}
	}
	c := []float32{1, 1, 1, 1, 1, 1, 1, 1}
	FMAF32(out, a, b, c)
	for i := range out {
		if out[i] != a[i]*2+1 {
			t.Fatalf("fma out[%d]=%v", i, out[i])
		}
	}
}

func TestSqrtRsqrt(t *testing.T) {
	a := []float32{1, 4, 9, 16, 25, 36, 49, 64, 81}
	out := make([]float32, len(a))
	SqrtF32(out, a)
	for i := range out {
		want := float32(math.Sqrt(float64(a[i])))
		if out[i] != want {
			t.Fatalf("sqrt out[%d]=%v want %v", i, out[i], want)
		}
	}
	rs := make([]float32, len(a))
	RsqrtF32(rs, a)
	for i := range rs {
		want := 1 / float32(math.Sqrt(float64(a[i])))
		if math.Abs(float64(rs[i]-want))/float64(want) > 1.5e-3 {
			t.Fatalf("rsqrt out[%d]=%v want %v", i, rs[i], want)
		}
	}
}

func TestReduceAdd(t *testing.T) {
	a := make([]float32, 17)
	for i := range a {
		a[i] = float32(i + 1)
	}
	if got := ReduceAddF32(a); got != 153 {
		t.Fatalf("ReduceAddF32=%v want 153", got)
	}
}
