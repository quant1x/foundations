# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""多主体: 同一套契约, 各自一本账。

每个主体有自己的属地(决定地方税政)、自己的建账资本与凭证; 合并报表先把各主体的试算
折成列报币种再相加, 内部往来在合并试算层对冲为零, 内部交易与未实现利润在报表口径
逐笔抵销 —— 两者分工见 DESIGN §13。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Sequence

from mpr.yaml import loads

from .assets import load_assets
from .contracts import Book
from .documents import Document, money
from .importer import Importer
from .ledger import Ledger, Line
from .opening import import_opening, load_opening
from .period import close_all, open_books
from .rules import RuleBook

ENTITIES_PATH = Path(__file__).parent / 'data' / 'entities.yaml'


@dataclass(frozen=True)
class Entity:
    """会计主体(Accounting Entity): 一本账簿, 两种货币口径。

    - 法定货币(statutory): 注册地法定货币, 账簿与申报按它记, 财税合规口径;
    - 管理货币(management): 内部报表/运营口径, 可另行约定, 只影响内部报告, 不改账簿。
    """
    id: str
    name: str
    region: str
    capital: Decimal
    jurisdiction: str = 'CN'           # 注册地: CN / HK / GH / US
    management_currency: str = ''      # 内部报表币种; 空表示同法定货币
    listed: bool = False               # 是否上市公司(兼容字段)
    listing: str = ''                  # listed_abroad / listed_domestic / non_listed
    regions: tuple = ()                # ((region, Span), ...) 属地沿革; 空则用 region
    adoption: str = ''                 # 新准则执行状态: a1(未执行) / a2(已执行) / partial

    @property
    def statutory_currency(self) -> str:
        """取法定货币: 注册地的法定货币

        :return: 货币代码
        """
        from .jurisdiction import statutory_currency
        return statutory_currency(self.jurisdiction)

    @property
    def currency(self) -> str:
        """取账簿币种: 账簿口径即注册地法定货币

        :return: 货币代码
        """
        return self.statutory_currency

    @property
    def reporting_currency(self) -> str:
        """取报告币种: 内部报告口径, 未约定时同法定货币

        :return: 货币代码
        """
        return self.management_currency or self.statutory_currency

    def region_on(self, day):
        """取属地: 按日期沿革选属地, 无沿革记录时回落到单一 region

        :param day: 判定日
        :return: 该日属地代号
        """
        for region, span in self.regions:
            if span.covers(day):
                return region
        return self.region

    @property
    def listing_scope(self) -> str:
        """取适用范围: 境外上市 / 境内上市 / 非上市

        :return: `listed_abroad` / `listed_domestic` / `non_listed` 之一
        """
        if self.listing:
            return self.listing
        return 'listed_domestic' if self.listed else 'non_listed' 


def load_entities(path: Path = ENTITIES_PATH) -> List[Entity]:
    """读主体: 校验注册地已登记、管理币种在汇率表或注册地表内

    :param path: 主体文件路径
    :return: 主体列表
    :raises ValueError: 管理货币既不在汇率表也不在注册地表内
    """
    from .jurisdiction import statutory_currency

    from .fx import FxBook

    raw = loads(Path(path).read_text(encoding='utf-8')).value or []
    known = set(FxBook.load().currencies())
    known |= {statutory_currency(j.code) for j in _jurisdictions()}
    out = []
    for r in raw:
        code = str(r.get('jurisdiction', 'CN'))
        statutory_currency(code)                       # 注册地必须已登记
        management = str(r.get('management_currency') or '')
        if management and management not in known:
            raise ValueError('主体 %s 的管理货币 %s 不在汇率表/注册地表内'
                             % (r.get('id'), management))
        spans = []
        for item in r.get('regions') or ():
            from .asof import parse_span
            spans.append((str(item['region']), parse_span(item.get('effective'),
                                                          'entity:%s' % r['id'])))
        out.append(Entity(id=str(r['id']), name=str(r['name']), region=str(r['region']),
                          capital=money(r['capital']), jurisdiction=code,
                          management_currency=management, listed=bool(r.get('listed', False)),
                          listing=str(r.get('listing', '')), regions=tuple(spans),
                          adoption=str(r.get('adoption', ''))))
    return out


