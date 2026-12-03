// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package simd

import (
	"math"
)

// 三角的常量与多项式; 语义与 xsimd 的 common 实现一致。
var (
	trigPio4f    = math.Float32frombits(0x3f490fdb)
	trigPio2f    = math.Float32frombits(0x3fc90fdb)
	trigPio2_1   = math.Float32frombits(0x3fc90f80)
	trigPio2_1t  = math.Float32frombits(0x37354443)
	trigPio2_2   = math.Float32frombits(0x37354400)
	trigPio2_2t  = math.Float32frombits(0x2e85a308)
	trigPio2_3   = math.Float32frombits(0x2e85a300)
	trigPio2_3t  = math.Float32frombits(0x248d3132)
	trig20Pif    = math.Float32frombits(0x427b53d1)
	trig2OverPi  = math.Float32frombits(0x3f22f983)
	trigMediumPi = math.Float32frombits(0x43490fdb)
)

func bitFloat32(bit uint32) float32 { return math.Float32frombits(bit) }

// sinEvalF32 / cosEvalF32 复现 xsimd 的多项式, z = xr²。
func sinEvalF32(z, x float32) float32 {
	y := fma32(z, fma32(z, bitFloat32(0xb94ca1f9), bitFloat32(0x3c08839d)), bitFloat32(0xbe2aaaa2))
	return fma32(y*z, x, x)
}

func cosEvalF32(z float32) float32 {
	y := fma32(z, fma32(z, bitFloat32(0x37ccf5ce), bitFloat32(0xbab60619)), bitFloat32(0x3d2aaaa5))
	return 1 + fma32(z, -0.5, (y*z)*z)
}

func quadrantF32(x float32) float32 {
	return float32(int32(x) & 3)
}

// remPio2F64 是 fdlibm 的 rem_pio2: 返回 n 与 y0/y1, 满足 x = n*pi/2 + y0 + y1。
func remPio2F64(x float64) (int32, float64, float64) {
	const (
		half    = 0.5
		two24   = 1.67772160000000000000e+07
		invpio2 = 6.36619772367581382433e-01
		pio2_1  = 1.57079632673412561417e+00
		pio2_1t = 6.07710050650619224932e-11
		pio2_2  = 6.07710050630396597660e-11
		pio2_2t = 2.02226624879595063154e-21
		pio2_3  = 2.02226624871116645580e-21
		pio2_3t = 8.47842766036889956997e-32
	)

	hx := int32(math.Float64bits(x) >> 32)
	ix := hx & 0x7fffffff
	if ix <= 0x3fe921fb {
		return 0, x, 0
	}
	if ix < 0x4002d97c {
		if hx > 0 {
			z := x - pio2_1
			if ix != 0x3ff921fb {
				y0 := z - pio2_1t
				return 1, y0, (z - y0) - pio2_1t
			}
			z -= pio2_2
			y0 := z - pio2_2t
			return 1, y0, (z - y0) - pio2_2t
		}
		z := x + pio2_1
		if ix != 0x3ff921fb {
			y0 := z + pio2_1t
			return -1, y0, (z - y0) + pio2_1t
		}
		z += pio2_2
		y0 := z + pio2_2t
		return -1, y0, (z - y0) + pio2_2t
	}
	if ix <= 0x413921fb {
		t := math.Abs(x)
		n := int32(t*invpio2 + half)
		fn := float64(n)
		r := t - fn*pio2_1
		w := fn * pio2_1t
		var y0 float64
		if n < 32 && n > 0 && ix != npio2hw[n-1] {
			y0 = r - w
		} else {
			j := ix >> 20
			y0 = r - w
			high := uint32(math.Float64bits(y0) >> 32)
			i := j - int32((high>>20)&0x7ff)
			if i > 16 {
				t = r
				w = fn * pio2_2
				r = t - w
				w = fn*pio2_2t - ((t - r) - w)
				y0 = r - w
				high = uint32(math.Float64bits(y0) >> 32)
				i = j - int32((high>>20)&0x7ff)
				if i > 49 {
					t = r
					w = fn * pio2_3
					r = t - w
					w = fn*pio2_3t - ((t - r) - w)
					y0 = r - w
				}
			}
		}
		y1 := (r - y0) - w
		if hx < 0 {
			return -n, -y0, -y1
		}
		return n, y0, y1
	}
	if ix >= 0x7ff00000 {
		nn := math.NaN()
		return 0, nn, nn
	}
	low := uint32(math.Float64bits(x))
	z := math.Float64frombits(uint64(low))
	e0 := (ix >> 20) - 1046
	z = setHighWordF64(z, uint32(ix-(e0<<20)))
	var tx [3]float64
	for i := 0; i < 2; i++ {
		tx[i] = float64(int32(z))
		z = (z - tx[i]) * two24
	}
	tx[2] = z
	nx := int32(3)
	for tx[nx-1] == 0 {
		nx--
	}
	var y [2]float64
	n := kernelRemPio2(tx, &y, e0, nx, 2)
	if hx < 0 {
		y[0] = -y[0]
		y[1] = -y[1]
		n = -n
	}
	return n, y[0], y[1]
}

func setHighWordF64(x float64, v uint32) float64 {
	return math.Float64frombits((math.Float64bits(x) & 0xffffffff) | (uint64(v) << 32))
}

var npio2hw = [32]int32{
	0x3FF921FB, 0x400921FB, 0x4012D97C, 0x401921FB, 0x401F6A7A, 0x4022D97C, 0x4025FDBB, 0x402921FB,
	0x402C463A, 0x402F6A7A, 0x4031475C, 0x4032D97C, 0x40346B9C, 0x4035FDBB, 0x40378FDB, 0x403921FB,
	0x403AB41B, 0x403C463A, 0x403DD85A, 0x403F6A7A, 0x40407E4C, 0x4041475C, 0x4042106C, 0x4042D97C,
	0x4043A28C, 0x40446B9C, 0x404534AC, 0x4045FDBB, 0x4046C6CB, 0x40478FDB, 0x404858EB, 0x404921FB,
}

