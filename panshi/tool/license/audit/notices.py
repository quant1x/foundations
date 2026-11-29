# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""THIRD-PARTY-NOTICES.md 机器区段刷新器.

仓库根 THIRD-PARTY-NOTICES.md 是人工维护的合规文档: 头部说明、表外注记、归档目录
与更新流程段均含人工信息, 一律原样保留。
工具只刷新带围栏注释 (``<!--..._START-->`` ~ ``<!--..._END-->``) 的机器区段:

  - ``CPP_COMPONENTS`` / ``GO_COMPONENTS`` / ``PYTHON_COMPONENTS`` /
    ``JAVA_COMPONENTS`` / ``RUST_DIRECT``: 组件表格 (表头原样保留, 数据行按
    本次扫描重建);
  - ``RUST_CLOSURE``: Rust 完整依赖闭包按许可证分组、每组件含 purl 与
    Cargo.lock sha256 的表格 (全量重建, 可对接 SBOM/Dependency-Track)。

刷新时的「人工列继承」规则 (保证不改动既有合规内容):
  - 表格「版权 / 主页」单元格: 按组件名从旧文件继承 (与版本无关, 升级/换版本
    自动延续); 旧值缺失或上次由本工具自动填时就改用扫描值 (go 有版权行与
    pkg.go.dev 主页), 仍无可用值才留空并产生待办, 绝不编造;
  - 闭包分组的「履行注文」(如「按 MIT 履行」, 或含 copyleft 选项时的
    「选择 X：不触发 copyleft 条件」): 按许可证表达式原文从旧文件继承;
    新出现的组按表达式自动生成 (AND 同时履行、宽松 OR 按优先表选一项、
    单一许可直接写明), 只有 copyleft 选项的 OR 组才留给人工。

依赖已移除的组件行/组由本模块删除, 新增组件自动入表 — 均属机器可确定更新。
同一库的多个版本在登记阶段已收敛为最高版本 (见 report.Report.add_component), 本模块
只按收到的组件渲染, 因此不会出现同一库的多行版本。

调用: ``refresh(root, report)`` 返回是否发生了刷新; 人工无法自动确定的事项
登记到 ``report.issues`` (由 cli 汇入根 THIRD-PARTY-TODO.md)。

骨架正文不内联在代码里: 同目录 ``notices-template.md`` 是本模块唯一的模板来源
(随包发行, 改骨架即改该文件), 其围栏须与 ``_SECTIONS`` 一一对应。模板里描述
目标项目自身的字段写成占位符 (``{{PROJECT}}`` / ``{{HOLDER}}`` / ``{{SPDX}}``),
生成时按目标仓库根的标准项目配置取值 (见 :mod:`panshi.tool.license.header.project_meta`),
取不到的退化为中性表述 —— 骨架不带生成方的项目信息。
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Tuple

from ..header import project_meta
from .report import Component, DEV, DIRECT, Report

# 机器区段定义: (START 注释行, END 注释行, 区段类型, 渲染用语言/表类型)
# 区段类型 table: 组件表格; closure: Rust 依赖闭包分组表格 (含 purl/sha256)
_SECTIONS = [
    ("<!--CPP_COMPONENTS_START-->", "<!--CPP_COMPONENTS_END-->", "table", "cpp"),
    ("<!--RUST_DIRECT_START-->", "<!--RUST_DIRECT_END-->", "table", "rust-direct"),
    ("<!--GO_COMPONENTS_START-->", "<!--GO_COMPONENTS_END-->", "table", "go"),
    ("<!--PYTHON_COMPONENTS_START-->", "<!--PYTHON_COMPONENTS_END-->", "table", "python"),
    ("<!--JAVA_COMPONENTS_START-->", "<!--JAVA_COMPONENTS_END-->", "table", "java"),
    ("<!--RUST_CLOSURE_START-->", "<!--RUST_CLOSURE_END-->", "closure", "rust"),
]

# 闭包区段使用的语言键 (依赖 closure 全量) 与直接依赖表语言键
_CLOSURE_LANG = "rust"
_DIRECT_TABLE_LANG = {"rust-direct": "rust", "cpp": "cpp", "go": "go",
                      "python": "python", "java": "java"}

# 组件名单元格的 dev 注 (按表格语言; 缺省沿用 rust 惯例)
_DEV_NOTES = {
    "rust-direct": "（dev 依赖，仅测试）",
    "java": "（dev 依赖：仅测试/基准使用，不随 jar 分发）",
}
_DEV_NOTE_DEFAULT = "（dev 依赖，仅测试）"

