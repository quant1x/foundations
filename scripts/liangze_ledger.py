# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""把「两则两制法规资料清单台账」xlsx 转成可检索的 markdown。

用法:
    python scripts/liangze_ledger.py

台账由人工维护在 xlsx 里(便于增删链接与备注), markdown 只是它的只读镜像:
改内容请改 xlsx, 再重跑本脚本, 不要手改 md。
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BOOK = ROOT / 'docs' / 'finance' / 'liangze_1993' / 'reference_ledger.xlsx'
OUT = BOOK.with_suffix('.md')


def main() -> int:
    """由台账工作簿生成法规资料清单。

    :return: 退出码, 正常为 0
    """
    import openpyxl

    book = openpyxl.load_workbook(BOOK, data_only=True)
    lines = ['# 两则两制法规资料清单台账', '',
             '> 由 `scripts/liangze_ledger.py` 从 `reference_ledger.xlsx` 生成，不要手改。',
             '> 台账口径：两则两制本体 → 现行替代体系 → 上位法。', '']
    for sheet in book.worksheets:
        lines += ['## %s' % sheet.title, '']
        rows = [[('' if cell is None else str(cell).strip()) for cell in row]
                for row in sheet.iter_rows(values_only=True)]
        rows = [row for row in rows if any(row)]
        if not rows:
            continue
        if sheet.title == '使用说明':
            for row in rows:
                lines += [' '.join(cell for cell in row if cell), '']
            continue
        width = len(rows[0])
        lines.append('| ' + ' | '.join(rows[0][:width]) + ' |')
        lines.append('| ' + ' | '.join('---' for _ in range(width)) + ' |')
        for row in rows[1:]:
            cells = (row + [''] * width)[:width]
            lines.append('| ' + ' | '.join(c.replace('|', '\\|') for c in cells) + ' |')
        lines.append('')
    OUT.write_text('\n'.join(lines), encoding='utf-8', newline='\n')
    print('生成', OUT.relative_to(ROOT), '共 %d 行' % len(lines))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