var twoOverPi = [66]int32{
	0xA2F983, 0x6E4E44, 0x1529FC, 0x2757D1, 0xF534DD, 0xC0DB62, 0x95993C, 0x439041, 0xFE5163, 0xABDEBB,
	0xC561B7, 0x246E3A, 0x424DD2, 0xE00649, 0x2EEA09, 0xD1921C, 0xFE1DEB, 0x1CB129, 0xA73EE8, 0x8235F5,
	0x2EBB44, 0x84E99C, 0x7026B4, 0x5F7E41, 0x3991D6, 0x398353, 0x39F49C, 0x845F8B, 0xBDF928, 0x3B1FF8,
	0x97FFDE, 0x05980F, 0xEF2F11, 0x8B5A0A, 0x6D1F6D, 0x367ECF, 0x27CB09, 0xB74F46, 0x3F669E, 0x5FEA2D,
	0x7527BA, 0xC7EBE5, 0xF17B3D, 0x0739F7, 0x8A5292, 0xEA6BFB, 0x5FB11F, 0x8D5D08, 0x560330, 0x46FC7B,
	0x6BABF0, 0xCFBC20, 0x9AF436, 0x1DA9E3, 0x91615E, 0xE61B08, 0x659985, 0x5F14A0, 0x68408D, 0xFFD880,
	0x4D7327, 0x310606, 0x1556CA, 0x73A8C9, 0x60E27B, 0xC08C6B,
}

var pio2Table = [8]float64{
	1.57079625129699707031e+00,
	7.54978941586159635335e-08,
	5.39030252995776476554e-15,
	3.28200341580791294123e-22,
	1.27065575308067607349e-29,
	1.22933308981111328932e-36,
	2.73370053816464559624e-44,
	2.16741683877804819444e-51,
}

func kernelRemPio2(tx [3]float64, y *[2]float64, e0, nx, prec int32) int32 {
	initJK := [4]int32{2, 3, 4, 6}
	const (
		two24  = 1.67772160000000000000e+07
		twon24 = 5.96046447753906250000e-08
	)
	var iq [20]int32
	var f, fq, q [20]float64

	jk := initJK[prec]
	jp := jk
	jx := nx - 1
	jv := (e0 - 3) / 24
	if jv < 0 {
		jv = 0
	}
	q0 := e0 - 24*(jv+1)

	j := jv - jx
	m := jx + jk
	for i := int32(0); i <= m; i++ {
		if j < 0 {
			f[i] = 0
		} else {
			f[i] = float64(twoOverPi[j])
		}
		j++
	}
	for i := int32(0); i <= jk; i++ {
		var fw float64
		for j := int32(0); j <= jx; j++ {
			fw += tx[j] * f[jx+i-j]
		}
		q[i] = fw
	}

	jz := jk
	var n int32
	for {
		var i int32
		j := jz
		z := q[jz]
		for j > 0 {
			fw := float64(int32(twon24 * z))
			iq[i] = int32(z - two24*fw)
			z = q[j-1] + fw
			i++
			j--
		}

		z = math.Ldexp(z, int(q0))
		z -= 8 * math.Floor(z*0.125)
		n = int32(z)
		z -= float64(n)
		var ih int32
		if q0 > 0 {
			sh1 := uint(24 - q0)
			ii := iq[jz-1] >> sh1
			n += ii
			iq[jz-1] -= ii << sh1
			ih = iq[jz-1] >> uint(23-q0)
		} else if q0 == 0 {
			ih = iq[jz-1] >> 23
		} else if z >= 0.5 {
			ih = 2
		}

		if ih > 0 {
			n++
			var carry int32
			for i := int32(0); i < jz; i++ {
				jj := iq[i]
				if carry == 0 {
					if jj != 0 {
						carry = 1
						iq[i] = 0x1000000 - jj
					}
				} else {
					iq[i] = 0xffffff - jj
				}
			}
			if q0 > 0 {
				switch q0 {
				case 1:
					iq[jz-1] &= 0x7fffff
				case 2:
					iq[jz-1] &= 0x3fffff
				}
			}
			if ih == 2 {
				z = 1 - z
				if carry != 0 {
					z -= math.Ldexp(1, int(q0))
				}
			}
		}

		if z == 0 {
			var jj int32
			for i := jz - 1; i >= jk; i-- {
				jj |= iq[i]
			}
			if jj == 0 {
				k := int32(1)
				for iq[jk-k] == 0 {
					k++
				}
				for i := jz + 1; i <= jz+k; i++ {
					f[jx+i] = float64(twoOverPi[jv+i])
					var fw float64
					for j := int32(0); j <= jx; j++ {
						fw += tx[j] * f[jx+i-j]
					}
					q[i] = fw
				}
				jz += k
				continue
			}
		}

		if z == 0 {
			jz--
			q0 -= 24
			for iq[jz] == 0 {
				jz--
				q0 -= 24
			}
		} else {
			z = math.Ldexp(z, int(-q0))
			if z >= two24 {
				fw := float64(int32(twon24 * z))
				iq[jz] = int32(z - two24*fw)
				jz++
				q0 += 24
				iq[jz] = int32(fw)
			} else {
				iq[jz] = int32(z)
			}
		}

		fw2 := math.Ldexp(1, int(q0))
		for i := jz; i >= 0; i-- {
			q[i] = fw2 * float64(iq[i])
			fw2 *= twon24
		}

		for i := jz; i >= 0; i-- {
			var fw float64
			for k := int32(0); k <= jp && k <= jz-i; k++ {
				fw += pio2Table[k] * q[i+k]
			}
			fq[jz-i] = fw
		}

		switch prec {
		case 0:
			var fw float64
			for i := jz; i >= 0; i-- {
				fw += fq[i]
			}
			if ih == 0 {
				y[0] = fw
			} else {
				y[0] = -fw
			}
		case 1, 2:
			var fw float64
			for i := jz; i >= 0; i-- {
				fw += fq[i]
			}
			if ih == 0 {
				y[0] = fw
			} else {
				y[0] = -fw
			}
			fw = fq[0] - fw
			for i := int32(1); i <= jz; i++ {
				fw += fq[i]
			}
			if ih == 0 {
				y[1] = fw
			} else {
				y[1] = -fw
			}
		default:
			for i := jz; i > 0; i-- {
				fw := fq[i-1] + fq[i]
				fq[i] += fq[i-1] - fw
				fq[i-1] = fw
			}
			for i := jz; i > 1; i-- {
				fw := fq[i-1] + fq[i]
				fq[i] += fq[i-1] - fw
				fq[i-1] = fw
			}
			if ih == 0 {
				y[0] = fq[0]
				y[1] = fq[1]
			} else {
				y[0] = -fq[0]
				y[1] = -fq[1]
			}
		}
		break
	}
	return n & 7
}

