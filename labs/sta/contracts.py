# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""契约加载: 把 YAML 读成带生效区间的记录, 并提供按时点的解析入口。

所有查询都必须传日期 —— 这里**不提供**"取当前版本"的捷径, 这是本设计的硬约束:
用今天的规则处理昨天的票, 是缺陷而非便利。
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from typing import Dict, List, Mapping, Sequence

from mpr.yaml import loads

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
        """判覆盖: 该日是否落在制度生效区间内

        :param day: 判定日
        :return: 落在区间内为 `True`
        """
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
    """越权闸门: 中央/共享税种不接受地方口径

    :param base: 全国法定税率
    :param policy: 地方政策
    :raises ContractError: 该税目不允许地方裁量
    """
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
    """判主编码有效: 落在科目生效区间内, 且没有被别名段顶替

    科目换号后主编码就退役了 —— 1001 库存现金 2027 起改叫 cash, 2027 年以后再用 1001 就是查不到, 而不是「还认」。

    :param account: 科目
    :param day: 判定日
    :return: 主编码在该日有效为 `True`
    """
    if not account.span.covers(day):
        return False
    return not any(alias.span.covers(day) for alias in account.aliases)


def find_by_name(accounts, text: str, day: date) -> list:
    """按名称 / 关键字 / 编码 / 别名找科目

    政策文件写的是名称, 外部账套导入时也常见「库存现金」「现金」混用 —— 先按名称精确匹配, 再退到关键字与编码; 全部命中都返回, 由调用方按制度与日期消歧, 不在这里替它挑一个。

    :param accounts: 候选科目
    :param text: 检索词
    :param day: 判定日
    :return: 命中的科目列表; 精确匹配有命中时不再返回模糊命中
    """
    text = str(text).strip()
    exact, loose = [], []
    for account in accounts:
        if not account.span.covers(day):
            continue
        names = (account.key, account.name)
        if text in names or text == account.code or text in account.keywords or any(
                alias.code == text and alias.span.covers(day) for alias in account.aliases):
            exact.append(account)
        elif text and (text in account.name or any(text in k for k in account.keywords)):
            loose.append(account)
    return exact or loose


def resolve_key(accounts, code: str, day: date) -> str:
    """编码换身份: 编码是别名, 同一时期只能指向一个科目

    :param accounts: 候选科目
    :param code: 编码
    :param day: 判定日
    :return: 科目身份 key
    :raises ContractError: 该日没有这个编码, 或同一编码指向多个科目
    """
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
    """身份换编码: 取该科目在该日生效的编码

    :param accounts: 候选科目
    :param key: 科目身份
    :param day: 判定日
    :return: 该日生效的编码
    :raises ContractError: 该科目在该日没有编码(停用或未启用)
    """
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
    """查撞车: 同一时期、同一编码不能指向两个不同身份

    :param accounts: 该制度的全部科目
    :param regime_id: 制度代号, 用在报错信息里
    :raises ContractError: 同一编码在同一时期指向两个身份
    """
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
    """读契约文件: 顶层必须是一个列表

    :param root: 契约目录
    :param name: 文件名
    :return: 原始条目列表
    :raises ContractError: 文件不存在或顶层不是列表
    """
    path = Path(root) / name
    if not path.exists():
        raise ContractError('契约文件不存在: %s' % path)
    data = loads(path.read_text(encoding='utf-8')).value
    if not isinstance(data, list):
        raise ContractError('%s: 顶层应为列表' % path)
    return data


