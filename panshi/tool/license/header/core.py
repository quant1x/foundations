# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi.tool.license.header.core — 语言无关的处理框架.

统一提供: 文件收集与排除、头部要素的标准项目配置解析、EOL/BOM 检测、旧头部块
识别与删除、文本变换引擎与落盘。头部要素 (版权行前缀/持有人/SPDX license) 由
仓库根标准项目配置经 :func:`resolve_config` 解析 (规则见该函数与
``project_meta``), 运行前以 :func:`configure` 生效。版权持有人与 SPDX 均为
必要信息 (copyright 模板 "<prefix> <year> <holder>" 的必填变量), 无内置默认,
解析不到即报错。语言差异 (注释符 / 须置顶行 / 附加头部行 / 幂等判定) 由
``handlers`` 模块中各语言实现承担; 命令行入口见 ``cli``。
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import TYPE_CHECKING, Dict, List, Sequence, Tuple

from mpr.base import globmatch

from ...vendored import is_vendored
from . import project_meta

if TYPE_CHECKING:  # 避免循环导入; handlers 依赖 core 的头部常量
    from .handlers import LanguageHandler

# ---------------------------------------------------------------------------
# 头部目标文本常量 (各语言共用; 后续平铺到其它语言实现时保持语义一致)
# ---------------------------------------------------------------------------
COPYRIGHT_PREFIX = "Copyright (C)"  # copyright 模板前缀: "<prefix> <year> <holder>"
CODING_LINE = "# -*- coding: UTF-8 -*-"  # python PEP 263 编码声明
DEFAULT_YEAR = 2026

# 运行时生效的头部要素 (configure() 以项目配置覆盖; copyright 模板的必要信息 =
# 版权持有人 + SPDX, 无任何内置默认, 必须经 resolve_config() 从项目配置解析成功
# (缺失即报错引导补全), 才能运行写头)
_active_prefix = COPYRIGHT_PREFIX
_active_holder: str | None = None
_active_spdx_id: str | None = None

# 遍历目录树时跳过的目录 (构建产物 / 虚拟环境 / 第三方等)
EXCLUDE_DIRS = {
    ".git",
    ".idea",
    ".vscode",
    ".venv",
    "venv",
    ".mypy_cache",
    ".pytest_cache",
    ".cargo",
    ".conan",
    ".zig-cache",
    "__pycache__",
    "node_modules",
    "target",
    "zig-out",
    "dist",
}

# 遍历时按文件名跳过的生成文件: setuptools-scm 每次构建重写 _version.py
# (无版权头, gitignore 不追踪), 不应纳入写头与 --check 范围
EXCLUDE_FILES = {"_version.py"}

# 非源码目录: 文档档案 (docs) 与垃圾站 (temp), 不论在哪一级都不写头 ——
# 前者的文件常是外部原文或资料, 后者的内容不入库; 显式点名该目录 (或其中的
# 文件) 时仍照常处理, 即"强制"
NON_SOURCE_DIRS = {"docs", "temp"}

# 旧头部块识别关键字: 块内任一行命中即视为"版权/许可证头部"待删除
_NOTICE_RE = re.compile(r"Copyright|SPDX-License-Identifier|Licensed under")


class FileResult:
    """单个文件处理结果. status: skip / add / update / plan / error.

    add = 文件原本无版权/许可证头部 (纯新增); update = 替换了文件原有旧头部.

    :param path: 被处理的文件
    :param status: 处理结果状态
    :param detail: 附加说明(写进结果行)
    """

    def __init__(self, path: Path, status: str, detail: str = "") -> None:
        """**记一条结果**: 文件、状态与说明

        :param path: 被处理的文件
        :param status: 处理结果状态
        :param detail: 附加说明
        """
        self.path = path
        self.status = status
        self.detail = detail


def copyright_line(year: int) -> str:
    """copyright 模板行: "<prefix> <year> <holder>" (holder 必须已从配置解析).

    :param year: 版权年份
    :return: 完整的版权行
    :raises ConfigError: 版权持有人尚未解析
    """
    if _active_holder is None:
        raise ConfigError(
            "版权持有人未解析: 必须先经 resolve_config() 从项目配置的作者字段取得"
        )
    return f"{_active_prefix} {year} {_active_holder}"


