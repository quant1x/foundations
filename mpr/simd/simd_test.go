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
	AbsF32(nil, nil)
	NegF64(nil, nil)
	CmpGtF32(nil, nil, nil)
	CmpGtF64(nil, nil, nil)
	SelectF32(nil, nil, nil, nil)
	SelectF64(nil, nil, nil, nil)
	ToInt32(nil, nil)
	ToFloat32(nil, nil)
	WidenF32(nil, nil)
	NarrowF64(nil, nil)
	ClipF32(nil, nil, nil, nil)
	ClipF64(nil, nil, nil, nil)
	if DotF32(nil, nil) != 0 || DotF64(nil, nil) != 0 {
		t.Fatal("空切片点积应为 0")
	}
	if SumSquaresF32(nil) != 0 || NormF64(nil) != 0 {
		t.Fatal("空切片平方和/范数应为 0")
	}

	// 超越函数、取整、整数一元/二元与整数截断的空切片。
	ExpF32(nil, nil)
	ExpF64(nil, nil)
	Exp2F32(nil, nil)
	Exp2F64(nil, nil)
	LogF32(nil, nil)
	LogF64(nil, nil)
	Log2F32(nil, nil)
	Log2F64(nil, nil)
	Log10F32(nil, nil)
	Log10F64(nil, nil)
	FloorF32(nil, nil)
	CeilF64(nil, nil)
	TruncF32(nil, nil)
	NearbyintF64(nil, nil)
	HypotF32(nil, nil, nil)
	HypotF64(nil, nil, nil)
	PowF32(nil, nil, nil)
	PowF64(nil, nil, nil)
	SwizzleF32(nil, nil, make([]uint32, 8))
	RotateRightF64(nil, nil, 1)
	NegI8(nil, nil)
	NegU64(nil, nil)
	AbsI16(nil, nil)
	AbsI64(nil, nil)
	MinI64(nil, nil, nil)
	MaxU64(nil, nil, nil)
	ClipI32(nil, nil, nil, nil)
	ClipU32(nil, nil, nil, nil)
}

func TestAbsNeg(t *testing.T) {
	f32 := []float32{1.5, -1.5, float32(math.Copysign(0, -1)), 0, math.Float32frombits(0x7fc00001),
		float32(math.Inf(1)), float32(math.Inf(-1)), -3, 7}
	for _, n := range []int{8, 9} {
		a := f32[:n]
		dst := make([]float32, n)
		AbsF32(dst, a)
		for i := range dst {
			want := math.Float32frombits(math.Float32bits(a[i]) &^ (1 << 31))
			if math.Float32bits(dst[i]) != math.Float32bits(want) {
				t.Fatalf("absF32 n=%d i=%d got %08x want %08x", n, i, math.Float32bits(dst[i]), math.Float32bits(want))
			}
		}
		NegF32(dst, a)
		for i := range dst {
			want := math.Float32frombits(math.Float32bits(a[i]) ^ (1 << 31))
			if math.Float32bits(dst[i]) != math.Float32bits(want) {
				t.Fatalf("negF32 n=%d i=%d got %08x want %08x", n, i, math.Float32bits(dst[i]), math.Float32bits(want))
			}
		}
	}

	f64 := []float64{1.5, -1.5, math.Copysign(0, -1), 0, math.Float64frombits(0x7ff8000000000001),
		math.Inf(1), math.Inf(-1)}
	for _, n := range []int{4, 5} {
		a := f64[:n]
		dst := make([]float64, n)
		AbsF64(dst, a)
		for i := range dst {
			want := math.Float64frombits(math.Float64bits(a[i]) &^ (1 << 63))
			if math.Float64bits(dst[i]) != math.Float64bits(want) {
				t.Fatalf("absF64 n=%d i=%d got %016x want %016x", n, i, math.Float64bits(dst[i]), math.Float64bits(want))
			}
		}
		NegF64(dst, a)
		for i := range dst {
			want := math.Float64frombits(math.Float64bits(a[i]) ^ (1 << 63))
			if math.Float64bits(dst[i]) != math.Float64bits(want) {
				t.Fatalf("negF64 n=%d i=%d got %016x want %016x", n, i, math.Float64bits(dst[i]), math.Float64bits(want))
			}
		}
	}
}