// trigReduceF32 按 xsimd 的整批分支选择归约出象限号与主值。
func trigReduceF32(ax, n, xr []float32) {
	allLE := func(lim float32) bool {
		for _, v := range ax {
			if v > lim {
				return false
			}
		}
		return true
	}

	if allLE(trigPio4f) {
		copy(xr, ax)
		return
	}
	if allLE(trigPio2f) {
		for i, v := range ax {
			if v > trigPio4f {
				n[i] = 1
				xr[i] = v - trigPio2_1 - trigPio2_2 - trigPio2_3
			} else {
				xr[i] = v
			}
		}
		return
	}
	if allLE(trig20Pif) {
		for i, v := range ax {
			xi := float32(math.RoundToEven(float64(v * trig2OverPi)))
			n[i] = quadrantF32(xi)
			xr[i] = fma32(-xi, trigPio2_1, v) - xi*trigPio2_2 - xi*trigPio2_3
		}
		return
	}
	if allLE(trigMediumPi) {
		for i, v := range ax {
			fnv := float32(math.RoundToEven(float64(v * trig2OverPi)))
			n[i] = quadrantF32(fnv)
			r := v - fnv*trigPio2_1
			t := r
			w := fnv * trigPio2_2
			r = t - w
			w = fma32(fnv, trigPio2_2t, 0) - ((t - r) - w)
			t = r
			w = fnv * trigPio2_3
			r = t - w
			w = fma32(fnv, trigPio2_3t, 0) - ((t - r) - w)
			xr[i] = r - w
		}
		return
	}

	for i, v := range ax {
		arg := float64(v)
		if math.IsInf(arg, 0) {
			n[i] = 0
			xr[i] = bitFloat32(0xffffffff)
			continue
		}
		rn, y0, _ := remPio2F64(arg)
		n[i] = float32(rn & 3)
		xr[i] = float32(y0)
	}
}

func sinEvalF32Scalar(z, x float32) float32 {
	y := fma32(z, fma32(z, bitFloat32(0xb94ca1f9), bitFloat32(0x3c08839d)), bitFloat32(0xbe2aaaa2))
	return fma32(y*z, x, x)
}

func cosEvalF32Scalar(z float32) float32 {
	y := fma32(z, fma32(z, bitFloat32(0x37ccf5ce), bitFloat32(0xbab60619)), bitFloat32(0x3d2aaaa5))
	return 1 + fma32(z, -0.5, (y*z)*z)
}

// reduceBlockF32 对一批 8 个 lane 取绝对值并归约; 超出 20π 的批次回落到
// trigReduceF32 的 medium / fdlibm 分支。len(a) != 8 时按标量路径处理。
func reduceBlockF32(a, ax, n, xr []float32) {
	if len(a) == 8 && trigReduceBlockF32(&ax[0], &n[0], &xr[0], &a[0]) == 0 {
		return
	}
	if len(a) != 8 {
		for i := range a {
			ax[i] = abs32(a[i])
		}
	}
	trigReduceF32(ax, n, xr)
}

// reduceBlockF64 是 4 lane 的同一支实现。
func reduceBlockF64(a, ax, n, xr []float64) {
	if len(a) == 4 && trigReduceBlockF64(&ax[0], &n[0], &xr[0], &a[0]) == 0 {
		return
	}
	if len(a) != 4 {
		for i := range a {
			ax[i] = math.Abs(a[i])
		}
	}
	trigReduceF64(ax, n, xr)
}

func sinBlockF32(dst, a, ax, n, xr []float32) {
	reduceBlockF32(a, ax, n, xr)
	if len(a) == 8 && nativeTrig {
		sinEvalBlockF32(&dst[0], &xr[0], &n[0], &a[0], 8)
		return
	}
	for i := range a {
		tmp := float32(0)
		if n[i] >= 2 {
			tmp = 1
		}
		sign := math.Float32bits(a[i]) & 0x80000000
		if tmp != 0 {
			sign ^= 0x80000000
		}
		swap := fma32(-2, tmp, n[i])
		z := xr[i] * xr[i]
		se := sinEvalF32(z, xr[i])
		ce := cosEvalF32(z)
		z1 := se
		if swap != 0 {
			z1 = ce
		}
		dst[i] = math.Float32frombits(math.Float32bits(z1) ^ sign)
	}
}

func cosBlockF32(dst, a, ax, n, xr []float32) {
	reduceBlockF32(a, ax, n, xr)
	if len(a) == 8 && nativeTrig {
		cosEvalBlockF32(&dst[0], &xr[0], &n[0], &a[0], 8)
		return
	}
	for i := range a {
		tmp := float32(0)
		if n[i] >= 2 {
			tmp = 1
		}
		swap := fma32(-2, tmp, n[i])
		z := xr[i] * xr[i]
		se := sinEvalF32(z, xr[i])
		ce := cosEvalF32(z)
		z1 := ce
		if swap != 0 {
			z1 = se
		}
		var s uint32
		if math.Float32bits(swap)^math.Float32bits(tmp) != 0 {
			s = 0x80000000
		}
		dst[i] = math.Float32frombits(math.Float32bits(z1) ^ s)
	}
}

