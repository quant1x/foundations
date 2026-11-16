# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""扫描会计准则委员会栏目, 列出可能影响建模的新文件, 只提示不自动入库。

用法:
    python scripts/casc_watch.py            # 打印候选
    python scripts/casc_watch.py --write    # 另存 temp/casc_watch.md

候选规则: 标题命中关键词(会计科目/应用指南/列报/征求意见/解释/修订/衔接/小企业/
个体工商户/金融企业/财务报表格式), 且链接为文章页。工作通知栏目里征求意见稿与实施
文件混排, 两处都要看。人工确认后, 再把原文归档到 docs/finance/cas/ 并更新契约。
"""

from __future__ import annotations

import argparse
import re
import urllib.request
from pathlib import Path

UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)',
      'Referer': 'https://www.casc.org.cn/'}

CATS = {
    '企业会计准则': 'https://www.casc.org.cn/qykjzz/',
    '企业会计准则解读': 'https://www.casc.org.cn/qykjzzjd/',
    '其他规定': 'https://www.casc.org.cn/qtgd/',
    '工作通知': 'https://www.casc.org.cn/gztz/',
}
KEYWORDS = ('会计科目', '应用指南', '列报', '征求意见', '解释', '修订', '衔接',
            '小企业', '个体工商户', '金融企业', '财务报表格式')
LINK = re.compile(r'<a\s+href="(//www\.casc\.org\.cn/\d{4}/\d{4}/\d+\.shtml)"[^>]*>(.*?)</a>', re.DOTALL)
TAG = re.compile(r'<[^>]+>')


def fetch(url: str) -> str:
    """取回页面 HTML 文本。

    :param url: 栏目地址
    :return: 页面文本, 解码失败按替换字符处理
    """
    req = urllib.request.Request(url, headers=UA)
    return urllib.request.urlopen(req, timeout=30).read().decode('utf-8', 'replace')


def scan() -> list[tuple[str, str, str, str]]:
    """按栏目巡检列表页, 挑出标题命中关键词的条目。

    :return: [(栏目, 标题, URL, 栏目根地址)]; 取不到的栏目跳过
    """
    rows, seen = [], set()
    for name, base in CATS.items():
        try:
            html = fetch(base)
        except Exception as e:                     # 网络问题不阻断其他栏目
            print('WARN %s: %s' % (name, e))
            continue
        for m in LINK.finditer(html):
            title = TAG.sub('', m.group(2)).strip()
            url = 'https:' + m.group(1)
            if not title or url in seen:
                continue
            if any(k in title for k in KEYWORDS):
                seen.add(url)
                rows.append((name, title, url, base))
    return rows


def main(argv=None) -> int:
    """巡检并打印待复核表格, 可按需落盘。

    :param argv: 命令行参数; 不给则取 sys.argv
    :return: 退出码, 正常为 0
    """
    parser = argparse.ArgumentParser(description='会计准则新文件巡检')
    parser.add_argument('--write', action='store_true', help='另存 temp/casc_watch.md')
    args = parser.parse_args(argv)

    rows = scan()
    lines = ['| 栏目 | 标题 | 链接 | 状态 |', '| --- | --- | --- | --- |']
    for cat, title, url, _ in rows:
        lines.append('| %s | %s | %s | 待人工复核 |' % (cat, title, url))
    text = '\n'.join(lines)
    print(text)
    if args.write:
        out = Path('temp/casc_watch.md')
        out.write_text(text + '\n', encoding='utf-8')
        print('\n已写入 %s' % out)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