func TestCompare(t *testing.T) {
	f32 := []float32{1, 2, 2, -1, float32(math.NaN()), float32(math.Inf(1)), float32(math.Inf(-1)), 0,
		float32(math.Copysign(0, -1))}
	ops := []struct {
		name string
		fn   func(mask []uint32, a, b []float32)
		want func(x, y float32) bool
	}{
		{"eq", CmpEqF32, func(x, y float32) bool { return x == y }},
		{"ne", CmpNeF32, func(x, y float32) bool { return x != y }},
		{"lt", CmpLtF32, func(x, y float32) bool { return x < y }},
		{"le", CmpLeF32, func(x, y float32) bool { return x <= y }},
		{"gt", CmpGtF32, func(x, y float32) bool { return x > y }},
		{"ge", CmpGeF32, func(x, y float32) bool { return x >= y }},
	}
	for _, n := range []int{0, 8, 9, 10, 11} {
		a := make([]float32, n)
		b := make([]float32, n)
		for i := 0; i < n; i++ {
			a[i] = f32[i%len(f32)]
			b[i] = f32[(i+3)%len(f32)]
		}
		for _, op := range ops {
			mask := make([]uint32, n)
			op.fn(mask, a, b)
			for i := range mask {
				want := uint32(0)
				if op.want(a[i], b[i]) {
					want = ^uint32(0)
				}
				if mask[i] != want {
					t.Fatalf("%s n=%d i=%d mask=%08x want %08x", op.name, n, i, mask[i], want)
				}
			}
		}
	}

	d := []float64{1, 2, 2, -1, math.NaN(), math.Inf(1), math.Inf(-1), 0}
	dops := []struct {
		name string
		fn   func(mask []uint64, a, b []float64)
		want func(x, y float64) bool
	}{
		{"eq", CmpEqF64, func(x, y float64) bool { return x == y }},
		{"ne", CmpNeF64, func(x, y float64) bool { return x != y }},
		{"lt", CmpLtF64, func(x, y float64) bool { return x < y }},
		{"le", CmpLeF64, func(x, y float64) bool { return x <= y }},
		{"gt", CmpGtF64, func(x, y float64) bool { return x > y }},
		{"ge", CmpGeF64, func(x, y float64) bool { return x >= y }},
	}
	for _, n := range []int{4, 5, 6, 7} {
		a := make([]float64, n)
		b := make([]float64, n)
		for i := 0; i < n; i++ {
			a[i] = d[i%len(d)]
			b[i] = d[(i+2)%len(d)]
		}
		for _, op := range dops {
			mask := make([]uint64, n)
			op.fn(mask, a, b)
			for i := range mask {
				want := uint64(0)
				if op.want(a[i], b[i]) {
					want = ^uint64(0)
				}
				if mask[i] != want {
					t.Fatalf("%s n=%d i=%d mask=%016x want %016x", op.name, n, i, mask[i], want)
				}
			}
		}
	}
}

func TestSelect(t *testing.T) {
	n := 9
	a := make([]float32, n)
	b := make([]float32, n)
	mask := make([]uint32, n)
	bits := []uint32{0xffffffff, 0, 0x80000000, 0x7fffffff, 1, 0x80000001, 0, 0xffffffff, 0x80000000}
	for i := 0; i < n; i++ {
		a[i] = float32(i + 1)
		b[i] = -float32(i + 1)
		mask[i] = bits[i]
	}
	dst := make([]float32, n)
	SelectF32(dst, a, b, mask)
	for i := range dst {
		want := b[i]
		if mask[i]>>31 != 0 {
			want = a[i]
		}
		if dst[i] != want {
			t.Fatalf("selectF32 i=%d got %v want %v", i, dst[i], want)
		}
	}

	m64 := make([]uint64, 5)
	bits64 := []uint64{^uint64(0), 0, 1 << 63, 0x7fffffffffffffff, (1 << 63) | 3}
	for i := range m64 {
		m64[i] = bits64[i]
	}
	a64 := []float64{1, 2, 3, 4, 5}
	b64 := []float64{-1, -2, -3, -4, -5}
	d64 := make([]float64, 5)
	SelectF64(d64, a64, b64, m64)
	for i := range d64 {
		want := b64[i]
		if m64[i]>>63 != 0 {
			want = a64[i]
		}
		if d64[i] != want {
			t.Fatalf("selectF64 i=%d got %v want %v", i, d64[i], want)
		}
	}
}

