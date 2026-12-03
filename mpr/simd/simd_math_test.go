// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package simd

import (
	"bufio"
	"fmt"
	"math"
	"os"
	"strings"
	"testing"
)

type mathGolden struct {
	f32in, f32out []float32
	f64in, f64out []float64
}

// loadMathGolden 读 testdata/simd_go_math.txt（由 simd_xsimd_ref 生成，每行
// `<op> <type> 1 <in-hex> <out-hex>`），按运算名分组；六字段的二元行（hypot / pow）
// 不属一元组，直接跳过，由 loadPair 读。
func loadMathGolden(t *testing.T) map[string]*mathGolden {
	t.Helper()
	f, err := os.Open("testdata/simd_go_math.txt")
	if err != nil {
		t.Fatalf("打开参考值失败: %v", err)
	}
	defer f.Close()

	out := map[string]*mathGolden{}
	sc := bufio.NewScanner(f)
	for sc.Scan() {
		fields := strings.Fields(sc.Text())
		if len(fields) != 5 {
			continue
		}
		op, typ, inHex, outHex := fields[0], fields[1], fields[3], fields[4]
		g := out[op]
		if g == nil {
			g = &mathGolden{}
			out[op] = g
		}
		switch typ {
		case "f32":
			var in, res uint32
			fmt.Sscanf(inHex, "%x", &in)
			fmt.Sscanf(outHex, "%x", &res)
			g.f32in = append(g.f32in, math.Float32frombits(in))
			g.f32out = append(g.f32out, math.Float32frombits(res))
		case "f64":
			var in, res uint64
			fmt.Sscanf(inHex, "%x", &in)
			fmt.Sscanf(outHex, "%x", &res)
			g.f64in = append(g.f64in, math.Float64frombits(in))
			g.f64out = append(g.f64out, math.Float64frombits(res))
		}
	}
	if err := sc.Err(); err != nil {
		t.Fatalf("读参考值失败: %v", err)
	}
	return out
}

func sameF32(x, y float32) bool {
	if math.IsNaN(float64(x)) || math.IsNaN(float64(y)) {
		return math.IsNaN(float64(x)) && math.IsNaN(float64(y))
	}
	return math.Float32bits(x) == math.Float32bits(y)
}

func sameF64(x, y float64) bool {
	if math.IsNaN(x) || math.IsNaN(y) {
		return math.IsNaN(x) && math.IsNaN(y)
	}
	return math.Float64bits(x) == math.Float64bits(y)
}

func checkF32(t *testing.T, name string, fn func(dst, a []float32), in, want []float32) {
	t.Helper()
	for _, n := range []int{len(in), len(in) - 1} {
		got := make([]float32, n)
		fn(got, in[:n])
		for i := range got {
			if !sameF32(got[i], want[i]) {
				t.Fatalf("%s n=%d i=%d in=%08x got=%08x want=%08x",
					name, n, i, math.Float32bits(in[i]), math.Float32bits(got[i]), math.Float32bits(want[i]))
			}
		}
	}
}

func checkF64(t *testing.T, name string, fn func(dst, a []float64), in, want []float64) {
	t.Helper()
	for _, n := range []int{len(in), len(in) - 1} {
		got := make([]float64, n)
		fn(got, in[:n])
		for i := range got {
			if !sameF64(got[i], want[i]) {
				t.Fatalf("%s n=%d i=%d in=%016x got=%016x want=%016x",
					name, n, i, math.Float64bits(in[i]), math.Float64bits(got[i]), math.Float64bits(want[i]))
			}
		}
	}
}

func TestMathGolden(t *testing.T) {
	g := loadMathGolden(t)
	if len(g["exp"].f32in) == 0 || len(g["log"].f32in) == 0 {
		t.Fatal("参考值缺少 exp / log")
	}
	checkF32(t, "expF32", ExpF32, g["exp"].f32in, g["exp"].f32out)
	checkF64(t, "expF64", ExpF64, g["exp"].f64in, g["exp"].f64out)
	checkF32(t, "logF32", LogF32, g["log"].f32in, g["log"].f32out)
	checkF64(t, "logF64", LogF64, g["log"].f64in, g["log"].f64out)
	checkF32(t, "exp2F32", Exp2F32, g["exp2"].f32in, g["exp2"].f32out)
	checkF64(t, "exp2F64", Exp2F64, g["exp2"].f64in, g["exp2"].f64out)
	checkF32(t, "log2F32", Log2F32, g["log2"].f32in, g["log2"].f32out)
	checkF64(t, "log2F64", Log2F64, g["log2"].f64in, g["log2"].f64out)
	checkF32(t, "log10F32", Log10F32, g["log10"].f32in, g["log10"].f32out)
	checkF64(t, "log10F64", Log10F64, g["log10"].f64in, g["log10"].f64out)
	checkF32(t, "exp10F32", Exp10F32, g["exp10"].f32in, g["exp10"].f32out)
	checkF64(t, "exp10F64", Exp10F64, g["exp10"].f64in, g["exp10"].f64out)
	checkF32(t, "expm1F32", Expm1F32, g["expm1"].f32in, g["expm1"].f32out)
	checkF64(t, "expm1F64", Expm1F64, g["expm1"].f64in, g["expm1"].f64out)
	checkF32(t, "log1pF32", Log1pF32, g["log1p"].f32in, g["log1p"].f32out)
	checkF64(t, "log1pF64", Log1pF64, g["log1p"].f64in, g["log1p"].f64out)
	checkF32(t, "cbrtF32", CbrtF32, g["cbrt"].f32in, g["cbrt"].f32out)
	checkF64(t, "cbrtF64", CbrtF64, g["cbrt"].f64in, g["cbrt"].f64out)
	checkF32(t, "roundF32", RoundF32, g["round"].f32in, g["round"].f32out)
	checkF64(t, "roundF64", RoundF64, g["round"].f64in, g["round"].f64out)
	checkF32(t, "floorF32", FloorF32, g["floor"].f32in, g["floor"].f32out)
	checkF32(t, "ceilF32", CeilF32, g["ceil"].f32in, g["ceil"].f32out)
	checkF32(t, "truncF32", TruncF32, g["trunc"].f32in, g["trunc"].f32out)
	checkF32(t, "nearbyintF32", NearbyintF32, g["nearbyint"].f32in, g["nearbyint"].f32out)
	checkF64(t, "floorF64", FloorF64, g["floor"].f64in, g["floor"].f64out)
	checkF64(t, "ceilF64", CeilF64, g["ceil"].f64in, g["ceil"].f64out)
	checkF64(t, "truncF64", TruncF64, g["trunc"].f64in, g["trunc"].f64out)
	checkF64(t, "nearbyintF64", NearbyintF64, g["nearbyint"].f64in, g["nearbyint"].f64out)
}

