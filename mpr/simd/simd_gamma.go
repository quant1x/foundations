// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package simd

import "math"

func sinPiF32(a float32) float32 {
	xi := float32(math.RoundToEven(float64(a * 2)))
	xr := (a - xi*0.5) * math.Float32frombits(0x40490fdb)
	n := quadrantF32(xi)
	tmp := float32(0)
	if n >= 2 {
		tmp = 1
	}
	swap := fma32(-2, tmp, n)
	var sign uint32
	if tmp != 0 {
		sign = 0x80000000
	}
	sign ^= math.Float32bits(a) & 0x80000000
	z := xr * xr
	se := sinEvalF32(z, xr)
	ce := cosEvalF32(z)
	z1 := se
	if swap != 0 {
		z1 = ce
	}
	return math.Float32frombits(math.Float32bits(z1) ^ sign)
}

func sinPiF64(a float64) float64 {
	xi := math.RoundToEven(a * 2)
	xr := (a - xi*0.5) * math.Float64frombits(0x400921fb54442d18)
	n := quadrantF64(xi)
	tmp := 0.0
	if n >= 2 {
		tmp = 1
	}
	swap := math.FMA(-2, tmp, n)
	var sign uint64
	if tmp != 0 {
		sign = 0x8000000000000000
	}
	sign ^= math.Float64bits(a) & 0x8000000000000000
	z := xr * xr
	se := sinEvalF64(z, xr)
	ce := cosEvalF64(z)
	z1 := se
	if swap != 0 {
		z1 = ce
	}
	return math.Float64frombits(math.Float64bits(z1) ^ sign)
}

func isFlintF32(x float32) bool {
	return !math.IsNaN(float64(x)) && !math.IsInf(float64(x), 0) && x == float32(math.Trunc(float64(x)))
}

func isFlintF64(x float64) bool {
	return !math.IsNaN(x) && !math.IsInf(x, 0) && x == math.Trunc(x)
}

func gammalnBF32(x float32) float32 {
	h := bitFloat32(0x3a1ebb94)
	for _, c := range []uint32{0xbaabeab1, 0x3b3ba883, 0xbbf164fd, 0x3ca89ed8, 0xbd89f07e, 0x3ea51a64, 0x3ed87730} {
		h = fma32(x, h, bitFloat32(c))
	}
	return h
}

func gammalnCF32(x float32) float32 {
	h := bitFloat32(0x3e0c3c4f)
	for _, c := range []uint32{0xbe22d329, 0x3e2d4dab, 0xbe53c04f, 0x3e8a898b, 0xbecd27a8, 0x3f528d34, 0xbf13c468} {
		h = fma32(x, h, bitFloat32(c))
	}
	return h
}

func gammaln2F32(x float32) float32 {
	h := bitFloat32(0x3a31fd69)
	for _, c := range []uint32{0xbb358701, 0x3daaaa94} {
		h = fma32(x, h, bitFloat32(c))
	}
	return h
}

func gammaln1F64(x float64) float64 {
	n := bitFloat64(0xc09589018ff36761)
	for _, c := range []uint64{0xc0e2f234355bb93e, 0xc1143d73f89089e5, 0xc131bc82f994db51, 0xc13a45890219f20b, 0xc12a0c675418055e} {
		n = math.FMA(x, n, bitFloat64(c))
	}
	d := bitFloat64(0x3ff0000000000000)
	for _, c := range []uint64{0xc075fd0d1cf312b2, 0xc0d0aa0d7b89d757, 0xc10aeb84b9744c9b, 0xc131628671950043, 0xc1435255892ff34c, 0xc13ece4b6a11e14a} {
		d = math.FMA(x, d, bitFloat64(c))
	}
	return n / d
}

func gammalnAF64(x float64) float64 {
	h := bitFloat64(0x3f4a985027336661)
	for _, c := range []uint64{0xbf437fbdb580e943, 0x3f4a019f20dc5ebb, 0xbf66c16c16b0a5a1, 0x3fb555555555554b} {
		h = math.FMA(x, h, bitFloat64(c))
	}
	return h
}