func TestConvert(t *testing.T) {
	in := []float32{0, 1.9, -1.9, 2147483520, 2147483648, -2147483648, -2147483904,
		float32(math.Inf(1)), float32(math.Inf(-1)), float32(math.NaN()), 7, -7}
	want := []int32{0, 1, -1, 2147483520, math.MinInt32, math.MinInt32, math.MinInt32,
		math.MinInt32, math.MinInt32, math.MinInt32, 7, -7}
	for _, n := range []int{8, 12} {
		dst := make([]int32, n)
		ToInt32(dst, in[:n])
		for i := range dst {
			if dst[i] != want[i] {
				t.Fatalf("toInt32 n=%d i=%d got %d want %d", n, i, dst[i], want[i])
			}
		}
	}

	i32 := []int32{0, 1, -1, 16777217, 2147483647, -2147483648, 12345, -12345, 3}
	back := make([]float32, len(i32))
	ToFloat32(back, i32)
	for i := range back {
		if back[i] != float32(i32[i]) {
			t.Fatalf("toFloat32 i=%d got %v want %v", i, back[i], float32(i32[i]))
		}
	}
	if back[3] != 16777216 {
		t.Fatalf("toFloat32 16777217 got %v want 16777216", back[3])
	}

	src := []float32{0, 1.5, -2.25, float32(math.Inf(1)), 1e-40, float32(math.NaN()), 3, 4, 5}
	for _, n := range []int{4, 8, 9} {
		w64 := make([]float64, n)
		WidenF32(w64, src[:n])
		for i := range w64 {
			if math.IsNaN(float64(src[i])) {
				if !math.IsNaN(w64[i]) {
					t.Fatalf("widen n=%d i=%d want NaN", n, i)
				}
				continue
			}
			if w64[i] != float64(src[i]) {
				t.Fatalf("widen n=%d i=%d got %v want %v", n, i, w64[i], float64(src[i]))
			}
		}
	}

	dst64 := []float64{0, 1.5, -2.25, 1e40, -1e40, math.NaN(), 1.0 / 3.0, 3, 2.5}
	dst32 := make([]float32, len(dst64))
	NarrowF64(dst32, dst64)
	for i := range dst32 {
		if math.IsNaN(dst64[i]) {
			if !math.IsNaN(float64(dst32[i])) {
				t.Fatalf("narrow i=%d want NaN", i)
			}
			continue
		}
		if dst32[i] != float32(dst64[i]) {
			t.Fatalf("narrow i=%d got %v want %v", i, dst32[i], float32(dst64[i]))
		}
	}
	if !math.IsInf(float64(dst32[3]), 1) || !math.IsInf(float64(dst32[4]), -1) {
		t.Fatalf("narrow overflow got %v %v", dst32[3], dst32[4])
	}
}

