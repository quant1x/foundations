// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package simd

import "math"

func erf1F32(x float32) float32 {
	h := bitFloat32(0xba1fc83b)
	h = fma32(x, h, bitFloat32(0x3ba4468d))
	h = fma32(x, h, bitFloat32(0xbcdb61f4))
	h = fma32(x, h, bitFloat32(0x3de70f22))
	h = fma32(x, h, bitFloat32(0xbec0937e))
	h = fma32(x, h, bitFloat32(0x3f906eba))
	return h
}

func erfc2F32(x float32) float32 {
	h := bitFloat32(0xc0283611)
	for _, c := range []uint32{0x40d67e3b, 0xc0cd1a85, 0x4050b063, 0xbfaea865, 0x3e2006f0, 0x3e1175c7, 0x3ec4ca6e, 0x3e243828, 0xbf918a62, 0x3f0a0e8b} {
		h = fma32(x, h, bitFloat32(c))
	}
	return h
}

func erfc3F32(x float32) float32 {
	h := bitFloat32(0x41aa8e55)
	for _, c := range []uint32{0x401b5680, 0xc010d956, 0x3f2cff3b, 0xc016c985, 0xbffc9284, 0xbfa11698, 0xbe036d7e, 0x3f7ffffe} {
		h = fma32(x, h, bitFloat32(c))
	}
	return (1 - x) * h
}

func erf1F64(x float64) float64 {
	n := bitFloat64(0x3f110512d5b20332)
	for _, c := range []uint64{0x3f53b7664358865a, 0x3fa4a59a4f02579c, 0x3fc16500f106c0a5, 0x3ff20dd750429b61} {
		n = math.FMA(x, n, bitFloat64(c))
	}
	d := bitFloat64(0x3f37ea4332348252)
	for _, c := range []uint64{0x3f8166f75999dbd1, 0x3fb64536ca92ea2f, 0x3fdd0a84eb1ca867, 0x3ff0000000000000} {
		d = math.FMA(x, d, bitFloat64(c))
	}
	return n / d
}

func erfc2F64(x float64) float64 {
	n := bitFloat64(0)
	for _, c := range []uint64{0x3f7cf4cfe0aacbb4, 0x3fb2488a6b5cb5e5, 0x3fd53dd7a67c7e9f, 0x3fec1986509e687b, 0x3ff54dfe9b258a60, 0x3feffffffbbb552b} {
		n = math.FMA(x, n, bitFloat64(c))
	}
	d := bitFloat64(0x3f89a996639b0d00)
	for _, c := range []uint64{0x3fc033c113a7deee, 0x3fe307622fcff772, 0x3ff9e677c2777c3c, 0x40053b1052dca8bd, 0x4003adeae79b9708, 0x3ff0000000000000} {
		d = math.FMA(x, d, bitFloat64(c))
	}
	return n / d
}

func erfc3F64(x float64) float64 {
	n := bitFloat64(0)
	for _, c := range []uint64{0x3f971d0907ea7a92, 0x3fc42210f88b9d43, 0x3fe29be1cff90d94, 0x3ff44744306832ae, 0x3ff9fa202deb88e5, 0x3fefff5a9e697ae2} {
		n = math.FMA(x, n, bitFloat64(c))
	}
	d := bitFloat64(0x3fa47bd61bbb3843)
	for _, c := range []uint64{0x3fd1d7ab774bb837, 0x3ff0cfd4cb6cde9f, 0x400315ffdfd5ce91, 0x400afd487397568f, 0x400602f24bf3fdb6, 0x3ff0000000000000} {
		d = math.FMA(x, d, bitFloat64(c))
	}
	return n / d
}

func erfScalarF32(a float32) float32 {
	x := abs32(a)
	xx := x * x
	t1 := x < float32(2.0)/3.0
	r1 := a * erf1F32(xx)
	z := x/(1+x) - 0.4
	r2 := 1 - fma32(expScalarF32(-xx), erfc2F32(z), 0)
	if a < 0 {
		r2 = -r2
	}
	var r float32
	if t1 {
		r = r1
	} else {
		r = r2
	}
	if math.IsInf(float64(a), 0) {
		r = signf32(a)
	}
	return r
}

func erfcScalarF32(a float32) float32 {
	x := abs32(a)
	xx := x * x
	negA := a < 0
	t1 := 3*x < 2
	z := x / (1 + x)
	r1 := erfc3F32(z)
	r2 := expScalarF32(-xx) * erfc2F32(z-0.4)
	var r float32
	if t1 {
		r = r1
	} else {
		r = r2
	}
	if x == float32(math.Inf(1)) {
		r = 0
	}
	if negA {
		return 2 - r
	}
	return r
}

func signf32(x float32) float32 {
	if x > 0 {
		return 1
	}
	if x < 0 {
		return -1
	}
	return x
}

func signf64(x float64) float64 {
	if x > 0 {
		return 1
	}
	if x < 0 {
		return -1
	}
	return x
}

func erfScalarF64(a float64) float64 {
	x := math.Abs(a)
	xx := x * x
	t1 := x < 0.65
	t2 := x < 2.2
	r1 := a * erf1F64(xx)
	ex := expScalarF64(-xx)
	z2 := 1 - math.FMA(ex, erfc2F64(x), 0)
	r2 := z2
	if a < 0 {
		r2 = -z2
	}
	z3 := 1 - math.FMA(ex, erfc3F64(x), 0)
	r3 := z3
	if a < 0 {
		r3 = -z3
	}
	var r float64
	switch {
	case t1:
		r = r1
	case t2:
		r = r2
	default:
		r = r3
	}
	if math.IsInf(a, 0) {
		r = signf64(a)
	}
	return r
}

func erfcScalarF64(a float64) float64 {
	x := math.Abs(a)
	xx := x * x
	negA := a < 0
	t1 := x < 0.65
	t2 := x < 2.2
	r1 := 1 - math.FMA(x, erf1F64(xx), 0)
	ex := expScalarF64(-xx)
	z2 := ex * erfc2F64(x)
	z3 := ex * erfc3F64(x)
	var r float64
	switch {
	case t1:
		r = r1
	case t2:
		r = z2
	default:
		r = z3
	}
	if x == math.Inf(1) {
		r = 0
	}
	if negA {
		return 2 - r
	}
	return r
}

// ErfF32 / ErfcF32 / ErfF64 / ErfcF64 逐 lane 计算误差函数。
func ErfF32(dst, a []float32) {
	n := minLen(dst, a)
	for i := 0; i < n; i++ {
		dst[i] = erfScalarF32(a[i])
	}
}

func ErfcF32(dst, a []float32) {
	n := minLen(dst, a)
	for i := 0; i < n; i++ {
		dst[i] = erfcScalarF32(a[i])
	}
}

func ErfF64(dst, a []float64) {
	n := minLen(dst, a)
	for i := 0; i < n; i++ {
		dst[i] = erfScalarF64(a[i])
	}
}

func ErfcF64(dst, a []float64) {
	n := minLen(dst, a)
	for i := 0; i < n; i++ {
		dst[i] = erfcScalarF64(a[i])
	}
}