func lgammaNegativeF32(q, w float32) float32 {
	p := float32(math.Floor(float64(q)))
	z := q - p
	if z < 0.5 {
		z -= 1
	}
	z = q * sinPiF32(z)
	invpi := bitFloat32(0x3ea2f983)
	return -logScalarF32(invpi*abs32(z)) - w
}

func lgammaOtherF32(x float32) float32 {
	xlt650 := x < 6.5
	r0x, r0z := x, x
	r0s := float32(1)
	p := bitFloat32(0xffffffff)
	z := float32(1)
	tx := float32(0)
	if xlt650 {
		tx = x
	}
	nx := float32(0)
	xge150 := x >= 1.5
	txgt250 := tx > 2.5
	for xge150 && txgt250 {
		nx -= 1
		tx = x + nx
		z *= tx
		txgt250 = tx > 2.5
	}
	if xge150 {
		r0x = (x + nx) - 2
		r0z = z
		r0s = 1
	}

	xge125 := x >= 1.25
	if xge125 && !xge150 {
		r0x = x - 1
		r0z = z * x
		r0s = -1
	}

	xge075 := x >= 0.75
	kernelC := xge075 && !xge125
	if kernelC {
		r0x = x - 1
		r0z = 1
		r0s = -1
		p = gammalnCF32(r0x)
	}

	txlt150 := tx < 1.5 && !xge075
	orig := txlt150
	for txlt150 {
		z *= tx
		nx += 1
		tx = x + nx
		txlt150 = tx < 1.5 && !xge075
	}
	if orig {
		r0x = (r0x + nx) - 2
		r0z = z
		r0s = -1
	}
	if !kernelC {
		p = gammalnBF32(r0x)
	}

	zz := x
	if xlt650 {
		zz = abs32(r0z)
	}
	m := logScalarF32(zz)
	rr1 := fma32(r0x, p, r0s*m)
	rr2 := fma32(x-0.5, m, bitFloat32(0x3f6b3f8e)-x)
	rr2 += gammaln2F32(1/(x*x)) / x
	if xlt650 {
		return rr1
	}
	return rr2
}

func lgammaScalarF32(a float32) float32 {
	nanv := bitFloat32(0xffffffff)
	infv := float32(math.Inf(1))
	infResult := a <= 0 && isFlintF32(a)
	x := a
	if infResult {
		x = nanv
	}
	q := abs32(x)
	infResult = x == infv || infResult
	ltza := a < 0
	r1 := lgammaOtherF32(q)
	r := infv
	if !infResult {
		r = lgammaNegativeF32(q, r1)
	}
	var r2 float32
	if ltza {
		r2 = r
	} else {
		r2 = r1
	}
	if a == float32(math.Inf(-1)) {
		return nanv
	}
	if infResult {
		return infv
	}
	return r2
}

func lgammaOtherF64(xx float64) float64 {
	small := xx < 13
	z := 1.0
	p := 0.0
	u := 0.0
	if small {
		u = xx
	}
	t1 := u >= 3
	for t1 {
		p -= 1
		u = xx + p
		z *= u
		t1 = u >= 3
	}
	t2 := u < 2
	for t2 {
		z /= u
		p += 1
		u = xx + p
		t2 = u < 2
	}
	z = math.Abs(z)
	x := xx + (p - 2)
	// 这里 x*gl1 必须单独舍入: GOAMD64=v3 下编译器会把 a*b+c 融合成 FMA, 与 xsimd 的两步结果差 1 ulp.
	r1 := math.FMA(x, gammaln1F64(x), 0) + logScalarF64(z)
	r2 := math.FMA(xx-0.5, logScalarF64(xx), bitFloat64(0x3fed67f1c864beb5)-xx)
	pp := 1 / (xx * xx)
	r2 += gammalnAF64(pp) / xx
	if small {
		return r1
	}
	return r2
}

func lgammaLargeNegativeF64(q float64) float64 {
	w := lgammaScalarF64(q)
	p := math.Floor(q)
	z := q - p
	if z < 0.5 {
		z -= 1
	}
	z = math.Abs(q * sinPiF64(z))
	logpi := bitFloat64(0x3ff250d048e7a1bd)
	return (logpi - logScalarF64(z)) - w
}