// SinF32 逐 lane 计算正弦, 结果与 xsimd 14.3.0 的 AVX2 构建逐位一致。
func SinF32(dst, a []float32) {
	n := minLen(dst, a)
	head := n &^ 7
	if head > 0 {
		ax := make([]float32, head)
		nn := make([]float32, head)
		xr := make([]float32, head)
		for i := 0; i < head; i += 8 {
			sinBlockF32(dst[i:i+8], a[i:i+8], ax[i:i+8], nn[i:i+8], xr[i:i+8])
		}
	}
	if head < n {
		ax := make([]float32, 1)
		nn := make([]float32, 1)
		xr := make([]float32, 1)
		for i := head; i < n; i++ {
			sinBlockF32(dst[i:i+1], a[i:i+1], ax, nn, xr)
		}
	}
}

// CosF32 逐 lane 计算余弦, 结果与 xsimd 14.3.0 的 AVX2 构建逐位一致。
func CosF32(dst, a []float32) {
	n := minLen(dst, a)
	head := n &^ 7
	if head > 0 {
		ax := make([]float32, head)
		nn := make([]float32, head)
		xr := make([]float32, head)
		for i := 0; i < head; i += 8 {
			cosBlockF32(dst[i:i+8], a[i:i+8], ax[i:i+8], nn[i:i+8], xr[i:i+8])
		}
	}
	if head < n {
		ax := make([]float32, 1)
		nn := make([]float32, 1)
		xr := make([]float32, 1)
		for i := head; i < n; i++ {
			cosBlockF32(dst[i:i+1], a[i:i+1], ax, nn, xr)
		}
	}
}

// f64 的三角常量与多项式。
var (
	trigPio4d     = math.Float64frombits(0x3fe921fb54442d18)
	trigPio2d     = math.Float64frombits(0x3ff921fb54442d18)
	trigPio2d1    = math.Float64frombits(0x3ff921fb54400000)
	trigPio2d1t   = math.Float64frombits(0x3dd0b4611a626331)
	trigPio2d2    = math.Float64frombits(0x3dd0b4611a600000)
	trigPio2d2t   = math.Float64frombits(0x3ba3198a2e037073)
	trigPio2d3    = math.Float64frombits(0x3ba3198a2e000000)
	trigPio2d3t   = math.Float64frombits(0x397b839a252049c1)
	trig20Pid     = math.Float64frombits(0x404f6a7a2955385e)
	trig2OverPid  = math.Float64frombits(0x3fe45f306dc9c883)
	trigMediumPid = math.Float64frombits(0x412921fb54442d18)
)

func bitFloat64(bit uint64) float64 { return math.Float64frombits(bit) }

func sinEvalF64(z, x float64) float64 {
	h := bitFloat64(0x3de5d8fd1fcf0ec1)
	h = math.FMA(z, h, bitFloat64(0xbe5ae5e5a9291691))
	h = math.FMA(z, h, bitFloat64(0x3ec71de3567d4896))
	h = math.FMA(z, h, bitFloat64(0xbf2a01a019bfdf03))
	h = math.FMA(z, h, bitFloat64(0x3f8111111110f7d0))
	h = math.FMA(z, h, bitFloat64(0xbfc5555555555548))
	return math.FMA(h*z, x, x)
}

func cosEvalF64(z float64) float64 {
	h := bitFloat64(0x3da8ff831ad9b219)
	h = math.FMA(z, h, bitFloat64(0xbe21eea7c1e514d4))
	h = math.FMA(z, h, bitFloat64(0x3e927e4f8e06d9a5))
	h = math.FMA(z, h, bitFloat64(0xbefa01a019ddbcd9))
	h = math.FMA(z, h, bitFloat64(0x3f56c16c16c15d47))
	h = math.FMA(z, h, bitFloat64(0xbfa5555555555551))
	h = math.FMA(z, h, bitFloat64(0x3fe0000000000000))
	return 1 - h*z
}

func quadrantF64(x float64) float64 {
	a := x * 0.25
	return (a - math.Floor(a)) * 4
}

func tancotEvalF32(z float32) float32 {
	zz := z * z
	h := bitFloat32(0x3c19c53b)
	h = fma32(zz, h, bitFloat32(0x3b4c779c))
	h = fma32(zz, h, bitFloat32(0x3cc821b5))
	h = fma32(zz, h, bitFloat32(0x3d5ac5c9))
	h = fma32(zz, h, bitFloat32(0x3e0896dd))
	h = fma32(zz, h, bitFloat32(0x3eaaaa6f))
	return fma32(h, zz*z, z)
}

func tancotEvalF64(z float64) float64 {
	zz := z * z
	num := bitFloat64(0xc0c992d8d24f3f38)
	num = math.FMA(zz, num, bitFloat64(0x413199eca5fc9ddd))
	num = math.FMA(zz, num, bitFloat64(0xc1711fead3299176))
	den := zz + bitFloat64(0x40cab8a5eeb36572)
	den = math.FMA(zz, den, bitFloat64(0xc13427bc582abc96))
	den = math.FMA(zz, den, bitFloat64(0x4177d98fc2ead8ef))
	den = math.FMA(zz, den, bitFloat64(0xc189afe03cbe5a31))
	return math.FMA(z, zz*(num/den), z)
}

