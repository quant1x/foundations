// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package simd

import (
	"math"
	"math/rand"
	"testing"
)

var testLens = []int{0, 1, 3, 7, 8, 9, 15, 16, 17, 24, 33}

func randF32(r *rand.Rand, n int) []float32 {
	out := make([]float32, n)
	for i := range out {
		out[i] = float32(r.Float64()*20 - 10)
	}
	return out
}

func randF64(r *rand.Rand, n int) []float64 {
	out := make([]float64, n)
	for i := range out {
		out[i] = r.Float64()*20 - 10
	}
	return out
}

// off 用于取非对齐起始地址：切片首元素按 4/8 字节对齐，偏移一个元素即错位。
func off[T any](s []T, k int) []T {
	if len(s) < k {
		return nil
	}
	return s[k:]
}

func TestBinaryF32(t *testing.T) {
	r := rand.New(rand.NewSource(1))
	cases := []struct {
		name string
		fn   func(dst, a, b []float32)
		want func(x, y float32) float32
	}{
		{"add", AddF32, func(x, y float32) float32 { return x + y }},
		{"sub", SubF32, func(x, y float32) float32 { return x - y }},
		{"mul", MulF32, func(x, y float32) float32 { return x * y }},
		{"div", DivF32, func(x, y float32) float32 { return x / y }},
		{"min", MinF32, func(x, y float32) float32 {
			if y < x {
				return y
			}
			return x
		}},
		{"max", MaxF32, func(x, y float32) float32 {
			if y > x {
				return y
			}
			return x
		}},
	}
	for _, c := range cases {
		for _, n := range testLens {
			a, b := randF32(r, n+1), randF32(r, n+1)
			for _, k := range []int{0, 1} {
				aa, bb := off(a, k), off(b, k)
				if len(aa) < n || len(bb) < n {
					continue
				}
				aa, bb = aa[:n], bb[:n]
				dst := make([]float32, n)
				c.fn(dst, aa, bb)
				for i := range dst {
					if w := c.want(aa[i], bb[i]); dst[i] != w {
						t.Fatalf("%s n=%d off=%d i=%d got %v want %v", c.name, n, k, i, dst[i], w)
					}
				}
			}
		}
	}
}

func TestBinaryF64(t *testing.T) {
	r := rand.New(rand.NewSource(2))
	cases := []struct {
		name string
		fn   func(dst, a, b []float64)
		want func(x, y float64) float64
	}{
		{"add", AddF64, func(x, y float64) float64 { return x + y }},
		{"sub", SubF64, func(x, y float64) float64 { return x - y }},
		{"mul", MulF64, func(x, y float64) float64 { return x * y }},
		{"div", DivF64, func(x, y float64) float64 { return x / y }},
		{"min", MinF64, func(x, y float64) float64 {
			if y < x {
				return y
			}
			return x
		}},
		{"max", MaxF64, func(x, y float64) float64 {
			if y > x {
				return y
			}
			return x
		}},
	}
	for _, c := range cases {
		for _, n := range testLens {
			a, b := randF64(r, n+1), randF64(r, n+1)
			for _, k := range []int{0, 1} {
				aa, bb := off(a, k), off(b, k)
				if len(aa) < n || len(bb) < n {
					continue
				}
				aa, bb = aa[:n], bb[:n]
				dst := make([]float64, n)
				c.fn(dst, aa, bb)
				for i := range dst {
					if w := c.want(aa[i], bb[i]); dst[i] != w {
						t.Fatalf("%s n=%d off=%d i=%d got %v want %v", c.name, n, k, i, dst[i], w)
					}
				}
			}
		}
	}
}

