// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

// mpr.simd 基准的 Go 侧: 切片 API 的原生批次开销。
//
// 数据 1M 个 f32, 每个 Benchmark 处理整份切片; 指标 ns/元素。
// Go 的入口是整片写入 (dst, a, b), 与 Zig / C++ / Rust 的逐批 reduce 不同形,
// 只在同语言内比较, 不跨语言对绝对值。

package simdbench

import (
	"testing"

	"github.com/quant1x/foundations/mpr/simd"
)

const length = 1 << 20

var sink float32

func corpus() (a, b []float32) {
	a = make([]float32, length)
	b = make([]float32, length)
	for i := range a {
		a[i] = 1 + float32(i%1000)*0.001
		b[i] = 1 + float32((i*7)%1000)*0.0005
	}
	return a, b
}

func report(b *testing.B) {
	b.SetBytes(int64(length) * 4)
	b.ReportMetric(float64(b.Elapsed().Nanoseconds())/float64(b.N*length), "ns/elem")
}

func BenchmarkAddF32(b *testing.B) {
	a, other := corpus()
	dst := make([]float32, length)
	for i := 0; i < b.N; i++ {
		simd.AddF32(dst, a, other)
	}
	sink += dst[0]
	report(b)
}

func BenchmarkMulF32(b *testing.B) {
	a, other := corpus()
	dst := make([]float32, length)
	for i := 0; i < b.N; i++ {
		simd.MulF32(dst, a, other)
	}
	sink += dst[0]
	report(b)
}

func BenchmarkFMAF32(b *testing.B) {
	a, other := corpus()
	dst := make([]float32, length)
	for i := 0; i < b.N; i++ {
		simd.FMAF32(dst, a, other, a)
	}
	sink += dst[0]
	report(b)
}

func BenchmarkMinF32(b *testing.B) {
	a, other := corpus()
	dst := make([]float32, length)
	for i := 0; i < b.N; i++ {
		simd.MinF32(dst, a, other)
	}
	sink += dst[0]
	report(b)
}

func BenchmarkRsqrtF32(b *testing.B) {
	a, _ := corpus()
	dst := make([]float32, length)
	for i := 0; i < b.N; i++ {
		simd.RsqrtF32(dst, a)
	}
	sink += dst[0]
	report(b)
}

func BenchmarkReduceAddF32(b *testing.B) {
	a, _ := corpus()
	for i := 0; i < b.N; i++ {
		sink += simd.ReduceAddF32(a)
	}
	report(b)
}

func BenchmarkExpF32(b *testing.B) {
	a, _ := corpus()
	dst := make([]float32, length)
	for i := 0; i < b.N; i++ {
		simd.ExpF32(dst, a)
	}
	sink += dst[0]
	report(b)
}
