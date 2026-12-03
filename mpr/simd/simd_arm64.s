// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT
//go:build arm64

#include "textflag.h"

DATA ·swzMask7+0(SB)/4, $0x00000007
DATA ·swzMask7+4(SB)/4, $0x00000007
DATA ·swzMask7+8(SB)/4, $0x00000007
DATA ·swzMask7+12(SB)/4, $0x00000007
GLOBL ·swzMask7(SB), RODATA, $16

DATA ·swzRep+0(SB)/4, $0x01010101
DATA ·swzRep+4(SB)/4, $0x01010101
DATA ·swzRep+8(SB)/4, $0x01010101
DATA ·swzRep+12(SB)/4, $0x01010101
GLOBL ·swzRep(SB), RODATA, $16

DATA ·swzByteOff+0(SB)/8, $0x0302010003020100
DATA ·swzByteOff+8(SB)/8, $0x0302010003020100
GLOBL ·swzByteOff(SB), RODATA, $16

// arm64 的 NEON 核: f32 / f64 的加减乘除、FMA、开方、最值、归约、绝对值与取负。
// 语义与 amd64 汇编核一致; 调用方只传 lane 宽度的整数倍长度。
// min / max 用 FCMGT + BSL 拼出 xsimd 的「NaN 或相等取第一个参数」, 不用 FMIN / FMAX。

TEXT ·addF32(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.S4]
	VLD1 (R2), [V1.S4]
	VFADD V1.S4, V0.S4, V0.S4
	VST1 [V0.S4], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $4, R3
	CBNZ R3, loop
done:
	RET

TEXT ·subF32(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.S4]
	VLD1 (R2), [V1.S4]
	VFSUB V1.S4, V0.S4, V0.S4
	VST1 [V0.S4], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $4, R3
	CBNZ R3, loop
done:
	RET

TEXT ·mulF32(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.S4]
	VLD1 (R2), [V1.S4]
	VFMUL V1.S4, V0.S4, V0.S4
	VST1 [V0.S4], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $4, R3
	CBNZ R3, loop
done:
	RET

TEXT ·divF32(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.S4]
	VLD1 (R2), [V1.S4]
	VFDIV V1.S4, V0.S4, V0.S4
	VST1 [V0.S4], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $4, R3
	CBNZ R3, loop
done:
	RET

TEXT ·fmaF32(SB), NOSPLIT, $0-40
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD c+24(FP), R3
	MOVD n+32(FP), R4
	CBZ  R4, done
loop:
	VLD1 (R1), [V0.S4]
	VLD1 (R2), [V1.S4]
	VLD1 (R3), [V2.S4]
	VFMLA V1.S4, V0.S4, V2.S4
	VST1 [V2.S4], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R3
	ADD  $16, R0
	SUB  $4, R4
	CBNZ R4, loop
done:
	RET

TEXT ·sqrtF32(SB), NOSPLIT, $0-24
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD n+16(FP), R2
	CBZ  R2, done
loop:
	VLD1   (R1), [V0.S4]
	VFSQRT V0.S4, V0.S4
	VST1   [V0.S4], (R0)
	ADD    $16, R1
	ADD    $16, R0
	SUB    $4, R2
	CBNZ   R2, loop
done:
	RET

