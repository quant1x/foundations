# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""持有待售的非流动资产与处置组: 分类、减值与折旧停止。

范围: 单项非流动资产(固定资产)**和含负债的处置组**。处置组的边界不是靠猜的 ——
账上每一笔资产、负债都带辅助核算 `sub`, 处置组就是"同一 `sub` 标记的一组资源与义务":
资产转入 `1481 持有待售资产`, 负债转入 `2245 持有待售负债`。没有该标记的余额不参与分类,
损益与所有者权益不得打组标记(损益要先结转), 现金及现金等价物也不转入待售科目。

三条规则:
- 分类日必须是月末, 且**先计提当月折旧再重分类**(重分类用含本月的累计折旧);
- 划分为持有待售的当月仍计提折旧, **次月起停止**(与固定资产"当月减少当月照提"一致);
- 按账面价值转入 `1481 持有待售资产`, 同时冲销 `1601 固定资产` 与 `1602 累计折旧`;
- 账面价值高于"公允价值 − 出售费用"的, 差额计入 `6701 资产减值损失`, 贷记
  `1482 持有待售资产减值准备`; 不低于则不确认;
- 后续公允价值回升可转回减值, 上限是已计提的 1482 余额(持有待售期间不计提折旧,
  所以余额本身就是"假定不划分时应有的账面价值"上限);
- 出售时冲销 1481/1482(处置组还要冲 2245), 差额进处置损益(有 `6115 资产处置损益`
  用它, 2007 前退回营业外收支);
- 不再满足条件时转回固定资产: 按"假定从未划分"的金额计量 —— 重分类回 1601/1602,
  持有期间的折旧一次性补提, 已计提的减值随分类转回一并冲掉, 各项走各自的损益科目。

分类日必须是月末: 否则折旧停在哪个月、减值与折旧的先后都说不清。是否满足 CAS 42 的
划分条件(可立即出售、决议、确定购买承诺、一年内完成)由决议与协议举证, 系统不反推。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import List, Sequence

from .asof import ContractError
from .assets import FixedAsset
from .contracts import Book
from .documents import money
from .ledger import Ledger, Line, Voucher
from .notes import accumulated_of

ASSET_ACCOUNT = '1481'          # 持有待售资产
IMPAIRMENT_ACCOUNT = '1482'     # 持有待售资产减值准备
LIABILITY_ACCOUNT = '2245'      # 持有待售负债
FIXED_ACCOUNT = '1601'
ACCUMULATED_ACCOUNT = '1602'
LOSS_ACCOUNT = '6701'
CASH_ACCOUNTS = ('1001', '1002', '1012')


@dataclass(frozen=True)
class HeldAsset:
    """一项待分类资产及其可收回净额; 公允价值与出售费用必须成对给出。"""
    asset: FixedAsset
    fair_value: Decimal
    costs_to_sell: Decimal = Decimal('0.00')

    @property
    def net_recoverable(self) -> Decimal:
        """取可收回净额: 公允价值减出售费用

        :return: 可收回净额
        """
        return self.fair_value - self.costs_to_sell


def _require_account(book: Book, ledger: Ledger, day: date, code: str) -> None:
    """校验科目: 该科目在该日必须已在用

    :param book: 账套
    :param ledger: 账簿
    :param day: 判定日
    :param code: 科目编码
    :raises ContractError: 该科目在该日尚未施行
    """
    if not any(a.code == code for a in ledger.coa(book, day)):
        raise ContractError('%s 在 %s 尚未施行, 不能划分为持有待售' % (code, day))


def _carrying(asset: FixedAsset, day: date) -> Decimal:
    """算账面价值: 原值减累计折旧, 并挡住已处置或未启用的资产

    :param asset: 固定资产卡片
    :param day: 判定日
    :return: 账面价值
    :raises ContractError: 资产已处置或尚未启用
    """
    if asset.disposed and asset.disposed <= day:
        raise ContractError('%s 已于 %s 处置, 不能再划分为持有待售'
                            % (asset.id, asset.disposed))
    if asset.start > day:
        raise ContractError('%s 在 %s 尚未启用' % (asset.id, day))
    return asset.cost - accumulated_of(asset, day)