func lgammaScalarF64(a float64) float64 {
	nanv := bitFloat64(0xffffffffffffffff)
	infv := math.Inf(1)
	infResult := a <= 0 && isFlintF64(a)
	x0 := a
	if infResult {
		x0 = nanv
	}
	q := math.Abs(x0)
	infResult = q == infv
	big := a < -34
	r := nanv
	if big {
		r = lgammaLargeNegativeF64(q)
	}
	xx := a
	if big {
		xx = 1
	}
	r1 := lgammaOtherF64(xx)
	r2 := r1
	if big {
		r2 = r
	}
	if a == math.Inf(-1) {
		return nanv
	}
	if infResult {
		return infv
	}
	return r2
}

func stirlingKernelF32(x float32) float32 {
	h := bitFloat32(0xb970b359)
	for _, c := range []uint32{0xbb2fb930, 0x3b638e39, 0x3daaaaab} {
		h = fma32(x, h, bitFloat32(c))
	}
	return h
}

func stirlingKernelF64(x float64) float64 {
	h := bitFloat64(0x3f49cc72592d7293)
	for _, c := range []uint64{0xbf2e166b27e61d7c, 0xbf65f72607d44fd7, 0x3f6c71c71b98c5fd, 0x3fb5555555555986} {
		h = math.FMA(x, h, bitFloat64(c))
	}
	return h
}

func tgammaKernelF32(x float32) float32 {
	h := bitFloat32(0x3ad28b22)
	for _, c := range []uint32{0x3ba90c99, 0x3b91db14, 0x3d93ae7c, 0x3da82a34, 0x3ed2d411, 0x3ed87799, 0x3f800000} {
		h = fma32(x, h, bitFloat32(c))
	}
	return h
}

func tgammaKernelF64(x float64) float64 {
	n := bitFloat64(0x3f24fcb839982153)
	for _, c := range []uint64{0x3f5384e3e686bfab, 0x3f8557cde9db14b0, 0x3fa863d918c423d3, 0x3fca8da9dcae7d31, 0x3fdfa1373993e312, 0x3ff0000000000000} {
		n = math.FMA(x, n, bitFloat64(c))
	}
	d := bitFloat64(0xbef8487a8400d3af)
	for _, c := range []uint64{0x3f41ae8a29152573, 0xbf7240e4e750b44a, 0x3f8831ed5b1bb117, 0x3fa25779e33fde67, 0xbfce071a9d4287c2, 0x3fb24944c9cd3c51, 0x3ff0000000000000} {
		d = math.FMA(x, d, bitFloat64(c))
	}
	return n / d
}

func stirlingF32(a float32) float32 {
	split := bitFloat32(0x41d628f6)
	large := bitFloat32(0x420c28f3)
	x := a
	if a < 0 {
		x = bitFloat32(0xffffffff)
	}
	w := 1 / x
	w = fma32(w, stirlingKernelF32(w), 1)
	y := expScalarF32(-x)
	small := x < split
	z := x - 0.5
	if !small {
		z = 0.5 * z
	}
	v := expScalarF32(z * logScalarF32(abs32(x)))
	y *= v
	if !small {
		y *= v
	}
	y *= bitFloat32(0x40206c99) * w
	if math.IsInf(float64(x), 0) {
		y = x
	}
	if x > large {
		return float32(math.Inf(1))
	}
	return y
}

func stirlingF64(a float64) float64 {
	split := bitFloat64(0x4061e083ba3443d4)
	large := bitFloat64(0x4065800000000000)
	x := a
	if a < 0 {
		x = bitFloat64(0xffffffffffffffff)
	}
	w := 1 / x
	w = math.FMA(w, stirlingKernelF64(w), 1)
	y := expScalarF64(-x)
	small := x < split
	z := x - 0.5
	if !small {
		z = 0.5 * z
	}
	v := expScalarF64(z * logScalarF64(math.Abs(x)))
	y *= v
	if !small {
		y *= v
	}
	y *= bitFloat64(0x40040d931ff62704) * w
	if math.IsInf(x, 0) {
		y = x
	}
	if x > large {
		return math.Inf(1)
	}
	return y
}

