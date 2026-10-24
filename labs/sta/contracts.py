# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""契约加载: 把 YAML 读成带生效区间的记录, 并提供按时点的解析入口。

所有查询都必须传日期 —— 这里**不提供**"取当前版本"的捷径, 这是本设计的硬约束:
用今天的规则处理昨天的票, 是缺陷而非便利。
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Sequence

import yaml

from .asof import ContractError, Span, check_no_overlap, parse_span, resolve_dated

SPEC_DIR = Path(__file__).parent / 'spec'


@dataclass(frozen=True)
class Regime:
    """会计制度版本。`industry` 非空表示该制度只适用于某个行业(如两则两制分行业制度)。

    `coa_base` 非空表示科目表以另一制度为基、本制度只列补充科目(如民航 2003 办法在
    《企业会计制度》85 个科目上增设 6 个), 继承来的科目按本制度的区间重设生效期。
    """
    id: str
    name: str
    span: Span
    coa: str
    source: str
    industry: str = ''
    coa_base: str = ''

    def covers(self, day: date) -> bool:
        return self.span.covers(day)


@dataclass(frozen=True)
class AccountAlias:
    """科目在某一时期的另一个编码。编码是别名, 不是身份。"""
    code: str
    span: Span
    source: str = ''


@dataclass(frozen=True)
class Account:
    """会计科目: 编码只在所属制度内唯一, 跨制度可能同名不同码、同码不同名。

    身份是 `key`(稳定标识, 默认取首个编码), 编码只是别名: 同一科目换号(1001 → cash)、
    同一编码换义(1124 归预付账款减值准备)都不改变 `key`。`code` 仍是运行期句柄,
    内部取数暂时沿用; 对外进出口径用 `resolve_key()` / `code_for()` 做一次转换。
    """
    code: str
    name: str
    category: str
    direction: str
    source: str
    span: Span
    verified: bool = True
    lineage: str | None = None
    pl_class: str = ''        # 损益类别: 经营/投资/筹资/所得税
    note: str = ''
    # 编号的来源: 空表示与名称同源(原文给了编号); "本系统自定"表示原文只给名称与核算内容,
    # 4 位编号是我们按现有体系续编的 —— 名称可核、编号不可核, 两件事不能混成一个 verified
    code_source: str = ''
    migrated_from: tuple[str, ...] = ()   # 制度切换时, 余额从哪些旧科目搬过来
    key: str = ''                          # 稳定身份; 空则取首个编码
    aliases: tuple[AccountAlias, ...] = ()  # 该科目在其它时期的编码
    # 适用范围(通用/民航/铁路/电信/施工/农业/金融/小企业…)与检索关键字(旧名、行业叫法、英文名):
    # 政策文件只写名称, 所以**按名称与关键字检索**才是主路, 编码只做导入导出的载体
    scope: str = ''
    keywords: tuple[str, ...] = ()


@dataclass(frozen=True)
class TaxRate:
    """全国法定税率: 同一税种在不同时期取不同档, 按时点解析。

    delegated 表示该税目是否允许地方在法定幅度内另定执行口径:
    增值税、消费税属中央/共享税, 地方无权减免; 房产税、城镇土地使用税等地方税种,
    以及城建税与两项教育费附加, 才允许地方发文调整。
    """
    id: str
    tax: str
    rate: float
    span: Span
    source: str
    tax_office: str = ''      # 主管税务机关
    treasury: str = ''        # 收款国库
    verified: bool = True
    delegated: bool = False
    note: str = ''


@dataclass(frozen=True)
class LocalPolicy:
    """地方政策: 只在 delegated 税目上叠加, 必须带地方文号与生效区间。"""
    id: str
    region: str          # 行政区划代码, 如 310000
    tax: str
    span: Span
    action: str          # halve 减半 / exempt 免征 / rate 指定税率
    value: float
    source: str
    verified: bool = True
    note: str = ''


def assert_delegated(base: TaxRate, policy: LocalPolicy) -> None:
    """地方政策的越权闸门: 中央/共享税种不接受地方口径。"""
    if not base.delegated:
        raise ContractError('%s 非地方可裁量税目, %s 的政策 %s 越权'
                            % (policy.tax, policy.region, policy.id))


@dataclass(frozen=True)
class EffectiveTax:
    """叠加地方政策后的实际税负, 并保留命中的政策链以便追溯。"""
    tax: str
    rate: float
    base: TaxRate
    applied: tuple[LocalPolicy, ...] = ()