def classify(book: Book, ledger: Ledger, day: date,
             items: Sequence[HeldAsset], evidence: str = '') -> List[Voucher]:
    """划分单项资产: 重分类加必要减值, 返回生成的凭证

    幂等: 同一资产在同一分类日只生成一次, 已入账的跳过。`evidence` 写进凭证来源, 决议或协议编号不留空。

    :param book: 账套
    :param ledger: 账簿
    :param day: 分类日, 必须是月末
    :param items: 待分类资产
    :param evidence: 举证
    :return: 生成的凭证
    :raises ContractError: 分类日不是月末 / 待售科目尚未施行 / 资产不属于本账套 / 当月折旧未计提
    """
    if day.day != _month_end(day).day:
        raise ContractError('持有待售分类日应为月末, 实为 %s' % day)
    _require_account(book, ledger, day, ASSET_ACCOUNT)
    _require_account(book, ledger, day, IMPAIRMENT_ACCOUNT)
    stamp = day.strftime('%Y%m%d')
    out: List[Voucher] = []
    for item in items:
        asset = item.asset
        if asset.org and getattr(ledger, 'org', '') and asset.org != ledger.org:
            raise ContractError('%s 属于 %s, 不在账套 %s' % (asset.id, asset.org, ledger.org))
        carrying = _carrying(asset, day)
        accumulated = accumulated_of(asset, day)
        # 重分类要用"含本月"的累计折旧; 本月折旧还没入账就重分类, 1602 会被多冲一次
        if asset.monthly_at(day.year, day.month) > 0                 and not ledger.submitted('DEP-%04d%02d' % (day.year, day.month)):
            raise ContractError('先计提 %d-%02d 折旧, 再划分为持有待售'
                                % (day.year, day.month))
        reclass_id = 'HFS-%s-%s' % (asset.id, stamp)
        if not ledger.submitted(reclass_id):
            voucher = Voucher(no='待售-%s-%s' % (asset.id, stamp), doc_id=reclass_id,
                              date=day, memo='划分为持有待售: %s' % asset.name,
                              lines=(Line(ASSET_ACCOUNT, carrying, asset.id),
                                     Line(ACCUMULATED_ACCOUNT, accumulated, asset.id),
                                     Line(FIXED_ACCOUNT, -asset.cost, asset.id)),
                              source='企业会计准则第42号(2017) 第十三条/第二十三条'
                                     + ('; 举证: %s' % evidence if evidence else ''))
            ledger.post(voucher)
            out.append(voucher)
        net = item.net_recoverable
        if net < carrying:
            loss = carrying - net
            impair_id = 'HFS-IMP-%s-%s' % (asset.id, stamp)
            if not ledger.submitted(impair_id):
                voucher = Voucher(no='待售减-%s-%s' % (asset.id, stamp), doc_id=impair_id,
                                  date=day, memo='持有待售减值: %s' % asset.name,
                                  lines=(Line(LOSS_ACCOUNT, loss, '持有待售减值'),
                                         Line(IMPAIRMENT_ACCOUNT, -loss, asset.id)),
                                  source='企业会计准则第42号(2017) 第十三条'
                                         + ('; 举证: %s' % evidence if evidence else ''))
                ledger.post(voucher)
                out.append(voucher)
    return out


def holding(ledger: Ledger, asset_id: str, day: date) -> tuple[Decimal, Decimal]:
    """取持有待售余额: 该资产在待售科目上的原账面价值与已计提减值, 都按正数返回

    :param ledger: 账簿
    :param asset_id: 资产卡片号
    :param day: 判定日
    :return: `(原账面价值, 已计提减值)`
    """
    carrying, impairment = Decimal('0.00'), Decimal('0.00')
    for (code, sub), amount in ledger.trial_balance(day).items():
        if sub != asset_id:
            continue
        if code == ASSET_ACCOUNT:
            carrying += amount
        elif code == IMPAIRMENT_ACCOUNT:
            impairment -= amount
    return money(carrying), money(impairment)