TEXT ·minF32(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1   (R1), [V0.S4]
	VLD1   (R2), [V1.S4]
	VFCMGT V1.S4, V0.S4, V2.S4
	VBSL   V0.B16, V1.B16, V2.B16
	VST1   [V2.S4], (R0)
	ADD    $16, R1
	ADD    $16, R2
	ADD    $16, R0
	SUB    $4, R3
	CBNZ   R3, loop
done:
	RET

TEXT ·maxF32(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1   (R1), [V0.S4]
	VLD1   (R2), [V1.S4]
	VFCMGT V0.S4, V1.S4, V2.S4
	VBSL   V0.B16, V1.B16, V2.B16
	VST1   [V2.S4], (R0)
	ADD    $16, R1
	ADD    $16, R2
	ADD    $16, R0
	SUB    $4, R3
	CBNZ   R3, loop
done:
	RET

TEXT ·absF32(SB), NOSPLIT, $0-24
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD n+16(FP), R2
	CBZ  R2, done
loop:
	VLD1 (R1), [V0.S4]
	VFABS V0.S4, V0.S4
	VST1 [V0.S4], (R0)
	ADD  $16, R1
	ADD  $16, R0
	SUB  $4, R2
	CBNZ R2, loop
done:
	RET

TEXT ·negF32(SB), NOSPLIT, $0-24
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD n+16(FP), R2
	CBZ  R2, done
loop:
	VLD1 (R1), [V0.S4]
	VFNEG V0.S4, V0.S4
	VST1 [V0.S4], (R0)
	ADD  $16, R1
	ADD  $16, R0
	SUB  $4, R2
	CBNZ R2, loop
done:
	RET

TEXT ·reduceAddF32(SB), NOSPLIT, $0-20
	MOVD a+0(FP), R1
	MOVD n+8(FP), R2
	VEOR V0.B16, V0.B16, V0.B16
	VEOR V1.B16, V1.B16, V1.B16
	CBZ  R2, hsum
loop:
	VLD1 (R1), [V2.S4, V3.S4]
	VFADD V2.S4, V0.S4, V0.S4
	VFADD V3.S4, V1.S4, V1.S4
	ADD  $32, R1
	SUB  $8, R2
	CBNZ R2, loop
hsum:
	VFADD V1.S4, V0.S4, V0.S4
	VEXT $8, V0.B16, V0.B16, V1.B16
	VFADD V1.S4, V0.S4, V0.S4
	VFADDP V0.S4, V0.S4, V0.S4
	FMOVS F0, ret+16(FP)
	RET

TEXT ·addF64(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.D2]
	VLD1 (R2), [V1.D2]
	VFADD V1.D2, V0.D2, V0.D2
	VST1 [V0.D2], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $2, R3
	CBNZ R3, loop
done:
	RET

TEXT ·subF64(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.D2]
	VLD1 (R2), [V1.D2]
	VFSUB V1.D2, V0.D2, V0.D2
	VST1 [V0.D2], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $2, R3
	CBNZ R3, loop
done:
	RET

TEXT ·mulF64(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.D2]
	VLD1 (R2), [V1.D2]
	VFMUL V1.D2, V0.D2, V0.D2
	VST1 [V0.D2], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $2, R3
	CBNZ R3, loop
done:
	RET

TEXT ·divF64(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.D2]
	VLD1 (R2), [V1.D2]
	VFDIV V1.D2, V0.D2, V0.D2
	VST1 [V0.D2], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $2, R3
	CBNZ R3, loop
done:
	RET

TEXT ·fmaF64(SB), NOSPLIT, $0-40
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD c+24(FP), R3
	MOVD n+32(FP), R4
	CBZ  R4, done
loop:
	VLD1 (R1), [V0.D2]
	VLD1 (R2), [V1.D2]
	VLD1 (R3), [V2.D2]
	VFMLA V1.D2, V0.D2, V2.D2
	VST1 [V2.D2], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R3
	ADD  $16, R0
	SUB  $2, R4
	CBNZ R4, loop
done:
	RET

TEXT ·sqrtF64(SB), NOSPLIT, $0-24
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD n+16(FP), R2
	CBZ  R2, done
loop:
	VLD1   (R1), [V0.D2]
	VFSQRT V0.D2, V0.D2
	VST1   [V0.D2], (R0)
	ADD    $16, R1
	ADD    $16, R0
	SUB    $2, R2
	CBNZ   R2, loop
done:
	RET

TEXT ·minF64(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1   (R1), [V0.D2]
	VLD1   (R2), [V1.D2]
	VFCMGT V1.D2, V0.D2, V2.D2
	VBSL   V0.B16, V1.B16, V2.B16
	VST1   [V2.D2], (R0)
	ADD    $16, R1
	ADD    $16, R2
	ADD    $16, R0
	SUB    $2, R3
	CBNZ   R3, loop
done:
	RET

TEXT ·maxF64(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1   (R1), [V0.D2]
	VLD1   (R2), [V1.D2]
	VFCMGT V0.D2, V1.D2, V2.D2
	VBSL   V0.B16, V1.B16, V2.B16
	VST1   [V2.D2], (R0)
	ADD    $16, R1
	ADD    $16, R2
	ADD    $16, R0
	SUB    $2, R3
	CBNZ   R3, loop
done:
	RET

TEXT ·absF64(SB), NOSPLIT, $0-24
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD n+16(FP), R2
	CBZ  R2, done
loop:
	VLD1 (R1), [V0.D2]
	VFABS V0.D2, V0.D2
	VST1 [V0.D2], (R0)
	ADD  $16, R1
	ADD  $16, R0
	SUB  $2, R2
	CBNZ R2, loop
done:
	RET

TEXT ·negF64(SB), NOSPLIT, $0-24
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD n+16(FP), R2
	CBZ  R2, done
loop:
	VLD1 (R1), [V0.D2]
	VFNEG V0.D2, V0.D2
	VST1 [V0.D2], (R0)
	ADD  $16, R1
	ADD  $16, R0
	SUB  $2, R2
	CBNZ R2, loop
done:
	RET

TEXT ·reduceAddF64(SB), NOSPLIT, $0-24
	MOVD a+0(FP), R1
	MOVD n+8(FP), R2
	VEOR V0.B16, V0.B16, V0.B16
	VEOR V1.B16, V1.B16, V1.B16
	CBZ  R2, hsum
loop:
	VLD1 (R1), [V2.D2, V3.D2]
	VFADD V2.D2, V0.D2, V0.D2
	VFADD V3.D2, V1.D2, V1.D2
	ADD  $32, R1
	SUB  $4, R2
	CBNZ R2, loop
hsum:
	VFADD  V1.D2, V0.D2, V0.D2
	VFADDP V0.D2, V0.D2, V0.D2
	FMOVD F0, ret+16(FP)
	RET
TEXT ·addI8(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.B16]
	VLD1 (R2), [V1.B16]
	VADD V1.B16, V0.B16, V0.B16
	VST1 [V0.B16], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $16, R3
	CBNZ R3, loop
done:
	RET

TEXT ·subI8(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.B16]
	VLD1 (R2), [V1.B16]
	VSUB V1.B16, V0.B16, V0.B16
	VST1 [V0.B16], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $16, R3
	CBNZ R3, loop
done:
	RET

TEXT ·minI8(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.B16]
	VLD1 (R2), [V1.B16]
	VCMGT V1.B16, V0.B16, V2.B16
	VBIT  V2.B16, V1.B16, V0.B16
	VST1 [V0.B16], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $16, R3
	CBNZ R3, loop
done:
	RET

TEXT ·maxI8(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.B16]
	VLD1 (R2), [V1.B16]
	VCMGT V0.B16, V1.B16, V2.B16
	VBIT  V2.B16, V1.B16, V0.B16
	VST1 [V0.B16], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $16, R3
	CBNZ R3, loop
done:
	RET

TEXT ·addU8(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.B16]
	VLD1 (R2), [V1.B16]
	VADD V1.B16, V0.B16, V0.B16
	VST1 [V0.B16], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $16, R3
	CBNZ R3, loop
done:
	RET

TEXT ·subU8(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.B16]
	VLD1 (R2), [V1.B16]
	VSUB V1.B16, V0.B16, V0.B16
	VST1 [V0.B16], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $16, R3
	CBNZ R3, loop
done:
	RET

TEXT ·minU8(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.B16]
	VLD1 (R2), [V1.B16]
	VUMIN V1.B16, V0.B16, V0.B16
	VST1 [V0.B16], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $16, R3
	CBNZ R3, loop
done:
	RET

TEXT ·maxU8(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.B16]
	VLD1 (R2), [V1.B16]
	VUMAX V1.B16, V0.B16, V0.B16
	VST1 [V0.B16], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $16, R3
	CBNZ R3, loop
done:
	RET

TEXT ·negI8(SB), NOSPLIT, $0-24
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD n+16(FP), R2
	CBZ  R2, done
loop:
	VLD1 (R1), [V0.B16]
	VNEG V0.B16, V0.B16
	VST1 [V0.B16], (R0)
	ADD  $16, R1
	ADD  $16, R0
	SUB  $16, R2
	CBNZ R2, loop
done:
	RET

TEXT ·negU8(SB), NOSPLIT, $0-24
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD n+16(FP), R2
	CBZ  R2, done
loop:
	VLD1 (R1), [V0.B16]
	VNEG V0.B16, V0.B16
	VST1 [V0.B16], (R0)
	ADD  $16, R1
	ADD  $16, R0
	SUB  $16, R2
	CBNZ R2, loop
done:
	RET

TEXT ·absIntI8(SB), NOSPLIT, $0-24
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD n+16(FP), R2
	CBZ  R2, done
loop:
	VLD1 (R1), [V0.B16]
	VABS V0.B16, V0.B16
	VST1 [V0.B16], (R0)
	ADD  $16, R1
	ADD  $16, R0
	SUB  $16, R2
	CBNZ R2, loop
done:
	RET

TEXT ·addI16(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.H8]
	VLD1 (R2), [V1.H8]
	VADD V1.H8, V0.H8, V0.H8
	VST1 [V0.H8], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $8, R3
	CBNZ R3, loop
done:
	RET

TEXT ·subI16(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.H8]
	VLD1 (R2), [V1.H8]
	VSUB V1.H8, V0.H8, V0.H8
	VST1 [V0.H8], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $8, R3
	CBNZ R3, loop
done:
	RET

TEXT ·mulI16(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.H8]
	VLD1 (R2), [V1.H8]
	VMUL V1.H8, V0.H8, V0.H8
	VST1 [V0.H8], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $8, R3
	CBNZ R3, loop
done:
	RET

TEXT ·minI16(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.H8]
	VLD1 (R2), [V1.H8]
	VCMGT V1.H8, V0.H8, V2.H8
	VBIT  V2.B16, V1.B16, V0.B16
	VST1 [V0.H8], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $8, R3
	CBNZ R3, loop
done:
	RET

TEXT ·maxI16(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.H8]
	VLD1 (R2), [V1.H8]
	VCMGT V0.H8, V1.H8, V2.H8
	VBIT  V2.B16, V1.B16, V0.B16
	VST1 [V0.H8], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $8, R3
	CBNZ R3, loop
done:
	RET

TEXT ·addU16(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.H8]
	VLD1 (R2), [V1.H8]
	VADD V1.H8, V0.H8, V0.H8
	VST1 [V0.H8], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $8, R3
	CBNZ R3, loop
done:
	RET

TEXT ·subU16(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.H8]
	VLD1 (R2), [V1.H8]
	VSUB V1.H8, V0.H8, V0.H8
	VST1 [V0.H8], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $8, R3
	CBNZ R3, loop
done:
	RET

TEXT ·mulU16(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.H8]
	VLD1 (R2), [V1.H8]
	VMUL V1.H8, V0.H8, V0.H8
	VST1 [V0.H8], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $8, R3
	CBNZ R3, loop
done:
	RET

TEXT ·minU16(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.H8]
	VLD1 (R2), [V1.H8]
	VUMIN V1.H8, V0.H8, V0.H8
	VST1 [V0.H8], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $8, R3
	CBNZ R3, loop
done:
	RET

TEXT ·maxU16(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.H8]
	VLD1 (R2), [V1.H8]
	VUMAX V1.H8, V0.H8, V0.H8
	VST1 [V0.H8], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $8, R3
	CBNZ R3, loop
done:
	RET

TEXT ·negI16(SB), NOSPLIT, $0-24
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD n+16(FP), R2
	CBZ  R2, done
loop:
	VLD1 (R1), [V0.H8]
	VNEG V0.H8, V0.H8
	VST1 [V0.H8], (R0)
	ADD  $16, R1
	ADD  $16, R0
	SUB  $8, R2
	CBNZ R2, loop
done:
	RET

TEXT ·negU16(SB), NOSPLIT, $0-24
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD n+16(FP), R2
	CBZ  R2, done
loop:
	VLD1 (R1), [V0.H8]
	VNEG V0.H8, V0.H8
	VST1 [V0.H8], (R0)
	ADD  $16, R1
	ADD  $16, R0
	SUB  $8, R2
	CBNZ R2, loop
done:
	RET

TEXT ·absIntI16(SB), NOSPLIT, $0-24
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD n+16(FP), R2
	CBZ  R2, done
loop:
	VLD1 (R1), [V0.H8]
	VABS V0.H8, V0.H8
	VST1 [V0.H8], (R0)
	ADD  $16, R1
	ADD  $16, R0
	SUB  $8, R2
	CBNZ R2, loop
done:
	RET

TEXT ·addI32(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.S4]
	VLD1 (R2), [V1.S4]
	VADD V1.S4, V0.S4, V0.S4
	VST1 [V0.S4], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $4, R3
	CBNZ R3, loop
done:
	RET

TEXT ·subI32(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.S4]
	VLD1 (R2), [V1.S4]
	VSUB V1.S4, V0.S4, V0.S4
	VST1 [V0.S4], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $4, R3
	CBNZ R3, loop
done:
	RET

TEXT ·mulI32(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.S4]
	VLD1 (R2), [V1.S4]
	VMUL V1.S4, V0.S4, V0.S4
	VST1 [V0.S4], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $4, R3
	CBNZ R3, loop
done:
	RET

TEXT ·minI32(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.S4]
	VLD1 (R2), [V1.S4]
	VCMGT V1.S4, V0.S4, V2.S4
	VBIT  V2.B16, V1.B16, V0.B16
	VST1 [V0.S4], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $4, R3
	CBNZ R3, loop
done:
	RET

TEXT ·maxI32(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.S4]
	VLD1 (R2), [V1.S4]
	VCMGT V0.S4, V1.S4, V2.S4
	VBIT  V2.B16, V1.B16, V0.B16
	VST1 [V0.S4], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $4, R3
	CBNZ R3, loop
done:
	RET

TEXT ·addU32(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.S4]
	VLD1 (R2), [V1.S4]
	VADD V1.S4, V0.S4, V0.S4
	VST1 [V0.S4], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $4, R3
	CBNZ R3, loop
done:
	RET

TEXT ·subU32(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.S4]
	VLD1 (R2), [V1.S4]
	VSUB V1.S4, V0.S4, V0.S4
	VST1 [V0.S4], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $4, R3
	CBNZ R3, loop
done:
	RET

TEXT ·mulU32(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.S4]
	VLD1 (R2), [V1.S4]
	VMUL V1.S4, V0.S4, V0.S4
	VST1 [V0.S4], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $4, R3
	CBNZ R3, loop
done:
	RET

TEXT ·minU32(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.S4]
	VLD1 (R2), [V1.S4]
	VUMIN V1.S4, V0.S4, V0.S4
	VST1 [V0.S4], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $4, R3
	CBNZ R3, loop
done:
	RET

TEXT ·maxU32(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.S4]
	VLD1 (R2), [V1.S4]
	VUMAX V1.S4, V0.S4, V0.S4
	VST1 [V0.S4], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $4, R3
	CBNZ R3, loop
done:
	RET

TEXT ·negI32(SB), NOSPLIT, $0-24
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD n+16(FP), R2
	CBZ  R2, done
loop:
	VLD1 (R1), [V0.S4]
	VNEG V0.S4, V0.S4
	VST1 [V0.S4], (R0)
	ADD  $16, R1
	ADD  $16, R0
	SUB  $4, R2
	CBNZ R2, loop
done:
	RET

TEXT ·negU32(SB), NOSPLIT, $0-24
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD n+16(FP), R2
	CBZ  R2, done
loop:
	VLD1 (R1), [V0.S4]
	VNEG V0.S4, V0.S4
	VST1 [V0.S4], (R0)
	ADD  $16, R1
	ADD  $16, R0
	SUB  $4, R2
	CBNZ R2, loop
done:
	RET

TEXT ·absIntI32(SB), NOSPLIT, $0-24
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD n+16(FP), R2
	CBZ  R2, done
loop:
	VLD1 (R1), [V0.S4]
	VABS V0.S4, V0.S4
	VST1 [V0.S4], (R0)
	ADD  $16, R1
	ADD  $16, R0
	SUB  $4, R2
	CBNZ R2, loop
done:
	RET

TEXT ·clipI32(SB), NOSPLIT, $0-40
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD lo+16(FP), R2
	MOVD hi+24(FP), R3
	MOVD n+32(FP), R4
	CBZ  R4, done
loop:
	VLD1 (R1), [V0.S4]
	VLD1 (R2), [V1.S4]
	VLD1 (R3), [V2.S4]
	VCMGT V0.S4, V1.S4, V3.S4
	VBIT  V3.B16, V1.B16, V0.B16
	VCMGT V2.S4, V0.S4, V3.S4
	VBIT  V3.B16, V2.B16, V0.B16
	VST1 [V0.S4], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R3
	ADD  $16, R0
	SUB  $4, R4
	CBNZ R4, loop
done:
	RET

TEXT ·clipU32(SB), NOSPLIT, $0-40
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD lo+16(FP), R2
	MOVD hi+24(FP), R3
	MOVD n+32(FP), R4
	CBZ  R4, done
loop:
	VLD1 (R1), [V0.S4]
	VLD1 (R2), [V1.S4]
	VLD1 (R3), [V2.S4]
	VUMAX V1.S4, V0.S4, V0.S4
	VUMIN V2.S4, V0.S4, V0.S4
	VST1 [V0.S4], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R3
	ADD  $16, R0
	SUB  $4, R4
	CBNZ R4, loop
done:
	RET

TEXT ·addI64(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.D2]
	VLD1 (R2), [V1.D2]
	VADD V1.D2, V0.D2, V0.D2
	VST1 [V0.D2], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $2, R3
	CBNZ R3, loop
done:
	RET

TEXT ·subI64(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.D2]
	VLD1 (R2), [V1.D2]
	VSUB V1.D2, V0.D2, V0.D2
	VST1 [V0.D2], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $2, R3
	CBNZ R3, loop
done:
	RET

TEXT ·minI64(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.D2]
	VLD1 (R2), [V1.D2]
	VCMGT V1.D2, V0.D2, V2.D2
	VBIT  V2.B16, V1.B16, V0.B16
	VST1 [V0.D2], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $2, R3
	CBNZ R3, loop
done:
	RET

TEXT ·maxI64(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.D2]
	VLD1 (R2), [V1.D2]
	VCMGT V0.D2, V1.D2, V2.D2
	VBIT  V2.B16, V1.B16, V0.B16
	VST1 [V0.D2], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $2, R3
	CBNZ R3, loop
done:
	RET

TEXT ·addU64(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.D2]
	VLD1 (R2), [V1.D2]
	VADD V1.D2, V0.D2, V0.D2
	VST1 [V0.D2], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $2, R3
	CBNZ R3, loop
done:
	RET

TEXT ·subU64(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.D2]
	VLD1 (R2), [V1.D2]
	VSUB V1.D2, V0.D2, V0.D2
	VST1 [V0.D2], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $2, R3
	CBNZ R3, loop
done:
	RET

TEXT ·minU64(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.D2]
	VLD1 (R2), [V1.D2]
	VCMHI V1.D2, V0.D2, V2.D2
	VBIT  V2.B16, V1.B16, V0.B16
	VST1 [V0.D2], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $2, R3
	CBNZ R3, loop
done:
	RET

TEXT ·maxU64(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1 (R1), [V0.D2]
	VLD1 (R2), [V1.D2]
	VCMHI V0.D2, V1.D2, V2.D2
	VBIT  V2.B16, V1.B16, V0.B16
	VST1 [V0.D2], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R0
	SUB  $2, R3
	CBNZ R3, loop
done:
	RET

TEXT ·negI64(SB), NOSPLIT, $0-24
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD n+16(FP), R2
	CBZ  R2, done
loop:
	VLD1 (R1), [V0.D2]
	VNEG V0.D2, V0.D2
	VST1 [V0.D2], (R0)
	ADD  $16, R1
	ADD  $16, R0
	SUB  $2, R2
	CBNZ R2, loop
done:
	RET

TEXT ·negU64(SB), NOSPLIT, $0-24
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD n+16(FP), R2
	CBZ  R2, done
loop:
	VLD1 (R1), [V0.D2]
	VNEG V0.D2, V0.D2
	VST1 [V0.D2], (R0)
	ADD  $16, R1
	ADD  $16, R0
	SUB  $2, R2
	CBNZ R2, loop
done:
	RET

TEXT ·absIntI64(SB), NOSPLIT, $0-24
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD n+16(FP), R2
	CBZ  R2, done
loop:
	VLD1 (R1), [V0.D2]
	VABS V0.D2, V0.D2
	VST1 [V0.D2], (R0)
	ADD  $16, R1
	ADD  $16, R0
	SUB  $2, R2
	CBNZ R2, loop
done:
	RET
// 比较、选择与转换的 NEON 核。比较结果按 lane 写全 1 / 0；
// select 只认掩码的最高位，先算术右移到全 1 再按位选。
// 浮点转 int32 用 FCVTZS + 越界修正: ARM 对正向溢出饱和到 INT_MAX,
// 而 xsimd / vcvttps2dq 一律给 INT_MIN。

DATA ·bigF32+0(SB)/4, $0x4f000000
DATA ·bigF32+4(SB)/4, $0x4f000000
DATA ·bigF32+8(SB)/4, $0x4f000000
DATA ·bigF32+12(SB)/4, $0x4f000000
GLOBL ·bigF32(SB), RODATA, $16

DATA ·negBigF32+0(SB)/4, $0xcf000000
DATA ·negBigF32+4(SB)/4, $0xcf000000
DATA ·negBigF32+8(SB)/4, $0xcf000000
DATA ·negBigF32+12(SB)/4, $0xcf000000
GLOBL ·negBigF32(SB), RODATA, $16

DATA ·intMinV+0(SB)/4, $0x80000000
DATA ·intMinV+4(SB)/4, $0x80000000
DATA ·intMinV+8(SB)/4, $0x80000000
DATA ·intMinV+12(SB)/4, $0x80000000
GLOBL ·intMinV(SB), RODATA, $16

TEXT ·cmpEqF32(SB), NOSPLIT, $0-32
	MOVD mask+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1   (R1), [V0.S4]
	VLD1   (R2), [V1.S4]
	VFCMEQ V1.S4, V0.S4, V2.S4
	VST1   [V2.S4], (R0)
	ADD    $16, R1
	ADD    $16, R2
	ADD    $16, R0
	SUB    $4, R3
	CBNZ   R3, loop
done:
	RET

TEXT ·cmpNeF32(SB), NOSPLIT, $0-32
	MOVD mask+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
	VCMEQ V3.B16, V3.B16, V3.B16
loop:
	VLD1   (R1), [V0.S4]
	VLD1   (R2), [V1.S4]
	VFCMEQ V1.S4, V0.S4, V2.S4
	VEOR   V3.B16, V2.B16, V2.B16
	VST1   [V2.S4], (R0)
	ADD    $16, R1
	ADD    $16, R2
	ADD    $16, R0
	SUB    $4, R3
	CBNZ   R3, loop
done:
	RET

TEXT ·cmpLtF32(SB), NOSPLIT, $0-32
	MOVD mask+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1   (R1), [V0.S4]
	VLD1   (R2), [V1.S4]
	VFCMGT V0.S4, V1.S4, V2.S4
	VST1   [V2.S4], (R0)
	ADD    $16, R1
	ADD    $16, R2
	ADD    $16, R0
	SUB    $4, R3
	CBNZ   R3, loop
done:
	RET

TEXT ·cmpLeF32(SB), NOSPLIT, $0-32
	MOVD mask+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1   (R1), [V0.S4]
	VLD1   (R2), [V1.S4]
	VFCMGE V0.S4, V1.S4, V2.S4
	VST1   [V2.S4], (R0)
	ADD    $16, R1
	ADD    $16, R2
	ADD    $16, R0
	SUB    $4, R3
	CBNZ   R3, loop
done:
	RET

TEXT ·cmpGtF32(SB), NOSPLIT, $0-32
	MOVD mask+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1   (R1), [V0.S4]
	VLD1   (R2), [V1.S4]
	VFCMGT V1.S4, V0.S4, V2.S4
	VST1   [V2.S4], (R0)
	ADD    $16, R1
	ADD    $16, R2
	ADD    $16, R0
	SUB    $4, R3
	CBNZ   R3, loop
done:
	RET

TEXT ·cmpGeF32(SB), NOSPLIT, $0-32
	MOVD mask+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1   (R1), [V0.S4]
	VLD1   (R2), [V1.S4]
	VFCMGE V1.S4, V0.S4, V2.S4
	VST1   [V2.S4], (R0)
	ADD    $16, R1
	ADD    $16, R2
	ADD    $16, R0
	SUB    $4, R3
	CBNZ   R3, loop
done:
	RET

TEXT ·cmpEqF64(SB), NOSPLIT, $0-32
	MOVD mask+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1   (R1), [V0.D2]
	VLD1   (R2), [V1.D2]
	VFCMEQ V1.D2, V0.D2, V2.D2
	VST1   [V2.D2], (R0)
	ADD    $16, R1
	ADD    $16, R2
	ADD    $16, R0
	SUB    $2, R3
	CBNZ   R3, loop
done:
	RET

TEXT ·cmpNeF64(SB), NOSPLIT, $0-32
	MOVD mask+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
	VCMEQ V3.B16, V3.B16, V3.B16
loop:
	VLD1   (R1), [V0.D2]
	VLD1   (R2), [V1.D2]
	VFCMEQ V1.D2, V0.D2, V2.D2
	VEOR   V3.B16, V2.B16, V2.B16
	VST1   [V2.D2], (R0)
	ADD    $16, R1
	ADD    $16, R2
	ADD    $16, R0
	SUB    $2, R3
	CBNZ   R3, loop
done:
	RET

TEXT ·cmpLtF64(SB), NOSPLIT, $0-32
	MOVD mask+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1   (R1), [V0.D2]
	VLD1   (R2), [V1.D2]
	VFCMGT V0.D2, V1.D2, V2.D2
	VST1   [V2.D2], (R0)
	ADD    $16, R1
	ADD    $16, R2
	ADD    $16, R0
	SUB    $2, R3
	CBNZ   R3, loop
done:
	RET

TEXT ·cmpLeF64(SB), NOSPLIT, $0-32
	MOVD mask+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1   (R1), [V0.D2]
	VLD1   (R2), [V1.D2]
	VFCMGE V0.D2, V1.D2, V2.D2
	VST1   [V2.D2], (R0)
	ADD    $16, R1
	ADD    $16, R2
	ADD    $16, R0
	SUB    $2, R3
	CBNZ   R3, loop
done:
	RET

TEXT ·cmpGtF64(SB), NOSPLIT, $0-32
	MOVD mask+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1   (R1), [V0.D2]
	VLD1   (R2), [V1.D2]
	VFCMGT V1.D2, V0.D2, V2.D2
	VST1   [V2.D2], (R0)
	ADD    $16, R1
	ADD    $16, R2
	ADD    $16, R0
	SUB    $2, R3
	CBNZ   R3, loop
done:
	RET

TEXT ·cmpGeF64(SB), NOSPLIT, $0-32
	MOVD mask+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
loop:
	VLD1   (R1), [V0.D2]
	VLD1   (R2), [V1.D2]
	VFCMGE V1.D2, V0.D2, V2.D2
	VST1   [V2.D2], (R0)
	ADD    $16, R1
	ADD    $16, R2
	ADD    $16, R0
	SUB    $2, R3
	CBNZ   R3, loop
done:
	RET

TEXT ·selectF32(SB), NOSPLIT, $0-40
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD mask+24(FP), R3
	MOVD n+32(FP), R4
	CBZ  R4, done
loop:
	VLD1  (R1), [V0.S4]
	VLD1  (R2), [V1.S4]
	VLD1  (R3), [V2.S4]
	VSSHR $31, V2.S4, V2.S4
	VBIT  V2.B16, V0.B16, V1.B16
	VST1  [V1.S4], (R0)
	ADD   $16, R1
	ADD   $16, R2
	ADD   $16, R3
	ADD   $16, R0
	SUB   $4, R4
	CBNZ  R4, loop
done:
	RET

TEXT ·selectF64(SB), NOSPLIT, $0-40
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD b+16(FP), R2
	MOVD mask+24(FP), R3
	MOVD n+32(FP), R4
	CBZ  R4, done
loop:
	VLD1  (R1), [V0.D2]
	VLD1  (R2), [V1.D2]
	VLD1  (R3), [V2.D2]
	VSSHR $63, V2.D2, V2.D2
	VBIT  V2.B16, V0.B16, V1.B16
	VST1  [V1.D2], (R0)
	ADD   $16, R1
	ADD   $16, R2
	ADD   $16, R3
	ADD   $16, R0
	SUB   $2, R4
	CBNZ  R4, loop
done:
	RET

TEXT ·toInt32(SB), NOSPLIT, $0-24
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD n+16(FP), R2
	CBZ  R2, done
	MOVD $·bigF32(SB), R5
	MOVD $·negBigF32(SB), R6
	MOVD $·intMinV(SB), R7
	VLD1  (R5), [V3.S4]
	VLD1  (R6), [V4.S4]
	VLD1  (R7), [V5.S4]
	VCMEQ V7.B16, V7.B16, V7.B16
loop:
	VLD1    (R1), [V0.S4]
	VFCVTZS V0.S4, V1.S4
	VFCMGE  V3.S4, V0.S4, V2.S4
	VFCMGE  V4.S4, V0.S4, V6.S4
	VEOR    V7.B16, V6.B16, V6.B16
	VORR    V6.B16, V2.B16, V2.B16
	VBIT    V2.B16, V5.B16, V1.B16
	VST1    [V1.S4], (R0)
	ADD     $16, R1
	ADD     $16, R0
	SUB     $4, R2
	CBNZ    R2, loop
done:
	RET

TEXT ·toFloat32(SB), NOSPLIT, $0-24
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD n+16(FP), R2
	CBZ  R2, done
loop:
	VLD1   (R1), [V0.S4]
	VSCVTF V0.S4, V0.S4
	VST1   [V0.S4], (R0)
	ADD    $16, R1
	ADD    $16, R0
	SUB    $4, R2
	CBNZ   R2, loop
done:
	RET

TEXT ·widenF32(SB), NOSPLIT, $0-24
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD n+16(FP), R2
	CBZ  R2, done
loop:
	VLD1    (R1), [V0.S4]
	VFCVTL  V0.S2, V1.D2
	VFCVTL2 V0.S4, V2.D2
	VST1    [V1.D2, V2.D2], (R0)
	ADD     $16, R1
	ADD     $32, R0
	SUB     $4, R2
	CBNZ    R2, loop
done:
	RET

TEXT ·narrowF64(SB), NOSPLIT, $0-24
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD n+16(FP), R2
	CBZ  R2, done
loop:
	VLD1    (R1), [V1.D2, V2.D2]
	VFCVTN  V1.D2, V0.S2
	VFCVTN2 V2.D2, V0.S4
	VST1    [V0.S4], (R0)
	ADD     $32, R1
	ADD     $16, R0
	SUB     $4, R2
	CBNZ    R2, loop
done:
	RET

TEXT ·clipF32(SB), NOSPLIT, $0-40
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD lo+16(FP), R2
	MOVD hi+24(FP), R3
	MOVD n+32(FP), R4
	CBZ  R4, done
loop:
	VLD1   (R1), [V0.S4]
	VLD1   (R2), [V1.S4]
	VLD1   (R3), [V2.S4]
	VFCMGT V0.S4, V1.S4, V3.S4
	VBIT   V3.B16, V1.B16, V0.B16
	VFCMGT V0.S4, V2.S4, V3.S4
	VBIT   V3.B16, V0.B16, V2.B16
	VST1   [V2.S4], (R0)
	ADD    $16, R1
	ADD    $16, R2
	ADD    $16, R3
	ADD    $16, R0
	SUB    $4, R4
	CBNZ   R4, loop
done:
	RET

TEXT ·clipF64(SB), NOSPLIT, $0-40
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD lo+16(FP), R2
	MOVD hi+24(FP), R3
	MOVD n+32(FP), R4
	CBZ  R4, done
loop:
	VLD1   (R1), [V0.D2]
	VLD1   (R2), [V1.D2]
	VLD1   (R3), [V2.D2]
	VFCMGT V0.D2, V1.D2, V3.D2
	VBIT   V3.B16, V1.B16, V0.B16
	VFCMGT V0.D2, V2.D2, V3.D2
	VBIT   V3.B16, V0.B16, V2.B16
	VST1   [V2.D2], (R0)
	ADD    $16, R1
	ADD    $16, R2
	ADD    $16, R3
	ADD    $16, R0
	SUB    $2, R4
	CBNZ   R4, loop
done:
	RET

TEXT ·swizzleF32(SB), NOSPLIT, $0-32
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD idx+16(FP), R2
	MOVD n+24(FP), R3
	CBZ  R3, done
	VLD1 (R2), [V2.S4]
	ADD  $16, R2
	VLD1 (R2), [V3.S4]
	MOVD $·swzMask7(SB), R4
	MOVD $·swzRep(SB), R5
	MOVD $·swzByteOff(SB), R6
	VLD1 (R4), [V6.S4]
	VLD1 (R5), [V7.S4]
	VLD1 (R6), [V8.B16]
	// 索引按 7 取模, 把低字节复制到 4 个字节, 再乘 4、加 [0,1,2,3],
	// 得到这一 lane 的 4 个连续字节索引。
	VAND V6.B16, V2.B16, V2.B16
	VAND V6.B16, V3.B16, V3.B16
	VMUL V7.S4, V2.S4, V2.S4
	VMUL V7.S4, V3.S4, V3.S4
	VSHL $2, V2.S4, V2.S4
	VSHL $2, V3.S4, V3.S4
	VADD V8.B16, V2.B16, V2.B16
	VADD V8.B16, V3.B16, V3.B16
loop:
	VLD1 (R1), [V0.S4, V1.S4]
	VTBL V2.B16, [V0.B16, V1.B16], V4.B16
	VTBL V3.B16, [V0.B16, V1.B16], V5.B16
	VST1 [V4.S4], (R0)
	ADD  $16, R0
	VST1 [V5.S4], (R0)
	ADD  $16, R0
	ADD  $32, R1
	SUB  $8, R3
	CBNZ R3, loop
done:
	RET
DATA ·armexpBiasF32+0(SB)/4, $127
DATA ·armexpBiasF32+4(SB)/4, $127
DATA ·armexpBiasF32+8(SB)/4, $127
DATA ·armexpBiasF32+12(SB)/4, $127
GLOBL ·armexpBiasF32(SB), RODATA, $16

DATA ·armexpBiasF64+0(SB)/8, $1023
DATA ·armexpBiasF64+8(SB)/8, $1023
GLOBL ·armexpBiasF64(SB), RODATA, $16

DATA ·armexpInvLog2F32+0(SB)/4, $0x3fb8aa3b
DATA ·armexpInvLog2F32+4(SB)/4, $0x3fb8aa3b
DATA ·armexpInvLog2F32+8(SB)/4, $0x3fb8aa3b
DATA ·armexpInvLog2F32+12(SB)/4, $0x3fb8aa3b
GLOBL ·armexpInvLog2F32(SB), RODATA, $16

DATA ·armexpLog2HiF32+0(SB)/4, $0x3f318000
DATA ·armexpLog2HiF32+4(SB)/4, $0x3f318000
DATA ·armexpLog2HiF32+8(SB)/4, $0x3f318000
DATA ·armexpLog2HiF32+12(SB)/4, $0x3f318000
GLOBL ·armexpLog2HiF32(SB), RODATA, $16

DATA ·armexpLog2LoF32+0(SB)/4, $0xb95e8083
DATA ·armexpLog2LoF32+4(SB)/4, $0xb95e8083
DATA ·armexpLog2LoF32+8(SB)/4, $0xb95e8083
DATA ·armexpLog2LoF32+12(SB)/4, $0xb95e8083
GLOBL ·armexpLog2LoF32(SB), RODATA, $16

DATA ·armexpC0F32+0(SB)/4, $0x3f000000
DATA ·armexpC0F32+4(SB)/4, $0x3f000000
DATA ·armexpC0F32+8(SB)/4, $0x3f000000
DATA ·armexpC0F32+12(SB)/4, $0x3f000000
GLOBL ·armexpC0F32(SB), RODATA, $16

DATA ·armexpC1F32+0(SB)/4, $0x3e2aa9a5
DATA ·armexpC1F32+4(SB)/4, $0x3e2aa9a5
DATA ·armexpC1F32+8(SB)/4, $0x3e2aa9a5
DATA ·armexpC1F32+12(SB)/4, $0x3e2aa9a5
GLOBL ·armexpC1F32(SB), RODATA, $16

DATA ·armexpC2F32+0(SB)/4, $0x3d2aa957
DATA ·armexpC2F32+4(SB)/4, $0x3d2aa957
DATA ·armexpC2F32+8(SB)/4, $0x3d2aa957
DATA ·armexpC2F32+12(SB)/4, $0x3d2aa957
GLOBL ·armexpC2F32(SB), RODATA, $16

DATA ·armexpC3F32+0(SB)/4, $0x3c098d8b
DATA ·armexpC3F32+4(SB)/4, $0x3c098d8b
DATA ·armexpC3F32+8(SB)/4, $0x3c098d8b
DATA ·armexpC3F32+12(SB)/4, $0x3c098d8b
GLOBL ·armexpC3F32(SB), RODATA, $16

DATA ·armexpC4F32+0(SB)/4, $0x3ab778cf
DATA ·armexpC4F32+4(SB)/4, $0x3ab778cf
DATA ·armexpC4F32+8(SB)/4, $0x3ab778cf
DATA ·armexpC4F32+12(SB)/4, $0x3ab778cf
GLOBL ·armexpC4F32(SB), RODATA, $16

DATA ·armexpMinLogF32+0(SB)/4, $0xc2b0c0a5
DATA ·armexpMinLogF32+4(SB)/4, $0xc2b0c0a5
DATA ·armexpMinLogF32+8(SB)/4, $0xc2b0c0a5
DATA ·armexpMinLogF32+12(SB)/4, $0xc2b0c0a5
GLOBL ·armexpMinLogF32(SB), RODATA, $16

DATA ·armexpMaxLogF32+0(SB)/4, $0x42b0c0a5
DATA ·armexpMaxLogF32+4(SB)/4, $0x42b0c0a5
DATA ·armexpMaxLogF32+8(SB)/4, $0x42b0c0a5
DATA ·armexpMaxLogF32+12(SB)/4, $0x42b0c0a5
GLOBL ·armexpMaxLogF32(SB), RODATA, $16

DATA ·armexpOneF32+0(SB)/4, $0x3f800000
DATA ·armexpOneF32+4(SB)/4, $0x3f800000
DATA ·armexpOneF32+8(SB)/4, $0x3f800000
DATA ·armexpOneF32+12(SB)/4, $0x3f800000
GLOBL ·armexpOneF32(SB), RODATA, $16

DATA ·armexpInfF32+0(SB)/4, $0x7f800000
DATA ·armexpInfF32+4(SB)/4, $0x7f800000
DATA ·armexpInfF32+8(SB)/4, $0x7f800000
DATA ·armexpInfF32+12(SB)/4, $0x7f800000
GLOBL ·armexpInfF32(SB), RODATA, $16

DATA ·armexp2Log2F32+0(SB)/4, $0x3f317218
DATA ·armexp2Log2F32+4(SB)/4, $0x3f317218
DATA ·armexp2Log2F32+8(SB)/4, $0x3f317218
DATA ·armexp2Log2F32+12(SB)/4, $0x3f317218
GLOBL ·armexp2Log2F32(SB), RODATA, $16

DATA ·armexp2MinLogF32+0(SB)/4, $0xc2fe0000
DATA ·armexp2MinLogF32+4(SB)/4, $0xc2fe0000
DATA ·armexp2MinLogF32+8(SB)/4, $0xc2fe0000
DATA ·armexp2MinLogF32+12(SB)/4, $0xc2fe0000
GLOBL ·armexp2MinLogF32(SB), RODATA, $16

DATA ·armexp2MaxLogF32+0(SB)/4, $0x42fe0000
DATA ·armexp2MaxLogF32+4(SB)/4, $0x42fe0000
DATA ·armexp2MaxLogF32+8(SB)/4, $0x42fe0000
DATA ·armexp2MaxLogF32+12(SB)/4, $0x42fe0000
GLOBL ·armexp2MaxLogF32(SB), RODATA, $16

DATA ·armexp2C0F32+0(SB)/4, $0x3e75fdf1
DATA ·armexp2C0F32+4(SB)/4, $0x3e75fdf1
DATA ·armexp2C0F32+8(SB)/4, $0x3e75fdf1
DATA ·armexp2C0F32+12(SB)/4, $0x3e75fdf1
GLOBL ·armexp2C0F32(SB), RODATA, $16

DATA ·armexp2C1F32+0(SB)/4, $0x3d6356eb
DATA ·armexp2C1F32+4(SB)/4, $0x3d6356eb
DATA ·armexp2C1F32+8(SB)/4, $0x3d6356eb
DATA ·armexp2C1F32+12(SB)/4, $0x3d6356eb
GLOBL ·armexp2C1F32(SB), RODATA, $16

DATA ·armexp2C2F32+0(SB)/4, $0x3c1d9422
DATA ·armexp2C2F32+4(SB)/4, $0x3c1d9422
DATA ·armexp2C2F32+8(SB)/4, $0x3c1d9422
DATA ·armexp2C2F32+12(SB)/4, $0x3c1d9422
GLOBL ·armexp2C2F32(SB), RODATA, $16

DATA ·armexp2C3F32+0(SB)/4, $0x3ab01218
DATA ·armexp2C3F32+4(SB)/4, $0x3ab01218
DATA ·armexp2C3F32+8(SB)/4, $0x3ab01218
DATA ·armexp2C3F32+12(SB)/4, $0x3ab01218
GLOBL ·armexp2C3F32(SB), RODATA, $16

DATA ·armexp2C4F32+0(SB)/4, $0x3922c8c4
DATA ·armexp2C4F32+4(SB)/4, $0x3922c8c4
DATA ·armexp2C4F32+8(SB)/4, $0x3922c8c4
DATA ·armexp2C4F32+12(SB)/4, $0x3922c8c4
GLOBL ·armexp2C4F32(SB), RODATA, $16

DATA ·armexpInvLog2F64+0(SB)/8, $0x3ff71547652b82fe
DATA ·armexpInvLog2F64+8(SB)/8, $0x3ff71547652b82fe
GLOBL ·armexpInvLog2F64(SB), RODATA, $16

DATA ·armexpLog2HiF64+0(SB)/8, $0x3fe62e42fee00000
DATA ·armexpLog2HiF64+8(SB)/8, $0x3fe62e42fee00000
GLOBL ·armexpLog2HiF64(SB), RODATA, $16

DATA ·armexpLog2LoF64+0(SB)/8, $0x3dea39ef35793c76
DATA ·armexpLog2LoF64+8(SB)/8, $0x3dea39ef35793c76
GLOBL ·armexpLog2LoF64(SB), RODATA, $16

DATA ·armexpC0F64+0(SB)/8, $0x3fc555555555553e
DATA ·armexpC0F64+8(SB)/8, $0x3fc555555555553e
GLOBL ·armexpC0F64(SB), RODATA, $16

DATA ·armexpC1F64+0(SB)/8, $0xbf66c16c16bebd93
DATA ·armexpC1F64+8(SB)/8, $0xbf66c16c16bebd93
GLOBL ·armexpC1F64(SB), RODATA, $16

DATA ·armexpC2F64+0(SB)/8, $0x3f11566aaf25de2c
DATA ·armexpC2F64+8(SB)/8, $0x3f11566aaf25de2c
GLOBL ·armexpC2F64(SB), RODATA, $16

DATA ·armexpC3F64+0(SB)/8, $0xbebbbd41c5d26bf1
DATA ·armexpC3F64+8(SB)/8, $0xbebbbd41c5d26bf1
GLOBL ·armexpC3F64(SB), RODATA, $16

DATA ·armexpC4F64+0(SB)/8, $0x3e66376972bea4d0
DATA ·armexpC4F64+8(SB)/8, $0x3e66376972bea4d0
GLOBL ·armexpC4F64(SB), RODATA, $16

DATA ·armexpMinLogF64+0(SB)/8, $0xc086232bdd7abcd2
DATA ·armexpMinLogF64+8(SB)/8, $0xc086232bdd7abcd2
GLOBL ·armexpMinLogF64(SB), RODATA, $16

DATA ·armexpMaxLogF64+0(SB)/8, $0x40862e42fefa39ef
DATA ·armexpMaxLogF64+8(SB)/8, $0x40862e42fefa39ef
GLOBL ·armexpMaxLogF64(SB), RODATA, $16

DATA ·armexpOneF64+0(SB)/8, $0x3ff0000000000000
DATA ·armexpOneF64+8(SB)/8, $0x3ff0000000000000
GLOBL ·armexpOneF64(SB), RODATA, $16

DATA ·armexpInfF64+0(SB)/8, $0x7ff0000000000000
DATA ·armexpInfF64+8(SB)/8, $0x7ff0000000000000
GLOBL ·armexpInfF64(SB), RODATA, $16

DATA ·armexp2Log2F64+0(SB)/8, $0x3fe62e42fefa39ef
DATA ·armexp2Log2F64+8(SB)/8, $0x3fe62e42fefa39ef
GLOBL ·armexp2Log2F64(SB), RODATA, $16

DATA ·armexp2MinLogF64+0(SB)/8, $0xc08ff80000000000
DATA ·armexp2MinLogF64+8(SB)/8, $0xc08ff80000000000
GLOBL ·armexp2MinLogF64(SB), RODATA, $16

DATA ·armexp2MaxLogF64+0(SB)/8, $0x408ff80000000000
DATA ·armexp2MaxLogF64+8(SB)/8, $0x408ff80000000000
GLOBL ·armexp2MaxLogF64(SB), RODATA, $16

// exp / exp2 的 NEON 核。算法与 amd64 及 Go 标量一致: 就近舍入取 k,
// 补偿归约后走 FMA 多项式, 再按 2^k 缩放并夹到 0 / inf。
// 多项式每一步都写成「系数进临时寄存器 + VFMLA」, 因为 AArch64 的 FMA 目的地
// 同时是加数, 不能像 VFMADD213 那样保留系数。

TEXT ·expF32(SB), NOSPLIT, $0-24
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD n+16(FP), R2
	CBZ  R2, done
	MOVD $·armexpInvLog2F32(SB), R4
	MOVD $·armexpLog2HiF32(SB), R5
	MOVD $·armexpLog2LoF32(SB), R6
	MOVD $·armexpC4F32(SB), R7
	MOVD $·armexpC3F32(SB), R8
	MOVD $·armexpC2F32(SB), R9
	MOVD $·armexpC1F32(SB), R10
	MOVD $·armexpC0F32(SB), R11
	MOVD $·armexpOneF32(SB), R12
	MOVD $·armexpBiasF32(SB), R13
	MOVD $·armexpMinLogF32(SB), R14
	MOVD $·armexpMaxLogF32(SB), R15
	MOVD $·armexpInfF32(SB), R16
	VLD1 (R4), [V16.S4]
	VLD1 (R5), [V17.S4]
	VLD1 (R6), [V18.S4]
	VLD1 (R7), [V19.S4]
	VLD1 (R8), [V20.S4]
	VLD1 (R9), [V21.S4]
	VLD1 (R10), [V22.S4]
	VLD1 (R11), [V23.S4]
	VLD1 (R12), [V24.S4]
	VLD1 (R13), [V25.S4]
	VLD1 (R14), [V26.S4]
	VLD1 (R15), [V27.S4]
	VLD1 (R16), [V28.S4]
	VEOR V6.B16, V6.B16, V6.B16
loop:
	VLD1 (R1), [V0.S4]
	VFMUL V16.S4, V0.S4, V1.S4
	VFRINTN V1.S4, V1.S4
	VORR V0.B16, V0.B16, V2.B16
	VFMLS V17.S4, V1.S4, V2.S4
	VFMLS V18.S4, V1.S4, V2.S4
	VORR V19.B16, V19.B16, V3.B16
	VORR V20.B16, V20.B16, V4.B16
	VFMLA V2.S4, V3.S4, V4.S4
	VORR V4.B16, V4.B16, V3.B16
	VORR V21.B16, V21.B16, V4.B16
	VFMLA V2.S4, V3.S4, V4.S4
	VORR V4.B16, V4.B16, V3.B16
	VORR V22.B16, V22.B16, V4.B16
	VFMLA V2.S4, V3.S4, V4.S4
	VORR V4.B16, V4.B16, V3.B16
	VORR V23.B16, V23.B16, V4.B16
	VFMLA V2.S4, V3.S4, V4.S4
	VORR V4.B16, V4.B16, V3.B16
	VFMUL V2.S4, V2.S4, V5.S4
	VFMLA V5.S4, V3.S4, V2.S4
	VFADD V24.S4, V2.S4, V2.S4
	VFCVTZS V1.S4, V1.S4
	VADD V25.S4, V1.S4, V1.S4
	VSHL $23, V1.S4, V1.S4
	VFMUL V1.S4, V2.S4, V2.S4
	VFCMGE V0.S4, V26.S4, V5.S4
	VBIT V5.B16, V6.B16, V2.B16
	VFCMGE V27.S4, V0.S4, V5.S4
	VBIT V5.B16, V28.B16, V2.B16
	VST1 [V2.S4], (R0)
	ADD  $16, R1
	ADD  $16, R0
	SUB  $4, R2
	CBNZ R2, loop
done:
	RET

TEXT ·expF64(SB), NOSPLIT, $0-24
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD n+16(FP), R2
	CBZ  R2, done
	MOVD $·armexpInvLog2F64(SB), R4
	MOVD $·armexpLog2HiF64(SB), R5
	MOVD $·armexpLog2LoF64(SB), R6
	MOVD $·armexpC4F64(SB), R7
	MOVD $·armexpC3F64(SB), R8
	MOVD $·armexpC2F64(SB), R9
	MOVD $·armexpC1F64(SB), R10
	MOVD $·armexpC0F64(SB), R11
	MOVD $·armexpOneF64(SB), R12
	MOVD $·armexpBiasF64(SB), R13
	MOVD $·armexpMinLogF64(SB), R14
	MOVD $·armexpMaxLogF64(SB), R15
	MOVD $·armexpInfF64(SB), R16
	VLD1 (R4), [V16.D2]
	VLD1 (R5), [V17.D2]
	VLD1 (R6), [V18.D2]
	VLD1 (R7), [V19.D2]
	VLD1 (R8), [V20.D2]
	VLD1 (R9), [V21.D2]
	VLD1 (R10), [V22.D2]
	VLD1 (R11), [V23.D2]
	VLD1 (R12), [V24.D2]
	VLD1 (R13), [V25.D2]
	VLD1 (R14), [V26.D2]
	VLD1 (R15), [V27.D2]
	VLD1 (R16), [V28.D2]
	VEOR V15.B16, V15.B16, V15.B16
loop:
	VLD1 (R1), [V0.D2]
	VFMUL V16.D2, V0.D2, V1.D2
	VFRINTN V1.D2, V1.D2
	VORR V0.B16, V0.B16, V2.B16
	VFMLS V17.D2, V1.D2, V2.D2
	VFMUL V18.D2, V1.D2, V3.D2
	VFSUB V3.D2, V2.D2, V4.D2
	VFMUL V4.D2, V4.D2, V5.D2
	VORR V19.B16, V19.B16, V6.B16
	VORR V20.B16, V20.B16, V7.B16
	VFMLA V5.D2, V6.D2, V7.D2
	VORR V7.B16, V7.B16, V6.B16
	VORR V21.B16, V21.B16, V7.B16
	VFMLA V5.D2, V6.D2, V7.D2
	VORR V7.B16, V7.B16, V6.B16
	VORR V22.B16, V22.B16, V7.B16
	VFMLA V5.D2, V6.D2, V7.D2
	VORR V7.B16, V7.B16, V6.B16
	VORR V23.B16, V23.B16, V7.B16
	VFMLA V5.D2, V6.D2, V7.D2
	VORR V7.B16, V7.B16, V6.B16
	VORR V4.B16, V4.B16, V7.B16
	VFMLS V5.D2, V6.D2, V7.D2
	VFMUL V7.D2, V4.D2, V8.D2
	VFADD V24.D2, V24.D2, V9.D2
	VFSUB V7.D2, V9.D2, V9.D2
	VFDIV V9.D2, V8.D2, V8.D2
	VFSUB V8.D2, V3.D2, V8.D2
	VFSUB V2.D2, V8.D2, V8.D2
	VFSUB V8.D2, V24.D2, V8.D2
	VFCVTZS V1.D2, V1.D2
	VADD V25.D2, V1.D2, V1.D2
	VSHL $52, V1.D2, V1.D2
	VFMUL V1.D2, V8.D2, V8.D2
	VFCMGE V0.D2, V26.D2, V5.D2
	VBIT V5.B16, V15.B16, V8.B16
	VFCMGE V27.D2, V0.D2, V5.D2
	VBIT V5.B16, V28.B16, V8.B16
	VST1 [V8.D2], (R0)
	ADD  $16, R1
	ADD  $16, R0
	SUB  $2, R2
	CBNZ R2, loop
done:
	RET

TEXT ·exp2F32(SB), NOSPLIT, $0-24
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD n+16(FP), R2
	CBZ  R2, done
	MOVD $·armexp2C4F32(SB), R4
	MOVD $·armexp2C3F32(SB), R5
	MOVD $·armexp2C2F32(SB), R6
	MOVD $·armexp2C1F32(SB), R7
	MOVD $·armexp2C0F32(SB), R8
	MOVD $·armexp2Log2F32(SB), R9
	MOVD $·armexpOneF32(SB), R10
	MOVD $·armexpBiasF32(SB), R11
	MOVD $·armexp2MinLogF32(SB), R12
	MOVD $·armexp2MaxLogF32(SB), R13
	MOVD $·armexpInfF32(SB), R14
	VLD1 (R4), [V16.S4]
	VLD1 (R5), [V17.S4]
	VLD1 (R6), [V18.S4]
	VLD1 (R7), [V19.S4]
	VLD1 (R8), [V20.S4]
	VLD1 (R9), [V21.S4]
	VLD1 (R10), [V22.S4]
	VLD1 (R11), [V23.S4]
	VLD1 (R12), [V24.S4]
	VLD1 (R13), [V25.S4]
	VLD1 (R14), [V26.S4]
	VEOR V6.B16, V6.B16, V6.B16
loop:
	VLD1 (R1), [V0.S4]
	VFRINTN V0.S4, V1.S4
	VFSUB V1.S4, V0.S4, V2.S4
	VORR V16.B16, V16.B16, V3.B16
	VORR V17.B16, V17.B16, V4.B16
	VFMLA V2.S4, V3.S4, V4.S4
	VORR V4.B16, V4.B16, V3.B16
	VORR V18.B16, V18.B16, V4.B16
	VFMLA V2.S4, V3.S4, V4.S4
	VORR V4.B16, V4.B16, V3.B16
	VORR V19.B16, V19.B16, V4.B16
	VFMLA V2.S4, V3.S4, V4.S4
	VORR V4.B16, V4.B16, V3.B16
	VORR V20.B16, V20.B16, V4.B16
	VFMLA V2.S4, V3.S4, V4.S4
	VORR V4.B16, V4.B16, V3.B16
	VFMUL V2.S4, V2.S4, V5.S4
	VFMUL V21.S4, V2.S4, V8.S4
	VFMLA V5.S4, V3.S4, V8.S4
	VFADD V22.S4, V8.S4, V8.S4
	VFCVTZS V1.S4, V1.S4
	VADD V23.S4, V1.S4, V1.S4
	VSHL $23, V1.S4, V1.S4
	VFMUL V1.S4, V8.S4, V8.S4
	VFCMGE V0.S4, V24.S4, V5.S4
	VBIT V5.B16, V6.B16, V8.B16
	VFCMGE V25.S4, V0.S4, V5.S4
	VBIT V5.B16, V26.B16, V8.B16
	VST1 [V8.S4], (R0)
	ADD  $16, R1
	ADD  $16, R0
	SUB  $4, R2
	CBNZ R2, loop
done:
	RET

TEXT ·exp2F64(SB), NOSPLIT, $0-24
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD n+16(FP), R2
	CBZ  R2, done
	MOVD $·armexp2Log2F64(SB), R4
	MOVD $·armexpC4F64(SB), R5
	MOVD $·armexpC3F64(SB), R6
	MOVD $·armexpC2F64(SB), R7
	MOVD $·armexpC1F64(SB), R8
	MOVD $·armexpC0F64(SB), R9
	MOVD $·armexpOneF64(SB), R10
	MOVD $·armexpBiasF64(SB), R11
	MOVD $·armexp2MinLogF64(SB), R12
	MOVD $·armexp2MaxLogF64(SB), R13
	MOVD $·armexpInfF64(SB), R14
	VLD1 (R4), [V16.D2]
	VLD1 (R5), [V17.D2]
	VLD1 (R6), [V18.D2]
	VLD1 (R7), [V19.D2]
	VLD1 (R8), [V20.D2]
	VLD1 (R9), [V21.D2]
	VLD1 (R10), [V22.D2]
	VLD1 (R11), [V23.D2]
	VLD1 (R12), [V24.D2]
	VLD1 (R13), [V25.D2]
	VLD1 (R14), [V26.D2]
	VEOR V6.B16, V6.B16, V6.B16
	VEOR V15.B16, V15.B16, V15.B16
loop:
	VLD1 (R1), [V0.D2]
	VFRINTN V0.D2, V1.D2
	VFSUB V1.D2, V0.D2, V2.D2
	VORR V15.B16, V15.B16, V3.B16
	VFMLA V2.D2, V16.D2, V3.D2
	VFMUL V3.D2, V3.D2, V4.D2
	VORR V17.B16, V17.B16, V5.B16
	VORR V18.B16, V18.B16, V7.B16
	VFMLA V4.D2, V5.D2, V7.D2
	VORR V7.B16, V7.B16, V5.B16
	VORR V19.B16, V19.B16, V7.B16
	VFMLA V4.D2, V5.D2, V7.D2
	VORR V7.B16, V7.B16, V5.B16
	VORR V20.B16, V20.B16, V7.B16
	VFMLA V4.D2, V5.D2, V7.D2
	VORR V7.B16, V7.B16, V5.B16
	VORR V21.B16, V21.B16, V7.B16
	VFMLA V4.D2, V5.D2, V7.D2
	VORR V7.B16, V7.B16, V5.B16
	VORR V3.B16, V3.B16, V7.B16
	VFMLS V4.D2, V5.D2, V7.D2
	VFMUL V7.D2, V3.D2, V8.D2
	VFADD V22.D2, V22.D2, V9.D2
	VFSUB V7.D2, V9.D2, V9.D2
	VFDIV V9.D2, V8.D2, V8.D2
	VFADD V3.D2, V22.D2, V10.D2
	VFADD V8.D2, V10.D2, V10.D2
	VFCVTZS V1.D2, V1.D2
	VADD V23.D2, V1.D2, V1.D2
	VSHL $52, V1.D2, V1.D2
	VFMUL V1.D2, V10.D2, V10.D2
	VFCMGE V0.D2, V24.D2, V5.D2
	VBIT V5.B16, V6.B16, V10.B16
	VFCMGE V25.D2, V0.D2, V5.D2
	VBIT V5.B16, V26.B16, V10.B16
	VST1 [V10.D2], (R0)
	ADD  $16, R1
	ADD  $16, R0
	SUB  $2, R2
	CBNZ R2, loop
done:
	RET
DATA ·armlogSmallestF32+0(SB)/4, $0x00800000
DATA ·armlogSmallestF32+4(SB)/4, $0x00800000
DATA ·armlogSmallestF32+8(SB)/4, $0x00800000
DATA ·armlogSmallestF32+12(SB)/4, $0x00800000
GLOBL ·armlogSmallestF32(SB), RODATA, $16

DATA ·armlogScale23F32+0(SB)/4, $0x4b000000
DATA ·armlogScale23F32+4(SB)/4, $0x4b000000
DATA ·armlogScale23F32+8(SB)/4, $0x4b000000
DATA ·armlogScale23F32+12(SB)/4, $0x4b000000
GLOBL ·armlogScale23F32(SB), RODATA, $16

DATA ·armlogBiasAddF32+0(SB)/4, $0x4afb0d
DATA ·armlogBiasAddF32+4(SB)/4, $0x4afb0d
DATA ·armlogBiasAddF32+8(SB)/4, $0x4afb0d
DATA ·armlogBiasAddF32+12(SB)/4, $0x4afb0d
GLOBL ·armlogBiasAddF32(SB), RODATA, $16

DATA ·armlogMantBaseF32+0(SB)/4, $0x3f3504f3
DATA ·armlogMantBaseF32+4(SB)/4, $0x3f3504f3
DATA ·armlogMantBaseF32+8(SB)/4, $0x3f3504f3
DATA ·armlogMantBaseF32+12(SB)/4, $0x3f3504f3
GLOBL ·armlogMantBaseF32(SB), RODATA, $16

DATA ·armlogMantMaskF32+0(SB)/4, $0x007fffff
DATA ·armlogMantMaskF32+4(SB)/4, $0x007fffff
DATA ·armlogMantMaskF32+8(SB)/4, $0x007fffff
DATA ·armlogMantMaskF32+12(SB)/4, $0x007fffff
GLOBL ·armlogMantMaskF32(SB), RODATA, $16

DATA ·armlogExpBiasF32+0(SB)/4, $0x0000007f
DATA ·armlogExpBiasF32+4(SB)/4, $0x0000007f
DATA ·armlogExpBiasF32+8(SB)/4, $0x0000007f
DATA ·armlogExpBiasF32+12(SB)/4, $0x0000007f
GLOBL ·armlogExpBiasF32(SB), RODATA, $16

DATA ·armlogNeg23F32+0(SB)/4, $0xffffffe9
DATA ·armlogNeg23F32+4(SB)/4, $0xffffffe9
DATA ·armlogNeg23F32+8(SB)/4, $0xffffffe9
DATA ·armlogNeg23F32+12(SB)/4, $0xffffffe9
GLOBL ·armlogNeg23F32(SB), RODATA, $16

DATA ·armlogT1C1F32+0(SB)/4, $0x3e789e26
DATA ·armlogT1C1F32+4(SB)/4, $0x3e789e26
DATA ·armlogT1C1F32+8(SB)/4, $0x3e789e26
DATA ·armlogT1C1F32+12(SB)/4, $0x3e789e26
GLOBL ·armlogT1C1F32(SB), RODATA, $16

DATA ·armlogT1C0F32+0(SB)/4, $0x3eccce13
DATA ·armlogT1C0F32+4(SB)/4, $0x3eccce13
DATA ·armlogT1C0F32+8(SB)/4, $0x3eccce13
DATA ·armlogT1C0F32+12(SB)/4, $0x3eccce13
GLOBL ·armlogT1C0F32(SB), RODATA, $16

DATA ·armlogT2C1F32+0(SB)/4, $0x3e91e9ee
DATA ·armlogT2C1F32+4(SB)/4, $0x3e91e9ee
DATA ·armlogT2C1F32+8(SB)/4, $0x3e91e9ee
DATA ·armlogT2C1F32+12(SB)/4, $0x3e91e9ee
GLOBL ·armlogT2C1F32(SB), RODATA, $16

DATA ·armlogT2C0F32+0(SB)/4, $0x3f2aaaaa
DATA ·armlogT2C0F32+4(SB)/4, $0x3f2aaaaa
DATA ·armlogT2C0F32+8(SB)/4, $0x3f2aaaaa
DATA ·armlogT2C0F32+12(SB)/4, $0x3f2aaaaa
GLOBL ·armlogT2C0F32(SB), RODATA, $16

DATA ·armlogTwoF32+0(SB)/4, $0x40000000
DATA ·armlogTwoF32+4(SB)/4, $0x40000000
DATA ·armlogTwoF32+8(SB)/4, $0x40000000
DATA ·armlogTwoF32+12(SB)/4, $0x40000000
GLOBL ·armlogTwoF32(SB), RODATA, $16

DATA ·armlogHalfF32+0(SB)/4, $0x3f000000
DATA ·armlogHalfF32+4(SB)/4, $0x3f000000
DATA ·armlogHalfF32+8(SB)/4, $0x3f000000
DATA ·armlogHalfF32+12(SB)/4, $0x3f000000
GLOBL ·armlogHalfF32(SB), RODATA, $16

DATA ·armlogInfF32+0(SB)/4, $0x7f800000
DATA ·armlogInfF32+4(SB)/4, $0x7f800000
DATA ·armlogInfF32+8(SB)/4, $0x7f800000
DATA ·armlogInfF32+12(SB)/4, $0x7f800000
GLOBL ·armlogInfF32(SB), RODATA, $16

DATA ·armlogNegInfF32+0(SB)/4, $0xff800000
DATA ·armlogNegInfF32+4(SB)/4, $0xff800000
DATA ·armlogNegInfF32+8(SB)/4, $0xff800000
DATA ·armlogNegInfF32+12(SB)/4, $0xff800000
GLOBL ·armlogNegInfF32(SB), RODATA, $16


TEXT ·logF32(SB), NOSPLIT, $0-24
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD n+16(FP), R2
	CBZ  R2, done
	MOVD $·armlogSmallestF32(SB), R4
	MOVD $·armlogScale23F32(SB), R5
	MOVD $·armlogBiasAddF32(SB), R6
	MOVD $·armlogMantBaseF32(SB), R7
	MOVD $·armlogMantMaskF32(SB), R8
	MOVD $·armlogExpBiasF32(SB), R9
	MOVD $·armlogNeg23F32(SB), R10
	MOVD $·armlogT1C1F32(SB), R11
	MOVD $·armlogT1C0F32(SB), R12
	MOVD $·armlogT2C1F32(SB), R13
	MOVD $·armlogT2C0F32(SB), R14
	MOVD $·armexpLog2HiF32(SB), R15
	MOVD $·armexpLog2LoF32(SB), R16
	MOVD $·armlogTwoF32(SB), R17
	MOVD $·armlogHalfF32(SB), R22
	MOVD $·armlogInfF32(SB), R23
	MOVD $·armlogNegInfF32(SB), R24
	VLD1 (R4), [V12.S4]
	VLD1 (R5), [V13.S4]
	VLD1 (R6), [V14.S4]
	VLD1 (R7), [V15.S4]
	VLD1 (R8), [V16.S4]
	VLD1 (R9), [V17.S4]
	VLD1 (R10), [V18.S4]
	VLD1 (R11), [V19.S4]
	VLD1 (R12), [V20.S4]
	VLD1 (R13), [V21.S4]
	VLD1 (R14), [V22.S4]
	VLD1 (R15), [V23.S4]
	VLD1 (R16), [V24.S4]
	VLD1 (R17), [V26.S4]
	VLD1 (R22), [V27.S4]
	VLD1 (R23), [V28.S4]
	VLD1 (R24), [V29.S4]
	VLD1 (R12), [V25.S4]
	MOVD $·armexpOneF32(SB), R21
	VLD1 (R21), [V25.S4]
	VEOR V30.B16, V30.B16, V30.B16
	VCMEQ V31.B16, V31.B16, V31.B16
loop:
	VLD1 (R1), [V0.S4]
	VFCMGT V0.S4, V12.S4, V2.S4
	VFCMEQ V30.S4, V0.S4, V3.S4
	VEOR V31.B16, V3.B16, V3.B16
	VAND V3.B16, V2.B16, V2.B16
	VFMUL V13.S4, V0.S4, V4.S4
	VORR V0.B16, V0.B16, V1.B16
	VBIT V2.B16, V4.B16, V1.B16
	VADD V14.S4, V1.S4, V5.S4
	VUSHR $23, V5.S4, V6.S4
	VSUB V17.S4, V6.S4, V6.S4
	VAND V2.B16, V18.B16, V7.B16
	VADD V7.S4, V6.S4, V6.S4
	VAND V16.B16, V5.B16, V5.B16
	VADD V15.S4, V5.S4, V5.S4
	VORR V5.B16, V5.B16, V1.B16
	VFSUB V25.S4, V1.S4, V7.S4
	VFADD V7.S4, V26.S4, V8.S4
	VFDIV V8.S4, V7.S4, V8.S4
	VFMUL V8.S4, V8.S4, V9.S4
	VFMUL V9.S4, V9.S4, V10.S4
	VORR V20.B16, V20.B16, V11.B16
	VFMLA V10.S4, V19.S4, V11.S4
	VFMUL V10.S4, V11.S4, V11.S4
	VORR V22.B16, V22.B16, V3.B16
	VFMLA V10.S4, V21.S4, V3.S4
	VFMUL V9.S4, V3.S4, V3.S4
	VFADD V3.S4, V11.S4, V3.S4
	VFMUL V27.S4, V7.S4, V4.S4
	VFMUL V7.S4, V4.S4, V4.S4
	VSCVTF V6.S4, V9.S4
	VFMUL V24.S4, V9.S4, V5.S4
	VORR V5.B16, V5.B16, V10.B16
	VFADD V4.S4, V3.S4, V11.S4
	VFMLA V8.S4, V11.S4, V10.S4
	VFSUB V4.S4, V10.S4, V10.S4
	VFADD V7.S4, V10.S4, V10.S4
	VFMLA V9.S4, V23.S4, V10.S4
	VFCMEQ V30.S4, V0.S4, V3.S4
	VBIT V3.B16, V29.B16, V10.B16
	VFCMEQ V28.S4, V0.S4, V3.S4
	VBIT V3.B16, V28.B16, V10.B16
	VFCMGE V30.S4, V0.S4, V3.S4
	VEOR V31.B16, V3.B16, V3.B16
	VBIT V3.B16, V31.B16, V10.B16
	VST1 [V10.S4], (R0)
	ADD  $16, R1
	ADD  $16, R0
	SUB  $4, R2
	CBNZ R2, loop
done:
	RET
DATA ·armlogSmallestF64+0(SB)/8, $0x0010000000000000
DATA ·armlogSmallestF64+8(SB)/8, $0x0010000000000000
GLOBL ·armlogSmallestF64(SB), RODATA, $16

DATA ·armlogScale54F64+0(SB)/8, $0x4350000000000000
DATA ·armlogScale54F64+8(SB)/8, $0x4350000000000000
GLOBL ·armlogScale54F64(SB), RODATA, $16

DATA ·armlogBiasAddF64+0(SB)/8, $0x0000000000095f62
DATA ·armlogBiasAddF64+8(SB)/8, $0x0000000000095f62
GLOBL ·armlogBiasAddF64(SB), RODATA, $16

DATA ·armlogMantBaseF64+0(SB)/8, $0x000000003fe6a09e
DATA ·armlogMantBaseF64+8(SB)/8, $0x000000003fe6a09e
GLOBL ·armlogMantBaseF64(SB), RODATA, $16

DATA ·armlogMantMaskF64+0(SB)/8, $0x00000000000fffff
DATA ·armlogMantMaskF64+8(SB)/8, $0x00000000000fffff
GLOBL ·armlogMantMaskF64(SB), RODATA, $16

DATA ·armlogExpBiasF64+0(SB)/8, $0x00000000000003ff
DATA ·armlogExpBiasF64+8(SB)/8, $0x00000000000003ff
GLOBL ·armlogExpBiasF64(SB), RODATA, $16

DATA ·armlogNeg54F64+0(SB)/8, $0xffffffffffffffca
DATA ·armlogNeg54F64+8(SB)/8, $0xffffffffffffffca
GLOBL ·armlogNeg54F64(SB), RODATA, $16

DATA ·armlogMask32F64+0(SB)/8, $0x00000000ffffffff
DATA ·armlogMask32F64+8(SB)/8, $0x00000000ffffffff
GLOBL ·armlogMask32F64(SB), RODATA, $16

DATA ·armlogT1C2F64+0(SB)/8, $0x3fc39a09d078c69f
DATA ·armlogT1C2F64+8(SB)/8, $0x3fc39a09d078c69f
GLOBL ·armlogT1C2F64(SB), RODATA, $16

DATA ·armlogT1C1F64+0(SB)/8, $0x3fcc71c51d8e78af
DATA ·armlogT1C1F64+8(SB)/8, $0x3fcc71c51d8e78af
GLOBL ·armlogT1C1F64(SB), RODATA, $16

DATA ·armlogT1C0F64+0(SB)/8, $0x3fd999999997fa04
DATA ·armlogT1C0F64+8(SB)/8, $0x3fd999999997fa04
GLOBL ·armlogT1C0F64(SB), RODATA, $16

DATA ·armlogT2C3F64+0(SB)/8, $0x3fc2f112df3e5244
DATA ·armlogT2C3F64+8(SB)/8, $0x3fc2f112df3e5244
GLOBL ·armlogT2C3F64(SB), RODATA, $16

DATA ·armlogT2C2F64+0(SB)/8, $0x3fc7466496cb03de
DATA ·armlogT2C2F64+8(SB)/8, $0x3fc7466496cb03de
GLOBL ·armlogT2C2F64(SB), RODATA, $16

DATA ·armlogT2C1F64+0(SB)/8, $0x3fd2492494229359
DATA ·armlogT2C1F64+8(SB)/8, $0x3fd2492494229359
GLOBL ·armlogT2C1F64(SB), RODATA, $16

DATA ·armlogT2C0F64+0(SB)/8, $0x3fe5555555555593
DATA ·armlogT2C0F64+8(SB)/8, $0x3fe5555555555593
GLOBL ·armlogT2C0F64(SB), RODATA, $16

DATA ·armlogTwoF64+0(SB)/8, $0x4000000000000000
DATA ·armlogTwoF64+8(SB)/8, $0x4000000000000000
GLOBL ·armlogTwoF64(SB), RODATA, $16

DATA ·armlogHalfF64+0(SB)/8, $0x3fe0000000000000
DATA ·armlogHalfF64+8(SB)/8, $0x3fe0000000000000
GLOBL ·armlogHalfF64(SB), RODATA, $16

DATA ·armlogInfF64+0(SB)/8, $0x7ff0000000000000
DATA ·armlogInfF64+8(SB)/8, $0x7ff0000000000000
GLOBL ·armlogInfF64(SB), RODATA, $16

DATA ·armlogNegInfF64+0(SB)/8, $0xfff0000000000000
DATA ·armlogNegInfF64+8(SB)/8, $0xfff0000000000000
GLOBL ·armlogNegInfF64(SB), RODATA, $16

TEXT ·logF64(SB), NOSPLIT, $0-24
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD n+16(FP), R2
	CBZ  R2, done
	MOVD $·armlogSmallestF64(SB), R4
	MOVD $·armlogScale54F64(SB), R5
	MOVD $·armlogBiasAddF64(SB), R6
	MOVD $·armlogMantBaseF64(SB), R7
	MOVD $·armlogMantMaskF64(SB), R8
	MOVD $·armlogExpBiasF64(SB), R9
	MOVD $·armlogNeg54F64(SB), R10
	MOVD $·armlogMask32F64(SB), R11
	MOVD $·armlogT1C2F64(SB), R12
	MOVD $·armlogT1C1F64(SB), R13
	MOVD $·armlogT1C0F64(SB), R14
	MOVD $·armlogT2C3F64(SB), R15
	MOVD $·armlogT2C2F64(SB), R16
	MOVD $·armlogT2C1F64(SB), R17
	MOVD $·armlogT2C0F64(SB), R19
	MOVD $·armexpLog2HiF64(SB), R20
	MOVD $·armexpLog2LoF64(SB), R21
	MOVD $·armexpOneF64(SB), R22
	MOVD $·armlogTwoF64(SB), R23
	MOVD $·armlogHalfF64(SB), R24
	MOVD $·armlogInfF64(SB), R25
	MOVD $·armlogNegInfF64(SB), R26
	VLD1 (R6), [V10.D2]
	VLD1 (R7), [V11.D2]
	VLD1 (R8), [V12.D2]
	VLD1 (R9), [V13.D2]
	VLD1 (R10), [V14.D2]
	VLD1 (R11), [V15.D2]
	VLD1 (R12), [V16.D2]
	VLD1 (R13), [V17.D2]
	VLD1 (R14), [V18.D2]
	VLD1 (R15), [V19.D2]
	VLD1 (R16), [V20.D2]
	VLD1 (R17), [V21.D2]
	VLD1 (R19), [V22.D2]
	VLD1 (R20), [V23.D2]
	VLD1 (R21), [V24.D2]
	VLD1 (R22), [V25.D2]
	VLD1 (R23), [V26.D2]
	VLD1 (R24), [V27.D2]
	VLD1 (R25), [V28.D2]
	VLD1 (R26), [V29.D2]
	VEOR V30.B16, V30.B16, V30.B16
	VCMEQ V31.B16, V31.B16, V31.B16
loop:
	VLD1 (R1), [V0.D2]
	VLD1 (R4), [V8.D2]
	VLD1 (R5), [V9.D2]
	VFCMGT V0.D2, V8.D2, V5.D2
	VFCMEQ V30.D2, V0.D2, V6.D2
	VEOR V31.B16, V6.B16, V6.B16
	VAND V6.B16, V5.B16, V5.B16
	VFMUL V9.D2, V0.D2, V1.D2
	VORR V0.B16, V0.B16, V3.B16
	VBIT V5.B16, V1.B16, V3.B16
	VUSHR $32, V0.D2, V1.D2
	VADD V10.D2, V1.D2, V1.D2
	VSSHR $20, V1.D2, V6.D2
	VSUB V13.D2, V6.D2, V6.D2
	VAND V5.B16, V14.B16, V7.B16
	VADD V7.D2, V6.D2, V6.D2
	VSCVTF V6.D2, V2.D2
	VAND V12.B16, V1.B16, V1.B16
	VADD V11.D2, V1.D2, V1.D2
	VSHL $32, V1.D2, V1.D2
	VAND V15.B16, V3.B16, V3.B16
	VORR V3.B16, V1.B16, V3.B16
	VFSUB V25.D2, V3.D2, V3.D2
	VFADD V3.D2, V26.D2, V4.D2
	VFDIV V4.D2, V3.D2, V4.D2
	VFMUL V4.D2, V4.D2, V5.D2
	VFMUL V5.D2, V5.D2, V7.D2
	VORR V17.B16, V17.B16, V8.B16
	VFMLA V7.D2, V16.D2, V8.D2
	VORR V18.B16, V18.B16, V9.B16
	VFMLA V7.D2, V8.D2, V9.D2
	VFMUL V7.D2, V9.D2, V1.D2
	VORR V20.B16, V20.B16, V8.B16
	VFMLA V7.D2, V19.D2, V8.D2
	VORR V21.B16, V21.B16, V9.B16
	VFMLA V7.D2, V8.D2, V9.D2
	VORR V22.B16, V22.B16, V8.B16
	VFMLA V7.D2, V9.D2, V8.D2
	VFMUL V5.D2, V8.D2, V6.D2
	VFADD V1.D2, V6.D2, V6.D2
	VFMUL V27.D2, V3.D2, V1.D2
	VFMUL V3.D2, V1.D2, V1.D2
	VFMUL V24.D2, V2.D2, V5.D2
	VORR V5.B16, V5.B16, V7.B16
	VFADD V1.D2, V6.D2, V5.D2
	VFMLA V4.D2, V5.D2, V7.D2
	VFSUB V1.D2, V7.D2, V7.D2
	VFADD V3.D2, V7.D2, V7.D2
	VFMLA V2.D2, V23.D2, V7.D2
	VFCMEQ V30.D2, V0.D2, V5.D2
	VBIT V5.B16, V29.B16, V7.B16
	VFCMEQ V28.D2, V0.D2, V5.D2
	VBIT V5.B16, V28.B16, V7.B16
	VFCMGE V30.D2, V0.D2, V5.D2
	VEOR V31.B16, V5.B16, V5.B16
	VBIT V5.B16, V31.B16, V7.B16
	VST1 [V7.D2], (R0)
	ADD  $16, R1
	ADD  $16, R0
	SUB  $2, R2
	CBNZ R2, loop
done:
	RET
DATA ·armlog2Scale25F32+0(SB)/4, $0x4c000000
DATA ·armlog2Scale25F32+4(SB)/4, $0x4c000000
DATA ·armlog2Scale25F32+8(SB)/4, $0x4c000000
DATA ·armlog2Scale25F32+12(SB)/4, $0x4c000000
GLOBL ·armlog2Scale25F32(SB), RODATA, $16

DATA ·armlog2Neg25F32+0(SB)/4, $0xffffffe7
DATA ·armlog2Neg25F32+4(SB)/4, $0xffffffe7
DATA ·armlog2Neg25F32+8(SB)/4, $0xffffffe7
DATA ·armlog2Neg25F32+12(SB)/4, $0xffffffe7
GLOBL ·armlog2Neg25F32(SB), RODATA, $16

DATA ·armlog2InvLog2F32+0(SB)/4, $0x3fb8aa3b
DATA ·armlog2InvLog2F32+4(SB)/4, $0x3fb8aa3b
DATA ·armlog2InvLog2F32+8(SB)/4, $0x3fb8aa3b
DATA ·armlog2InvLog2F32+12(SB)/4, $0x3fb8aa3b
GLOBL ·armlog2InvLog2F32(SB), RODATA, $16

DATA ·armlog2InvLog2HiF64+0(SB)/8, $0x3ff7154765200000
DATA ·armlog2InvLog2HiF64+8(SB)/8, $0x3ff7154765200000
GLOBL ·armlog2InvLog2HiF64(SB), RODATA, $16

DATA ·armlog2InvLog2LoF64+0(SB)/8, $0x3de705fc2eefa200
DATA ·armlog2InvLog2LoF64+8(SB)/8, $0x3de705fc2eefa200
GLOBL ·armlog2InvLog2LoF64(SB), RODATA, $16

DATA ·armlog2HiMaskF64+0(SB)/8, $0xffffffff00000000
DATA ·armlog2HiMaskF64+8(SB)/8, $0xffffffff00000000
GLOBL ·armlog2HiMaskF64(SB), RODATA, $16

TEXT ·log2F32(SB), NOSPLIT, $0-24
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD n+16(FP), R2
	CBZ  R2, done
	MOVD $·armlogSmallestF32(SB), R4
	MOVD $·armlog2Scale25F32(SB), R5
	MOVD $·armlogBiasAddF32(SB), R6
	MOVD $·armlogMantBaseF32(SB), R7
	MOVD $·armlogMantMaskF32(SB), R8
	MOVD $·armlogExpBiasF32(SB), R9
	MOVD $·armlog2Neg25F32(SB), R10
	MOVD $·armlogT1C1F32(SB), R11
	MOVD $·armlogT1C0F32(SB), R12
	MOVD $·armlogT2C1F32(SB), R13
	MOVD $·armlogT2C0F32(SB), R14
	MOVD $·armlog2InvLog2F32(SB), R15
	MOVD $·armexpOneF32(SB), R16
	MOVD $·armlogTwoF32(SB), R17
	MOVD $·armlogHalfF32(SB), R19
	MOVD $·armlogInfF32(SB), R20
	MOVD $·armlogNegInfF32(SB), R21
	VLD1 (R4), [V12.S4]
	VLD1 (R5), [V13.S4]
	VLD1 (R6), [V14.S4]
	VLD1 (R7), [V15.S4]
	VLD1 (R8), [V16.S4]
	VLD1 (R9), [V17.S4]
	VLD1 (R10), [V18.S4]
	VLD1 (R11), [V19.S4]
	VLD1 (R12), [V20.S4]
	VLD1 (R13), [V21.S4]
	VLD1 (R14), [V22.S4]
	VLD1 (R15), [V23.S4]
	VLD1 (R16), [V24.S4]
	VLD1 (R17), [V25.S4]
	VLD1 (R19), [V26.S4]
	VLD1 (R20), [V27.S4]
	VLD1 (R21), [V28.S4]
	VEOR V29.B16, V29.B16, V29.B16
	VCMEQ V30.B16, V30.B16, V30.B16
loop:
	VLD1 (R1), [V0.S4]
	VFCMGT V0.S4, V12.S4, V2.S4
	VFCMEQ V29.S4, V0.S4, V3.S4
	VEOR V30.B16, V3.B16, V3.B16
	VAND V3.B16, V2.B16, V2.B16
	VFMUL V13.S4, V0.S4, V4.S4
	VORR V0.B16, V0.B16, V1.B16
	VBIT V2.B16, V4.B16, V1.B16
	VADD V14.S4, V1.S4, V5.S4
	VUSHR $23, V5.S4, V6.S4
	VSUB V17.S4, V6.S4, V6.S4
	VAND V2.B16, V18.B16, V7.B16
	VADD V7.S4, V6.S4, V6.S4
	VAND V16.B16, V5.B16, V5.B16
	VADD V15.S4, V5.S4, V5.S4
	VORR V5.B16, V5.B16, V1.B16
	VFSUB V24.S4, V1.S4, V7.S4
	VFADD V7.S4, V25.S4, V8.S4
	VFDIV V8.S4, V7.S4, V8.S4
	VFMUL V8.S4, V8.S4, V9.S4
	VFMUL V9.S4, V9.S4, V10.S4
	VORR V20.B16, V20.B16, V11.B16
	VFMLA V10.S4, V19.S4, V11.S4
	VFMUL V10.S4, V11.S4, V11.S4
	VORR V22.B16, V22.B16, V3.B16
	VFMLA V10.S4, V21.S4, V3.S4
	VFMUL V9.S4, V3.S4, V3.S4
	VFADD V3.S4, V11.S4, V3.S4
	VFMUL V26.S4, V7.S4, V4.S4
	VFMUL V7.S4, V4.S4, V4.S4
	VFADD V4.S4, V3.S4, V9.S4
	VFNEG V4.S4, V10.S4
	VFMLA V8.S4, V9.S4, V10.S4
	VFADD V7.S4, V10.S4, V10.S4
	VSCVTF V6.S4, V9.S4
	VFMLA V10.S4, V23.S4, V9.S4
	VFCMEQ V29.S4, V0.S4, V3.S4
	VBIT V3.B16, V28.B16, V9.B16
	VFCMEQ V27.S4, V0.S4, V3.S4
	VBIT V3.B16, V27.B16, V9.B16
	VFCMGE V29.S4, V0.S4, V3.S4
	VEOR V30.B16, V3.B16, V3.B16
	VBIT V3.B16, V30.B16, V9.B16
	VST1 [V9.S4], (R0)
	ADD  $16, R1
	ADD  $16, R0
	SUB  $4, R2
	CBNZ R2, loop
done:
	RET
TEXT ·log2F64(SB), NOSPLIT, $0-24
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD n+16(FP), R2
	CBZ  R2, done
	MOVD $·armlogSmallestF64(SB), R4
	MOVD $·armlogScale54F64(SB), R5
	MOVD $·armlogBiasAddF64(SB), R6
	MOVD $·armlogMantBaseF64(SB), R7
	MOVD $·armlogMantMaskF64(SB), R8
	MOVD $·armlogExpBiasF64(SB), R9
	MOVD $·armlogNeg54F64(SB), R10
	MOVD $·armlogMask32F64(SB), R11
	MOVD $·armlogT1C2F64(SB), R12
	MOVD $·armlogT1C1F64(SB), R13
	MOVD $·armlogT1C0F64(SB), R14
	MOVD $·armlogT2C3F64(SB), R15
	MOVD $·armlogT2C2F64(SB), R16
	MOVD $·armlogT2C1F64(SB), R17
	MOVD $·armlogT2C0F64(SB), R19
	MOVD $·armlog2InvLog2HiF64(SB), R20
	MOVD $·armlog2InvLog2LoF64(SB), R21
	MOVD $·armexpOneF64(SB), R22
	MOVD $·armlogTwoF64(SB), R23
	MOVD $·armlogHalfF64(SB), R24
	MOVD $·armlogInfF64(SB), R25
	MOVD $·armlogNegInfF64(SB), R26
	MOVD $·armlog2HiMaskF64(SB), R27
	VLD1 (R6), [V10.D2]
	VLD1 (R7), [V11.D2]
	VLD1 (R8), [V12.D2]
	VLD1 (R9), [V13.D2]
	VLD1 (R10), [V14.D2]
	VLD1 (R11), [V15.D2]
	VLD1 (R12), [V16.D2]
	VLD1 (R13), [V17.D2]
	VLD1 (R14), [V18.D2]
	VLD1 (R15), [V19.D2]
	VLD1 (R16), [V20.D2]
	VLD1 (R17), [V21.D2]
	VLD1 (R19), [V22.D2]
	VLD1 (R20), [V23.D2]
	VLD1 (R21), [V24.D2]
	VLD1 (R22), [V25.D2]
	VLD1 (R23), [V26.D2]
	VLD1 (R24), [V27.D2]
	VLD1 (R25), [V28.D2]
	VLD1 (R26), [V29.D2]
	VEOR V30.B16, V30.B16, V30.B16
	VCMEQ V31.B16, V31.B16, V31.B16
loop:
	VLD1 (R1), [V0.D2]
	VLD1 (R4), [V8.D2]
	VLD1 (R5), [V9.D2]
	VFCMGT V0.D2, V8.D2, V5.D2
	VFCMEQ V30.D2, V0.D2, V6.D2
	VEOR V31.B16, V6.B16, V6.B16
	VAND V6.B16, V5.B16, V5.B16
	VFMUL V9.D2, V0.D2, V1.D2
	VORR V0.B16, V0.B16, V3.B16
	VBIT V5.B16, V1.B16, V3.B16
	VUSHR $32, V0.D2, V1.D2
	VADD V10.D2, V1.D2, V1.D2
	VSSHR $20, V1.D2, V6.D2
	VSUB V13.D2, V6.D2, V6.D2
	VAND V5.B16, V14.B16, V7.B16
	VADD V7.D2, V6.D2, V6.D2
	VSCVTF V6.D2, V2.D2
	VAND V12.B16, V1.B16, V1.B16
	VADD V11.D2, V1.D2, V1.D2
	VSHL $32, V1.D2, V1.D2
	VAND V15.B16, V3.B16, V3.B16
	VORR V3.B16, V1.B16, V3.B16
	VFSUB V25.D2, V3.D2, V3.D2
	VFADD V3.D2, V26.D2, V4.D2
	VFDIV V4.D2, V3.D2, V4.D2
	VFMUL V4.D2, V4.D2, V5.D2
	VFMUL V5.D2, V5.D2, V7.D2
	VORR V17.B16, V17.B16, V8.B16
	VFMLA V7.D2, V16.D2, V8.D2
	VORR V18.B16, V18.B16, V9.B16
	VFMLA V7.D2, V8.D2, V9.D2
	VFMUL V7.D2, V9.D2, V1.D2
	VORR V20.B16, V20.B16, V8.B16
	VFMLA V7.D2, V19.D2, V8.D2
	VORR V21.B16, V21.B16, V9.B16
	VFMLA V7.D2, V8.D2, V9.D2
	VORR V22.B16, V22.B16, V8.B16
	VFMLA V7.D2, V9.D2, V8.D2
	VFMUL V5.D2, V8.D2, V6.D2
	VFADD V1.D2, V6.D2, V6.D2
	VFMUL V27.D2, V3.D2, V1.D2
	VFMUL V3.D2, V1.D2, V1.D2
	VFSUB V1.D2, V3.D2, V5.D2
	VLD1 (R27), [V8.D2]
	VAND V8.B16, V5.B16, V5.B16
	VFSUB V5.D2, V3.D2, V7.D2
	VFSUB V1.D2, V7.D2, V7.D2
	VFADD V1.D2, V6.D2, V9.D2
	VFMLA V4.D2, V9.D2, V7.D2
	VFMUL V23.D2, V5.D2, V9.D2
	VFMUL V23.D2, V7.D2, V8.D2
	VFADD V5.D2, V7.D2, V7.D2
	VFMLA V7.D2, V24.D2, V8.D2
	VFADD V2.D2, V9.D2, V6.D2
	VFSUB V6.D2, V2.D2, V5.D2
	VFADD V9.D2, V5.D2, V5.D2
	VFADD V5.D2, V8.D2, V8.D2
	VFADD V6.D2, V8.D2, V6.D2
	VFCMEQ V30.D2, V0.D2, V5.D2
	VBIT V5.B16, V29.B16, V6.B16
	VFCMEQ V28.D2, V0.D2, V5.D2
	VBIT V5.B16, V28.B16, V6.B16
	VFCMGE V30.D2, V0.D2, V5.D2
	VEOR V31.B16, V5.B16, V5.B16
	VBIT V5.B16, V31.B16, V6.B16
	VST1 [V6.D2], (R0)
	ADD  $16, R1
	ADD  $16, R0
	SUB  $2, R2
	CBNZ R2, loop
done:
	RET
DATA ·armlog10TwoLoF32+0(SB)/4, $0x355427db
DATA ·armlog10TwoLoF32+4(SB)/4, $0x355427db
DATA ·armlog10TwoLoF32+8(SB)/4, $0x355427db
DATA ·armlog10TwoLoF32+12(SB)/4, $0x355427db
GLOBL ·armlog10TwoLoF32(SB), RODATA, $16

DATA ·armlog10IvLoF32+0(SB)/4, $0xb804ead9
DATA ·armlog10IvLoF32+4(SB)/4, $0xb804ead9
DATA ·armlog10IvLoF32+8(SB)/4, $0xb804ead9
DATA ·armlog10IvLoF32+12(SB)/4, $0xb804ead9
GLOBL ·armlog10IvLoF32(SB), RODATA, $16

DATA ·armlog10IvHiF32+0(SB)/4, $0x3ede6000
DATA ·armlog10IvHiF32+4(SB)/4, $0x3ede6000
DATA ·armlog10IvHiF32+8(SB)/4, $0x3ede6000
DATA ·armlog10IvHiF32+12(SB)/4, $0x3ede6000
GLOBL ·armlog10IvHiF32(SB), RODATA, $16

DATA ·armlog10TwoHiF32+0(SB)/4, $0x3e9a2080
DATA ·armlog10TwoHiF32+4(SB)/4, $0x3e9a2080
DATA ·armlog10TwoHiF32+8(SB)/4, $0x3e9a2080
DATA ·armlog10TwoHiF32+12(SB)/4, $0x3e9a2080
GLOBL ·armlog10TwoHiF32(SB), RODATA, $16

DATA ·armlog10HiMaskF32+0(SB)/4, $0xfffff000
DATA ·armlog10HiMaskF32+4(SB)/4, $0xfffff000
DATA ·armlog10HiMaskF32+8(SB)/4, $0xfffff000
DATA ·armlog10HiMaskF32+12(SB)/4, $0xfffff000
GLOBL ·armlog10HiMaskF32(SB), RODATA, $16


TEXT ·log10F32(SB), NOSPLIT, $0-24
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD n+16(FP), R2
	CBZ  R2, done
	MOVD $·armlogSmallestF32(SB), R4
	MOVD $·armlog2Scale25F32(SB), R5
	MOVD $·armlogBiasAddF32(SB), R6
	MOVD $·armlogMantBaseF32(SB), R7
	MOVD $·armlogMantMaskF32(SB), R8
	MOVD $·armlogExpBiasF32(SB), R9
	MOVD $·armlog2Neg25F32(SB), R10
	MOVD $·armlogT1C1F32(SB), R11
	MOVD $·armlogT1C0F32(SB), R12
	MOVD $·armlogT2C1F32(SB), R13
	MOVD $·armlogT2C0F32(SB), R14
	MOVD $·armlog10TwoLoF32(SB), R15
	MOVD $·armlog10IvLoF32(SB), R16
	MOVD $·armlog10IvHiF32(SB), R17
	MOVD $·armlog10TwoHiF32(SB), R19
	MOVD $·armlog10HiMaskF32(SB), R27
	MOVD $·armexpOneF32(SB), R20
	MOVD $·armlogTwoF32(SB), R21
	MOVD $·armlogHalfF32(SB), R22
	MOVD $·armlogInfF32(SB), R23
	MOVD $·armlogNegInfF32(SB), R24
	VLD1 (R4), [V12.S4]
	VLD1 (R5), [V13.S4]
	VLD1 (R6), [V14.S4]
	VLD1 (R7), [V15.S4]
	VLD1 (R8), [V16.S4]
	VLD1 (R9), [V17.S4]
	VLD1 (R10), [V18.S4]
	VLD1 (R11), [V19.S4]
	VLD1 (R12), [V20.S4]
	VLD1 (R13), [V21.S4]
	VLD1 (R14), [V22.S4]
	VLD1 (R15), [V23.S4]
	VLD1 (R16), [V24.S4]
	VLD1 (R17), [V25.S4]
	VLD1 (R19), [V26.S4]
	VLD1 (R20), [V27.S4]
	VLD1 (R21), [V28.S4]
	VLD1 (R22), [V29.S4]
	VLD1 (R23), [V30.S4]
	VLD1 (R24), [V31.S4]
loop:
	VLD1 (R1), [V0.S4]
	VEOR V11.B16, V11.B16, V11.B16
	VFCMEQ V11.S4, V0.S4, V3.S4
	VCMEQ V11.B16, V11.B16, V11.B16
	VEOR V11.B16, V3.B16, V3.B16
	VFCMGT V0.S4, V12.S4, V2.S4
	VAND V3.B16, V2.B16, V2.B16
	VFMUL V13.S4, V0.S4, V4.S4
	VORR V0.B16, V0.B16, V1.B16
	VBIT V2.B16, V4.B16, V1.B16
	VADD V14.S4, V1.S4, V5.S4
	VUSHR $23, V5.S4, V6.S4
	VSUB V17.S4, V6.S4, V6.S4
	VAND V2.B16, V18.B16, V7.B16
	VADD V7.S4, V6.S4, V6.S4
	VAND V16.B16, V5.B16, V5.B16
	VADD V15.S4, V5.S4, V5.S4
	VORR V5.B16, V5.B16, V1.B16
	VFSUB V27.S4, V1.S4, V7.S4
	VFADD V7.S4, V28.S4, V8.S4
	VFDIV V8.S4, V7.S4, V8.S4
	VFMUL V8.S4, V8.S4, V9.S4
	VFMUL V9.S4, V9.S4, V10.S4
	VORR V20.B16, V20.B16, V11.B16
	VFMLA V10.S4, V19.S4, V11.S4
	VFMUL V10.S4, V11.S4, V11.S4
	VORR V22.B16, V22.B16, V3.B16
	VFMLA V10.S4, V21.S4, V3.S4
	VFMUL V9.S4, V3.S4, V3.S4
	VFADD V3.S4, V11.S4, V3.S4
	VFMUL V29.S4, V7.S4, V4.S4
	VFMUL V7.S4, V4.S4, V4.S4
	VFSUB V4.S4, V7.S4, V5.S4
	VLD1 (R27), [V11.S4]
	VAND V11.B16, V5.B16, V9.B16
	VFSUB V9.S4, V7.S4, V10.S4
	VFSUB V4.S4, V10.S4, V10.S4
	VFADD V4.S4, V3.S4, V5.S4
	VFMLA V8.S4, V5.S4, V10.S4
	VSCVTF V6.S4, V11.S4
	VFMUL V23.S4, V11.S4, V5.S4
	VFADD V9.S4, V10.S4, V6.S4
	VFMLA V6.S4, V24.S4, V5.S4
	VFMLA V10.S4, V25.S4, V5.S4
	VFMLA V9.S4, V25.S4, V5.S4
	VFMLA V11.S4, V26.S4, V5.S4
	VEOR V11.B16, V11.B16, V11.B16
	VFCMEQ V11.S4, V0.S4, V3.S4
	VBIT V3.B16, V31.B16, V5.B16
	VFCMEQ V30.S4, V0.S4, V3.S4
	VBIT V3.B16, V30.B16, V5.B16
	VFCMGE V11.S4, V0.S4, V3.S4
	VCMEQ V11.B16, V11.B16, V11.B16
	VEOR V11.B16, V3.B16, V3.B16
	VBIT V3.B16, V11.B16, V5.B16
	VST1 [V5.S4], (R0)
	ADD  $16, R1
	ADD  $16, R0
	SUB  $4, R2
	CBNZ R2, loop
done:
	RET
DATA ·armlog10IvHiF64+0(SB)/8, $0x3fdbcb7b15200000
DATA ·armlog10IvHiF64+8(SB)/8, $0x3fdbcb7b15200000
GLOBL ·armlog10IvHiF64(SB), RODATA, $16

DATA ·armlog10IvLoF64+0(SB)/8, $0x3dbb9438ca9aadd5
DATA ·armlog10IvLoF64+8(SB)/8, $0x3dbb9438ca9aadd5
GLOBL ·armlog10IvLoF64(SB), RODATA, $16

DATA ·armlog10TwoHiF64+0(SB)/8, $0x3fd34413509f6000
DATA ·armlog10TwoHiF64+8(SB)/8, $0x3fd34413509f6000
GLOBL ·armlog10TwoHiF64(SB), RODATA, $16

DATA ·armlog10TwoLoF64+0(SB)/8, $0x3d59fef311f12b36
DATA ·armlog10TwoLoF64+8(SB)/8, $0x3d59fef311f12b36
GLOBL ·armlog10TwoLoF64(SB), RODATA, $16


TEXT ·log10F64(SB), NOSPLIT, $0-24
	MOVD dst+0(FP), R0
	MOVD a+8(FP), R1
	MOVD n+16(FP), R2
	CBZ  R2, done
	MOVD $·armlogSmallestF64(SB), R4
	MOVD $·armlogScale54F64(SB), R5
	MOVD $·armlogBiasAddF64(SB), R6
	MOVD $·armlogMantBaseF64(SB), R7
	MOVD $·armlogMantMaskF64(SB), R8
	MOVD $·armlogExpBiasF64(SB), R9
	MOVD $·armlogNeg54F64(SB), R10
	MOVD $·armlogMask32F64(SB), R11
	MOVD $·armlogT1C2F64(SB), R12
	MOVD $·armlogT1C1F64(SB), R13
	MOVD $·armlogT1C0F64(SB), R14
	MOVD $·armlogT2C3F64(SB), R15
	MOVD $·armlogT2C2F64(SB), R16
	MOVD $·armlogT2C1F64(SB), R17
	MOVD $·armlogT2C0F64(SB), R19
	MOVD $·armlog10IvHiF64(SB), R20
	MOVD $·armlog10IvLoF64(SB), R21
	MOVD $·armlog10TwoHiF64(SB), R22
	MOVD $·armlog10TwoLoF64(SB), R23
	MOVD $·armexpOneF64(SB), R24
	MOVD $·armlogTwoF64(SB), R25
	MOVD $·armlogHalfF64(SB), R26
	MOVD $·armlogInfF64(SB), R27
	MOVD $·armlogNegInfF64(SB), R3
	MOVD $·armlog2HiMaskF64(SB), R29
	VLD1 (R6), [V10.D2]
	VLD1 (R7), [V11.D2]
	VLD1 (R8), [V12.D2]
	VLD1 (R9), [V13.D2]
	VLD1 (R10), [V14.D2]
	VLD1 (R11), [V15.D2]
	VLD1 (R12), [V16.D2]
	VLD1 (R13), [V17.D2]
	VLD1 (R14), [V18.D2]
	VLD1 (R15), [V19.D2]
	VLD1 (R16), [V20.D2]
	VLD1 (R17), [V21.D2]
	VLD1 (R19), [V22.D2]
	VLD1 (R20), [V23.D2]
	VLD1 (R21), [V24.D2]
	VLD1 (R22), [V25.D2]
	VLD1 (R23), [V26.D2]
	VLD1 (R24), [V27.D2]
	VLD1 (R25), [V28.D2]
	VLD1 (R26), [V29.D2]
	VLD1 (R27), [V30.D2]
	VLD1 (R3), [V31.D2]
loop:
	VLD1 (R1), [V0.D2]
	VLD1 (R4), [V8.D2]
	VLD1 (R5), [V9.D2]
	VFCMGT V0.D2, V8.D2, V5.D2
	VEOR V8.B16, V8.B16, V8.B16
	VFCMEQ V8.D2, V0.D2, V6.D2
	VCMEQ V8.B16, V8.B16, V8.B16
	VEOR V8.B16, V6.B16, V6.B16
	VAND V6.B16, V5.B16, V5.B16
	VFMUL V9.D2, V0.D2, V1.D2
	VORR V0.B16, V0.B16, V3.B16
	VBIT V5.B16, V1.B16, V3.B16
	VUSHR $32, V0.D2, V1.D2
	VADD V10.D2, V1.D2, V1.D2
	VSSHR $20, V1.D2, V6.D2
	VSUB V13.D2, V6.D2, V6.D2
	VAND V5.B16, V14.B16, V7.B16
	VADD V7.D2, V6.D2, V6.D2
	VSCVTF V6.D2, V2.D2
	VAND V12.B16, V1.B16, V1.B16
	VADD V11.D2, V1.D2, V1.D2
	VSHL $32, V1.D2, V1.D2
	VAND V15.B16, V3.B16, V3.B16
	VORR V3.B16, V1.B16, V3.B16
	VFSUB V27.D2, V3.D2, V3.D2
	VFADD V3.D2, V28.D2, V4.D2
	VFDIV V4.D2, V3.D2, V4.D2
	VFMUL V4.D2, V4.D2, V5.D2
	VFMUL V5.D2, V5.D2, V7.D2
	VORR V17.B16, V17.B16, V8.B16
	VFMLA V7.D2, V16.D2, V8.D2
	VORR V18.B16, V18.B16, V9.B16
	VFMLA V7.D2, V8.D2, V9.D2
	VFMUL V7.D2, V9.D2, V1.D2
	VORR V20.B16, V20.B16, V8.B16
	VFMLA V7.D2, V19.D2, V8.D2
	VORR V21.B16, V21.B16, V9.B16
	VFMLA V7.D2, V8.D2, V9.D2
	VORR V22.B16, V22.B16, V8.B16
	VFMLA V7.D2, V9.D2, V8.D2
	VFMUL V5.D2, V8.D2, V6.D2
	VFADD V1.D2, V6.D2, V6.D2
	VFMUL V29.D2, V3.D2, V1.D2
	VFMUL V3.D2, V1.D2, V1.D2
	VFSUB V1.D2, V3.D2, V5.D2
	VLD1 (R29), [V8.D2]
	VAND V8.B16, V5.B16, V5.B16
	VFSUB V5.D2, V3.D2, V7.D2
	VFSUB V1.D2, V7.D2, V7.D2
	VFADD V1.D2, V6.D2, V9.D2
	VFMUL V4.D2, V9.D2, V9.D2
	VFADD V9.D2, V7.D2, V7.D2
	VFMUL V23.D2, V5.D2, V9.D2
	VFMUL V25.D2, V2.D2, V8.D2
	VFMUL V26.D2, V2.D2, V4.D2
	VFADD V7.D2, V5.D2, V6.D2
	VFMUL V24.D2, V6.D2, V6.D2
	VFADD V4.D2, V6.D2, V6.D2
	VFMUL V23.D2, V7.D2, V4.D2
	VFADD V4.D2, V6.D2, V6.D2
	VFADD V9.D2, V8.D2, V4.D2
	VFSUB V4.D2, V8.D2, V1.D2
	VFADD V9.D2, V1.D2, V1.D2
	VFADD V1.D2, V6.D2, V6.D2
	VFADD V6.D2, V4.D2, V4.D2
	VEOR V8.B16, V8.B16, V8.B16
	VFCMEQ V8.D2, V0.D2, V6.D2
	VBIT V6.B16, V31.B16, V4.B16
	VFCMEQ V30.D2, V0.D2, V6.D2
	VBIT V6.B16, V30.B16, V4.B16
	VFCMGE V8.D2, V0.D2, V6.D2
	VCMEQ V8.B16, V8.B16, V8.B16
	VEOR V8.B16, V6.B16, V6.B16
	VBIT V6.B16, V8.B16, V4.B16
	VST1 [V4.D2], (R0)
	ADD  $16, R1
	ADD  $16, R0
	SUB  $2, R2
	CBNZ R2, loop
done:
	RET
DATA ·armsignMaskF32+0(SB)/4, $0x80000000
DATA ·armsignMaskF32+4(SB)/4, $0x80000000
DATA ·armsignMaskF32+8(SB)/4, $0x80000000
DATA ·armsignMaskF32+12(SB)/4, $0x80000000
GLOBL ·armsignMaskF32(SB), RODATA, $16

DATA ·armsinC0F32+0(SB)/4, $0xbe2aaaa2
DATA ·armsinC0F32+4(SB)/4, $0xbe2aaaa2
DATA ·armsinC0F32+8(SB)/4, $0xbe2aaaa2
DATA ·armsinC0F32+12(SB)/4, $0xbe2aaaa2
GLOBL ·armsinC0F32(SB), RODATA, $16

DATA ·armsinC1F32+0(SB)/4, $0x3c08839d
DATA ·armsinC1F32+4(SB)/4, $0x3c08839d
DATA ·armsinC1F32+8(SB)/4, $0x3c08839d
DATA ·armsinC1F32+12(SB)/4, $0x3c08839d
GLOBL ·armsinC1F32(SB), RODATA, $16

DATA ·armsinC2F32+0(SB)/4, $0xb94ca1f9
DATA ·armsinC2F32+4(SB)/4, $0xb94ca1f9
DATA ·armsinC2F32+8(SB)/4, $0xb94ca1f9
DATA ·armsinC2F32+12(SB)/4, $0xb94ca1f9
GLOBL ·armsinC2F32(SB), RODATA, $16

DATA ·armcosC0F32+0(SB)/4, $0x3d2aaaa5
DATA ·armcosC0F32+4(SB)/4, $0x3d2aaaa5
DATA ·armcosC0F32+8(SB)/4, $0x3d2aaaa5
DATA ·armcosC0F32+12(SB)/4, $0x3d2aaaa5
GLOBL ·armcosC0F32(SB), RODATA, $16

DATA ·armcosC1F32+0(SB)/4, $0xbab60619
DATA ·armcosC1F32+4(SB)/4, $0xbab60619
DATA ·armcosC1F32+8(SB)/4, $0xbab60619
DATA ·armcosC1F32+12(SB)/4, $0xbab60619
GLOBL ·armcosC1F32(SB), RODATA, $16

DATA ·armcosC2F32+0(SB)/4, $0x37ccf5ce
DATA ·armcosC2F32+4(SB)/4, $0x37ccf5ce
DATA ·armcosC2F32+8(SB)/4, $0x37ccf5ce
DATA ·armcosC2F32+12(SB)/4, $0x37ccf5ce
GLOBL ·armcosC2F32(SB), RODATA, $16

DATA ·armtwoF32+0(SB)/4, $0x40000000
DATA ·armtwoF32+4(SB)/4, $0x40000000
DATA ·armtwoF32+8(SB)/4, $0x40000000
DATA ·armtwoF32+12(SB)/4, $0x40000000
GLOBL ·armtwoF32(SB), RODATA, $16


TEXT ·sinEvalBlockF32(SB), NOSPLIT, $0-40
	MOVD dst+0(FP), R0
	MOVD xr+8(FP), R1
	MOVD n+16(FP), R2
	MOVD a+24(FP), R3
	MOVD length+32(FP), R4
	CBZ  R4, done
	MOVD $·armsinC2F32(SB), R5
	MOVD $·armsinC1F32(SB), R6
	MOVD $·armsinC0F32(SB), R7
	MOVD $·armcosC2F32(SB), R8
	MOVD $·armcosC1F32(SB), R9
	MOVD $·armcosC0F32(SB), R10
	MOVD $·armnegHalfF32(SB), R11
	MOVD $·armexpOneF32(SB), R12
	MOVD $·armtwoF32(SB), R13
	MOVD $·armsignMaskF32(SB), R14
	VLD1 (R5), [V16.S4]
	VLD1 (R6), [V17.S4]
	VLD1 (R7), [V18.S4]
	VLD1 (R8), [V19.S4]
	VLD1 (R9), [V20.S4]
	VLD1 (R10), [V21.S4]
	VLD1 (R11), [V22.S4]
	VLD1 (R12), [V23.S4]
	VLD1 (R13), [V24.S4]
	VLD1 (R14), [V25.S4]
	VEOR V13.B16, V13.B16, V13.B16
	VCMEQ V14.B16, V14.B16, V14.B16
loop:
	VLD1 (R1), [V0.S4]
	VLD1 (R2), [V1.S4]
	VLD1 (R3), [V2.S4]
	VFMUL V0.S4, V0.S4, V3.S4
	VORR V17.B16, V17.B16, V4.B16
	VFMLA V3.S4, V16.S4, V4.S4
	VORR V18.B16, V18.B16, V5.B16
	VFMLA V3.S4, V4.S4, V5.S4
	VFMUL V3.S4, V5.S4, V5.S4
	VORR V0.B16, V0.B16, V6.B16
	VFMLA V5.S4, V0.S4, V6.S4
	VORR V20.B16, V20.B16, V7.B16
	VFMLA V3.S4, V19.S4, V7.S4
	VORR V21.B16, V21.B16, V8.B16
	VFMLA V3.S4, V7.S4, V8.S4
	VFMUL V3.S4, V8.S4, V8.S4
	VFMUL V3.S4, V8.S4, V9.S4
	VORR V8.B16, V8.B16, V9.B16
	VFMLA V3.S4, V22.S4, V9.S4
	VFADD V23.S4, V9.S4, V7.S4
	VFCMGE V24.S4, V1.S4, V10.S4
	VAND V23.B16, V10.B16, V10.B16
	VFMUL V24.S4, V10.S4, V11.S4
	VFSUB V11.S4, V1.S4, V11.S4
	VFCMEQ V13.S4, V11.S4, V12.S4
	VBIT V12.B16, V6.B16, V7.B16
	VAND V25.B16, V2.B16, V9.B16
	VFCMEQ V13.S4, V10.S4, V12.S4
	VEOR V14.B16, V12.B16, V12.B16
	VAND V25.B16, V12.B16, V12.B16
	VEOR V12.B16, V9.B16, V9.B16
	VEOR V9.B16, V7.B16, V7.B16
	VST1 [V7.S4], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R3
	ADD  $16, R0
	SUB  $4, R4
	CBNZ R4, loop
done:
	RET

TEXT ·cosEvalBlockF32(SB), NOSPLIT, $0-40
	MOVD dst+0(FP), R0
	MOVD xr+8(FP), R1
	MOVD n+16(FP), R2
	MOVD a+24(FP), R3
	MOVD length+32(FP), R4
	CBZ  R4, done
	MOVD $·armsinC2F32(SB), R5
	MOVD $·armsinC1F32(SB), R6
	MOVD $·armsinC0F32(SB), R7
	MOVD $·armcosC2F32(SB), R8
	MOVD $·armcosC1F32(SB), R9
	MOVD $·armcosC0F32(SB), R10
	MOVD $·armnegHalfF32(SB), R11
	MOVD $·armexpOneF32(SB), R12
	MOVD $·armtwoF32(SB), R13
	MOVD $·armsignMaskF32(SB), R14
	VLD1 (R5), [V16.S4]
	VLD1 (R6), [V17.S4]
	VLD1 (R7), [V18.S4]
	VLD1 (R8), [V19.S4]
	VLD1 (R9), [V20.S4]
	VLD1 (R10), [V21.S4]
	VLD1 (R11), [V22.S4]
	VLD1 (R12), [V23.S4]
	VLD1 (R13), [V24.S4]
	VLD1 (R14), [V25.S4]
	VEOR V13.B16, V13.B16, V13.B16
	VCMEQ V14.B16, V14.B16, V14.B16
loop:
	VLD1 (R1), [V0.S4]
	VLD1 (R2), [V1.S4]
	VLD1 (R3), [V2.S4]
	VFMUL V0.S4, V0.S4, V3.S4
	VORR V17.B16, V17.B16, V4.B16
	VFMLA V3.S4, V16.S4, V4.S4
	VORR V18.B16, V18.B16, V5.B16
	VFMLA V3.S4, V4.S4, V5.S4
	VFMUL V3.S4, V5.S4, V5.S4
	VORR V0.B16, V0.B16, V6.B16
	VFMLA V5.S4, V0.S4, V6.S4
	VORR V20.B16, V20.B16, V7.B16
	VFMLA V3.S4, V19.S4, V7.S4
	VORR V21.B16, V21.B16, V8.B16
	VFMLA V3.S4, V7.S4, V8.S4
	VFMUL V3.S4, V8.S4, V8.S4
	VFMUL V3.S4, V8.S4, V9.S4
	VORR V8.B16, V8.B16, V9.B16
	VFMLA V3.S4, V22.S4, V9.S4
	VFADD V23.S4, V9.S4, V7.S4
	VFCMGE V24.S4, V1.S4, V10.S4
	VAND V23.B16, V10.B16, V10.B16
	VFMUL V24.S4, V10.S4, V11.S4
	VFSUB V11.S4, V1.S4, V11.S4
	VFCMEQ V13.S4, V11.S4, V12.S4
	VEOR V14.B16, V12.B16, V12.B16
	VBIT V12.B16, V6.B16, V7.B16
	VEOR V10.B16, V11.B16, V9.B16
	VFCMEQ V13.S4, V9.S4, V12.S4
	VEOR V14.B16, V12.B16, V12.B16
	VAND V25.B16, V12.B16, V12.B16
	VEOR V12.B16, V7.B16, V7.B16
	VST1 [V7.S4], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R3
	ADD  $16, R0
	SUB  $4, R4
	CBNZ R4, loop
done:
	RET
DATA ·armsinC0F64+0(SB)/8, $0xbfc5555555555548
DATA ·armsinC0F64+8(SB)/8, $0xbfc5555555555548
GLOBL ·armsinC0F64(SB), RODATA, $16

DATA ·armsinC1F64+0(SB)/8, $0x3f8111111110f7d0
DATA ·armsinC1F64+8(SB)/8, $0x3f8111111110f7d0
GLOBL ·armsinC1F64(SB), RODATA, $16

DATA ·armsinC2F64+0(SB)/8, $0xbf2a01a019bfdf03
DATA ·armsinC2F64+8(SB)/8, $0xbf2a01a019bfdf03
GLOBL ·armsinC2F64(SB), RODATA, $16

DATA ·armsinC3F64+0(SB)/8, $0x3ec71de3567d4896
DATA ·armsinC3F64+8(SB)/8, $0x3ec71de3567d4896
GLOBL ·armsinC3F64(SB), RODATA, $16

DATA ·armsinC4F64+0(SB)/8, $0xbe5ae5e5a9291691
DATA ·armsinC4F64+8(SB)/8, $0xbe5ae5e5a9291691
GLOBL ·armsinC4F64(SB), RODATA, $16

DATA ·armsinC5F64+0(SB)/8, $0x3de5d8fd1fcf0ec1
DATA ·armsinC5F64+8(SB)/8, $0x3de5d8fd1fcf0ec1
GLOBL ·armsinC5F64(SB), RODATA, $16

DATA ·armcosC0F64+0(SB)/8, $0x3fe0000000000000
DATA ·armcosC0F64+8(SB)/8, $0x3fe0000000000000
GLOBL ·armcosC0F64(SB), RODATA, $16

DATA ·armcosC1F64+0(SB)/8, $0xbfa5555555555551
DATA ·armcosC1F64+8(SB)/8, $0xbfa5555555555551
GLOBL ·armcosC1F64(SB), RODATA, $16

DATA ·armcosC2F64+0(SB)/8, $0x3f56c16c16c15d47
DATA ·armcosC2F64+8(SB)/8, $0x3f56c16c16c15d47
GLOBL ·armcosC2F64(SB), RODATA, $16

DATA ·armcosC3F64+0(SB)/8, $0xbefa01a019ddbcd9
DATA ·armcosC3F64+8(SB)/8, $0xbefa01a019ddbcd9
GLOBL ·armcosC3F64(SB), RODATA, $16

DATA ·armcosC4F64+0(SB)/8, $0x3e927e4f8e06d9a5
DATA ·armcosC4F64+8(SB)/8, $0x3e927e4f8e06d9a5
GLOBL ·armcosC4F64(SB), RODATA, $16

DATA ·armcosC5F64+0(SB)/8, $0xbe21eea7c1e514d4
DATA ·armcosC5F64+8(SB)/8, $0xbe21eea7c1e514d4
GLOBL ·armcosC5F64(SB), RODATA, $16

DATA ·armcosC6F64+0(SB)/8, $0x3da8ff831ad9b219
DATA ·armcosC6F64+8(SB)/8, $0x3da8ff831ad9b219
GLOBL ·armcosC6F64(SB), RODATA, $16

DATA ·armtanC0F32+0(SB)/4, $0x3eaaaa6f
DATA ·armtanC0F32+4(SB)/4, $0x3eaaaa6f
DATA ·armtanC0F32+8(SB)/4, $0x3eaaaa6f
DATA ·armtanC0F32+12(SB)/4, $0x3eaaaa6f
GLOBL ·armtanC0F32(SB), RODATA, $16

DATA ·armtanC1F32+0(SB)/4, $0x3e0896dd
DATA ·armtanC1F32+4(SB)/4, $0x3e0896dd
DATA ·armtanC1F32+8(SB)/4, $0x3e0896dd
DATA ·armtanC1F32+12(SB)/4, $0x3e0896dd
GLOBL ·armtanC1F32(SB), RODATA, $16

DATA ·armtanC2F32+0(SB)/4, $0x3d5ac5c9
DATA ·armtanC2F32+4(SB)/4, $0x3d5ac5c9
DATA ·armtanC2F32+8(SB)/4, $0x3d5ac5c9
DATA ·armtanC2F32+12(SB)/4, $0x3d5ac5c9
GLOBL ·armtanC2F32(SB), RODATA, $16

DATA ·armtanC3F32+0(SB)/4, $0x3cc821b5
DATA ·armtanC3F32+4(SB)/4, $0x3cc821b5
DATA ·armtanC3F32+8(SB)/4, $0x3cc821b5
DATA ·armtanC3F32+12(SB)/4, $0x3cc821b5
GLOBL ·armtanC3F32(SB), RODATA, $16

DATA ·armtanC4F32+0(SB)/4, $0x3b4c779c
DATA ·armtanC4F32+4(SB)/4, $0x3b4c779c
DATA ·armtanC4F32+8(SB)/4, $0x3b4c779c
DATA ·armtanC4F32+12(SB)/4, $0x3b4c779c
GLOBL ·armtanC4F32(SB), RODATA, $16

DATA ·armtanC5F32+0(SB)/4, $0x3c19c53b
DATA ·armtanC5F32+4(SB)/4, $0x3c19c53b
DATA ·armtanC5F32+8(SB)/4, $0x3c19c53b
DATA ·armtanC5F32+12(SB)/4, $0x3c19c53b
GLOBL ·armtanC5F32(SB), RODATA, $16


TEXT ·sinEvalBlockF64(SB), NOSPLIT, $0-40
	MOVD dst+0(FP), R0
	MOVD xr+8(FP), R1
	MOVD n+16(FP), R2
	MOVD a+24(FP), R3
	MOVD length+32(FP), R4
	CBZ  R4, done
	MOVD $·armsinC5F64(SB), R5
	MOVD $·armsinC4F64(SB), R6
	MOVD $·armsinC3F64(SB), R7
	MOVD $·armsinC2F64(SB), R8
	MOVD $·armsinC1F64(SB), R9
	MOVD $·armsinC0F64(SB), R10
	MOVD $·armcosC6F64(SB), R11
	MOVD $·armcosC5F64(SB), R12
	MOVD $·armcosC4F64(SB), R13
	MOVD $·armcosC3F64(SB), R14
	MOVD $·armcosC2F64(SB), R15
	MOVD $·armcosC1F64(SB), R16
	MOVD $·armcosC0F64(SB), R17
	MOVD $·armexpOneF64(SB), R19
	MOVD $·armtwoF64(SB), R20
	MOVD $·armsignMaskF64(SB), R21
	VLD1 (R5), [V16.D2]
	VLD1 (R6), [V17.D2]
	VLD1 (R7), [V18.D2]
	VLD1 (R8), [V19.D2]
	VLD1 (R9), [V20.D2]
	VLD1 (R10), [V21.D2]
	VLD1 (R11), [V22.D2]
	VLD1 (R12), [V23.D2]
	VLD1 (R13), [V24.D2]
	VLD1 (R14), [V25.D2]
	VLD1 (R15), [V26.D2]
	VLD1 (R16), [V27.D2]
	VLD1 (R17), [V28.D2]
	VLD1 (R19), [V29.D2]
	VLD1 (R20), [V30.D2]
	VLD1 (R21), [V31.D2]
	VEOR V13.B16, V13.B16, V13.B16
	VCMEQ V14.B16, V14.B16, V14.B16
loop:
	VLD1 (R1), [V0.D2]
	VLD1 (R2), [V1.D2]
	VLD1 (R3), [V2.D2]
	VFMUL V0.D2, V0.D2, V3.D2
	VORR V17.B16, V17.B16, V5.B16
	VFMLA V3.D2, V16.D2, V5.D2
	VORR V18.B16, V18.B16, V4.B16
	VFMLA V3.D2, V5.D2, V4.D2
	VORR V19.B16, V19.B16, V5.B16
	VFMLA V3.D2, V4.D2, V5.D2
	VORR V20.B16, V20.B16, V4.B16
	VFMLA V3.D2, V5.D2, V4.D2
	VORR V21.B16, V21.B16, V5.B16
	VFMLA V3.D2, V4.D2, V5.D2
	VFMUL V3.D2, V5.D2, V4.D2
	VORR V0.B16, V0.B16, V6.B16
	VFMLA V4.D2, V0.D2, V6.D2
	VORR V23.B16, V23.B16, V4.B16
	VFMLA V3.D2, V22.D2, V4.D2
	VORR V24.B16, V24.B16, V5.B16
	VFMLA V3.D2, V4.D2, V5.D2
	VORR V25.B16, V25.B16, V4.B16
	VFMLA V3.D2, V5.D2, V4.D2
	VORR V26.B16, V26.B16, V5.B16
	VFMLA V3.D2, V4.D2, V5.D2
	VORR V27.B16, V27.B16, V4.B16
	VFMLA V3.D2, V5.D2, V4.D2
	VORR V28.B16, V28.B16, V5.B16
	VFMLA V3.D2, V4.D2, V5.D2
	VFMUL V3.D2, V5.D2, V7.D2
	VFSUB V7.D2, V29.D2, V7.D2
	VFCMGE V30.D2, V1.D2, V10.D2
	VAND V29.B16, V10.B16, V10.B16
	VFMUL V30.D2, V10.D2, V11.D2
	VFSUB V11.D2, V1.D2, V11.D2
	VFCMEQ V13.D2, V11.D2, V12.D2
	VBIT V12.B16, V6.B16, V7.B16
	VAND V31.B16, V2.B16, V9.B16
	VFCMEQ V13.D2, V10.D2, V12.D2
	VEOR V14.B16, V12.B16, V12.B16
	VAND V31.B16, V12.B16, V12.B16
	VEOR V12.B16, V9.B16, V9.B16
	VEOR V9.B16, V7.B16, V7.B16
	VST1 [V7.D2], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R3
	ADD  $16, R0
	SUB  $2, R4
	CBNZ R4, loop
done:
	RET

TEXT ·cosEvalBlockF64(SB), NOSPLIT, $0-40
	MOVD dst+0(FP), R0
	MOVD xr+8(FP), R1
	MOVD n+16(FP), R2
	MOVD a+24(FP), R3
	MOVD length+32(FP), R4
	CBZ  R4, done
	MOVD $·armsinC5F64(SB), R5
	MOVD $·armcosC6F64(SB), R11
	MOVD $·armcosC5F64(SB), R12
	MOVD $·armcosC4F64(SB), R13
	MOVD $·armcosC3F64(SB), R14
	MOVD $·armcosC2F64(SB), R15
	MOVD $·armcosC1F64(SB), R16
	MOVD $·armcosC0F64(SB), R17
	MOVD $·armsinC4F64(SB), R6
	MOVD $·armsinC3F64(SB), R7
	MOVD $·armsinC2F64(SB), R8
	MOVD $·armsinC1F64(SB), R9
	MOVD $·armsinC0F64(SB), R10
	MOVD $·armexpOneF64(SB), R19
	MOVD $·armtwoF64(SB), R20
	MOVD $·armsignMaskF64(SB), R21
	VLD1 (R5), [V16.D2]
	VLD1 (R6), [V17.D2]
	VLD1 (R7), [V18.D2]
	VLD1 (R8), [V19.D2]
	VLD1 (R9), [V20.D2]
	VLD1 (R10), [V21.D2]
	VLD1 (R11), [V22.D2]
	VLD1 (R12), [V23.D2]
	VLD1 (R13), [V24.D2]
	VLD1 (R14), [V25.D2]
	VLD1 (R15), [V26.D2]
	VLD1 (R16), [V27.D2]
	VLD1 (R17), [V28.D2]
	VLD1 (R19), [V29.D2]
	VLD1 (R20), [V30.D2]
	VLD1 (R21), [V31.D2]
	VEOR V13.B16, V13.B16, V13.B16
	VCMEQ V14.B16, V14.B16, V14.B16
loop:
	VLD1 (R1), [V0.D2]
	VLD1 (R2), [V1.D2]
	VLD1 (R3), [V2.D2]
	VFMUL V0.D2, V0.D2, V3.D2
	VORR V17.B16, V17.B16, V5.B16
	VFMLA V3.D2, V16.D2, V5.D2
	VORR V18.B16, V18.B16, V4.B16
	VFMLA V3.D2, V5.D2, V4.D2
	VORR V19.B16, V19.B16, V5.B16
	VFMLA V3.D2, V4.D2, V5.D2
	VORR V20.B16, V20.B16, V4.B16
	VFMLA V3.D2, V5.D2, V4.D2
	VORR V21.B16, V21.B16, V5.B16
	VFMLA V3.D2, V4.D2, V5.D2
	VFMUL V3.D2, V5.D2, V4.D2
	VORR V0.B16, V0.B16, V6.B16
	VFMLA V4.D2, V0.D2, V6.D2
	VORR V23.B16, V23.B16, V4.B16
	VFMLA V3.D2, V22.D2, V4.D2
	VORR V24.B16, V24.B16, V5.B16
	VFMLA V3.D2, V4.D2, V5.D2
	VORR V25.B16, V25.B16, V4.B16
	VFMLA V3.D2, V5.D2, V4.D2
	VORR V26.B16, V26.B16, V5.B16
	VFMLA V3.D2, V4.D2, V5.D2
	VORR V27.B16, V27.B16, V4.B16
	VFMLA V3.D2, V5.D2, V4.D2
	VORR V28.B16, V28.B16, V5.B16
	VFMLA V3.D2, V4.D2, V5.D2
	VFMUL V3.D2, V5.D2, V7.D2
	VFSUB V7.D2, V29.D2, V7.D2
	VFCMGE V30.D2, V1.D2, V10.D2
	VAND V29.B16, V10.B16, V10.B16
	VFMUL V30.D2, V10.D2, V11.D2
	VFSUB V11.D2, V1.D2, V11.D2
	VFCMEQ V13.D2, V11.D2, V12.D2
	VEOR V14.B16, V12.B16, V12.B16
	VBIT V12.B16, V6.B16, V7.B16
	VEOR V10.B16, V11.B16, V9.B16
	VFCMEQ V13.D2, V9.D2, V12.D2
	VEOR V14.B16, V12.B16, V12.B16
	VAND V31.B16, V12.B16, V12.B16
	VEOR V12.B16, V7.B16, V7.B16
	VST1 [V7.D2], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R3
	ADD  $16, R0
	SUB  $2, R4
	CBNZ R4, loop
done:
	RET

TEXT ·tanEvalBlockF32(SB), NOSPLIT, $0-40
	MOVD dst+0(FP), R0
	MOVD xr+8(FP), R1
	MOVD n+16(FP), R2
	MOVD a+24(FP), R3
	MOVD length+32(FP), R4
	CBZ  R4, done
	MOVD $·armtanC5F32(SB), R5
	MOVD $·armtanC4F32(SB), R6
	MOVD $·armtanC3F32(SB), R7
	MOVD $·armtanC2F32(SB), R8
	MOVD $·armtanC1F32(SB), R9
	MOVD $·armtanC0F32(SB), R10
	MOVD $·armexpOneF32(SB), R11
	MOVD $·armtwoF32(SB), R12
	MOVD $·armsignMaskF32(SB), R13
	VLD1 (R5), [V16.S4]
	VLD1 (R6), [V17.S4]
	VLD1 (R7), [V18.S4]
	VLD1 (R8), [V19.S4]
	VLD1 (R9), [V20.S4]
	VLD1 (R10), [V21.S4]
	VLD1 (R11), [V22.S4]
	VLD1 (R12), [V23.S4]
	VLD1 (R13), [V24.S4]
	VEOR V13.B16, V13.B16, V13.B16
	VCMEQ V14.B16, V14.B16, V14.B16
loop:
	VLD1 (R1), [V0.S4]
	VLD1 (R2), [V1.S4]
	VLD1 (R3), [V2.S4]
	VFMUL V0.S4, V0.S4, V3.S4
	VORR V17.B16, V17.B16, V4.B16
	VFMLA V3.S4, V16.S4, V4.S4
	VORR V18.B16, V18.B16, V5.B16
	VFMLA V3.S4, V4.S4, V5.S4
	VORR V19.B16, V19.B16, V4.B16
	VFMLA V3.S4, V5.S4, V4.S4
	VORR V20.B16, V20.B16, V5.B16
	VFMLA V3.S4, V4.S4, V5.S4
	VORR V21.B16, V21.B16, V4.B16
	VFMLA V3.S4, V5.S4, V4.S4
	VFMUL V3.S4, V0.S4, V5.S4
	VORR V0.B16, V0.B16, V6.B16
	VFMLA V4.S4, V5.S4, V6.S4
	VFCMGE V23.S4, V1.S4, V10.S4
	VAND V22.B16, V10.B16, V10.B16
	VFMUL V23.S4, V10.S4, V11.S4
	VFSUB V11.S4, V1.S4, V11.S4
	VFDIV V6.S4, V22.S4, V7.S4
	VEOR V24.B16, V7.B16, V7.B16
	VFCMEQ V13.S4, V11.S4, V12.S4
	VBIT V12.B16, V6.B16, V7.B16
	VAND V24.B16, V2.B16, V9.B16
	VEOR V9.B16, V7.B16, V7.B16
	VST1 [V7.S4], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R3
	ADD  $16, R0
	SUB  $4, R4
	CBNZ R4, loop
done:
	RET
DATA ·armtanNumC0F64+0(SB)/8, $0xc1711fead3299176
DATA ·armtanNumC0F64+8(SB)/8, $0xc1711fead3299176
GLOBL ·armtanNumC0F64(SB), RODATA, $16

DATA ·armtanNumC1F64+0(SB)/8, $0x413199eca5fc9ddd
DATA ·armtanNumC1F64+8(SB)/8, $0x413199eca5fc9ddd
GLOBL ·armtanNumC1F64(SB), RODATA, $16

DATA ·armtanNumC2F64+0(SB)/8, $0xc0c992d8d24f3f38
DATA ·armtanNumC2F64+8(SB)/8, $0xc0c992d8d24f3f38
GLOBL ·armtanNumC2F64(SB), RODATA, $16

DATA ·armtanDenC0F64+0(SB)/8, $0xc189afe03cbe5a31
DATA ·armtanDenC0F64+8(SB)/8, $0xc189afe03cbe5a31
GLOBL ·armtanDenC0F64(SB), RODATA, $16

DATA ·armtanDenC1F64+0(SB)/8, $0x4177d98fc2ead8ef
DATA ·armtanDenC1F64+8(SB)/8, $0x4177d98fc2ead8ef
GLOBL ·armtanDenC1F64(SB), RODATA, $16

DATA ·armtanDenC2F64+0(SB)/8, $0xc13427bc582abc96
DATA ·armtanDenC2F64+8(SB)/8, $0xc13427bc582abc96
GLOBL ·armtanDenC2F64(SB), RODATA, $16

DATA ·armtanDenC3F64+0(SB)/8, $0x40cab8a5eeb36572
DATA ·armtanDenC3F64+8(SB)/8, $0x40cab8a5eeb36572
GLOBL ·armtanDenC3F64(SB), RODATA, $16


TEXT ·tanEvalBlockF64(SB), NOSPLIT, $0-40
	MOVD dst+0(FP), R0
	MOVD xr+8(FP), R1
	MOVD n+16(FP), R2
	MOVD a+24(FP), R3
	MOVD length+32(FP), R4
	CBZ  R4, done
	MOVD $·armtanNumC2F64(SB), R5
	MOVD $·armtanNumC1F64(SB), R6
	MOVD $·armtanNumC0F64(SB), R7
	MOVD $·armtanDenC3F64(SB), R8
	MOVD $·armtanDenC2F64(SB), R9
	MOVD $·armtanDenC1F64(SB), R10
	MOVD $·armtanDenC0F64(SB), R11
	MOVD $·armexpOneF64(SB), R12
	MOVD $·armtwoF64(SB), R13
	MOVD $·armsignMaskF64(SB), R14
	VLD1 (R5), [V16.D2]
	VLD1 (R6), [V17.D2]
	VLD1 (R7), [V18.D2]
	VLD1 (R8), [V19.D2]
	VLD1 (R9), [V20.D2]
	VLD1 (R10), [V21.D2]
	VLD1 (R11), [V22.D2]
	VLD1 (R12), [V23.D2]
	VLD1 (R13), [V24.D2]
	VLD1 (R14), [V25.D2]
	VEOR V13.B16, V13.B16, V13.B16
	VCMEQ V14.B16, V14.B16, V14.B16
loop:
	VLD1 (R1), [V0.D2]
	VLD1 (R2), [V1.D2]
	VLD1 (R3), [V2.D2]
	VFMUL V0.D2, V0.D2, V3.D2
	VORR V17.B16, V17.B16, V4.B16
	VFMLA V3.D2, V16.D2, V4.D2
	VORR V18.B16, V18.B16, V5.B16
	VFMLA V3.D2, V4.D2, V5.D2
	VORR V19.B16, V19.B16, V6.B16
	VFMLA V3.D2, V6.D2, V8.D2
	VORR V20.B16, V20.B16, V9.B16
	VFMLA V3.D2, V8.D2, V9.D2
	VORR V21.B16, V21.B16, V10.B16
	VFMLA V3.D2, V9.D2, V10.D2
	VORR V22.B16, V22.B16, V11.B16
	VFMLA V3.D2, V10.D2, V11.D2
	VFDIV V11.D2, V5.D2, V7.D2
	VFMUL V3.D2, V7.D2, V7.D2
	VORR V0.B16, V0.B16, V12.B16
	VFMLA V7.D2, V0.D2, V12.D2
	VFCMGE V24.D2, V1.D2, V15.D2
	VAND V23.B16, V15.B16, V15.B16
	VFMUL V24.D2, V15.D2, V7.D2
	VFSUB V7.D2, V1.D2, V6.D2
	VFDIV V12.D2, V23.D2, V7.D2
	VEOR V25.B16, V7.B16, V7.B16
	VFCMEQ V13.D2, V6.D2, V8.D2
	VBIT V8.B16, V12.B16, V7.B16
	VAND V25.B16, V2.B16, V9.B16
	VEOR V9.B16, V7.B16, V7.B16
	VST1 [V7.D2], (R0)
	ADD  $16, R1
	ADD  $16, R2
	ADD  $16, R3
	ADD  $16, R0
	SUB  $2, R4
	CBNZ R4, loop
done:
	RET
DATA ·armAbsMaskF32+0(SB)/4, $0x7fffffff
DATA ·armAbsMaskF32+4(SB)/4, $0x7fffffff
DATA ·armAbsMaskF32+8(SB)/4, $0x7fffffff
DATA ·armAbsMaskF32+12(SB)/4, $0x7fffffff
GLOBL ·armAbsMaskF32(SB), RODATA, $16

DATA ·armTrigPio4F32+0(SB)/4, $0x3f490fdb
DATA ·armTrigPio4F32+4(SB)/4, $0x3f490fdb
DATA ·armTrigPio4F32+8(SB)/4, $0x3f490fdb
DATA ·armTrigPio4F32+12(SB)/4, $0x3f490fdb
GLOBL ·armTrigPio4F32(SB), RODATA, $16

DATA ·armTrigPio2_1F32+0(SB)/4, $0x3fc90f80
DATA ·armTrigPio2_1F32+4(SB)/4, $0x3fc90f80
DATA ·armTrigPio2_1F32+8(SB)/4, $0x3fc90f80
DATA ·armTrigPio2_1F32+12(SB)/4, $0x3fc90f80
GLOBL ·armTrigPio2_1F32(SB), RODATA, $16

DATA ·armTrigPio2_2F32+0(SB)/4, $0x37354400
DATA ·armTrigPio2_2F32+4(SB)/4, $0x37354400
DATA ·armTrigPio2_2F32+8(SB)/4, $0x37354400
DATA ·armTrigPio2_2F32+12(SB)/4, $0x37354400
GLOBL ·armTrigPio2_2F32(SB), RODATA, $16

DATA ·armTrigPio2_3F32+0(SB)/4, $0x2e85a300
DATA ·armTrigPio2_3F32+4(SB)/4, $0x2e85a300
DATA ·armTrigPio2_3F32+8(SB)/4, $0x2e85a300
DATA ·armTrigPio2_3F32+12(SB)/4, $0x2e85a300
GLOBL ·armTrigPio2_3F32(SB), RODATA, $16

DATA ·armTrig2OverPiF32+0(SB)/4, $0x3f22f983
DATA ·armTrig2OverPiF32+4(SB)/4, $0x3f22f983
DATA ·armTrig2OverPiF32+8(SB)/4, $0x3f22f983
DATA ·armTrig2OverPiF32+12(SB)/4, $0x3f22f983
GLOBL ·armTrig2OverPiF32(SB), RODATA, $16

DATA ·armTrigOneF32+0(SB)/4, $0x3f800000
DATA ·armTrigOneF32+4(SB)/4, $0x3f800000
DATA ·armTrigOneF32+8(SB)/4, $0x3f800000
DATA ·armTrigOneF32+12(SB)/4, $0x3f800000
GLOBL ·armTrigOneF32(SB), RODATA, $16

DATA ·armTrigThreeF32+0(SB)/4, $0x00000003
DATA ·armTrigThreeF32+4(SB)/4, $0x00000003
DATA ·armTrigThreeF32+8(SB)/4, $0x00000003
DATA ·armTrigThreeF32+12(SB)/4, $0x00000003
GLOBL ·armTrigThreeF32(SB), RODATA, $16


TEXT ·trigReduceBlockF32(SB), NOSPLIT, $0-40
	MOVD ax+0(FP), R0
	MOVD n+8(FP), R1
	MOVD xr+16(FP), R2
	MOVD a+24(FP), R3
	MOVD $·armAbsMaskF32(SB), R4
	MOVD $·armTrigPio4F32(SB), R5
	MOVD $·armTrigPio2_1F32(SB), R6
	MOVD $·armTrigPio2_2F32(SB), R7
	MOVD $·armTrigPio2_3F32(SB), R8
	MOVD $·armTrig2OverPiF32(SB), R9
	MOVD $·armTrigOneF32(SB), R10
	MOVD $·armTrigThreeF32(SB), R11
	VLD1 (R4), [V10.S4]
	VLD1 (R5), [V11.S4]
	VLD1 (R6), [V12.S4]
	VLD1 (R7), [V13.S4]
	VLD1 (R8), [V14.S4]
	VLD1 (R9), [V15.S4]
	VLD1 (R10), [V16.S4]
	VLD1 (R11), [V17.S4]
	VLD1 (R3), [V0.S4]
	ADD  $16, R3
	VLD1 (R3), [V1.S4]
	VAND V10.B16, V0.B16, V0.B16
	VAND V10.B16, V1.B16, V1.B16
	VST1 [V0.S4], (R0)
	ADD  $16, R0
	VST1 [V1.S4], (R0)
	VFMAX V1.S4, V0.S4, V2.S4
	VFMAXP V2.S4, V2.S4, V2.S4
	VFMAXP V2.S4, V2.S4, V2.S4
	FMOVS F2, R12
	MOVW $0x3f490fdb, R13
	CMPW R13, R12
	BHI  trig32_pio2
	VST1 [V0.S4], (R2)
	ADD  $16, R2
	VST1 [V1.S4], (R2)
	VEOR V3.B16, V3.B16, V3.B16
	VST1 [V3.S4], (R1)
	ADD  $16, R1
	VST1 [V3.S4], (R1)
	MOVD ZR, ret+32(FP)
	RET
trig32_pio2:
	MOVW $0x3fc90fdb, R13
	CMPW R13, R12
	BHI  trig32_20pi
	VFCMGT V11.S4, V0.S4, V4.S4
	VFCMGT V11.S4, V1.S4, V5.S4
	VFSUB V12.S4, V0.S4, V7.S4
	VFSUB V12.S4, V1.S4, V6.S4
	VFSUB V13.S4, V7.S4, V7.S4
	VFSUB V13.S4, V6.S4, V6.S4
	VFSUB V14.S4, V7.S4, V7.S4
	VFSUB V14.S4, V6.S4, V6.S4
	VBIT V4.B16, V7.B16, V0.B16
	VBIT V5.B16, V6.B16, V1.B16
	VST1 [V0.S4], (R2)
	ADD  $16, R2
	VST1 [V1.S4], (R2)
	VAND V16.B16, V4.B16, V4.B16
	VAND V16.B16, V5.B16, V5.B16
	VST1 [V4.S4], (R1)
	ADD  $16, R1
	VST1 [V5.S4], (R1)
	MOVD ZR, ret+32(FP)
	RET
trig32_20pi:
	MOVW $0x427b53d1, R13
	CMPW R13, R12
	BHI  trig32_none
	VFMUL V15.S4, V0.S4, V4.S4
	VFMUL V15.S4, V1.S4, V5.S4
	VFRINTN V4.S4, V4.S4
	VFRINTN V5.S4, V5.S4
	VFCVTZS V4.S4, V3.S4
	VFCVTZS V5.S4, V9.S4
	VAND V17.B16, V3.B16, V3.B16
	VAND V17.B16, V9.B16, V9.B16
	VSCVTF V3.S4, V3.S4
	VSCVTF V9.S4, V9.S4
	VST1 [V3.S4], (R1)
	ADD  $16, R1
	VST1 [V9.S4], (R1)
	VORR V0.B16, V0.B16, V7.B16
	VORR V1.B16, V1.B16, V6.B16
	VFMLS V12.S4, V4.S4, V7.S4
	VFMLS V12.S4, V5.S4, V6.S4
	VFMUL V13.S4, V4.S4, V8.S4
	VFSUB V8.S4, V7.S4, V7.S4
	VFMUL V13.S4, V5.S4, V8.S4
	VFSUB V8.S4, V6.S4, V6.S4
	VFMUL V14.S4, V4.S4, V8.S4
	VFSUB V8.S4, V7.S4, V7.S4
	VFMUL V14.S4, V5.S4, V8.S4
	VFSUB V8.S4, V6.S4, V6.S4
	VST1 [V7.S4], (R2)
	ADD  $16, R2
	VST1 [V6.S4], (R2)
	MOVD ZR, ret+32(FP)
	RET
trig32_none:
	MOVD $1, R13
	MOVD R13, ret+32(FP)
	RET
DATA ·armAbsMaskF64+0(SB)/8, $0x7fffffffffffffff
DATA ·armAbsMaskF64+8(SB)/8, $0x7fffffffffffffff
GLOBL ·armAbsMaskF64(SB), RODATA, $16

DATA ·armTrigPio4F64+0(SB)/8, $0x3fe921fb54442d18
DATA ·armTrigPio4F64+8(SB)/8, $0x3fe921fb54442d18
GLOBL ·armTrigPio4F64(SB), RODATA, $16

DATA ·armTrigPio2_1F64+0(SB)/8, $0x3ff921fb54400000
DATA ·armTrigPio2_1F64+8(SB)/8, $0x3ff921fb54400000
GLOBL ·armTrigPio2_1F64(SB), RODATA, $16

DATA ·armTrigPio2_2F64+0(SB)/8, $0x3dd0b4611a600000
DATA ·armTrigPio2_2F64+8(SB)/8, $0x3dd0b4611a600000
GLOBL ·armTrigPio2_2F64(SB), RODATA, $16

DATA ·armTrigPio2_3F64+0(SB)/8, $0x3ba3198a2e000000
DATA ·armTrigPio2_3F64+8(SB)/8, $0x3ba3198a2e000000
GLOBL ·armTrigPio2_3F64(SB), RODATA, $16

DATA ·armTrig2OverPiF64+0(SB)/8, $0x3fe45f306dc9c883
DATA ·armTrig2OverPiF64+8(SB)/8, $0x3fe45f306dc9c883
GLOBL ·armTrig2OverPiF64(SB), RODATA, $16

DATA ·armTrigOneF64+0(SB)/8, $0x3ff0000000000000
DATA ·armTrigOneF64+8(SB)/8, $0x3ff0000000000000
GLOBL ·armTrigOneF64(SB), RODATA, $16

DATA ·armTrigThreeF64+0(SB)/8, $0x0000000000000003
DATA ·armTrigThreeF64+8(SB)/8, $0x0000000000000003
GLOBL ·armTrigThreeF64(SB), RODATA, $16


TEXT ·trigReduceBlockF64(SB), NOSPLIT, $0-40
	MOVD ax+0(FP), R0
	MOVD n+8(FP), R1
	MOVD xr+16(FP), R2
	MOVD a+24(FP), R3
	MOVD $·armAbsMaskF64(SB), R4
	MOVD $·armTrigPio4F64(SB), R5
	MOVD $·armTrigPio2_1F64(SB), R6
	MOVD $·armTrigPio2_2F64(SB), R7
	MOVD $·armTrigPio2_3F64(SB), R8
	MOVD $·armTrig2OverPiF64(SB), R9
	MOVD $·armTrigOneF64(SB), R10
	MOVD $·armTrigThreeF64(SB), R11
	VLD1 (R4), [V10.D2]
	VLD1 (R5), [V11.D2]
	VLD1 (R6), [V12.D2]
	VLD1 (R7), [V13.D2]
	VLD1 (R8), [V14.D2]
	VLD1 (R9), [V15.D2]
	VLD1 (R10), [V16.D2]
	VLD1 (R11), [V17.D2]
	VLD1 (R3), [V0.D2]
	ADD  $16, R3
	VLD1 (R3), [V1.D2]
	VAND V10.B16, V0.B16, V0.B16
	VAND V10.B16, V1.B16, V1.B16
	VST1 [V0.D2], (R0)
	ADD  $16, R0
	VST1 [V1.D2], (R0)
	VFMAX V1.D2, V0.D2, V2.D2
	VFMAXP V2.D2, V2.D2, V2.D2
	FMOVD F2, R12
	MOVD $0x3fe921fb54442d18, R13
	CMP R13, R12
	BHI  trig64_pio2
	VST1 [V0.D2], (R2)
	ADD  $16, R2
	VST1 [V1.D2], (R2)
	VEOR V3.B16, V3.B16, V3.B16
	VST1 [V3.D2], (R1)
	ADD  $16, R1
	VST1 [V3.D2], (R1)
	MOVD ZR, ret+32(FP)
	RET
trig64_pio2:
	MOVD $0x3ff921fb54442d18, R13
	CMP R13, R12
	BHI  trig64_20pi
	VFCMGT V11.D2, V0.D2, V4.D2
	VFCMGT V11.D2, V1.D2, V5.D2
	VFSUB V12.D2, V0.D2, V7.D2
	VFSUB V12.D2, V1.D2, V6.D2
	VFSUB V13.D2, V7.D2, V7.D2
	VFSUB V13.D2, V6.D2, V6.D2
	VFSUB V14.D2, V7.D2, V7.D2
	VFSUB V14.D2, V6.D2, V6.D2
	VBIT V4.B16, V7.B16, V0.B16
	VBIT V5.B16, V6.B16, V1.B16
	VST1 [V0.D2], (R2)
	ADD  $16, R2
	VST1 [V1.D2], (R2)
	VAND V16.B16, V4.B16, V4.B16
	VAND V16.B16, V5.B16, V5.B16
	VST1 [V4.D2], (R1)
	ADD  $16, R1
	VST1 [V5.D2], (R1)
	MOVD ZR, ret+32(FP)
	RET
trig64_20pi:
	MOVD $0x404f6a7a2955385e, R13
	CMP R13, R12
	BHI  trig64_none
	VFMUL V15.D2, V0.D2, V4.D2
	VFMUL V15.D2, V1.D2, V5.D2
	VFRINTN V4.D2, V4.D2
	VFRINTN V5.D2, V5.D2
	VFCVTZS V4.D2, V3.D2
	VFCVTZS V5.D2, V9.D2
	VAND V17.B16, V3.B16, V3.B16
	VAND V17.B16, V9.B16, V9.B16
	VSCVTF V3.D2, V3.D2
	VSCVTF V9.D2, V9.D2
	VST1 [V3.D2], (R1)
	ADD  $16, R1
	VST1 [V9.D2], (R1)
	VORR V0.B16, V0.B16, V7.B16
	VORR V1.B16, V1.B16, V6.B16
	VFMLS V12.D2, V4.D2, V7.D2
	VFMLS V12.D2, V5.D2, V6.D2
	VFMUL V13.D2, V4.D2, V8.D2
	VFSUB V8.D2, V7.D2, V7.D2
	VFMUL V13.D2, V5.D2, V8.D2
	VFSUB V8.D2, V6.D2, V6.D2
	VFMUL V14.D2, V4.D2, V8.D2
	VFSUB V8.D2, V7.D2, V7.D2
	VFMUL V14.D2, V5.D2, V8.D2
	VFSUB V8.D2, V6.D2, V6.D2
	VST1 [V7.D2], (R2)
	ADD  $16, R2
	VST1 [V6.D2], (R2)
	MOVD ZR, ret+32(FP)
	RET
trig64_none:
	MOVD $1, R13
	MOVD R13, ret+32(FP)
	RET
DATA ·armTrigPio2_2tF32+0(SB)/4, $0x2e85a308
DATA ·armTrigPio2_2tF32+4(SB)/4, $0x2e85a308
DATA ·armTrigPio2_2tF32+8(SB)/4, $0x2e85a308
DATA ·armTrigPio2_2tF32+12(SB)/4, $0x2e85a308
GLOBL ·armTrigPio2_2tF32(SB), RODATA, $16

DATA ·armTrigPio2_3tF32+0(SB)/4, $0x248d3132
DATA ·armTrigPio2_3tF32+4(SB)/4, $0x248d3132
DATA ·armTrigPio2_3tF32+8(SB)/4, $0x248d3132
DATA ·armTrigPio2_3tF32+12(SB)/4, $0x248d3132
GLOBL ·armTrigPio2_3tF32(SB), RODATA, $16


TEXT ·trigMediumF32(SB), NOSPLIT, $0-32
	MOVD n+0(FP), R0
	MOVD xr+8(FP), R1
	MOVD ax+16(FP), R2
	MOVD length+24(FP), R3
	CBZ  R3, done
	MOVD $·armTrig2OverPiF32(SB), R4
	MOVD $·armTrigPio2_1F32(SB), R5
	MOVD $·armTrigPio2_2F32(SB), R6
	MOVD $·armTrigPio2_3F32(SB), R7
	MOVD $·armTrigPio2_2tF32(SB), R8
	MOVD $·armTrigPio2_3tF32(SB), R9
	MOVD $·armTrigThreeF32(SB), R10
	VLD1 (R4), [V10.S4]
	VLD1 (R5), [V11.S4]
	VLD1 (R6), [V12.S4]
	VLD1 (R7), [V13.S4]
	VLD1 (R8), [V14.S4]
	VLD1 (R9), [V15.S4]
	VLD1 (R10), [V16.S4]
loop:
	VLD1 (R2), [V0.S4]
	VFMUL V10.S4, V0.S4, V1.S4
	VFRINTN V1.S4, V1.S4
	VFCVTZS V1.S4, V2.S4
	VAND V16.B16, V2.B16, V2.B16
	VSCVTF V2.S4, V2.S4
	VST1 [V2.S4], (R0)
	VFMUL V11.S4, V1.S4, V3.S4
	VFSUB V3.S4, V0.S4, V3.S4
	VORR V3.B16, V3.B16, V4.B16
	VFMUL V12.S4, V1.S4, V5.S4
	VFSUB V5.S4, V4.S4, V4.S4
	VFSUB V4.S4, V3.S4, V5.S4
	VFMUL V14.S4, V1.S4, V6.S4
	VFSUB V4.S4, V5.S4, V5.S4
	VFSUB V6.S4, V5.S4, V5.S4
	VFSUB V5.S4, V6.S4, V5.S4
	VORR V4.B16, V4.B16, V7.B16
	VFMUL V13.S4, V1.S4, V5.S4
	VFSUB V5.S4, V7.S4, V7.S4
	VFSUB V7.S4, V4.S4, V5.S4
	VFMUL V15.S4, V1.S4, V6.S4
	VFSUB V7.S4, V5.S4, V5.S4
	VFSUB V6.S4, V5.S4, V5.S4
	VFSUB V5.S4, V6.S4, V5.S4
	VFSUB V6.S4, V7.S4, V7.S4
	VST1 [V7.S4], (R1)
	ADD  $16, R0
	ADD  $16, R1
	ADD  $16, R2
	SUB  $4, R3
	CBNZ R3, loop
done:
	RET
