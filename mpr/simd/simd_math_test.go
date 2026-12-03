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