def unclassify(book: Book, ledger: Ledger, day: date, asset: FixedAsset,
               rules=None, evidence: str = '') -> List[Voucher]:
    """转回固定资产: 按「假定从未划分」的金额补提折旧并转回减值

    CAS 42: 应当假定不划分为持有待售类别情况下本应确认的折旧与减值进行计量, 差额计入当期损益。持有待售期间没提的折旧在这里一次性补上; 已计提的减值随分类转回一并冲掉, 两者各走自己的损益科目, 不混成一张轧差凭证。

    :param book: 账套
    :param ledger: 账簿
    :param day: 转回日
    :param asset: 固定资产卡片
    :param rules: 规则集; `None` 表示现读
    :param evidence: 举证
    :return: 生成的凭证
    :raises ContractError: 该资产不在持有待售科目上
    """
    asset_id = asset.id
    carrying, impairment = holding(ledger, asset_id, day)
    if carrying == 0:
        raise ContractError('%s 不在持有待售科目上, 不能转回"持有待售"之外' % asset_id)
    stamp = day.strftime('%Y%m%d')
    out: List[Voucher] = []

    accumulated = accumulated_of(asset, day)
    at_classify = asset.cost - carrying
    held_dep = money(accumulated - at_classify)

    move_id = 'HFS-BACK-%s-%s' % (asset_id, stamp)
    if not ledger.submitted(move_id):
        voucher = Voucher(no='待售转回固-%s-%s' % (asset_id, stamp), doc_id=move_id,
                          date=day, memo='不再划分为持有待售: %s' % asset.name,
                          lines=(Line(FIXED_ACCOUNT, asset.cost, asset_id),
                                 Line(ACCUMULATED_ACCOUNT, -at_classify, asset_id),
                                 Line(ASSET_ACCOUNT, -carrying, asset_id)),
                          source='企业会计准则第42号(2017) 第九条'
                                 + ('; 举证: %s' % evidence if evidence else ''))
        ledger.post(voucher)
        out.append(voucher)

    if held_dep:
        dep_id = 'HFS-BACK-DEP-%s-%s' % (asset_id, stamp)
        if not ledger.submitted(dep_id):
            if rules is None:
                from .rules import RuleBook
                rules = RuleBook.load()
            expense = rules.of('depreciation').era(day).accounts['expense']
            voucher = Voucher(no='待售补折-%s-%s' % (asset_id, stamp), doc_id=dep_id,
                              date=day, memo='补提持有待售期间折旧: %s' % asset.name,
                              lines=(Line(expense, held_dep, '补提折旧'),
                                     Line(ACCUMULATED_ACCOUNT, -held_dep, asset_id)),
                              source='企业会计准则第42号(2017) 第九条')
            ledger.post(voucher)
            out.append(voucher)

    if impairment:
        back_id = 'HFS-BACK-IMP-%s-%s' % (asset_id, stamp)
        if not ledger.submitted(back_id):
            voucher = Voucher(no='待售转回减-%s-%s' % (asset_id, stamp), doc_id=back_id,
                              date=day, memo='转回持有待售减值: %s' % asset.name,
                              lines=(Line(IMPAIRMENT_ACCOUNT, impairment, asset_id),
                                     Line(LOSS_ACCOUNT, -impairment, '持有待售减值转回')),
                              source='企业会计准则第42号(2017) 第九条')
            ledger.post(voucher)
            out.append(voucher)
    return out


def _disposal_accounts(book: Book, ledger: Ledger, day: date) -> tuple[str, str]:
    """取处置损益科目: 有 6115「资产处置损益」就用它, 2007 年前退回营业外收支

    科目名是「损益」(财政部会计司 2018-03-14 解读), 利润表行名才是「资产处置收益」。

    :param book: 账套
    :param ledger: 账簿
    :param day: 判定日
    :return: `(收益科目, 损失科目)`
    :raises ContractError: 科目表缺处置损益科目
    """
    names = {a.name: a.code for a in ledger.coa(book, day)}
    gain = names.get('资产处置损益') or names.get('营业外收入')
    loss = names.get('资产处置损失') or names.get('资产处置损益') \
        or names.get('营业外支出')
    if not gain or not loss:
        raise ContractError('科目表缺处置损益科目, 无法确认持有待售处置损益')
    return gain, loss