// loadPair 读 `<op> <type> 1 <a> <b> <r>` 行，用于 hypot / pow 这类二元运算。
func loadPair(t *testing.T, op string) (a32, b32, r32 []float32, a64, b64, r64 []float64) {
	t.Helper()
	f, err := os.Open("testdata/simd_go_math.txt")
	if err != nil {
		t.Fatalf("打开参考值失败: %v", err)
	}
	defer f.Close()
	sc := bufio.NewScanner(f)
	for sc.Scan() {
		var got, typ, count, xh, yh, rh string
		if _, err := fmt.Sscanf(sc.Text(), "%s %s %s %s %s %s", &got, &typ, &count, &xh, &yh, &rh); err != nil {
			continue
		}
		if got != op {
			continue
		}
		switch typ {
		case "f32":
			var x, y, r uint32
			fmt.Sscanf(xh, "%x", &x)
			fmt.Sscanf(yh, "%x", &y)
			fmt.Sscanf(rh, "%x", &r)
			a32 = append(a32, math.Float32frombits(x))
			b32 = append(b32, math.Float32frombits(y))
			r32 = append(r32, math.Float32frombits(r))
		case "f64":
			var x, y, r uint64
			fmt.Sscanf(xh, "%x", &x)
			fmt.Sscanf(yh, "%x", &y)
			fmt.Sscanf(rh, "%x", &r)
			a64 = append(a64, math.Float64frombits(x))
			b64 = append(b64, math.Float64frombits(y))
			r64 = append(r64, math.Float64frombits(r))
		}
	}
	if len(a32) == 0 || len(a64) == 0 {
		t.Fatalf("参考值缺少 %s", op)
	}
	return
}

// near1ULP32 判断两个有限 f32 是否相差不超过 1 个 ULP。
func near1ULP32(x, y float32) bool {
	if math.IsNaN(float64(x)) || math.IsNaN(float64(y)) || math.IsInf(float64(x), 0) || math.IsInf(float64(y), 0) {
		return false
	}
	a, b := int64(math.Float32bits(x)), int64(math.Float32bits(y))
	if a < 0 {
		a = -(a & 0x7fffffff)
	}
	if b < 0 {
		b = -(b & 0x7fffffff)
	}
	d := a - b
	return d >= -1 && d <= 1
}

func TestHypotGolden(t *testing.T) {
	a32, b32, want32, a64, b64, want64 := loadPair(t, "hypot")
	for _, n := range []int{len(a32), len(a32) - 1} {
		got := make([]float32, n)
		HypotF32(got, a32[:n], b32[:n])
		// 标量路径用 float64 模拟 f32 fma, 极少数输入会差 1 ulp; 汇编路径只对尾部放宽。
		tailTol := n < len(a32) || !avx2Build
		for i := range got {
			if sameF32(got[i], want32[i]) {
				continue
			}
			if tailTol && near1ULP32(got[i], want32[i]) {
				continue
			}
			t.Fatalf("hypotF32 n=%d i=%d got=%08x want=%08x", n, i, math.Float32bits(got[i]), math.Float32bits(want32[i]))
		}
	}
	for _, n := range []int{len(a64), len(a64) - 1} {
		got := make([]float64, n)
		HypotF64(got, a64[:n], b64[:n])
		for i := range got {
			if !sameF64(got[i], want64[i]) {
				t.Fatalf("hypotF64 n=%d i=%d got=%016x want=%016x", n, i, math.Float64bits(got[i]), math.Float64bits(want64[i]))
			}
		}
	}
}

