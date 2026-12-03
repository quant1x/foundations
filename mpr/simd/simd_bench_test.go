// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package simd

import (
	"math"
	"testing"
)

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

func BenchmarkCmpGtF32(b *testing.B) {
	a, bb, _ := benchF32()
	mask := make([]uint32, benchN)
	b.SetBytes(12 * benchN)
	for i := 0; i < b.N; i++ {
		CmpGtF32(mask, a, bb)
	}
}

func BenchmarkCmpGtF32Scalar(b *testing.B) {
	a, bb, _ := benchF32()
	mask := make([]uint32, benchN)
	b.SetBytes(12 * benchN)
	for i := 0; i < b.N; i++ {
		for j := range mask {
			if a[j] > bb[j] {
				mask[j] = ^uint32(0)
			} else {
				mask[j] = 0
			}
		}
	}
}

func BenchmarkSelectF32(b *testing.B) {
	a, bb, _ := benchF32()
	mask := make([]uint32, benchN)
	for i := range mask {
		if i%3 == 0 {
			mask[i] = ^uint32(0)
		}
	}
	dst := make([]float32, benchN)
	b.SetBytes(28 * benchN)
	for i := 0; i < b.N; i++ {
		SelectF32(dst, a, bb, mask)
	}
}

func BenchmarkSelectF32Scalar(b *testing.B) {
	a, bb, _ := benchF32()
	mask := make([]uint32, benchN)
	for i := range mask {
		if i%3 == 0 {
			mask[i] = ^uint32(0)
		}
	}
	dst := make([]float32, benchN)
	b.SetBytes(28 * benchN)
	for i := 0; i < b.N; i++ {
		for j := range dst {
			if mask[j]>>31 != 0 {
				dst[j] = a[j]
			} else {
				dst[j] = bb[j]
			}
		}
	}
}

func BenchmarkSwizzleF32(b *testing.B) {
	a, _, _ := benchF32()
	dst := make([]float32, benchN)
	idx := []uint32{7, 6, 5, 4, 3, 2, 1, 0}
	b.SetBytes(8 * benchN)
	for i := 0; i < b.N; i++ {
		SwizzleF32(dst, a, idx)
	}
}

func BenchmarkSwizzleF32Scalar(b *testing.B) {
	a, _, _ := benchF32()
	dst := make([]float32, benchN)
	idx := []uint32{7, 6, 5, 4, 3, 2, 1, 0}
	b.SetBytes(8 * benchN)
	for i := 0; i < b.N; i++ {
		for j := range dst {
			dst[j] = a[j&^7|int(idx[j&7])]
		}
	}
}

func BenchmarkClipF32(b *testing.B) {
	a, _, _ := benchF32()
	lo := make([]float32, benchN)
	hi := make([]float32, benchN)
	for i := range lo {
		lo[i] = 10
		hi[i] = 50
	}
	dst := make([]float32, benchN)
	b.SetBytes(16 * benchN)
	for i := 0; i < b.N; i++ {
		ClipF32(dst, a, lo, hi)
	}
}

func BenchmarkClipF32Scalar(b *testing.B) {
	a, _, _ := benchF32()
	lo := make([]float32, benchN)
	hi := make([]float32, benchN)
	for i := range lo {
		lo[i] = 10
		hi[i] = 50
	}
	dst := make([]float32, benchN)
	b.SetBytes(16 * benchN)
	for i := 0; i < b.N; i++ {
		for j := range dst {
			t := a[j]
			if lo[j] > t {
				t = lo[j]
			}
			if t < hi[j] {
				dst[j] = t
			} else {
				dst[j] = hi[j]
			}
		}
	}
}

func BenchmarkDotF32(b *testing.B) {
	a, bb, _ := benchF32()
	b.SetBytes(8 * benchN)
	for i := 0; i < b.N; i++ {
		if DotF32(a, bb) == 0 {
			b.Fatal("unexpected")
		}
	}
}

func BenchmarkDotF32Scalar(b *testing.B) {
	a, bb, _ := benchF32()
	b.SetBytes(8 * benchN)
	for i := 0; i < b.N; i++ {
		var s float32
		for j := range a {
			s += a[j] * bb[j]
		}
		if s == 0 {
			b.Fatal("unexpected")
		}
	}
}