def revalue(book: Book, ledger: Ledger, day: date, asset_id: str,
            fair_value: Decimal, costs_to_sell: Decimal = Decimal('0.00'),
            evidence: str = '') -> Voucher | None:
    """重估: 持有待售期间公允价值回升时转回减值, 不超过已计提额

    持有待售期间不再计提折旧, 所以原账面价值就是 1481 的余额, 转回上限因此是已计提的 1482 余额, 不需要另存分类日快照。

    :param book: 账套
    :param ledger: 账簿
    :param day: 重估日, 必须是月末
    :param asset_id: 资产卡片号
    :param fair_value: 公允价值
    :param costs_to_sell: 出售费用
    :param evidence: 举证
    :return: 转回凭证; 无需转回或已入账时为 `None`
    :raises ContractError: 重估日不是月末, 或该资产不在持有待售科目上
    """
    if day.day != _month_end(day).day:
        raise ContractError('持有待售重估日应为月末, 实为 %s' % day)
    carrying, impairment = holding(ledger, asset_id, day)
    if carrying == 0:
        raise ContractError('%s 不在持有待售科目上, 不能重估' % asset_id)
    net = fair_value - costs_to_sell
    rise = net - (carrying - impairment)
    if rise <= 0 or impairment == 0:
        return None
    reverse = min(rise, impairment)
    stamp = day.strftime('%Y%m%d')
    doc_id = 'HFS-REV-%s-%s' % (asset_id, stamp)
    if ledger.submitted(doc_id):
        return None
    voucher = Voucher(no='待售转回-%s-%s' % (asset_id, stamp), doc_id=doc_id,
                      date=day, memo='持有待售减值转回: %s' % asset_id,
                      lines=(Line(IMPAIRMENT_ACCOUNT, reverse, asset_id),
                             Line(LOSS_ACCOUNT, -reverse, '持有待售减值转回')),
                      source='企业会计准则第42号(2017) 第十六条'
                             + ('; 举证: %s' % evidence if evidence else ''))
    ledger.post(voucher)
    return voucher


def sell(book: Book, ledger: Ledger, day: date, asset_id: str,
         proceeds: Decimal, evidence: str = '') -> Voucher | None:
    """出售单项: 冲销 1481 与 1482, 差额进处置损益

    同一天重放不重复入账。

    :param book: 账套
    :param ledger: 账簿
    :param day: 出售日
    :param asset_id: 资产卡片号
    :param proceeds: 出售价款
    :param evidence: 举证
    :return: 出售凭证; 已入账时为 `None`
    :raises ContractError: 该资产不在持有待售科目上
    """
    stamp = day.strftime('%Y%m%d')
    doc_id = 'HFS-SELL-%s-%s' % (asset_id, stamp)
    if ledger.submitted(doc_id):
        return None
    carrying, impairment = holding(ledger, asset_id, day)
    if carrying == 0:
        raise ContractError('%s 不在持有待售科目上, 不能出售' % asset_id)
    gain_account, loss_account = _disposal_accounts(book, ledger, day)
    net = carrying - impairment
    result = money(proceeds - net)
    lines = [Line('1002', proceeds),
             Line(IMPAIRMENT_ACCOUNT, impairment, asset_id),
             Line(ASSET_ACCOUNT, -carrying, asset_id)]
    if result > 0:
        lines.append(Line(gain_account, -result, '持有待售处置'))
    elif result < 0:
        lines.append(Line(loss_account, -result, '持有待售处置'))
    voucher = Voucher(no='待售售出-%s-%s' % (asset_id, stamp), doc_id=doc_id,
                      date=day, memo='出售持有待售资产: %s' % asset_id,
                      lines=tuple(lines),
                      source='企业会计准则第42号(2017) 第十九条'
                             + ('; 举证: %s' % evidence if evidence else ''))
    ledger.post(voucher)
    return voucher


def group_tag(group_id: str) -> str:
    """拼组标记: 处置组的辅助核算标记

    用 aux 而不是 sub: sub 要留给资产卡片号, 停折旧靠它。

    :param group_id: 处置组代号
    :return: 辅助核算标记
    """
    return '处置组:%s' % group_id


