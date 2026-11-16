# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""同步财政部会计准则委员会(casc.org.cn)的准则原文到 docs/finance/cas/。

用法(仓库根执行):

    python scripts/casc_sync.py             # 全量比对, 内容有变化才写盘
    python scripts/casc_sync.py --dry-run   # 只报告差异, 不写文件
    python scripts/casc_sync.py --only standard,interpretation

产出:
    docs/finance/cas/*.md              每个条目一份 markdown(正文 + 附件正文)
    docs/finance/cas/attachments/      附件原件(PDF/DOCX/DOC/XLSX), 随正文一起归档
    docs/finance/cas/README.md         索引段落按标记位重建

约定:
    - 附件无论能否转文本, 都下载归档到 `cas/attachments/`, 正文里同时给出原文链接与本地路径;
    - PDF/DOCX 额外抽出文本附在文末; 旧版 .doc/.xls 只归档不转换;
    - 页面与附件都记录更新时间: 优先取 HTTP `Last-Modified`, 服务器不返回时用本次抓取
      时刻, 保证每个文件都有时间可追溯; 只登记事实, 不与正文发布日期比对;
    - 默认复用已归档附件, 只有新增或显式 `--refresh` 才重下; 条目之间默认间隔 0.6 秒,
      遇到 403/429 立即停止本次抓取, 避免触发反爬;
    - 内容未变的文件不重写, 便于不定期同步时看清真正的变化。
"""
import argparse
import hashlib
import html as html_mod
import io
import json
import math
import os
import re
import sys
import time
import urllib.request
import zipfile
from datetime import datetime
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, 'docs/finance/cas')
ATT_DIR = os.path.join(OUT_DIR, 'attachments')
STATE = os.path.join(ROOT, 'temp/casc_att_state.json')   # 附件时间戳缓存, 不进版本库
README = os.path.join(OUT_DIR, 'README.md')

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
    # 工作通知: 征求意见稿与实施文件混在一起, 按标题关键词筛出与准则/科目/格式相关的
    {'kind': 'notice', 'title': '工作通知', 'base': 'https://www.casc.org.cn/gztz',
     'note': '来源：财政部会计准则委员会 <https://www.casc.org.cn/gztz/>，'
             '按标题关键词筛选（准则/解释/科目/应用指南/报表格式/衔接），含征求意见稿。',
     'include': ('企业会计准则', '小企业会计准则', '会计科目', '财务报表格式',
                 '应用指南', '会计准则解释', '解释第', '衔接'),
     'exclude': ('可持续披露', '预算', '决算', '招聘', '采购', '名单', '委员',
                 '实施情况分析报告', '答记者问', '实施问答', '应用案例', '趋同'),
     'extra_items': [('https://www.casc.org.cn/2011/1118/203738.shtml',
                      '小企业会计准则（2011）')]},
]

# 站点列表未收录、但确属该来源的条目: 正文页 + 官方附件直链
ATT_OVERRIDE = {
    'https://www.casc.org.cn/2011/1118/203738.shtml': [
        ('https://kjs.mof.gov.cn/zhengcefabu/201111/P020111118325852319878.pdf',
         '小企业会计准则.pdf'),
        ('https://kjs.mof.gov.cn/zhengcefabu/201111/P020111118325852734144.pdf',
         '小企业会计准则——会计科目、主要账务处理和财务报表.pdf')],
}
SLUG_OVERRIDE = {
    'https://www.casc.org.cn/2011/1118/203738.shtml': 'cas_small_2011',
}

LINK = re.compile(r'<a\s+href="(//www\.casc\.org\.cn/\d{4}/\d{4}/\d+\.shtml)"[^>]*>(.*?)</a>', re.DOTALL)
PAGER = re.compile(r"total:'(\d+)'\s*,\s*pageSize:'(\d+)'")
ATTACH = re.compile(r'href="([^"]+\.(?:doc|docx|pdf|xls|xlsx))"[^>]*>(.*?)</a>', re.IGNORECASE)
NAV = re.compile(r'<div class="nav[^"]*">(.*?)</ul>', re.DOTALL)
TAG = re.compile(r'<[^>]+>')
BEGIN = '<!-- casc-index: begin -->'
END = '<!-- casc-index: end -->'


def fetch(url, binary=False, referer=None):
    """取回页面/附件, 返回 (内容, 更新时间)。

    更新时间优先取响应头 `Last-Modified`; 服务器不返回时用本次抓取时刻, 保证每个文件
    都有时间可追溯。只登记事实, 不与正文里的发布日期比对 —— 文档滞后、镜像未更新都属
    正常, 不做校验。

    :param url: 页面或附件的地址
    :param binary: 是否按二进制取回; 附件用 True
    :param referer: 部分站点要求的来源页
    :return: (内容, 更新时间); binary 为 True 时内容是字节, 否则是文本
    """
    headers = dict(UA)
    if referer:
        headers['Referer'] = referer
    resp = urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60)
    raw = resp.read()
    header = resp.headers.get('Last-Modified')
    if header:
        try:
            mtime = parsedate_to_datetime(header).strftime('%Y-%m-%d %H:%M:%S')
        except Exception:
            mtime = header
    else:
        mtime = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    return (raw if binary else raw.decode('utf-8', 'replace')), mtime


class InfoCon(HTMLParser):
    """取条目页 div.infoCon 的内部 HTML。"""

    def __init__(self):
        """初始化正文抽取状态: 嵌套深度 0、缓冲区为空。
        """
        super().__init__()
        self.depth = 0
        self.buf = []

    def handle_starttag(self, tag, attrs):
        """命中 infoCon 容器时开始记录, 容器内的标签原样拼回缓冲区。

        :param tag: 标签名
        :param attrs: 属性键值对列表
        """
        if tag == 'div' and 'infoCon' in (dict(attrs).get('class') or ''):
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
        """容器内闭合标签时回写, 容器本身闭合时结束记录。

        :param tag: 标签名
        """
        if self.depth:
            if tag == 'div':
                self.depth -= 1
                if self.depth == 0:
                    return
            self.buf.append('</%s>' % tag)

    def handle_data(self, data):
        """把容器内的文本片段收进缓冲区。

        :param data: 文本片段
        """
        if self.depth:
            self.buf.append(data)


def to_md(inner):
    """正文 HTML -> markdown: 章/附录提为二级标题, 剥掉百科链接只留文字。

    :param inner: 正文 HTML 片段
    :return: markdown 文本, 段间空一行
    """
    inner = re.sub(r'<br\s*/?>', '\n', inner)
    inner = re.sub(r'</p\s*>', '\n', inner)
    inner = re.sub(r'<strong[^>]*>(.*?)</strong>',
                   lambda m: '**' + TAG.sub('', m.group(1)) + '**', inner, flags=re.DOTALL)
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
    """文件名: 准则按号+年, 解释按号, 其他规定/工作通知按发布年月日。

    :param kind: 条目类别, 取 standard / interpretation / misc / notice
    :param title: 条目标题
    :param url: 原文地址, 取不到号与日期时用来兜底
    :return: 文件名词干(不含扩展名)
    """
    if url in SLUG_OVERRIDE:
        return SLUG_OVERRIDE[url]
    if kind == 'standard':
        no = re.search(r'第(\d+)号', title)
        year = re.search(r'（(\d{4})）', title)
        return '%s_%s' % (('cas_%02d' % int(no.group(1))) if no else 'cas_basic',
                          year.group(1) if year else '0000')
    if kind == 'interpretation':
        no = re.search(r'第(\d+)号', title)
        return 'cas_interpretation_%02d' % int(no.group(1)) if no else 'cas_interpretation_00'
    date = re.search(r'/(\d{4})/(\d{4})/', url)
    if not date:
        return 'cas_%s_0000' % kind
    stem = 'cas_misc' if kind == 'misc' else 'cas_notice'
    return '%s_%s%s' % (stem, date.group(1), date.group(2))