# 声明文件固定落在仓库根; 缺失时按 notices-template.md 生成骨架, 围栏与 _SECTIONS 一一对应
NOTICES_FILENAME = "THIRD-PARTY-NOTICES.md"

# 骨架头部占位符对应的配置位置: 取不到时按缺失项给出去哪里补
_META_FIELDS = {
    "PROJECT": "pyproject.toml [project].name / Cargo.toml [package].name / pom.xml <artifactId>",
    "HOLDER": "pyproject.toml [project].authors / Cargo.toml [package].authors / pom.xml <developers>",
    "SPDX": "pyproject.toml [project].license / Cargo.toml [package].license / pom.xml <licenses>",
}

# 声明文件骨架: 与代码同目录的独立 md, 随包发行 (package-data 见 pyproject), 便于直接编辑
_TEMPLATE_FILE = Path(__file__).with_name("notices-template.md")


# ---------------------------------------------------------------- md 基础解析

def _split_cells(line: str) -> List[str]:
    """拆分 markdown 表格行 (去掉首尾 | 后按 | 切分, 单元格去空白)。

    :param line: 一行的原文
    :return: 单元格文本列表
    """
    body = line.strip()
    body = body.removeprefix("|")
    body = body.removesuffix("|")
    return [c.strip() for c in body.split("|")]


def _is_sep_row(line: str) -> bool:
    """是否为表格分隔行 (| --- | :---: | 等)。

    :param line: 一行的原文
    :return: 是分隔行则为真
    """
    cells = [c for c in _split_cells(line) if c]
    return bool(cells) and all(set(c) <= set("-: ") for c in cells)


def _strip_dev_note(name_cell: str) -> str:
    """组件名单元格去除行尾注 (如 ``criterion（dev 依赖，仅测试）``)。

    :param name_cell: 组件名单元格
    :return: 去掉注释后的组件名
    """
    return name_cell.split("（", 1)[0].strip()


def _parse_table_rows(seg_lines: List[str]) -> Tuple[List[str], List[Tuple[str, List[str]]]]:
    """解析表格区段内容: 返回 (表头+分隔行, [(组件名, 单元格列表)] 保序)。

    仅处理 markdown 表格行; 组件名取首列并剥除 dev 注; 数据行保序。

    :param seg_lines: 区段内的行
    :return: `(表头两行, 组件行列表)`
    """
    rows = [ln for ln in seg_lines if ln.lstrip().startswith("|")]
    if len(rows) < 2:
        return list(seg_lines), []
    header = rows[:2]  # 表头 + 分隔行
    items: List[Tuple[str, List[str]]] = []
    for ln in rows[2:]:
        cells = _split_cells(ln)
        if not cells or not cells[0]:
            continue
        items.append((_strip_dev_note(cells[0]), cells))
    return header, items


def _parse_closure(seg_lines: List[str]):
    """解析闭包区段内容: 返回 [{'expr','note','items':[(name,ver)]}] 保序。

    兼容两种组件条目形态:
      - 表格行 ``| name | version | purl | sha256 |`` (现行渲染);
      - 旧式列表行 ``- name version`` (历史版本, 兼容解析以保序继承)。

    :param seg_lines: 区段内的行
    :return: 分组列表(表达式 / 注文 / 组件条目)
    """
    groups: List[dict] = []
    cur: dict | None = None
    for ln in seg_lines:
        s = ln.strip()
        if s.startswith("### "):
            title = s[4:].strip()
        elif s.startswith("**") and s.endswith("**"):
            title = s[2:-2]  # 兼容旧文件里加粗的组标题
        else:
            title = ""
        if title:
            expr, _, note = title.partition("（")
            cur = {"expr": expr.strip(), "note": note[:-1] if note else "", "items": []}
            groups.append(cur)
            continue
        if cur is None:
            continue
        elif s.startswith("- "):
            parts = s[2:].strip().split(None, 1)
            if parts:
                cur["items"].append((parts[0], parts[1] if len(parts) > 1 else ""))
        elif s.startswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            # 跳过表头行 (首列为「组件」) 与分隔行 (首列为 ---)
            if (
                len(cells) >= 2
                and cells[0]
                and cells[0] != "组件"
                and not set(cells[0]) <= set("-")
                and cells[1]
            ):
                cur["items"].append((cells[0], cells[1]))
    return groups