func tgammaLargeNegativeF32(a float32) float32 {
	st := stirlingF32(a)
	p := float32(math.Floor(float64(a)))
	sgn := float32(1)
	if isFlintF32(p * 0.5) {
		sgn = -1
	}
	z := a - p
	if z < 0.5 {
		z -= 1
	}
	z = abs32(a * sinPiF32(z))
	return (sgn * math.Float32frombits(0x40490fdb)) / (z * st)
}

func tgammaLargeNegativeF64(a float64) float64 {
	st := stirlingF64(a)
	p := math.Floor(a)
	sgn := 1.0
	if isFlintF64(p * 0.5) {
		sgn = -1
	}
	z := a - p
	if z < 0.5 {
		z -= 1
	}
	z = math.Abs(a * sinPiF64(z))
	return (sgn * math.Float64frombits(0x400921fb54442d18)) / (z * st)
}

func tgammaOtherF32(a float32, mask bool) float32 {
	huge := float32(36)
	x := a
	if mask {
		x = 2
	}
	infResult := a == float32(math.Inf(1))
	if infResult {
		x = 2
	}
	if x > huge {
		x = 2
	}
	z := float32(1)
	for x >= 3 {
		x -= 1
		z *= x
	}
	for x < 0 {
		z /= x
		x += 1
	}
	for x < 2 {
		z /= x
		x += 1
	}
	r := z * tgammaKernelF32(x-2)
	if infResult {
		return a
	}
	return r
}

func tgammaOtherF64(a float64, mask bool) float64 {
	huge := 173.0
	x := a
	if mask {
		x = 2
	}
	infResult := a == math.Inf(1)
	if infResult {
		x = 2
	}
	if x > huge {
		x = 2
	}
	z := 1.0
	for x >= 3 {
		x -= 1
		z *= x
	}
	for x < 0 {
		z /= x
		x += 1
	}
	for x < 2 {
		z /= x
		x += 1
	}
	r := z * tgammaKernelF64(x-2)
	if infResult {
		return a
	}
	return r
}

func tgammaScalarF32(a float32) float32 {
	nanv := bitFloat32(0xffffffff)
	nanResult := (a < 0 && isFlintF32(a)) || math.IsNaN(float64(a))
	q := abs32(a)
	big := a < -33
	r := tgammaLargeNegativeF32(q)
	r1 := tgammaOtherF32(a, big)
	r2 := r1
	if big {
		r2 = r
	}
	if a > 36 {
		r2 = float32(math.Inf(1))
	}
	if a == 0 {
		return math.Float32frombits(math.Float32bits(float32(math.Inf(1))) | (math.Float32bits(a) & 0x80000000))
	}
	if nanResult {
		return nanv
	}
	return r2
}

func tgammaScalarF64(a float64) float64 {
	nanv := bitFloat64(0xffffffffffffffff)
	nanResult := (a < 0 && isFlintF64(a)) || math.IsNaN(a)
	q := math.Abs(a)
	big := a < -33
	r := tgammaLargeNegativeF64(q)
	r1 := tgammaOtherF64(a, big)
	r2 := r1
	if big {
		r2 = r
	}
	if a > 173 {
		r2 = math.Inf(1)
	}
	if a == 0 {
		return math.Float64frombits(math.Float64bits(math.Inf(1)) | (math.Float64bits(a) & 0x8000000000000000))
	}
	if nanResult {
		return nanv
	}
	return r2
}

// LgammaF32 / LgammaF64 / TgammaF32 / TgammaF64 逐 lane 计算伽马函数。
func LgammaF32(dst, a []float32) {
	n := minLen(dst, a)
	for i := 0; i < n; i++ {
		dst[i] = lgammaScalarF32(a[i])
	}
}

func LgammaF64(dst, a []float64) {
	n := minLen(dst, a)
	for i := 0; i < n; i++ {
		dst[i] = lgammaScalarF64(a[i])
	}
}

func TgammaF32(dst, a []float32) {
	n := minLen(dst, a)
	for i := 0; i < n; i++ {
		dst[i] = tgammaScalarF32(a[i])
	}
}

func TgammaF64(dst, a []float64) {
	n := minLen(dst, a)
	for i := 0; i < n; i++ {
		dst[i] = tgammaScalarF64(a[i])
	}
}