def pdf_text(data):
    """把 PDF 字节转成纯文本。

    :param data: PDF 字节
    :return: 正文
    """
    from pdfminer.high_level import extract_text
    return extract_text(io.BytesIO(data))


def docx_text(data):
    """把 docx 字节转成纯文本, 按段落换行。

    :param data: docx 字节
    :return: 正文
    """
    ns = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
    root = ElementTree.fromstring(zipfile.ZipFile(io.BytesIO(data)).read('word/document.xml'))
    return '\n'.join(''.join(t.text or '' for t in p.iter(ns + 't')).strip()
                     for p in root.iter(ns + 'p'))


def attachments_section(items, referer, slug, state, refresh=False):
    """附件段: 已归档的直接复用(不重复下载), 新附件才取回并记录更新时间。

    :param items: [(url, 名称, 扩展名)]
    :param referer: 下载附件时带的来源页
    :param slug: 条目文件名词干, 附件按「词干_att<N>.<ext>」命名
    :param state: 附件名到更新时间的登记表, 就地更新
    :param refresh: 是否强制重下已归档原件
    :return: 附件段的 markdown 文本
    """
    lines = ['## 附件', '']
    for i, (url, name, ext) in enumerate(items, 1):
        local = '%s_att%d.%s' % (slug, i, ext)
        path = os.path.join(ATT_DIR, local)
        try:
            if os.path.exists(path) and not refresh:
                data = open(path, 'rb').read()
                mtime = state.get(local) or datetime.fromtimestamp(
                    os.path.getmtime(path)).strftime('%Y-%m-%d %H:%M:%S')
                state[local] = mtime
            else:
                data, mtime = fetch(url, binary=True, referer=referer)
                os.makedirs(ATT_DIR, exist_ok=True)
                open(path, 'wb').write(data)
                state[local] = mtime
                time.sleep(0.4)        # 附件也限速, 别触发反爬
        except Exception as e:
            lines += ['- %s 原文: <%s>' % (name, url), '', '- 附件取回失败：%s' % e, '']
            continue
        lines.append('- [%s](attachments/%s) 原文: <%s> 更新时间: %s'
                     % (name, local, url, mtime))
        if ext not in ('pdf', 'docx'):
            lines += ['- 二进制格式，已归档原件，不做文本转换', '']
            continue
        try:
            text = pdf_text(data) if ext == 'pdf' else docx_text(data)
        except Exception as e:
            lines += ['', '- 文本抽取失败：%s' % e, '']
            continue
        paras = [l.strip() for l in text.split('\n') if l.strip()]
        if len(paras) < 2:
            lines += ['- 附件正文：未取到文本层（疑为影印件），以附件原件为准', '']
        else:
            lines += ['- 附件正文（由 %s 转换，共 %d 段）' % (ext.upper(), len(paras)), '',
                      '\n\n'.join(paras), '']
    return '\n'.join(lines)