func TestPowGolden(t *testing.T) {
	a32, b32, want32, a64, b64, want64 := loadPair(t, "pow")
	// AVX2 构建下标量兜底只跑尾部, 这里把整份参考值再逐位走一遍。
	for i := range a32 {
		if got := powScalarF32(a32[i], b32[i]); !sameF32(got, want32[i]) {
			t.Fatalf("powScalarF32 i=%d a=%08x b=%08x got=%08x want=%08x", i,
				math.Float32bits(a32[i]), math.Float32bits(b32[i]),
				math.Float32bits(got), math.Float32bits(want32[i]))
		}
	}
	for i := range a64 {
		if got := powScalarF64(a64[i], b64[i]); !sameF64(got, want64[i]) {
			t.Fatalf("powScalarF64 i=%d a=%016x b=%016x got=%016x want=%016x", i,
				math.Float64bits(a64[i]), math.Float64bits(b64[i]),
				math.Float64bits(got), math.Float64bits(want64[i]))
		}
	}
	for _, n := range []int{len(a32), len(a32) - 1} {
		got := make([]float32, n)
		PowF32(got, a32[:n], b32[:n])
		for i := range got {
			if !sameF32(got[i], want32[i]) {
				t.Fatalf("powF32 n=%d i=%d a=%08x b=%08x got=%08x want=%08x", n, i,
					math.Float32bits(a32[i]), math.Float32bits(b32[i]),
					math.Float32bits(got[i]), math.Float32bits(want32[i]))
			}
		}
	}
	for _, n := range []int{len(a64), len(a64) - 1} {
		got := make([]float64, n)
		PowF64(got, a64[:n], b64[:n])
		for i := range got {
			if !sameF64(got[i], want64[i]) {
				t.Fatalf("powF64 n=%d i=%d a=%016x b=%016x got=%016x want=%016x", n, i,
					math.Float64bits(a64[i]), math.Float64bits(b64[i]),
					math.Float64bits(got[i]), math.Float64bits(want64[i]))
			}
		}
	}
}

func sm64(state *uint64) uint64 {
	*state += 0x9e3779b97f4a7c15
	z := *state
	z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9
	z = (z ^ (z >> 27)) * 0x94d049bb133111eb
	return z ^ (z >> 31)
}

// corpusF32 与参考值生成器同一套语料: 32 个边界值 + SplitMix64 补足到 64。
func corpusF32() []float32 {
	edges := []uint32{
		0x00000000, 0x80000000, 0x00000001, 0x807fffff, 0x00800000, 0x80800000, 0x3f800000, 0xbf800000,
		0x3fc00000, 0xbfc00000, 0x40200000, 0xc0200000, 0x3f000000, 0xbf000000, 0x3eaaaaab, 0xbeaaaaab,
		0x42f60000, 0xc2f60000, 0x477fff00, 0xc77fff00, 0x4b000000, 0x4b800000, 0x4f000000, 0xcf000000,
		0x7f7fffff, 0xff7fffff, 0x7f800000, 0xff800000, 0x7fc00000, 0xffc00001, 0x7fa00001, 0x34000000,
	}
	out := make([]uint32, 64)
	copy(out, edges)
	state := uint64(0x243f6a8885a308d3) ^ (4 * 0x9e37)
	for i := 32; i < 64; i++ {
		out[i] = (uint32(sm64(&state)) & 0x807fffff) | 0x3f000000
	}
	vals := make([]float32, 64)
	for i, b := range out {
		vals[i] = math.Float32frombits(b)
	}
	return vals
}

// wantBatchRows 读 `<op> <type> <lanes> <hex...>` 的输出行。
func wantBatchRows(t *testing.T, op, typ string, lanes int) [][]uint32 {
	t.Helper()
	f, err := os.Open("testdata/simd_xsimd_avx2.txt")
	if err != nil {
		t.Fatalf("打开参考值失败: %v", err)
	}
	defer f.Close()

	var rows [][]uint32
	sc := bufio.NewScanner(f)
	for sc.Scan() {
		fields := strings.Fields(sc.Text())
		if len(fields) < 3 || fields[0] != op || fields[1] != typ {
			continue
		}
		row := make([]uint32, lanes)
		for i := 0; i < lanes; i++ {
			var v uint32
			fmt.Sscanf(fields[3+i], "%x", &v)
			row[i] = v
		}
		rows = append(rows, row)
	}
	return rows
}

func TestTrigBatchF32(t *testing.T) {
	in := corpusF32()
	for _, tc := range []struct {
		op string
		fn func(dst, a []float32)
	}{{"sin", SinF32}, {"cos", CosF32}} {
		want := wantBatchRows(t, tc.op, "f32", 8)
		if len(want) != 8 {
			t.Fatalf("%s: 参考值有 %d 行", tc.op, len(want))
		}
		for b := 0; b < 8; b++ {
			dst := make([]float32, 8)
			tc.fn(dst, in[b*8:b*8+8])
			for k := 0; k < 8; k++ {
				if !sameF32(dst[k], math.Float32frombits(want[b][k])) {
					t.Fatalf("%s b=%d k=%d got=%08x want=%08x", tc.op, b, k,
						math.Float32bits(dst[k]), want[b][k])
				}
			}
		}
	}
}

