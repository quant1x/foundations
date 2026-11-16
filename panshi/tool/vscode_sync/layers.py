# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""layers —— 「共享层 → 平台层」目录树深合并引擎（与具体成品无关）.

本模块是 :mod:`panshi.tool.vscode_sync` 的可复用内核, 只认抽象的分层布局::

    <root>/<default_layer>/     共享层（入库）
    <root>/<prefix><platform>/  平台覆盖层（入库, 可选）
              ↓ 按当前平台深合并（后者覆盖前者）
    <root>/<output_layer>/      产物目录（通常被 .gitignore 忽略）

具体成品名（VS Code 的 ``.vscode-default`` / ``.vscode-<platform>`` / ``.vscode``）
由 cli 传入或通过本模块的同名默认常量取用, 换一套前缀即可服务于别的目标 —— 因此
本文件不写死任何成品语义, 只实现"分层 + 合并 + 幂等写盘"三件事。

合并语义（对齐 VS Code 自身的设置合并规则, 亦适用于任何 JSON 分层配置）:

- 对象递归合并; 数组整体替换;
- 例外: ``named_lists`` 指定的键（如 tasks.json 的 ``tasks`` 按 ``label``、
  launch.json 的 ``configurations`` / ``compounds`` 按 ``name``）先按名字配对再
  递归合并, 故平台层只需写差异字段, 不必重复整条记录;
- 非 JSON 文件由高层整体覆盖同名文件。

分层源按 **JSONC** 解析（对齐 VS Code 自身的读取口径）: 允许 ``//`` 与 ``/* */``
注释及尾逗号, 由 :mod:`panshi.tool.vscode_sync.jsonc` 把注释/尾逗号换成等量空白后
交给标准库 ``json``; 产物一律输出**严格 JSON**（生成物不需要注释）。

幂等: 内容未变则不写盘（避免触发目标成品的文件监听）。依赖仅标准库。

对外 API:
- :func:`detect_platform`: ``sys.platform`` → 平台层后缀;
- :func:`find_upward`: 从起点向上定位标记所在目录;
- :func:`resolve_root`: 定位工作区根目录;
- :func:`layer_dirs`: 按优先级返回已存在的层目录;
- :func:`merge_value` / :func:`merge_named_list` / :func:`merge_document`: 合并原语;
- :func:`build_output`: 合并结果为 {相对路径: 文本};
- :func:`sync`: 写盘或校验, 返回进程退出码。

依赖边界 (为何不复用 base/environment): 本模块的向上查找与
:mod:`mpr.base.environment` 的 ``find_upward`` / ``find_project_root`` 语义相同,
但一个只做 JSON 合并的标准库工具不必绑定到 base 的加载链上 (base 下还有 loguru / numpy 等
可选依赖), 故此处保留一份极小的向上查找, 标记表与顺序与 base 对齐
(:data:`PROJECT_MARKERS`)。语义若变, 两处须同步。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping

from . import jsonc

# 成品默认名: VS Code 工作区分层布局（cli 可用同名参数覆盖以服务别的目标）
DEFAULT_LAYER = ".vscode-default"
OUTPUT_LAYER = ".vscode"
PLATFORM_LAYER_PREFIX = ".vscode-"

# sys.platform -> 平台层目录后缀; 未收录的平台只应用共享层
PLATFORMS: Dict[str, str] = {
    "win32": "windows",
    "cygwin": "windows",
    "msys": "windows",
    "darwin": "macos",
    "linux": "linux",
}

# 项目根标记 (按此顺序定位) 与向上查找层数上限, 均与 base/environment.py 对齐:
# 不复用该模块是为了让本工具只依赖标准库, 详见本模块 docstring「依赖边界」
PROJECT_MARKERS = ("pyproject.toml", "LICENSE", ".git")
MAX_UP_LEVELS = 10

# 需"按名字配对"的 JSON 列表键: 文件名 -> {列表键: 名称键}
NAMED_LISTS: Dict[str, Dict[str, str]] = {
    "tasks.json": {"tasks": "label"},
    "launch.json": {"configurations": "name", "compounds": "name"},
}


def detect_platform(platform_key: str | None = None) -> str | None:
    """返回平台层后缀; ``platform_key`` 缺省时取 ``sys.platform``, 未收录返回 None.

    :param platform_key: 平台键; `None` 取当前系统
    :return: 平台层后缀(如 `windows`); 未收录时为 `None`
    """
    return PLATFORMS.get(platform_key or sys.platform)


