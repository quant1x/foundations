// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

// Package simd 提供定长切片的向量批处理。
//
// Go 没有语言级 SIMD；本包在 GOAMD64=v3（AVX2 + FMA3）下用 Plan 9 汇编实现，
// 其它构建退回标量循环。语义与 xsimd 14.3.0 的 AVX2 构建对齐。
package simd

import (
	"math"
	"unsafe"
)

func minLen[T any](a []T, others ...[]T) int {
	n := len(a)
	for _, s := range others {
		if len(s) < n {
			n = len(s)
		}
	}
	return n
}

// minN 返回各切片长度的最小值；mask 与数据不是同一元素类型，不能共用 minLen。
func minN(v ...int) int {
	m := v[0]
	for _, x := range v[1:] {
		if x < m {
			m = x
		}
	}
	return m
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

// SubF32 计算 dst[i] = a[i] - b[i]，长度取三者最小值。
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

// MulF32 计算 dst[i] = a[i] * b[i]，长度取三者最小值。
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

// DivF32 计算 dst[i] = a[i] / b[i]，长度取三者最小值。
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

// FMAF32 计算 dst[i] = a[i]*b[i] + c[i]，单次舍入，长度取四者最小值。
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

// SqrtF32 计算 dst[i] = sqrt(a[i])。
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

// RsqrtF32 计算 dst[i] 为 a[i] 的平方根倒数；AVX2 下取 VRSQRTPS 的近似值。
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

// ReciprocalF32 计算 dst[i] 为 a[i] 的倒数；AVX2 下取 VRCPPS 的近似值。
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

// MinF32 计算 dst[i] = min(a[i], b[i])；两侧相等时取 a[i]，浮点任一侧为 NaN 时也取 a[i]。
func MinF32(dst, a, b []float32) {
	n := minLen(dst, a, b)
	head := n &^ 7
	if head > 0 {
		minF32(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		if b[i] < a[i] {
			dst[i] = b[i]
		} else {
			dst[i] = a[i]
		}
	}
}

// MaxF32 计算 dst[i] = max(a[i], b[i])；两侧相等时取 a[i]，浮点任一侧为 NaN 时也取 a[i]。
func MaxF32(dst, a, b []float32) {
	n := minLen(dst, a, b)
	head := n &^ 7
	if head > 0 {
		maxF32(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		if b[i] > a[i] {
			dst[i] = b[i]
		} else {
			dst[i] = a[i]
		}
	}
}

// ReduceAddF32 返回 a 的和；整批按 lane 累加后按 xsimd 的归约树求和，不足一批的尾部顺序累加。
func ReduceAddF32(a []float32) float32 {
	head := len(a) &^ 7
	var sum float32
	if head > 0 {
		sum = reduceAddF32(&a[0], head)
	}
	for i := head; i < len(a); i++ {
		sum += a[i]
	}
	return sum
}

// AddF64 计算 dst[i] = a[i] + b[i]，长度取三者最小值。
func AddF64(dst, a, b []float64) {
	n := minLen(dst, a, b)
	head := n &^ 3
	if head > 0 {
		addF64(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = a[i] + b[i]
	}
}

// SubF64 计算 dst[i] = a[i] - b[i]，长度取三者最小值。
func SubF64(dst, a, b []float64) {
	n := minLen(dst, a, b)
	head := n &^ 3
	if head > 0 {
		subF64(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = a[i] - b[i]
	}
}

// MulF64 计算 dst[i] = a[i] * b[i]，长度取三者最小值。
func MulF64(dst, a, b []float64) {
	n := minLen(dst, a, b)
	head := n &^ 3
	if head > 0 {
		mulF64(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = a[i] * b[i]
	}
}

// DivF64 计算 dst[i] = a[i] / b[i]，长度取三者最小值。
func DivF64(dst, a, b []float64) {
	n := minLen(dst, a, b)
	head := n &^ 3
	if head > 0 {
		divF64(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = a[i] / b[i]
	}
}

// FMAF64 计算 dst[i] = a[i]*b[i] + c[i]，单次舍入，长度取四者最小值。
func FMAF64(dst, a, b, c []float64) {
	n := minLen(dst, a, b, c)
	head := n &^ 3
	if head > 0 {
		fmaF64(&dst[0], &a[0], &b[0], &c[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = math.FMA(a[i], b[i], c[i])
	}
}

// SqrtF64 计算 dst[i] = sqrt(a[i])。
func SqrtF64(dst, a []float64) {
	n := minLen(dst, a)
	head := n &^ 3
	if head > 0 {
		sqrtF64(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = math.Sqrt(a[i])
	}
}

// RsqrtF64 计算 dst[i] 为 a[i] 的平方根倒数；f64 无近似指令，返回精确值。
func RsqrtF64(dst, a []float64) {
	n := minLen(dst, a)
	head := n &^ 3
	if head > 0 {
		rsqrtF64(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = 1 / math.Sqrt(a[i])
	}
}

// ReciprocalF64 计算 dst[i] 为 a[i] 的倒数；f64 无近似指令，返回精确值。
func ReciprocalF64(dst, a []float64) {
	n := minLen(dst, a)
	head := n &^ 3
	if head > 0 {
		rcpF64(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = 1 / a[i]
	}
}

// MinF64 计算 dst[i] = min(a[i], b[i])；两侧相等时取 a[i]，浮点任一侧为 NaN 时也取 a[i]。
func MinF64(dst, a, b []float64) {
	n := minLen(dst, a, b)
	head := n &^ 3
	if head > 0 {
		minF64(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		if b[i] < a[i] {
			dst[i] = b[i]
		} else {
			dst[i] = a[i]
		}
	}
}

// MaxF64 计算 dst[i] = max(a[i], b[i])；两侧相等时取 a[i]，浮点任一侧为 NaN 时也取 a[i]。
func MaxF64(dst, a, b []float64) {
	n := minLen(dst, a, b)
	head := n &^ 3
	if head > 0 {
		maxF64(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		if b[i] > a[i] {
			dst[i] = b[i]
		} else {
			dst[i] = a[i]
		}
	}
}

// ReduceAddF64 返回 a 的和；整批按 lane 累加后按 xsimd 的归约树求和，不足一批的尾部顺序累加。
func ReduceAddF64(a []float64) float64 {
	head := len(a) &^ 3
	var sum float64
	if head > 0 {
		sum = reduceAddF64(&a[0], head)
	}
	for i := head; i < len(a); i++ {
		sum += a[i]
	}
	return sum
}

// AddI8 计算 dst[i] = a[i] + b[i]，长度取三者最小值。
func AddI8(dst, a, b []int8) {
	n := minLen(dst, a, b)
	head := n &^ 31
	if head > 0 {
		addI8(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = a[i] + b[i]
	}
}

// SubI8 计算 dst[i] = a[i] - b[i]，长度取三者最小值。
func SubI8(dst, a, b []int8) {
	n := minLen(dst, a, b)
	head := n &^ 31
	if head > 0 {
		subI8(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = a[i] - b[i]
	}
}

// MinI8 计算 dst[i] = min(a[i], b[i])；两侧相等时取 a[i]，浮点任一侧为 NaN 时也取 a[i]。
func MinI8(dst, a, b []int8) {
	n := minLen(dst, a, b)
	head := n &^ 31
	if head > 0 {
		minI8(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		if b[i] < a[i] {
			dst[i] = b[i]
		} else {
			dst[i] = a[i]
		}
	}
}

// MaxI8 计算 dst[i] = max(a[i], b[i])；两侧相等时取 a[i]，浮点任一侧为 NaN 时也取 a[i]。
func MaxI8(dst, a, b []int8) {
	n := minLen(dst, a, b)
	head := n &^ 31
	if head > 0 {
		maxI8(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		if b[i] > a[i] {
			dst[i] = b[i]
		} else {
			dst[i] = a[i]
		}
	}
}

// AddU8 计算 dst[i] = a[i] + b[i]，长度取三者最小值。
func AddU8(dst, a, b []uint8) {
	n := minLen(dst, a, b)
	head := n &^ 31
	if head > 0 {
		addU8(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = a[i] + b[i]
	}
}

// SubU8 计算 dst[i] = a[i] - b[i]，长度取三者最小值。
func SubU8(dst, a, b []uint8) {
	n := minLen(dst, a, b)
	head := n &^ 31
	if head > 0 {
		subU8(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = a[i] - b[i]
	}
}

// MinU8 计算 dst[i] = min(a[i], b[i])；两侧相等时取 a[i]，浮点任一侧为 NaN 时也取 a[i]。
func MinU8(dst, a, b []uint8) {
	n := minLen(dst, a, b)
	head := n &^ 31
	if head > 0 {
		minU8(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		if b[i] < a[i] {
			dst[i] = b[i]
		} else {
			dst[i] = a[i]
		}
	}
}

// MaxU8 计算 dst[i] = max(a[i], b[i])；两侧相等时取 a[i]，浮点任一侧为 NaN 时也取 a[i]。
func MaxU8(dst, a, b []uint8) {
	n := minLen(dst, a, b)
	head := n &^ 31
	if head > 0 {
		maxU8(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		if b[i] > a[i] {
			dst[i] = b[i]
		} else {
			dst[i] = a[i]
		}
	}
}

// AddI16 计算 dst[i] = a[i] + b[i]，长度取三者最小值。
func AddI16(dst, a, b []int16) {
	n := minLen(dst, a, b)
	head := n &^ 15
	if head > 0 {
		addI16(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = a[i] + b[i]
	}
}

// SubI16 计算 dst[i] = a[i] - b[i]，长度取三者最小值。
func SubI16(dst, a, b []int16) {
	n := minLen(dst, a, b)
	head := n &^ 15
	if head > 0 {
		subI16(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = a[i] - b[i]
	}
}

// MulI16 计算 dst[i] = a[i] * b[i]，长度取三者最小值。
func MulI16(dst, a, b []int16) {
	n := minLen(dst, a, b)
	head := n &^ 15
	if head > 0 {
		mulI16(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = a[i] * b[i]
	}
}

// MinI16 计算 dst[i] = min(a[i], b[i])；两侧相等时取 a[i]，浮点任一侧为 NaN 时也取 a[i]。
func MinI16(dst, a, b []int16) {
	n := minLen(dst, a, b)
	head := n &^ 15
	if head > 0 {
		minI16(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		if b[i] < a[i] {
			dst[i] = b[i]
		} else {
			dst[i] = a[i]
		}
	}
}

// MaxI16 计算 dst[i] = max(a[i], b[i])；两侧相等时取 a[i]，浮点任一侧为 NaN 时也取 a[i]。
func MaxI16(dst, a, b []int16) {
	n := minLen(dst, a, b)
	head := n &^ 15
	if head > 0 {
		maxI16(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		if b[i] > a[i] {
			dst[i] = b[i]
		} else {
			dst[i] = a[i]
		}
	}
}

// AddU16 计算 dst[i] = a[i] + b[i]，长度取三者最小值。
func AddU16(dst, a, b []uint16) {
	n := minLen(dst, a, b)
	head := n &^ 15
	if head > 0 {
		addU16(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = a[i] + b[i]
	}
}

// SubU16 计算 dst[i] = a[i] - b[i]，长度取三者最小值。
func SubU16(dst, a, b []uint16) {
	n := minLen(dst, a, b)
	head := n &^ 15
	if head > 0 {
		subU16(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = a[i] - b[i]
	}
}

// MulU16 计算 dst[i] = a[i] * b[i]，长度取三者最小值。
func MulU16(dst, a, b []uint16) {
	n := minLen(dst, a, b)
	head := n &^ 15
	if head > 0 {
		mulU16(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = a[i] * b[i]
	}
}

// MinU16 计算 dst[i] = min(a[i], b[i])；两侧相等时取 a[i]，浮点任一侧为 NaN 时也取 a[i]。
func MinU16(dst, a, b []uint16) {
	n := minLen(dst, a, b)
	head := n &^ 15
	if head > 0 {
		minU16(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		if b[i] < a[i] {
			dst[i] = b[i]
		} else {
			dst[i] = a[i]
		}
	}
}

// MaxU16 计算 dst[i] = max(a[i], b[i])；两侧相等时取 a[i]，浮点任一侧为 NaN 时也取 a[i]。
func MaxU16(dst, a, b []uint16) {
	n := minLen(dst, a, b)
	head := n &^ 15
	if head > 0 {
		maxU16(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		if b[i] > a[i] {
			dst[i] = b[i]
		} else {
			dst[i] = a[i]
		}
	}
}

// AddI32 计算 dst[i] = a[i] + b[i]，长度取三者最小值。
func AddI32(dst, a, b []int32) {
	n := minLen(dst, a, b)
	head := n &^ 7
	if head > 0 {
		addI32(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = a[i] + b[i]
	}
}

// SubI32 计算 dst[i] = a[i] - b[i]，长度取三者最小值。
func SubI32(dst, a, b []int32) {
	n := minLen(dst, a, b)
	head := n &^ 7
	if head > 0 {
		subI32(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = a[i] - b[i]
	}
}

// MulI32 计算 dst[i] = a[i] * b[i]，长度取三者最小值。
func MulI32(dst, a, b []int32) {
	n := minLen(dst, a, b)
	head := n &^ 7
	if head > 0 {
		mulI32(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = a[i] * b[i]
	}
}

// MinI32 计算 dst[i] = min(a[i], b[i])；两侧相等时取 a[i]，浮点任一侧为 NaN 时也取 a[i]。
func MinI32(dst, a, b []int32) {
	n := minLen(dst, a, b)
	head := n &^ 7
	if head > 0 {
		minI32(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		if b[i] < a[i] {
			dst[i] = b[i]
		} else {
			dst[i] = a[i]
		}
	}
}

// MaxI32 计算 dst[i] = max(a[i], b[i])；两侧相等时取 a[i]，浮点任一侧为 NaN 时也取 a[i]。
func MaxI32(dst, a, b []int32) {
	n := minLen(dst, a, b)
	head := n &^ 7
	if head > 0 {
		maxI32(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		if b[i] > a[i] {
			dst[i] = b[i]
		} else {
			dst[i] = a[i]
		}
	}
}

// AddU32 计算 dst[i] = a[i] + b[i]，长度取三者最小值。
func AddU32(dst, a, b []uint32) {
	n := minLen(dst, a, b)
	head := n &^ 7
	if head > 0 {
		addU32(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = a[i] + b[i]
	}
}

// SubU32 计算 dst[i] = a[i] - b[i]，长度取三者最小值。
func SubU32(dst, a, b []uint32) {
	n := minLen(dst, a, b)
	head := n &^ 7
	if head > 0 {
		subU32(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = a[i] - b[i]
	}
}

// MulU32 计算 dst[i] = a[i] * b[i]，长度取三者最小值。
func MulU32(dst, a, b []uint32) {
	n := minLen(dst, a, b)
	head := n &^ 7
	if head > 0 {
		mulU32(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = a[i] * b[i]
	}
}

// MinU32 计算 dst[i] = min(a[i], b[i])；两侧相等时取 a[i]，浮点任一侧为 NaN 时也取 a[i]。
func MinU32(dst, a, b []uint32) {
	n := minLen(dst, a, b)
	head := n &^ 7
	if head > 0 {
		minU32(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		if b[i] < a[i] {
			dst[i] = b[i]
		} else {
			dst[i] = a[i]
		}
	}
}

// MaxU32 计算 dst[i] = max(a[i], b[i])；两侧相等时取 a[i]，浮点任一侧为 NaN 时也取 a[i]。
func MaxU32(dst, a, b []uint32) {
	n := minLen(dst, a, b)
	head := n &^ 7
	if head > 0 {
		maxU32(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		if b[i] > a[i] {
			dst[i] = b[i]
		} else {
			dst[i] = a[i]
		}
	}
}

// AddI64 计算 dst[i] = a[i] + b[i]，长度取三者最小值。
func AddI64(dst, a, b []int64) {
	n := minLen(dst, a, b)
	head := n &^ 3
	if head > 0 {
		addI64(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = a[i] + b[i]
	}
}

// SubI64 计算 dst[i] = a[i] - b[i]，长度取三者最小值。
func SubI64(dst, a, b []int64) {
	n := minLen(dst, a, b)
	head := n &^ 3
	if head > 0 {
		subI64(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = a[i] - b[i]
	}
}

// AddU64 计算 dst[i] = a[i] + b[i]，长度取三者最小值。
func AddU64(dst, a, b []uint64) {
	n := minLen(dst, a, b)
	head := n &^ 3
	if head > 0 {
		addU64(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = a[i] + b[i]
	}
}

// SubU64 计算 dst[i] = a[i] - b[i]，长度取三者最小值。
func SubU64(dst, a, b []uint64) {
	n := minLen(dst, a, b)
	head := n &^ 3
	if head > 0 {
		subU64(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = a[i] - b[i]
	}
}

// AbsF32 计算 dst[i] = |a[i]|，等价于清掉符号位（-0 与 NaN 只改符号）。
func AbsF32(dst, a []float32) {
	n := minLen(dst, a)
	head := n &^ 7
	if head > 0 {
		absF32(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = math.Float32frombits(math.Float32bits(a[i]) &^ (1 << 31))
	}
}

// NegF32 计算 dst[i] = -a[i]，按位翻转符号（-0 变成 +0）。
func NegF32(dst, a []float32) {
	n := minLen(dst, a)
	head := n &^ 7
	if head > 0 {
		negF32(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = math.Float32frombits(math.Float32bits(a[i]) ^ (1 << 31))
	}
}

// AbsF64 计算 dst[i] = |a[i]|，等价于清掉符号位。
func AbsF64(dst, a []float64) {
	n := minLen(dst, a)
	head := n &^ 3
	if head > 0 {
		absF64(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = math.Float64frombits(math.Float64bits(a[i]) &^ (1 << 63))
	}
}

// NegF64 计算 dst[i] = -a[i]，按位翻转符号。
func NegF64(dst, a []float64) {
	n := minLen(dst, a)
	head := n &^ 3
	if head > 0 {
		negF64(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = math.Float64frombits(math.Float64bits(a[i]) ^ (1 << 63))
	}
}

// CmpEqF32 逐 lane 比较 dst 与 b 相等时为真；真写 ^uint31(0)，假写 0，NaN 语义与 IEEE 一致。
func CmpEqF32(mask []uint32, a, b []float32) {
	n := minN(len(mask), len(a), len(b))
	head := n &^ 7
	if head > 0 {
		cmpEqF32(&mask[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		if a[i] == b[i] {
			mask[i] = ^uint32(0)
		} else {
			mask[i] = 0
		}
	}
}

// CmpNeF32 逐 lane 比较 两者不等时为真（含 NaN）；真写 ^uint31(0)，假写 0，NaN 语义与 IEEE 一致。
func CmpNeF32(mask []uint32, a, b []float32) {
	n := minN(len(mask), len(a), len(b))
	head := n &^ 7
	if head > 0 {
		cmpNeF32(&mask[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		if a[i] != b[i] {
			mask[i] = ^uint32(0)
		} else {
			mask[i] = 0
		}
	}
}

// CmpLtF32 逐 lane 比较 a 小于 b 时为真；真写 ^uint31(0)，假写 0，NaN 语义与 IEEE 一致。
func CmpLtF32(mask []uint32, a, b []float32) {
	n := minN(len(mask), len(a), len(b))
	head := n &^ 7
	if head > 0 {
		cmpLtF32(&mask[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		if a[i] < b[i] {
			mask[i] = ^uint32(0)
		} else {
			mask[i] = 0
		}
	}
}

// CmpLeF32 逐 lane 比较 a 小于等于 b 时为真；真写 ^uint31(0)，假写 0，NaN 语义与 IEEE 一致。
func CmpLeF32(mask []uint32, a, b []float32) {
	n := minN(len(mask), len(a), len(b))
	head := n &^ 7
	if head > 0 {
		cmpLeF32(&mask[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		if a[i] <= b[i] {
			mask[i] = ^uint32(0)
		} else {
			mask[i] = 0
		}
	}
}

// CmpGtF32 逐 lane 比较 a 大于 b 时为真；真写 ^uint31(0)，假写 0，NaN 语义与 IEEE 一致。
func CmpGtF32(mask []uint32, a, b []float32) {
	n := minN(len(mask), len(a), len(b))
	head := n &^ 7
	if head > 0 {
		cmpGtF32(&mask[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		if a[i] > b[i] {
			mask[i] = ^uint32(0)
		} else {
			mask[i] = 0
		}
	}
}

// CmpGeF32 逐 lane 比较 a 大于等于 b 时为真；真写 ^uint31(0)，假写 0，NaN 语义与 IEEE 一致。
func CmpGeF32(mask []uint32, a, b []float32) {
	n := minN(len(mask), len(a), len(b))
	head := n &^ 7
	if head > 0 {
		cmpGeF32(&mask[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		if a[i] >= b[i] {
			mask[i] = ^uint32(0)
		} else {
			mask[i] = 0
		}
	}
}

// CmpEqF64 逐 lane 比较 dst 与 b 相等时为真；真写 ^uint63(0)，假写 0，NaN 语义与 IEEE 一致。
func CmpEqF64(mask []uint64, a, b []float64) {
	n := minN(len(mask), len(a), len(b))
	head := n &^ 3
	if head > 0 {
		cmpEqF64(&mask[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		if a[i] == b[i] {
			mask[i] = ^uint64(0)
		} else {
			mask[i] = 0
		}
	}
}

// CmpNeF64 逐 lane 比较 两者不等时为真（含 NaN）；真写 ^uint63(0)，假写 0，NaN 语义与 IEEE 一致。
func CmpNeF64(mask []uint64, a, b []float64) {
	n := minN(len(mask), len(a), len(b))
	head := n &^ 3
	if head > 0 {
		cmpNeF64(&mask[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		if a[i] != b[i] {
			mask[i] = ^uint64(0)
		} else {
			mask[i] = 0
		}
	}
}

// CmpLtF64 逐 lane 比较 a 小于 b 时为真；真写 ^uint63(0)，假写 0，NaN 语义与 IEEE 一致。
func CmpLtF64(mask []uint64, a, b []float64) {
	n := minN(len(mask), len(a), len(b))
	head := n &^ 3
	if head > 0 {
		cmpLtF64(&mask[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		if a[i] < b[i] {
			mask[i] = ^uint64(0)
		} else {
			mask[i] = 0
		}
	}
}

// CmpLeF64 逐 lane 比较 a 小于等于 b 时为真；真写 ^uint63(0)，假写 0，NaN 语义与 IEEE 一致。
func CmpLeF64(mask []uint64, a, b []float64) {
	n := minN(len(mask), len(a), len(b))
	head := n &^ 3
	if head > 0 {
		cmpLeF64(&mask[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		if a[i] <= b[i] {
			mask[i] = ^uint64(0)
		} else {
			mask[i] = 0
		}
	}
}

// CmpGtF64 逐 lane 比较 a 大于 b 时为真；真写 ^uint63(0)，假写 0，NaN 语义与 IEEE 一致。
func CmpGtF64(mask []uint64, a, b []float64) {
	n := minN(len(mask), len(a), len(b))
	head := n &^ 3
	if head > 0 {
		cmpGtF64(&mask[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		if a[i] > b[i] {
			mask[i] = ^uint64(0)
		} else {
			mask[i] = 0
		}
	}
}

// CmpGeF64 逐 lane 比较 a 大于等于 b 时为真；真写 ^uint63(0)，假写 0，NaN 语义与 IEEE 一致。
func CmpGeF64(mask []uint64, a, b []float64) {
	n := minN(len(mask), len(a), len(b))
	head := n &^ 3
	if head > 0 {
		cmpGeF64(&mask[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		if a[i] >= b[i] {
			mask[i] = ^uint64(0)
		} else {
			mask[i] = 0
		}
	}
}

// SelectF32 计算 dst[i] = mask[i] 的最高位为 1 ? a[i] : b[i]。
func SelectF32(dst, a, b []float32, mask []uint32) {
	n := minN(len(dst), len(a), len(b), len(mask))
	head := n &^ 7
	if head > 0 {
		selectF32(&dst[0], &a[0], &b[0], &mask[0], head)
	}
	for i := head; i < n; i++ {
		if mask[i]>>31 != 0 {
			dst[i] = a[i]
		} else {
			dst[i] = b[i]
		}
	}
}

// SelectF64 计算 dst[i] = mask[i] 的最高位为 1 ? a[i] : b[i]。
func SelectF64(dst, a, b []float64, mask []uint64) {
	n := minN(len(dst), len(a), len(b), len(mask))
	head := n &^ 3
	if head > 0 {
		selectF64(&dst[0], &a[0], &b[0], &mask[0], head)
	}
	for i := head; i < n; i++ {
		if mask[i]>>63 != 0 {
			dst[i] = a[i]
		} else {
			dst[i] = b[i]
		}
	}
}

// ToInt32 计算 dst[i] = int32(a[i])：向零截断，NaN 与越界值取 math.MinInt32（同 vcvttps2dq）。
func ToInt32(dst []int32, a []float32) {
	n := minN(len(dst), len(a))
	head := n &^ 7
	if head > 0 {
		toInt32(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		if math.IsNaN(float64(a[i])) || a[i] >= 2147483648 || a[i] < -2147483648 {
			dst[i] = math.MinInt32
		} else {
			dst[i] = int32(a[i])
		}
	}
}

// ToFloat32 计算 dst[i] = float32(a[i])，按最近偶数舍入（同 vcvtdq2ps）。
func ToFloat32(dst []float32, a []int32) {
	n := minN(len(dst), len(a))
	head := n &^ 7
	if head > 0 {
		toFloat32(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = float32(a[i])
	}
}

// WidenF32 把 f32 逐 lane 扩成 f64（vcvtps2pd）。
func WidenF32(dst []float64, a []float32) {
	n := minN(len(dst), len(a))
	head := n &^ 3
	if head > 0 {
		widenF32(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = float64(a[i])
	}
}

// NarrowF64 把 f64 逐 lane 收窄成 f32（vcvtpd2ps），溢出得到 ±inf。
func NarrowF64(dst []float32, a []float64) {
	n := minN(len(dst), len(a))
	head := n &^ 3
	if head > 0 {
		narrowF64(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = float32(a[i])
	}
}

// SwizzleF32 以 idx 的前 8 个元素为索引模板，逐块重排 a：dst[i] = a[块首 + idx[i]%8]。
// len(idx) 不足 8 时 panic。
func SwizzleF32(dst, a []float32, idx []uint32) {
	if len(idx) < 8 {
		panic("simd: SwizzleF32 需要至少 8 个索引")
	}
	n := minLen(dst, a)
	head := n &^ 7
	if head > 0 {
		swizzleF32(&dst[0], &a[0], &idx[0], head)
	}
	for i := head; i < n; i += 8 {
		for k := 0; k < 8 && i+k < n; k++ {
			dst[i+k] = a[i+int(idx[k]&7)]
		}
	}
}

// SwizzleF64 以 idx 的前 4 个元素为索引模板，逐块重排 a：dst[i] = a[块首 + idx[i]%4]。
// len(idx) 不足 4 时 panic。AVX2 没有按 qword 变址的 permute，这里把每个 f64 拆成
// 两个相邻的 32 位 lane，复用 VPERMPS。
func SwizzleF64(dst, a []float64, idx []uint64) {
	if len(idx) < 4 {
		panic("simd: SwizzleF64 需要至少 4 个索引")
	}
	n := minLen(dst, a)
	if n == 0 {
		return
	}
	var pi [8]uint32
	for i := 0; i < 4; i++ {
		k := uint32(idx[i] & 3)
		pi[2*i], pi[2*i+1] = 2*k, 2*k+1
	}
	df := unsafe.Slice((*float32)(unsafe.Pointer(&dst[0])), 2*n)
	af := unsafe.Slice((*float32)(unsafe.Pointer(&a[0])), 2*n)
	SwizzleF32(df, af, pi[:])
}

// RotateLeftF32 逐块把 lane 向左循环移 m 位：dst[i] = a[块首 + (i+m)%8]。
func RotateLeftF32(dst, a []float32, m int) {
	k := ((m % 8) + 8) % 8
	var idx [8]uint32
	for i := range idx {
		idx[i] = uint32((i + k) % 8)
	}
	SwizzleF32(dst, a, idx[:])
}

// RotateRightF32 逐块把 lane 向右循环移 m 位：dst[i] = a[块首 + (i-m)%8]。
func RotateRightF32(dst, a []float32, m int) {
	k := ((m % 8) + 8) % 8
	RotateLeftF32(dst, a, 8-k)
}

// RotateLeftF64 逐块把 lane 向左循环移 m 位：dst[i] = a[块首 + (i+m)%4]。
func RotateLeftF64(dst, a []float64, m int) {
	k := ((m % 4) + 4) % 4
	var idx [4]uint64
	for i := range idx {
		idx[i] = uint64((i + k) % 4)
	}
	SwizzleF64(dst, a, idx[:])
}

// RotateRightF64 逐块把 lane 向右循环移 m 位：dst[i] = a[块首 + (i-m)%4]。
func RotateRightF64(dst, a []float64, m int) {
	k := ((m % 4) + 4) % 4
	RotateLeftF64(dst, a, 4-k)
}

// ClipF32 计算 dst[i] = min(hi[i], max(a[i], lo[i]))。
// 任一侧为 NaN 时按 max 取 a、min 取 hi 的约定返回（与 xsimd 的 clip 一致）。
func ClipF32(dst, a, lo, hi []float32) {
	n := minN(len(dst), len(a), len(lo), len(hi))
	head := n &^ 7
	if head > 0 {
		clipF32(&dst[0], &a[0], &lo[0], &hi[0], head)
	}
	for i := head; i < n; i++ {
		t := a[i]
		if lo[i] > t {
			t = lo[i]
		}
		if t < hi[i] {
			dst[i] = t
		} else {
			dst[i] = hi[i]
		}
	}
}

// ClipF64 计算 dst[i] = min(hi[i], max(a[i], lo[i]))。
func ClipF64(dst, a, lo, hi []float64) {
	n := minN(len(dst), len(a), len(lo), len(hi))
	head := n &^ 3
	if head > 0 {
		clipF64(&dst[0], &a[0], &lo[0], &hi[0], head)
	}
	for i := head; i < n; i++ {
		t := a[i]
		if lo[i] > t {
			t = lo[i]
		}
		if t < hi[i] {
			dst[i] = t
		} else {
			dst[i] = hi[i]
		}
	}
}

// DotF32 返回 a 与 b 的点积：整批按 lane 用 FMA 累加，再按 xsimd 的归约树求和，
// 不足一批的尾部用标量乘加顺序累加。长度取两者最小值。
func DotF32(a, b []float32) float32 {
	n := minLen(a, b)
	head := n &^ 7
	var sum float32
	if head > 0 {
		sum = dotF32(&a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		sum += a[i] * b[i]
	}
	return sum
}

// SumSquaresF32 返回 a 的平方和，累加顺序与 DotF32(a, a) 相同。
func SumSquaresF32(a []float32) float32 {
	return DotF32(a, a)
}

// NormF32 返回 a 的欧氏范数，即 SumSquaresF32 的平方根。
func NormF32(a []float32) float32 {
	return float32(math.Sqrt(float64(SumSquaresF32(a))))
}

// DotF64 返回 a 与 b 的点积；累加与归约顺序同 DotF32。
func DotF64(a, b []float64) float64 {
	n := minLen(a, b)
	head := n &^ 3
	var sum float64
	if head > 0 {
		sum = dotF64(&a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		sum += a[i] * b[i]
	}
	return sum
}

// SumSquaresF64 返回 a 的平方和，累加顺序与 DotF64(a, a) 相同。
func SumSquaresF64(a []float64) float64 {
	return DotF64(a, a)
}

// NormF64 返回 a 的欧氏范数，即 SumSquaresF64 的平方根。
func NormF64(a []float64) float64 {
	return math.Sqrt(SumSquaresF64(a))
}

// exp 的常量与多项式取自 xsimd 的 common 实现，按位给出；标量路径逐步镜像同一算式。
var (
	expInvLog2f = math.Float32frombits(0x3fb8aa3b)
	expLog2Hif  = math.Float32frombits(0x3f318000)
	expLog2Lof  = math.Float32frombits(0xb95e8083)
	expC0f      = math.Float32frombits(0x3f000000)
	expC1f      = math.Float32frombits(0x3e2aa9a5)
	expC2f      = math.Float32frombits(0x3d2aa957)
	expC3f      = math.Float32frombits(0x3c098d8b)
	expC4f      = math.Float32frombits(0x3ab778cf)
	expMinLogf  = math.Float32frombits(0xc2b0c0a5)
	expMaxLogf  = math.Float32frombits(0x42b0c0a5)

	expInvLog2d = math.Float64frombits(0x3ff71547652b82fe)
	expLog2Hid  = math.Float64frombits(0x3fe62e42fee00000)
	expLog2Lod  = math.Float64frombits(0x3dea39ef35793c76)
	expC0d      = math.Float64frombits(0x3fc555555555553e)
	expC1d      = math.Float64frombits(0xbf66c16c16bebd93)
	expC2d      = math.Float64frombits(0x3f11566aaf25de2c)
	expC3d      = math.Float64frombits(0xbebbbd41c5d26bf1)
	expC4d      = math.Float64frombits(0x3e66376972bea4d0)
	expMinLogd  = math.Float64frombits(0xc086232bdd7abcd2)
	expMaxLogd  = math.Float64frombits(0x40862e42fefa39ef)
)

// fma32 用 float64 做单次舍入的 f32 乘加: 乘积在 float64 里精确, 只有一次舍入落回 f32。
func fma32(x, y, z float32) float32 {
	return float32(math.FMA(float64(x), float64(y), float64(z)))
}

// hfsqF32 / hfsqF64 求 (0.5*f)*f。arm64 的编译器默认把「减一个乘积」融合成
// FMSUB, 与 xsimd 的两步结果差 1 ulp; 这里用显式 FMA 把乘积固定成单独舍入的一步。
func hfsqF32(f float32) float32 { return fma32(0.5*f, f, 0) }
func hfsqF64(f float64) float64 { return math.FMA(0.5*f, f, 0) }

// expScalarF32 复现 xsimd 的 f32 exp: 就近舍入取 k, 两次补偿归约, 5 项多项式,
// 再按 2^k 缩放并处理上下溢。
func expScalarF32(a float32) float32 {
	k := float32(math.RoundToEven(float64(a * expInvLog2f)))
	x := fma32(-k, expLog2Hif, a)
	x = fma32(-k, expLog2Lof, x)
	y := expC4f
	y = fma32(x, y, expC3f)
	y = fma32(x, y, expC2f)
	y = fma32(x, y, expC1f)
	y = fma32(x, y, expC0f)
	r := fma32(y, x*x, x) + 1
	scale := math.Float32frombits((uint32(int32(k)) + 127) << 23)
	r *= scale
	if a <= expMinLogf {
		r = 0
	}
	if a >= expMaxLogf {
		r = float32(math.Inf(1))
	}
	return r
}

// expScalarF64 复现 xsimd 的 f64 exp: 归约保留 hi/lo, 多项式后用最终修正式。
func expScalarF64(a float64) float64 {
	k := math.RoundToEven(a * expInvLog2d)
	hi := math.FMA(-k, expLog2Hid, a)
	lo := k * expLog2Lod
	x := hi - lo
	t := x * x
	h := expC4d
	h = math.FMA(t, h, expC3d)
	h = math.FMA(t, h, expC2d)
	h = math.FMA(t, h, expC1d)
	h = math.FMA(t, h, expC0d)
	c := math.FMA(-t, h, x)
	r := 1 - ((lo - (x*c)/(2-c)) - hi)
	scale := math.Float64frombits((uint64(int64(k)) + 1023) << 52)
	r *= scale
	if a <= expMinLogd {
		r = 0
	}
	if a >= expMaxLogd {
		r = math.Inf(1)
	}
	return r
}

// ExpF32 逐 lane 计算 e^a，结果与 xsimd 14.3.0 的 AVX2 构建逐位一致。
func ExpF32(dst, a []float32) {
	n := minLen(dst, a)
	head := n &^ 7
	if head > 0 {
		expF32(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = expScalarF32(a[i])
	}
}

// ExpF64 逐 lane 计算 e^a，结果与 xsimd 14.3.0 的 AVX2 构建逐位一致。
func ExpF64(dst, a []float64) {
	n := minLen(dst, a)
	head := n &^ 3
	if head > 0 {
		expF64(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = expScalarF64(a[i])
	}
}

var (
	logSmallestf = math.Float32frombits(0x00800000)
	logScale23f  = math.Float32frombits(0x4b000000)
	logHalff     = math.Float32frombits(0x3f000000)
	logTwof      = math.Float32frombits(0x40000000)
	logT1C1f     = math.Float32frombits(0x3e789e26)
	logT1C0f     = math.Float32frombits(0x3eccce13)
	logT2C1f     = math.Float32frombits(0x3e91e9ee)
	logT2C0f     = math.Float32frombits(0x3f2aaaaa)
)

// logScalarF32 复现 xsimd 的 f32 log: 次正规先乘 2^23 并扣 23 个指数,
// 再按位取尾数与阶码, 用 s=f/(2+f) 的有理逼近求 log(1+f)。
func logScalarF32(a float32) float32 {
	x := a
	var k int32
	isnez := a != 0
	if a < logSmallestf && isnez {
		k -= 23
		x *= logScale23f
	}
	ix := int32(math.Float32bits(x))
	ix += 0x3f800000 - 0x3f3504f3
	k += (ix >> 23) - 0x7f
	ix = (ix & 0x007fffff) + 0x3f3504f3
	x = math.Float32frombits(uint32(ix))
	f := x - 1
	s := f / (2 + f)
	z := s * s
	w := z * z
	t1 := w * fma32(w, logT1C1f, logT1C0f)
	t2 := z * fma32(w, logT2C1f, logT2C0f)
	r := t2 + t1
	hfsq := hfsqF32(f)
	dk := float32(k)
	r = fma32(dk, expLog2Hif, fma32(s, hfsq+r, dk*expLog2Lof)-hfsq+f)
	switch {
	case !isnez:
		r = float32(math.Inf(-1))
	case a == float32(math.Inf(1)):
		r = a
	}
	if !(a >= 0) {
		return math.Float32frombits(0xffffffff)
	}
	return r
}

// LogF32 逐 lane 计算自然对数，结果与 xsimd 14.3.0 的 AVX2 构建逐位一致。
func LogF32(dst, a []float32) {
	n := minLen(dst, a)
	head := n &^ 7
	if head > 0 {
		logF32(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = logScalarF32(a[i])
	}
}

var (
	logSmallestd = math.Float64frombits(0x0010000000000000)
	logScale54d  = math.Float64frombits(0x4350000000000000)
	logT1C2d     = math.Float64frombits(0x3fc39a09d078c69f)
	logT1C1d     = math.Float64frombits(0x3fcc71c51d8e78af)
	logT1C0d     = math.Float64frombits(0x3fd999999997fa04)
	logT2C3d     = math.Float64frombits(0x3fc2f112df3e5244)
	logT2C2d     = math.Float64frombits(0x3fc7466496cb03de)
	logT2C1d     = math.Float64frombits(0x3fd2492494229359)
	logT2C0d     = math.Float64frombits(0x3fe5555555555593)
)

// logScalarF64 复现 xsimd 的 f64 log: 取高 32 位拆阶码与尾数，
// 再用 s=f/(2+f) 的有理逼近。
func logScalarF64(a float64) float64 {
	x := a
	var k int64
	isnez := a != 0
	if a < logSmallestd && isnez {
		k -= 54
		x *= logScale54d
	}
	bits := int64(math.Float64bits(x))
	hx := int64(math.Float64bits(a)) >> 32
	hx += 0x3ff00000 - 0x3fe6a09e
	k += (hx >> 20) - 0x3ff
	hx = (hx & 0x000fffff) + 0x3fe6a09e
	x = math.Float64frombits(uint64(hx)<<32 | uint64(bits)&0xffffffff)
	f := x - 1
	s := f / (2 + f)
	z := s * s
	w := z * z
	t1 := math.FMA(w, math.FMA(w, math.FMA(w, logT1C2d, logT1C1d), logT1C0d), 0)
	t2 := math.FMA(z, math.FMA(w, math.FMA(w, math.FMA(w, logT2C3d, logT2C2d), logT2C1d), logT2C0d), 0)
	r := t2 + t1
	hfsq := hfsqF64(f)
	dk := float64(k)
	r = math.FMA(dk, expLog2Hid, math.FMA(s, hfsq+r, dk*expLog2Lod)-hfsq+f)
	switch {
	case !isnez:
		r = math.Inf(-1)
	case a == math.Inf(1):
		r = a
	}
	if !(a >= 0) {
		return math.Float64frombits(0xffffffffffffffff)
	}
	return r
}

// LogF64 逐 lane 计算自然对数，结果与 xsimd 14.3.0 的 AVX2 构建逐位一致。
func LogF64(dst, a []float64) {
	n := minLen(dst, a)
	head := n &^ 3
	if head > 0 {
		logF64(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = logScalarF64(a[i])
	}
}

var (
	exp2Log2f   = math.Float32frombits(0x3f317218)
	exp2MinLogf = math.Float32frombits(0xc2fe0000)
	exp2MaxLogf = math.Float32frombits(0x42fe0000)
	exp2C0f     = math.Float32frombits(0x3e75fdf1)
	exp2C1f     = math.Float32frombits(0x3d6356eb)
	exp2C2f     = math.Float32frombits(0x3c1d9422)
	exp2C3f     = math.Float32frombits(0x3ab01218)
	exp2C4f     = math.Float32frombits(0x3922c8c4)

	exp2Log2d   = math.Float64frombits(0x3fe62e42fefa39ef)
	exp2MinLogd = math.Float64frombits(0xc08ff80000000000)
	exp2MaxLogd = math.Float64frombits(0x408ff80000000000)
)

// exp2ScalarF32 复现 xsimd 的 f32 2^a: 先减整数部分, 5 项多项式后用 2^k 缩放。
func exp2ScalarF32(a float32) float32 {
	k := float32(math.RoundToEven(float64(a)))
	x := a - k
	y := exp2C4f
	y = fma32(x, y, exp2C3f)
	y = fma32(x, y, exp2C2f)
	y = fma32(x, y, exp2C1f)
	y = fma32(x, y, exp2C0f)
	r := fma32(y, x*x, x*exp2Log2f) + 1
	scale := math.Float32frombits((uint32(int32(k)) + 127) << 23)
	r *= scale
	if a <= exp2MinLogf {
		r = 0
	}
	if a >= exp2MaxLogf {
		r = float32(math.Inf(1))
	}
	return r
}

// exp2ScalarF64 复现 xsimd 的 f64 2^a。
func exp2ScalarF64(a float64) float64 {
	k := math.RoundToEven(a)
	// (a-k)*log2 必须单独舍入: arm64 的编译器会把随后的 1 + x 融合成 FMADDD。
	x := math.FMA(a-k, exp2Log2d, 0)
	t := x * x
	h := expC4d
	h = math.FMA(t, h, expC3d)
	h = math.FMA(t, h, expC2d)
	h = math.FMA(t, h, expC1d)
	h = math.FMA(t, h, expC0d)
	c := math.FMA(-t, h, x)
	r := (1 + x) + x*c/(2-c)
	scale := math.Float64frombits((uint64(int64(k)) + 1023) << 52)
	r *= scale
	if a <= exp2MinLogd {
		r = 0
	}
	if a >= exp2MaxLogd {
		r = math.Inf(1)
	}
	return r
}

// Exp2F32 逐 lane 计算 2^a，结果与 xsimd 14.3.0 的 AVX2 构建逐位一致。
func Exp2F32(dst, a []float32) {
	n := minLen(dst, a)
	head := n &^ 7
	if head > 0 {
		exp2F32(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = exp2ScalarF32(a[i])
	}
}

// Exp2F64 逐 lane 计算 2^a，结果与 xsimd 14.3.0 的 AVX2 构建逐位一致。
func Exp2F64(dst, a []float64) {
	n := minLen(dst, a)
	head := n &^ 3
	if head > 0 {
		exp2F64(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = exp2ScalarF64(a[i])
	}
}

var (
	log2Scale25f   = math.Float32frombits(0x4c000000)
	log2InvLog2f   = math.Float32frombits(0x3fb8aa3b)
	log2InvLog2Hid = math.Float64frombits(0x3ff7154765200000)
	log2InvLog2Lod = math.Float64frombits(0x3de705fc2eefa200)
	log2HiMaskd    = math.Float64frombits(0xffffffff00000000)
)

// log2ScalarF32 复现 xsimd 的 f32 log2: 与 log 同一条归约, 收尾换成
// fms(s, hfsq+R, hfsq) + f 后乘 1/ln2 再加阶码。
func log2ScalarF32(a float32) float32 {
	x := a
	var k int32
	isnez := a != 0
	if a < logSmallestf && isnez {
		k -= 25
		x *= log2Scale25f
	}
	ix := int32(math.Float32bits(x))
	ix += 0x3f800000 - 0x3f3504f3
	k += (ix >> 23) - 0x7f
	ix = (ix & 0x007fffff) + 0x3f3504f3
	x = math.Float32frombits(uint32(ix))
	f := x - 1
	s := f / (2 + f)
	z := s * s
	w := z * z
	t1 := w * fma32(w, logT1C1f, logT1C0f)
	t2 := z * fma32(w, logT2C1f, logT2C0f)
	r := t1 + t2
	hfsq := hfsqF32(f)
	dk := float32(k)
	inner := float32(math.FMA(float64(s), float64(hfsq+r), -float64(hfsq))) + f
	r = fma32(inner, log2InvLog2f, dk)
	switch {
	case !isnez:
		r = float32(math.Inf(-1))
	case a == float32(math.Inf(1)):
		r = a
	}
	if !(a >= 0) {
		return math.Float32frombits(0xffffffff)
	}
	return r
}

// log2ScalarF64 复现 xsimd 的 f64 log2: 末段用 hi/lo 拆分加 Kahan 求和。
func log2ScalarF64(a float64) float64 {
	x := a
	var k int64
	isnez := a != 0
	if a < logSmallestd && isnez {
		k -= 54
		x *= logScale54d
	}
	bits := int64(math.Float64bits(x))
	hx := int64(math.Float64bits(a)) >> 32
	hx += 0x3ff00000 - 0x3fe6a09e
	k += (hx >> 20) - 0x3ff
	hx = (hx & 0x000fffff) + 0x3fe6a09e
	x = math.Float64frombits(uint64(hx)<<32 | uint64(bits)&0xffffffff)
	f := x - 1
	s := f / (2 + f)
	z := s * s
	w := z * z
	t1 := w * math.FMA(w, math.FMA(w, logT1C2d, logT1C1d), logT1C0d)
	t2 := z * math.FMA(w, math.FMA(w, math.FMA(w, logT2C3d, logT2C2d), logT2C1d), logT2C0d)
	r := t2 + t1
	hfsq := hfsqF64(f)
	hi := f - hfsq
	hi = math.Float64frombits(math.Float64bits(hi) & math.Float64bits(log2HiMaskd))
	lo := math.FMA(s, hfsq+r, (f-hi)-hfsq)
	valHi := hi * log2InvLog2Hid
	valLo := math.FMA(lo+hi, log2InvLog2Lod, lo*log2InvLog2Hid)
	dk := float64(k)
	w1 := dk + valHi
	valLo += (dk - w1) + valHi
	r = valLo + w1
	switch {
	case !isnez:
		r = math.Inf(-1)
	case a == math.Inf(1):
		r = a
	}
	if !(a >= 0) {
		return math.Float64frombits(0xffffffffffffffff)
	}
	return r
}

// Log2F32 逐 lane 计算以 2 为底的对数，结果与 xsimd 14.3.0 的 AVX2 构建逐位一致。
func Log2F32(dst, a []float32) {
	n := minLen(dst, a)
	head := n &^ 7
	if head > 0 {
		log2F32(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = log2ScalarF32(a[i])
	}
}

// Log2F64 逐 lane 计算以 2 为底的对数，结果与 xsimd 14.3.0 的 AVX2 构建逐位一致。
func Log2F64(dst, a []float64) {
	n := minLen(dst, a)
	head := n &^ 3
	if head > 0 {
		log2F64(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = log2ScalarF64(a[i])
	}
}

var (
	log10IvHif     = math.Float32frombits(0x3ede6000)
	log10IvLof     = math.Float32frombits(0xb804ead9)
	log10TwoHif    = math.Float32frombits(0x3e9a2080)
	log10TwoLof    = math.Float32frombits(0x355427db)
	log10HalfMaskf = math.Float32frombits(0xfffff000)

	log10IvHid  = math.Float64frombits(0x3fdbcb7b15200000)
	log10IvLod  = math.Float64frombits(0x3dbb9438ca9aadd5)
	log10TwoHid = math.Float64frombits(0x3fd34413509f6000)
	log10TwoLod = math.Float64frombits(0x3d59fef311f12b36)
)

// log10ScalarF32 复现 xsimd 的 f32 log10: 归约同 log2, 收尾把 f 拆成 hibits/lobits
// 后与 ivln10hi/lo 做四次 fma。
func log10ScalarF32(a float32) float32 {
	x := a
	var k int32
	isnez := a != 0
	if a < logSmallestf && isnez {
		k -= 25
		x *= log2Scale25f
	}
	ix := int32(math.Float32bits(x))
	ix += 0x3f800000 - 0x3f3504f3
	k += (ix >> 23) - 0x7f
	ix = (ix & 0x007fffff) + 0x3f3504f3
	x = math.Float32frombits(uint32(ix))
	f := x - 1
	s := f / (2 + f)
	z := s * s
	w := z * z
	t1 := w * fma32(w, logT1C1f, logT1C0f)
	t2 := z * fma32(w, logT2C1f, logT2C0f)
	r := t2 + t1
	hfsq := hfsqF32(f)
	dk := float32(k)
	hibits := math.Float32frombits(math.Float32bits(f-hfsq) & 0xfffff000)
	lobits := fma32(s, hfsq+r, (f-hibits)-hfsq)
	t := dk * log10TwoLof
	t = fma32(lobits+hibits, log10IvLof, t)
	t = fma32(lobits, log10IvHif, t)
	t = fma32(hibits, log10IvHif, t)
	r = fma32(dk, log10TwoHif, t)
	switch {
	case !isnez:
		r = float32(math.Inf(-1))
	case a == float32(math.Inf(1)):
		r = a
	}
	if !(a >= 0) {
		return math.Float32frombits(0xffffffff)
	}
	return r
}

// log10ScalarF64 复现 xsimd 的 f64 log10: hi/lo 拆分后做 Kahan 求和。
func log10ScalarF64(a float64) float64 {
	x := a
	var k int64
	isnez := a != 0
	if a < logSmallestd && isnez {
		k -= 54
		x *= logScale54d
	}
	bits := int64(math.Float64bits(x))
	hx := int64(math.Float64bits(a)) >> 32
	hx += 0x3ff00000 - 0x3fe6a09e
	k += (hx >> 20) - 0x3ff
	hx = (hx & 0x000fffff) + 0x3fe6a09e
	x = math.Float64frombits(uint64(hx)<<32 | uint64(bits)&0xffffffff)
	f := x - 1
	s := f / (2 + f)
	z := s * s
	w := z * z
	t1 := w * math.FMA(w, math.FMA(w, logT1C2d, logT1C1d), logT1C0d)
	t2 := z * math.FMA(w, math.FMA(w, math.FMA(w, logT2C3d, logT2C2d), logT2C1d), logT2C0d)
	r := t2 + t1
	hfsq := hfsqF64(f)
	hi := math.Float64frombits(math.Float64bits(f-hfsq) & 0xffffffff00000000)
	lo := ((f - hi) - hfsq) + s*(hfsq+r)
	dk := float64(k)
	valHi := hi * log10IvHid
	y := dk * log10TwoHid
	valLo := (dk*log10TwoLod + (lo+hi)*log10IvLod) + lo*log10IvHid
	w1 := y + valHi
	valLo += (y - w1) + valHi
	r = valLo + w1
	switch {
	case !isnez:
		r = math.Inf(-1)
	case a == math.Inf(1):
		r = a
	}
	if !(a >= 0) {
		return math.Float64frombits(0xffffffffffffffff)
	}
	return r
}

// Log10F32 逐 lane 计算以 10 为底的对数，结果与 xsimd 14.3.0 的 AVX2 构建逐位一致。
func Log10F32(dst, a []float32) {
	n := minLen(dst, a)
	head := n &^ 7
	if head > 0 {
		log10F32(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = log10ScalarF32(a[i])
	}
}

// Log10F64 逐 lane 计算以 10 为底的对数，结果与 xsimd 14.3.0 的 AVX2 构建逐位一致。
func Log10F64(dst, a []float64) {
	n := minLen(dst, a)
	head := n &^ 3
	if head > 0 {
		log10F64(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = log10ScalarF64(a[i])
	}
}

// powScalarF32 复现 xsimd 的 f32 pow：把零底数换成 1 再取 log，按单位元修正 exp 的
// 输入，最后用指数的奇偶与底数符号收尾；负底数配非整数指数返回全部位的 NaN。
// powFixF32 处理 pow 的特殊值: 单位元、正零底数、负底数的奇偶与非整数指数。
// 输入 z 是 exp(exp*log|base|) 的结果。
func powFixF32(base, exp, z float32) float32 {
	infExp := math.IsInf(float64(exp), 0)
	if exp == 0 || base == 1 || (base == -1 && infExp) {
		z = 1
	}
	if base == 0 && exp > 0 {
		z = 0
	}
	if base < 0 {
		absExp := math.Float32frombits(math.Float32bits(exp) & 0x7fffffff)
		halfTrunc := float32(math.Trunc(float64(absExp) * 0.5))
		rem := absExp - (halfTrunc + halfTrunc)
		odd := rem == 1
		if odd {
			z = math.Float32frombits(math.Float32bits(z) ^ 0x80000000)
		}
		if rem != 0 && !odd && !infExp {
			z = math.Float32frombits(0xffffffff)
		}
	}
	return z
}

func powScalarF32(base, exp float32) float32 {
	infExp := math.IsInf(float64(exp), 0)
	unit := exp == 0 || base == 1 || (base == -1 && infExp)
	zeroPos := base == 0 && exp > 0
	logArg := math.Float32frombits(math.Float32bits(base) & 0x7fffffff)
	if zeroPos {
		logArg = 1
	}
	arg := exp * logScalarF32(logArg)
	if unit {
		arg = 0
	}
	z := expScalarF32(arg)
	if zeroPos {
		z = 0
	}
	if base < 0 {
		absExp := math.Float32frombits(math.Float32bits(exp) & 0x7fffffff)
		halfTrunc := float32(math.Trunc(float64(absExp) * 0.5))
		rem := absExp - (halfTrunc + halfTrunc)
		odd := rem == 1
		if odd {
			z = math.Float32frombits(math.Float32bits(z) ^ 0x80000000)
		}
		if rem != 0 && !odd && !infExp {
			z = math.Float32frombits(0xffffffff)
		}
	}
	return z
}

// powScalarF64 复现 xsimd 的 f64 pow，步骤与 powScalarF32 相同。
// powFixF64 处理 pow 的特殊值, 规则与 powFixF32 相同。
func powFixF64(base, exp, z float64) float64 {
	infExp := math.IsInf(exp, 0)
	if exp == 0 || base == 1 || (base == -1 && infExp) {
		z = 1
	}
	if base == 0 && exp > 0 {
		z = 0
	}
	if base < 0 {
		absExp := math.Float64frombits(math.Float64bits(exp) & 0x7fffffffffffffff)
		halfTrunc := math.Trunc(absExp * 0.5)
		rem := absExp - (halfTrunc + halfTrunc)
		odd := rem == 1
		if odd {
			z = math.Float64frombits(math.Float64bits(z) ^ 0x8000000000000000)
		}
		if rem != 0 && !odd && !infExp {
			z = math.Float64frombits(0xffffffffffffffff)
		}
	}
	return z
}

func powScalarF64(base, exp float64) float64 {
	infExp := math.IsInf(exp, 0)
	unit := exp == 0 || base == 1 || (base == -1 && infExp)
	zeroPos := base == 0 && exp > 0
	logArg := math.Float64frombits(math.Float64bits(base) & 0x7fffffffffffffff)
	if zeroPos {
		logArg = 1
	}
	arg := exp * logScalarF64(logArg)
	if unit {
		arg = 0
	}
	z := expScalarF64(arg)
	if zeroPos {
		z = 0
	}
	if base < 0 {
		absExp := math.Float64frombits(math.Float64bits(exp) & 0x7fffffffffffffff)
		halfTrunc := math.Trunc(absExp * 0.5)
		rem := absExp - (halfTrunc + halfTrunc)
		odd := rem == 1
		if odd {
			z = math.Float64frombits(math.Float64bits(z) ^ 0x8000000000000000)
		}
		if rem != 0 && !odd && !infExp {
			z = math.Float64frombits(0xffffffffffffffff)
		}
	}
	return z
}

// PowF32 计算 dst[i] = a[i]^b[i]，结果与 xsimd 14.3.0 的 AVX2 构建逐位一致。
func PowF32(dst, a, b []float32) {
	n := minLen(dst, a, b)
	head := n &^ 7
	if head > 0 {
		powF32(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = powScalarF32(a[i], b[i])
	}
}

// PowF64 计算 dst[i] = a[i]^b[i]，结果与 xsimd 14.3.0 的 AVX2 构建逐位一致。
func PowF64(dst, a, b []float64) {
	n := minLen(dst, a, b)
	head := n &^ 3
	if head > 0 {
		powF64(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = powScalarF64(a[i], b[i])
	}
}

// HypotF32 计算 dst[i] = sqrt(a[i]^2 + b[i]^2)；平方和用 a*a + b*b 的 fma 形式，
// 与 xsimd 的 hypot 逐位一致。
func HypotF32(dst, a, b []float32) {
	n := minLen(dst, a, b)
	head := n &^ 7
	if head > 0 {
		hypotF32(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		sum := float32(math.FMA(float64(a[i]), float64(a[i]), float64(b[i]*b[i])))
		dst[i] = float32(math.Sqrt(float64(sum)))
	}
}

// HypotF64 计算 dst[i] = sqrt(a[i]^2 + b[i]^2)。
func HypotF64(dst, a, b []float64) {
	n := minLen(dst, a, b)
	head := n &^ 3
	if head > 0 {
		hypotF64(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = math.Sqrt(math.FMA(a[i], a[i], b[i]*b[i]))
	}
}

// FloorF32 向负无穷取整（保留 -0.0 的符号）。
func FloorF32(dst, a []float32) {
	n := minLen(dst, a)
	head := n &^ 7
	if head > 0 {
		floorF32(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = float32(math.Floor(float64(a[i])))
	}
}

// FloorF64 向负无穷取整（保留 -0.0 的符号）。
func FloorF64(dst, a []float64) {
	n := minLen(dst, a)
	head := n &^ 3
	if head > 0 {
		floorF64(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = math.Floor(a[i])
	}
}

// CeilF32 向正无穷取整（保留 -0.0 的符号）。
func CeilF32(dst, a []float32) {
	n := minLen(dst, a)
	head := n &^ 7
	if head > 0 {
		ceilF32(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = float32(math.Ceil(float64(a[i])))
	}
}

// CeilF64 向正无穷取整（保留 -0.0 的符号）。
func CeilF64(dst, a []float64) {
	n := minLen(dst, a)
	head := n &^ 3
	if head > 0 {
		ceilF64(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = math.Ceil(a[i])
	}
}

// TruncF32 向零取整（保留符号）。
func TruncF32(dst, a []float32) {
	n := minLen(dst, a)
	head := n &^ 7
	if head > 0 {
		truncF32(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = float32(math.Trunc(float64(a[i])))
	}
}

// TruncF64 向零取整（保留符号）。
func TruncF64(dst, a []float64) {
	n := minLen(dst, a)
	head := n &^ 3
	if head > 0 {
		truncF64(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = math.Trunc(a[i])
	}
}

// NearbyintF32 按最近偶数取整；NaN 会被静默化。
func NearbyintF32(dst, a []float32) {
	n := minLen(dst, a)
	head := n &^ 7
	if head > 0 {
		nearbyintF32(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = float32(math.RoundToEven(float64(a[i])))
	}
}

// NearbyintF64 按最近偶数取整；NaN 会被静默化。
func NearbyintF64(dst, a []float64) {
	n := minLen(dst, a)
	head := n &^ 3
	if head > 0 {
		nearbyintF64(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = math.RoundToEven(a[i])
	}
}

// NegI8 计算 dst[i] = -a[i]（按补码回绕）。
func NegI8(dst, a []int8) {
	n := minLen(dst, a)
	head := n &^ 31
	if head > 0 {
		negI8(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = -a[i]
	}
}

// NegU8 计算 dst[i] = -a[i]（按补码回绕）。
func NegU8(dst, a []uint8) {
	n := minLen(dst, a)
	head := n &^ 31
	if head > 0 {
		negU8(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = -a[i]
	}
}

// NegI16 计算 dst[i] = -a[i]（按补码回绕）。
func NegI16(dst, a []int16) {
	n := minLen(dst, a)
	head := n &^ 15
	if head > 0 {
		negI16(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = -a[i]
	}
}

// NegU16 计算 dst[i] = -a[i]（按补码回绕）。
func NegU16(dst, a []uint16) {
	n := minLen(dst, a)
	head := n &^ 15
	if head > 0 {
		negU16(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = -a[i]
	}
}

// NegI32 计算 dst[i] = -a[i]（按补码回绕）。
func NegI32(dst, a []int32) {
	n := minLen(dst, a)
	head := n &^ 7
	if head > 0 {
		negI32(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = -a[i]
	}
}

// NegU32 计算 dst[i] = -a[i]（按补码回绕）。
func NegU32(dst, a []uint32) {
	n := minLen(dst, a)
	head := n &^ 7
	if head > 0 {
		negU32(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = -a[i]
	}
}

// NegI64 计算 dst[i] = -a[i]（按补码回绕）。
func NegI64(dst, a []int64) {
	n := minLen(dst, a)
	head := n &^ 3
	if head > 0 {
		negI64(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = -a[i]
	}
}

// NegU64 计算 dst[i] = -a[i]（按补码回绕）。
func NegU64(dst, a []uint64) {
	n := minLen(dst, a)
	head := n &^ 3
	if head > 0 {
		negU64(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		dst[i] = -a[i]
	}
}

// AbsI8 计算 dst[i] = |a[i]|；最小值的绝对值按补码回绕仍是自身。
func AbsI8(dst, a []int8) {
	n := minLen(dst, a)
	head := n &^ 31
	if head > 0 {
		absIntI8(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		if a[i] < 0 {
			dst[i] = -a[i]
		} else {
			dst[i] = a[i]
		}
	}
}

// AbsI16 计算 dst[i] = |a[i]|；最小值的绝对值按补码回绕仍是自身。
func AbsI16(dst, a []int16) {
	n := minLen(dst, a)
	head := n &^ 15
	if head > 0 {
		absIntI16(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		if a[i] < 0 {
			dst[i] = -a[i]
		} else {
			dst[i] = a[i]
		}
	}
}

// AbsI32 计算 dst[i] = |a[i]|；最小值的绝对值按补码回绕仍是自身。
func AbsI32(dst, a []int32) {
	n := minLen(dst, a)
	head := n &^ 7
	if head > 0 {
		absIntI32(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		if a[i] < 0 {
			dst[i] = -a[i]
		} else {
			dst[i] = a[i]
		}
	}
}

// MinI64 计算 dst[i] = min(a[i], b[i])；两侧相等时取 a[i]。
func MinI64(dst, a, b []int64) {
	n := minLen(dst, a, b)
	head := n &^ 3
	if head > 0 {
		minI64(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		if b[i] < a[i] {
			dst[i] = b[i]
		} else {
			dst[i] = a[i]
		}
	}
}

// MaxI64 计算 dst[i] = max(a[i], b[i])；两侧相等时取 a[i]。
func MaxI64(dst, a, b []int64) {
	n := minLen(dst, a, b)
	head := n &^ 3
	if head > 0 {
		maxI64(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		if b[i] > a[i] {
			dst[i] = b[i]
		} else {
			dst[i] = a[i]
		}
	}
}

// AbsI64 计算 dst[i] = |a[i]|；最小值的绝对值按补码回绕仍是自身。
func AbsI64(dst, a []int64) {
	n := minLen(dst, a)
	head := n &^ 3
	if head > 0 {
		absIntI64(&dst[0], &a[0], head)
	}
	for i := head; i < n; i++ {
		if a[i] < 0 {
			dst[i] = -a[i]
		} else {
			dst[i] = a[i]
		}
	}
}

// MinU64 计算 dst[i] = min(a[i], b[i])；两侧相等时取 a[i]。
func MinU64(dst, a, b []uint64) {
	n := minLen(dst, a, b)
	head := n &^ 3
	if head > 0 {
		minU64(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		if b[i] < a[i] {
			dst[i] = b[i]
		} else {
			dst[i] = a[i]
		}
	}
}

// MaxU64 计算 dst[i] = max(a[i], b[i])；两侧相等时取 a[i]。
func MaxU64(dst, a, b []uint64) {
	n := minLen(dst, a, b)
	head := n &^ 3
	if head > 0 {
		maxU64(&dst[0], &a[0], &b[0], head)
	}
	for i := head; i < n; i++ {
		if b[i] > a[i] {
			dst[i] = b[i]
		} else {
			dst[i] = a[i]
		}
	}
}

// ClipI32 计算 dst[i] = min(hi[i], max(a[i], lo[i]))。
func ClipI32(dst, a, lo, hi []int32) {
	n := minN(len(dst), len(a), len(lo), len(hi))
	head := n &^ 7
	if head > 0 {
		clipI32(&dst[0], &a[0], &lo[0], &hi[0], head)
	}
	for i := head; i < n; i++ {
		t := a[i]
		if lo[i] > t {
			t = lo[i]
		}
		if t < hi[i] {
			dst[i] = t
		} else {
			dst[i] = hi[i]
		}
	}
}

// ClipU32 计算 dst[i] = min(hi[i], max(a[i], lo[i]))。
func ClipU32(dst, a, lo, hi []uint32) {
	n := minN(len(dst), len(a), len(lo), len(hi))
	head := n &^ 7
	if head > 0 {
		clipU32(&dst[0], &a[0], &lo[0], &hi[0], head)
	}
	for i := head; i < n; i++ {
		t := a[i]
		if lo[i] > t {
			t = lo[i]
		}
		if t < hi[i] {
			dst[i] = t
		} else {
			dst[i] = hi[i]
		}
	}
}

// ReduceMulF32 返回 a 的乘积：整批按 lane 累乘后按 reduce_add 的树形相乘，尾部顺序相乘。
func ReduceMulF32(a []float32) float32 {
	head := len(a) &^ 7
	prod := float32(1)
	if head > 0 {
		prod = reduceMulF32(&a[0], head)
	}
	for i := head; i < len(a); i++ {
		prod *= a[i]
	}
	return prod
}

// ReduceMulF64 返回 a 的乘积，归约顺序同 ReduceMulF32。
func ReduceMulF64(a []float64) float64 {
	head := len(a) &^ 3
	prod := 1.0
	if head > 0 {
		prod = reduceMulF64(&a[0], head)
	}
	for i := head; i < len(a); i++ {
		prod *= a[i]
	}
	return prod
}

// exp10 的常量取自 xsimd 的 common 实现：归约用 log2(10) 的 hi/lo 两段，
// 多项式是 5 项 Horner（f32）与 p/d 有理式（f64）。
var (
	exp10InvLog2f = math.Float32frombits(0x40549a78)
	exp10Log2Hif  = math.Float32frombits(0x3e9a0000)
	exp10Log2Lof  = math.Float32frombits(0x39826a14)
	exp10C5f      = math.Float32frombits(0x3e54dff1)
	exp10C4f      = math.Float32frombits(0x3f0aacef)
	exp10C3f      = math.Float32frombits(0x3f95eb4c)
	exp10C2f      = math.Float32frombits(0x400237da)
	exp10C1f      = math.Float32frombits(0x4029a926)
	exp10C0f      = math.Float32frombits(0x40135d8e)
	exp10MinLogf  = math.Float32frombits(0xc2179999)
	exp10MaxLogf  = math.Float32frombits(0x4218ec59)

	exp10InvLog2d = math.Float64frombits(0x400a934f0979a371)
	exp10Log2Hid  = math.Float64frombits(0x3fd3440000000000)
	exp10Log2Lod  = math.Float64frombits(0x3ed3509f79fef312)
	exp10P3d      = math.Float64frombits(0x3fa4fd75f3062dd4)
	exp10P2d      = math.Float64frombits(0x40277d9474c55934)
	exp10P1d      = math.Float64frombits(0x40796b7a050349e4)
	exp10P0d      = math.Float64frombits(0x40a2b4798e134a01)
	exp10D2d      = math.Float64frombits(0x405545fdce51ca08)
	exp10D1d      = math.Float64frombits(0x4093e05eefd67782)
	exp10D0d      = math.Float64frombits(0x40a03f37650df6e2)
	exp10MinLogd  = math.Float64frombits(0xc0734413509f79fe)
	exp10MaxLogd  = math.Float64frombits(0x40734413509f79fe)
)

// exp10ScalarF32 复现 xsimd 的 f32 exp10：就近舍入取 k，两段补偿归约，
// 5 项 Horner 后乘 x 加 1，再按 2^k 缩放并处理上下溢。
func exp10ScalarF32(a float32) float32 {
	k := float32(math.RoundToEven(float64(a * exp10InvLog2f)))
	x0 := fma32(-k, exp10Log2Hif, a)
	x := x0 - fma32(k, exp10Log2Lof, 0)
	h := exp10C5f
	h = fma32(x, h, exp10C4f)
	h = fma32(x, h, exp10C3f)
	h = fma32(x, h, exp10C2f)
	h = fma32(x, h, exp10C1f)
	h = fma32(x, h, exp10C0f)
	r := 1 + fma32(h, x, 0)
	if a <= exp10MinLogf {
		return 0
	}
	r *= math.Float32frombits((uint32(int32(k)) + 127) << 23)
	if a >= exp10MaxLogf {
		return float32(math.Inf(1))
	}
	return r
}

// exp10ScalarF64 复现 xsimd 的 f64 exp10：归约两段都用单次舍入，
// 多项式是 p(x²)·x / (d(x²) - p(x²)·x) 的形式。
func exp10ScalarF64(a float64) float64 {
	k := math.RoundToEven(a * exp10InvLog2d)
	x0 := math.FMA(-k, exp10Log2Hid, a)
	x := math.FMA(-k, exp10Log2Lod, x0)
	xx := x * x
	p := exp10P3d
	p = math.FMA(xx, p, exp10P2d)
	p = math.FMA(xx, p, exp10P1d)
	p = math.FMA(xx, p, exp10P0d)
	px := x * p
	d := xx + exp10D2d
	d = math.FMA(xx, d, exp10D1d)
	d = math.FMA(xx, d, exp10D0d)
	x2 := px / (d - px)
	r := 1 + (x2 + x2)
	if a <= exp10MinLogd {
		return 0
	}
	r *= math.Float64frombits((uint64(int64(k)) + 1023) << 52)
	if a >= exp10MaxLogd {
		return math.Inf(1)
	}
	return r
}

// expm1ScalarF32 复现 xsimd 的 f32 expm1：与 exp 共用归约，多项式改为
// 补偿形式，最后按 k 的大小决定用哪一种求 y 的算式。
func expm1ScalarF32(a float32) float32 {
	k := float32(math.RoundToEven(float64(a * expInvLog2f)))
	x0 := fma32(-k, expLog2Hif, a)
	x := fma32(-k, expLog2Lof, x0)
	hx := x * 0.5
	hxs := x * hx
	r := bitFloat32(0x3acf6db4)
	r = fma32(hxs, r, bitFloat32(0xbd08887f))
	r = fma32(hxs, r, 1)
	t := fma32(-r, hx, 3)
	e := hxs * ((r - t) / (6 - fma32(x, t, 0)))
	e = fma32(x, e, -hxs)
	ik := int32(k)
	two2mk := math.Float32frombits((127 - uint32(ik)) << 23)
	y := (1 - two2mk) - (e - x)
	y *= math.Float32frombits((uint32(ik) + 127) << 23)
	if a < bitFloat32(0xc17f1402) {
		return -1
	}
	if a > expMaxLogf {
		return float32(math.Inf(1))
	}
	return y
}

// expm1ScalarF64 复现 xsimd 的 f64 expm1；k < 20 与否则走两条不同的补偿式。
func expm1ScalarF64(a float64) float64 {
	k := math.RoundToEven(a * expInvLog2d)
	hi := math.FMA(-k, expLog2Hid, a)
	lo := math.FMA(k, expLog2Lod, 0)
	x := hi - lo
	hxs := (x * x) * 0.5
	r := bitFloat64(0xbe8afdb76e09c32d)
	r = math.FMA(hxs, r, bitFloat64(0x3ed0cfca86e65239))
	r = math.FMA(hxs, r, bitFloat64(0xbf14ce199eaadbb7))
	r = math.FMA(hxs, r, bitFloat64(0x3f5a01a019fe5585))
	r = math.FMA(hxs, r, bitFloat64(0xbfa11111111110f4))
	r = math.FMA(hxs, r, 1)
	t := 3 - math.FMA(r*0.5, x, 0)
	e := hxs * ((r - t) / (6 - math.FMA(x, t, 0)))
	c := (hi - x) - lo
	e = math.FMA(x, e-c, 0) - c - hxs
	ik := int64(k)
	two2mk := math.Float64frombits((1023 - uint64(ik)) << 52)
	var y float64
	if k < 20 {
		y = (1 - two2mk) - (e - x)
	} else {
		y = 1 + (x - (e + two2mk))
	}
	y *= math.Float64frombits((uint64(ik) + 1023) << 52)
	if a < bitFloat64(0xc04205966f2b4f12) {
		return -1
	}
	if a > 709.782712893384 {
		return math.Inf(1)
	}
	return y
}

// cbrtScalarF32 复现 xsimd 的 f32 cbrt：按 frexp 的阶码拆成 3 的倍数，
// 多项式初值后用一步牛顿迭代，最后补回符号与次正规缩放。
func cbrtScalarF32(a float32) float32 {
	z0 := math.Float32frombits(math.Float32bits(a) & 0x7fffffff)
	denormal := z0 < bitFloat32(0x00800000)
	z := z0
	f := float32(1)
	if denormal {
		z = z0 * 8388608
		f = bitFloat32(0x3ba14518)
	}
	bits := math.Float32bits(z)
	exp := int32((bits&0x7f800000)>>23) - 126
	frac := math.Float32frombits((bits &^ 0x7f800000) | 0x3f000000)
	if z == 0 {
		frac, exp = 0, 0
	}
	h := bitFloat32(0xbe09e49a)
	h = fma32(frac, h, bitFloat32(0x3f0bf0fe))
	h = fma32(frac, h, bitFloat32(0xbf745265))
	h = fma32(frac, h, bitFloat32(0x3f91eb77))
	x := fma32(frac, h, bitFloat32(0x3ece0609))
	e1a := exp
	if e1a < 0 {
		e1a = -e1a
	}
	e1 := e1a / 3
	re := e1a - e1*3
	e := int32(0)
	if exp > 0 {
		e = e1
	} else if exp < 0 {
		e = -e1
	}
	cbrt2 := bitFloat32(0x3f4b2ff5)
	cbrt4 := bitFloat32(0x3f214518)
	if exp >= 0 {
		cbrt2 = bitFloat32(0x3fa14518)
		cbrt4 = bitFloat32(0x3fcb2ff5)
	}
	fact := float32(1)
	if re == 1 {
		fact = cbrt2
	} else if re == 2 {
		fact = cbrt4
	}
	x = (x * fact) * math.Float32frombits((uint32(e)+127)<<23)
	d := x - z/(x*x)
	x -= fma32(d, 1.0/3.0, 0)
	x = math.Float32frombits(math.Float32bits(x)|(math.Float32bits(a)&0x80000000)) * f
	if a == 0 || math.IsInf(float64(a), 0) {
		return a
	}
	return x
}

// cbrtScalarF64 复现 xsimd 的 f64 cbrt；与 f32 同构，牛顿迭代做两步。
func cbrtScalarF64(a float64) float64 {
	z0 := math.Float64frombits(math.Float64bits(a) & 0x7fffffffffffffff)
	denormal := z0 < bitFloat64(0x0010000000000000)
	z := z0
	f := 1.0
	if denormal {
		z = z0 * 4503599627370496
		f = bitFloat64(0x3ed428a2f98d7286)
	}
	bits := math.Float64bits(z)
	exp := int64((bits&0x7ff0000000000000)>>52) - 1022
	frac := math.Float64frombits((bits &^ 0x7ff0000000000000) | 0x3fe0000000000000)
	if z == 0 {
		frac, exp = 0, 0
	}
	h := bitFloat64(0xbfc13c93386fdff6)
	h = math.FMA(frac, h, bitFloat64(0x3fe17e1fc7e59d58))
	h = math.FMA(frac, h, bitFloat64(0xbfee8a4ca3ba37b8))
	h = math.FMA(frac, h, bitFloat64(0x3ff23d6ee505873a))
	x := math.FMA(frac, h, bitFloat64(0x3fd9c0c12122a4fe))
	e1a := exp
	if e1a < 0 {
		e1a = -e1a
	}
	e1 := e1a / 3
	re := e1a - e1*3
	e := int64(0)
	if exp > 0 {
		e = e1
	} else if exp < 0 {
		e = -e1
	}
	cbrt2 := bitFloat64(0x3fe965fea53d6e3d)
	cbrt4 := bitFloat64(0x3fe428a2f98d728b)
	if exp >= 0 {
		cbrt2 = bitFloat64(0x3ff428a2f98d728b)
		cbrt4 = bitFloat64(0x3ff965fea53d6e3d)
	}
	fact := 1.0
	if re == 1 {
		fact = cbrt2
	} else if re == 2 {
		fact = cbrt4
	}
	x = (x * fact) * math.Float64frombits((uint64(e)+1023)<<52)
	third := 1.0 / 3.0
	d := x - z/(x*x)
	x -= math.FMA(d, third, 0)
	d = x - z/(x*x)
	x -= math.FMA(d, third, 0)
	x = math.Float64frombits(math.Float64bits(x)|(math.Float64bits(a)&0x8000000000000000)) * f
	if a == 0 || math.IsInf(a, 0) {
		return a
	}
	return x
}

// roundScalarF32 复现 xsimd 的 f32 round：先取绝对值向上取整，再比较
// 「ceil - 0.5」决定是否退一格，最后补回符号；超过 2^24 直接原样返回。
func roundScalarF32(a float32) float32 {
	v := math.Float32frombits(math.Float32bits(a) & 0x7fffffff)
	c := float32(math.Ceil(float64(v)))
	cp := c
	if c-0.5 > v {
		cp = c - 1
	}
	if v > 16777216 {
		return a
	}
	return math.Float32frombits(math.Float32bits(cp) | (math.Float32bits(a) & 0x80000000))
}

// roundScalarF64 复现 xsimd 的 f64 round；阈值是 2^53。
func roundScalarF64(a float64) float64 {
	v := math.Float64frombits(math.Float64bits(a) & 0x7fffffffffffffff)
	c := math.Ceil(v)
	cp := c
	if c-0.5 > v {
		cp = c - 1
	}
	if v > 9007199254740992 {
		return a
	}
	return math.Float64frombits(math.Float64bits(cp) | (math.Float64bits(a) & 0x8000000000000000))
}

// minScalarF32 / maxScalarF32 是 xsimd 的 min / max：任一侧为 NaN 或两侧相等时取第一个参数。
func minScalarF32(a, b float32) float32 {
	if b < a {
		return b
	}
	return a
}

func maxScalarF32(a, b float32) float32 {
	if a < b {
		return b
	}
	return a
}

func minScalarF64(a, b float64) float64 {
	if b < a {
		return b
	}
	return a
}

func maxScalarF64(a, b float64) float64 {
	if a < b {
		return b
	}
	return a
}

// Exp10F32 逐 lane 计算 10^a，结果与 xsimd 14.3.0 的 AVX2 构建逐位一致。
func Exp10F32(dst, a []float32) {
	n := minLen(dst, a)
	for i := 0; i < n; i++ {
		dst[i] = exp10ScalarF32(a[i])
	}
}

// Exp10F64 逐 lane 计算 10^a，结果与 xsimd 14.3.0 的 AVX2 构建逐位一致。
func Exp10F64(dst, a []float64) {
	n := minLen(dst, a)
	for i := 0; i < n; i++ {
		dst[i] = exp10ScalarF64(a[i])
	}
}

// Expm1F32 逐 lane 计算 e^a - 1，小参数下不与 1 相消。
func Expm1F32(dst, a []float32) {
	n := minLen(dst, a)
	for i := 0; i < n; i++ {
		dst[i] = expm1ScalarF32(a[i])
	}
}

// Expm1F64 逐 lane 计算 e^a - 1，语义同 Expm1F32。
func Expm1F64(dst, a []float64) {
	n := minLen(dst, a)
	for i := 0; i < n; i++ {
		dst[i] = expm1ScalarF64(a[i])
	}
}

// Log1pF32 逐 lane 计算 ln(1+a)，标量实现与 asinh / atanh 共用。
func Log1pF32(dst, a []float32) {
	n := minLen(dst, a)
	for i := 0; i < n; i++ {
		dst[i] = log1pScalarF32(a[i])
	}
}

// Log1pF64 逐 lane 计算 ln(1+a)，语义同 Log1pF32。
func Log1pF64(dst, a []float64) {
	n := minLen(dst, a)
	for i := 0; i < n; i++ {
		dst[i] = log1pScalarF64(a[i])
	}
}

// CbrtF32 逐 lane 计算立方根，负数的结果取负。
func CbrtF32(dst, a []float32) {
	n := minLen(dst, a)
	for i := 0; i < n; i++ {
		dst[i] = cbrtScalarF32(a[i])
	}
}

// CbrtF64 逐 lane 计算立方根，语义同 CbrtF32。
func CbrtF64(dst, a []float64) {
	n := minLen(dst, a)
	for i := 0; i < n; i++ {
		dst[i] = cbrtScalarF64(a[i])
	}
}

// RoundF32 逐 lane 取整，半值远离零；|a| > 2^24 时原样返回。
func RoundF32(dst, a []float32) {
	n := minLen(dst, a)
	for i := 0; i < n; i++ {
		dst[i] = roundScalarF32(a[i])
	}
}

// RoundF64 逐 lane 取整，半值远离零；|a| > 2^53 时原样返回。
func RoundF64(dst, a []float64) {
	n := minLen(dst, a)
	for i := 0; i < n; i++ {
		dst[i] = roundScalarF64(a[i])
	}
}

// ReduceMinF32 返回 a 的最小值：整批按 lane 取 min，再按 min(高半, 低半) 的对半树归约，
// 尾部顺序取 min。空切片返回 +Inf。
func ReduceMinF32(a []float32) float32 {
	n := len(a)
	if n == 0 {
		return float32(math.Inf(1))
	}
	var acc [8]float32
	head := n &^ 7
	if head == 0 {
		res := a[0]
		for i := 1; i < n; i++ {
			res = minScalarF32(res, a[i])
		}
		return res
	}
	copy(acc[:], a[:8])
	for i := 8; i < head; i += 8 {
		for j := 0; j < 8; j++ {
			acc[j] = minScalarF32(acc[j], a[i+j])
		}
	}
	for h := 4; h > 0; h /= 2 {
		for i := 0; i < h; i++ {
			acc[i] = minScalarF32(acc[i+h], acc[i])
		}
	}
	res := acc[0]
	for i := head; i < n; i++ {
		res = minScalarF32(res, a[i])
	}
	return res
}

// ReduceMinF64 返回 a 的最小值，归约顺序同 ReduceMinF32（4 lane 一批）。
func ReduceMinF64(a []float64) float64 {
	n := len(a)
	if n == 0 {
		return math.Inf(1)
	}
	var acc [4]float64
	head := n &^ 3
	if head == 0 {
		res := a[0]
		for i := 1; i < n; i++ {
			res = minScalarF64(res, a[i])
		}
		return res
	}
	copy(acc[:], a[:4])
	for i := 4; i < head; i += 4 {
		for j := 0; j < 4; j++ {
			acc[j] = minScalarF64(acc[j], a[i+j])
		}
	}
	for h := 2; h > 0; h /= 2 {
		for i := 0; i < h; i++ {
			acc[i] = minScalarF64(acc[i+h], acc[i])
		}
	}
	res := acc[0]
	for i := head; i < n; i++ {
		res = minScalarF64(res, a[i])
	}
	return res
}

// ReduceMaxF32 返回 a 的最大值，归约顺序同 ReduceMinF32。空切片返回 -Inf。
func ReduceMaxF32(a []float32) float32 {
	n := len(a)
	if n == 0 {
		return float32(math.Inf(-1))
	}
	var acc [8]float32
	head := n &^ 7
	if head == 0 {
		res := a[0]
		for i := 1; i < n; i++ {
			res = maxScalarF32(res, a[i])
		}
		return res
	}
	copy(acc[:], a[:8])
	for i := 8; i < head; i += 8 {
		for j := 0; j < 8; j++ {
			acc[j] = maxScalarF32(acc[j], a[i+j])
		}
	}
	for h := 4; h > 0; h /= 2 {
		for i := 0; i < h; i++ {
			acc[i] = maxScalarF32(acc[i+h], acc[i])
		}
	}
	res := acc[0]
	for i := head; i < n; i++ {
		res = maxScalarF32(res, a[i])
	}
	return res
}

// ReduceMaxF64 返回 a 的最大值，归约顺序同 ReduceMinF64。
func ReduceMaxF64(a []float64) float64 {
	n := len(a)
	if n == 0 {
		return math.Inf(-1)
	}
	var acc [4]float64
	head := n &^ 3
	if head == 0 {
		res := a[0]
		for i := 1; i < n; i++ {
			res = maxScalarF64(res, a[i])
		}
		return res
	}
	copy(acc[:], a[:4])
	for i := 4; i < head; i += 4 {
		for j := 0; j < 4; j++ {
			acc[j] = maxScalarF64(acc[j], a[i+j])
		}
	}
	for h := 2; h > 0; h /= 2 {
		for i := 0; i < h; i++ {
			acc[i] = maxScalarF64(acc[i+h], acc[i])
		}
	}
	res := acc[0]
	for i := head; i < n; i++ {
		res = maxScalarF64(res, a[i])
	}
	return res
}
