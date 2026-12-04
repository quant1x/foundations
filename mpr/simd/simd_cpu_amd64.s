// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT
//go:build amd64

#include "textflag.h"

// func cpuidex(leaf, sub uint32, regs *[4]uint32)
TEXT ·cpuidex(SB), NOSPLIT, $0-16
	MOVL leaf+0(FP), AX
	MOVL sub+4(FP), CX
	CPUID
	MOVQ regs+8(FP), R8
	MOVL AX, 0(R8)
	MOVL BX, 4(R8)
	MOVL CX, 8(R8)
	MOVL DX, 12(R8)
	RET

// func xgetbv(index uint32) (lo, hi uint32)
TEXT ·xgetbv(SB), NOSPLIT, $0-16
	MOVL index+0(FP), CX
	XGETBV
	MOVL AX, lo+8(FP)
	MOVL DX, hi+12(FP)
	RET