func TestUnaryAndFMA(t *testing.T) {
	r := rand.New(rand.NewSource(3))
	for _, n := range testLens {
		a := randF32(r, n)
		for i := range a {
			a[i] = float32(math.Abs(float64(a[i]))) + 0.5
		}
		dst := make([]float32, n)

		SqrtF32(dst, a)
		for i := range dst {
			if w := float32(math.Sqrt(float64(a[i]))); dst[i] != w {
				t.Fatalf("sqrt n=%d i=%d got %v want %v", n, i, dst[i], w)
			}
		}

		RsqrtF32(dst, a)
		for i := range dst {
			w := 1 / float32(math.Sqrt(float64(a[i])))
			if math.Abs(float64(dst[i]-w))/float64(w) > 1.5e-3 {
				t.Fatalf("rsqrt n=%d i=%d got %v want %v", n, i, dst[i], w)
			}
		}

		ReciprocalF32(dst, a)
		for i := range dst {
			w := 1 / a[i]
			if math.Abs(float64(dst[i]-w))/float64(w) > 1.5e-3 {
				t.Fatalf("rcp n=%d i=%d got %v want %v", n, i, dst[i], w)
			}
		}

		b := randF32(r, n)
		c := randF32(r, n)
		FMAF32(dst, a, b, c)
		for i := range dst {
			w := float32(math.FMA(float64(a[i]), float64(b[i]), float64(c[i])))
			if dst[i] != w {
				t.Fatalf("fma n=%d i=%d got %v want %v", n, i, dst[i], w)
			}
		}
	}

	da := randF64(r, 33)
	for i := range da {
		da[i] = math.Abs(da[i]) + 0.5
	}
	dd := make([]float64, len(da))
	SqrtF64(dd, da)
	for i := range dd {
		if w := math.Sqrt(da[i]); dd[i] != w {
			t.Fatalf("sqrt f64 i=%d got %v want %v", i, dd[i], w)
		}
	}
	RsqrtF64(dd, da)
	for i := range dd {
		if w := 1 / math.Sqrt(da[i]); dd[i] != w {
			t.Fatalf("rsqrt f64 i=%d got %v want %v", i, dd[i], w)
		}
	}
	ReciprocalF64(dd, da)
	for i := range dd {
		if w := 1 / da[i]; dd[i] != w {
			t.Fatalf("rcp f64 i=%d got %v want %v", i, dd[i], w)
		}
	}
	db := randF64(r, 33)
	dc := randF64(r, 33)
	FMAF64(dd, da, db, dc)
	for i := range dd {
		if w := math.FMA(da[i], db[i], dc[i]); dd[i] != w {
			t.Fatalf("fma f64 i=%d got %v want %v", i, dd[i], w)
		}
	}
}

// TestMinMaxNaN 覆盖「任一侧 NaN 或两侧相等时取第一个参数」的约定。
func TestMinMaxNaN(t *testing.T) {
	nan32 := math.Float32frombits(0x7fc00001)
	inf32 := float32(math.Inf(1))
	f32cases := []struct{ a, b, min, max float32 }{
		{nan32, 1, nan32, nan32},
		{1, nan32, 1, 1},
		{math.Float32frombits(0x80000000), 0, math.Float32frombits(0x80000000), math.Float32frombits(0x80000000)},
		{0, math.Float32frombits(0x80000000), 0, 0},
		{3, 3, 3, 3},
		{5, -2, -2, 5},
		{inf32, 2, 2, inf32},
	}
	for _, c := range f32cases {
		for _, n := range []int{8, 9} { // 一条整批 + 一条带尾部
			a := make([]float32, n)
			b := make([]float32, n)
			a[0], b[0] = c.a, c.b
			for i := 1; i < n; i++ {
				a[i], b[i] = 7, 7
			}
			dst := make([]float32, n)
			MinF32(dst, a, b)
			if math.Float32bits(dst[0]) != math.Float32bits(c.min) {
				t.Fatalf("min(%v,%v) n=%d got %v want %v", c.a, c.b, n, dst[0], c.min)
			}
			MaxF32(dst, a, b)
			if math.Float32bits(dst[0]) != math.Float32bits(c.max) {
				t.Fatalf("max(%v,%v) n=%d got %v want %v", c.a, c.b, n, dst[0], c.max)
			}
		}
	}

	nan64 := math.Float64frombits(0x7ff8000000000001)
	f64cases := []struct{ a, b, min, max float64 }{
		{nan64, 1, nan64, nan64},
		{1, nan64, 1, 1},
		{math.Copysign(0, -1), 0, math.Copysign(0, -1), math.Copysign(0, -1)},
		{0, math.Copysign(0, -1), 0, 0},
		{3, 3, 3, 3},
	}
	for _, c := range f64cases {
		for _, n := range []int{4, 5} {
			a := make([]float64, n)
			b := make([]float64, n)
			a[0], b[0] = c.a, c.b
			for i := 1; i < n; i++ {
				a[i], b[i] = 7, 7
			}
			dst := make([]float64, n)
			MinF64(dst, a, b)
			if math.Float64bits(dst[0]) != math.Float64bits(c.min) {
				t.Fatalf("min(%v,%v) n=%d got %v want %v", c.a, c.b, n, dst[0], c.min)
			}
			MaxF64(dst, a, b)
			if math.Float64bits(dst[0]) != math.Float64bits(c.max) {
				t.Fatalf("max(%v,%v) n=%d got %v want %v", c.a, c.b, n, dst[0], c.max)
			}
		}
	}
}