@dataclass(frozen=True)
class DocKind:
    """票种: 某类票据在哪些年份存在, 用于拦"时空错位"的票。"""
    id: str
    name: str
    span: Span
    source: str
    verified: bool = True
    note: str = ''


def _primary_covers(account, day: date) -> bool:
    """主编码在 day 是否有效: 落在科目的生效区间内, 且没有被同名别名段顶替。

    科目换号后主编码就退役了 —— 1001 库存现金 2027 起改叫 cash, 2027 年以后再用 1001
    就是查不到, 而不是"还认"。
    """
    if not account.span.covers(day):
        return False
    return not any(alias.span.covers(day) for alias in account.aliases)


def find_by_name(accounts, text: str, day: date) -> list:
    """按名称 / 关键字 / 编码 / 别名找科目, 返回命中的 Account 列表。

    政策文件写的是名称, 外部账套导入时也常见"库存现金""现金"混用 —— 先按名称精确匹配,
    再退到关键字与编码, 全部命中都返回, 由调用方按制度与日期消歧, 不在这里替它挑一个。
    """
    text = str(text).strip()
    exact, loose = [], []
    for account in accounts:
        if not account.span.covers(day):
            continue
        names = (account.key, account.name)
        if text in names:
            exact.append(account)
        elif text == account.code or text in account.keywords or any(
                alias.code == text and alias.span.covers(day) for alias in account.aliases):
            exact.append(account)
        elif text and (text in account.name or any(text in k for k in account.keywords)):
            loose.append(account)
    return exact or loose


def resolve_key(accounts, code: str, day: date) -> str:
    """对外口径的编码 → 内部身份 key。编码是别名, 同一时期只能指向一个科目。"""
    hits = []
    for account in accounts:
        if account.code == code and _primary_covers(account, day):
            hits.append(account)
        for alias in account.aliases:
            if alias.code == code and alias.span.covers(day):
                hits.append(account)
    if not hits:
        raise ContractError('编码 %s 在 %s 没有对应科目' % (code, day))
    keys = {a.key for a in hits}
    if len(keys) > 1:
        raise ContractError('编码 %s 在 %s 同时指向 %s —— 别名撞车, 必须用更细的期间区分'
                            % (code, day, '/'.join(sorted(keys))))
    return hits[0].key


def code_for(accounts, key: str, day: date) -> str:
    """内部身份 key → 当期该科目的编码。"""
    for account in accounts:
        if account.key != key:
            continue
        if _primary_covers(account, day):
            return account.code
        for alias in account.aliases:
            if alias.span.covers(day):
                return alias.code
    raise ContractError('科目 %s 在 %s 没有编码(该期停用或未启用)' % (key, day))


def _check_alias_collisions(accounts, regime_id: str) -> None:
    """同一时期、同一编码不能指向两个不同身份: 编码可以被换掉, 但不能被两个科目同时占用。"""
    seen = []      # (code, span, key)
    for account in accounts:
        seen.append((account.code, account.span, account.key))
        seen += [(alias.code, alias.span, account.key) for alias in account.aliases]
    for i, (code, span, key) in enumerate(seen):
        for other_code, other_span, other_key in seen[i + 1:]:
            if code != other_code or key == other_key:
                continue
            if span.start <= (other_span.end or date.max) and                     other_span.start <= (span.end or date.max):
                raise ContractError('制度 %s 的编码 %s 同时指向 %s 与 %s'
                                    % (regime_id, code, key, other_key))


def _load(root: Path, name: str):
    path = Path(root) / name
    if not path.exists():
        raise ContractError('契约文件不存在: %s' % path)
    data = yaml.safe_load(path.read_text(encoding='utf-8'))
    if not isinstance(data, list):
        raise ContractError('%s: 顶层应为列表' % path)
    return data


def _require(raw: Mapping, key: str, where: str) -> str:
    value = raw.get(key)
    if value is None or (isinstance(value, str) and not value.strip()):
        raise ContractError('%s: 缺少必填字段 %s' % (where, key))
    return str(value)