# ---------------------------------------------------------------- 区段渲染

def _dev_suffix(kind: str, comp: Component) -> str:
    """组件名的 dev 注后缀; 非 dev 依赖为空串

    :param kind: 表格类型键
    :param comp: 组件记录
    :return: 括号注(含前导空格)或空串
    """
    if comp.role != DEV:
        return ""
    return _DEV_NOTES.get(kind, _DEV_NOTE_DEFAULT)


def _auto_attribution(comp: Component) -> str:
    """扫描结果里的版权/主页自动值: `（版权行）· <主页>`, 都缺时为空串

    :param comp: 组件记录
    :return: 表格「版权 / 主页」列文本
    """
    parts = []
    if comp.copyright:
        text = comp.copyright.replace("|", "\\|")
        parts.append(f"（{text}）")
    if comp.homepage:
        parts.append(f"<{comp.homepage}>")
    return " · ".join(parts)


# 本工具此前自动填过的单元格: 允许用本次扫描结果覆盖 (人工条目不会长这样)
_AUTO_CELL = re.compile(r"^(?:（[^）]*） · )?<https?://[^>]+>$")


def _render_table_section(
    kind: str, comps: List[Component], seg_lines: List[str], report: Report
) -> List[str]:
    """重建组件表格数据行 (表头原样保留).

    :param kind: 表格类型键(如 `cpp` / `rust-direct`)
    :param comps: 本次扫描的组件
    :param seg_lines: 区段内的现有行
    :param report: 待办的收集器
    :return: 新的区段行
    """
    header, old_items = _parse_table_rows(seg_lines)
    if len(header) < 2:
        return list(seg_lines)  # 表格结构异常: 不动, 交人工
    ncols = len(_split_cells(header[0]))
    copy_idx = 3 if ncols >= 4 else None  # 版权/主页列 (第 4 列)

    lang = _DIRECT_TABLE_LANG[kind]
    # 只取本次扫描应入表的组件 (rust 直接依赖表 / java: direct/dev; cpp/go: 全部)
    if kind in ("rust-direct", "java"):
        comps = [c for c in comps if c.role in (DIRECT, DEV)]
    comp_map: Dict[str, Component] = {}
    for c in comps:
        comp_map.setdefault(c.name, c)

    seen: set = set()
    out_lines: List[str] = []
    issues: List[str] = []

    def emit_row(comp: Component, old_cells: List[str] | None) -> None:
        # 版本与许可证取本次扫描; 许可证元数据缺失时继承旧行既有值
        """渲染并追加一行组件数据; 许可证列无法确定时不入表, 只登记待办

        :param comp: 组件记录
        :param old_cells: 旧行的单元格; 新增组件为 `None`
        """
        lic = comp.license
        old_lic = old_cells[2] if old_cells is not None and len(old_cells) > 2 else ""
        if not lic:
            if old_lic:
                lic = old_lic  # 元数据缺失但旧声明存在: 维持既有值
            else:
                issues.append(
                    f"{lang} 组件 {comp.name} {comp.version}：许可证类型未能自动确定"
                    f"且旧声明缺失，请人工确认后在归档文本基础上补录许可证列"
                )
                return  # 不确定: 不入表 (待办中显式列出)
        cells = [
            comp.name + _dev_suffix(kind, comp),
            comp.version,
            lic,
        ]
        if copy_idx is not None:
            copyright_cell = ""
            if old_cells is not None and len(old_cells) > copy_idx:
                copyright_cell = old_cells[copy_idx]
            if not copyright_cell:
                copyright_cell = _auto_attribution(comp)
            elif _AUTO_CELL.match(copyright_cell):
                # 旧值是上次自动填的: 按本次扫描刷新 (算法改进后能纠正)
                copyright_cell = _auto_attribution(comp) or copyright_cell
            if not copyright_cell:
                issues.append(
                    f"{lang} 组件 {comp.name} {comp.version}：版权/主页信息无法自动确定，"
                    f"请在 THIRD-PARTY-NOTICES.md 表格该行「版权 / 主页」列补录后重跑"
                )
            cells.append(copyright_cell)
        out_lines.append("| " + " | ".join(cells) + " |")

    # 1) 旧行保序: 组件仍存在则按新扫描刷新; 已移除依赖的行自然删除
    for name, old_cells in old_items:
        comp = comp_map.get(name)
        if comp is None:
            continue
        seen.add(name)
        emit_row(comp, old_cells)
    # 2) 本次扫描新增组件: 追加到表尾
    for name in sorted(n for n in comp_map if n not in seen):
        emit_row(comp_map[name], None)

    for issue in issues:
        report.add_issue(issue)
    return list(header) + out_lines


