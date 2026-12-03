// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT
//go:build amd64.v3

#include "textflag.h"

DATA ·oneF64+0(SB)/8, $0x3ff0000000000000
DATA ·oneF64+8(SB)/8, $0x3ff0000000000000
DATA ·oneF64+16(SB)/8, $0x3ff0000000000000
DATA ·oneF64+24(SB)/8, $0x3ff0000000000000
GLOBL ·oneF64(SB), RODATA, $32

DATA ·absMaskF32+0(SB)/4, $0x7fffffff
DATA ·absMaskF32+4(SB)/4, $0x7fffffff
DATA ·absMaskF32+8(SB)/4, $0x7fffffff
DATA ·absMaskF32+12(SB)/4, $0x7fffffff
DATA ·absMaskF32+16(SB)/4, $0x7fffffff
DATA ·absMaskF32+20(SB)/4, $0x7fffffff
DATA ·absMaskF32+24(SB)/4, $0x7fffffff
DATA ·absMaskF32+28(SB)/4, $0x7fffffff
GLOBL ·absMaskF32(SB), RODATA, $32

DATA ·signMaskF32+0(SB)/4, $0x80000000
DATA ·signMaskF32+4(SB)/4, $0x80000000
DATA ·signMaskF32+8(SB)/4, $0x80000000
DATA ·signMaskF32+12(SB)/4, $0x80000000
DATA ·signMaskF32+16(SB)/4, $0x80000000
DATA ·signMaskF32+20(SB)/4, $0x80000000
DATA ·signMaskF32+24(SB)/4, $0x80000000
DATA ·signMaskF32+28(SB)/4, $0x80000000
GLOBL ·signMaskF32(SB), RODATA, $32

DATA ·absMaskF64+0(SB)/8, $0x7fffffffffffffff
DATA ·absMaskF64+8(SB)/8, $0x7fffffffffffffff
DATA ·absMaskF64+16(SB)/8, $0x7fffffffffffffff
DATA ·absMaskF64+24(SB)/8, $0x7fffffffffffffff
GLOBL ·absMaskF64(SB), RODATA, $32

DATA ·signMaskF64+0(SB)/8, $0x8000000000000000
DATA ·signMaskF64+8(SB)/8, $0x8000000000000000
DATA ·signMaskF64+16(SB)/8, $0x8000000000000000
DATA ·signMaskF64+24(SB)/8, $0x8000000000000000
GLOBL ·signMaskF64(SB), RODATA, $32

DATA ·laneMaskF32+0(SB)/4, $7
DATA ·laneMaskF32+4(SB)/4, $7
DATA ·laneMaskF32+8(SB)/4, $7
DATA ·laneMaskF32+12(SB)/4, $7
DATA ·laneMaskF32+16(SB)/4, $7
DATA ·laneMaskF32+20(SB)/4, $7
DATA ·laneMaskF32+24(SB)/4, $7
DATA ·laneMaskF32+28(SB)/4, $7
GLOBL ·laneMaskF32(SB), RODATA, $32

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
	VZEROUPPER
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
	VZEROUPPER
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
	VZEROUPPER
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
	VZEROUPPER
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
	VZEROUPPER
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
	VZEROUPPER
	RET