func trigReduceF64(ax, n, xr []float64) {
	allLE := func(lim float64) bool {
		for _, v := range ax {
			if v > lim {
				return false
			}
		}
		return true
	}

	if allLE(trigPio4d) {
		copy(xr, ax)
		return
	}
	if allLE(trigPio2d) {
		for i, v := range ax {
			if v > trigPio4d {
				n[i] = 1
				xr[i] = v - trigPio2d1 - trigPio2d2 - trigPio2d3
			} else {
				xr[i] = v
			}
		}
		return
	}
	if allLE(trig20Pid) {
		if len(ax) == 4 && avx2Build {
			trig20PiF64(&n[0], &xr[0], &ax[0], 4)
			return
		}
		for i, v := range ax {
			xi := math.RoundToEven(v * trig2OverPid)
			n[i] = quadrantF64(xi)
			xr[i] = math.FMA(-xi, trigPio2d1, v) - xi*trigPio2d2 - xi*trigPio2d3
		}
		return
	}
	if allLE(trigMediumPid) {
		if len(ax) == 4 && avx2Build {
			trigMediumF64(&n[0], &xr[0], &ax[0], 4)
			return
		}
		for i, v := range ax {
			fnv := math.RoundToEven(v * trig2OverPid)
			n[i] = quadrantF64(fnv)
			r := v - fnv*trigPio2d1
			t := r
			w := fnv * trigPio2d2
			r = t - w
			w = fnv*trigPio2d2t - ((t - r) - w)
			t = r
			w = fnv * trigPio2d3
			r = t - w
			w = fnv*trigPio2d3t - ((t - r) - w)
			xr[i] = r - w
		}
		return
	}

	for i, v := range ax {
		if math.IsInf(v, 0) {
			n[i] = 0
			xr[i] = bitFloat64(0xffffffffffffffff)
			continue
		}
		rn, y0, _ := remPio2F64(v)
		n[i] = float64(rn & 3)
		xr[i] = y0
	}
}

func sinEvalF64Scalar(z, x float64) float64 {
	h := math.FMA(z, math.FMA(z, math.FMA(z, math.FMA(z, math.FMA(z, bitFloat64(0x3de5d8fd1fcf0ec1), bitFloat64(0xbe5ae5e5a9291691)), bitFloat64(0x3ec71de3567d4896)), bitFloat64(0xbf2a01a019bfdf03)), bitFloat64(0x3f8111111110f7d0)), bitFloat64(0xbfc5555555555548))
	return math.FMA(h*z, x, x)
}

func cosEvalF64Scalar(z float64) float64 {
	h := bitFloat64(0x3da8ff831ad9b219)
	h = math.FMA(z, h, bitFloat64(0xbe21eea7c1e514d4))
	h = math.FMA(z, h, bitFloat64(0x3e927e4f8e06d9a5))
	h = math.FMA(z, h, bitFloat64(0xbefa01a019ddbcd9))
	h = math.FMA(z, h, bitFloat64(0x3f56c16c16c15d47))
	h = math.FMA(z, h, bitFloat64(0xbfa5555555555551))
	h = math.FMA(z, h, bitFloat64(0x3fe0000000000000))
	// h*z 必须单独舍入: arm64 的编译器会把 1 - h*z 融合成 FNMSUBD。
	return 1 - math.FMA(h, z, 0)
}

func sinBlockF64(dst, a, ax, n, xr []float64) {
	for i := range a {
		ax[i] = math.Abs(a[i])
	}
	trigReduceF64(ax, n, xr)
	if len(a) == 4 && nativeTrig {
		sinEvalBlockF64(&dst[0], &xr[0], &n[0], &a[0], 4)
		return
	}
	for i := range a {
		tmp := 0.0
		if n[i] >= 2 {
			tmp = 1
		}
		swap := math.FMA(-2, tmp, n[i])
		sign := math.Float64bits(a[i]) & 0x8000000000000000
		if tmp != 0 {
			sign ^= 0x8000000000000000
		}
		z := xr[i] * xr[i]
		se := sinEvalF64(z, xr[i])
		ce := cosEvalF64(z)
		z1 := se
		if swap != 0 {
			z1 = ce
		}
		dst[i] = math.Float64frombits(math.Float64bits(z1) ^ sign)
	}
}

func cosBlockF64(dst, a, ax, n, xr []float64) {
	for i := range a {
		ax[i] = math.Abs(a[i])
	}
	trigReduceF64(ax, n, xr)
	if len(a) == 4 && nativeTrig {
		cosEvalBlockF64(&dst[0], &xr[0], &n[0], &a[0], 4)
		return
	}
	for i := range a {
		tmp := 0.0
		if n[i] >= 2 {
			tmp = 1
		}
		swap := math.FMA(-2, tmp, n[i])
		z := xr[i] * xr[i]
		se := sinEvalF64(z, xr[i])
		ce := cosEvalF64(z)
		z1 := ce
		if swap != 0 {
			z1 = se
		}
		var sign uint64
		if math.Float64bits(swap)^math.Float64bits(tmp) != 0 {
			sign = 0x8000000000000000
		}
		dst[i] = math.Float64frombits(math.Float64bits(z1) ^ sign)
	}
}

func tanBlockF32(dst, a, ax, n, xr []float32) {
	reduceBlockF32(a, ax, n, xr)
	if len(a) == 8 && nativeTrig {
		tanEvalBlockF32(&dst[0], &xr[0], &n[0], &a[0], 8)
		return
	}
	for i := range a {
		tmp := float32(0)
		if n[i] >= 2 {
			tmp = 1
		}
		swap := fma32(-2, tmp, n[i])
		y := tancotEvalF32(xr[i])
		res := y
		if swap != 0 {
			res = -1 / y
		}
		dst[i] = math.Float32frombits(math.Float32bits(res) ^ (math.Float32bits(a[i]) & 0x80000000))
	}
}

func tanBlockF64(dst, a, ax, n, xr []float64) {
	reduceBlockF64(a, ax, n, xr)
	if len(a) == 4 && nativeTrig {
		tanEvalBlockF64(&dst[0], &xr[0], &n[0], &a[0], 4)
		return
	}
	for i := range a {
		tmp := 0.0
		if n[i] >= 2 {
			tmp = 1
		}
		swap := math.FMA(-2, tmp, n[i])
		y := tancotEvalF64(xr[i])
		res := y
		if swap != 0 {
			res = -1 / y
		}
		dst[i] = math.Float64frombits(math.Float64bits(res) ^ (math.Float64bits(a[i]) & 0x8000000000000000))
	}
}