def group_balances(book: Book, ledger: Ledger, day: date,
                   group_id: str) -> tuple[dict, dict]:
    """取组内余额: 按 (科目, 明细) 汇总组内资产与负债, 借方为正

    归集只认辅助核算标记: 资产是资源、负债是义务, 打同一个组标记就是一揽子转让, 不需要另建归属表。组内不得含现金、损益或权益 —— 那些不是随组转让的项目。

    :param book: 账套
    :param ledger: 账簿
    :param day: 截止日
    :param group_id: 处置组代号
    :return: `(资产, 负债)` 两个字典
    :raises ContractError: 组内含待售科目 / 现金 / 损益 / 权益, 科目不在当期科目表, 或组内无余额
    """
    tag = group_tag(group_id)
    accounts = {a.code: a for a in ledger.coa(book, day)}
    totals: dict = {}
    for voucher in ledger.vouchers:
        if voucher.date > day:
            continue
        for line in voucher.lines:
            if tag not in line.aux:
                continue
            key = (line.account, line.sub)
            totals[key] = totals.get(key, Decimal('0.00')) + line.amount

    assets, liabilities = {}, {}
    for (code, sub), amount in totals.items():
        if amount == 0:
            continue
        if code in (ASSET_ACCOUNT, IMPAIRMENT_ACCOUNT, LIABILITY_ACCOUNT):
            raise ContractError('处置组 %s 不能包含待售科目 %s' % (group_id, code))
        if code in CASH_ACCOUNTS:
            raise ContractError('处置组 %s 含现金及现金等价物 %s: 现金不转入待售科目'
                                % (group_id, code))
        account = accounts.get(code)
        if account is None:
            raise ContractError('处置组 %s 的科目 %s 不在当期科目表' % (group_id, code))
        if account.category == '资产':
            assets[(code, sub)] = amount
        elif account.category == '负债':
            liabilities[(code, sub)] = amount
        else:
            raise ContractError('处置组 %s 含 %s 类科目 %s: 损益先结转, 权益不入组'
                                % (group_id, account.category, code))
    if not assets and not liabilities:
        raise ContractError('处置组 %s 在 %s 没有任何带该标记的资产或负债'
                            % (group_id, day))
    return assets, liabilities


def group_holding(ledger: Ledger, group_id: str,
                  day: date) -> tuple[Decimal, Decimal, Decimal]:
    """取组内持有待售余额: 资产、负债与已计提减值, 资产与负债按正数返回

    :param ledger: 账簿
    :param group_id: 处置组代号
    :param day: 判定日
    :return: `(资产, 负债, 已计提减值)`
    """
    tag = group_tag(group_id)
    assets = liabilities = impairment = Decimal('0.00')
    for voucher in ledger.vouchers:
        if voucher.date > day:
            continue
        for line in voucher.lines:
            if tag not in line.aux:
                continue
            if line.account == ASSET_ACCOUNT:
                assets += line.amount
            elif line.account == LIABILITY_ACCOUNT:
                liabilities -= line.amount
            elif line.account == IMPAIRMENT_ACCOUNT:
                impairment -= line.amount
    return money(assets), money(liabilities), money(impairment)


