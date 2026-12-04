# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""生成 Go 侧的分派层：每个核名按 `avx2()` 选 AVX2 汇编核或 Go 实现。

名字清单来自 `simd_amd64.go` 的 `*AVX2` 声明；Go 实现是 `simd_scalar.go` 与
`simd_generic.go` 里的 `*Go` 函数。输出三份文件：

- `simd_impl_amd64.go`：有 AVX2 核时走汇编，否则走 Go；
- `simd_impl_arm64.go`：arm64 汇编没覆盖的名字走 Go；
- `simd_impl_other.go`：没有原生核的架构全部走 Go。

改完声明后运行 `python -m mpr.simd.dispatch_gen` 重新生成。
"""

from __future__ import annotations

import re
from pathlib import Path

HERE = Path(__file__).resolve().parent

HEADER = """// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT
//go:build {tag}

package simd

// 分派层，由 dispatch_gen.py 按 simd_amd64.go 的 *AVX2 声明生成；新增核时同步声明后重跑。
"""


def _decls() -> dict[str, tuple[str, str]]:
    """取 `simd_amd64.go` 里的核声明

    :return: 核名 → (参数表, 返回类型); 无返回值时返回类型是空串
    """
    text = (HERE / "simd_amd64.go").read_text(encoding="utf-8")
    pattern = re.compile(r"^func (\w+)AVX2\((.*)\)(?: (.+))?$", re.M)
    return {m.group(1): (m.group(2), m.group(3) or "") for m in pattern.finditer(text)}


def _go_impls() -> set[str]:
    """取 Go 实现的核名（`*Go` 函数）"""
    names: set[str] = set()
    for filename in ("simd_scalar.go", "simd_generic.go"):
        text = (HERE / filename).read_text(encoding="utf-8")
        names.update(re.findall(r"^func (\w+)Go\(", text, re.M))
    return names


def _arm64_provided() -> set[str]:
    """取 arm64 已有的实现（汇编符号与 arm64 专用 Go 文件）"""
    names = set(re.findall(r"^TEXT ·(\w+)\(SB\)", (HERE / "simd_arm64.s").read_text(encoding="utf-8"), re.M))
    names.update(re.findall(r"^func (\w+)\(", (HERE / "simd_pow_arm64.go").read_text(encoding="utf-8"), re.M))
    return names


def _args(params: str) -> list[str]:
    """从参数表里取形参名

    Go 允许 `dst, a, b *float32, n int` 这种按类型分组的写法, 逐个参数名都要还原。

    :param params: 括号里的参数表
    :return: 形参名, 按声明顺序
    """
    names: list[str] = []
    pending: list[str] = []
    for part in params.split(",") if params.strip() else []:
        tokens = part.split()
        if len(tokens) == 1:
            pending.append(tokens[0])
            continue
        names.extend(pending)
        names.append(tokens[0])
        pending = []
    return names


def _wrapper(name: str, params: str, result: str, body: list[str]) -> str:
    """拼一个分派函数

    :param name: 对外名字
    :param params: 参数表
    :param result: 返回类型, 无返回值时为空
    :param body: 函数体行, 已带缩进
    :return: 函数文本, 末尾换行
    """
    head = f"func {name}({params})"
    if result:
        head = f"{head} {result}"
    return head + " {\n" + "\n".join(body) + "\n}\n"


def _call(name: str, args: list[str], result: str) -> list[str]:
    """拼一条调用语句的函数体

    :param name: 被调函数名
    :param args: 实参名
    :param result: 被调函数是否有返回值
    :return: 函数体行
    """
    call = f"{name}({', '.join(args)})"
    return [f"\treturn {call}"] if result else [f"\t{call}"]


def render_amd64(decls: dict[str, tuple[str, str]], go_impls: set[str]) -> str:
    """amd64 的分派层: 有 AVX2 核走汇编, 否则走 Go"""
    out = [HEADER.format(tag="amd64")]
    for name, (params, result) in decls.items():
        args = _args(params)
        if name in go_impls:
            body = ["\tif avx2() {"]
            body.extend("\t" + line for line in _call(f"{name}AVX2", args, result))
            if not result:
                body.append("\t\treturn")
            body.append("\t}")
            body.extend(_call(f"{name}Go", args, result))
        else:
            body = _call(f"{name}AVX2", args, result)
        out.append(_wrapper(name, params, result, body))
    return "\n".join(out)


def render_simple(tag: str, decls: dict[str, tuple[str, str]], wanted: set[str], go_impls: set[str]) -> str:
    """没有原生核的架构: 直接转发到 Go 实现"""
    out = [HEADER.format(tag=tag)]
    for name, (params, result) in decls.items():
        if name not in wanted:
            continue
        out.append(_wrapper(name, params, result, _call(f"{name}Go", _args(params), result)))
    return "\n".join(out)


def main() -> int:
    """生成三份分派文件

    :return: 退出码
    """
    decls = _decls()
    go_impls = _go_impls()
    arm64 = _arm64_provided()
    missing = set(decls) - go_impls
    (HERE / "simd_impl_amd64.go").write_text(render_amd64(decls, go_impls), encoding="utf-8", newline="\n")
    (HERE / "simd_impl_arm64.go").write_text(
        render_simple("arm64", decls, set(decls) - arm64, go_impls), encoding="utf-8", newline="\n"
    )
    (HERE / "simd_impl_other.go").write_text(
        render_simple("!amd64 && !arm64", decls, set(decls), go_impls), encoding="utf-8", newline="\n"
    )
    print(f"核 {len(decls)} 个，缺 Go 实现：{sorted(missing) or '无'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