TEXT ·rsqrtF32(SB), NOSPLIT, $0-24
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ n+16(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VRSQRTPS Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, AX
	SUBQ    $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	VZEROUPPER
	RET

TEXT ·rcpF32(SB), NOSPLIT, $0-24
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ n+16(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VRCPPS Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, AX
	SUBQ    $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	VZEROUPPER
	RET

TEXT ·minF32(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (CX), Y0
	VMINPS  (BX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	VZEROUPPER
	RET

TEXT ·maxF32(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (CX), Y0
	VMAXPS  (BX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	VZEROUPPER
	RET

TEXT ·addF64(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VADDPD  (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $4, DX
test:
	CMPQ DX, $4
	JGE  loop
	VZEROUPPER
	RET

TEXT ·subF64(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VSUBPD  (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $4, DX
test:
	CMPQ DX, $4
	JGE  loop
	VZEROUPPER
	RET

TEXT ·mulF64(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VMULPD  (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $4, DX
test:
	CMPQ DX, $4
	JGE  loop
	VZEROUPPER
	RET

TEXT ·divF64(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VDIVPD  (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $4, DX
test:
	CMPQ DX, $4
	JGE  loop
	VZEROUPPER
	RET

TEXT ·fmaF64(SB), NOSPLIT, $0-40
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ c+24(FP), SI
	MOVQ n+32(FP), DX
	JMP  test
loop:
	VMOVUPS  (SI), Y0
	VMOVUPS  (BX), Y1
	VFMADD231PD (CX), Y1, Y0
	VMOVUPS  Y0, (AX)
	ADDQ     $32, BX
	ADDQ     $32, CX
	ADDQ     $32, SI
	ADDQ     $32, AX
	SUBQ     $4, DX
test:
	CMPQ DX, $4
	JGE  loop
	VZEROUPPER
	RET

TEXT ·sqrtF64(SB), NOSPLIT, $0-24
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ n+16(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VSQRTPD Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, AX
	SUBQ    $4, DX
test:
	CMPQ DX, $4
	JGE  loop
	VZEROUPPER
	RET

TEXT ·rsqrtF64(SB), NOSPLIT, $0-24
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ n+16(FP), DX
	JMP  test
loop:
	VMOVUPD  (BX), Y0
	VSQRTPD  Y0, Y0
	VMOVUPD  ·oneF64(SB), Y1
	VDIVPD   Y0, Y1, Y0
	VMOVUPD  Y0, (AX)
	ADDQ     $32, BX
	ADDQ     $32, AX
	SUBQ     $4, DX
test:
	CMPQ DX, $4
	JGE  loop
	VZEROUPPER
	RET

TEXT ·rcpF64(SB), NOSPLIT, $0-24
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ n+16(FP), DX
	JMP  test
loop:
	VMOVUPD  (BX), Y0
	VMOVUPD  ·oneF64(SB), Y1
	VDIVPD   Y0, Y1, Y0
	VMOVUPD  Y0, (AX)
	ADDQ     $32, BX
	ADDQ     $32, AX
	SUBQ     $4, DX
test:
	CMPQ DX, $4
	JGE  loop
	VZEROUPPER
	RET

TEXT ·minF64(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (CX), Y0
	VMINPD  (BX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $4, DX
test:
	CMPQ DX, $4
	JGE  loop
	VZEROUPPER
	RET

TEXT ·maxF64(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (CX), Y0
	VMAXPD  (BX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $4, DX
test:
	CMPQ DX, $4
	JGE  loop
	VZEROUPPER
	RET

TEXT ·addI8(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VPADDB  (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $32, DX
test:
	CMPQ DX, $32
	JGE  loop
	VZEROUPPER
	RET

TEXT ·subI8(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VPSUBB  (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $32, DX
test:
	CMPQ DX, $32
	JGE  loop
	VZEROUPPER
	RET

TEXT ·minI8(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (CX), Y0
	VPMINSB  (BX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $32, DX
test:
	CMPQ DX, $32
	JGE  loop
	VZEROUPPER
	RET

TEXT ·maxI8(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (CX), Y0
	VPMAXSB  (BX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $32, DX
test:
	CMPQ DX, $32
	JGE  loop
	VZEROUPPER
	RET

TEXT ·addU8(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VPADDB  (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $32, DX
test:
	CMPQ DX, $32
	JGE  loop
	VZEROUPPER
	RET

TEXT ·subU8(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VPSUBB  (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $32, DX
test:
	CMPQ DX, $32
	JGE  loop
	VZEROUPPER
	RET

TEXT ·minU8(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (CX), Y0
	VPMINUB  (BX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $32, DX
test:
	CMPQ DX, $32
	JGE  loop
	VZEROUPPER
	RET

TEXT ·maxU8(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (CX), Y0
	VPMAXUB  (BX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $32, DX
test:
	CMPQ DX, $32
	JGE  loop
	VZEROUPPER
	RET

TEXT ·addI16(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VPADDW  (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $16, DX
test:
	CMPQ DX, $16
	JGE  loop
	VZEROUPPER
	RET

TEXT ·subI16(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VPSUBW  (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $16, DX
test:
	CMPQ DX, $16
	JGE  loop
	VZEROUPPER
	RET

TEXT ·mulI16(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VPMULLW  (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $16, DX
test:
	CMPQ DX, $16
	JGE  loop
	VZEROUPPER
	RET

TEXT ·minI16(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (CX), Y0
	VPMINSW  (BX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $16, DX
test:
	CMPQ DX, $16
	JGE  loop
	VZEROUPPER
	RET

TEXT ·maxI16(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (CX), Y0
	VPMAXSW  (BX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $16, DX
test:
	CMPQ DX, $16
	JGE  loop
	VZEROUPPER
	RET

TEXT ·addU16(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VPADDW  (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $16, DX
test:
	CMPQ DX, $16
	JGE  loop
	VZEROUPPER
	RET

TEXT ·subU16(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VPSUBW  (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $16, DX
test:
	CMPQ DX, $16
	JGE  loop
	VZEROUPPER
	RET

TEXT ·mulU16(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VPMULLW  (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $16, DX
test:
	CMPQ DX, $16
	JGE  loop
	VZEROUPPER
	RET

TEXT ·minU16(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (CX), Y0
	VPMINUW  (BX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $16, DX
test:
	CMPQ DX, $16
	JGE  loop
	VZEROUPPER
	RET

TEXT ·maxU16(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (CX), Y0
	VPMAXUW  (BX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $16, DX
test:
	CMPQ DX, $16
	JGE  loop
	VZEROUPPER
	RET

TEXT ·addI32(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VPADDD  (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	VZEROUPPER
	RET

TEXT ·subI32(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VPSUBD  (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	VZEROUPPER
	RET

TEXT ·mulI32(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VPMULLD  (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	VZEROUPPER
	RET

TEXT ·minI32(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (CX), Y0
	VPMINSD  (BX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	VZEROUPPER
	RET

TEXT ·maxI32(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (CX), Y0
	VPMAXSD  (BX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	VZEROUPPER
	RET

TEXT ·addU32(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VPADDD  (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	VZEROUPPER
	RET

TEXT ·subU32(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VPSUBD  (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	VZEROUPPER
	RET

TEXT ·mulU32(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VPMULLD  (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	VZEROUPPER
	RET

TEXT ·minU32(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (CX), Y0
	VPMINUD  (BX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	VZEROUPPER
	RET

TEXT ·maxU32(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (CX), Y0
	VPMAXUD  (BX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	VZEROUPPER
	RET

TEXT ·addI64(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VPADDQ  (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $4, DX
test:
	CMPQ DX, $4
	JGE  loop
	VZEROUPPER
	RET

TEXT ·subI64(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VPSUBQ  (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $4, DX
test:
	CMPQ DX, $4
	JGE  loop
	VZEROUPPER
	RET

TEXT ·addU64(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VPADDQ  (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $4, DX
test:
	CMPQ DX, $4
	JGE  loop
	VZEROUPPER
	RET

TEXT ·subU64(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VPSUBQ  (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $4, DX
test:
	CMPQ DX, $4
	JGE  loop
	VZEROUPPER
	RET

TEXT ·reduceAddF32(SB), NOSPLIT, $0-20
	MOVQ a+0(FP), BX
	MOVQ n+8(FP), DX
	VXORPS Y0, Y0, Y0
	JMP  test
loop:
	VADDPS (BX), Y0, Y0
	ADDQ   $32, BX
	SUBQ   $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	VEXTRACTF128 $1, Y0, X1
	VADDPS X1, X0, X0
	VSHUFPS $0x4E, X0, X0, X1
	VADDPS X1, X0, X0
	VSHUFPS $0x01, X0, X0, X1
	VADDSS X1, X0, X0
	VMOVSS X0, ret+16(FP)
	VZEROUPPER
	RET

TEXT ·reduceAddF64(SB), NOSPLIT, $0-24
	MOVQ a+0(FP), BX
	MOVQ n+8(FP), DX
	VXORPD Y0, Y0, Y0
	JMP  test
loop:
	VADDPD (BX), Y0, Y0
	ADDQ   $32, BX
	SUBQ   $4, DX
test:
	CMPQ DX, $4
	JGE  loop
	VEXTRACTF128 $1, Y0, X1
	VADDPD X1, X0, X0
	VUNPCKHPD X0, X0, X1
	VADDSD X1, X0, X0
	VMOVSD X0, ret+16(FP)
	VZEROUPPER
	RET

TEXT ·absF32(SB), NOSPLIT, $0-24
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ n+16(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VANDPS ·absMaskF32(SB), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, AX
	SUBQ    $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	VZEROUPPER
	RET

TEXT ·negF32(SB), NOSPLIT, $0-24
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ n+16(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VXORPS ·signMaskF32(SB), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, AX
	SUBQ    $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	VZEROUPPER
	RET

TEXT ·absF64(SB), NOSPLIT, $0-24
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ n+16(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VANDPD ·absMaskF64(SB), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, AX
	SUBQ    $4, DX
test:
	CMPQ DX, $4
	JGE  loop
	VZEROUPPER
	RET

TEXT ·negF64(SB), NOSPLIT, $0-24
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ n+16(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VXORPD ·signMaskF64(SB), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, AX
	SUBQ    $4, DX
test:
	CMPQ DX, $4
	JGE  loop
	VZEROUPPER
	RET

TEXT ·cmpEqF32(SB), NOSPLIT, $0-32
	MOVQ mask+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VCMPPS $0, (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	VZEROUPPER
	RET

TEXT ·cmpNeF32(SB), NOSPLIT, $0-32
	MOVQ mask+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VCMPPS $4, (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	VZEROUPPER
	RET

TEXT ·cmpLtF32(SB), NOSPLIT, $0-32
	MOVQ mask+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VCMPPS $1, (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	VZEROUPPER
	RET

TEXT ·cmpLeF32(SB), NOSPLIT, $0-32
	MOVQ mask+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VCMPPS $2, (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	VZEROUPPER
	RET

TEXT ·cmpGtF32(SB), NOSPLIT, $0-32
	MOVQ mask+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (CX), Y0
	VCMPPS $1, (BX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	VZEROUPPER
	RET

TEXT ·cmpGeF32(SB), NOSPLIT, $0-32
	MOVQ mask+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (CX), Y0
	VCMPPS $2, (BX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	VZEROUPPER
	RET

TEXT ·cmpEqF64(SB), NOSPLIT, $0-32
	MOVQ mask+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VCMPPD $0, (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $4, DX
test:
	CMPQ DX, $4
	JGE  loop
	VZEROUPPER
	RET

TEXT ·cmpNeF64(SB), NOSPLIT, $0-32
	MOVQ mask+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VCMPPD $4, (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $4, DX
test:
	CMPQ DX, $4
	JGE  loop
	VZEROUPPER
	RET

TEXT ·cmpLtF64(SB), NOSPLIT, $0-32
	MOVQ mask+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VCMPPD $1, (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $4, DX
test:
	CMPQ DX, $4
	JGE  loop
	VZEROUPPER
	RET

TEXT ·cmpLeF64(SB), NOSPLIT, $0-32
	MOVQ mask+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VCMPPD $2, (CX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $4, DX
test:
	CMPQ DX, $4
	JGE  loop
	VZEROUPPER
	RET

TEXT ·cmpGtF64(SB), NOSPLIT, $0-32
	MOVQ mask+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (CX), Y0
	VCMPPD $1, (BX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $4, DX
test:
	CMPQ DX, $4
	JGE  loop
	VZEROUPPER
	RET

TEXT ·cmpGeF64(SB), NOSPLIT, $0-32
	MOVQ mask+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ n+24(FP), DX
	JMP  test
loop:
	VMOVUPS (CX), Y0
	VCMPPD $2, (BX), Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, AX
	SUBQ    $4, DX
test:
	CMPQ DX, $4
	JGE  loop
	VZEROUPPER
	RET

TEXT ·selectF32(SB), NOSPLIT, $0-40
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ mask+24(FP), SI
	MOVQ n+32(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VMOVUPS (CX), Y1
	VMOVUPS (SI), Y2
	VBLENDVPS Y2, Y0, Y1, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, SI
	ADDQ    $32, AX
	SUBQ    $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	VZEROUPPER
	RET

TEXT ·selectF64(SB), NOSPLIT, $0-40
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ b+16(FP), CX
	MOVQ mask+24(FP), SI
	MOVQ n+32(FP), DX
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VMOVUPS (CX), Y1
	VMOVUPS (SI), Y2
	VBLENDVPD Y2, Y0, Y1, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, SI
	ADDQ    $32, AX
	SUBQ    $4, DX
test:
	CMPQ DX, $4
	JGE  loop
	VZEROUPPER
	RET

TEXT ·toInt32(SB), NOSPLIT, $0-24
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ n+16(FP), DX
	JMP  test
loop:
	VMOVUPS  (BX), Y0
	VCVTTPS2DQ Y0, Y0
	VMOVUPS  Y0, (AX)
	ADDQ     $32, BX
	ADDQ     $32, AX
	SUBQ     $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	VZEROUPPER
	RET

TEXT ·toFloat32(SB), NOSPLIT, $0-24
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ n+16(FP), DX
	JMP  test
loop:
	VMOVUPS  (BX), Y0
	VCVTDQ2PS Y0, Y0
	VMOVUPS  Y0, (AX)
	ADDQ     $32, BX
	ADDQ     $32, AX
	SUBQ     $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	VZEROUPPER
	RET

TEXT ·widenF32(SB), NOSPLIT, $0-24
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ n+16(FP), DX
	JMP  test
loop:
	VMOVUPS  (BX), X0
	VCVTPS2PD X0, Y0
	VMOVUPS  Y0, (AX)
	ADDQ     $16, BX
	ADDQ     $32, AX
	SUBQ     $4, DX
test:
	CMPQ DX, $4
	JGE  loop
	VZEROUPPER
	RET

TEXT ·narrowF64(SB), NOSPLIT, $0-24
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ n+16(FP), DX
	JMP  test
loop:
	VMOVUPS   (BX), Y0
	VCVTPD2PSY Y0, X1
	VMOVUPS   X1, (AX)
	ADDQ      $32, BX
	ADDQ      $16, AX
	SUBQ      $4, DX
test:
	CMPQ DX, $4
	JGE  loop
	VZEROUPPER
	RET

TEXT ·swizzleF32(SB), NOSPLIT, $0-32
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ idx+16(FP), CX
	MOVQ n+24(FP), DX
	VMOVUPS (CX), Y1
	VPAND   ·laneMaskF32(SB), Y1, Y1
	JMP  test
loop:
	VMOVUPS (BX), Y0
	VPERMPS Y0, Y1, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, AX
	SUBQ    $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	VZEROUPPER
	RET

TEXT ·clipF32(SB), NOSPLIT, $0-40
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ lo+16(FP), CX
	MOVQ hi+24(FP), DI
	MOVQ n+32(FP), DX
	JMP  test
loop:
	VMOVUPS (CX), Y0
	VMAXPS (BX), Y0, Y0
	VMOVUPS (DI), Y1
	VMINPS Y1, Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, DI
	ADDQ    $32, AX
	SUBQ    $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	VZEROUPPER
	RET

TEXT ·clipF64(SB), NOSPLIT, $0-40
	MOVQ dst+0(FP), AX
	MOVQ a+8(FP), BX
	MOVQ lo+16(FP), CX
	MOVQ hi+24(FP), DI
	MOVQ n+32(FP), DX
	JMP  test
loop:
	VMOVUPS (CX), Y0
	VMAXPD (BX), Y0, Y0
	VMOVUPS (DI), Y1
	VMINPD Y1, Y0, Y0
	VMOVUPS Y0, (AX)
	ADDQ    $32, BX
	ADDQ    $32, CX
	ADDQ    $32, DI
	ADDQ    $32, AX
	SUBQ    $4, DX
test:
	CMPQ DX, $4
	JGE  loop
	VZEROUPPER
	RET

TEXT ·dotF32(SB), NOSPLIT, $0-28
	MOVQ a+0(FP), BX
	MOVQ b+8(FP), CX
	MOVQ n+16(FP), DX
	VXORPS Y0, Y0, Y0
	JMP  test
loop:
	VMOVUPS  (BX), Y1
	VFMADD231PS (CX), Y1, Y0
	ADDQ     $32, BX
	ADDQ     $32, CX
	SUBQ     $8, DX
test:
	CMPQ DX, $8
	JGE  loop
	VEXTRACTF128 $1, Y0, X1
	VADDPS X1, X0, X0
	VSHUFPS $0x4E, X0, X0, X1
	VADDPS X1, X0, X0
	VSHUFPS $0x01, X0, X0, X1
	VADDSS X1, X0, X0
	VMOVSS X0, ret+24(FP)
	VZEROUPPER
	RET

TEXT ·dotF64(SB), NOSPLIT, $0-32
	MOVQ a+0(FP), BX
	MOVQ b+8(FP), CX
	MOVQ n+16(FP), DX
	VXORPS Y0, Y0, Y0
	JMP  test
loop:
	VMOVUPS  (BX), Y1
	VFMADD231PD (CX), Y1, Y0
	ADDQ     $32, BX
	ADDQ     $32, CX
	SUBQ     $4, DX
test:
	CMPQ DX, $4
	JGE  loop
	VEXTRACTF128 $1, Y0, X1
	VADDPD X1, X0, X0
	VUNPCKHPD X0, X0, X1
	VADDSD X1, X0, X0
	VMOVSD X0, ret+24(FP)
	VZEROUPPER
	RET