def build_entry(kind, url, title, name, atts=None, state=None, refresh=False):
    """抓一个条目, 返回 (markdown, 页面更新时间)。

    :param kind: 条目类别, 决定头部写不写效力说明
    :param url: 原文地址
    :param title: 条目标题
    :param name: 附件文件名的词干
    :param atts: [(url, 名称)] 显式指定附件; 不给则从页面解析
    :param state: 附件名到更新时间的登记表, 就地更新
    :param refresh: 是否强制重下已归档原件
    :return: (条目 markdown, 页面更新时间)
    """
    page, page_mtime = fetch(url)
    parser = InfoCon()
    parser.feed(page)
    head = ['# %s' % title, '', '- 原文: <%s>' % url,
            '- 来源: 财政部会计准则委员会（会计司）']
    if kind == 'notice':
        head.append('- 效力: %s' % ('征求意见稿（未生效）' if '征求意见' in title
                                    else '通知/实施文件'))
    md = '\n'.join(head) + '\n\n---\n\n%s\n' % to_md(''.join(parser.buf))
    atts = atts or ATT_OVERRIDE.get(url)
    if atts:
        items = [(u, n, u.rsplit('.', 1)[-1].lower()) for u, n in atts]
    else:
        # 页面在「附件」清单与「附件下载」各列一次, 同一 URL 会命中两次; 按 URL 去重,
        # 保留首次出现的标题(后一次往往只有裸文件名)。
        items, seen = [], set()
        for hit in ATTACH.finditer(page):
            att_url = hit.group(1) if hit.group(1).startswith('http') else 'https:' + hit.group(1)
            if att_url in seen:
                continue
            seen.add(att_url)
            att_name = TAG.sub('', hit.group(2)).strip() or os.path.basename(att_url)
            items.append((att_url, att_name, att_url.rsplit('.', 1)[-1].lower()))
    if not items:
        return md, page_mtime
    return (md + '\n---\n\n'
            + attachments_section(items, url, name,
                                  state if state is not None else {}, refresh) + '\n',
            page_mtime)