def spdx_line() -> str:
    """当前生效的 SPDX 行完整文本 (由项目配置解析出的 SPDX id 决定).

    :return: 完整的 SPDX 行
    :raises ConfigError: SPDX 尚未解析
    """
    if _active_spdx_id is None:
        raise ConfigError(
            "SPDX license 未解析: 必须先经 resolve_config() 从标准项目配置取得"
        )
    return f"SPDX-License-Identifier: {_active_spdx_id}"


def header_meta() -> Dict[str, str]:
    """当前生效的头部要素明细 (info 子命令展示用); 缺失即抛 :class:`ConfigError`.

    :return: `prefix` / `holder` / `spdx_id` 三项
    :raises ConfigError: 必要信息尚未解析
    """
    if _active_holder is None or _active_spdx_id is None:
        raise ConfigError(
            "版权/许可证必要信息未解析: 必须先经 resolve_config() 从项目配置取得"
        )
    return {
        "prefix": _active_prefix,
        "holder": _active_holder,
        "spdx_id": _active_spdx_id,
    }


def configure(
    prefix: str | None = None,
    holder: str | None = None,
    spdx_id: str | None = None,
) -> None:
    """按解析结果覆盖头部要素; 传 None 的项保持当前值 (必要项须由 resolve 提供).

    :param prefix: 版权行前缀
    :param holder: 版权持有人
    :param spdx_id: SPDX 标识
    """
    global _active_prefix, _active_holder, _active_spdx_id
    if prefix is not None:
        _active_prefix = prefix
    if holder is not None:
        _active_holder = holder
    if spdx_id is not None:
        _active_spdx_id = spdx_id


# ---------------------------------------------------------------------------
# 项目版权/许可证信息来源: 仓库根标准项目配置按序检索 (pyproject.toml →
# Cargo.toml → pom.xml), 取第一处能提供 SPDX 表达式的文件; license-header.toml
# 仅在三类标准配置全不存在时兜底 (纯 c++ / 纯 go 等无元数据项目)。必要信息
# (版权持有人 + SPDX) 均无内置默认, 缺失即报错引导在项目配置中补全。
# ---------------------------------------------------------------------------
CONFIG_FILENAME = project_meta.CONFIG_FILENAME


class ConfigError(Exception):
    """项目版权/许可证信息缺失或内容非法 (无法确定头部要素)."""


def git_root_of(start: Path) -> Path | None:
    """从 start 向上找首个含 .git (目录或文件, worktree) 的仓库根; 无则 None.

    :param start: 起点(文件或目录)
    :return: git 仓库根; 找不到时为 `None`
    """
    for d in (start if start.is_dir() else start.parent, *start.parents):
        if (d / ".git").exists():
            return d
    return None


def _project_root_of(start: Path) -> Path | None:
    """定位项目根: 优先 git 仓库根; 非 git 时沿祖先找含标准配置/配置文件的目录.

    :param start: 起点(文件或目录)
    :return: 项目根; 找不到时为 `None`
    """
    git_root = git_root_of(start)
    if git_root is not None:
        return git_root
    for d in (start if start.is_dir() else start.parent, *start.parents):
        if any((d / fname).is_file() for fname, _ in project_meta.STANDARD_CONFIGS):
            return d
        if (d / CONFIG_FILENAME).is_file():
            return d
    return None


def load_config(path: Path) -> Dict[str, str]:
    """读取配置文件的元数据段 (TOML), 返回可覆盖字段 {prefix, holder, spdx_id}; 缺省项不含.

    :param path: 配置文件路径
    :return: 已有的覆盖项
    :raises ConfigError: 解析失败、结构不对或字段不是非空字符串
    """
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, OSError, UnicodeDecodeError) as e:
        raise ConfigError(f"{path}: 配置解析失败 ({e})") from e
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: 顶层必须是 TOML 表")
    c = data.get("copyright", {})
    l = data.get("license", {})
    if not isinstance(c, dict) or not isinstance(l, dict):
        raise ConfigError(f"{path}: [copyright] 与 [license] 必须是表")
    overrides: Dict[str, str] = {}
    for key, val in (
        ("prefix", c.get("prefix")),
        ("holder", c.get("holder")),
        ("spdx_id", l.get("spdx")),
    ):
        if val is None:
            continue
        if not isinstance(val, str) or not val.strip():
            raise ConfigError(f"{path}: {key} 必须是非空字符串")
        overrides[key] = val
    return overrides


def _config_hint(fname: str) -> str:
    """返回配置缺失时"怎么配置"的示例文本 (多行); 未知文件返回空串.

    :param fname: 配置文件名
    :return: 以换行开头的示例文本; 无示例时为空串
    """
    hint = project_meta.CONFIG_HINTS.get(fname)
    return "" if hint is None else "\n" + hint.rstrip("\n")


