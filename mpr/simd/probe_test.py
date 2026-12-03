# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""`mpr.simd.probe` 的用例: 名称归一、cpuinfo 解析、清单形状与渲染稳定性。

运行: python -m mpr.simd.probe_test
"""

import ctypes
import json
import platform
import sys
import tempfile
from pathlib import Path

from mpr.simd import capability, probe

_failures = []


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


def expect_error(name: str, func, kind: type[Exception] = RuntimeError) -> None:
    """断言调用抛指定的异常

    :param name: 用例名
    :param func: 被调用的函数
    :param kind: 期望的异常类型
    """
    try:
        func()
    except kind:
        check(name, True)
    except Exception as exc:  # noqa: BLE001 - 用例需要报告实际类型
        check(name, False, f"实际抛 {type(exc).__name__}: {exc}")
    else:
        check(name, False, f"未抛 {kind.__name__}")


# 架构归一: 各家 platform.machine() 的写法都收成两种
saved_machine = platform.machine
try:
    for raw, want in (("AMD64", "x86_64"), ("x86_64", "x86_64"),
                      ("arm64", "aarch64"), ("AArch64", "aarch64")):
        platform.machine = lambda value=raw: value  # pyright: ignore[reportAttributeAccessIssue]
        check(f"架构 {raw}", probe.machine() == want, probe.machine())
    platform.machine = lambda: "mips"  # pyright: ignore[reportAttributeAccessIssue]
    expect_error("未支持的架构", probe.machine)
finally:
    platform.machine = saved_machine  # pyright: ignore[reportAttributeAccessIssue]

# 系统归一
saved_platform = sys.platform
try:
    for raw, want in (("win32", "windows"), ("linux", "linux"), ("darwin", "darwin")):
        sys.platform = raw
        check(f"系统 {raw}", probe.os_name() == want, probe.os_name())
    sys.platform = "aix"
    expect_error("未支持的系统", probe.os_name)
finally:
    sys.platform = saved_platform

# cpuinfo 解析: x86 是 flags 行, arm64 是 Features 行
x86_text = "processor\t: 0\nmodel name\t: x\nflags\t\t: fpu sse2 avx avx2 fma avx512f\n"
arm_text = "processor\t: 0\nFeatures\t: fp asimd asimdhp asimddp sve\n"
check("x86 标记", probe._parse_cpuinfo(x86_text, "x") >= {"sse2", "avx2", "fma", "avx512f"})
check("arm 标记", probe._parse_cpuinfo(arm_text, "x") >= {"asimd", "asimdhp", "asimddp", "sve"})
check("标记小写", all(token.islower() for token in probe._parse_cpuinfo(x86_text, "x")))
expect_error("没有标记行", lambda: probe._parse_cpuinfo("processor\t: 0\n", "x"))

# 标记名与能力名不一致的两项: /proc/cpuinfo 的 sse4_1 / sse4_2
aliased = probe._from_tokens({"sse4_1", "sse4_2"}, probe._token_map(capability.X86_64, "linux"))
check("sse4 别名", aliased["sse41"] is True and aliased["sse42"] is True, str(aliased))
check("别名缺项为假", aliased["avx2"] is False and aliased["avx512bw"] is False, str(aliased))

# CUDA 算力版本转架构名
check("算力 8.6", probe._sm_arch("8.6") == "sm_86", str(probe._sm_arch("8.6")))
check("算力 12.0", probe._sm_arch("12.0") == "sm_120", str(probe._sm_arch("12.0")))
check("算力缺小数", probe._sm_arch("8") is None)
check("算力非数字", probe._sm_arch("abc") is None)

# 清单形状: 能力名取自能力表, 取值只允许 bool 或 None
manifest = probe.detect()
check("schema", manifest["schema"] == probe.SCHEMA)
check("os 合法", manifest["os"] in ("windows", "linux", "darwin"), str(manifest["os"]))
check("arch 合法", manifest["arch"] in (capability.X86_64, capability.AARCH64), str(manifest["arch"]))
names = capability.FEATURES[manifest["arch"]]
check("能力名齐全", set(manifest["features"]) == set(names), str(sorted(manifest["features"])))
check("能力值类型", all(isinstance(v, bool) or v is None for v in manifest["features"].values()),
      str(manifest["features"]))
check("内核与降级", (manifest["kernel"], manifest["fallback"]) ==
      capability.select_kernel(manifest["arch"], manifest["features"]),
      f"{manifest['kernel']} / {manifest['fallback']}")
check("NUMA 节点数", manifest["numa_nodes"] is None or manifest["numa_nodes"] >= 1,
      str(manifest["numa_nodes"]))
check("加速器列表", isinstance(manifest["accelerators"], list))

# 渲染稳定: 同一份清单两次渲染逐字节相同, 且能被 json 读回
first = probe.render(manifest)
second = probe.render(probe.detect())
check("渲染稳定", first == second)
check("渲染末尾换行", first.endswith("\n") and not first.endswith("\n\n"))
check("渲染可回读", json.loads(first)["features"] == manifest["features"])

# Windows 分支: 用假的 IsProcessorFeaturePresent 在任何平台上都走一遍
saved_windll = getattr(ctypes, "WinDLL", None)


def make_windll(available: set[int]):
    """造一个只认指定下标的 kernel32

    :param available: 返回可用的 PF 下标
    :return: 可挂到 ctypes.WinDLL 的假对象
    """

    class FakeKernel32:
        @staticmethod
        def IsProcessorFeaturePresent(index: int) -> int:
            return int(index in available)

    return lambda name: FakeKernel32()


try:
    ctypes.WinDLL = make_windll({10, 40})  # pyright: ignore[reportAttributeAccessIssue]
    values, source = probe._x86_features("windows")
    check("Windows 来源", source == "windows_api")
    check("Windows sse2/avx2", values["sse2"] is True and values["avx2"] is True, str(values))
    check("Windows avx/avx512f", values["avx"] is False and values["avx512f"] is False, str(values))
    check("Windows FMA 记未知", values["fma"] is None and values["popcnt"] is None, str(values))
finally:
    if saved_windll is None:
        del ctypes.WinDLL  # pyright: ignore[reportAttributeAccessIssue]
    else:
        ctypes.WinDLL = saved_windll  # pyright: ignore[reportAttributeAccessIssue]

# Windows on ARM 没有稳定的查询接口, 直接报不支持
expect_error("arm64 Windows", lambda: probe._arm_features("windows"))

# 写盘: 两次写出的字节相同
with tempfile.TemporaryDirectory() as folder:
    target = Path(folder) / "cap.json"
    probe.main(["--output", str(target)])
    once = target.read_bytes()
    probe.main(["--output", str(target)])
    check("重复写盘一致", target.read_bytes() == once)
    check("写盘为 LF", b"\r\n" not in once)
    check("写盘可回读", json.loads(once.decode("utf-8"))["schema"] == probe.SCHEMA)

print()
if _failures:
    print(f"FAILED: {', '.join(_failures)}")
    raise SystemExit(1)
print("all checks passed")
