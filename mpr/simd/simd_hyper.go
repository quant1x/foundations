// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package simd

import "math"

var (
	hyperMaxLogf = math.Float32frombits(0x42b0c0a5)
	hyperLn2f    = math.Float32frombits(0x3f317218)
	hyperMaxLogd = math.Float64frombits(0x40862e42fefa39ef)
	hyperLn2d    = math.Float64frombits(0x3fe62e42fefa39ef)
)

func abs64(x float64) float64 { return math.Abs(x) }

func sinhKernelF32(x float32) float32 {
	sq := x * x
	h := bitFloat32(0x39559e2f)
	h = fma32(sq, h, bitFloat32(0x3c087bbe))
	h = fma32(sq, h, bitFloat32(0x3e2aaacc))
	h = fma32(sq, h, 1)
	return h * x
}

func sinhKernelF64(x float64) float64 {
	sq := x * x
	num := bitFloat64(0xbfe9435fe8bb3cd6)
	num = math.FMA(sq, num, bitFloat64(0xc064773a398ff4fe))
	num = math.FMA(sq, num, bitFloat64(0xc0c694b8c71d6182))
	num = math.FMA(sq, num, bitFloat64(0xc115782bdbf6ab05))
	den := sq + bitFloat64(0xc0715b6096e96484)
	den = math.FMA(sq, den, bitFloat64(0x40e1a7ba7ed72245))
	den = math.FMA(sq, den, bitFloat64(0xc1401a20e4f90044))
	return math.FMA(x, (num/den)*sq, x)
}

func tanhKernelF32(x float32) float32 {
	sq := x * x
	h := bitFloat32(0xbbbaf0ea)
	h = fma32(sq, h, bitFloat32(0x3ca9134e))
	h = fma32(sq, h, bitFloat32(0xbd5c1e2d))
	h = fma32(sq, h, bitFloat32(0x3e088393))
	h = fma32(sq, h, bitFloat32(0xbeaaaa99))
	return fma32(h*sq, x, x)
}

func tanhKernelF64(x float64) float64 {
	sq := x * x
	p := bitFloat64(0xbfeedc5baafd6f4b)
	p = math.FMA(sq, p, bitFloat64(0xc058d26a0e26682d))
	p = math.FMA(sq, p, bitFloat64(0xc0993ac030580563))
	q := sq + bitFloat64(0x405c33f28a581b86)
	q = math.FMA(sq, q, bitFloat64(0x40a176fa0e5535fa))
	q = math.FMA(sq, q, bitFloat64(0x40b2ec102442040c))
	return math.FMA((sq*p)/q, x, x)
}

func avg32(x, y float32) float32 { return fma32(x, 0.5, y*0.5) }
func avg64(x, y float64) float64 { return math.FMA(x, 0.5, y*0.5) }

func sinhBlockF32(dst, a []float32) {
	m := len(a)
	x := make([]float32, m)
	lt1 := make([]bool, m)
	any, all := false, true
	for i := range a {
		x[i] = abs32(a[i])
		lt1[i] = x[i] < 1
		if lt1[i] {
			any = true
		} else {
			all = false
		}
	}
	bts := math.Float32bits
	if any {
		k := make([]float32, m)
		for i := range a {
			k[i] = sinhKernelF32(x[i])
		}
		if all {
			for i := range a {
				dst[i] = math.Float32frombits(math.Float32bits(k[i]) ^ (bts(a[i]) & 0x80000000))
			}
			return
		}
		for i := range a {
			sign := bts(a[i]) & 0x80000000
			if lt1[i] {
				dst[i] = math.Float32frombits(math.Float32bits(k[i]) ^ sign)
				continue
			}
			dst[i] = math.Float32frombits(math.Float32bits(sinhLargeF32(x[i])) ^ sign)
		}
		return
	}
	for i := range a {
		dst[i] = math.Float32frombits(math.Float32bits(sinhLargeF32(x[i])) ^ (bts(a[i]) & 0x80000000))
	}
}

func sinhLargeF32(x float32) float32 {
	test1 := x > hyperMaxLogf-hyperLn2f
	fac := float32(1)
	if test1 {
		fac = 0.5
	}
	tmp := expScalarF32(x * fac)
	tmp1 := 0.5 * tmp
	if test1 {
		return tmp1 * tmp
	}
	return tmp1 - 0.5/tmp
}