func TestSwizzle(t *testing.T) {
	n := 16
	a := make([]float32, n)
	for i := range a {
		a[i] = float32(i)
	}
	dst := make([]float32, n)
	idx := []uint32{7, 6, 5, 4, 3, 2, 1, 0}
	SwizzleF32(dst, a, idx)
	for i := 0; i < n; i++ {
		base := (i / 8) * 8
		want := float32(base + int(idx[i%8]))
		if dst[i] != want {
			t.Fatalf("swizzleF32 i=%d got %v want %v", i, dst[i], want)
		}
	}

	// 索引大于 lane 数时按 8 取模（VPERMPS 只看低 3 位）。
	idx2 := []uint32{9, 10, 11, 12, 13, 14, 15, 8}
	SwizzleF32(dst, a, idx2)
	for i := 0; i < n; i++ {
		base := (i / 8) * 8
		want := float32(base + int(idx2[i%8]&7))
		if dst[i] != want {
			t.Fatalf("swizzleF32 mod i=%d got %v want %v", i, dst[i], want)
		}
	}

	// 尾部不足一块走标量。
	dst9 := make([]float32, 9)
	SwizzleF32(dst9, a, idx)
	for i := 0; i < 9; i++ {
		base := (i / 8) * 8
		if want := float32(base + int(idx[i%8])); dst9[i] != want {
			t.Fatalf("swizzleF32 tail i=%d got %v want %v", i, dst9[i], want)
		}
	}

	a64 := []float64{0, 1, 2, 3, 4, 5, 6, 7}
	d64 := make([]float64, 8)
	i64 := []uint64{3, 2, 1, 0}
	SwizzleF64(d64, a64, i64)
	for i := 0; i < 8; i++ {
		base := (i / 4) * 4
		if want := float64(base + int(i64[i%4])); d64[i] != want {
			t.Fatalf("swizzleF64 i=%d got %v want %v", i, d64[i], want)
		}
	}
}

func TestSwizzleIndexTooShort(t *testing.T) {
	defer func() {
		if recover() == nil {
			t.Fatal("SwizzleF32 应当因索引不足 panic")
		}
	}()
	SwizzleF32(make([]float32, 8), make([]float32, 8), []uint32{0, 1})
}

func TestRotate(t *testing.T) {
	a := make([]float32, 16)
	for i := range a {
		a[i] = float32(i + 1)
	}
	dst := make([]float32, 16)
	RotateLeftF32(dst, a, 1)
	for i := 0; i < 16; i++ {
		base := (i / 8) * 8
		want := float32(base + (i%8+1)%8 + 1)
		if dst[i] != want {
			t.Fatalf("rotl1 i=%d got %v want %v", i, dst[i], want)
		}
	}
	RotateRightF32(dst, a, 1)
	for i := 0; i < 16; i++ {
		base := (i / 8) * 8
		want := float32(base + ((i%8-1)+8)%8 + 1)
		if dst[i] != want {
			t.Fatalf("rotr1 i=%d got %v want %v", i, dst[i], want)
		}
	}
	// m 取模，且支持负数。
	RotateLeftF32(dst, a, 10)
	want2 := make([]float32, 16)
	RotateLeftF32(want2, a, 2)
	for i := range dst {
		if dst[i] != want2[i] {
			t.Fatalf("rotl10 i=%d got %v want %v", i, dst[i], want2[i])
		}
	}
	RotateLeftF32(dst, a, -1)
	RotateRightF32(want2, a, 1)
	for i := range dst {
		if dst[i] != want2[i] {
			t.Fatalf("rotl-1 i=%d got %v want %v", i, dst[i], want2[i])
		}
	}

	a64 := []float64{1, 2, 3, 4, 5, 6, 7, 8}
	d64 := make([]float64, 8)
	RotateLeftF64(d64, a64, 1)
	want64 := []float64{2, 3, 4, 1, 6, 7, 8, 5}
	for i := range d64 {
		if d64[i] != want64[i] {
			t.Fatalf("rotl f64 i=%d got %v want %v", i, d64[i], want64[i])
		}
	}
	RotateRightF64(d64, a64, 1)
	want64 = []float64{4, 1, 2, 3, 8, 5, 6, 7}
	for i := range d64 {
		if d64[i] != want64[i] {
			t.Fatalf("rotr f64 i=%d got %v want %v", i, d64[i], want64[i])
		}
	}
}