def _jurisdictions():
    """读注册地: 转发到 `load_jurisdictions`

    :return: 注册地列表
    """
    from .jurisdiction import load_jurisdictions
    return load_jurisdictions()


def build_ledgers(book: Book, rules: RuleBook, docs: Sequence[Document], flows=None,
                  entities: Sequence[Entity] | None = None, fx=None) -> Dict[str, Ledger]:
    """按主体分账: 建账、导入、结转, 地方口径取各自 region

    账套要推到全部业务的最晚日期: 没有本期业务的主体也要走完制度迁移与年结, 否则一笔 2026 报表里还挂着 2001 制度的科目。

    :param book: 账套
    :param rules: 规则集
    :param docs: 全量单据
    :param flows: `(合同列表, 付款列表)`
    :param entities: 主体; `None` 表示现读
    :param fx: 汇率册
    :return: 主体代号到账簿的字典
    """
    entities = entities or load_entities()
    from .lifecycle import load_lifecycles
    from .profile import load_profiles
    lifecycles = load_lifecycles()
    profiles = load_profiles()
    # 账套要推到全部业务的最晚日期: 没有本期业务的主体也要走完制度迁移与年结,
    # 否则一笔 2026 报表里还挂着 2001 制度的科目(如 3101), 权益整块读不出来
    until = max((doc.issued for doc in docs), default=None)
    out: Dict[str, Ledger] = {}
    for entity in entities:
        ledger = Ledger()
        ledger.currency = entity.currency
        ledger.org = entity.id
        ledger.profile_eras = profiles.get(entity.id, ())
        ledger.management_currency = entity.reporting_currency
        ledger.listed = entity.listed
        ledger.listing = entity.listing_scope
        ledger.adoption = entity.adoption
        owned = [d for d in docs if d.entity == entity.id]
        # 合同、付款、固定资产都按主体隔离, 不能跨账套引用;
        # 内部合同两边各执一份, 对方主体也要能看到(净投资标记必须两边一致)
        contract_rows, payment_rows = flows if flows else ([], [])
        scoped_flows = ([c for c in contract_rows
                         if getattr(c, 'org', '') == entity.id
                         or getattr(c, 'counterparty_entity', '') == entity.id],
                        [p for p in payment_rows if getattr(p, 'org', '') == entity.id])
        groups = {}
        for doc in owned:
            groups.setdefault(entity.region_on(doc.issued), []).append(doc)
        for region, batch in groups.items():
            Importer(book, rules, ledger, region=region, flows=scoped_flows, fx=fx,
                     currency=entity.currency, org=entity.id,
                     lifecycle=lifecycles.get(entity.id)).import_batch(batch)
        opening_day, opening_lines = load_opening(entity.id)
        if opening_lines:
            if opening_day is None:  # 期初文件有明细却没有起始日
                raise ValueError('%s 的期初明细缺少 as_of' % entity.id)
            import_opening(book, ledger, opening_day, opening_lines, '存量账科目余额表')
        elif owned:
            open_books(book, ledger, min(d.issued for d in owned), entity.capital)
        close_all(book, ledger, rules=rules, flows=scoped_flows, fx=fx,
                  currency=entity.currency, assets=load_assets(org=entity.id),
                  region_of=entity.region_on, until=until)
        out[entity.id] = ledger
    return out


INTERNAL_SUB = '内部往来'
NET_INVESTMENT = '净投资'          # Line.aux 标记: 该内部往来构成对境外经营的净投资
TAX_ASSET = '留抵税额'             # 合并时按主体拆出的应交税费借方净额, 不与其他主体对冲


def internal_balances(ledgers: Dict[str, Ledger]) -> Dict[str, Decimal]:
    """取内部往来净额: 按主体汇总, 应收为正、应付为负

    :param ledgers: 各主体账簿
    :return: 主体代号到净额的字典
    """
    out: Dict[str, Decimal] = {}
    for entity_id, ledger in ledgers.items():
        total = sum((amount for (code, sub), amount in ledger.trial_balance().items()
                     if sub == INTERNAL_SUB), Decimal('0.00'))
        out[entity_id] = total
    return out