func sinhBlockF64(dst, a []float64) {
	m := len(a)
	x := make([]float64, m)
	lt1 := make([]bool, m)
	any, all := false, true
	for i := range a {
		x[i] = math.Abs(a[i])
		lt1[i] = x[i] < 1
		if lt1[i] {
			any = true
		} else {
			all = false
		}
	}
	if any {
		k := make([]float64, m)
		for i := range a {
			k[i] = sinhKernelF64(x[i])
		}
		if all {
			for i := range a {
				dst[i] = math.Float64frombits(math.Float64bits(k[i]) ^ (math.Float64bits(a[i]) & 0x8000000000000000))
			}
			return
		}
		for i := range a {
			sign := math.Float64bits(a[i]) & 0x8000000000000000
			v := k[i]
			if !lt1[i] {
				v = sinhLargeF64(x[i])
			}
			dst[i] = math.Float64frombits(math.Float64bits(v) ^ sign)
		}
		return
	}
	for i := range a {
		dst[i] = math.Float64frombits(math.Float64bits(sinhLargeF64(x[i])) ^ (math.Float64bits(a[i]) & 0x8000000000000000))
	}
}

func sinhLargeF64(x float64) float64 {
	test1 := x > hyperMaxLogd-hyperLn2d
	fac := 1.0
	if test1 {
		fac = 0.5
	}
	tmp := expScalarF64(x * fac)
	tmp1 := 0.5 * tmp
	if test1 {
		return tmp1 * tmp
	}
	return tmp1 - 0.5/tmp
}

func coshBlockF32(dst, a []float32) {
	for i := range a {
		x := abs32(a[i])
		tmp := expScalarF32(x * coshFacF32(x))
		if x > hyperMaxLogf-hyperLn2f {
			dst[i] = (0.5 * tmp) * tmp
		} else {
			dst[i] = avg32(tmp, 1/tmp)
		}
	}
}

func coshFacF32(x float32) float32 {
	if x > hyperMaxLogf-hyperLn2f {
		return 0.5
	}
	return 1
}

func coshBlockF64(dst, a []float64) {
	for i := range a {
		x := math.Abs(a[i])
		fac := 1.0
		if x > hyperMaxLogd-hyperLn2d {
			fac = 0.5
		}
		tmp := expScalarF64(x * fac)
		if fac == 0.5 {
			dst[i] = (0.5 * tmp) * tmp
		} else {
			dst[i] = avg64(tmp, 1/tmp)
		}
	}
}

func tanhBlockF32(dst, a []float32) {
	m := len(a)
	x := make([]float32, m)
	small := make([]bool, m)
	any, all := false, true
	for i := range a {
		x[i] = abs32(a[i])
		small[i] = x[i] < 0.625
		if small[i] {
			any = true
		} else {
			all = false
		}
	}
	if any {
		k := make([]float32, m)
		for i := range a {
			k[i] = tanhKernelF32(x[i])
		}
		if all {
			for i := range a {
				dst[i] = math.Float32frombits(math.Float32bits(k[i]) ^ (math.Float32bits(a[i]) & 0x80000000))
			}
			return
		}
		for i := range a {
			sign := math.Float32bits(a[i]) & 0x80000000
			v := k[i]
			if !small[i] {
				v = tanhLargeF32(x[i])
			}
			dst[i] = math.Float32frombits(math.Float32bits(v) ^ sign)
		}
		return
	}
	for i := range a {
		dst[i] = math.Float32frombits(math.Float32bits(tanhLargeF32(x[i])) ^ (math.Float32bits(a[i]) & 0x80000000))
	}
}

func tanhLargeF32(x float32) float32 {
	return fma32(-2, 1/(1+expScalarF32(x+x)), 1)
}