def resolve_config(cwd: Path) -> Tuple[Dict[str, str], Path | None]:
    """解析生效的头部要素与信息来源文件路径 (必要信息必须真实可溯, 无内置默认).

    copyright 行的必要信息 = 版权持有人 + SPDX, 均须由项目配置提供:

    1. 在项目根按顺序检索标准项目配置 pyproject.toml → Cargo.toml → pom.xml,
       取第一处能提供 SPDX 表达式的文件 (多语言单仓命中其一即可);
       持有人取该文件作者/开发者字段 —— 同为必要信息, 缺失即报错要求补全
       (不再有组织默认值可回退);
    2. 存在标准配置但均未提供 SPDX (如 pyproject 仅 license={file=...},
       Cargo/pom 亦无表达式) → 报错并列出各文件缺失原因;
    3. 三类标准配置全不存在 (纯 c++ / 纯 go 等) → 必须提供 ``license-header.toml``
       配置文件的 [copyright]/[license] 段且同时含 holder 与 spdx, 否则报错。

    :param cwd: 起始目录, 用于向上定位项目根
    :return: `(头部要素覆盖项, 信息来源文件)`; 元数据取自标准配置时文件项为 `None`
    :raises ConfigError: 找不到项目根、无 SPDX 或无版权持有人
    """
    start = cwd.resolve()
    root = _project_root_of(start)
    if root is None:
        raise ConfigError(
            f"{start}: 非 git 目录且未发现 pyproject.toml / Cargo.toml / pom.xml "
            f"或配置文件 {CONFIG_FILENAME}, 无法确定版权/许可证。两种补法:\n"
            "  1) 在该目录或其上层放置任一标准项目配置, 声明 SPDX 与作者字段;\n"
            "  2) 在该文件写 [copyright]/[license] 段:"
            + _config_hint(CONFIG_FILENAME)
        )
    reasons: List[str] = []
    present: List[tuple[str, str]] = []
    for fname, parser_name in project_meta.STANDARD_CONFIGS:
        path = root / fname
        if not path.is_file():
            continue
        present.append((fname, parser_name))
        src = getattr(project_meta, parser_name)(path)
        if src.spdx is None:
            reasons.append(f"{path.name}: {src.note}")
            continue
        holder = src.holder
        if holder is None:
            raise ConfigError(
                f"{path}: 提供了 SPDX ({src.spdx}) 但缺少作者/开发者字段 —— "
                "版权持有人为必要信息 (copyright 模板必填变量), 请在该文件补全作者"
                + _config_hint(path.name)
            )
        return {"holder": holder, "spdx_id": src.spdx}, path
    if present:
        lines = [f"{root}: 存在标准项目配置但均未提供 SPDX license:"]
        for (fname, _), reason in zip(present, reasons):
            lines.append(f"  - {reason}")
            hint = project_meta.CONFIG_HINTS.get(fname)
            if hint:
                lines.extend(f"      {line}" for line in hint.rstrip("\n").splitlines())
        lines.append(
            f"  请按上述示例补全 SPDX 表达式, 而不是以 {CONFIG_FILENAME} 兜底"
        )
        raise ConfigError("\n".join(lines))
    fallback = root / CONFIG_FILENAME
    if fallback.is_file():
        cfg = load_config(fallback)
        missing = [k for k in ("holder", "spdx_id") if k not in cfg]
        if missing:
            raise ConfigError(
                f"{fallback}: 缺少必要信息 ({'、'.join(missing)}) —— 版权持有人与 SPDX 不可缺省。"
                "该文件只写 [ignore] 也是允许的, 此时这两项须由 pyproject.toml / Cargo.toml / "
                "pom.xml 提供; 三类标准配置都不存在时才需要在这里补 [copyright] 与 [license]"
                + _config_hint(CONFIG_FILENAME)
            )
        return cfg, fallback
    raise ConfigError(
        f"{root}: 未发现 pyproject.toml / Cargo.toml / pom.xml 等标准配置, "
        f"必须在 {CONFIG_FILENAME} 写 [copyright] 与 [license] (标注 SPDX 与版权持有人)"
        + _config_hint(CONFIG_FILENAME)
    )


