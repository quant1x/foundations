# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""Java 采样: JDK Flight Recorder (JFR) 的采集与 JSON 解析.

Java 的方法名由 JVM/runtime 提供, 不依赖 ELF/PDB 符号; 因此只要 JFR 能录到
`jdk.ExecutionSample`, 就能直接出图. 采集用 `jcmd JFR.start/stop`, 转换用
`jfr print --json`; 两者都属于 JDK (17+) 自带工具.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from . import process
from .errors import ProfileError
from .folded import Stack


def _frame_name(frame: dict[str, object]) -> str:
    """把 JFR 栈帧转成 `包.类.方法`.

    :param frame: JFR `stackTrace.frames` 里的一项
    :return: 方法名; 缺方法信息时返回 `[unknown]`
    """
    method = frame.get("method")
    if not isinstance(method, dict):
        return "[unknown]"
    class_type = method.get("type")
    method_name = method.get("name")
    if not isinstance(method_name, str) or not method_name:
        return "[unknown]"
    if not isinstance(class_type, dict):
        return method_name
    class_name = class_type.get("name")
    if not isinstance(class_name, str) or not class_name:
        return method_name
    package = class_type.get("package")
    package_name = package.get("name") if isinstance(package, dict) else None
    if isinstance(package_name, str) and package_name and not class_name.startswith(package_name):
        return f"{package_name.replace('/', '.')}.{class_name}.{method_name}"
    return f"{class_name}.{method_name}"


def parse_json(text: str) -> list[Stack]:
    """解析 `jfr print --json` 的 ExecutionSample 事件.

    :param text: `jfr print --json --events jdk.ExecutionSample` 的输出
    :return: 根→叶的栈, 每个采样计 1
    :raises ProfileError: JSON 非法
    """
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as error:
        raise ProfileError(f"JFR JSON 解析失败: {error}") from error
    recording = payload.get("recording") if isinstance(payload, dict) else None
    events = recording.get("events") if isinstance(recording, dict) else None
    if events is None and isinstance(payload, dict):
        events = payload.get("events")
    stacks: list[Stack] = []
    for event in events or []:
        if not isinstance(event, dict) or event.get("type") != "jdk.ExecutionSample":
            continue
        values = event.get("values")
        if not isinstance(values, dict):
            continue
        stack_trace = values.get("stackTrace")
        frames = stack_trace.get("frames") if isinstance(stack_trace, dict) else None
        names = [_frame_name(frame) for frame in frames or [] if isinstance(frame, dict)]
        if not names:
            names = ["[unknown]"]
        # JFR 的 frames 是叶→根, 反转成 folded 约定的根→叶.
        stacks.append(Stack(tuple(reversed(names)), 1))
    return stacks


def read_jfr(path: str | Path) -> list[Stack]:
    """读取 `.jfr` 文件, 调 `jfr print --json` 转成栈.

    :param path: `.jfr` 文件
    :return: 根→叶的栈
    :raises MissingToolError: 找不到 `jfr`
    :raises ProfileError: `jfr` 失败或没有样本
    """
    tool = process.require_tool("jfr", "JDK 17+ 自带 jfr; 把新版 JDK 的 bin 加到 PATH")
    text = process.capture_text(
        [
            tool,
            "print",
            "--json",
            "--events",
            "jdk.ExecutionSample",
            "--stack-depth",
            "128",
            str(path),
        ]
    )
    stacks = parse_json(text)
    if not stacks:
        raise ProfileError(f"{path}: JFR 里没有 jdk.ExecutionSample 样本")
    return stacks


def _duration_millis(duration: float) -> str:
    """把秒转成 JFR 的毫秒时长文本.

    :param duration: 秒
    :return: 如 `30000ms`
    """
    return f"{max(1, int(duration * 1000))}ms"


def capture(pid: int, output: str | Path, duration: float) -> tuple[str, Path]:
    """用 `jcmd` 附加到 JVM, 录一段 JFR 并转成 JSON.

    :param pid: Java 进程 PID
    :param output: 产物目录
    :param duration: 采样秒数
    :return: `(jfr print --json 文本, recording.jfr 路径)`
    :raises MissingToolError: 找不到 `jcmd` / `jfr`
    :raises ProfileError: `jcmd` 失败、文件为空或没有样本
    """
    if duration <= 0:
        raise ProfileError("JFR 采集需要正的 --duration (秒)")
    jcmd = process.require_tool("jcmd", "JDK 自带 jcmd")
    jfr = process.require_tool("jfr", "JDK 17+ 自带 jfr")
    directory = Path(output)
    directory.mkdir(parents=True, exist_ok=True)
    recording = directory / "recording.jfr"
    recording.unlink(missing_ok=True)
    name = "labs-profile"
    process.run(
        [
            jcmd,
            str(pid),
            "JFR.start",
            f"name={name}",
            "settings=profile",
            f"duration={_duration_millis(duration)}",
            f"filename={recording}",
            "dumponexit=true",
        ],
        check=True,
    )
    try:
        time.sleep(duration + 0.5)
    finally:
        # duration 到了 JFR 会自行停止; 这里再 stop 一次, 失败不掩盖主错误.
        process.run([jcmd, str(pid), "JFR.stop", f"name={name}"], check=False)
    if not recording.is_file() or recording.stat().st_size == 0:
        raise ProfileError(f"JFR 没有生成有效 recording: {recording}")
    text = process.capture_text(
        [
            jfr,
            "print",
            "--json",
            "--events",
            "jdk.ExecutionSample",
            "--stack-depth",
            "128",
            str(recording),
        ]
    )
    if not parse_json(text):
        raise ProfileError(f"{recording}: 没有 jdk.ExecutionSample 样本")
    return text, recording