// SinF64 逐 lane 计算正弦。
func SinF64(dst, a []float64) {
	n := minLen(dst, a)
	head := n &^ 3
	if head > 0 {
		ax := make([]float64, head)
		nn := make([]float64, head)
		xr := make([]float64, head)
		for i := 0; i < head; i += 4 {
			reduceBlockF64(a[i:i+4], ax[i:i+4], nn[i:i+4], xr[i:i+4])
		}
		if avx2Build {
			sinEvalBlockF64(&dst[0], &xr[0], &nn[0], &a[0], head)
		} else {
			for i := 0; i < head; i++ {
				dst[i] = sinScalarFromF64(a[i], xr[i], nn[i])
			}
		}
	}
	if head < n {
		ax := make([]float64, 1)
		nn := make([]float64, 1)
		xr := make([]float64, 1)
		for i := head; i < n; i++ {
			sinBlockF64(dst[i:i+1], a[i:i+1], ax, nn, xr)
		}
	}
}

// CosF64 逐 lane 计算余弦。
func CosF64(dst, a []float64) {
	n := minLen(dst, a)
	head := n &^ 3
	if head > 0 {
		ax := make([]float64, head)
		nn := make([]float64, head)
		xr := make([]float64, head)
		for i := 0; i < head; i += 4 {
			reduceBlockF64(a[i:i+4], ax[i:i+4], nn[i:i+4], xr[i:i+4])
		}
		if avx2Build {
			cosEvalBlockF64(&dst[0], &xr[0], &nn[0], &a[0], head)
		} else {
			for i := 0; i < head; i++ {
				dst[i] = cosScalarFromF64(a[i], xr[i], nn[i])
			}
		}
	}
	if head < n {
		ax := make([]float64, 1)
		nn := make([]float64, 1)
		xr := make([]float64, 1)
		for i := head; i < n; i++ {
			cosBlockF64(dst[i:i+1], a[i:i+1], ax, nn, xr)
		}
	}
}

// TanF32 逐 lane 计算正切。
func TanF32(dst, a []float32) {
	n := minLen(dst, a)
	head := n &^ 7
	if head > 0 {
		ax := make([]float32, head)
		nn := make([]float32, head)
		xr := make([]float32, head)
		for i := 0; i < head; i += 8 {
			tanBlockF32(dst[i:i+8], a[i:i+8], ax[i:i+8], nn[i:i+8], xr[i:i+8])
		}
	}
	if head < n {
		ax := make([]float32, 1)
		nn := make([]float32, 1)
		xr := make([]float32, 1)
		for i := head; i < n; i++ {
			tanBlockF32(dst[i:i+1], a[i:i+1], ax, nn, xr)
		}
	}
}

// TanF64 逐 lane 计算正切。
func TanF64(dst, a []float64) {
	n := minLen(dst, a)
	head := n &^ 3
	if head > 0 {
		ax := make([]float64, head)
		nn := make([]float64, head)
		xr := make([]float64, head)
		for i := 0; i < head; i += 4 {
			reduceBlockF64(a[i:i+4], ax[i:i+4], nn[i:i+4], xr[i:i+4])
		}
		if avx2Build {
			tanEvalBlockF64(&dst[0], &xr[0], &nn[0], &a[0], head)
		} else {
			for i := 0; i < head; i++ {
				dst[i] = tanScalarFromF64(a[i], xr[i], nn[i])
			}
		}
	}
	if head < n {
		ax := make([]float64, 1)
		nn := make([]float64, 1)
		xr := make([]float64, 1)
		for i := head; i < n; i++ {
			tanBlockF64(dst[i:i+1], a[i:i+1], ax, nn, xr)
		}
	}
}

// SincosF32 同时计算正弦与余弦。
func SincosF32(dstSin, dstCos, a []float32) {
	n := minLen(dstSin, dstCos, a)
	head := n &^ 7
	if head > 0 {
		ax := make([]float32, head)
		nn := make([]float32, head)
		xr := make([]float32, head)
		for i := 0; i < head; i += 8 {
			sinBlockF32(dstSin[i:i+8], a[i:i+8], ax[i:i+8], nn[i:i+8], xr[i:i+8])
			cosBlockF32(dstCos[i:i+8], a[i:i+8], ax[i:i+8], nn[i:i+8], xr[i:i+8])
		}
	}
	if head < n {
		ax := make([]float32, 1)
		nn := make([]float32, 1)
		xr := make([]float32, 1)
		for i := head; i < n; i++ {
			sinBlockF32(dstSin[i:i+1], a[i:i+1], ax, nn, xr)
			cosBlockF32(dstCos[i:i+1], a[i:i+1], ax, nn, xr)
		}
	}
}

// SincosF64 同时计算正弦与余弦。
func SincosF64(dstSin, dstCos, a []float64) {
	n := minLen(dstSin, dstCos, a)
	head := n &^ 3
	if head > 0 {
		ax := make([]float64, head)
		nn := make([]float64, head)
		xr := make([]float64, head)
		for i := 0; i < head; i += 4 {
			reduceBlockF64(a[i:i+4], ax[i:i+4], nn[i:i+4], xr[i:i+4])
		}
		if avx2Build {
			sinEvalBlockF64(&dstSin[0], &xr[0], &nn[0], &a[0], head)
			cosEvalBlockF64(&dstCos[0], &xr[0], &nn[0], &a[0], head)
		} else {
			for i := 0; i < head; i++ {
				dstSin[i] = sinScalarFromF64(a[i], xr[i], nn[i])
				dstCos[i] = cosScalarFromF64(a[i], xr[i], nn[i])
			}
		}
	}
	if head < n {
		ax := make([]float64, 1)
		nn := make([]float64, 1)
		xr := make([]float64, 1)
		for i := head; i < n; i++ {
			sinBlockF64(dstSin[i:i+1], a[i:i+1], ax, nn, xr)
			cosBlockF64(dstCos[i:i+1], a[i:i+1], ax, nn, xr)
		}
	}
}

// 反三角的标量实现; 与 xsimd 的 common 实现同式。
func abs32(x float32) float32 { return math.Float32frombits(math.Float32bits(x) & 0x7fffffff) }