def _net_investment_balance(ledger: Ledger, as_of: date | None = None) -> Decimal:
    """取净投资余额: 内部往来里打了净投资标记的部分

    :param ledger: 账簿
    :param as_of: 截止日; `None` 表示不限
    :return: 净额
    """
    return sum((line.amount for voucher in ledger.vouchers
                if as_of is None or voucher.date <= as_of
                for line in voucher.lines
                if line.sub == INTERNAL_SUB and NET_INVESTMENT in line.aux),
               Decimal('0.00'))


def net_investment_balances(ledgers: Dict[str, Ledger]) -> Dict[str, Decimal]:
    """取各主体净投资: 本位币计, 用于合并时分流折算差额

    :param ledgers: 各主体账簿
    :return: 主体代号到净额的字典
    """
    return {entity_id: _net_investment_balance(ledger) for entity_id, ledger in ledgers.items()}


def internal_fx_split(ledgers: Dict[str, Ledger], day: date, fx,
                      target: str = 'CNY') -> tuple[Decimal, Decimal]:
    """拆折算差额: 某日内部往来的折算差按性质分成 (净投资, 普通往来), 已折到 `target`

    内部往来是货币性项目, 按期末日即期折算即可, 不必把整本账都折一遍 —— 合并利润表要按期间算三次差额, 这里只碰内部往来科目, 成本与主体数成正比而不与科目数。

    :param ledgers: 各主体账簿
    :param day: 折算日
    :param fx: 汇率册
    :param target: 列报币种
    :return: `(净投资折算差, 普通往来折算差)`
    """
    from .translation import close_rate

    total = ni = Decimal('0.00')
    for ledger in ledgers.values():
        source = getattr(ledger, 'currency', 'CNY')
        rate = Decimal(1) if source == target else close_rate(fx, day, source, target)
        balances = ledger.trial_balance(day)
        total += rate * sum((amount for (code, sub), amount in balances.items()
                             if sub == INTERNAL_SUB), Decimal('0.00'))
        ni += rate * _net_investment_balance(ledger, day)
    return money(ni), money(total - ni)


def consolidated(ledgers: Dict[str, Ledger], book: Book | None = None, day: date | None = None,
                 fx=None, target: str = 'CNY') -> Dict[tuple, Decimal]:
    """合并试算: 各主体先折成本位币再逐科目相加, 内部往来对冲为零

    :param ledgers: 各主体账簿
    :param book: 账套; 涉及外币时必需
    :param day: 报表日; 涉及外币时必需
    :param fx: 汇率册; 涉及外币时必需
    :param target: 列报币种
    :return: (科目, 明细) 到金额的合并试算
    :raises ValueError: 涉及不同本位币却没给 book / day / fx, 或内部往来未轧平
    """
    from .translation import OCI_FX, translate_balances

    foreign = {getattr(l, 'currency', 'CNY') for l in ledgers.values()} - {target}
    if foreign and (book is None or day is None or fx is None):
        raise ValueError('合并涉及不同记账本位币(%s), 需提供 book/day/fx 做报表折算'
                         % ', '.join(sorted(foreign)))
    def balances_of(ledger: Ledger) -> Dict[tuple, Decimal]:
        """取余额: 给 `day` 就按那一天取; 外币主体先做报表折算

        :param ledger: 账簿
        :return: (科目, 明细) 到金额
        """
        if not foreign:
            return ledger.trial_balance(day)
        assert book is not None and day is not None and fx is not None  # 上面已保证
        return translate_balances(book, ledger, day, fx, target)[0]

    total: Dict[tuple, Decimal] = {}
    # 应交税费按主体先轧差: 借方净额是该主体的留抵资产, 不能与别的主体应交负债对冲
    tax_codes = ({a.code for a in book.coa(day) if '应交税费' in a.name or '应交税金' in a.name}
                 if book is not None and day is not None else {'2221', '2171'})
    for ledger in ledgers.values():
        balances = balances_of(ledger)
        tax = sum((v for (code, _), v in balances.items() if code in tax_codes),
                  Decimal('0.00'))
        for (code, sub), amount in balances.items():
            key = ((code, TAX_ASSET) if tax > 0 and code in tax_codes else (code, sub))
            total[key] = total.get(key, Decimal('0.00')) + amount

    internal = [amount for (code, sub), amount in total.items() if sub == INTERNAL_SUB]
    offset = sum(internal, Decimal('0.00'))
    if offset != 0:
        if not foreign:
            raise ValueError('内部往来未轧平: %s, 说明两主体记账金额不一致' % offset)
        assert book is not None and day is not None and fx is not None  # 上面已保证
        # 差额按性质分流: 净投资进 OCI(IAS 21.45), 普通往来进损益(期末已结转利润分配)
        ni, _ = internal_fx_split(ledgers, day, fx, target)
        ordinary = offset - ni
        # 抵消后账上少了一笔内部资产/负债, 差额要补到权益侧才平: 补的数就是 offset 本身
        if ni != 0:
            total[OCI_FX] = total.get(OCI_FX, Decimal('0.00')) + ni
        if ordinary != 0:
            retained = next(acc.code for acc in book.coa(day) if acc.name == '利润分配')
            key = (retained, '内部往来折算差额')
            total[key] = total.get(key, Decimal('0.00')) + ordinary
    # 抵消: 内部往来按科目对冲(应收在借方、应付在贷方), 合计为零
    for (code, sub) in list(total):
        if sub == INTERNAL_SUB:
            total[(code, sub)] = Decimal('0.00')
    return total