def nav_urls(html):
    """站点导航块的链接: 导航条目(关于我们/机构简介/…)与列表混在同一页, 必须靠 URL 排除。

    :param html: 列表页 HTML
    :return: 导航块里的 URL 集合
    """
    m = NAV.search(html)
    return set('https:' + u for u in re.findall(r'href="(//www\.casc\.org\.cn/[^"]*)"',
                                                m.group(1))) if m else set()


def list_items(base, include=None, exclude=()):
    """列表页 + 分页, 按站点顺序返回 [[url, title], ...]; 可按标题关键词筛选。

    :param base: 栏目根地址
    :param include: 标题须包含的关键词; 不给则不过滤
    :param exclude: 标题含则跳过的关键词
    :return: [[url, title], ...], 按站点顺序
    """
    items, seen = [], set()

    def collect(page_html, skip):
        """收集一页里未被导航块与关键词排除的链接。

        :param page_html: 页面 HTML
        :param skip: 要跳过的 URL 集合
        """
        for m in LINK.finditer(page_html):
            title = TAG.sub('', m.group(2)).strip()
            url = 'https:' + m.group(1)
            if not title or url in skip or url in seen:
                continue
            if include and not any(k in title for k in include):
                continue
            if any(k in title for k in exclude):
                continue
            seen.add(url)
            items.append([url, title])

    first = fetch(base + '/')[0]
    skip = nav_urls(first)
    collect(first, skip)
    m = PAGER.search(first)
    if m:
        total, size = int(m.group(1)), int(m.group(2))
        for p in range(2, math.ceil(total / size) + 1):
            try:
                collect(fetch('%s/%d.shtml' % (base, p))[0], skip)
            except Exception as e:                 # 末页可能不存在, 不阻断已取到的条目
                print('  WARN 分页 %d: %s' % (p, e))
                break
    return items


def body_key(md):
    """正文指纹: 忽略头部元信息、附件本地文件名与更新时间, 用于跨分类去重。

    站点会把同一份文件同时挂进「工作通知」和「其他规定」, 两处条目 ID 不同、
    正文完全一样; 只按标题去重会误伤同名但内容不同的文件, 因此比对正文。

    :param md: 条目 markdown
    :return: 正文的 sha256 十六进制指纹
    """
    body = md.split('\n---\n', 1)[-1]
    kept = [l for l in body.splitlines()
            if not re.match(r'^- \[[^\]]*\]\(attachments/', l)]
    return hashlib.sha256(re.sub(r'\s+', '', '\n'.join(kept)).encode()).hexdigest()


