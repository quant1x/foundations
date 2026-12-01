# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""`labs-profile` 命令行入口.

子命令分三组: `flame` 把已有输入渲染成 SVG; `capture` 现场采样后再渲染; `pgo` 生成
PGO 参数、合并 profile、把参数注入构建命令. 平台不支持、缺工具退出 2, 数据或命令
失败退出 1.
"""

from __future__ import annotations

import argparse
import json
import shlex
import sys
from pathlib import Path
from typing import Sequence

from mpr.base import console
from panshi import __version__

from . import capture, compiler, etw, java, pgo, quality, sources
from .errors import MissingToolError, ProfileError, UnsupportedError
from .folded import aggregate, format_folded
from .svg import render_svg, write_if_changed

prog = "labs-profile"


def _build_parser() -> argparse.ArgumentParser:
    """构造参数解析器.

    :return: 顶层 parser
    """
    parser = argparse.ArgumentParser(
        prog=prog,
        description="多语言 CPU 火焰图与 PGO 辅助 (C++ / Rust / Go / Java / Zig)",
    )
    parser.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    flame = sub.add_parser("flame", help="把 folded / perf / pprof / ETW 输入渲染成 SVG")
    flame.add_argument("-i", "--input", required=True, help="输入文件; `-` 表示标准输入")
    flame.add_argument("--format", choices=sources.FORMATS, default="auto", help="输入格式 (默认 auto)")
    flame.add_argument("-o", "--output", help="输出 SVG; 缺省与输入同名的 .svg")
    flame.add_argument("--folded-out", help="同时写一份折叠栈文本")
    flame.add_argument("--title", default="CPU flame graph", help="图标题")
    flame.add_argument("--width", type=int, default=1200, help="SVG 像素宽 (默认 1200)")
    flame.set_defaults(handler=_cmd_flame)

    capture_parser = sub.add_parser("capture", help="现场采样并渲染火焰图")
    capture_parser.add_argument("--backend", choices=("auto", "perf", "etw", "jfr"), default="auto")
    capture_parser.add_argument("-o", "--output", required=True, help="产物目录")
    capture_parser.add_argument("--frequency", type=int, default=999, help="perf 采样频率 (Hz)")
    capture_parser.add_argument("--pid", type=int, default=None, help="附加到已运行进程")
    capture_parser.add_argument("--duration", type=float, default=None, help="--pid 模式的采样秒数")
    capture_parser.add_argument("--event", default=None, help="perf 事件, 如 sched:sched_switch")
    capture_parser.add_argument("--process", default=None, help="ETW 只保留该进程名的样本")
    capture_parser.add_argument("--title", default="CPU flame graph", help="图标题")
    capture_parser.add_argument("--width", type=int, default=1200, help="SVG 像素宽 (默认 1200)")
    capture_parser.add_argument("command", nargs=argparse.REMAINDER, help="被测命令, 用 `--` 分隔")
    capture_parser.set_defaults(handler=_cmd_capture)

    pgo_parser = sub.add_parser("pgo", help="PGO 参数、profile 合并与构建")
    pgo_sub = pgo_parser.add_subparsers(dest="pgo_action", required=True)

    plan_parser = pgo_sub.add_parser("plan", help="输出某一阶段的 env/flags/命令")
    plan_parser.add_argument("--lang", choices=pgo.LANGUAGES, required=True)
    plan_parser.add_argument("--stage", choices=pgo.STAGES, required=True)
    plan_parser.add_argument("--profile", required=True, help="generate 目录或 use 的 profile 文件")
    plan_parser.add_argument("--toolchain", default=None, help="C++: clang/gcc/msvc/auto; Java: graal")
    plan_parser.add_argument("--binary", default=None, help="--toolchain auto 时用来判断编译器的可执行文件")
    plan_parser.add_argument("--format", choices=("text", "json", "env", "flags"), default="text")
    plan_parser.set_defaults(handler=_cmd_pgo_plan)

    merge_parser = pgo_sub.add_parser("merge", help="合并 profile 文件")
    merge_parser.add_argument("--lang", choices=pgo.LANGUAGES, required=True)
    merge_parser.add_argument("-i", "--input", nargs="+", required=True, help="profile 文件或目录")
    merge_parser.add_argument("-o", "--output", required=True, help="合并后的 profile; GCC 是输出目录")
    merge_parser.add_argument("--toolchain", default=None, help="C++: clang/gcc/msvc/auto")
    merge_parser.add_argument("--llvm-profdata", default=None)
    merge_parser.add_argument("--dry-run", action="store_true", help="只打印命令")
    merge_parser.set_defaults(handler=_cmd_pgo_merge)

    build_parser = pgo_sub.add_parser("build", help="在 PGO 环境下执行构建命令")
    build_parser.add_argument("--lang", choices=pgo.LANGUAGES, required=True)
    build_parser.add_argument("--stage", choices=pgo.STAGES, required=True)
    build_parser.add_argument("--profile", required=True)
    build_parser.add_argument("--toolchain", default=None, help="C++: clang/gcc/msvc/auto; Java: graal")
    build_parser.add_argument("--binary", default=None, help="--toolchain auto 时用来判断编译器的可执行文件")
    build_parser.add_argument("--dry-run", action="store_true", help="只打印 env 与命令")
    build_parser.add_argument("--inject-flags", action="store_true", help="C++/Java: 把参数直接插进构建命令")
    build_parser.add_argument("command", nargs=argparse.REMAINDER, help="构建命令, 用 `--` 分隔")
    build_parser.set_defaults(handler=_cmd_pgo_build)

    detect_parser = pgo_sub.add_parser("detect", help="从可执行文件猜编译器家族")
    detect_parser.add_argument("--binary", required=True, help="可执行文件路径")
    detect_parser.add_argument("--json", action="store_true", help="输出 JSON")
    detect_parser.set_defaults(handler=_cmd_pgo_detect)
    return parser


def _default_svg(input_name: str) -> Path:
    """给输入文件推一个同名 SVG 路径.

    :param input_name: 输入路径
    :return: `.svg` 输出路径
    """
    path = Path(input_name)
    return path.with_suffix(".svg") if path.suffix else Path(f"{path}.svg")


def _cmd_flame(args: argparse.Namespace) -> int:
    """渲染已有输入.

    :param args: 解析后的参数
    :return: 退出码
    """
    if args.input == "-" and not args.output:
        print("[error] 从标准输入读取时必须给 --output", file=sys.stderr)
        return 2
    stacks = sources.load(args.input, args.format)
    report = quality.ensure_symbols(stacks, args.input)
    note = quality.warning(report, args.input)
    if note:
        print(f"[WARN] {note}", file=sys.stderr)
    output = Path(args.output) if args.output else _default_svg(args.input)
    if args.folded_out:
        write_if_changed(args.folded_out, format_folded(stacks))
    text = render_svg(stacks, title=args.title, width=args.width)
    write_if_changed(output, text)
    total = sum(stack.count for stack in aggregate(stacks))
    print(f"[INFO] total={total} stacks={len(aggregate(stacks))} -> {output}")
    return 0


def _cmd_capture(args: argparse.Namespace) -> int:
    """现场采样并渲染.

    :param args: 解析后的参数
    :return: 退出码
    """
    command = list(args.command)
    if command and command[0] == "--":
        command = command[1:]
    if args.pid is not None:
        if command:
            print("[error] --pid 与直接运行命令不能同时使用", file=sys.stderr)
            return 2
        if args.duration is None or args.duration <= 0:
            print("[error] 附加到进程需要 --duration (秒)", file=sys.stderr)
            return 2
    elif not command:
        print("[error] 缺少被测命令; 用 `--` 分隔 CLI 参数与命令", file=sys.stderr)
        return 2
    result = capture.run_capture(
        args.backend,
        command,
        args.output,
        frequency=args.frequency,
        process_name=args.process,
        pid=args.pid,
        duration=args.duration,
        event=args.event,
    )
    if result.backend == "etw":
        stacks = etw.parse_dumper(result.text, process_name=args.process, process_id=args.pid)
    elif result.backend == "jfr":
        stacks = java.parse_json(result.text)
    else:
        stacks = sources.parse_text(result.text, fmt="perf")
    report = quality.ensure_symbols(stacks, args.output)
    note = quality.warning(report, args.output)
    if note:
        print(f"[WARN] {note}", file=sys.stderr)
    directory = Path(args.output)
    folded_path = directory / "folded.txt"
    svg_path = directory / "flame.svg"
    write_if_changed(folded_path, format_folded(stacks))
    write_if_changed(svg_path, render_svg(stacks, title=args.title, width=args.width))
    total = sum(stack.count for stack in aggregate(stacks))
    print(f"[INFO] backend={result.backend} total={total}")
    for path in (result.trace, result.text_path, folded_path, svg_path):
        print(f"[INFO] {path}")
    return 0


def _cmd_pgo_plan(args: argparse.Namespace) -> int:
    """输出 PGO 参数.

    :param args: 解析后的参数
    :return: 退出码
    """
    plan_value = pgo.plan(args.lang, args.stage, args.profile, toolchain=args.toolchain, binary=args.binary)
    print(pgo.format_plan(plan_value, args.format))
    if args.format in {"env", "flags"}:
        for note in plan_value.notes:
            print(f"[note] {note}", file=sys.stderr)
    return 0


def _cmd_pgo_merge(args: argparse.Namespace) -> int:
    """合并 profile.

    :param args: 解析后的参数
    :return: 退出码
    """
    argv = pgo.merge(
        args.lang,
        args.input,
        args.output,
        toolchain=args.toolchain,
        llvm_profdata=args.llvm_profdata,
        dry_run=args.dry_run,
    )
    if args.dry_run:
        print(shlex.join(argv))
    else:
        print(f"[INFO] merged -> {args.output}")
    return 0


def _cmd_pgo_build(args: argparse.Namespace) -> int:
    """在 PGO 环境下构建.

    :param args: 解析后的参数
    :return: 退出码
    """
    command = list(args.command)
    if command and command[0] == "--":
        command = command[1:]
    plan_value = pgo.build(
        args.lang,
        args.stage,
        args.profile,
        command,
        toolchain=args.toolchain,
        binary=args.binary,
        dry_run=args.dry_run,
        inject_flags=args.inject_flags,
    )
    if args.dry_run:
        for key, value in plan_value.env.items():
            print(f"{key}={value}")
        effective = pgo.injected(plan_value, command) if (args.inject_flags or args.lang == "java") else command
        print(shlex.join(effective))
    else:
        print(f"[INFO] built with {args.lang} PGO {args.stage}")
    return 0


def _cmd_pgo_detect(args: argparse.Namespace) -> int:
    """从可执行文件猜编译器家族.

    :param args: 解析后的参数
    :return: 退出码
    """
    report = compiler.detect(args.binary)
    if args.json:
        print(json.dumps(report.as_dict(), ensure_ascii=False, indent=2))
        return 0
    print(f"format: {report.format}")
    print(f"family: {report.family}")
    print(f"confidence: {report.confidence}")
    if report.evidence:
        print("evidence:")
        for item in report.evidence:
            print(f"  {item}")
    else:
        print("evidence: (无)")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """CLI 入口.

    :param argv: 命令行参数(不含程序名); `None` 取 `sys.argv[1:]`
    :return: 退出码 —— 0 成功, 1 数据/命令失败, 2 平台/工具不支持
    """
    console.utf8_stdio()
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.handler(args))
    except (UnsupportedError, MissingToolError) as error:
        print(f"[error] {error}", file=sys.stderr)
        return 2
    except ProfileError as error:
        print(f"[error] {error}", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"[error] {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("[error] 已中断", file=sys.stderr)
        return 130