def eliminations(book: Book, docs: Sequence[Document], day: date,
                 ledgers: Dict[str, Ledger] | None = None) -> tuple[List[Line], Decimal]:
    """内部交易抵消: 抵消收入成本, 并按买方期末结存比例冲回未实现利润

    结存比例 = min(1, 买方期末存货余额 ÷ 本期内部购入净额); 不给 `ledgers` 时退回「全额仍在存货中」的保守假设。

    :param book: 账套
    :param docs: 单据
    :param day: 报表日
    :param ledgers: 各主体账簿; `None` 表示按全额冲回
    :return: `(抵消分录, 未实现利润)`
    """
    from .ledger import Line as _Line

    revenue = next(a.code for a in book.coa(day) if a.name == '主营业务收入')
    cost = next(a.code for a in book.coa(day) if a.name == '主营业务成本')
    inventory = next(a.code for a in book.coa(day) if a.name in ('库存商品',))
    lines: List[_Line] = []
    unrealized = Decimal('0.00')

    # 买方期末结存比例: 拿不到账套就按 1(全部仍在存货中)处理
    staying: Dict[str, Decimal] = {}
    if ledgers:
        bought: Dict[str, Decimal] = {}
        for doc in docs:
            if doc.event == 'internal_sale' and doc.counterparty:
                bought[doc.counterparty] = bought.get(doc.counterparty,
                                                      Decimal('0.00')) + doc.net
        for buyer, net in bought.items():
            if buyer not in ledgers or net <= 0:
                continue
            balance = ledgers[buyer].balance_of(inventory, day)
            staying[buyer] = max(Decimal('0.00'), min(Decimal(1), balance / net))

    for doc in docs:
        if doc.event != 'internal_sale':
            continue
        net = doc.net
        lines += [_Line(revenue, net, '内部交易抵消'),
                  _Line(cost, -net, '内部交易抵消')]
        gain = net - doc.cost
        if gain > 0:
            kept = staying.get(doc.counterparty, Decimal(1))
            unrealized_gain = money(gain * kept)
            if unrealized_gain:
                lines += [_Line(cost, unrealized_gain, '未实现利润抵消'),
                          _Line(inventory, -unrealized_gain, '未实现利润抵消')]
                unrealized += unrealized_gain
    return lines, unrealized