def save(path, text, dry_run):
    """内容相同就不写盘, 返回 added/updated/unchanged。

    :param path: 目标文件
    :param text: 新内容
    :param dry_run: 只比对不写盘
    :return: 「added」/「updated」/「unchanged」之一
    """
    old = open(path, encoding='utf-8').read() if os.path.exists(path) else None
    if old == text:
        return 'unchanged'
    if not dry_run:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, 'w', encoding='utf-8', newline='\n').write(text)
    return 'added' if old is None else 'updated'


def render_index(sections):
    """sections: [(标题, 说明, manifest)] -> 带标记的索引 markdown。

    :param sections: [(标题, 说明, manifest)]; manifest 每项含 n / title / url / mtime / file
    :return: 索引 markdown 全文
    """
    out = [BEGIN, '']
    for title, note, manifest in sections:
        rows = ['| # | 文件 | 原文 | 更新时间 | 本地 |',
                '| --- | --- | --- | --- | --- |']
        for it in manifest:
            rows.append('| %d | %s | [链接](%s) | %s | [%s](%s) |' % (
                it['n'], it['title'], it['url'], it['mtime'],
                os.path.basename(it['file'])[:-3], it['file']))
        head = '%s（共 %d 条）。' % (note.rstrip('。'), len(manifest))
        out += ['## %s' % title, '', head, '', '\n'.join(rows), '']
    out += [END, '']
    return '\n'.join(out)


def load_state():
    """读附件更新时间的登记表。

    :return: 状态字典; 文件缺失或解析失败时为空字典
    """
    try:
        return json.load(open(STATE, encoding='utf-8'))
    except Exception:
        return {}


def save_state(state):
    """写附件更新时间的登记表。

    :param state: 状态字典
    """
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE, 'w', encoding='utf-8') as fh:
        json.dump(state, fh, ensure_ascii=False, indent=0, sort_keys=True)


def render_attachment_index():
    """由各条目的「附件」段反查生成 attachments/README.md 的文件索引。

    :return: README.md 的内容
    """
    rows, missing = [], []
    for md in sorted(Path(OUT_DIR).glob('*.md')):
        if md.name in ('README.md',):
            continue
        text = md.read_text(encoding='utf-8')
        title = text.splitlines()[0].lstrip('# ').strip() if text else md.stem
        for m in re.finditer(r'- \[(.+)\]\((attachments/[^)]+)\) 原文: <([^>]+)> 更新时间: (.+)',
                             text):
            rows.append((md.name, m.group(2), m.group(1), title, m.group(3), m.group(4).strip()))
        for m in re.finditer(r'- ([^\n]+) 原文: <([^>]+)>\n\n- 附件取回失败：([^\n]+)', text):
            missing.append((md.name, m.group(1), title, m.group(2), m.group(3)))
    out = ['# attachments', '',
           '`cas/` 下各条目引用的原件（PDF / DOCX / DOC / XLSX），以及未归档清单。',
           '',
           '- 文件名 `<条目 slug>_att<N>.<ext>`，与条目的附件段一一对应；不要手工改名。',
           '- 原件优先于转换文本：影印件、旧版 .doc 等以本目录原件为准。',
           '- 本索引由 `scripts/casc_sync.py` 根据条目正文生成，不要手改。',
           '', '## 索引', '']
    if rows:
        out += ['| 文件 | 所属条目 | 原文 | 更新时间 |', '| --- | --- | --- | --- |']
        for md_name, path, name, title, url, mtime in sorted(rows):
            out.append('| [%s](%s) | [%s](../%s) | <%s> | %s |'
                       % (name, Path(path).name, title, md_name, url, mtime))
    else:
        out.append('（暂无归档附件）')
    out += ['', '## 未归档', '']
    if missing:
        out += ['| 所属条目 | 附件 | 原文 | 原因 |', '| --- | --- | --- | --- |']
        for md_name, name, title, url, reason in sorted(missing):
            out.append('| [%s](../%s) | %s | <%s> | %s |' % (title, md_name, name, url, reason))
    else:
        out.append('（无）')
    out.append('')
    return '\n'.join(out)