func BenchmarkExpF32(b *testing.B) {
	a := make([]float32, benchN)
	for i := range a {
		a[i] = float32(i%200-100) / 20
	}
	dst := make([]float32, benchN)
	b.SetBytes(8 * benchN)
	for i := 0; i < b.N; i++ {
		ExpF32(dst, a)
	}
}

func BenchmarkExpF32Scalar(b *testing.B) {
	a := make([]float32, benchN)
	for i := range a {
		a[i] = float32(i%200-100) / 20
	}
	dst := make([]float32, benchN)
	b.SetBytes(8 * benchN)
	for i := 0; i < b.N; i++ {
		for j := range dst {
			dst[j] = float32(math.Exp(float64(a[j])))
		}
	}
}

func BenchmarkLogF32(b *testing.B) {
	a := make([]float32, benchN)
	for i := range a {
		a[i] = float32(i%1000)/100 + 0.5
	}
	dst := make([]float32, benchN)
	b.SetBytes(8 * benchN)
	for i := 0; i < b.N; i++ {
		LogF32(dst, a)
	}
}

func BenchmarkLogF32Scalar(b *testing.B) {
	a := make([]float32, benchN)
	for i := range a {
		a[i] = float32(i%1000)/100 + 0.5
	}
	dst := make([]float32, benchN)
	b.SetBytes(8 * benchN)
	for i := 0; i < b.N; i++ {
		for j := range dst {
			dst[j] = float32(math.Log(float64(a[j])))
		}
	}
}

func BenchmarkLogF64(b *testing.B) {
	a := make([]float64, benchN)
	for i := range a {
		a[i] = float64(i%1000)/100 + 0.5
	}
	dst := make([]float64, benchN)
	b.SetBytes(16 * benchN)
	for i := 0; i < b.N; i++ {
		LogF64(dst, a)
	}
}

func BenchmarkLogF64Scalar(b *testing.B) {
	a := make([]float64, benchN)
	for i := range a {
		a[i] = float64(i%1000)/100 + 0.5
	}
	dst := make([]float64, benchN)
	b.SetBytes(16 * benchN)
	for i := 0; i < b.N; i++ {
		for j := range dst {
			dst[j] = math.Log(a[j])
		}
	}
}

func BenchmarkExp2F32(b *testing.B) {
	a := make([]float32, benchN)
	for i := range a {
		a[i] = float32(i%200-100) / 20
	}
	dst := make([]float32, benchN)
	b.SetBytes(8 * benchN)
	for i := 0; i < b.N; i++ {
		Exp2F32(dst, a)
	}
}

func BenchmarkExp2F32Scalar(b *testing.B) {
	a := make([]float32, benchN)
	for i := range a {
		a[i] = float32(i%200-100) / 20
	}
	dst := make([]float32, benchN)
	b.SetBytes(8 * benchN)
	for i := 0; i < b.N; i++ {
		for j := range dst {
			dst[j] = float32(math.Exp2(float64(a[j])))
		}
	}
}

func BenchmarkLog2F32(b *testing.B) {
	a := make([]float32, benchN)
	for i := range a {
		a[i] = float32(i%1000)/100 + 0.5
	}
	dst := make([]float32, benchN)
	b.SetBytes(8 * benchN)
	for i := 0; i < b.N; i++ {
		Log2F32(dst, a)
	}
}

func BenchmarkLog2F32Scalar(b *testing.B) {
	a := make([]float32, benchN)
	for i := range a {
		a[i] = float32(i%1000)/100 + 0.5
	}
	dst := make([]float32, benchN)
	b.SetBytes(8 * benchN)
	for i := 0; i < b.N; i++ {
		for j := range dst {
			dst[j] = float32(math.Log2(float64(a[j])))
		}
	}
}

func BenchmarkLog10F32(b *testing.B) {
	a := make([]float32, benchN)
	for i := range a {
		a[i] = float32(i%1000)/100 + 0.5
	}
	dst := make([]float32, benchN)
	b.SetBytes(8 * benchN)
	for i := 0; i < b.N; i++ {
		Log10F32(dst, a)
	}
}