func TestClip(t *testing.T) {
	nan := float32(math.NaN())
	a := []float32{-2, -1, -0.5, 0, 0.5, 1, 2, nan, nan, 0.25}
	lo := []float32{-1, -1, -1, -1, -1, -1, -1, -1, nan, -1}
	hi := []float32{1, 1, 1, 1, 1, 1, 1, 1, 1, nan}
	want := []float32{-1, -1, -0.5, 0, 0.5, 1, 1, 1, 1, nan}

	for _, n := range []int{8, 10} {
		dst := make([]float32, n)
		ClipF32(dst, a[:n], lo[:n], hi[:n])
		for i := 0; i < n; i++ {
			got, exp := math.Float32bits(dst[i]), math.Float32bits(want[i])
			if got != exp {
				t.Fatalf("clipF32 n=%d i=%d got %v(%08x) want %v(%08x)", n, i, dst[i], got, want[i], exp)
			}
		}
	}

	a64 := []float64{-2, -0.5, 0, 0.5, 2}
	lo64 := []float64{-1, -1, -1, -1, -1}
	hi64 := []float64{1, 1, 1, 1, 1}
	want64 := []float64{-1, -0.5, 0, 0.5, 1}
	dst64 := make([]float64, 5)
	ClipF64(dst64, a64, lo64, hi64)
	for i := range dst64 {
		if dst64[i] != want64[i] {
			t.Fatalf("clipF64 i=%d got %v want %v", i, dst64[i], want64[i])
		}
	}
}

// refDotF32/refDotF64 独立复现「整批 lane 用 FMA 累加 + xsimd 归约树 + 尾部标量」的顺序。
func refDotF32(a, b []float32) float32 {
	n := len(a)
	if len(b) < n {
		n = len(b)
	}
	head := n &^ 7
	var acc [8]float32
	for i := 0; i < head; i += 8 {
		for j := range acc {
			acc[j] = float32(math.FMA(float64(a[i+j]), float64(b[i+j]), float64(acc[j])))
		}
	}
	var sum float32
	if head > 0 {
		sum = ((acc[0] + acc[4]) + (acc[2] + acc[6])) + ((acc[1] + acc[5]) + (acc[3] + acc[7]))
	}
	for i := head; i < n; i++ {
		sum += a[i] * b[i]
	}
	return sum
}

func refDotF64(a, b []float64) float64 {
	n := len(a)
	if len(b) < n {
		n = len(b)
	}
	head := n &^ 3
	var acc [4]float64
	for i := 0; i < head; i += 4 {
		for j := range acc {
			acc[j] = math.FMA(a[i+j], b[i+j], acc[j])
		}
	}
	var sum float64
	if head > 0 {
		sum = (acc[0] + acc[2]) + (acc[1] + acc[3])
	}
	for i := head; i < n; i++ {
		sum += a[i] * b[i]
	}
	return sum
}

func TestDot(t *testing.T) {
	r := rand.New(rand.NewSource(11))
	for _, n := range []int{0, 1, 3, 7, 8, 9, 16, 17, 33} {
		a, b := randF32(r, n), randF32(r, n)
		got := DotF32(a, b)
		want := refDotF32(a, b)
		if math.Float32bits(got) != math.Float32bits(want) {
			t.Fatalf("dotF32 n=%d got %v want %v", n, got, want)
		}
		if gg, ww := SumSquaresF32(a), refDotF32(a, a); math.Float32bits(gg) != math.Float32bits(ww) {
			t.Fatalf("sumsqF32 n=%d got %v want %v", n, gg, ww)
		}
		if nn, ww := NormF32(a), float32(math.Sqrt(float64(refDotF32(a, a)))); math.Float32bits(nn) != math.Float32bits(ww) {
			t.Fatalf("normF32 n=%d got %v want %v", n, nn, ww)
		}

		da, db := randF64(r, n), randF64(r, n)
		g64 := DotF64(da, db)
		w64 := refDotF64(da, db)
		if math.Float64bits(g64) != math.Float64bits(w64) {
			t.Fatalf("dotF64 n=%d got %v want %v", n, g64, w64)
		}
		if gg, ww := SumSquaresF64(da), refDotF64(da, da); math.Float64bits(gg) != math.Float64bits(ww) {
			t.Fatalf("sumsqF64 n=%d got %v want %v", n, gg, ww)
		}
		if nn, ww := NormF64(da), math.Sqrt(refDotF64(da, da)); math.Float64bits(nn) != math.Float64bits(ww) {
			t.Fatalf("normF64 n=%d got %v want %v", n, nn, ww)
		}
	}

	// 小规模可手算：0*1 + 1*1 + 2*1 + ... 与 3-4-5。
	a := []float32{1, 2, 3, 4}
	b := []float32{1, 1, 1, 1}
	if got := DotF32(a, b); got != 10 {
		t.Fatalf("dot 1..4 got %v want 10", got)
	}
	if got := NormF32([]float32{3, 4}); got != 5 {
		t.Fatalf("norm 3,4 got %v want 5", got)
	}
}

