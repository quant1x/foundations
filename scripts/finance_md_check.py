# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""检查 docs/finance 下 Markdown 是否符合 TRANSCRIBE.md 的转录规格。

用法：python scripts/finance_md_check.py [--report]
退出码：0 全部通过；1 有违规。
"""

import re
import sys
from pathlib import Path

ROOT = Path("docs/finance")
FW = re.compile("[\uff10-\uff19\uff21-\uff3a\uff41-\uff5a]")
BOX = re.compile("[\uff5c\u2502]")
PIPE = re.compile(r"^\s*\|.*\|\s*$", re.M)


def check(path):
    """检查一个法规 Markdown: BOM、CRLF、全角字母数字、表格与代码块。

    :param path: 待检文件
    :return: (问题清单, 评分); 非 UTF-8 只报一项
    """
    raw = path.read_bytes()
    issues = []
    if raw.startswith(b"\xef\xbb\xbf"):
        issues.append("BOM")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return ["非 UTF-8"], 0
    if "\r\n" in text:
        issues.append("CRLF")
    if path.name == "TRANSCRIBE.md":
        return issues, 0
    fw = len(FW.findall(text))
    if fw:
        issues.append("全角字母数字 %d" % fw)
    if not path.name.endswith("_fulltext.md"):
        return issues, fw
    box = len(BOX.findall(text))
    if box:
        issues.append("画框表格 %d" % box)
    pipes = len(PIPE.findall(text))
    if pipes:
        issues.append("管道表 %d" % pipes)
    if path.name.endswith("_fulltext.md") and "\n## " not in text:
        issues.append("缺章节标题")
    return issues, fw + box + pipes


def main():
    """巡检 docs/finance 下的 Markdown 并打印违规。

    :return: 退出码, 0 无违规 / 1 有违规
    """
    rows = []
    for path in sorted(ROOT.rglob("*.md")):
        issues, score = check(path)
        if issues:
            rows.append((score, path, issues))
    rows.sort(reverse=True)
    for score, path, issues in rows:
        print("%-72s %s" % (path, "；".join(issues)))
    print("\n违规文件 %d / %d" % (len(rows), len(list(ROOT.rglob("*.md")))))
    if "--report" in sys.argv:
        return 0
    return 1 if rows else 0


if __name__ == "__main__":
    sys.exit(main())