func TestTrigF32AgainstLibm(t *testing.T) {
	vals := []float32{
		0, float32(math.Copysign(0, -1)), 1, -1,
		float32(math.Pi / 4), float32(math.Pi / 2), float32(-math.Pi / 2),
		float32(20 * math.Pi), float32(-20 * math.Pi), 1e6, -1e6, 1e10, -1e10,
		1e20, -1e20, 3.4028235e38, -3.4028235e38,
		float32(math.Inf(1)), float32(math.Inf(-1)), float32(math.NaN()),
	}
	state := uint64(0x1234_5678_9abc_def0)
	for i := 0; i < 2048; i++ {
		b := uint32(sm64(&state))
		// 覆盖到中等与巨大参数: 指数取 100..200 区间.
		exp := uint32(100 + int(b>>25)%80)
		v := math.Float32frombits((b & 0x807fffff) | (exp << 23))
		vals = append(vals, v, -v)
	}

	dst := make([]float32, len(vals))
	SinF32(dst, vals)
	for i, v := range vals {
		want := float32(math.Sin(float64(v)))
		if math.IsNaN(float64(want)) {
			if !math.IsNaN(float64(dst[i])) {
				t.Fatalf("sin NaN i=%d v=%g got=%g", i, v, dst[i])
			}
			continue
		}
		if math.Abs(float64(dst[i]-want)) > 1e-5*math.Max(1, math.Abs(float64(want))) {
			t.Fatalf("sin i=%d v=%g got=%g want=%g", i, v, dst[i], want)
		}
	}

	CosF32(dst, vals)
	for i, v := range vals {
		want := float32(math.Cos(float64(v)))
		if math.IsNaN(float64(want)) {
			if !math.IsNaN(float64(dst[i])) {
				t.Fatalf("cos NaN i=%d v=%g got=%g", i, v, dst[i])
			}
			continue
		}
		if math.Abs(float64(dst[i]-want)) > 1e-5*math.Max(1, math.Abs(float64(want))) {
			t.Fatalf("cos i=%d v=%g got=%g want=%g", i, v, dst[i], want)
		}
	}
}

func corpusF64() []float64 {
	edges := []uint64{
		0x0000000000000000, 0x8000000000000000, 0x0000000000000001, 0x800fffffffffffff,
		0x0010000000000000, 0x8010000000000000, 0x3ff0000000000000, 0xbff0000000000000,
		0x3ff8000000000000, 0xbff8000000000000, 0x4004000000000000, 0xc004000000000000,
		0x3fe0000000000000, 0xbfe0000000000000, 0x3fd5555555555555, 0xbfd5555555555555,
		0x405ec00000000000, 0xc05ec00000000000, 0x40efffe000000000, 0xc0efffe000000000,
		0x4330000000000000, 0x4340000000000000, 0x41e0000000000000, 0xc1e0000000000000,
		0x7fefffffffffffff, 0xffefffffffffffff, 0x7ff0000000000000, 0xfff0000000000000,
		0x7ff8000000000000, 0xfff8000000000001, 0x7ff4000000000001, 0x3cb0000000000000,
	}
	out := make([]uint64, 64)
	copy(out, edges)
	state := uint64(0x243f6a8885a308d3) ^ (8 * 0x9e37)
	for i := 32; i < 64; i++ {
		out[i] = (sm64(&state) & 0x800fffffffffffff) | 0x3fe0000000000000
	}
	vals := make([]float64, 64)
	for i, b := range out {
		vals[i] = math.Float64frombits(b)
	}
	return vals
}

func TestTrigBatchF64(t *testing.T) {
	in := corpusF64()
	for _, tc := range []struct {
		op string
		fn func(dst, a []float64)
	}{{"sin", SinF64}, {"cos", CosF64}} {
		want := wantBatchRows64(t, tc.op, "f64", 4)
		if len(want) != 16 {
			t.Fatalf("%s: 参考值有 %d 行", tc.op, len(want))
		}
		for b := 0; b < 16; b++ {
			dst := make([]float64, 4)
			tc.fn(dst, in[b*4:b*4+4])
			for k := 0; k < 4; k++ {
				if !sameF64(dst[k], math.Float64frombits(want[b][k])) {
					t.Fatalf("%s b=%d k=%d got=%016x want=%016x", tc.op, b, k,
						math.Float64bits(dst[k]), want[b][k])
				}
			}
		}
	}
}

func wantBatchRows64(t *testing.T, op, typ string, lanes int) [][]uint64 {
	t.Helper()
	f, err := os.Open("testdata/simd_xsimd_avx2.txt")
	if err != nil {
		t.Fatalf("打开参考值失败: %v", err)
	}
	defer f.Close()

	var rows [][]uint64
	sc := bufio.NewScanner(f)
	for sc.Scan() {
		fields := strings.Fields(sc.Text())
		if len(fields) < 3 || fields[0] != op || fields[1] != typ {
			continue
		}
		row := make([]uint64, lanes)
		for i := 0; i < lanes; i++ {
			var v uint64
			fmt.Sscanf(fields[3+i], "%x", &v)
			row[i] = v
		}
		rows = append(rows, row)
	}
	return rows
}

