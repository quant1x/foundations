# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""md2pdf 渲染 —— Markdown 转成带打印样式与列宽的 **HTML**.

本模块只做文本转换, 不启动浏览器: 产物交给 :mod:`panshi.tool.md2pdf.pdf` 打印, 因此
HTML 结构可以在不装 Chromium 的机器上单独校验.

依赖 `python-markdown` 的 `tables` / `fenced_code` / `sane_lists` / `toc` 扩展. 缺包时
报错并给出安装命令, 不退回纯文本输出 —— 一份丢掉了表格与代码块的 PDF 比报错更难发现.

两处必须保持的口径:

- **列表缩进**: 本仓 Markdown 用 2 空格缩进, python-markdown 只认 4 空格才算嵌套,
  转换前翻倍, 围栏代码块内的行不动;
- **表格列宽**: 一律按"表头长度 + 内容采样"自动分配, 避免短列被压成一字宽; 调用方
  可用 `weights` 按表头名覆盖个别列.
"""

from __future__ import annotations

import html as html_lib
import re
from typing import Any, Mapping, Sequence

DEFAULT_FONT = "'Microsoft YaHei', 'PingFang SC', sans-serif"

CSS = """
* { box-sizing: border-box; }
body {
  font-family: __FONT__;
  font-size: __FONT_SIZE__; color: #1e293b; line-height: 1.7;
  margin: 0; padding: 0;
}
h1 {
  font-size: 22px; color: #1a56db; margin: 6px 0 18px;
  padding-bottom: 10px; border-bottom: 3px solid #1a56db;
}
h2 {
  font-size: 16px; color: #1a56db; margin: 26px 0 10px;
  padding-bottom: 6px; border-bottom: 2px solid #e8edf5;
  page-break-after: avoid;
}
h3 { font-size: 14px; color: #1e293b; margin: 18px 0 8px; page-break-after: avoid; }
h4 { font-size: 13px; color: #1e293b; margin: 14px 0 6px; page-break-after: avoid; }
p { margin: 6px 0; }
ul, ol { margin: 6px 0; padding-left: 26px; }
li { margin: 3px 0; }
table {
  border-collapse: collapse; width: 100%; margin: 10px 0;
  font-size: 12px; page-break-inside: auto; table-layout: fixed;
}
th {
  background: #1a56db; color: #fff; font-weight: 700;
  border: 1px solid #cbd5e1; padding: 6px 9px; text-align: left;
}
td { border: 1px solid #cbd5e1; padding: 5px 9px; vertical-align: top; }
th, td { overflow-wrap: anywhere; word-break: break-word; }
tbody tr:nth-child(even) { background: #f8fafc; }
tr { page-break-inside: avoid; }
blockquote {
  margin: 8px 0; padding: 8px 14px; background: #f0f4fa;
  border-left: 4px solid #1a56db; color: #475569; border-radius: 0 6px 6px 0;
}
blockquote p { margin: 4px 0; }
code {
  font-family: Consolas, 'Courier New', monospace; font-size: 12px;
  background: #eef2f7; padding: 1px 5px; border-radius: 3px; color: #b91c1c;
}
pre {
  background: #1e293b; color: #e2e8f0; padding: 12px 16px; border-radius: 8px;
  overflow-x: auto; font-size: 12px; line-height: 1.5;
}
pre code { background: transparent; color: inherit; padding: 0; }
del { color: #94a3b8; }
hr { border: none; border-top: 1px dashed #94a3b8; margin: 18px 0; }
strong { color: #0f172a; }
a { color: #1a56db; text-decoration: none; }
img { max-width: 100%; }
.toc {
  margin: 10px 0 24px; padding: 10px 14px; background: #f8fafc;
  border: 1px solid #e2e8f0; border-radius: 6px;
  font-size: 12px; line-height: 1.35; page-break-after: always;
}
.toc h2 { margin: 0 0 8px; border-bottom: none; font-size: 15px; }
.toc ul { list-style: none; margin: 0; padding-left: 0; }
.toc li { margin: 1px 0; }
.toc ul ul { padding-left: 16px; }
.toc a { color: #1e293b; }
"""

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_STRIKE_RE = re.compile(r"~~([^~\n]+?)~~")
_FENCE_RE = re.compile(r"^\s*(```|~~~)")
# 引用前缀取原子组: 否则 `> - a` 里的那个空格会被当成列表缩进一起翻倍
_LIST_RE = re.compile(r"^((?>(?:>\s?)*))( +)([-*+]|\d+\.)\s")
_TABLE_RE = re.compile(r"<table>.*?</table>", re.DOTALL)
_ROW_RE = re.compile(r"<tr>(.*?)</tr>", re.DOTALL)
_TH_RE = re.compile(r"<th[^>]*>(.*?)</th>", re.DOTALL)
_TD_RE = re.compile(r"<td[^>]*>(.*?)</td>", re.DOTALL)


def _require_markdown() -> Any:
    """**取 markdown 模块**: 缺包时报出安装命令后中断.

    :return: 已导入的 `markdown` 模块
    :raises RuntimeError: 未安装 `markdown`
    """
    try:
        import markdown
    except ImportError as exc:
        raise RuntimeError('缺少 markdown, 无法渲染 HTML: 先执行 pip install "panshi[pdf]"') from exc
    return markdown


def strip_tags(value: str) -> str:
    """**去标签**: 去掉 HTML 标签并反转义实体, 用于量列宽前的纯文本化.

    :param value: 可能含标签与实体的片段
    :return: 去标签、反转义并去掉首尾空白的文本
    """
    return html_lib.unescape(_HTML_TAG_RE.sub("", value)).strip()


def auto_weight(header: str, samples: Sequence[str]) -> float:
    """**估列宽**: 表头长度保底, 内容采样决定宽列.

    :param header: 表头纯文本
    :param samples: 该列若干单元格的纯文本, 只取前 8 个参与估算
    :return: 相对权重, 下限 4.0
    """
    sample = max((len(s) for s in samples[:8]), default=0)
    return max(4.0, min(len(header) * 1.4, 14.0) + min(sample, 60) * 0.55)


def mark_tables(html: str, weights: Mapping[str, float]) -> str:
    """**标列宽**: 给每张表插入 `<colgroup>`, 避免短列被压成一字宽.

    :param html: python-markdown 生成的 HTML
    :param weights: `{表头: 权重}`, 命中的表头用它, 其余按 :func:`auto_weight` 估算
    :return: 表格带列宽的 HTML; 无表头行的表格原样保留
    """

    def repl(match: re.Match[str]) -> str:
        """**改一张表**: 由表头与首列内容算出列宽并插入 colgroup.

        :param match: `<table>...</table>` 的匹配
        :return: 带 colgroup 的表格 HTML
        """
        table = match.group(0)
        rows = _ROW_RE.findall(table)
        heads = _TH_RE.findall(rows[0]) if rows else []
        if not heads:
            return table
        texts = [strip_tags(h) for h in heads]
        samples: list[list[str]] = [[] for _ in texts]
        for row in rows[1:]:
            for i, cell in enumerate(_TD_RE.findall(row)[: len(samples)]):
                samples[i].append(strip_tags(cell))
        cols = [float(weights.get(header, auto_weight(header, samples[i]))) for i, header in enumerate(texts)]
        # 防止某一列被权重挤到不可读: 不低于平均权重的 35%
        avg = sum(cols) / len(cols)
        cols = [max(w, avg * 0.35) for w in cols]
        total = sum(cols) or 1.0
        colgroup = "".join(f'<col style="width:{w * 100 / total:.1f}%">' for w in cols)
        return table.replace("<table>", f"<table><colgroup>{colgroup}</colgroup>", 1)

    return _TABLE_RE.sub(repl, html)


def normalize_list_indent(md_text: str) -> str:
    """**规整列表缩进**: 2 空格缩进翻倍成 4 空格, python-markdown 才认嵌套.

    围栏代码块（``` / ~~~）内的行原样保留, 否则代码里的缩进也被改掉.

    :param md_text: Markdown 原文
    :return: 列表缩进翻倍后的 Markdown; 其余行不变
    """
    out: list[str] = []
    fence = False
    for line in md_text.splitlines():
        if _FENCE_RE.match(line):
            fence = not fence
            out.append(line)
            continue
        match = None if fence else _LIST_RE.match(line)
        if match is not None:
            line = match.group(1) + match.group(2) * 2 + line[match.end(2) :]
        out.append(line)
    return "\n".join(out)


def _insert_toc(body: str, toc_html: str) -> str:
    """**插目录**: 目录块放到首个一级标题之后, 没有一级标题时置顶.

    :param body: 已转换的 HTML 正文
    :param toc_html: python-markdown 生成的目录列表
    :return: 插入目录后的正文
    """
    block = f'<div class="toc"><h2>目录</h2>{toc_html}</div>'
    pos = body.find("</h1>")
    if pos == -1:
        return block + body
    return body[: pos + 5] + block + body[pos + 5 :]


def build_html(
    md_text: str,
    *,
    weights: Mapping[str, float],
    toc: bool = False,
    toc_depth: int = 3,
    font: str = DEFAULT_FONT,
    font_size: str = "13px",
    page_size: str = "A4",
    landscape: bool = False,
) -> str:
    """**生成整页 HTML**: Markdown 转 HTML 并套上打印样式、目录与列宽.

    除标准 Markdown 语法外补两处: `~~删除线~~` 由正则转成 `<del>`（`del_ins` 扩展不在
    python-markdown 的标准扩展里）; 目录放在首个一级标题之后, 便于单独占一页.

    :param md_text: Markdown 原文
    :param weights: `{表头: 权重}`, 空表即全部自动分配
    :param toc: 是否插入目录
    :param toc_depth: 目录包含到第几级标题, 小于 2 时只列一级
    :param font: `font-family` 取值
    :param font_size: 正文字号（CSS 长度）
    :param page_size: 纸张, 如 `A4` / `A3` / `Letter` / `Legal`
    :param landscape: 是否横向
    :return: 完整 HTML 文档
    :raises RuntimeError: 未安装 `markdown`
    """
    markdown = _require_markdown()
    extensions = ["tables", "fenced_code", "sane_lists"]
    configs: dict[str, dict[str, object]] = {}
    if toc:
        extensions.append("toc")
        configs["toc"] = {"toc_depth": f"2-{toc_depth}" if toc_depth >= 2 else "1"}
    md = markdown.Markdown(extensions=extensions, extension_configs=configs)
    body = _STRIKE_RE.sub(r"<del>\1</del>", md.convert(normalize_list_indent(md_text)))
    toc_html = getattr(md, "toc", "") if toc else ""
    if toc_html:
        body = _insert_toc(body, toc_html)
    body = mark_tables(body, weights)
    css = CSS.replace("__FONT__", font).replace("__FONT_SIZE__", font_size)
    page = f"{page_size} landscape" if landscape else page_size
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<style>{css}
@page {{ size: {page}; }}
</style>
</head>
<body>{body}</body>
</html>"""