def _purl_cargo(name: str, version: str) -> str:
    """cargo crate 的 package-url: pkg:cargo/<name>@<version>。

    :param name: crate 名
    :param version: 版本
    :return: purl 文本
    """
    return f"pkg:cargo/{name}@{version}"


# OR 组里按此顺序优先选择宽松许可; copyleft 选项从不自动选择
_PERMISSIVE_PREFERENCE = (
    "MIT", "MIT-0", "BSD-2-Clause", "BSD-3-Clause", "ISC",
    "Apache-2.0", "0BSD", "Unlicense", "CC0-1.0", "Zlib",
    "BSL-1.0", "Unicode-3.0",
)


def _fulfillment_note(expr: str) -> str:
    """按许可表达式自动生成履行注文

    - 含 ``AND``: 各许可同时适用，同时履行;
    - ``OR`` (含 ``A/B`` 写法): 按 :data:`_PERMISSIVE_PREFERENCE` 选宽松许可;
      只有 copyleft 选项时返回空串, 分发方式需人工判断;
    - 单一许可: 单一许可，按 X 履行。

    :param expr: 许可证表达式原文
    :return: 履行注文; 需要人工判断时为空串
    """
    text = (expr or "").strip()
    if not text:
        return ""
    if " AND " in text:
        return "各许可同时适用，同时履行"
    options = text.split(" OR ") if " OR " in text else text.split("/")
    options = [o.strip() for o in options if o.strip()]
    if len(options) <= 1:
        return f"单一许可，按 {text} 履行"
    bases = [o.split(" WITH ", 1)[0].strip("() ").strip() for o in options]
    for pref in _PERMISSIVE_PREFERENCE:
        if pref in bases:
            return f"按 {pref} 履行"
    return ""


def _render_closure_section(comps: List[Component], seg_lines: List[str], report: Report) -> List[str]:
    """全量重建 Rust 依赖闭包分组 (组标题履行注按表达式继承旧文).

    组件以表格行输出: ``| name | version | purl | sha256 |``, 其中 sha256
    取自 Cargo.lock checksum (crates.io 发布哈希), 保证与 SBOM/Dependency-Track
    可逐条溯源匹配。

    :param comps: 本次扫描的 Rust 闭包组件
    :param seg_lines: 区段内的现有行
    :param report: 待办的收集器
    :return: 新的区段行
    """
    old_groups = _parse_closure(seg_lines)
    old_note: Dict[str, str] = {}
    old_item_order: Dict[str, List[Tuple[str, str]]] = {}
    for g in old_groups:
        old_note[g["expr"]] = g["note"]
        old_item_order[g["expr"]] = g["items"]

    # 与 rust.py 一致的分组 (按许可证表达式原文分组, 组内按 name/version 排序)
    groups: Dict[str, List[Component]] = {}
    for c in comps:
        key = c.license or "见该组件许可文件"
        groups.setdefault(key, []).append(c)
    for key in groups:
        groups[key].sort(key=lambda c: (c.name.lower(), c.version))

    order = [e for e in old_note if e in groups] + sorted(
        (e for e in groups if e not in old_note), key=lambda s: s.lower()
    )

    out_lines: List[str] = []
    for idx, expr in enumerate(order):
        pkgs = groups[expr]
        note = old_note.get(expr) or _fulfillment_note(expr)
        # 空注文与缺注文同等对待: 组标题已存在但注文未填时仍要报待办,
        # 否则首次生成后待办消失, 空注文会一直留在文件里。
        if not note:
            report.add_issue(
                f"rust 新增许可证表达式「{expr}」：请在 THIRD-PARTY-NOTICES.md 闭包区段"
                f"补充该组的履行注文（如「按 MIT 履行」，或含 copyleft 选项时注明"
                f"「选择 X（当前分发方式不触发 copyleft 条件）」）后重跑"
            )
        title = f"### {expr}（{note}）" if note else f"### {expr}"
        out_lines.append(title)
        out_lines.append("")
        # 表格头: 供 Dependency-Track / 审计按 purl+sha256 精确匹配
        out_lines.append("| 组件 | 版本 | purl | sha256 |")
        out_lines.append("| --- | --- | --- | --- |")
        # 行序: 旧行继承 (已移除的依赖自然消失) + 新 crate 追加
        old_items = old_item_order.get(expr, [])
        old_present = {(n, v): True for n, v in old_items}
        seen = set()
        for n, v in old_items:
            for c in pkgs:
                if c.name == n and c.version == v:
                    seen.add((n, v))
                    out_lines.append(
                        f"| {c.name} | {c.version} | {_purl_cargo(c.name, c.version)}"
                        f" | {c.checksum or ''} |"
                    )
                    break
        for c in pkgs:
            if (c.name, c.version) not in old_present or (c.name, c.version) not in seen:
                if not c.checksum:
                    report.add_issue(
                        f"rust 组件 {c.name} {c.version}：Cargo.lock 未记录 checksum，"
                        f"闭包表格 sha256 列为空，无法与 SBOM 精确匹配，请人工核实"
                    )
                out_lines.append(
                    f"| {c.name} | {c.version} | {_purl_cargo(c.name, c.version)}"
                    f" | {c.checksum or ''} |"
                )
        if idx < len(order) - 1:
            out_lines.append("")
    return out_lines