func TestTanSincosBatch(t *testing.T) {
	in32 := corpusF32()
	want := wantBatchRows(t, "tan", "f32", 8)
	for b := 0; b < len(want); b++ {
		dst := make([]float32, 8)
		TanF32(dst, in32[b*8:b*8+8])
		for k := 0; k < 8; k++ {
			if !sameF32(dst[k], math.Float32frombits(want[b][k])) {
				t.Fatalf("tan f32 b=%d k=%d got=%08x want=%08x", b, k, math.Float32bits(dst[k]), want[b][k])
			}
		}
	}

	in64 := corpusF64()
	want64 := wantBatchRows64(t, "tan", "f64", 4)
	for b := 0; b < len(want64); b++ {
		dst := make([]float64, 4)
		TanF64(dst, in64[b*4:b*4+4])
		for k := 0; k < 4; k++ {
			if !sameF64(dst[k], math.Float64frombits(want64[b][k])) {
				t.Fatalf("tan f64 b=%d k=%d got=%016x want=%016x", b, k, math.Float64bits(dst[k]), want64[b][k])
			}
		}
	}

	for _, op := range []string{"sincos_sin", "sincos_cos"} {
		w := wantBatchRows(t, op, "f32", 8)
		for b := 0; b < len(w); b++ {
			ds := make([]float32, 8)
			dc := make([]float32, 8)
			SincosF32(ds, dc, in32[b*8:b*8+8])
			for k := 0; k < 8; k++ {
				got := ds[k]
				if op == "sincos_cos" {
					got = dc[k]
				}
				if !sameF32(got, math.Float32frombits(w[b][k])) {
					t.Fatalf("%s f32 b=%d k=%d got=%08x want=%08x", op, b, k, math.Float32bits(got), w[b][k])
				}
			}
		}

		w64 := wantBatchRows64(t, op, "f64", 4)
		for b := 0; b < len(w64); b++ {
			ds := make([]float64, 4)
			dc := make([]float64, 4)
			SincosF64(ds, dc, in64[b*4:b*4+4])
			for k := 0; k < 4; k++ {
				got := ds[k]
				if op == "sincos_cos" {
					got = dc[k]
				}
				if !sameF64(got, math.Float64frombits(w64[b][k])) {
					t.Fatalf("%s f64 b=%d k=%d got=%016x want=%016x", op, b, k, math.Float64bits(got), w64[b][k])
				}
			}
		}
	}
}

func TestInverseTrigBatch(t *testing.T) {
	in32 := corpusF32()
	for _, tc := range []struct {
		op string
		fn func(dst, a []float32)
	}{{"asin", AsinF32}, {"acos", AcosF32}, {"atan", AtanF32}} {
		want := wantBatchRows(t, tc.op, "f32", 8)
		for b := 0; b < len(want); b++ {
			dst := make([]float32, 8)
			tc.fn(dst, in32[b*8:b*8+8])
			for k := 0; k < 8; k++ {
				if !sameF32(dst[k], math.Float32frombits(want[b][k])) {
					t.Fatalf("%s f32 b=%d k=%d got=%08x want=%08x", tc.op, b, k, math.Float32bits(dst[k]), want[b][k])
				}
			}
		}
	}

	in64 := corpusF64()
	for _, tc := range []struct {
		op string
		fn func(dst, a []float64)
	}{{"asin", AsinF64}, {"acos", AcosF64}, {"atan", AtanF64}} {
		want := wantBatchRows64(t, tc.op, "f64", 4)
		for b := 0; b < len(want); b++ {
			dst := make([]float64, 4)
			tc.fn(dst, in64[b*4:b*4+4])
			for k := 0; k < 4; k++ {
				if !sameF64(dst[k], math.Float64frombits(want[b][k])) {
					t.Fatalf("%s f64 b=%d k=%d got=%016x want=%016x", tc.op, b, k, math.Float64bits(dst[k]), want[b][k])
				}
			}
		}
	}

	want32 := wantBatchRows(t, "atan2", "f32", 8)
	for b := 0; b < len(want32); b++ {
		dst := make([]float32, 8)
		Atan2F32(dst, in32[b*8:b*8+8], in32[((b*5+3)%8)*8:((b*5+3)%8)*8+8])
		for k := 0; k < 8; k++ {
			if !sameF32(dst[k], math.Float32frombits(want32[b][k])) {
				t.Fatalf("atan2 f32 b=%d k=%d got=%08x want=%08x", b, k, math.Float32bits(dst[k]), want32[b][k])
			}
		}
	}

	want64 := wantBatchRows64(t, "atan2", "f64", 4)
	for b := 0; b < len(want64); b++ {
		dst := make([]float64, 4)
		Atan2F64(dst, in64[b*4:b*4+4], in64[((b*5+3)%16)*4:((b*5+3)%16)*4+4])
		for k := 0; k < 4; k++ {
			if !sameF64(dst[k], math.Float64frombits(want64[b][k])) {
				t.Fatalf("atan2 f64 b=%d k=%d got=%016x want=%016x", b, k, math.Float64bits(dst[k]), want64[b][k])
			}
		}
	}
}

func TestHyperbolicBatch(t *testing.T) {
	in32 := corpusF32()
	for _, tc := range []struct {
		op string
		fn func(dst, a []float32)
	}{{"sinh", SinhF32}, {"cosh", CoshF32}, {"tanh", TanhF32}} {
		want := wantBatchRows(t, tc.op, "f32", 8)
		for b := 0; b < len(want); b++ {
			dst := make([]float32, 8)
			tc.fn(dst, in32[b*8:b*8+8])
			for k := 0; k < 8; k++ {
				if !sameF32(dst[k], math.Float32frombits(want[b][k])) {
					t.Fatalf("%s f32 b=%d k=%d got=%08x want=%08x", tc.op, b, k, math.Float32bits(dst[k]), want[b][k])
				}
			}
		}
	}

	in64 := corpusF64()
	for _, tc := range []struct {
		op string
		fn func(dst, a []float64)
	}{{"sinh", SinhF64}, {"cosh", CoshF64}, {"tanh", TanhF64}} {
		want := wantBatchRows64(t, tc.op, "f64", 4)
		for b := 0; b < len(want); b++ {
			dst := make([]float64, 4)
			tc.fn(dst, in64[b*4:b*4+4])
			for k := 0; k < 4; k++ {
				if !sameF64(dst[k], math.Float64frombits(want[b][k])) {
					t.Fatalf("%s f64 b=%d k=%d got=%016x want=%016x", tc.op, b, k, math.Float64bits(dst[k]), want[b][k])
				}
			}
		}
	}
}

