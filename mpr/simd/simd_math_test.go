// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package simd

import (
	"bufio"
	"fmt"
	"math"
	"os"
	"testing"
)

type mathGolden struct {
	f32in, f32out []float32
	f64in, f64out []float64
}

// loadMathGolden 读 testdata/simd_go_math.txt（由 simd_xsimd_ref 生成，每行
// `<op> <type> 1 <in-hex> <out-hex>`），按运算名分组。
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
		var op, typ, count, inHex, outHex string
		if _, err := fmt.Sscanf(sc.Text(), "%s %s %s %s %s", &op, &typ, &count, &inHex, &outHex); err != nil {
			t.Fatalf("解析 %q 失败: %v", sc.Text(), err)
		}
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
}