def consolidated_summary(book: Book, ledgers: Dict[str, Ledger], docs: Sequence[Document],
                         day: date, fx=None, presentation: str = 'CNY') -> dict:
    """合并口径数字: 各主体报表相加, 再扣内部交易与未实现利润

    账簿已结转, 损益科目余额为零, 所以抵消只能落在报表口径, 不再做试算平衡层面的抵消分录。

    :param book: 账套
    :param ledgers: 各主体账簿
    :param docs: 单据
    :param day: 报表日
    :param fx: 汇率册
    :param presentation: 列报币种
    :return: 收入、成本、存货、利润、未实现利润等口径的数字
    :raises ValueError: 涉及不同本位币却没给汇率册
    """
    from .reports import balance_sheet, income_statement
    from .translation import average_rate, close_rate, translate_balances

    foreign = {getattr(l, 'currency', 'CNY') for l in ledgers.values()} - {presentation}
    if foreign and fx is None:
        raise ValueError('合并涉及不同记账本位币(%s), 需要汇率表(fx)做报表折算'
                         % ', '.join(sorted(foreign)))

    revenue = cost = inventory = profit = reserve = Decimal('0.00')
    for ledger in ledgers.values():
        source = getattr(ledger, 'currency', 'CNY')
        avg = average_rate(fx, day.year, day.month, source, presentation) if foreign else Decimal(1)
        closing = close_rate(fx, day, source, presentation) if foreign else Decimal(1)
        income = income_statement(book, ledger, day.year, day.month)
        for section, rows in income.sections:
            if section != '本年累计':
                continue
            for row in rows:
                if row.label in ('营业收入', '主营业务收入'):
                    revenue += money(row.amount * avg)
                elif row.label in ('营业成本', '主营业务成本'):
                    cost += money(row.amount * avg)
        profit += money(dict((r.label, r.amount) for r in income.totals)['净利润(本年累计)'] * avg)
        sheet = balance_sheet(book, ledger, day)
        for section, rows in sheet.sections:
            if section == '资产':
                inventory += money(sum((r.amount for r in rows if '库存商品' in r.label),
                                       Decimal('0.00')) * closing)
        if foreign:
            reserve += translate_balances(book, ledger, day, fx, presentation)[1]

    lines, unrealized = eliminations(book, docs, day, ledgers)
    internal_net = sum((d.net for d in docs if d.event == 'internal_sale'), Decimal('0.00'))
    return {
        'revenue': money(revenue - internal_net),
        'cost': money(cost - internal_net + unrealized),
        'inventory': money(inventory - unrealized),
        'profit': money(profit - unrealized),
        'unrealized': money(unrealized),
        'internal_net': money(internal_net),
        'translation_reserve': money(reserve),
        'balanced': sum((line.amount for line in lines), Decimal('0.00')) == 0,
    }


def summary(ledgers: Dict[str, Ledger]) -> List[str]:
    """摘要: 逐主体给出凭证张数与借贷合计, 末行给合并合计

    :param ledgers: 各主体账簿
    :return: 摘要行列表
    """
    lines = []
    for entity_id, ledger in ledgers.items():
        debit, credit = ledger.total()
        internal = internal_balances({entity_id: ledger})[entity_id]
        lines.append('%s 凭证 %d 张, 借 %s / 贷 %s, 内部往来 %s'
                     % (entity_id, len(ledger.vouchers), debit, credit, internal))
    debit = sum((ledger.total()[0] for ledger in ledgers.values()), Decimal('0.00'))
    credit = sum((ledger.total()[1] for ledger in ledgers.values()), Decimal('0.00'))
    lines.append('合并 借 %s / 贷 %s  %s' % (debit, credit, '平衡' if debit == credit else '不平'))
    return lines


def main() -> int:
    """跑一遍: 建全部主体的账簿并打印摘要

    :return: 退出码
    """
    from .documents import load_documents
    from .flows import load_flows
    from .importer import FIXTURE

    book, rules, flows = Book.load(), RuleBook.load(), load_flows()
    ledgers = build_ledgers(book, rules, load_documents(FIXTURE), flows)
    for line in summary(ledgers):
        print(line)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
