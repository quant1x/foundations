# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""SIMD 能力表: 能力名与各平台的探测键、内核分层与降级目标。

本文件是分派口径的唯一来源 —— 探测器按 `FEATURES` / `DETECTION` 出清单, 构建期与运行期按
`TIERS` 选内核。新增指令先改这里, 再改消费方; 各语言的分派链只有两三行, 不另生成常量,
避免生成物与表脱钩。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

X86_64 = "x86_64"
AARCH64 = "aarch64"
GENERIC = "generic"

# 能力名按清单里的输出顺序排列; 取名对齐 Linux HWCAP 与 Go 的 `internal/cpu`
FEATURES: dict[str, tuple[str, ...]] = {
    X86_64: ("sse2", "ssse3", "sse41", "sse42", "avx", "fma", "avx2", "f16c",
             "avx512f", "avx512bw", "avx512dq", "avx512vl", "bmi2", "popcnt"),
    AARCH64: ("asimd", "asimdhp", "asimddp", "asimdfhm", "asimdrdm", "jscvt", "fcma",
              "sve", "sve2", "i8mm", "bf16"),
}


@dataclass(frozen=True)
class Detect:
    """一项能力在各平台的探测键

    `macos_sysctl` 区分 macOS 上的两种取法: x86 读 `machdep.cpu.*` 的标记串, arm64 逐项读
    `hw.optional.*` 的 sysctl 键。
    """

    linux: str = ""
    macos: str = ""
    macos_sysctl: bool = False
    windows: int | None = None


DETECTION: dict[str, Detect] = {
    # x86-64: /proc/cpuinfo 的 flags、machdep.cpu.features / leaf7_features、PF_* 下标
    "sse2": Detect(linux="sse2", macos="sse2", windows=10),
    "ssse3": Detect(linux="ssse3", macos="ssse3", windows=36),
    "sse41": Detect(linux="sse4_1", macos="sse4.1", windows=37),
    "sse42": Detect(linux="sse4_2", macos="sse4.2", windows=38),
    "avx": Detect(linux="avx", macos="avx1.0", windows=39),
    "fma": Detect(linux="fma", macos="fma"),
    "avx2": Detect(linux="avx2", macos="avx2", windows=40),
    "f16c": Detect(linux="f16c", macos="f16c"),
    "avx512f": Detect(linux="avx512f", macos="avx512f", windows=41),
    "avx512bw": Detect(linux="avx512bw", macos="avx512bw"),
    "avx512dq": Detect(linux="avx512dq", macos="avx512dq"),
    "avx512vl": Detect(linux="avx512vl", macos="avx512vl"),
    "bmi2": Detect(linux="bmi2", macos="bmi2"),
    "popcnt": Detect(linux="popcnt", macos="popcnt"),
    # AArch64: /proc/cpuinfo 的 Features、hw.optional.* 的 sysctl 键
    "asimd": Detect(linux="asimd", macos="hw.optional.AdvSIMD", macos_sysctl=True),
    "asimdhp": Detect(linux="asimdhp", macos="hw.optional.arm.FEAT_FP16", macos_sysctl=True),
    "asimddp": Detect(linux="asimddp", macos="hw.optional.arm.FEAT_DotProd", macos_sysctl=True),
    "asimdfhm": Detect(linux="asimdfhm", macos="hw.optional.arm.FEAT_FHM", macos_sysctl=True),
    "asimdrdm": Detect(linux="asimdrdm", macos="hw.optional.arm.FEAT_RDM", macos_sysctl=True),
    "jscvt": Detect(linux="jscvt", macos="hw.optional.arm.FEAT_JSCVT", macos_sysctl=True),
    "fcma": Detect(linux="fcma", macos="hw.optional.arm.FEAT_FCMA", macos_sysctl=True),
    "sve": Detect(linux="sve", macos="hw.optional.arm.FEAT_SVE", macos_sysctl=True),
    "sve2": Detect(linux="sve2", macos="hw.optional.arm.FEAT_SVE2", macos_sysctl=True),
    "i8mm": Detect(linux="i8mm", macos="hw.optional.arm.FEAT_I8MM", macos_sysctl=True),
    "bf16": Detect(linux="bf16", macos="hw.optional.arm.FEAT_BF16", macos_sysctl=True),
}


@dataclass(frozen=True)
class Tier:
    """一层分派: `requires` 全为真时用 `kernel`, 否则退到 `fallback`。"""

    arch: str
    requires: tuple[str, ...]
    kernel: str
    fallback: str


# 从能力最高的一层往下排; 表里没有的能力就是「尚未映射到内核」
TIERS: tuple[Tier, ...] = (
    Tier(X86_64, ("avx2", "fma"), "avx2", GENERIC),
    Tier(AARCH64, ("asimd",), "neon", GENERIC),
)


def select_kernel(arch: str, available: Mapping[str, bool | None]) -> tuple[str, str]:
    """按表挑内核

    `available` 里缺项或为 `None`(未知)都按「不支持」处理 —— 未知的能力不能拿来执行。

    :param arch: 主机架构, `x86_64` / `aarch64`
    :param available: 能力名 → 是否支持
    :return: (命中的内核, 降级目标); 一层都没命中时为 (`generic`, `generic`)
    """
    for tier in TIERS:
        if tier.arch == arch and all(available.get(name) is True for name in tier.requires):
            return tier.kernel, tier.fallback
    return GENERIC, GENERIC