# ---------------------------------------------------------------- 主入口

def _read_template() -> str:
    """读骨架文本; 文件缺失或读失败返回空串 (write_template 据此放弃生成)。

    :return: 骨架文本; 读不到时为空串
    """
    try:
        return _TEMPLATE_FILE.read_text(encoding="utf-8")
    except OSError:
        return ""


# 骨架占位符的兜底文本: 只有项目名有中性替代, 持有人与许可随整段括注一并省去
_PLACEHOLDER_FALLBACKS = {"PROJECT": "本项目"}

# 括注里同时含持有人与 SPDX 占位符的整段: 两项齐备才渲染, 缺一项则整段连括号去掉
_ATTRIBUTION_RE = re.compile(r"（[^（）]*\{\{HOLDER\}\}[^（）]*\{\{SPDX\}\}[^（）]*）")


def _project_info(root: Path) -> Dict[str, str]:
    """按目标仓库的标准项目配置解析骨架占位符的取值.

    多语言单仓按 ``STANDARD_CONFIGS`` 的顺序逐文件取, 每个键取第一处非空值。

    :param root: 仓库根目录
    :return: 占位符名到取值的映射; 取不到的键不出现
    """
    info: Dict[str, str] = {}
    for fname, parser_name in project_meta.STANDARD_CONFIGS:
        path = root / fname
        if not path.is_file():
            continue
        src = getattr(project_meta, parser_name)(path)
        for key, value in (("PROJECT", src.name), ("HOLDER", src.holder), ("SPDX", src.spdx)):
            if key not in info and value:
                info[key] = value
    return info


def meta_todo(root: Path) -> str | None:
    """骨架头部元数据的缺项提示; 项目名 / 持有人 / 许可齐备时为 None.

    三项都能从目标仓库配置取到时头部即为实际取值, 无需人工补充, 不产生待办。

    :param root: 仓库根目录
    :return: 待办文案; 无缺项时为 `None`
    """
    info = _project_info(root)
    missing = [key for key in _META_FIELDS if key not in info]
    if not missing:
        return None
    where = "; ".join(_META_FIELDS[key] for key in missing)
    return (
        f"仓库根 {NOTICES_FILENAME} 已按模板生成骨架，但头部取不到 {'、'.join(missing)}"
        f"（当前为通用表述）：请在标准项目配置补全后重跑 —— {where}"
    )


def _render_template(text: str, info: Dict[str, str]) -> str:
    """用目标项目的取值替换骨架占位符; 缺项时退化为中性表述.

    未定义的占位符原样保留: 骨架写错占位符名时它留在生成结果里可见, 由用例拦截。

    :param text: 骨架原文
    :param info: 已解析到的占位符取值
    :return: 替换后的骨架正文
    """
    attribution = _ATTRIBUTION_RE.search(text)
    if attribution is not None:
        if "HOLDER" in info and "SPDX" in info:
            replacement = f"（版权持有人 {info['HOLDER']}，许可 {info['SPDX']}）"
        else:
            replacement = ""
        text = text.replace(attribution.group(0), replacement)
    for key, fallback in _PLACEHOLDER_FALLBACKS.items():
        text = text.replace("{{" + key + "}}", info.get(key, fallback))
    return text


