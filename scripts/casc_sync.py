# -*- coding: utf-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""同步财政部会计准则委员会(casc.org.cn)的准则原文到 docs/finance/cas/。

用法(仓库根执行):

    python scripts/casc_sync.py             # 全量比对, 内容有变化才写盘
    python scripts/casc_sync.py --dry-run   # 只报告差异, 不写文件
    python scripts/casc_sync.py --only standard,interpretation

产出:
    docs/finance/cas/*.md      每个条目一份 markdown(正文 + 附件正文)
    docs/finance/README.md     索引段落按标记位重建

约定:
    - 附件(PDF/DOCX)只下载到 temp/att/ 做文本转换, 二进制不入库;
    - 旧版 .doc 无可用转换工具, 仅登记链接;
    - 内容未变的文件不重写, 便于不定期同步时看清真正的变化。
"""
import argparse
import html as html_mod
import io
import math
import os
import re
import sys
import time
import urllib.request
import zipfile
from html.parser import HTMLParser
from xml.etree import ElementTree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, 'docs/finance/cas')
ATT_DIR = os.path.join(ROOT, 'temp/att')
README = os.path.join(ROOT, 'docs/finance/README.md')

UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                    '(KHTML, like Gecko) Chrome/120.0 Safari/537.36'}
NAV_TITLES = ('关于我们', '组织架构', '领导班子')

CATS = [
    {'kind': 'standard', 'title': '企业会计准则（CAS）', 'base': 'https://www.casc.org.cn/qykjzz',
     'note': '来源：财政部会计准则委员会 <https://www.casc.org.cn/qykjzz/>，按站点列表顺序收录。'},
    {'kind': 'interpretation', 'title': '企业会计准则解释', 'base': 'https://www.casc.org.cn/qykjzzjs',
     'note': '来源：财政部会计准则委员会 <https://www.casc.org.cn/qykjzzjs/>，按站点列表顺序收录。'
             '正文多半是印发通知，准则正文在附件里：能转的（PDF/DOCX）已转成文本附在文末，'
             '旧版 .doc 无可用转换工具，仅登记附件链接。'},
    {'kind': 'misc', 'title': '其他规定', 'base': 'https://www.casc.org.cn/qtgd',
     'note': '来源：财政部会计准则委员会 <https://www.casc.org.cn/qtgd/>，按站点列表顺序收录。'
             '文件名按发布年月日，形如 `cas_misc_YYYYMMDD.md`。'},
]

LINK = re.compile(r'<a\s+href="(//www\.casc\.org\.cn/\d{4}/\d{4}/\d+\.shtml)"[^>]*>(.*?)</a>', re.S)
PAGER = re.compile(r"total:'(\d+)'\s*,\s*pageSize:'(\d+)'")
ATTACH = re.compile(r'href="([^"]+\.(?:doc|docx|pdf|xls|xlsx))"[^>]*>(.*?)</a>', re.I)
NAV = re.compile(r'<div class="nav[^"]*">(.*?)</ul>', re.S)
TAG = re.compile(r'<[^>]+>')
BEGIN = '<!-- casc-index: begin -->'
END = '<!-- casc-index: end -->'


def get(url, binary=False, referer=None):
    """取回页面/附件。附件托管站校验 Referer, 取附件时必须带上条目页地址。"""
    headers = dict(UA)
    if referer:
        headers['Referer'] = referer
    raw = urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60).read()
    return raw if binary else raw.decode('utf-8', 'replace')


class InfoCon(HTMLParser):
    """取条目页 div.infoCon 的内部 HTML。"""

    def __init__(self):
        super().__init__()
        self.depth = 0
        self.buf = []

    def handle_starttag(self, tag, attrs):
        if tag == 'div' and 'infoCon' in dict(attrs).get('class', ''):
            self.depth = 1
            return
        if self.depth:
            if tag == 'div':
                self.depth += 1
            s = '<' + tag
            for k, v in attrs:
                s += ' %s="%s"' % (k, v)
            self.buf.append(s + '>')

    def handle_endtag(self, tag):
        if self.depth:
            if tag == 'div':
                self.depth -= 1
                if self.depth == 0:
                    return
            self.buf.append('</%s>' % tag)

    def handle_data(self, data):
        if self.depth:
            self.buf.append(data)


def to_md(inner):
    """正文 HTML -> markdown: 章/附录提为二级标题, 剥掉百科链接只留文字。"""
    inner = re.sub(r'<br\s*/?>', '\n', inner)
    inner = re.sub(r'</p\s*>', '\n', inner)
    inner = re.sub(r'<strong[^>]*>(.*?)</strong>',
                   lambda m: '**' + TAG.sub('', m.group(1)) + '**', inner, flags=re.S)
    text = html_mod.unescape(TAG.sub('', inner)).replace('\xa0', ' ')
    out = []
    for line in (l.strip() for l in text.split('\n')):
        if not line:
            continue
        if re.match(r'^第[一二三四五六七八九十百]+[章部分]', line) or line.startswith('附录'):
            out.append('## ' + line)
        else:
            out.append(line)
    return '\n\n'.join(out)