func asinScalarF32(a float32) float32 {
	x := abs32(a)
	sgn := math.Float32bits(a) & 0x80000000
	large := x > 0.5
	z := x * x
	if large {
		z = 0.5 * (1 - x)
	}
	x2 := x
	if large {
		x2 = float32(math.Sqrt(float64(z)))
	}
	h := bitFloat32(0x3d2cb352)
	h = fma32(z, h, bitFloat32(0x3cc617e3))
	h = fma32(z, h, bitFloat32(0x3d3a3ec7))
	h = fma32(z, h, bitFloat32(0x3d9980f6))
	h = fma32(z, h, bitFloat32(0x3e2aaae4))
	z1 := fma32(h, z*x2, x2)
	if large {
		z1 = trigPio2f - (z1 + z1)
	}
	return math.Float32frombits(math.Float32bits(z1) ^ sgn)
}

func asinScalarF64(a float64) float64 {
	x := math.Abs(a)
	small := x < bitFloat64(0x3e50000000000000)
	ct1 := bitFloat64(0x3fe4000000000000)
	zz1 := 1 - x
	num := bitFloat64(0x3f684fc3988e9f08)
	num = math.FMA(zz1, num, bitFloat64(0xbfe2079259f9290f))
	num = math.FMA(zz1, num, bitFloat64(0x401bdff5baf33e6a))
	num = math.FMA(zz1, num, bitFloat64(0xc03991aaac01ab68))
	num = math.FMA(zz1, num, bitFloat64(0x403c896240f3081d))
	den := zz1 + bitFloat64(0xc035f2a2b6bf5d8c)
	den = math.FMA(zz1, den, bitFloat64(0x40626219af6a7f42))
	den = math.FMA(zz1, den, bitFloat64(0xc077fe08959063ee))
	den = math.FMA(zz1, den, bitFloat64(0x40756709b0b644be))
	vp := zz1 * num / den
	zz1 = math.Sqrt(zz1 + zz1)
	zpi := bitFloat64(0x3fe921fb54442d18) - zz1
	zz1 = math.FMA(zz1, vp, -bitFloat64(0x3c91a62633145c07))
	zpi -= zz1
	zz1 = zpi + bitFloat64(0x3fe921fb54442d18)

	zz2 := a * a
	n2 := bitFloat64(0x3f716b9b0bd48ad3)
	n2 = math.FMA(zz2, n2, bitFloat64(0xbfe34341333e5c16))
	n2 = math.FMA(zz2, n2, bitFloat64(0x4015c74b178a2dd9))
	n2 = math.FMA(zz2, n2, bitFloat64(0xc0304331de27907b))
	n2 = math.FMA(zz2, n2, bitFloat64(0x40339007da779259))
	n2 = math.FMA(zz2, n2, bitFloat64(0xc020656c06ceafd5))
	d2 := zz2 + bitFloat64(0xc02d7b590b5e0eab)
	d2 = math.FMA(zz2, d2, bitFloat64(0x40519fc025fe9054))
	d2 = math.FMA(zz2, d2, bitFloat64(0xc06265bb6d3576d7))
	d2 = math.FMA(zz2, d2, bitFloat64(0x4061705684ffbf9d))
	d2 = math.FMA(zz2, d2, bitFloat64(0xc04898220a3607ac))
	z3 := zz2 * (n2 / d2)
	zz3 := math.FMA(x, z3, x)

	var inner float64
	switch {
	case small:
		inner = x
	case x > ct1:
		inner = zz1
	default:
		inner = zz3
	}
	if x > 1 {
		return bitFloat64(0xffffffffffffffff)
	}
	return math.Float64frombits(math.Float64bits(inner) ^ (math.Float64bits(a) & 0x8000000000000000))
}

func acosScalarF32(a float32) float32 {
	x := abs32(a)
	larger := x > 0.5
	x2 := a
	if larger {
		x2 = float32(math.Sqrt(float64(fma32(-0.5, x, 0.5))))
	}
	v := asinScalarF32(x2)
	if larger {
		v += v
	}
	if a < -0.5 {
		v = math.Float32frombits(0x40490fdb) - v
	}
	if larger {
		return v
	}
	return trigPio2f - v
}

func acosScalarF64(a float64) float64 {
	x := math.Abs(a)
	larger := x > 0.5
	x2 := a
	if larger {
		x2 = math.Sqrt(math.FMA(-0.5, x, 0.5))
	}
	v := asinScalarF64(x2)
	if larger {
		v += v
	}
	if a < -0.5 {
		v = math.Float64frombits(0x400921fb54442d18) - v
	}
	if larger {
		return v
	}
	return math.Float64frombits(0x3ff921fb54442d18) - v
}

func kernelAtanF32(x, recx float32) float32 {
	flag1 := x < bitFloat32(0x401a827a)
	flag2 := x >= bitFloat32(0x3ed413cd) && flag1
	yy := float32(0)
	if !flag1 {
		yy = bitFloat32(0x3fc90fdb)
	}
	if flag2 {
		yy = bitFloat32(0x3f490fdb)
	}
	xx := x
	if !flag1 {
		xx = -recx
	}
	if flag2 {
		xx = (x - 1) / (x + 1)
	}
	z := xx * xx
	h := bitFloat32(0x3da4f0d1)
	h = fma32(z, h, bitFloat32(0xbe0e1b85))
	h = fma32(z, h, bitFloat32(0x3e4c925f))
	h = fma32(z, h, bitFloat32(0xbeaaaa2a))
	z1 := fma32(xx, h*z, xx)
	if flag2 {
		z1 += bitFloat32(0xb2bbbd2e)
	}
	if !flag1 {
		z1 += bitFloat32(0xb33bbd2e)
	}
	return yy + z1
}