type integer interface {
	~int8 | ~int16 | ~int32 | ~int64 | ~uint8 | ~uint16 | ~uint32 | ~uint64
}

func testIntBin[T integer](t *testing.T, name string, lanes int, fn func(dst, a, b []T), want func(x, y T) T) {
	r := rand.New(rand.NewSource(4))
	lens := []int{0, 1, lanes - 1, lanes, lanes + 1, 2*lanes + 3}
	for _, n := range lens {
		a := make([]T, n)
		b := make([]T, n)
		for i := 0; i < n; i++ {
			a[i] = T(r.Uint64())
			b[i] = T(r.Uint64())
		}
		dst := make([]T, n)
		fn(dst, a, b)
		for i := range dst {
			if w := want(a[i], b[i]); dst[i] != w {
				t.Fatalf("%s n=%d i=%d got %v want %v", name, n, i, dst[i], w)
			}
		}
	}
}

func TestIntegerOps(t *testing.T) {
	testIntBin(t, "addI8", 32, AddI8, func(x, y int8) int8 { return x + y })
	testIntBin(t, "subI8", 32, SubI8, func(x, y int8) int8 { return x - y })
	testIntBin(t, "minI8", 32, MinI8, func(x, y int8) int8 {
		if y < x {
			return y
		}
		return x
	})
	testIntBin(t, "maxI8", 32, MaxI8, func(x, y int8) int8 {
		if y > x {
			return y
		}
		return x
	})

	testIntBin(t, "addU8", 32, AddU8, func(x, y uint8) uint8 { return x + y })
	testIntBin(t, "subU8", 32, SubU8, func(x, y uint8) uint8 { return x - y })
	testIntBin(t, "minU8", 32, MinU8, func(x, y uint8) uint8 {
		if y < x {
			return y
		}
		return x
	})
	testIntBin(t, "maxU8", 32, MaxU8, func(x, y uint8) uint8 {
		if y > x {
			return y
		}
		return x
	})

	testIntBin(t, "addI16", 16, AddI16, func(x, y int16) int16 { return x + y })
	testIntBin(t, "subI16", 16, SubI16, func(x, y int16) int16 { return x - y })
	testIntBin(t, "mulI16", 16, MulI16, func(x, y int16) int16 { return x * y })
	testIntBin(t, "minI16", 16, MinI16, func(x, y int16) int16 {
		if y < x {
			return y
		}
		return x
	})
	testIntBin(t, "maxI16", 16, MaxI16, func(x, y int16) int16 {
		if y > x {
			return y
		}
		return x
	})

	testIntBin(t, "addU16", 16, AddU16, func(x, y uint16) uint16 { return x + y })
	testIntBin(t, "subU16", 16, SubU16, func(x, y uint16) uint16 { return x - y })
	testIntBin(t, "mulU16", 16, MulU16, func(x, y uint16) uint16 { return x * y })
	testIntBin(t, "minU16", 16, MinU16, func(x, y uint16) uint16 {
		if y < x {
			return y
		}
		return x
	})
	testIntBin(t, "maxU16", 16, MaxU16, func(x, y uint16) uint16 {
		if y > x {
			return y
		}
		return x
	})

	testIntBin(t, "addI32", 8, AddI32, func(x, y int32) int32 { return x + y })
	testIntBin(t, "subI32", 8, SubI32, func(x, y int32) int32 { return x - y })
	testIntBin(t, "mulI32", 8, MulI32, func(x, y int32) int32 { return x * y })
	testIntBin(t, "minI32", 8, MinI32, func(x, y int32) int32 {
		if y < x {
			return y
		}
		return x
	})
	testIntBin(t, "maxI32", 8, MaxI32, func(x, y int32) int32 {
		if y > x {
			return y
		}
		return x
	})

	testIntBin(t, "addU32", 8, AddU32, func(x, y uint32) uint32 { return x + y })
	testIntBin(t, "subU32", 8, SubU32, func(x, y uint32) uint32 { return x - y })
	testIntBin(t, "mulU32", 8, MulU32, func(x, y uint32) uint32 { return x * y })
	testIntBin(t, "minU32", 8, MinU32, func(x, y uint32) uint32 {
		if y < x {
			return y
		}
		return x
	})
	testIntBin(t, "maxU32", 8, MaxU32, func(x, y uint32) uint32 {
		if y > x {
			return y
		}
		return x
	})

	testIntBin(t, "addI64", 4, AddI64, func(x, y int64) int64 { return x + y })
	testIntBin(t, "subI64", 4, SubI64, func(x, y int64) int64 { return x - y })
	testIntBin(t, "addU64", 4, AddU64, func(x, y uint64) uint64 { return x + y })
	testIntBin(t, "subU64", 4, SubU64, func(x, y uint64) uint64 { return x - y })
}