def write_template(root: Path) -> Path | None:
    """声明文件缺失时按模板生成骨架; 返回写入路径, 已存在或写入失败返回 None.

    骨架中的项目名 / 版权持有人 / 许可占位符按 ``root`` 下的标准项目配置填充。

    :param root: 仓库根目录
    :return: 写入的声明文件路径; 未生成时为 `None`
    """
    md = root / NOTICES_FILENAME
    if md.is_file():
        return None
    template = _read_template()
    if not template:
        return None
    try:
        md.write_text(_render_template(template, _project_info(root)), encoding="utf-8", newline="\n")
    except OSError:
        return None
    return md


def component_names(root: Path, lang: str) -> set:
    """读现有声明文件机器区段里的组件名 (本工具的清理范围)

    只统计围栏内的组件表格与闭包行; 人工维护的表格、vendored 组件不在其中,
    归档清理据此区分「本工具声明过、现已移除」与「从未声明的归档」。

    :param root: 仓库根目录
    :param lang: 语言键
    :return: 组件名集合; 文件缺失或该语言没有机器区段时为空集
    """
    md = root / NOTICES_FILENAME
    if not md.is_file():
        return set()
    lines = md.read_text(encoding="utf-8", errors="replace").splitlines()
    names: set = set()
    for start_mark, end_mark, stype, table_lang in _SECTIONS:
        section_lang = _CLOSURE_LANG if stype == "closure" else _DIRECT_TABLE_LANG[table_lang]
        if section_lang != lang:
            continue
        s, e = _find_section(lines, start_mark, end_mark)
        if s is None or e is None:
            continue
        seg = lines[s + 1 : e]
        if stype == "closure":
            for group in _parse_closure(seg):
                names.update(n for n, _ in group["items"])
        else:
            _header, items = _parse_table_rows(seg)
            names.update(_strip_dev_note(n) for n, _ in items)
    return names


def refresh(root: Path, report: Report) -> bool:
    """刷新 md 机器区段; 返回是否发生写回. 区段对应语言本次失败则保持原样。

    :param root: 仓库根目录
    :param report: 组件记录与待办的收集器
    :return: 发生了写回为真
    """
    md = root / NOTICES_FILENAME
    if not md.is_file():
        if write_template(root) is None:
            report.add_issue(
                f"仓库根 {NOTICES_FILENAME} 不存在且无法生成：机器区段无法刷新, 请先建立该声明文件"
            )
            return False
        note = meta_todo(root)
        if note:
            report.add_issue(note)
    lines = md.read_text(encoding="utf-8", errors="replace").splitlines()

    changed = False
    for start_mark, end_mark, stype, table_lang in _SECTIONS:
        # 区段对应的语言本次是否成功: 闭包与直接依赖表随 rust 扫描刷新
        if stype == "closure" or table_lang == "rust-direct":
            if not report.ok.get("rust"):
                continue
        else:
            if not report.ok.get(table_lang):
                continue

        s, e = _find_section(lines, start_mark, end_mark)
        if s is None or e is None:
            continue  # 围栏缺失: 区段为人工维护, 不动
        seg_lines = lines[s + 1 : e]
        if stype == "closure":
            new_seg = _render_closure_section(
                report.components_by(_CLOSURE_LANG), seg_lines, report
            )
        else:
            new_seg = _render_table_section(
                table_lang,
                report.components_by(_DIRECT_TABLE_LANG[table_lang]),
                seg_lines,
                report,
            )
        if new_seg != seg_lines:
            lines[s + 1 : e] = new_seg
            changed = True
            report.rendered_sections.add(table_lang)

    if changed:
        # newline="\n" 固定 LF：默认换行写盘会把 \n 转成 os.linesep，
        # Windows 上产出 CRLF，与仓库「UTF-8 无 BOM、LF」约定冲突。
        md.write_text("\n".join(lines).rstrip("\n") + "\n", encoding="utf-8", newline="\n")
    return changed


def _find_section(lines: List[str], start_mark: str, end_mark: str):
    """定位围栏注释之间的区段

    :param lines: 文件全部行
    :param start_mark: 起始围栏行
    :param end_mark: 结束围栏行
    :return: `(起始行号, 结束行号)`; 任一围栏缺失时对应项为 `None`
    """
    s = e = None
    for i, ln in enumerate(lines):
        if ln.strip() == start_mark:
            s = i
        elif ln.strip() == end_mark:
            e = i
            break
    return s, e


__all__ = ["NOTICES_FILENAME", "meta_todo", "refresh", "write_template"]
