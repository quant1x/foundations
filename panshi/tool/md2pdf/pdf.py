# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""md2pdf 打印 —— 用 **Playwright 无头 Chromium** 把 HTML 打成 PDF.

本模块只管打印, 不解析 Markdown: 输入是 :mod:`panshi.tool.md2pdf.render` 产出的整页
HTML. 依赖可选包 `playwright` 与本机 Chromium（`playwright install chromium`）, 缺包
时报错并给出安装命令.

中间 HTML 落在**源文件所在目录**（`.<目标名>.md2pdf.html`, 打印后删除）: Chromium 只
允许 `file://` 文档加载 `file://` 子资源, 与源文件同目录才能按相对路径取到正文里的图片,
又不必把 HTML 写到别处再改图片路径.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

MARGIN_PRESETS: dict[str, str] = {
    "compact": "12mm 10mm",  # 上/下 12mm, 左/右 10mm, 表格优先
    "report": "25mm",  # 四边 25mm 对称
    "gb": "37mm 26mm 35mm 28mm",  # GB/T 9704-2012 公文版式
}

FOOTER = """
<div style="width:100%; font-size:9px; color:#64748b; text-align:center;">
  <span class="pageNumber"></span> / <span class="totalPages"></span>
</div>
"""


def parse_margin(value: str) -> dict[str, str]:
    """**解析页边距**: CSS 简写（1 / 2 / 4 段）拆成四边值.

    :param value: CSS 简写, 如 `"25mm"`、`"12mm 10mm"`、`"37mm 26mm 35mm 28mm"`
    :return: `{top, right, bottom, left}`
    :raises ValueError: 段数不是 1 / 2 / 4
    """
    parts = value.split()
    if len(parts) == 1:
        top = right = bottom = left = parts[0]
    elif len(parts) == 2:
        top = bottom = parts[0]
        right = left = parts[1]
    elif len(parts) == 4:
        top, right, bottom, left = parts
    else:
        raise ValueError("--margin 需要 1 / 2 / 4 个值, 例如 '14mm 12mm'")
    return {"top": top, "right": right, "bottom": bottom, "left": left}


def _require_playwright() -> Any:
    """**取 sync_playwright**: 缺包时报出安装命令后中断.

    :return: `playwright.sync_api.sync_playwright`
    :raises RuntimeError: 未安装 `playwright`
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            '缺少 playwright, 无法打印 PDF: 先执行 pip install "panshi[pdf]" 并执行 playwright install chromium'
        ) from exc
    return sync_playwright


def _launch(pw: Any) -> Any:
    """**启浏览器**: 把 Playwright 的缺浏览器报错转成本工具的安装命令.

    :param pw: `sync_playwright()` 返回的 Playwright 对象
    :return: 已启动的无头 Chromium
    :raises RuntimeError: 本机没有 Playwright 下载的 Chromium（首次使用未 install）
    """
    from playwright.sync_api import Error

    try:
        return pw.chromium.launch()
    except Error as exc:
        raise RuntimeError("无法启动无头 Chromium: 先执行 playwright install chromium") from exc


def render_pdf(
    html: str,
    dst: Path,
    *,
    page_dir: Path,
    page_size: str = "A4",
    landscape: bool = False,
    margin: dict[str, str] | None = None,
    page_numbers: bool = True,
) -> None:
    """**打印 PDF**: 把整页 HTML 交给无头 Chromium 按纸张与页边距输出.

    :param html: 完整 HTML 文档
    :param dst: 目标 PDF 路径, 父目录不存在时先建好
    :param page_dir: 中间 HTML 的落盘目录, 传源文件所在目录（见模块文档）
    :param page_size: 纸张, 如 `A4` / `A3` / `Letter` / `Legal`
    :param landscape: 是否横向
    :param margin: 四边页边距, 缺省由 Chromium 决定
    :param page_numbers: 是否在页脚打印 `当前页 / 总页数`
    :raises RuntimeError: 未安装 `playwright`, 或本机没有它要用的 Chromium
    """
    sync_playwright = _require_playwright()
    dst.parent.mkdir(parents=True, exist_ok=True)
    html_path = (page_dir / f".{dst.stem}.md2pdf.html").resolve()
    html_path.write_text(html, encoding="utf-8", newline="\n")
    try:
        with sync_playwright() as pw:
            browser = _launch(pw)
            page = browser.new_page(viewport={"width": 1600, "height": 900})
            page.goto(html_path.as_uri(), wait_until="networkidle")
            page.wait_for_timeout(500)
            options: dict[str, Any] = {
                "path": str(dst),
                "format": page_size,
                "landscape": landscape,
                "print_background": True,
                "display_header_footer": page_numbers,
                "header_template": "<div></div>",
                "footer_template": FOOTER,
                "scale": 1.0,
            }
            if margin is not None:
                options["margin"] = margin
            page.pdf(**options)
            browser.close()
    finally:
        html_path.unlink(missing_ok=True)