func testIntUnary[T integer](t *testing.T, name string, lanes int, fn func(dst, a []T), want func(x T) T) {
	r := rand.New(rand.NewSource(12))
	for _, n := range []int{0, 1, lanes - 1, lanes, lanes + 1, 2*lanes + 3} {
		a := make([]T, n)
		for i := range a {
			a[i] = T(r.Uint64())
		}
		dst := make([]T, n)
		fn(dst, a)
		for i := range dst {
			if w := want(a[i]); dst[i] != w {
				t.Fatalf("%s n=%d i=%d got %v want %v", name, n, i, dst[i], w)
			}
		}
	}
}

func TestIntegerNegAbs(t *testing.T) {
	testIntUnary(t, "negI8", 32, NegI8, func(x int8) int8 { return -x })
	testIntUnary(t, "negU8", 32, NegU8, func(x uint8) uint8 { return -x })
	testIntUnary(t, "negI16", 16, NegI16, func(x int16) int16 { return -x })
	testIntUnary(t, "negU16", 16, NegU16, func(x uint16) uint16 { return -x })
	testIntUnary(t, "negI32", 8, NegI32, func(x int32) int32 { return -x })
	testIntUnary(t, "negU32", 8, NegU32, func(x uint32) uint32 { return -x })
	testIntUnary(t, "negI64", 4, NegI64, func(x int64) int64 { return -x })
	testIntUnary(t, "negU64", 4, NegU64, func(x uint64) uint64 { return -x })

	abs8 := func(x int8) int8 {
		if x < 0 {
			return -x
		}
		return x
	}
	abs16 := func(x int16) int16 {
		if x < 0 {
			return -x
		}
		return x
	}
	abs32 := func(x int32) int32 {
		if x < 0 {
			return -x
		}
		return x
	}
	testIntUnary(t, "absI8", 32, AbsI8, abs8)
	testIntUnary(t, "absI16", 16, AbsI16, abs16)
	testIntUnary(t, "absI32", 8, AbsI32, abs32)
	testIntUnary(t, "absI64", 4, AbsI64, func(x int64) int64 {
		if x < 0 {
			return -x
		}
		return x
	})
}

func TestMinMaxI64(t *testing.T) {
	r := rand.New(rand.NewSource(13))
	for _, n := range []int{0, 1, 3, 4, 5, 7, 11} {
		a := make([]int64, n)
		b := make([]int64, n)
		for i := 0; i < n; i++ {
			a[i] = int64(r.Uint64())
			b[i] = int64(r.Uint64())
		}
		if n > 2 {
			b[1] = a[1] // 相等时取 a
		}
		dst := make([]int64, n)
		MinI64(dst, a, b)
		for i := range dst {
			w := a[i]
			if b[i] < a[i] {
				w = b[i]
			}
			if dst[i] != w {
				t.Fatalf("minI64 n=%d i=%d got %d want %d", n, i, dst[i], w)
			}
		}
		MaxI64(dst, a, b)
		for i := range dst {
			w := a[i]
			if b[i] > a[i] {
				w = b[i]
			}
			if dst[i] != w {
				t.Fatalf("maxI64 n=%d i=%d got %d want %d", n, i, dst[i], w)
			}
		}
	}
}

