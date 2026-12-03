# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""本机能力探测: 输出 `mpr.simd` 分派表要用的 JSON 清单。

清单只描述**当前主机**: CPU 架构、SIMD 扩展、NUMA 节点数与可见的加速器。构建期用它决定
把哪些核编进产物, 装机与排障时用它核对产物与主机; 运行期分派由各语言自己检测, 不经过本模块。

能力名是跨语言分派表的键, 与 `mpr/simd/simd.md` §5 的能力表一致。取不到的能力记 `null`
(未知), 与「确定不支持」的 `false` 分开。

用法: `python -m mpr.simd.probe [--output cap.json]`。
"""

from __future__ import annotations

import argparse
import ctypes
import json
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

SCHEMA = 1

# 能力名按输出顺序排列; 取名对齐 Linux HWCAP 与 Go 的 `internal/cpu`, 避免漏项
X86_FEATURES = ("sse2", "ssse3", "sse41", "sse42", "avx", "fma", "avx2", "f16c",
                "avx512f", "avx512bw", "avx512dq", "avx512vl", "bmi2", "popcnt")
ARM_FEATURES = ("asimd", "asimdhp", "asimddp", "asimdfhm", "asimdrdm", "jscvt", "fcma",
                "sve", "sve2", "i8mm", "bf16")

_MACHINES = {
    "amd64": "x86_64",
    "x86_64": "x86_64",
    "arm64": "aarch64",
    "aarch64": "aarch64",
}

# /proc/cpuinfo 的标记名与能力名不总是一致(sse4_1 / sse4_2)
_LINUX_X86_TOKENS = {"sse2": "sse2", "ssse3": "ssse3", "sse41": "sse4_1", "sse42": "sse4_2",
                     "avx": "avx", "fma": "fma", "avx2": "avx2", "f16c": "f16c",
                     "avx512f": "avx512f", "avx512bw": "avx512bw", "avx512dq": "avx512dq",
                     "avx512vl": "avx512vl", "bmi2": "bmi2", "popcnt": "popcnt"}

# macOS 的 machdep.cpu.* 标记名
_MACOS_X86_TOKENS = {"sse2": "sse2", "ssse3": "ssse3", "sse41": "sse4.1", "sse42": "sse4.2",
                     "avx": "avx1.0", "fma": "fma", "avx2": "avx2", "f16c": "f16c",
                     "avx512f": "avx512f", "avx512bw": "avx512bw", "avx512dq": "avx512dq",
                     "avx512vl": "avx512vl", "bmi2": "bmi2", "popcnt": "popcnt"}

# Windows 的 IsProcessorFeaturePresent 下标; 表里没有的项记未知
_WINDOWS_X86 = {"sse2": 10, "ssse3": 36, "sse41": 37, "sse42": 38,
                "avx": 39, "avx2": 40, "avx512f": 41}

# macOS 的 sysctl 名
_MACOS_ARM = {
    "asimd": "hw.optional.AdvSIMD",
    "asimdhp": "hw.optional.arm.FEAT_FP16",
    "asimddp": "hw.optional.arm.FEAT_DotProd",
    "asimdfhm": "hw.optional.arm.FEAT_FHM",
    "asimdrdm": "hw.optional.arm.FEAT_RDM",
    "jscvt": "hw.optional.arm.FEAT_JSCVT",
    "fcma": "hw.optional.arm.FEAT_FCMA",
    "sve": "hw.optional.arm.FEAT_SVE",
    "sve2": "hw.optional.arm.FEAT_SVE2",
    "i8mm": "hw.optional.arm.FEAT_I8MM",
    "bf16": "hw.optional.arm.FEAT_BF16",
}


def os_name() -> str:
    """主机操作系统名, 归一为 `windows` / `linux` / `darwin`

    :return: 系统名
    :raises RuntimeError: 系统不在支持列表
    """
    if sys.platform == "win32":
        return "windows"
    if sys.platform in ("linux", "darwin"):
        return sys.platform
    raise RuntimeError(f"未支持的操作系统: {sys.platform}")


def machine() -> str:
    """主机架构, 归一为 `x86_64` / `aarch64`

    :return: 架构名
    :raises RuntimeError: 架构不在支持列表
    """
    raw = platform.machine().strip().lower()
    if raw not in _MACHINES:
        raise RuntimeError(f"未支持的主机架构: {platform.machine()}")
    return _MACHINES[raw]


def _parse_cpuinfo(text: str, origin: str) -> set[str]:
    """从 cpuinfo 文本里取 `flags`(x86) 或 `Features`(arm64) 行的标记

    :param text: cpuinfo 全文
    :param origin: 出错时报告的位置, 用于错误信息
    :return: 小写标记集合
    :raises RuntimeError: 文本里没有标记行
    """
    tokens: set[str] = set()
    found = False
    for line in text.splitlines():
        key, sep, value = line.partition(":")
        if sep and key.strip() in ("flags", "Features"):
            found = True
            tokens.update(token.lower() for token in value.split())
    if not found:
        raise RuntimeError(f"{origin} 里没有 flags / Features 行")
    return tokens


def _linux_tokens(path: Path = Path("/proc/cpuinfo")) -> set[str]:
    """取 /proc/cpuinfo 里 `flags`(x86) 或 `Features`(arm64) 行的标记

    内核在 OSXSAVE 不可用时会清掉 x86 的 avx / avx2 位, 所以这份标记已经含操作系统一侧的
    状态; 只看 CPUID 的实现会漏掉这一层。

    :param path: cpuinfo 路径
    :return: 小写标记集合
    :raises RuntimeError: 文件读不到, 或没有标记行
    """
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise RuntimeError(f"读不到 {path}") from exc
    return _parse_cpuinfo(text, str(path))


def _sysctl(name: str) -> str | None:
    """读一个 sysctl 值

    :param name: 键名, 如 `hw.optional.arm.FEAT_DotProd`
    :return: 去空白的值; 键不存在或取不到时 None
    """
    try:
        done = subprocess.run(["sysctl", "-n", name], capture_output=True, text=True,
                              check=False, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    return done.stdout.strip()


def _windows_present(index: int) -> bool:
    """`IsProcessorFeaturePresent` 的单次查询

    :param index: `PF_*` 下标
    :return: 该特性是否可用于当前进程
    """
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.IsProcessorFeaturePresent.argtypes = [ctypes.c_uint32]
    kernel32.IsProcessorFeaturePresent.restype = ctypes.c_int
    return bool(kernel32.IsProcessorFeaturePresent(index))


def _macos_x86_tokens() -> set[str]:
    """取 macOS 上 x86 的特性标记

    :return: 小写标记集合
    :raises RuntimeError: 两个 sysctl 键都取不到
    """
    tokens: set[str] = set()
    found = False
    for key in ("machdep.cpu.features", "machdep.cpu.leaf7_features"):
        value = _sysctl(key)
        if value is None:
            continue
        found = True
        tokens.update(token.lower() for token in value.split())
    if not found:
        raise RuntimeError("sysctl 取不到 machdep.cpu.features / leaf7_features")
    return tokens


def _from_tokens(tokens: set[str], mapping: dict[str, str]) -> dict[str, bool | None]:
    """按映射表把标记集合翻成能力表

    :param tokens: 小写标记集合
    :param mapping: 能力名 → 标记名
    :return: 能力名 → 是否支持
    """
    values: dict[str, bool | None] = {}
    for name, token in mapping.items():
        values[name] = token in tokens
    return values


def _x86_features(current_os: str) -> tuple[dict[str, bool | None], str]:
    """x86 的能力表

    :param current_os: `windows` / `linux` / `darwin`
    :return: (能力名 → 是否支持, 探测来源)
    """
    if current_os == "windows":
        values = {name: _windows_present(_WINDOWS_X86[name]) if name in _WINDOWS_X86 else None
                  for name in X86_FEATURES}
        return values, "windows_api"
    if current_os == "linux":
        return _from_tokens(_linux_tokens(), _LINUX_X86_TOKENS), "proc_cpuinfo"
    return _from_tokens(_macos_x86_tokens(), _MACOS_X86_TOKENS), "sysctl"


def _arm_features(current_os: str) -> tuple[dict[str, bool | None], str]:
    """aarch64 的能力表

    :param current_os: `windows` / `linux` / `darwin`
    :return: (能力名 → 是否支持, 探测来源)
    :raises RuntimeError: Windows on ARM 没有可用的系统接口
    """
    if current_os == "linux":
        tokens = _linux_tokens()
        return {name: name in tokens for name in ARM_FEATURES}, "proc_cpuinfo"
    if current_os == "darwin":
        values: dict[str, bool | None] = {}
        found = False
        for name, key in _MACOS_ARM.items():
            value = _sysctl(key)
            if value is None:
                values[name] = None
                continue
            found = True
            values[name] = value == "1"
        if not found:
            raise RuntimeError("sysctl 取不到 hw.optional.* 能力项")
        return values, "sysctl"
    raise RuntimeError("arm64 的 Windows 没有稳定的能力查询接口")


def numa_nodes() -> int | None:
    """NUMA 节点数

    :return: 节点数; 平台不暴露时为 None
    """
    if sys.platform == "win32":
        kernel32 = ctypes.WinDLL("kernel32")
        highest = ctypes.c_ulong(0)
        if not kernel32.GetNumaHighestNodeNumber(ctypes.byref(highest)):
            return None
        return int(highest.value) + 1
    if sys.platform == "linux":
        root = Path("/sys/devices/system/node")
        if not root.is_dir():
            return 1
        return len([item for item in root.iterdir() if re.fullmatch(r"node\d+", item.name)]) or 1
    return None


def _sm_arch(compute_cap: str) -> str | None:
    """把 CUDA 的算力版本转成架构名

    :param compute_cap: 形如 `8.6`
    :return: 形如 `sm_86`; 版本号不合法时 None
    """
    major, _, minor = compute_cap.partition(".")
    if not (major.isdigit() and minor.isdigit()):
        return None
    return f"sm_{major}{minor}"


def accelerators() -> list[dict[str, str | None]]:
    """可见的加速器

    CUDA 走 `nvidia-smi` 取型号与算力版本, ROCm 只看设备节点; TPU 等其它加速器没有可移植的
    发现方式, 不在本函数范围内。

    :return: 每个设备一个字典, 键为 kind / api / name / arch
    """
    found: list[dict[str, str | None]] = []
    smi = shutil.which("nvidia-smi")
    if smi:
        try:
            done = subprocess.run([smi, "--query-gpu=name,compute_cap", "--format=csv,noheader"],
                                  capture_output=True, text=True, check=False, timeout=5)
        except (OSError, subprocess.SubprocessError):
            done = None
        if done is not None and done.returncode == 0:
            for line in done.stdout.splitlines():
                name, _, cap = line.partition(",")
                if not name.strip():
                    continue
                found.append({"kind": "gpu", "api": "cuda", "name": name.strip(),
                              "arch": _sm_arch(cap.strip())})
    if not found and Path("/dev/kfd").is_dir():
        found.append({"kind": "gpu", "api": "rocm", "name": None, "arch": None})
    return found


def detect() -> dict:
    """探测本机能力

    :return: 清单字典
    :raises RuntimeError: 平台或架构不在支持列表, 或系统接口取不到能力项
    """
    current_os = os_name()
    arch = machine()
    if arch == "x86_64":
        features, source = _x86_features(current_os)
    else:
        features, source = _arm_features(current_os)
    return {
        "schema": SCHEMA,
        "os": current_os,
        "arch": arch,
        "features": features,
        "feature_source": source,
        "numa_nodes": numa_nodes(),
        "accelerators": accelerators(),
    }


def render(manifest: dict) -> str:
    """把清单渲染成文本

    :param manifest: `detect` 的返回值
    :return: UTF-8 文本, 末尾一个换行
    """
    return json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"


def main(argv: list[str] | None = None) -> int:
    """命令行入口

    :param argv: 参数表, 缺省取 `sys.argv[1:]`
    :return: 退出码
    """
    parser = argparse.ArgumentParser(prog="python -m mpr.simd.probe",
                                     description="探测本机能力, 输出 JSON 清单")
    parser.add_argument("--output", default="", help="写入文件(UTF-8, LF); 缺省打到 stdout")
    args = parser.parse_args(argv)
    text = render(detect())
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8", newline="\n")
        print(f"已写入 {args.output}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