def find_upward(start: Path, marker: str) -> Path | None:
    """从 ``start`` 向上定位 ``marker`` (文件/目录) 所在目录; 未找到返回 None.

    向上层数受 :data:`MAX_UP_LEVELS` 限制: 起始目录很深时不至于一路扫到文件系统根
    (语义与 ``base/environment.find_upward`` 一致, 找不到时返回 None)。

    :param start: 起点目录
    :param marker: 要查找的文件或目录名
    :return: 含该标记的目录; 未找到时为 `None`
    """
    current = Path(start).resolve()
    for _ in range(MAX_UP_LEVELS):
        if (current / marker).exists():
            return current
        parent = current.parent
        if parent == current:  # 已到文件系统根
            break
        current = parent
    return None


def resolve_root(
    start: Path,
    default_layer: str = DEFAULT_LAYER,
) -> Path:
    """定位分层配置的工作区根目录.

    两级判定, 先命中先返回:

    1. **项目根**（:data:`PROJECT_MARKERS`: ``pyproject.toml`` → ``LICENSE`` →
       ``.git``, 且该目录下确有共享层）—— 绝大多数场景即此; 取项目根而非"含层的
       最近祖先", 是为了让同一工作区的产物目录与代码各项工具的口径一致;
    2. **共享层持有者**（以共享层目录名为标记向上找）—— 覆盖项目根标记缺失的工作区
       (裸目录 / 非 python 仓库), 以及"分层配置在上层、代码在子项目"这类布局;
    3. 都没有: 退回项目根或 ``start`` 自身, 由 :func:`sync` 报"未找到任何配置层"。

    :param start: 起点目录
    :param default_layer: 共享层目录名
    :return: 工作区根目录
    """
    start = Path(start).resolve()
    project_root: Path | None = None
    for marker in PROJECT_MARKERS:
        found = find_upward(start, marker)
        if found is None:
            continue
        project_root = project_root or found
        if (found / default_layer).is_dir():
            return found
    holder = find_upward(start, default_layer)
    if holder is not None:
        return holder
    return project_root or start


def layer_dirs(
    root: Path,
    platform: str | None,
    default_layer: str = DEFAULT_LAYER,
    prefix: str = PLATFORM_LAYER_PREFIX,
) -> List[Path]:
    """按「共享层 -> 平台层」顺序返回已存在的配置层目录.

    :param root: 工作区根目录
    :param platform: 平台层后缀; `None` 表示只用共享层
    :param default_layer: 共享层目录名
    :param prefix: 平台层目录名前缀
    :return: 已存在的层目录(共享层在前)
    """
    names = [default_layer] + ([f"{prefix}{platform}"] if platform else [])
    found = []
    for name in names:
        candidate = Path(root) / name
        if candidate.is_dir():
            found.append(candidate)
    return found


def merge_value(base: Any, override: Any, named_key: str | None = None) -> Any:
    """递归合并 base/override, override 优先; named_key 非空时列表按名字配对.

    :param base: 低层取值
    :param override: 高层取值
    :param named_key: 列表按该键配对; `None` 表示列表整体替换
    :return: 合并结果
    """
    if isinstance(base, dict) and isinstance(override, dict):
        merged = dict(base)
        for key, value in override.items():
            merged[key] = merge_value(base[key], value) if key in base else value
        return merged
    if isinstance(base, list) and isinstance(override, list) and named_key:
        return merge_named_list(base, override, named_key)
    return override


def merge_named_list(base: List[Any], override: List[Any], named_key: str) -> List[Any]:
    """按条目内的 named_key 配对: 同名条目递归合并, 新名字追加到末尾.

    :param base: 低层列表
    :param override: 高层列表
    :param named_key: 配对用的条目标识键
    :return: 合并后的列表
    """
    merged = list(base)
    positions = {
        item[named_key]: index
        for index, item in enumerate(merged)
        if isinstance(item, dict) and named_key in item
    }
    for item in override:
        name = item.get(named_key) if isinstance(item, dict) else None
        if name is not None and name in positions:
            index = positions[name]
            merged[index] = merge_value(merged[index], item)
        else:
            merged.append(item)
    return merged


def merge_document(
    name: str,
    layers: List[Mapping[str, Any]],
    named_lists: Mapping[str, Mapping[str, str]] | None = None,
) -> Dict[str, Any]:
    """把同一份 JSON 文档的各层依次合并.

    ``named_lists`` 显式传空 dict 即表示"本文件无任何按名配对的列表", 故此处判
    ``is None`` 而非真值 —— 否则空 dict 会被当作未指定而回落 VS Code 的规则。

    :param name: 文件名(用于查按名配对的默认规则)
    :param layers: 从低到高的各层文档
    :param named_lists: 按名配对规则; `None` 取 :data:`NAMED_LISTS`
    :return: 合并后的文档
    """
    named = dict((NAMED_LISTS if named_lists is None else named_lists).get(name, {}))
    merged: Dict[str, Any] = {}
    for layer in layers:
        for key, value in layer.items():
            if key in merged:
                merged[key] = merge_value(merged[key], value, named.get(key))
            else:
                merged[key] = value
    return merged