def slug(kind, title, url):
    """文件名: 准则按号+年, 解释按号, 其他规定按发布年月日。"""
    if kind == 'standard':
        no = re.search(r'第(\d+)号', title)
        year = re.search(r'（(\d{4})）', title)
        return '%s_%s' % (('cas_%02d' % int(no.group(1))) if no else 'cas_basic',
                          year.group(1) if year else '0000')
    if kind == 'interpretation':
        no = re.search(r'第(\d+)号', title)
        return 'cas_interpretation_%02d' % int(no.group(1)) if no else 'cas_interpretation_00'
    date = re.search(r'/(\d{4})/(\d{4})/', url)
    return 'cas_misc_%s%s' % (date.group(1), date.group(2)) if date else 'cas_misc_0000'


def pdf_text(data):
    from pdfminer.high_level import extract_text
    return extract_text(io.BytesIO(data))


def docx_text(data):
    ns = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
    root = ElementTree.fromstring(zipfile.ZipFile(io.BytesIO(data)).read('word/document.xml'))
    return '\n'.join(''.join(t.text or '' for t in p.iter(ns + 't')).strip()
                     for p in root.iter(ns + 'p'))


def attachment_section(url, name, ext, referer):
    """附件段: 能转文本的转出来, 转不了的登记链接。"""
    lines = ['## 附件', '', '- %s: <%s>' % (name, url), '']
    if ext not in ('pdf', 'docx'):
        lines.append('- 旧版 .doc 二进制格式，当前无可用转换工具，仅登记链接')
        return '\n'.join(lines)
    try:
        data = get(url, binary=True, referer=referer)
    except Exception as e:
        lines.append('- 附件取回失败：%s' % e)
        return '\n'.join(lines)
    os.makedirs(ATT_DIR, exist_ok=True)
    open(os.path.join(ATT_DIR, os.path.basename(url)), 'wb').write(data)
    text = pdf_text(data) if ext == 'pdf' else docx_text(data)
    paras = [l.strip() for l in text.split('\n') if l.strip()]
    if len(paras) < 2:
        lines.append('- 附件正文：未取到文本层（疑为影印件），以附件原件为准')
    else:
        lines += ['- 附件正文（由 %s 转换，共 %d 段）' % (ext.upper(), len(paras)), '',
                  '\n\n'.join(paras)]
    return '\n'.join(lines)


def build_entry(kind, url, title):
    """抓一个条目, 返回完整 markdown。"""
    page = get(url)
    parser = InfoCon()
    parser.feed(page)
    md = '# %s\n\n- 原文: <%s>\n- 来源: 财政部会计准则委员会（会计司）\n\n---\n\n%s\n' % (
        title, url, to_md(''.join(parser.buf)))
    hit = ATTACH.search(page)
    if not hit:
        return md
    att_url = hit.group(1) if hit.group(1).startswith('http') else 'https:' + hit.group(1)
    att_name = TAG.sub('', hit.group(2)).strip() or os.path.basename(att_url)
    ext = att_url.rsplit('.', 1)[-1].lower()
    return md + '\n---\n\n' + attachment_section(att_url, att_name, ext, url) + '\n'