def detect_eol(text: str) -> Tuple[str, bool]:
    """返回 (行结束符, 原文本是否以换行结尾).

    :param text: 文件全文
    :return: `(行结束符, 是否以换行结尾)`
    """
    if "\r\n" in text:
        return "\r\n", text.endswith("\r\n")
    if "\n" in text:
        return "\n", text.endswith("\n")
    return "\n", False


def is_excluded_dir(d: Path) -> bool:
    """目录是否应整体跳过 (构建产物 / 虚拟环境 / 非源码 / vendor 引入的源码).

    :param d: 待判定的目录
    :return: 应跳过为真
    """
    name = d.name
    return (
        name in EXCLUDE_DIRS
        or name.lower() in NON_SOURCE_DIRS
        or name.startswith("build")
        or name.startswith("cmake-build")
        or name.endswith(".egg-info")
        or is_vendored(d)
    )


def iter_source_files(roots: Sequence[Path], extensions: Sequence[str]) -> List[Path]:
    """收集待处理文件: 指定文件 / 目录 (剪枝跳过构建产物、非源码与 vendor 目录) / 默认仓库根全部源码.

    :param roots: 待处理的文件或目录
    :param extensions: 支持的扩展名(含前导点)
    :return: 升序的文件列表
    """
    files: List[Path] = []
    stack: List[Path] = []
    for root in roots:
        p = root
        if p.is_file():
            if p.suffix.lower() in extensions and p.name not in EXCLUDE_FILES:
                files.append(p)
            continue
        if p.is_dir():
            stack.append(p)
            continue
        print(f"[skip] 路径不存在: {p}")

    while stack:
        cur = stack.pop()
        try:
            children = sorted(cur.iterdir(), key=lambda c: c.name)
        except OSError:
            continue
        dirs = [c for c in children if c.is_dir()]
        files.extend(
            c
            for c in children
            if c.is_file() and c.suffix.lower() in extensions and c.name not in EXCLUDE_FILES
        )
        stack.extend(d for d in dirs if not is_excluded_dir(d))
    files.sort(key=str)
    return files


def load_ignore(repo_root: Path) -> Tuple[str, ...]:
    """仓库根配置里的忽略清单 (无配置或未声明时为空).

    忽略清单始终读取, 与 ``[copyright]`` / ``[license]`` 仅在无标准配置时兜底
    的角色无关.

    :param repo_root: 仓库根目录
    :return: 相对仓库根的忽略模式元组
    """
    return project_meta.ignore_paths(repo_root / project_meta.CONFIG_FILENAME)


def rel_posix(path: Path, base: Path) -> str:
    """相对 `base` 的正斜杠路径; 不在其下时为空串.

    :param path: 目标路径
    :param base: 基准目录
    :return: 相对路径 (posix 形式); 无法相对化时为空串
    """
    try:
        return path.resolve().relative_to(base.resolve()).as_posix()
    except ValueError:
        return ""


def match_ignore(rel: str, patterns: Sequence[str]) -> bool:
    """相对路径是否命中忽略清单.

    规则 = **锚定仓库根的 glob, ``**`` 为 globstar (零到多段)**, 实现见
    :func:`mpr.base.globmatch.match` —— 与 Python 3.13 ``PurePath.full_match()`` /
    bash ``globstar`` 同义: ``*`` 不跨段、大小写敏感、点开头的
    名字照常匹配; 以 ``/**`` 结尾的模式表示该目录下至少一个条目 (等价 ``/**/*``);
    ``libs/*.h`` 只匹配仓库根下的 ``libs/``, 任意深度请写 ``**/*.h``.

    :param rel: 相对仓库根的正斜杠路径
    :param patterns: 忽略模式
    :return: 命中任一模式为真
    """
    return globmatch.match_any(rel, patterns)


def filter_ignored(
    files: Sequence[Path], patterns: Sequence[str], base: Path
) -> Tuple[List[Path], List[Path]]:
    """按忽略清单把候选文件分成「保留」与「忽略」两组.

    :param files: 候选文件
    :param patterns: 忽略模式 (相对 base)
    :param base: 仓库根目录
    :return: `(保留, 忽略)`, 两组都保持原顺序
    """
    if not patterns:
        return list(files), []
    kept: List[Path] = []
    ignored: List[Path] = []
    for f in files:
        if match_ignore(rel_posix(f, base), patterns):
            ignored.append(f)
        else:
            kept.append(f)
    return kept, ignored