func tanhBlockF64(dst, a []float64) {
	m := len(a)
	x := make([]float64, m)
	small := make([]bool, m)
	any, all := false, true
	for i := range a {
		x[i] = math.Abs(a[i])
		small[i] = x[i] < 0.625
		if small[i] {
			any = true
		} else {
			all = false
		}
	}
	if any {
		k := make([]float64, m)
		for i := range a {
			k[i] = tanhKernelF64(x[i])
		}
		if all {
			for i := range a {
				dst[i] = math.Float64frombits(math.Float64bits(k[i]) ^ (math.Float64bits(a[i]) & 0x8000000000000000))
			}
			return
		}
		for i := range a {
			sign := math.Float64bits(a[i]) & 0x8000000000000000
			v := k[i]
			if !small[i] {
				v = math.FMA(-2, 1/(1+expScalarF64(x[i]+x[i])), 1)
			}
			dst[i] = math.Float64frombits(math.Float64bits(v) ^ sign)
		}
		return
	}
	for i := range a {
		v := math.FMA(-2, 1/(1+expScalarF64(x[i]+x[i])), 1)
		dst[i] = math.Float64frombits(math.Float64bits(v) ^ (math.Float64bits(a[i]) & 0x8000000000000000))
	}
}

// SinhF32 / CoshF32 / TanhF32 逐 lane 计算双曲函数。
func SinhF32(dst, a []float32) {
	n := minLen(dst, a)
	head := n &^ 7
	for i := 0; i < head; i += 8 {
		sinhBlockF32(dst[i:i+8], a[i:i+8])
	}
	for i := head; i < n; i++ {
		sinhBlockF32(dst[i:i+1], a[i:i+1])
	}
}

func CoshF32(dst, a []float32) {
	n := minLen(dst, a)
	for i := 0; i < n; i++ {
		coshBlockF32(dst[i:i+1], a[i:i+1])
	}
}

func TanhF32(dst, a []float32) {
	n := minLen(dst, a)
	head := n &^ 7
	for i := 0; i < head; i += 8 {
		tanhBlockF32(dst[i:i+8], a[i:i+8])
	}
	for i := head; i < n; i++ {
		tanhBlockF32(dst[i:i+1], a[i:i+1])
	}
}

// SinhF64 / CoshF64 / TanhF64 逐 lane 计算双曲函数。
func SinhF64(dst, a []float64) {
	n := minLen(dst, a)
	head := n &^ 3
	for i := 0; i < head; i += 4 {
		sinhBlockF64(dst[i:i+4], a[i:i+4])
	}
	for i := head; i < n; i++ {
		sinhBlockF64(dst[i:i+1], a[i:i+1])
	}
}

func CoshF64(dst, a []float64) {
	n := minLen(dst, a)
	for i := 0; i < n; i++ {
		coshBlockF64(dst[i:i+1], a[i:i+1])
	}
}

func TanhF64(dst, a []float64) {
	n := minLen(dst, a)
	head := n &^ 3
	for i := 0; i < head; i += 4 {
		tanhBlockF64(dst[i:i+4], a[i:i+4])
	}
	for i := head; i < n; i++ {
		tanhBlockF64(dst[i:i+1], a[i:i+1])
	}
}

// log1pScalarF32 / log1pScalarF64 复现 xsimd 的 log1p。
func log1pScalarF32(a float32) float32 {
	uf := a + 1
	isnez := uf != 0
	iu := math.Float32bits(uf) + (0x3f800000 - 0x3f3504f3)
	kk := int32(iu>>23) - 0x7f
	iu = (iu & 0x007fffff) + 0x3f3504f3
	f := math.Float32frombits(iu) - 1
	s := f / (2 + f)
	z := s * s
	w := z * z
	t1 := fma32(w, fma32(w, bitFloat32(0x3e789e26), bitFloat32(0x3eccce13)), 0)
	t2 := fma32(z, fma32(w, bitFloat32(0x3e91e9ee), bitFloat32(0x3f2aaaaa)), 0)
	rr := t2 + t1
	hfsq := hfsqF32(f)
	dk := float32(kk)
	var corr float32
	if kk >= 2 {
		corr = (1 - (uf - a)) / uf
	} else {
		corr = (a - (uf - 1)) / uf
	}
	inner := fma32(s, hfsq+rr, fma32(dk, bitFloat32(0xb95e8083), 0)+corr)
	r := fma32(dk, bitFloat32(0x3f318000), (inner-hfsq)+f)
	var zz float32
	if isnez {
		zz = r
		if a == float32(math.Inf(1)) {
			zz = a
		}
	} else {
		zz = float32(math.Inf(-1))
	}
	if uf < 0 || math.IsNaN(float64(uf)) {
		return bitFloat32(0xffffffff)
	}
	return zz
}

