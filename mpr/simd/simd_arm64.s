// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT
//go:build arm64

#include "textflag.h"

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