func TestInverseHyperbolicBatch(t *testing.T) {
	in32 := corpusF32()
	for _, tc := range []struct {
		op string
		fn func(dst, a []float32)
	}{{"asinh", AsinhF32}, {"acosh", AcoshF32}, {"atanh", AtanhF32}} {
		want := wantBatchRows(t, tc.op, "f32", 8)
		for b := 0; b < len(want); b++ {
			dst := make([]float32, 8)
			tc.fn(dst, in32[b*8:b*8+8])
			for k := 0; k < 8; k++ {
				if !sameF32(dst[k], math.Float32frombits(want[b][k])) {
					t.Fatalf("%s f32 b=%d k=%d got=%08x want=%08x", tc.op, b, k, math.Float32bits(dst[k]), want[b][k])
				}
			}
		}
	}

	in64 := corpusF64()
	for _, tc := range []struct {
		op string
		fn func(dst, a []float64)
	}{{"asinh", AsinhF64}, {"acosh", AcoshF64}, {"atanh", AtanhF64}} {
		want := wantBatchRows64(t, tc.op, "f64", 4)
		for b := 0; b < len(want); b++ {
			dst := make([]float64, 4)
			tc.fn(dst, in64[b*4:b*4+4])
			for k := 0; k < 4; k++ {
				if !sameF64(dst[k], math.Float64frombits(want[b][k])) {
					t.Fatalf("%s f64 b=%d k=%d got=%016x want=%016x", tc.op, b, k, math.Float64bits(dst[k]), want[b][k])
				}
			}
		}
	}
}

func TestErfBatch(t *testing.T) {
	in32 := corpusF32()
	for _, tc := range []struct {
		op string
		fn func(dst, a []float32)
	}{{"erf", ErfF32}, {"erfc", ErfcF32}} {
		want := wantBatchRows(t, tc.op, "f32", 8)
		for b := 0; b < len(want); b++ {
			dst := make([]float32, 8)
			tc.fn(dst, in32[b*8:b*8+8])
			for k := 0; k < 8; k++ {
				if !sameF32(dst[k], math.Float32frombits(want[b][k])) {
					t.Fatalf("%s f32 b=%d k=%d got=%08x want=%08x", tc.op, b, k, math.Float32bits(dst[k]), want[b][k])
				}
			}
		}
	}

	in64 := corpusF64()
	for _, tc := range []struct {
		op string
		fn func(dst, a []float64)
	}{{"erf", ErfF64}, {"erfc", ErfcF64}} {
		want := wantBatchRows64(t, tc.op, "f64", 4)
		for b := 0; b < len(want); b++ {
			dst := make([]float64, 4)
			tc.fn(dst, in64[b*4:b*4+4])
			for k := 0; k < 4; k++ {
				if !sameF64(dst[k], math.Float64frombits(want[b][k])) {
					t.Fatalf("%s f64 b=%d k=%d got=%016x want=%016x", tc.op, b, k, math.Float64bits(dst[k]), want[b][k])
				}
			}
		}
	}
}

func TestGammaBatch(t *testing.T) {
	in32 := corpusF32()
	want := wantBatchRows(t, "lgamma", "f32", 8)
	for b := 0; b < len(want); b++ {
		dst := make([]float32, 8)
		LgammaF32(dst, in32[b*8:b*8+8])
		for k := 0; k < 8; k++ {
			if !sameF32(dst[k], math.Float32frombits(want[b][k])) {
				t.Fatalf("lgamma f32 b=%d k=%d got=%08x want=%08x", b, k, math.Float32bits(dst[k]), want[b][k])
			}
		}
	}

	// 生成器对 f64 的 lgamma 会跳过含 x < -34 的整批.
	in64 := corpusF64()
	want64 := wantBatchRows64(t, "lgamma", "f64", 4)
	w := 0
	for b := 0; b < 16; b++ {
		skip := false
		for k := 0; k < 4; k++ {
			if in64[b*4+k] < -34 {
				skip = true
			}
		}
		if skip {
			continue
		}
		dst := make([]float64, 4)
		LgammaF64(dst, in64[b*4:b*4+4])
		for k := 0; k < 4; k++ {
			if !sameF64(dst[k], math.Float64frombits(want64[w][k])) {
				t.Fatalf("lgamma f64 b=%d k=%d got=%016x want=%016x", b, k, math.Float64bits(dst[k]), want64[w][k])
			}
		}
		w++
	}
	if w != len(want64) {
		t.Fatalf("lgamma f64 行数不匹配: %d vs %d", w, len(want64))
	}

	wantT32 := wantBatchRows(t, "tgamma", "f32", 8)
	w = 0
	for b := 0; b < 8; b++ {
		skip := false
		for k := 0; k < 8; k++ {
			if math.Abs(float64(in32[b*8+k])) > 10000 {
				skip = true
			}
		}
		if skip {
			continue
		}
		dst := make([]float32, 8)
		TgammaF32(dst, in32[b*8:b*8+8])
		for k := 0; k < 8; k++ {
			if !sameF32(dst[k], math.Float32frombits(wantT32[w][k])) {
				t.Fatalf("tgamma f32 b=%d k=%d got=%08x want=%08x", b, k, math.Float32bits(dst[k]), wantT32[w][k])
			}
		}
		w++
	}
	if w != len(wantT32) {
		t.Fatalf("tgamma f32 行数不匹配: %d vs %d", w, len(wantT32))
	}

	wantT64 := wantBatchRows64(t, "tgamma", "f64", 4)
	w = 0
	for b := 0; b < 16; b++ {
		skip := false
		for k := 0; k < 4; k++ {
			if math.Abs(in64[b*4+k]) > 10000 {
				skip = true
			}
		}
		if skip {
			continue
		}
		dst := make([]float64, 4)
		TgammaF64(dst, in64[b*4:b*4+4])
		for k := 0; k < 4; k++ {
			if !sameF64(dst[k], math.Float64frombits(wantT64[w][k])) {
				t.Fatalf("tgamma f64 b=%d k=%d got=%016x want=%016x", b, k, math.Float64bits(dst[k]), wantT64[w][k])
			}
		}
		w++
	}
	if w != len(wantT64) {
		t.Fatalf("tgamma f64 行数不匹配: %d vs %d", w, len(wantT64))
	}
}

