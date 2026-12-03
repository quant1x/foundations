// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//go:build amd64.v3

#include "textflag.h"

TEXT ·addF32(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VADDPS  (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	RET

TEXT ·subF32(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VSUBPS  (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	RET

TEXT ·mulF32(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VMULPS  (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	RET

TEXT ·divF32(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VDIVPS  (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	RET

TEXT ·fmaF32(SB), NOSPLIT, $0-40
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ c+24(FP), SI
	MOVQ n+32(FP), DX
	JMP  test
loop:
	VMOVUPS  (SI), Y0
	VMOVUPS  (BX), Y1
	VFMADD231PS (CX), Y1, Y0
	VMOVUPS  Y0, (AX)
	ADDQ     $32, BX
	ADDQ     $32, CX
	ADDQ     $32, SI
	ADDQ     $32, AX
	SUBQ     $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	RET

TEXT ·sqrtF32(SB), NOSPLIT, $0-24
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ n+16(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VSQRTPS Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, AX
	SUBQ    $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	RET

TEXT ·rsqrtF32(SB), NOSPLIT, $0-24
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ n+16(FP), DX
	JMP  test
loop:
	VMOVUPS  (BX), Y0
	VRSQRTPS Y0, Y0
	VMOVUPS  Y0, (AX)
	ADDQ     $32, BX
	ADDQ     $32, AX
	SUBQ     $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	RET

TEXT ·rcpF32(SB), NOSPLIT, $0-24
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ n+16(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VRCPPS  Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, AX
	SUBQ    $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	RET
