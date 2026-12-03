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