func TestGammaAgainstLibm(t *testing.T) {
	var xs64 []float64
	for i := 0; i < 400; i++ {
		// 覆盖 (0, 40) 的小/大参数与 (-40, 0) 的负参数.
		v := -40 + float64(i)*0.2
		if v == 0 {
			continue
		}
		xs64 = append(xs64, v, v+0.05)
	}
	xs64 = append(xs64, 1e-8, 0.5, 1, 2, 10, 100, 170, 0.1, -0.5, -10.5, -33.5, -34.5)

	dst := make([]float64, len(xs64))
	LgammaF64(dst, xs64)
	for i, x := range xs64 {
		want, _ := math.Lgamma(x)
		if math.IsInf(want, 0) || math.IsNaN(want) {
			continue
		}
		if math.Abs(dst[i]-want) > 1e-10*math.Max(1, math.Abs(want)) {
			t.Fatalf("lgamma f64 x=%g got=%g want=%g", x, dst[i], want)
		}
	}

	TgammaF64(dst, xs64)
	for i, x := range xs64 {
		want := math.Gamma(x)
		if math.IsInf(want, 0) || math.IsNaN(want) {
			continue
		}
		if math.Abs(dst[i]-want) > 1e-9*math.Max(1, math.Abs(want)) {
			t.Fatalf("tgamma f64 x=%g got=%g want=%g", x, dst[i], want)
		}
	}
}

func TestTrigF64AgainstLibm(t *testing.T) {
	vals := []float64{
		0, math.Copysign(0, -1), 1, -1, math.Pi / 4, math.Pi / 2, -math.Pi / 2,
		20 * math.Pi, -20 * math.Pi, 1e6, 1e10, 1e20, 1e300, -1e300,
		math.Inf(1), math.Inf(-1), math.NaN(),
	}
	state := uint64(0xdead_beef_cafe_babe)
	for i := 0; i < 1024; i++ {
		b := sm64(&state)
		exp := uint64(100 + int(b>>27)%900)
		v := math.Float64frombits((b & 0x800fffffffffffff) | (exp << 52))
		vals = append(vals, v, -v)
	}

	dst := make([]float64, len(vals))
	SinF64(dst, vals)
	for i, v := range vals {
		want := math.Sin(v)
		if math.IsNaN(want) {
			if !math.IsNaN(dst[i]) {
				t.Fatalf("sin NaN i=%d v=%g got=%g", i, v, dst[i])
			}
			continue
		}
		if math.Abs(dst[i]-want) > 1e-12*math.Max(1, math.Abs(want)) {
			t.Fatalf("sin i=%d v=%g got=%g want=%g", i, v, dst[i], want)
		}
	}

	CosF64(dst, vals)
	for i, v := range vals {
		want := math.Cos(v)
		if math.IsNaN(want) {
			if !math.IsNaN(dst[i]) {
				t.Fatalf("cos NaN i=%d v=%g got=%g", i, v, dst[i])
			}
			continue
		}
		if math.Abs(dst[i]-want) > 1e-12*math.Max(1, math.Abs(want)) {
			t.Fatalf("cos i=%d v=%g got=%g want=%g", i, v, dst[i], want)
		}
	}
}

// loadReduce 读 `<op> <type> 1 <out-hex>` 行，用于 reduce_min / reduce_max 这类
// 只给一个结果的归约参考值。
func loadReduce(t *testing.T, op string) (w32 []float32, w64 []float64) {
	t.Helper()
	f, err := os.Open("testdata/simd_go_math.txt")
	if err != nil {
		t.Fatalf("打开参考值失败: %v", err)
	}
	defer f.Close()
	sc := bufio.NewScanner(f)
	for sc.Scan() {
		fields := strings.Fields(sc.Text())
		if len(fields) != 4 || fields[0] != op {
			continue
		}
		switch fields[1] {
		case "f32":
			var v uint32
			fmt.Sscanf(fields[3], "%x", &v)
			w32 = append(w32, math.Float32frombits(v))
		case "f64":
			var v uint64
			fmt.Sscanf(fields[3], "%x", &v)
			w64 = append(w64, math.Float64frombits(v))
		}
	}
	if err := sc.Err(); err != nil {
		t.Fatalf("读参考值失败: %v", err)
	}
	if len(w32) == 0 || len(w64) == 0 {
		t.Fatalf("参考值缺少 %s", op)
	}
	return
}

