// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT
//go:build amd64

package simd

import (
	"os"
	"sync"
)

//go:noescape
func cpuidex(leaf, sub uint32, regs *[4]uint32)

//go:noescape
func xgetbv(index uint32) (lo, hi uint32)

var (
	cpuOnce sync.Once
	avx2OK  bool
)

// avx2 报告本机是否支持 AVX2 + FMA。
//
// 首次调用做 CPUID 与 XGETBV：CPUID 说支持只代表 CPU 会执行，还要看内核是否已启用
// XSAVE 的 YMM 状态（XCR0 的位 1、位 2），否则执行 AVX 指令仍是非法指令。
//
// 环境变量 `debug_no_avx2` 非空时直接判为不支持，用来让整套用例走 Go 兜底；
// 结果同样只算一次。
func avx2() bool {
	cpuOnce.Do(func() {
		if os.Getenv("debug_no_avx2") != "" {
			avx2OK = false
			return
		}
		avx2OK = detectAVX2()
	})
	return avx2OK
}

// nativeTrig 报告 f32 / f64 三角求值是否走 AVX2 汇编核。
func nativeTrig() bool { return avx2() }

// detectAVX2 按 CPUID 叶 1（OSXSAVE / AVX / FMA）、叶 7（AVX2）与 XCR0 判定。
func detectAVX2() bool {
	var regs [4]uint32
	cpuidex(0, 0, &regs)
	if regs[0] < 7 {
		return false
	}
	cpuidex(1, 0, &regs)
	const osxsave, avx, fma = 1 << 27, 1 << 28, 1 << 12
	if regs[2]&(osxsave|avx) != osxsave|avx || regs[2]&fma == 0 {
		return false
	}
	if lo, _ := xgetbv(0); lo&0x6 != 0x6 {
		return false
	}
	cpuidex(7, 0, &regs)
	const avx2Bit = 1 << 5
	return regs[1]&avx2Bit != 0
}
