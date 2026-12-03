// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package simd

import "testing"

const benchN = 1 << 10

func benchF32() (a, b, c []float32) {
	a = make([]float32, benchN)
	b = make([]float32, benchN)
	c = make([]float32, benchN)
	for i := 0; i < benchN; i++ {
		a[i] = float32(i%97) + 1
		b[i] = float32(i%89) + 1
		c[i] = float32(i % 83)
	}
	return a, b, c
}

func BenchmarkAddF32(b *testing.B) {
	a, bb, _ := benchF32()
	dst := make([]float32, benchN)
	b.SetBytes(12 * benchN)
	for i := 0; i < b.N; i++ {
		AddF32(dst, a, bb)
	}
}

func BenchmarkAddF32Scalar(b *testing.B) {
	a, bb, _ := benchF32()
	dst := make([]float32, benchN)
	b.SetBytes(12 * benchN)
	for i := 0; i < b.N; i++ {
		for j := range dst {
			dst[j] = a[j] + bb[j]
		}
	}
}

func BenchmarkMulF32(b *testing.B) {
	a, bb, _ := benchF32()
	dst := make([]float32, benchN)
	b.SetBytes(12 * benchN)
	for i := 0; i < b.N; i++ {
		MulF32(dst, a, bb)
	}
}

func BenchmarkFMAF32(b *testing.B) {
	a, bb, c := benchF32()
	dst := make([]float32, benchN)
	b.SetBytes(16 * benchN)
	for i := 0; i < b.N; i++ {
		FMAF32(dst, a, bb, c)
	}
}

func BenchmarkSqrtF32(b *testing.B) {
	a, _, _ := benchF32()
	dst := make([]float32, benchN)
	b.SetBytes(8 * benchN)
	for i := 0; i < b.N; i++ {
		SqrtF32(dst, a)
	}
}

func BenchmarkAddF64(b *testing.B) {
	a := make([]float64, benchN)
	bb := make([]float64, benchN)
	dst := make([]float64, benchN)
	for i := 0; i < benchN; i++ {
		a[i] = float64(i%97) + 1
		bb[i] = float64(i%89) + 1
	}
	b.SetBytes(24 * benchN)
	for i := 0; i < b.N; i++ {
		AddF64(dst, a, bb)
	}
}

func BenchmarkAddF64Scalar(b *testing.B) {
	a := make([]float64, benchN)
	bb := make([]float64, benchN)
	dst := make([]float64, benchN)
	for i := 0; i < benchN; i++ {
		a[i] = float64(i%97) + 1
		bb[i] = float64(i%89) + 1
	}
	b.SetBytes(24 * benchN)
	for i := 0; i < b.N; i++ {
		for j := range dst {
			dst[j] = a[j] + bb[j]
		}
	}
}

func BenchmarkAddI32(b *testing.B) {
	a := make([]int32, benchN)
	bb := make([]int32, benchN)
	dst := make([]int32, benchN)
	for i := 0; i < benchN; i++ {
		a[i] = int32(i)
		bb[i] = int32(i % 31)
	}
	b.SetBytes(12 * benchN)
	for i := 0; i < b.N; i++ {
		AddI32(dst, a, bb)
	}
}

func BenchmarkAddI32Scalar(b *testing.B) {
	a := make([]int32, benchN)
	bb := make([]int32, benchN)
	dst := make([]int32, benchN)
	for i := 0; i < benchN; i++ {
		a[i] = int32(i)
		bb[i] = int32(i % 31)
	}
	b.SetBytes(12 * benchN)
	for i := 0; i < b.N; i++ {
		for j := range dst {
			dst[j] = a[j] + bb[j]
		}
	}
}

func BenchmarkReduceAddF32(b *testing.B) {
	a, _, _ := benchF32()
	b.SetBytes(4 * benchN)
	for i := 0; i < b.N; i++ {
		if ReduceAddF32(a) == 0 {
			b.Fatal("unexpected")
		}
	}
}

func BenchmarkReduceAddF32Scalar(b *testing.B) {
	a, _, _ := benchF32()
	b.SetBytes(4 * benchN)
	for i := 0; i < b.N; i++ {
		var s float32
		for _, v := range a {
			s += v
		}
		if s == 0 {
			b.Fatal("unexpected")
		}
	}
}
