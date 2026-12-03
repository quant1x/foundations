// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

// Package simd 提供定长切片的向量批处理。
//
// Go 没有语言级 SIMD；本包在 GOAMD64=v3（AVX2 + FMA3）下用 Plan 9 汇编实现，
// 其它构建退回标量循环。语义与 xsimd 14.3.0 的 AVX2 构建对齐。
package simd

import "math"

func minLen[T any](a []T, others ...[]T) int {
	n := len(a)
	for _, s := range others {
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