func BenchmarkLog10F32Scalar(b *testing.B) {
	a := make([]float32, benchN)
	for i := range a {
		a[i] = float32(i%1000)/100 + 0.5
	}
	dst := make([]float32, benchN)
	b.SetBytes(8 * benchN)
	for i := 0; i < b.N; i++ {
		for j := range dst {
			dst[j] = float32(math.Log10(float64(a[j])))
		}
	}
}

func BenchmarkHypotF32(b *testing.B) {
	a, bb, _ := benchF32()
	dst := make([]float32, benchN)
	b.SetBytes(12 * benchN)
	for i := 0; i < b.N; i++ {
		HypotF32(dst, a, bb)
	}
}

func BenchmarkHypotF32Scalar(b *testing.B) {
	a, bb, _ := benchF32()
	dst := make([]float32, benchN)
	b.SetBytes(12 * benchN)
	for i := 0; i < b.N; i++ {
		for j := range dst {
			s := a[j]*a[j] + bb[j]*bb[j]
			dst[j] = float32(math.Sqrt(float64(s)))
		}
	}
}

func benchPowF32() (a, b []float32) {
	a = make([]float32, benchN)
	b = make([]float32, benchN)
	for i := 0; i < benchN; i++ {
		a[i] = float32(i%97)/10 + 0.5
		b[i] = float32(i%17)/8 - 1
	}
	return a, b
}

func BenchmarkPowF32(b *testing.B) {
	a, bb := benchPowF32()
	dst := make([]float32, benchN)
	b.SetBytes(12 * benchN)
	for i := 0; i < b.N; i++ {
		PowF32(dst, a, bb)
	}
}

func BenchmarkPowF32Scalar(b *testing.B) {
	a, bb := benchPowF32()
	dst := make([]float32, benchN)
	b.SetBytes(12 * benchN)
	for i := 0; i < b.N; i++ {
		for j := range dst {
			dst[j] = float32(math.Pow(float64(a[j]), float64(bb[j])))
		}
	}
}

func BenchmarkPowF64(b *testing.B) {
	a := make([]float64, benchN)
	bb := make([]float64, benchN)
	for i := 0; i < benchN; i++ {
		a[i] = float64(i%97)/10 + 0.5
		bb[i] = float64(i%17)/8 - 1
	}
	dst := make([]float64, benchN)
	b.SetBytes(24 * benchN)
	for i := 0; i < b.N; i++ {
		PowF64(dst, a, bb)
	}
}

func BenchmarkPowF64Scalar(b *testing.B) {
	a := make([]float64, benchN)
	bb := make([]float64, benchN)
	for i := 0; i < benchN; i++ {
		a[i] = float64(i%97)/10 + 0.5
		bb[i] = float64(i%17)/8 - 1
	}
	dst := make([]float64, benchN)
	b.SetBytes(24 * benchN)
	for i := 0; i < b.N; i++ {
		for j := range dst {
			dst[j] = math.Pow(a[j], bb[j])
		}
	}
}

func benchTrigData() []float32 {
	a := make([]float32, benchN)
	for i := range a {
		a[i] = float32(i%200-100) / 20
	}
	return a
}

func BenchmarkSinF32(b *testing.B) {
	a := benchTrigData()
	dst := make([]float32, benchN)
	b.SetBytes(8 * benchN)
	for i := 0; i < b.N; i++ {
		SinF32(dst, a)
	}
}

func BenchmarkSinF32Scalar(b *testing.B) {
	a := benchTrigData()
	dst := make([]float32, benchN)
	b.SetBytes(8 * benchN)
	for i := 0; i < b.N; i++ {
		for j := range dst {
			dst[j] = float32(math.Sin(float64(a[j])))
		}
	}
}

func benchTrigData64() []float64 {
	a := make([]float64, benchN)
	for i := range a {
		a[i] = float64(i%200-100) / 20
	}
	return a
}

func BenchmarkSinF64(b *testing.B) {
	a := benchTrigData64()
	dst := make([]float64, benchN)
	b.SetBytes(16 * benchN)
	for i := 0; i < b.N; i++ {
		SinF64(dst, a)
	}
}

func BenchmarkSinF64Scalar(b *testing.B) {
	a := benchTrigData64()
	dst := make([]float64, benchN)
	b.SetBytes(16 * benchN)
	for i := 0; i < b.N; i++ {
		for j := range dst {
			dst[j] = math.Sin(a[j])
		}
	}
}