def build_output(
    root: Path,
    platform: str | None,
    default_layer: str = DEFAULT_LAYER,
    prefix: str = PLATFORM_LAYER_PREFIX,
    named_lists: Mapping[str, Mapping[str, str]] | None = None,
) -> Dict[str, str]:
    """按平台合并各配置层, 返回 {相对路径: 文本内容}.

    任一层出现非对象根或非法的 JSON 时抛 ``ValueError``（含分层源路径, 便于定位）。

    :param root: 工作区根目录
    :param platform: 平台层后缀; `None` 表示只用共享层
    :param default_layer: 共享层目录名
    :param prefix: 平台层目录名前缀
    :param named_lists: 按名配对规则; `None` 取缺省规则
    :return: 相对路径到产物文本的映射
    :raises ValueError: 非 UTF-8、JSON 解析失败, 或根不是对象
    """
    root = Path(root)
    sources: Dict[str, List[Path]] = {}
    for layer in layer_dirs(root, platform, default_layer, prefix):
        for path in sorted(layer.rglob("*")):
            if path.is_file():
                sources.setdefault(path.relative_to(layer).as_posix(), []).append(path)

    output: Dict[str, str] = {}
    for name, paths in sources.items():
        if not name.endswith(".json"):
            try:
                output[name] = paths[-1].read_text(encoding="utf-8")
            except UnicodeDecodeError as exc:
                raise ValueError(f"非 UTF-8 文本, 无法按文本合并: {paths[-1]} ({exc})") from exc
            continue
        documents = []
        for path in paths:
            try:
                # 分层源按 JSONC 解析: 允许 // 与 /* */ 注释及尾逗号 (VS Code 同口径)
                document = jsonc.loads(path.read_text(encoding="utf-8"))
            except ValueError as exc:  # json.JSONDecodeError 即 ValueError
                raise ValueError(f"JSON 解析失败: {path} ({exc})") from exc
            if not isinstance(document, dict):
                raise ValueError(f"JSON 配置必须是对象: {path}")
            documents.append(document)
        merged = merge_document(name, documents, named_lists)
        output[name] = json.dumps(merged, ensure_ascii=False, indent=4) + "\n"
    return output


def sync(
    root: Path,
    platform: str | None,
    check: bool,
    default_layer: str = DEFAULT_LAYER,
    output_layer: str = OUTPUT_LAYER,
    prefix: str = PLATFORM_LAYER_PREFIX,
    named_lists: Mapping[str, Mapping[str, str]] | None = None,
    hint: str = "python -m panshi.tool.vscode_sync",
) -> int:
    """把分层源合并写入 ``root/<output_layer>/``（``check`` 时只校验不写盘）.

    返回进程退出码: 0 已同步或无变化; 1 缺少分层源 / 解析失败 / ``check`` 下有差异。

    :param root: 工作区根目录
    :param platform: 平台层后缀; `None` 表示只用共享层
    :param check: 只校验不写盘
    :param default_layer: 共享层目录名
    :param output_layer: 产物目录名
    :param prefix: 平台层目录名前缀
    :param named_lists: 按名配对规则; `None` 取缺省规则
    :param hint: 校验失败时提示的重跑命令
    :return: 退出码
    """
    root = Path(root)
    try:
        output = build_output(root, platform, default_layer, prefix, named_lists)
    except ValueError as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1
    if not output:
        print(f"[FAIL] 未找到任何配置层（{root} 下缺 {default_layer}/？可用 --root 指定）", file=sys.stderr)
        return 1

    stale = 0
    for name, text in sorted(output.items()):
        dest = root / output_layer / name
        current = dest.read_text(encoding="utf-8") if dest.is_file() else None
        if current == text:
            print(f"[SKIP] {output_layer}/{name} 已是最新")
            continue
        stale += 1
        if check:
            print(f"[DIFF] {output_layer}/{name} 与分层源不一致")
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text, encoding="utf-8", newline="\n")
        print(f"[WRITE] {output_layer}/{name}")

    if check and stale:
        print(f"[FAIL] 请运行 {hint} 重新生成", file=sys.stderr)
        return 1
    print("[OK] 无变化" if not stale else "[OK] 已生成")
    return 0