def _require(raw: Mapping, key: str, where: str) -> str:
    """取必填字段: 缺失或空串即报错

    :param raw: 原始条目
    :param key: 字段名
    :param where: 出处, 用在报错信息里
    :return: 字段值
    :raises ContractError: 字段缺失或为空
    """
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
        """构造: 收下四类契约并逐税种、逐辖区查区间重叠

        :param regimes: 制度版本
        :param coa: 制度代号到科目表
        :param taxes: 全国法定税率
        :param doc_kinds: 票种
        :param local: 地方政策
        :param accounting: 准则代号到科目表
        :raises ContractError: 某制度的科目表为空, 或某税种 / 辖区 / 行业制度的区间重叠
        """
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
    def load(cls, root: Path = SPEC_DIR) -> Book:
        """读契约: 从契约目录读出账套能看到的全部规则

        :param root: 契约目录
        :return: 已加载并自检过的账套
        :raises ContractError: 文件缺失 / 必填字段缺失 / 基表未定义 / 补充科目重码 / 别名撞车 / 科目区间越出制度区间
        """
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
        """读制度: 把原始条目转成 `Regime`

        :param raw: 原始条目
        :param i: 序号, 用在报错信息里
        :return: 制度版本
        """
        where = 'regimes[%d]' % i
        return Regime(id=_require(raw, 'id', where), name=_require(raw, 'name', where),
                      span=parse_span(raw.get('effective'), where),
                      coa=_require(raw, 'coa', where), source=_require(raw, 'source', where),
                      industry=str(raw.get('industry') or ''),
                      coa_base=str(raw.get('coa_base') or ''))

    @staticmethod
    def _account(raw, where, regime_span: Span) -> Account:
        """读科目: 默认继承所属制度的区间, 显式写 `effective` 时以显式为准(用于中途更名或停用)

        :param raw: 原始条目
        :param where: 出处, 用在报错信息里
        :param regime_span: 所属制度的区间
        :return: 科目
        """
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
        """读税率: 把原始条目转成 `TaxRate`

        :param raw: 原始条目
        :param i: 序号, 用在报错信息里
        :return: 全国法定税率
        """
        where = 'rates[%d]' % i
        return TaxRate(id=_require(raw, 'id', where), tax=_require(raw, 'tax', where),
                       rate=float(raw['rate']), span=parse_span(raw.get('effective'), where),
                       source=_require(raw, 'source', where),
                       verified=bool(raw.get('verified', True)),
                       delegated=bool(raw.get('delegated', False)),
                       note=str(raw.get('note', '')))

    @staticmethod
    def _local(raw, where) -> LocalPolicy:
        """读地方政策: 处理方式只认 `halve` / `exempt` / `rate`, 指定税率必须给值

        :param raw: 原始条目
        :param where: 出处, 用在报错信息里
        :return: 地方政策
        :raises ContractError: 处理方式不认识, 或指定税率没给值
        """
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
        """读票种: 把原始条目转成 `DocKind`

        :param raw: 原始条目
        :param i: 序号, 用在报错信息里
        :return: 票种
        """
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
        """按日与行业取制度: 同期可并存多套分行业制度, 行业不符不算命中

        :param day: 判定日
        :param industry: 行业
        :return: 该日生效的制度
        :raises ContractError: 区间空洞, 或命中的制度都限定了别的行业
        """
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
        """取当日科目表: 同一编码可在制度内分段更名, 这里按区间过滤

        `accounting_regime` 是准则口径, 与制度时间轴正交。

        :param day: 判定日
        :param accounting_regime: 准则口径; `None` 与 `cas` 等价
        :param industry: 行业
        :return: 该日生效的科目列表
        :raises ContractError: 该准则的科目表尚未收录 / 该准则在该日尚未施行 / 行业与制度不符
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
        """取全部科目记录: 含同一编码的多个时段, 供契约校验用

        :return: 科目列表
        """
        return [a for accounts in self._coa.values() for a in accounts]

    def coa_of(self, regime_id: str) -> List[Account]:
        """取制度科目表: 某个制度版本的整张表, 不按日过滤

        :param regime_id: 制度代号
        :return: 科目列表
        """
        return list(self._coa[regime_id])

    def account(self, day: date, code: str) -> Account:
        """取科目: 某日某个编码对应的科目

        :param day: 判定日
        :param code: 科目编码
        :return: 科目
        :raises ContractError: 当期科目表里没有该编码
        """
        for acc in self.coa(day):
            if acc.code == code:
                return acc
        raise ContractError('科目 %s 在 %s 不适用(当期科目表无此编码)' % (code, day))

    def key_of(self, day: date, code: str) -> str:
        """取身份: 编码换身份, 支持别名

        :param day: 判定日
        :param code: 科目编码
        :return: 科目身份 key
        """
        return resolve_key(self.coa(day), code, day)

    def code_of(self, day: date, key: str) -> str:
        """取编码: 身份换当期编码

        :param day: 判定日
        :param key: 科目身份
        :return: 科目编码
        """
        return code_for(self.coa(day), key, day)

    def find(self, day: date, text: str) -> list:
        """查科目: 按名称 / 关键字 / 编码找, 可能多命中

        :param day: 判定日
        :param text: 检索词
        :return: 命中的科目列表
        """
        return find_by_name(self.coa(day), text, day)

    def tax(self, day: date, tax: str = 'vat', region: str | None = None) -> EffectiveTax:
        """取税率: 全国法定税率叠加地方执行口径

        地方只能改 `delegated` 税目; 试图调整增值税这类中央 / 共享税直接报错。

        :param day: 判定日
        :param tax: 税种, 缺省为 `vat`
        :param region: 行政区划代码; `None` 表示只要全国口径
        :return: 叠加后的实际税负与命中的政策链
        :raises ContractError: 该税种在该日无生效税率, 或地方政策越权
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
        """取票种: 该票种在某日必须存在

        :param day: 判定日
        :param kind_id: 票种代号
        :return: 票种
        :raises ContractError: 未知票种或该日无此票种
        """
        for doc in self.doc_kinds:
            if doc.id == kind_id:
                return resolve_dated([doc], day, '票种:%s' % kind_id)
        raise ContractError('未知票种: %s' % kind_id)

    def later_accounts(self, day: date) -> Dict[str, Account]:
        """取后出科目: 某日之后才出现的科目, 用于生成当期禁用清单

        :param day: 判定日
        :return: 编码到科目的字典
        """
        now = {a.code for a in self.coa(day)}
        later: Dict[str, Account] = {}
        for regime in self.regimes:
            if regime.span.start > day:
                for acc in self._coa[regime.id]:
                    if acc.code not in now:
                        later.setdefault(acc.code, acc)
        return later