def nav_urls(html):
    """站点导航块的链接: 导航条目(关于我们/机构简介/…)与列表混在同一页, 必须靠 URL 排除。"""
    m = NAV.search(html)
    return set('https:' + u for u in re.findall(r'href="(//www\.casc\.org\.cn/[^"]*)"',
                                                m.group(1))) if m else set()


def list_items(base):
    """列表页 + 分页, 按站点顺序返回 [[url, title], ...]。"""
    items, seen = [], set()

    def collect(page_html, skip):
        for m in LINK.finditer(page_html):
            title = TAG.sub('', m.group(2)).strip()
            url = 'https:' + m.group(1)
            if title and url not in skip and url not in seen:
                seen.add(url)
                items.append([url, title])

    first = get(base + '/')
    skip = nav_urls(first)
    collect(first, skip)
    m = PAGER.search(first)
    if m:
        total, size = int(m.group(1)), int(m.group(2))
        for p in range(2, math.ceil(total / size) + 1):
            collect(get('%s/%d.shtml' % (base, p)), skip)
    return items


def save(path, text, dry_run):
    """内容相同就不写盘, 返回 added/updated/unchanged。"""
    old = open(path, encoding='utf-8').read() if os.path.exists(path) else None
    if old == text:
        return 'unchanged'
    if not dry_run:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, 'w', encoding='utf-8').write(text)
    return 'added' if old is None else 'updated'


def render_index(sections):
    """sections: [(标题, 说明, manifest)] -> 带标记的索引 markdown。"""
    out = [BEGIN, '']
    for title, note, manifest in sections:
        rows = ['| # | 文件 | 原文 | 本地 |', '| --- | --- | --- | --- |']
        for it in manifest:
            rows.append('| %d | %s | [链接](%s) | [%s](%s) |' % (
                it['n'], it['title'], it['url'], os.path.basename(it['file'])[:-3], it['file']))
        head = '%s（共 %d 条）。' % (note.rstrip('。'), len(manifest))
        out += ['## %s' % title, '', head, '', '\n'.join(rows), '']
    out += [END, '']
    return '\n'.join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--only', default='')
    args = ap.parse_args()
    only = [s for s in args.only.split(',') if s]

    sections = []
    stats = {'added': 0, 'updated': 0, 'unchanged': 0, 'error': 0}
    for cat in CATS:
        if only and cat['kind'] not in only:
            continue
        print('== %s' % cat['title'])
        manifest, used = [], {}
        for n, (url, title) in enumerate(list_items(cat['base']), 1):
            name = slug(cat['kind'], title, url)
            if name in used:
                used[name] += 1
                name = '%s_%d' % (name, used[name])
            else:
                used[name] = 1
            try:
                state = save(os.path.join(OUT_DIR, name + '.md'),
                             build_entry(cat['kind'], url, title), args.dry_run)
            except Exception as e:
                print('  ERR %s: %s' % (title[:34], e))
                stats['error'] += 1
                continue
            stats[state] += 1
            if state != 'unchanged':
                print('  %-8s %s' % (state, title[:44]))
            manifest.append({'n': n, 'title': title, 'url': url, 'file': 'cas/%s.md' % name})
            time.sleep(0.2)
        sections.append((cat['title'], cat['note'], manifest))

    if not only:
        text = open(README, encoding='utf-8').read()
        if BEGIN in text and END in text:
            new = re.sub(re.escape(BEGIN) + r'.*?' + re.escape(END),
                         render_index(sections).rstrip('\n'), text, flags=re.S)
            print('README %s' % save(README, new, args.dry_run))
        else:
            print('README 缺 %s / %s 标记, 跳过索引更新' % (BEGIN, END))
    print('统计: 新增 %d / 更新 %d / 未变 %d / 失败 %d'
          % (stats['added'], stats['updated'], stats['unchanged'], stats['error']))
    return 1 if stats['error'] else 0


if __name__ == '__main__':
    sys.exit(main())