// TestReduceMinMaxGolden 逐个整批比对 reduce_min / reduce_max：参考值的第 i 行
// 对应语料里第 i 个 8 lane（f32）/ 4 lane（f64）批次。
func TestReduceMinMaxGolden(t *testing.T) {
	g := loadMathGolden(t)
	corpus32 := g["exp"].f32in
	corpus64 := g["exp"].f64in
	cases := []struct {
		op  string
		f32 func([]float32) float32
		f64 func([]float64) float64
	}{
		{"reduce_min", ReduceMinF32, ReduceMinF64},
		{"reduce_max", ReduceMaxF32, ReduceMaxF64},
	}
	for _, tc := range cases {
		w32, w64 := loadReduce(t, tc.op)
		if len(w32)*8 != len(corpus32) || len(w64)*4 != len(corpus64) {
			t.Fatalf("%s 行数不匹配: f32 %d 行 / %d 个数, f64 %d 行 / %d 个数",
				tc.op, len(w32), len(corpus32), len(w64), len(corpus64))
		}
		for i, want := range w32 {
			got := tc.f32(corpus32[i*8 : i*8+8])
			if !sameF32(got, want) {
				t.Fatalf("%s f32 b=%d got=%08x want=%08x", tc.op, i, math.Float32bits(got), math.Float32bits(want))
			}
		}
		for i, want := range w64 {
			got := tc.f64(corpus64[i*4 : i*4+4])
			if !sameF64(got, want) {
				t.Fatalf("%s f64 b=%d got=%016x want=%016x", tc.op, i, math.Float64bits(got), math.Float64bits(want))
			}
		}
	}
}

// TestReduceMinMaxEdges 覆盖空切片、跨批累加与尾部。
func TestReduceMinMaxEdges(t *testing.T) {
	if got := ReduceMinF32(nil); !math.IsInf(float64(got), 1) {
		t.Fatalf("ReduceMinF32(nil)=%v, 期望 +Inf", got)
	}
	if got := ReduceMaxF32(nil); !math.IsInf(float64(got), -1) {
		t.Fatalf("ReduceMaxF32(nil)=%v, 期望 -Inf", got)
	}
	if got := ReduceMinF64(nil); !math.IsInf(got, 1) {
		t.Fatalf("ReduceMinF64(nil)=%v, 期望 +Inf", got)
	}
	if got := ReduceMaxF64(nil); !math.IsInf(got, -1) {
		t.Fatalf("ReduceMaxF64(nil)=%v, 期望 -Inf", got)
	}

	a32 := []float32{5, 3, 9, 1, 7, 2, 8, 6, 4, 0, 11, 10, 12}
	if got := ReduceMinF32(a32); got != 0 {
		t.Fatalf("ReduceMinF32 跨批 + 尾部 = %v, 期望 0", got)
	}
	if got := ReduceMaxF32(a32); got != 12 {
		t.Fatalf("ReduceMaxF32 跨批 + 尾部 = %v, 期望 12", got)
	}
	a64 := []float64{5, 3, 9, 1, 7, 2, 8, 6, 4, 0, 11, 10, 12}
	if got := ReduceMinF64(a64); got != 0 {
		t.Fatalf("ReduceMinF64 跨批 + 尾部 = %v, 期望 0", got)
	}
	if got := ReduceMaxF64(a64); got != 12 {
		t.Fatalf("ReduceMaxF64 跨批 + 尾部 = %v, 期望 12", got)
	}
}

// TestExpFamilyAgainstLibm 用 libm 抽样核对新增的五个一元运算，逐位精确性由
// TestMathGolden 的参考值保证。
func TestExpFamilyAgainstLibm(t *testing.T) {
	xs := []float64{
		0, math.Copysign(0, -1), 1e-9, 1e-8, 1e-3, 0.1, 0.5, 1, -0.5, -1, 2, -2,
		10, -10, 37.9, -37.9, 100, -300, 300, 308, -308,
		math.Inf(1), math.Inf(-1),
	}
	dst := make([]float64, len(xs))

	Exp10F64(dst, xs)
	for i, x := range xs {
		want := math.Pow(10, x)
		if math.Abs(dst[i]-want) > 1e-12*math.Max(1, math.Abs(want)) {
			t.Fatalf("exp10 x=%g got=%g want=%g", x, dst[i], want)
		}
	}

	Expm1F64(dst, xs)
	for i, x := range xs {
		want := math.Expm1(x)
		if math.Abs(dst[i]-want) > 1e-12*math.Max(1, math.Abs(want)) {
			t.Fatalf("expm1 x=%g got=%g want=%g", x, dst[i], want)
		}
	}

	Log1pF64(dst, xs)
	for i, x := range xs {
		want := math.Log1p(x)
		if math.IsNaN(want) {
			if !math.IsNaN(dst[i]) {
				t.Fatalf("log1p x=%g got=%g, 期望 NaN", x, dst[i])
			}
			continue
		}
		if math.Abs(dst[i]-want) > 1e-12*math.Max(1, math.Abs(want)) {
			t.Fatalf("log1p x=%g got=%g want=%g", x, dst[i], want)
		}
	}

	CbrtF64(dst, xs)
	for i, x := range xs {
		want := math.Cbrt(x)
		// xsimd 的 cbrt 是 fdlibm 式的两步牛顿迭代, 与 libm 可能差 1 ulp.
		if math.Abs(dst[i]-want) > 1e-15*math.Max(1, math.Abs(want)) {
			t.Fatalf("cbrt x=%g got=%g want=%g", x, dst[i], want)
		}
	}

	RoundF64(dst, xs)
	for i, x := range xs {
		want := math.Round(x)
		if !sameF64(dst[i], want) {
			t.Fatalf("round x=%g got=%g want=%g", x, dst[i], want)
		}
	}
}