func kernelAtanF64(x, recx float64) float64 {
	flag1 := x < bitFloat64(0x4003504f333f9de6)
	flag2 := x >= bitFloat64(0x3fda827999fcef31) && flag1
	yy := 0.0
	if !flag1 {
		yy = bitFloat64(0x3ff921fb54442d18)
	}
	if flag2 {
		yy = bitFloat64(0x3fe921fb54442d18)
	}
	xx := x
	if !flag1 {
		xx = -recx
	}
	if flag2 {
		xx = (x - 1) / (x + 1)
	}
	z := xx * xx
	num := bitFloat64(0xbfec007fa1f72594)
	num = math.FMA(z, num, bitFloat64(0xc03028545b6b807a))
	num = math.FMA(z, num, bitFloat64(0xc052c08c36880273))
	num = math.FMA(z, num, bitFloat64(0xc05eb8bf2d05ba25))
	num = math.FMA(z, num, bitFloat64(0xc0503669fd28ec8e))
	den := z + bitFloat64(0x4038dbc45b14603c)
	den = math.FMA(z, den, bitFloat64(0x4064a0dd43b8fa25))
	den = math.FMA(z, den, bitFloat64(0x407b0e18d2e2be3b))
	den = math.FMA(z, den, bitFloat64(0x407e563f13b049ea))
	den = math.FMA(z, den, bitFloat64(0x4068519efbbd62ec))
	z1 := math.FMA(xx, z*(num/den), xx)
	if flag2 {
		z1 += bitFloat64(0x3c81a62633145c07)
	}
	if !flag1 {
		z1 += bitFloat64(0x3c91a62633145c07)
	}
	return yy + z1
}

// AsinF32 / AcosF32 / AtanF32 / Atan2F32 逐 lane 计算反三角。
func AsinF32(dst, a []float32) {
	n := minLen(dst, a)
	for i := 0; i < n; i++ {
		dst[i] = asinScalarF32(a[i])
	}
}

func AcosF32(dst, a []float32) {
	n := minLen(dst, a)
	for i := 0; i < n; i++ {
		dst[i] = acosScalarF32(a[i])
	}
}

func AtanF32(dst, a []float32) {
	n := minLen(dst, a)
	for i := 0; i < n; i++ {
		x := abs32(a[i])
		v := kernelAtanF32(x, 1/x)
		dst[i] = math.Float32frombits(math.Float32bits(v) ^ (math.Float32bits(a[i]) & 0x80000000))
	}
}

func signnz32(x float32) float32 {
	if math.IsNaN(float64(x)) {
		return bitFloat32(0xffffffff)
	}
	return math.Float32frombits((math.Float32bits(x) & 0x80000000) | 0x3f800000)
}

func Atan2F32(dst, y, x []float32) {
	n := minN(len(dst), len(y), len(x))
	for i := 0; i < n; i++ {
		var q float32
		if y[i] != 0 {
			q = abs32(y[i] / x[i])
		}
		z := kernelAtanF32(q, 1/q)
		base := z
		if signnz32(x[i]) <= 0 {
			base = math.Float32frombits(0x40490fdb) - z
		}
		dst[i] = base * signnz32(y[i])
	}
}

// AsinF64 / AcosF64 / AtanF64 / Atan2F64 逐 lane 计算反三角。
func AsinF64(dst, a []float64) {
	n := minLen(dst, a)
	for i := 0; i < n; i++ {
		dst[i] = asinScalarF64(a[i])
	}
}

func AcosF64(dst, a []float64) {
	n := minLen(dst, a)
	for i := 0; i < n; i++ {
		dst[i] = acosScalarF64(a[i])
	}
}

func AtanF64(dst, a []float64) {
	n := minLen(dst, a)
	for i := 0; i < n; i++ {
		x := math.Abs(a[i])
		v := kernelAtanF64(x, 1/x)
		dst[i] = math.Float64frombits(math.Float64bits(v) ^ (math.Float64bits(a[i]) & 0x8000000000000000))
	}
}

func signnz64(x float64) float64 {
	if math.IsNaN(x) {
		return bitFloat64(0xffffffffffffffff)
	}
	return math.Float64frombits((math.Float64bits(x) & 0x8000000000000000) | 0x3ff0000000000000)
}

func Atan2F64(dst, y, x []float64) {
	n := minN(len(dst), len(y), len(x))
	for i := 0; i < n; i++ {
		var q float64
		if y[i] != 0 {
			q = math.Abs(y[i] / x[i])
		}
		z := kernelAtanF64(q, 1/q)
		base := z
		if signnz64(x[i]) <= 0 {
			base = math.Float64frombits(0x400921fb54442d18) - z
		}
		dst[i] = base * signnz64(y[i])
	}
}

func sinScalarFromF64(a, xr, n float64) float64 {
	tmp := 0.0
	if n >= 2 {
		tmp = 1
	}
	swap := math.FMA(-2, tmp, n)
	z := xr * xr
	se := sinEvalF64Scalar(z, xr)
	ce := cosEvalF64Scalar(z)
	z1 := se
	if swap != 0 {
		z1 = ce
	}
	sign := math.Float64bits(a) & 0x8000000000000000
	if tmp != 0 {
		sign ^= 0x8000000000000000
	}
	return math.Float64frombits(math.Float64bits(z1) ^ sign)
}

func cosScalarFromF64(a, xr, n float64) float64 {
	tmp := 0.0
	if n >= 2 {
		tmp = 1
	}
	swap := math.FMA(-2, tmp, n)
	z := xr * xr
	se := sinEvalF64Scalar(z, xr)
	ce := cosEvalF64Scalar(z)
	z1 := ce
	if swap != 0 {
		z1 = se
	}
	var sign uint64
	if math.Float64bits(swap)^math.Float64bits(tmp) != 0 {
		sign = 0x8000000000000000
	}
	return math.Float64frombits(math.Float64bits(z1) ^ sign)
}

func tanScalarFromF64(a, xr, n float64) float64 {
	tmp := 0.0
	if n >= 2 {
		tmp = 1
	}
	swap := math.FMA(-2, tmp, n)
	y := tancotEvalF64(xr)
	res := y
	if swap != 0 {
		res = -1 / y
	}
	return math.Float64frombits(math.Float64bits(res) ^ (math.Float64bits(a) & 0x8000000000000000))
}