func log1pScalarF64(a float64) float64 {
	uf := a + 1
	isnez := uf != 0
	hu := int64(math.Float64bits(uf)>>32) + (0x3ff00000 - 0x3fe6a09e)
	k := (hu >> 20) - 0x3ff
	var corr float64
	if k >= 2 {
		corr = (1 - (uf - a)) / uf
	} else {
		corr = (a - (uf - 1)) / uf
	}
	hu = (hu & 0x000fffff) + 0x3fe6a09e
	low := math.Float64bits(uf) & 0xffffffff
	f := math.Float64frombits(uint64(hu)<<32|low) - 1
	s := f / (2 + f)
	z := s * s
	w := z * z
	u1 := math.FMA(w, bitFloat64(0x3fc39a09d078c69f), bitFloat64(0x3fcc71c51d8e78af))
	t1 := math.FMA(w, math.FMA(w, u1, 0)+bitFloat64(0x3fd999999997fa04), 0)
	u2 := math.FMA(w, bitFloat64(0x3fc2f112df3e5244), bitFloat64(0x3fc7466496cb03de))
	t2 := math.FMA(z, math.FMA(w, math.FMA(w, u2, 0)+bitFloat64(0x3fd2492494229359), 0)+bitFloat64(0x3fe5555555555593), 0)
	rr := t2 + t1
	hfsq := hfsqF64(f)
	dk := float64(k)
	inner := math.FMA(s, hfsq+rr, dk*bitFloat64(0x3dea39ef35793c76)+corr)
	r := math.FMA(dk, bitFloat64(0x3fe62e42fee00000), (inner-hfsq)+f)
	var zz float64
	if isnez {
		zz = r
		if a == math.Inf(1) {
			zz = a
		}
	} else {
		zz = math.Inf(-1)
	}
	if uf < 0 || math.IsNaN(uf) {
		return bitFloat64(0xffffffffffffffff)
	}
	return zz
}

func hypot1F32(x float32) float32 {
	return float32(math.Sqrt(float64(fma32(1, 1, x*x))))
}

func hypot1F64(x float64) float64 {
	return math.Sqrt(math.FMA(1, 1, x*x))
}

func asinhBlockF32(dst, a []float32) {
	m := len(a)
	x := make([]float32, m)
	lthalf := make([]bool, m)
	any, all := false, true
	for i := range a {
		x[i] = abs32(a[i])
		lthalf[i] = x[i] < 0.5
		if lthalf[i] {
			any = true
		} else {
			all = false
		}
	}
	oneosqrt := bitFloat32(0x453504f3)
	if any {
		z := make([]float32, m)
		for i := range a {
			x2 := x[i] * x[i]
			h := bitFloat32(0x3ca4d6e6)
			h = fma32(x2, h, bitFloat32(0xbd2ee581))
			h = fma32(x2, h, bitFloat32(0x3d9949b1))
			h = fma32(x2, h, bitFloat32(0xbe2aa9ad))
			h = fma32(x2, h, 1)
			z[i] = h * x[i]
		}
		if all {
			for i := range a {
				dst[i] = math.Float32frombits(math.Float32bits(z[i]) ^ (math.Float32bits(a[i]) & 0x80000000))
			}
			return
		}
		for i := range a {
			var r float32
			if lthalf[i] {
				r = z[i]
			} else {
				tmp := x[i]
				if x[i] <= oneosqrt {
					tmp = avg32(x[i], hypot1F32(x[i]))
				}
				r = logScalarF32(tmp) + hyperLn2f
			}
			if math.IsNaN(float64(a[i])) {
				dst[i] = bitFloat32(0xffffffff)
				continue
			}
			dst[i] = math.Float32frombits(math.Float32bits(r) ^ (math.Float32bits(a[i]) & 0x80000000))
		}
		return
	}
	for i := range a {
		tmp := x[i]
		if x[i] <= oneosqrt {
			tmp = avg32(x[i], hypot1F32(x[i]))
		}
		r := logScalarF32(tmp) + hyperLn2f
		if math.IsNaN(float64(a[i])) {
			dst[i] = bitFloat32(0xffffffff)
			continue
		}
		dst[i] = math.Float32frombits(math.Float32bits(r) ^ (math.Float32bits(a[i]) & 0x80000000))
	}
}