class Book:
    """一个账套能看到的全部契约(制度 / 科目 / 税率 / 票种)。"""

    def __init__(self, regimes: Sequence[Regime], coa: Mapping[str, Sequence[Account]],
                 taxes: Sequence[TaxRate], doc_kinds: Sequence[DocKind],
                 local: Sequence[LocalPolicy] = (),
                 accounting: Mapping[str, Sequence[Account]] | None = None):
        self.regimes = list(regimes)
        self._coa = {k: list(v) for k, v in coa.items()}
        self._accounting = {k: list(v) for k, v in (accounting or {}).items()}
        self.overlays: dict[str, list] = {}
        self.root = SPEC_DIR       # 契约目录, 供按目录读表的校验用
        self.taxes = list(taxes)
        self.doc_kinds = list(doc_kinds)
        self.local = list(local)
        # 分行业制度可以同期并存: 同一行业内部才要求区间不重叠
        for industry in {r.industry for r in self.regimes}:
            check_no_overlap([r for r in self.regimes if r.industry == industry],
                             'regimes:%s' % (industry or '通用'))
        for rid, accounts in self._coa.items():
            if not accounts:
                raise ContractError('科目表为空: %s' % rid)
        for tax in {t.tax for t in self.taxes}:
            check_no_overlap([t for t in self.taxes if t.tax == tax], 'tax:%s' % tax)
        for key in {(p.region, p.tax) for p in self.local}:
            check_no_overlap([p for p in self.local if (p.region, p.tax) == key],
                             'local:%s/%s' % key)

    # --- 加载 ---------------------------------------------------------------
    @classmethod
    def load(cls, root: Path = SPEC_DIR) -> 'Book':
        root = Path(root)
        regimes = [cls._regime(r, i) for i, r in enumerate(_load(root, 'regimes.yaml'))]
        coa = {}
        for r in regimes:
            base: List[Account] = []
            if r.coa_base:
                if r.coa_base not in coa:
                    raise ContractError('制度 %s 的基表 %s 尚未定义' % (r.id, r.coa_base))
                # 继承的是"基表在本制度起始日的有效科目", 不是基表的全部历史:
                # CAS 基表里 1611 既是 2007–2020 的未担保余值、又是 2021 起的使用权资产,
                # 全量继承会把两段同名同码一起拉进来, 触发别名撞车。
                base = [replace(a, span=r.span) for a in coa[r.coa_base]
                        if a.span.covers(r.span.start)]
            adds = [cls._account(a, '%s#%d' % (r.id, i), r.span)
                    for i, a in enumerate(_load(root, r.coa))]
            taken = {a.code for a in base}
            for a in adds:
                if a.code in taken:
                    raise ContractError('制度 %s 的补充科目 %s 与基表重码' % (r.id, a.code))
            _check_alias_collisions(base + adds, r.id)
            coa[r.id] = base + adds
        taxes = [cls._tax(t, i) for i, t in enumerate(_load(root, 'tax/rates.yaml'))]
        kinds = [cls._doc(k, i) for i, k in enumerate(_load(root, 'tax/doc_kinds.yaml'))]
        local = []
        for path in sorted((Path(root) / 'tax' / 'local').glob('*.yaml')):
            local += [cls._local(p, '%s[%d]' % (path.name, i))
                      for i, p in enumerate(_load(root, 'tax/local/%s' % path.name))]
        accounting = {}
        registry = Path(root) / 'coa' / 'accounting.yaml'
        if registry.exists():
            for i, item in enumerate(_load(root, 'coa/accounting.yaml')):
                where = 'accounting[%d]' % i
                rid = _require(item, 'id', where)
                span = parse_span(item.get('effective'), where)
                rows = _load(root, 'coa/%s' % item['coa'])
                accounting[rid] = [cls._account(a, '%s#%d' % (rid, j), span)
                                   for j, a in enumerate(rows)]
        book = cls(regimes, coa, taxes, kinds, local, accounting)
        book.root = root
        overlay_dir = Path(root) / 'coa' / 'overlays'
        if overlay_dir.exists():
            for path in sorted(overlay_dir.glob('*.yaml')):
                rows = _load(root, 'coa/overlays/%s' % path.name)
                book.overlays[path.stem] = [
                    cls._account(a, 'overlay:%s#%d' % (path.stem, i),
                                 parse_span(a.get('effective') or {'from': '1900-01-01'}, path.name))
                    for i, a in enumerate(rows)]
        book._validate_spans()
        return book

    @staticmethod
    def _regime(raw, i) -> Regime:
        where = 'regimes[%d]' % i
        return Regime(id=_require(raw, 'id', where), name=_require(raw, 'name', where),
                      span=parse_span(raw.get('effective'), where),
                      coa=_require(raw, 'coa', where), source=_require(raw, 'source', where),
                      industry=str(raw.get('industry') or ''),
                      coa_base=str(raw.get('coa_base') or ''))

    @staticmethod
    def _account(raw, where, regime_span: Span) -> Account:
        """科目默认继承所属制度区间; 显式写 effective 时以显式为准(用于中途更名/停用)。"""
        return Account(code=_require(raw, 'code', where), name=_require(raw, 'name', where),
                       category=_require(raw, 'category', where),
                       direction=_require(raw, 'direction', where),
                       source=_require(raw, 'source', where),
                       span=parse_span(raw['effective'], where) if raw.get('effective') else regime_span,
                       verified=bool(raw.get('verified', True)),
                       lineage=raw.get('lineage'), note=str(raw.get('note', '')),
                       pl_class=str(raw.get('pl_class', '')),
                       migrated_from=tuple(str(x) for x in (raw.get('from') or ())),
                       code_source=str(raw.get('code_source', '')),
                       key=str(raw.get('key') or _require(raw, 'code', where)),
                       scope=str(raw.get('scope', '')),
                       keywords=tuple(str(k) for k in (raw.get('keywords') or ())),
                       aliases=tuple(AccountAlias(code=str(item['code']),
                                                  span=parse_span(item.get('effective'),
                                                                   '%s.aliases' % where),
                                                  source=str(item.get('source', '')))
                                     for item in (raw.get('aliases') or ())))

    @staticmethod
    def _tax(raw, i) -> TaxRate:
        where = 'rates[%d]' % i
        return TaxRate(id=_require(raw, 'id', where), tax=_require(raw, 'tax', where),
                       rate=float(raw['rate']), span=parse_span(raw.get('effective'), where),
                       source=_require(raw, 'source', where),
                       verified=bool(raw.get('verified', True)),
                       delegated=bool(raw.get('delegated', False)),
                       note=str(raw.get('note', '')))

    @staticmethod
    def _local(raw, where) -> LocalPolicy:
        action = _require(raw, 'action', where)
        if action not in ('halve', 'exempt', 'rate'):
            raise ContractError('%s: 未知 action %s(仅 halve/exempt/rate)' % (where, action))
        value = raw.get('value', 0)
        if action == 'rate' and value in (None, 0):
            raise ContractError('%s: action=rate 必须给 value' % where)
        return LocalPolicy(id=_require(raw, 'id', where), region=_require(raw, 'region', where),
                           tax=_require(raw, 'tax', where),
                           span=parse_span(raw.get('effective'), where), action=action,
                           value=float(value), source=_require(raw, 'source', where),
                           verified=bool(raw.get('verified', True)),
                           note=str(raw.get('note', '')))

    @staticmethod
    def _doc(raw, i) -> DocKind:
        where = 'doc_kinds[%d]' % i
        return DocKind(id=_require(raw, 'id', where), name=_require(raw, 'name', where),
                       span=parse_span(raw.get('effective'), where),
                       source=_require(raw, 'source', where),
                       verified=bool(raw.get('verified', True)),
                       note=str(raw.get('note', '')))

    def _validate_spans(self) -> None:
        """科目区间必须落在所属制度区间内, 否则说明契约串了制度。"""
        for regime in self.regimes:
            for acc in self._coa[regime.id]:
                if not (regime.span.start <= acc.span.start
                        and (acc.span.end or date.max) <= (regime.span.end or date.max)):
                    raise ContractError('科目 %s(%s) 区间 %s 超出制度 %s 的区间 %s'
                                        % (acc.name, acc.code, acc.span, regime.id, regime.span))

    # --- 查询 ---------------------------------------------------------------
    def regime(self, day: date, industry: str = '') -> Regime:
        """按日与行业取制度: 同期可并存多套分行业制度, 行业不符不算命中。"""
        hits = [r for r in self.regimes if r.span.covers(day)]
        if not hits:
            raise ContractError('制度: %s 无生效记录(区间空洞)' % day)
        exact = [r for r in hits if industry and r.industry == industry]
        if exact:
            return exact[0]
        generic = [r for r in hits if not r.industry]
        if generic:
            return generic[0]
        raise ContractError('%s 适用的制度都限定了行业(%s), 当前主体行业为 %s'
                            % (day, '/'.join(sorted({r.industry for r in hits})),
                               industry or '未给出'))

    def coa(self, day: date, accounting_regime: str | None = None,
            industry: str = '') -> List[Account]:
        """当日生效的科目(同一编码可在制度内分段更名, 这里按区间过滤)。

        `accounting_regime` 是准则口径(企业会计准则/小企业会计准则/个体工商户会计制度…),
        与制度时间轴正交。目前只收录了企业会计准则(含 2006 企业会计制度)的科目表; 其余
        准则的科目表需要原文附录, 未收录时**直接报错**, 不拿 CAS 科目顶替。
        """
        if accounting_regime in (None, 'cas'):
            # 分行业制度: 行业不符直接拒绝, 不把工业科目套到商业企业上
            regime = self.regime(day, industry)
            return [a for a in self._coa[regime.id] if a.span.covers(day)]
        if accounting_regime == 'enterprise_system':
            if day > date(2006, 12, 31):
                raise ContractError('企业会计制度在 %s 已不再施行, 不能取该科目表' % day)
            return [a for a in self._coa[self.regime(day).id] if a.span.covers(day)]
        rows = self._accounting.get(accounting_regime)
        if rows is None:
            raise ContractError('会计制度 %s 的科目表尚未收录(需该准则附录原文)'
                                % accounting_regime)
        accounts = [a for a in rows if a.span.covers(day)]
        if not accounts:
            raise ContractError('会计制度 %s 在 %s 尚未施行' % (accounting_regime, day))
        return accounts

    def all_accounts(self) -> List[Account]:
        """全部科目记录(含同一编码的多个时段), 供契约校验用。"""
        return [a for accounts in self._coa.values() for a in accounts]

    def coa_of(self, regime_id: str) -> List[Account]:
        """某个制度版本的整张科目表(不按日过滤), 供契约校验用。"""
        return list(self._coa[regime_id])

    def account(self, day: date, code: str) -> Account:
        for acc in self.coa(day):
            if acc.code == code:
                return acc
        raise ContractError('科目 %s 在 %s 不适用(当期科目表无此编码)' % (code, day))

    def key_of(self, day: date, code: str) -> str:
        """编码 → 身份; 支持别名(1001 / cash 都指向同一科目)。"""
        return resolve_key(self.coa(day), code, day)

    def code_of(self, day: date, key: str) -> str:
        """身份 → 当期编码。"""
        return code_for(self.coa(day), key, day)

    def find(self, day: date, text: str) -> list:
        """按名称/关键字/编码找科目(可能多命中, 由调用方消歧)。"""
        return find_by_name(self.coa(day), text, day)

    def tax(self, day: date, tax: str = 'vat', region: str | None = None) -> EffectiveTax:
        """全国法定税率 + 地方执行口径。

        地方只能改 delegated 税目; 试图调整增值税这类中央/共享税, 直接报错 ——
        这是"地方可以不一样, 但不能越权"的硬边界。
        """
        base = resolve_dated([t for t in self.taxes if t.tax == tax], day, '税率:%s' % tax)
        applied = []
        if region:
            for p in self.local:
                if p.region == region and p.tax == tax and p.span.covers(day):
                    assert_delegated(base, p)
                    applied.append(p)
        rate = base.rate
        for p in applied:
            if p.action == 'exempt':
                rate = 0.0
            elif p.action == 'halve':
                rate = rate / 2
            else:
                rate = p.value
        return EffectiveTax(tax=tax, rate=rate, base=base, applied=tuple(applied))

    def doc_kind(self, day: date, kind_id: str) -> DocKind:
        for doc in self.doc_kinds:
            if doc.id == kind_id:
                return resolve_dated([doc], day, '票种:%s' % kind_id)
        raise ContractError('未知票种: %s' % kind_id)

    def later_accounts(self, day: date) -> Dict[str, Account]:
        """在某日之后才出现的科目: 用于生成当期禁用清单(A2)。"""
        now = {a.code for a in self.coa(day)}
        later: Dict[str, Account] = {}
        for regime in self.regimes:
            if regime.span.start > day:
                for acc in self._coa[regime.id]:
                    if acc.code not in now:
                        later.setdefault(acc.code, acc)
        return later