func TestMinMaxU64(t *testing.T) {
	r := rand.New(rand.NewSource(14))
	for _, n := range []int{0, 1, 3, 4, 5, 9} {
		a := make([]uint64, n)
		b := make([]uint64, n)
		for i := 0; i < n; i++ {
			a[i] = r.Uint64()
			b[i] = r.Uint64()
		}
		if n > 2 {
			b[2] = a[2]
		}
		dst := make([]uint64, n)
		MinU64(dst, a, b)
		for i := range dst {
			w := a[i]
			if b[i] < a[i] {
				w = b[i]
			}
			if dst[i] != w {
				t.Fatalf("minU64 n=%d i=%d got %d want %d", n, i, dst[i], w)
			}
		}
		MaxU64(dst, a, b)
		for i := range dst {
			w := a[i]
			if b[i] > a[i] {
				w = b[i]
			}
			if dst[i] != w {
				t.Fatalf("maxU64 n=%d i=%d got %d want %d", n, i, dst[i], w)
			}
		}
	}
}

func TestClipInt(t *testing.T) {
	for _, n := range []int{0, 7, 8, 9, 17} {
		a := make([]int32, n)
		lo := make([]int32, n)
		hi := make([]int32, n)
		for i := 0; i < n; i++ {
			a[i] = int32(i*7 - 30)
			lo[i] = -5
			hi[i] = 20
		}
		dst := make([]int32, n)
		ClipI32(dst, a, lo, hi)
		for i := range dst {
			w := a[i]
			if lo[i] > w {
				w = lo[i]
			}
			if w > hi[i] {
				w = hi[i]
			}
			if dst[i] != w {
				t.Fatalf("clipI32 n=%d i=%d got %d want %d", n, i, dst[i], w)
			}
		}

		au := make([]uint32, n)
		lu := make([]uint32, n)
		hu := make([]uint32, n)
		for i := 0; i < n; i++ {
			au[i] = uint32(i * 9)
			lu[i] = 3
			hu[i] = 40
		}
		du := make([]uint32, n)
		ClipU32(du, au, lu, hu)
		for i := range du {
			w := au[i]
			if lu[i] > w {
				w = lu[i]
			}
			if w > hu[i] {
				w = hu[i]
			}
			if du[i] != w {
				t.Fatalf("clipU32 n=%d i=%d got %d want %d", n, i, du[i], w)
			}
		}
	}
}

func refReduceMulF32(a []float32) float32 {
	head := len(a) &^ 7
	var acc [8]float32
	for i := range acc {
		acc[i] = 1
	}
	for i := 0; i < head; i += 8 {
		for j := range acc {
			acc[j] *= a[i+j]
		}
	}
	var p float32 = 1
	if head > 0 {
		p = ((acc[0] * acc[4]) * (acc[2] * acc[6])) * ((acc[1] * acc[5]) * (acc[3] * acc[7]))
	}
	for i := head; i < len(a); i++ {
		p *= a[i]
	}
	return p
}

func refReduceMulF64(a []float64) float64 {
	head := len(a) &^ 3
	var acc [4]float64
	for i := range acc {
		acc[i] = 1
	}
	for i := 0; i < head; i += 4 {
		for j := range acc {
			acc[j] *= a[i+j]
		}
	}
	p := 1.0
	if head > 0 {
		p = (acc[0] * acc[2]) * (acc[1] * acc[3])
	}
	for i := head; i < len(a); i++ {
		p *= a[i]
	}
	return p
}

func TestReduceMul(t *testing.T) {
	r := rand.New(rand.NewSource(15))
	for _, n := range []int{0, 1, 7, 8, 9, 16, 17, 31, 32} {
		a := randF32(r, n)
		for i := range a {
			a[i] = a[i]/10 + 1.5
		}
		got := ReduceMulF32(a)
		want := refReduceMulF32(a)
		if math.Float32bits(got) != math.Float32bits(want) {
			t.Fatalf("reduceMul f32 n=%d got %v want %v", n, got, want)
		}

		d := randF64(r, n)
		for i := range d {
			d[i] = d[i]/10 + 1.5
		}
		g64 := ReduceMulF64(d)
		w64 := refReduceMulF64(d)
		if math.Float64bits(g64) != math.Float64bits(w64) {
			t.Fatalf("reduceMul f64 n=%d got %v want %v", n, g64, w64)
		}
	}
	if ReduceMulF32(nil) != 1 || ReduceMulF64(nil) != 1 {
		t.Fatal("空切片乘积应为 1")
	}
}