def strip_old_header(lines: List[str], start: int, handler: LanguageHandler) -> int:
    """删除文件最前 (自 start 起) 的旧版权/许可证头部注释块.

    旧头部注释块仅限紧邻的连续注释段 (空行即段界): 块内命中 _NOTICE_RE 才删除,
    并顺带吞掉块后的空行; 块后以空行分隔的功能说明 / 静态检查指令注释
    (如 conanfile.py 的 ``pyright:``) 不属于旧头部, 原样保留。
    注释段边界按语言判定 (``handler.comment_block_end``): 纯行注释按注释符前缀,
    须逐行闭合的注释 (如 vue 的 ``<!-- ... -->``) 另可识别跨行块形式。
    否则原样返回 start (保留模块功能说明等非版权注释)。

    :param lines: 文件全文按行切分的结果
    :param start: 正文起点行号
    :param handler: 该语言的写头策略
    :return: 删掉旧头部后的正文起点行号
    """
    j = start
    while j < len(lines) and not lines[j].strip():
        j += 1
    k = handler.comment_block_end(lines, j)
    block = lines[j:k]
    if any(_NOTICE_RE.search(ln) for ln in block):
        m = k
        while m < len(lines) and not lines[m].strip():
            m += 1
        return m
    return start


def header_action(text: str, handler: LanguageHandler) -> str:
    """判定写头动作: 'add' = 文件原本无旧版权头部 (纯新增) / 'update' = 替换旧头部.

    判定式与 transform()/process_file() 落盘一致: strip_old_header 是否把头部
    起始行前移 (命中并删除了旧版权/许可证头部块)。cli 的 dry-run 预览同样
    调用本函数, 保证预览提示与真实写盘的动作描述一致。

    :param text: 文件全文
    :param handler: 该语言的写头策略
    :return: `add` 或 `update`
    """
    lines = text.splitlines()
    if not lines:
        return "add"
    _, start = handler.split_prefix(lines)
    body_start = strip_old_header(lines, start, handler)
    return "update" if body_start != start else "add"


def transform(text: str, handler: LanguageHandler, year: int) -> Tuple[str, str] | None:
    """按语言处理策略返回 (注入头部后的完整文本, 写头动作), 动作 ∈ {'add', 'update'}:

    - 'add': 文件原本无旧版权/许可证头部, 本次为纯新增; 空文件同样按纯新增处理,
      只写头部并以自身行结束符收尾;
    - 'update': 文件原有旧头部 (持有人/SPDX/年份与目标不一致), 本次为整体替换。
    文本无需改动 (已含目标头部 / 变换结果与原文相同) 时返回 None。

    :param text: 文件全文
    :param handler: 该语言的写头策略
    :param year: 版权年份
    :return: `(新全文, 动作)`; 无需改动时为 `None`
    """
    if handler.has_target_header(text, year):
        return None
    eol, ends_with_newline = detect_eol(text)
    lines = text.splitlines()
    if not lines:
        # 空文件同样要带头: 否则写模式当「已含目标头部」跳过、检查模式却报缺失, 永远补不上
        return eol.join(handler.header_lines([], year)) + eol, "add"
    action = header_action(text, handler)

    prefix: List[str] = []
    start = 0
    prefix, start = handler.split_prefix(lines)

    body_start = strip_old_header(lines, start, handler)
    body = lines[body_start:]
    while body and not body[0].strip():
        body.pop(0)

    header = handler.header_lines(lines, year)
    new_lines = prefix + header
    if body:
        new_lines.append("")
        new_lines.extend(body)

    new_text = eol.join(new_lines)
    if ends_with_newline:
        new_text += eol
    if new_text != text:
        return new_text, action
    return None


def process_file(path: Path, handler: LanguageHandler, year: int) -> FileResult:
    """处理一个文件: 写头或替换旧头部并落盘(BOM 原样保留)

    :param path: 目标文件
    :param handler: 该语言的写头策略
    :param year: 版权年份
    :return: 该文件的处理结果
    """
    raw = path.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")  # UTF-8 BOM: 处理时剥离, 写回时原样保留
    if bom:
        raw = raw[3:]
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return FileResult(path, "error", "非 UTF-8 文本, 跳过")
    result = transform(text, handler, year)
    if result is None:
        return FileResult(path, "skip", "已含目标头部")
    new_text, action = result
    out = new_text.encode("utf-8")
    if bom:
        out = b"\xef\xbb\xbf" + out
    path.write_bytes(out)
    detail = "添加头部" if action == "add" else "替换旧头部"
    return FileResult(path, action, detail)