func asinhBlockF64(dst, a []float64) {
	for i := range a {
		x := math.Abs(a[i])
		huge := x > bitFloat64(0x4190000000000000)
		var z float64
		if huge {
			z = x - 1
		} else {
			z = x + (x*x)/(1+hypot1F64(x))
		}
		if x == math.Inf(1) {
			z = x
		}
		l1pz := log1pScalarF64(z)
		if huge {
			l1pz += hyperLn2d
		}
		dst[i] = math.Float64frombits(math.Float64bits(l1pz) ^ (math.Float64bits(a[i]) & 0x8000000000000000))
	}
}

func acoshBlockF32(dst, a []float32) {
	oneotwo := bitFloat32(0x4a800000)
	for i := range a {
		x := a[i] - 1
		var z float32
		if x > oneotwo {
			z = a[i]
		} else {
			z = x + float32(math.Sqrt(float64((x+x)+x*x)))
		}
		l1pz := log1pScalarF32(z)
		if x > oneotwo {
			l1pz += hyperLn2f
		}
		dst[i] = l1pz
	}
}

func acoshBlockF64(dst, a []float64) {
	oneotwo := bitFloat64(0x4320000000000000)
	for i := range a {
		x := a[i] - 1
		var z float64
		if x > oneotwo {
			z = a[i]
		} else {
			z = x + math.Sqrt((x+x)+x*x)
		}
		l1pz := log1pScalarF64(z)
		if x > oneotwo {
			l1pz += hyperLn2d
		}
		dst[i] = l1pz
	}
}

func atanhBlockF32(dst, a []float32) {
	for i := range a {
		x := abs32(a[i])
		t := x + x
		z := 1 - x
		small := x < 0.5
		var tmp float32
		if small {
			tmp = x / z
		} else {
			tmp = t / z
		}
		arg := tmp
		if small {
			arg = fma32(t, tmp, t)
		}
		v := 0.5 * log1pScalarF32(arg)
		dst[i] = math.Float32frombits(math.Float32bits(v) ^ (math.Float32bits(a[i]) & 0x80000000))
	}
}

func atanhBlockF64(dst, a []float64) {
	for i := range a {
		x := math.Abs(a[i])
		t := x + x
		z := 1 - x
		small := x < 0.5
		var tmp float64
		if small {
			tmp = x / z
		} else {
			tmp = t / z
		}
		arg := tmp
		if small {
			arg = math.FMA(t, tmp, t)
		}
		v := 0.5 * log1pScalarF64(arg)
		dst[i] = math.Float64frombits(math.Float64bits(v) ^ (math.Float64bits(a[i]) & 0x8000000000000000))
	}
}

// AsinhF32 / AcoshF32 / AtanhF32 逐 lane 计算反双曲函数。
func AsinhF32(dst, a []float32) {
	n := minLen(dst, a)
	head := n &^ 7
	for i := 0; i < head; i += 8 {
		asinhBlockF32(dst[i:i+8], a[i:i+8])
	}
	for i := head; i < n; i++ {
		asinhBlockF32(dst[i:i+1], a[i:i+1])
	}
}

func AcoshF32(dst, a []float32) {
	n := minLen(dst, a)
	for i := 0; i < n; i++ {
		acoshBlockF32(dst[i:i+1], a[i:i+1])
	}
}

func AtanhF32(dst, a []float32) {
	n := minLen(dst, a)
	for i := 0; i < n; i++ {
		atanhBlockF32(dst[i:i+1], a[i:i+1])
	}
}

// AsinhF64 / AcoshF64 / AtanhF64 逐 lane 计算反双曲函数。
func AsinhF64(dst, a []float64) {
	n := minLen(dst, a)
	head := n &^ 3
	for i := 0; i < head; i += 4 {
		asinhBlockF64(dst[i:i+4], a[i:i+4])
	}
	for i := head; i < n; i++ {
		asinhBlockF64(dst[i:i+1], a[i:i+1])
	}
}

func AcoshF64(dst, a []float64) {
	n := minLen(dst, a)
	for i := 0; i < n; i++ {
		acoshBlockF64(dst[i:i+1], a[i:i+1])
	}
}

func AtanhF64(dst, a []float64) {
	n := minLen(dst, a)
	for i := 0; i < n; i++ {
		atanhBlockF64(dst[i:i+1], a[i:i+1])
	}
}