def main():
    """抓取各栏目、写条目与索引, 最后打印统计。

    :return: 退出码, 0 正常 / 1 有失败项 / 2 被限流中止
    """
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--only', default='')
    ap.add_argument('--refresh', action='store_true', help='强制重下附件(默认复用已归档原件)')
    ap.add_argument('--sleep', type=float, default=0.6, help='每个条目之间的间隔秒数')
    args = ap.parse_args()
    only = [s for s in args.only.split(',') if s]
    state = load_state()

    sections = []
    stats = {'added': 0, 'updated': 0, 'unchanged': 0, 'error': 0, 'skipped': 0}
    seen = {}
    for cat in CATS:
        if only and cat['kind'] not in only:
            continue
        print('== %s' % cat['title'])
        manifest, used = [], {}
        items = list_items(cat['base'], cat.get('include'), cat.get('exclude') or ())
        known = {url for url, _ in items}
        items += [(url, title) for url, title in (cat.get('extra_items') or ())
                  if url not in known]
        for n, (url, title) in enumerate(items, 1):
            name = slug(cat['kind'], title, url)
            if name in used:
                used[name] += 1
                name = '%s_%d' % (name, used[name])
            else:
                used[name] = 1
            try:
                md, mtime = build_entry(cat['kind'], url, title, name,
                                        state=state, refresh=args.refresh)
                key = body_key(md)
                if key in seen:
                    print('  SKIP     %s  与 %s 重复' % (title[:40], seen[key]))
                    stats['skipped'] += 1
                    continue
                seen[key] = name
                outcome = save(os.path.join(OUT_DIR, name + '.md'), md, args.dry_run)
            except Exception as e:
                print('  ERR %s: %s' % (title[:34], e))
                stats['error'] += 1
                text = str(e)
                if 'HTTP Error 429' in text or 'HTTP Error 403' in text:
                    print('  被限流/拒绝, 停止本次抓取; 已抓到的内容保留')
                    if not args.dry_run:
                        save_state(state)
                    return 2
                # 抓取失败不把已有条目从索引里抹掉: 文件在就保留行, 时间标"抓取失败"
                if os.path.exists(os.path.join(OUT_DIR, name + '.md')):
                    manifest.append({'n': n, 'title': title, 'url': url,
                                     'file': '%s.md' % name, 'mtime': '抓取失败'})
                continue
            stats[outcome] += 1
            if outcome != 'unchanged':
                print('  %-8s %s' % (outcome, title[:44]))
            manifest.append({'n': n, 'title': title, 'url': url,
                             'file': '%s.md' % name, 'mtime': mtime})
            time.sleep(args.sleep)
        sections.append((cat['title'], cat['note'], manifest))

    if not only:
        text = open(README, encoding='utf-8').read()
        if BEGIN in text and END in text:
            new = re.sub(re.escape(BEGIN) + r'.*?' + re.escape(END),
                         render_index(sections).rstrip('\n'), text, flags=re.DOTALL)
            print('README %s' % save(README, new, args.dry_run))
        else:
            print('README 缺 %s / %s 标记, 跳过索引更新' % (BEGIN, END))
    print('附件索引 %s' % save(os.path.join(ATT_DIR, 'README.md'),
                               render_attachment_index(), args.dry_run))
    if not args.dry_run:
        save_state(state)
    print('统计: 新增 %d / 更新 %d / 未变 %d / 重复跳过 %d / 失败 %d'
          % (stats['added'], stats['updated'], stats['unchanged'],
             stats['skipped'], stats['error']))
    return 1 if stats['error'] else 0


if __name__ == '__main__':
    sys.exit(main())