// TestInPlace 验证 dst 与输入重叠（原地更新）的结果。
func TestInPlace(t *testing.T) {
	n := 33
	src := randF32(rand.New(rand.NewSource(5)), n)
	b := randF32(rand.New(rand.NewSource(6)), n)
	want := make([]float32, n)
	for i := range want {
		want[i] = src[i] + b[i]
	}

	a := append([]float32(nil), src...)
	AddF32(a, a, b)
	for i := range a {
		if a[i] != want[i] {
			t.Fatalf("dst==a i=%d got %v want %v", i, a[i], want[i])
		}
	}

	a = append([]float32(nil), src...)
	b2 := append([]float32(nil), b...)
	AddF32(b2, a, b2)
	for i := range b2 {
		if b2[i] != want[i] {
			t.Fatalf("dst==b i=%d got %v want %v", i, b2[i], want[i])
		}
	}
}

// TestReduceOrder 验证整批按 lane 累加 + xsimd 归约树的求和顺序。
func TestReduceOrder(t *testing.T) {
	r := rand.New(rand.NewSource(7))
	for _, n := range []int{0, 1, 7, 8, 9, 16, 17, 31, 32} {
		a := randF32(r, n)
		got := ReduceAddF32(a)
		want := refReduceF32(a)
		if math.Float32bits(got) != math.Float32bits(want) {
			t.Fatalf("reduce f32 n=%d got %v want %v", n, got, want)
		}

		d := randF64(r, n)
		got64 := ReduceAddF64(d)
		want64 := refReduceF64(d)
		if math.Float64bits(got64) != math.Float64bits(want64) {
			t.Fatalf("reduce f64 n=%d got %v want %v", n, got64, want64)
		}
	}
}

func refReduceF32(a []float32) float32 {
	head := len(a) &^ 7
	var acc [8]float32
	for i := 0; i < head; i += 8 {
		for j := range acc {
			acc[j] += a[i+j]
		}
	}
	var sum float32
	if head > 0 {
		sum = ((acc[0] + acc[4]) + (acc[2] + acc[6])) + ((acc[1] + acc[5]) + (acc[3] + acc[7]))
	}
	for i := head; i < len(a); i++ {
		sum += a[i]
	}
	return sum
}

func refReduceF64(a []float64) float64 {
	head := len(a) &^ 3
	var acc [4]float64
	for i := 0; i < head; i += 4 {
		for j := range acc {
			acc[j] += a[i+j]
		}
	}
	var sum float64
	if head > 0 {
		sum = (acc[0] + acc[2]) + (acc[1] + acc[3])
	}
	for i := head; i < len(a); i++ {
		sum += a[i]
	}
	return sum
}

// TestEmpty 确保空切片不触发越界。
func TestEmpty(t *testing.T) {
	AddF32(nil, nil, nil)
	AddF64(nil, nil, nil)
	AddI8(nil, nil, nil)
	SqrtF32(nil, nil)
	ReduceAddF32(nil)
	ReduceAddF64(nil)
}
