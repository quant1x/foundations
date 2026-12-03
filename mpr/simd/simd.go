// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

// Package simd 提供 float32 切片的向量批处理。
//
// Go 没有语言级 SIMD；本包用 GOAMD64=v3（AVX2）下的 Plan 9 汇编实现核心运算，
// 其它构建退回标量循环。语义与 xsimd 14.3.0 的 AVX2 构建对齐。
package simd

import "math"

func minLen(a []float32, b ...[]float32) int {
	n := len(a)
	for _, s := range b {
		if len(s) < n {
			n = len(s)
		}
	}
	return n
}

// AddF32 计算 dst[i] = a[i] + b[i]，长度取三者最小值。
func AddF32(dst, a, b []float32) {
	n := minLen(dst, a, b)
	head := n &^ 7
	if head > 0 {
		addF32(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = a[i] + b[i]
	}
}

// SubF32 计算 dst[i] = a[i] - b[i]。
func SubF32(dst, a, b []float32) {
	n := minLen(dst, a, b)
	head := n &^ 7
	if head > 0 {
		subF32(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = a[i] - b[i]
	}
}

// MulF32 计算 dst[i] = a[i] * b[i]。
func MulF32(dst, a, b []float32) {
	n := minLen(dst, a, b)
	head := n &^ 7
	if head > 0 {
		mulF32(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = a[i] * b[i]
	}
}

// DivF32 计算 dst[i] = a[i] / b[i]。
func DivF32(dst, a, b []float32) {
	n := minLen(dst, a, b)
	head := n &^ 7
	if head > 0 {
		divF32(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = a[i] / b[i]
	}
}

// FMAF32 计算 dst[i] = a[i]*b[i] + c[i]（单次舍入）。
func FMAF32(dst, a, b, c []float32) {
	n := minLen(dst, a, b, c)
	head := n &^ 7
	if head > 0 {
		fmaF32(&dst[0], &a[0], &b[0], &c[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = float32(math.FMA(float64(a[i]), float64(b[i]), float64(c[i])))
	}
}

// SqrtF32 计算 dst[i] = sqrt(a[i]).
func SqrtF32(dst, a []float32) {
	n := minLen(dst, a)
	head := n &^ 7
	if head > 0 {
		sqrtF32(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = float32(math.Sqrt(float64(a[i])))
	}
}

// RsqrtF32 计算 dst[i] 为 a[i] 的平方根倒数近似值（VRSQRTPS）。
func RsqrtF32(dst, a []float32) {
	n := minLen(dst, a)
	head := n &^ 7
	if head > 0 {
		rsqrtF32(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = 1 / float32(math.Sqrt(float64(a[i])))
	}
}

// ReciprocalF32 计算 dst[i] 为 a[i] 的倒数近似值（VRCPPS）。
func ReciprocalF32(dst, a []float32) {
	n := minLen(dst, a)
	head := n &^ 7
	if head > 0 {
		rcpF32(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = 1 / a[i]
	}
}

// ReduceAddF32 返回 a 的和，按 AVX2 的归约顺序。
func ReduceAddF32(a []float32) float32 {
	var acc [8]float32
	i := 0
	for ; i+8 <= len(a); i += 8 {
		for j := 0; j < 8; j++ {
			acc[j] += a[i+j]
		}
	}
	var sum float32
	for _, v := range acc {
		sum += v
	}
	for ; i < len(a); i++ {
		sum += a[i]
	}
	return sum
}