def classify_group(book: Book, ledger: Ledger, day: date, group_id: str,
                   fair_value: Decimal, costs_to_sell: Decimal = Decimal('0.00'),
                   evidence: str = '') -> List[Voucher]:
    """划分处置组: 资产转 1481、负债转 2245, 再按净资产孰低计提减值

    减值按整个处置组的净资产与「公允价值 − 出售费用」比, 差额记在 1482 (组级备抵), 不再往下分摊到单项资产 —— 分摊口径属于 CAS 42 第十六条的判断, 组级一笔可追溯, 也不会把存货、金融资产错摊进去。

    :param book: 账套
    :param ledger: 账簿
    :param day: 分类日, 必须是月末
    :param group_id: 处置组代号
    :param fair_value: 公允价值
    :param costs_to_sell: 出售费用
    :param evidence: 举证
    :return: 生成的凭证; 同一分类日已入账时为空列表
    :raises ContractError: 分类日不是月末 / 待售科目尚未施行 / 组内余额不合规
    """
    if day.day != _month_end(day).day:
        raise ContractError('持有待售分类日应为月末, 实为 %s' % day)
    tag = group_tag(group_id)
    stamp = day.strftime('%Y%m%d')
    doc_id = 'HFSG-%s-%s' % (group_id, stamp)
    if ledger.submitted(doc_id):
        return []                       # 同一分类日已入账: 幂等, 不再重算
    _require_account(book, ledger, day, ASSET_ACCOUNT)
    _require_account(book, ledger, day, IMPAIRMENT_ACCOUNT)
    assets, liabilities = group_balances(book, ledger, day, group_id)
    if liabilities:
        _require_account(book, ledger, day, LIABILITY_ACCOUNT)

    out: List[Voucher] = []
    lines: List[Line] = []
    for (code, sub), amount in assets.items():
        lines.append(Line(code, -amount, sub, aux=(tag,)))
        lines.append(Line(ASSET_ACCOUNT, amount, sub, aux=(tag,)))
    for (code, sub), amount in liabilities.items():
        lines.append(Line(code, -amount, sub, aux=(tag,)))
        lines.append(Line(LIABILITY_ACCOUNT, amount, sub, aux=(tag,)))
    voucher = Voucher(no='待售组-%s-%s' % (group_id, stamp), doc_id=doc_id, date=day,
                      memo='处置组划分为持有待售: %s' % group_id, lines=tuple(lines),
                      source='企业会计准则第42号(2017) 第十三条/第二十三条'
                             + ('; 举证: %s' % evidence if evidence else ''))
    ledger.post(voucher)
    out.append(voucher)

    net = sum(assets.values(), Decimal('0.00')) + sum(liabilities.values(), Decimal('0.00'))
    loss = net - (fair_value - costs_to_sell)
    impair_id = 'HFSG-IMP-%s-%s' % (group_id, stamp)
    if loss > 0 and not ledger.submitted(impair_id):
        voucher = Voucher(no='待售组减-%s-%s' % (group_id, stamp), doc_id=impair_id,
                          date=day, memo='持有待售处置组减值: %s' % group_id,
                          lines=(Line(LOSS_ACCOUNT, money(loss), '持有待售减值',
                                      aux=(tag,)),
                                 Line(IMPAIRMENT_ACCOUNT, -money(loss), '', aux=(tag,))),
                          source='企业会计准则第42号(2017) 第十六条'
                                 + ('; 举证: %s' % evidence if evidence else ''))
        ledger.post(voucher)
        out.append(voucher)
    return out


def sell_group(book: Book, ledger: Ledger, day: date, group_id: str,
               proceeds: Decimal, evidence: str = '') -> Voucher | None:
    """出售处置组: 买断价款加承接负债, 与组内净资产的差额进处置损益

    :param book: 账套
    :param ledger: 账簿
    :param day: 出售日
    :param group_id: 处置组代号
    :param proceeds: 买断价款
    :param evidence: 举证
    :return: 出售凭证; 已入账时为 `None`
    :raises ContractError: 该处置组不在持有待售科目上
    """
    stamp = day.strftime('%Y%m%d')
    doc_id = 'HFSG-SELL-%s-%s' % (group_id, stamp)
    if ledger.submitted(doc_id):
        return None
    assets, liabilities, impairment = group_holding(ledger, group_id, day)
    if assets == 0:
        raise ContractError('处置组 %s 不在持有待售科目上, 不能出售' % group_id)
    tag = group_tag(group_id)
    gain_account, loss_account = _disposal_accounts(book, ledger, day)
    result = money(proceeds + liabilities + impairment - assets)
    lines = [Line('1002', proceeds)]
    if liabilities:
        lines.append(Line(LIABILITY_ACCOUNT, liabilities, '', aux=(tag,)))
    if impairment:
        lines.append(Line(IMPAIRMENT_ACCOUNT, impairment, '', aux=(tag,)))
    lines.append(Line(ASSET_ACCOUNT, -assets, '', aux=(tag,)))
    if result > 0:
        lines.append(Line(gain_account, -result, '持有待售处置', aux=(tag,)))
    elif result < 0:
        lines.append(Line(loss_account, -result, '持有待售处置', aux=(tag,)))
    voucher = Voucher(no='待售组售-%s-%s' % (group_id, stamp), doc_id=doc_id, date=day,
                      memo='出售持有待售处置组: %s' % group_id, lines=tuple(lines),
                      source='企业会计准则第42号(2017) 第十九条'
                             + ('; 举证: %s' % evidence if evidence else ''))
    ledger.post(voucher)
    return voucher


def _month_end(day: date) -> date:
    """取月末: 该月最后一天

    :param day: 任意日期
    :return: 当月最后一天
    """
    import calendar
    return date(day.year, day.month, calendar.monthrange(day.year, day.month)[1])
