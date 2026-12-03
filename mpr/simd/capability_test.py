# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""`mpr.simd.capability` 的用例: 表自身完整、分派链按能力回退。

运行: python -m mpr.simd.capability_test
"""

from mpr.simd import capability as cap

_failures = []

KERNELS = {cap.GENERIC, "avx2", "neon"}


def check(name: str, condition: bool, detail: str = "") -> None:
    """记一条断言结果: 通过打印 `ok`, 失败登记并打印失败详情

    :param name: 用例名
    :param condition: 断言结果
    :param detail: 失败时附带的说明
    """
    if condition:
        print(f"ok   {name}")
    else:
        _failures.append(name)
        print(f"FAIL {name}" + (f" | {detail}" if detail else ""))


# 清单: 两种架构都有能力, 且没有重名
check("架构齐全", set(cap.FEATURES) == {cap.X86_64, cap.AARCH64}, str(sorted(cap.FEATURES)))
for arch, names in cap.FEATURES.items():
    check(f"{arch} 无重名", len(set(names)) == len(names))

# 每一项能力都要有 Linux 标记, 否则 Linux 上会恒为假
missing = [name for names in cap.FEATURES.values() for name in names if not cap.DETECTION[name].linux]
check("Linux 标记齐全", not missing, ", ".join(missing))

# 同名能力不允许在两套架构里出现, 否则分派按名字查表会串
flat = [name for names in cap.FEATURES.values() for name in names]
check("跨架构不重名", len(set(flat)) == len(flat))

# Windows 下标: 有下标的项互不重复(同一 API 下标只能代表一项能力)
indices = [cap.DETECTION[name].windows for name in cap.FEATURES[cap.X86_64]]
used = [item for item in indices if item is not None]
check("Windows 下标不重复", len(set(used)) == len(used), str(sorted(used)))

# macOS: x86 用标记串, arm64 用 sysctl 键, 两种取法不能混用
macos_x86 = [cap.DETECTION[name].macos for name in cap.FEATURES[cap.X86_64]]
check("macOS x86 用标记", all(not cap.DETECTION[name].macos_sysctl for name in cap.FEATURES[cap.X86_64]))
check("macOS arm 用 sysctl", all(cap.DETECTION[name].macos_sysctl for name in cap.FEATURES[cap.AARCH64]))
check("macOS 标记不重复", len(set(macos_x86)) == len(macos_x86))

# 分派层: 依赖项必须在同架构的清单里, 内核与降级目标必须是已存在的内核
for tier in cap.TIERS:
    check(f"{tier.arch} 层依赖可查", all(name in cap.FEATURES[tier.arch] for name in tier.requires),
          str(tier.requires))
    check(f"{tier.arch} 层内核存在", {tier.kernel, tier.fallback} <= KERNELS,
          f"{tier.kernel} → {tier.fallback}")

# 选择: 依赖全为真才命中; 未知(None)按不支持处理
x86 = cap.FEATURES[cap.X86_64]
hit = dict.fromkeys(x86, True)
check("x86 命中 avx2", cap.select_kernel(cap.X86_64, hit) == ("avx2", cap.GENERIC),
      str(cap.select_kernel(cap.X86_64, hit)))
unknown = dict(hit, fma=None)
check("fma 未知退回 generic", cap.select_kernel(cap.X86_64, unknown) == (cap.GENERIC, cap.GENERIC),
      str(cap.select_kernel(cap.X86_64, unknown)))
check("fma 缺失退回 generic", cap.select_kernel(cap.X86_64, dict(hit, fma=False))[0] == cap.GENERIC)
check("能力全缺", cap.select_kernel(cap.X86_64, dict.fromkeys(x86, False))[0] == cap.GENERIC)
check("空表", cap.select_kernel(cap.X86_64, {})[0] == cap.GENERIC)

arm = cap.FEATURES[cap.AARCH64]
check("arm 命中 neon", cap.select_kernel(cap.AARCH64, dict.fromkeys(arm, True)) == ("neon", cap.GENERIC))
check("arm 缺 asimd", cap.select_kernel(cap.AARCH64, dict.fromkeys(arm, False))[0] == cap.GENERIC)

# 未被任何层引用的架构(如 riscv)只能退到 generic
check("未知架构", cap.select_kernel("riscv64", dict.fromkeys(flat, True)) == (cap.GENERIC, cap.GENERIC))

print()
if _failures:
    print(f"FAILED: {', '.join(_failures)}")
    raise SystemExit(1)
print("all checks passed")
