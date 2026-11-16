# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""把票据翻译成分录: 一类业务一个函数, 科目全部从当期规则取。

这里只做"业务事实 -> 借贷", 不做合规判断(合规在 importer 的闸门与 audit 的断言里)。
"""

from __future__ import annotations

from typing import List, Tuple

from .contracts import Book
from .documents import Document
from .ledger import Line
from .rules import RuleBook


def _office(book: Book, rules: RuleBook, doc: Document) -> Tuple[List[Line], str]:
    """办公采买: 按票种决定进项是否抵扣, 无票走现金、福利走银行

    :param book: 账套
    :param rules: 规则集
    :param doc: 票据
    :return: `(分录, 摘要)`
    """
    policy = rules.of(doc.event).policy
    acc = rules.of(doc.event).era(doc.issued).accounts

    if not policy.invoice_required(doc.kind):
        return [Line(acc['expense'], doc.amount, '办公费'),
                Line(acc['cash'], -doc.amount)], '办公采买(无票,小额零星)'

    if doc.purpose == 'welfare':
        return [Line(acc['expense'], doc.amount, '职工福利'),
                Line(acc['bank'], -doc.amount)], '办公采买(集体福利,进项不得抵扣)'

    if policy.deductible(doc.kind) and doc.tax > 0:
        return [Line(acc['expense'], doc.net, '办公费'),
                Line(acc['tax'], doc.tax, '应交增值税(进项税额)'),
                Line(acc['bank'], -doc.amount)], '办公采买(专票,进项抵扣)'

    return [Line(acc['expense'], doc.amount, '办公费'),
            Line(acc['bank'], -doc.amount)], '办公采买(普票,进项不可抵扣)'


def _purchase(book: Book, rules: RuleBook, doc: Document) -> Tuple[List[Line], str]:
    """采购: 专票拆出进项, 普票全额进存货

    :param book: 账套
    :param rules: 规则集
    :param doc: 票据
    :return: `(分录, 摘要)`
    """
    policy = rules.of(doc.event).policy
    acc = rules.of(doc.event).era(doc.issued).accounts
    if policy.deductible(doc.kind) and doc.tax > 0:
        return [Line(acc['inventory'], doc.net),
                Line(acc['tax'], doc.tax, '应交增值税(进项税额)'),
                Line(acc['bank'], -doc.amount)], '采购(专票,进项抵扣)'
    return [Line(acc['inventory'], doc.amount),
            Line(acc['bank'], -doc.amount)], '采购(普票,进项不可抵扣)'


def _sales(book: Book, rules: RuleBook, doc: Document) -> Tuple[List[Line], str]:
    """销售: 确认收入与销项, 有成本则同时结转

    :param book: 账套
    :param rules: 规则集
    :param doc: 票据
    :return: `(分录, 摘要)`
    """
    acc = rules.of(doc.event).era(doc.issued).accounts
    lines = [Line(acc['bank'], doc.amount),
             Line(acc['revenue'], -doc.net, '主营业务收入'),
             Line(acc['output_tax'], -doc.tax, '应交增值税(销项税额)')]
    memo = '销售(含销项税额)'
    if doc.cost > 0:
        lines += [Line(acc['cost'], doc.cost, '主营业务成本'),
                  Line(acc['inventory'], -doc.cost)]
        memo += ',结转成本'
    return lines, memo


def _payroll(book: Book, rules: RuleBook, doc: Document) -> Tuple[List[Line], str]:
    """发薪: 应付职工薪酬减代扣个税后从银行付出

    :param book: 账套
    :param rules: 规则集
    :param doc: 票据
    :return: `(分录, 摘要)`
    """
    acc = rules.of(doc.event).era(doc.issued).accounts
    withheld = doc.withholding
    return [Line(acc['expense'], doc.amount, '职工薪酬'),
            Line(acc['bank'], -(doc.amount - withheld)),
            Line(acc['tax'], -withheld, '应交个人所得税')], '发薪(含代扣个税)'


def _asset_purchase(book: Book, rules: RuleBook, doc: Document) -> Tuple[List[Line], str]:
    """固定资产购置: 当期允许抵扣则拆进项, 否则税额计入原值

    :param book: 账套
    :param rules: 规则集
    :param doc: 票据
    :return: `(分录, 摘要)`
    """
    era = rules.of(doc.event).era(doc.issued)
    acc = era.accounts
    if era.flags.get('deductible') == 'true' and doc.tax > 0:
        return [Line(acc['fixed_asset'], doc.net),
                Line(acc['tax'], doc.tax, '应交增值税(进项税额)'),
                Line(acc['bank'], -doc.amount)], '固定资产购置(进项抵扣)'
    return [Line(acc['fixed_asset'], doc.amount),
            Line(acc['bank'], -doc.amount)], '固定资产购置(进项计入原值)'


def _input_transfer(book: Book, rules: RuleBook, doc: Document) -> Tuple[List[Line], str]:
    """进项税额转出: 用途改变时把已抵进项转回费用

    :param book: 账套
    :param rules: 规则集
    :param doc: 票据
    :return: `(分录, 摘要)`
    """
    acc = rules.of(doc.event).era(doc.issued).accounts
    return [Line(acc['expense'], doc.amount, '进项转出(用途改变)'),
            Line(acc['tax'], -doc.amount, '应交增值税(进项税额转出)')], '进项税额转出(用途改变)'


def _disposal(book: Book, rules: RuleBook, doc: Document) -> Tuple[List[Line], str]:
    """固定资产处置: 原值与已提折旧转清理, 收款计税, 净额进营业外收支

    :param book: 账套
    :param rules: 规则集
    :param doc: 票据
    :return: `(分录, 摘要)`
    """
    acc = rules.of(doc.event).era(doc.issued).accounts
    cost, accumulated = doc.origin, doc.accumulated
    net_value = cost - accumulated
    tax = doc.tax
    lines = [Line(acc['accumulated'], accumulated),
             Line(acc['clearing'], net_value),
             Line(acc['fixed_asset'], -cost),
             Line(acc['bank'], doc.amount),
             Line(acc['clearing'], -(doc.amount - tax)),
             Line(acc['output_tax'], -tax, '应交增值税(销项税额)')]
    gain = (doc.amount - tax) - net_value
    if gain > 0:
        lines += [Line(acc['clearing'], gain), Line(acc['income'], -gain, '处置净收益')]
    elif gain < 0:
        lines += [Line(acc['expense'], -gain, '处置净损失'), Line(acc['clearing'], gain)]
    return lines, '固定资产处置(净%s %s)' % ('收益' if gain >= 0 else '损失', abs(gain))


NET_INVESTMENT_AUX = ('净投资',)     # 内部往来若构成净投资, 折算差走 OCI 而非损益


def _internal_sale(book: Book, rules: RuleBook, doc: Document,
                   net_investment: bool = False) -> Tuple[List[Line], str]:
    """内部销售: 挂内部应收加确认收入, 同时结转成本

    :param book: 账套
    :param rules: 规则集
    :param doc: 票据
    :param net_investment: 是否构成对境外经营的净投资, 构成时内部往来打上净投资标记
    :return: `(分录, 摘要)`
    """
    acc = rules.of(doc.event).era(doc.issued).accounts
    aux = NET_INVESTMENT_AUX if net_investment else ()
    lines = [Line(acc['receivable'], doc.amount, '内部往来', aux=aux),
             Line(acc['revenue'], -doc.net, '主营业务收入'),
             Line(acc['output_tax'], -doc.tax, '应交增值税(销项税额)')]
    memo = '内部销售(%s)' % doc.counterparty
    if doc.cost > 0:
        lines += [Line(acc['cost'], doc.cost, '主营业务成本'),
                  Line(acc['inventory'], -doc.cost)]
        memo += ',结转成本'
    return lines, memo


def _internal_purchase(book: Book, rules: RuleBook, doc: Document,
                       net_investment: bool = False) -> Tuple[List[Line], str]:
    """内部采购: 挂内部应付并拆进项

    :param book: 账套
    :param rules: 规则集
    :param doc: 票据
    :param net_investment: 是否构成对境外经营的净投资
    :return: `(分录, 摘要)`
    """
    acc = rules.of(doc.event).era(doc.issued).accounts
    aux = NET_INVESTMENT_AUX if net_investment else ()
    return [Line(acc['inventory'], doc.net),
            Line(acc['input_tax'], doc.tax, '应交增值税(进项税额)'),
            Line(acc['payable'], -doc.amount, '内部往来', aux=aux)], \
        '内部采购(%s)' % doc.counterparty


def _internal_receipt(book: Book, rules: RuleBook, doc: Document,
                      net_investment: bool = False) -> Tuple[List[Line], str]:
    """内部收款: 收回对集团内主体的债权, 只动钱和内部往来, 不确认收入

    :param book: 账套
    :param rules: 规则集
    :param doc: 票据
    :param net_investment: 是否构成对境外经营的净投资
    :return: `(分录, 摘要)`
    """
    acc = rules.of(doc.event).era(doc.issued).accounts
    aux = NET_INVESTMENT_AUX if net_investment else ()
    return [Line(acc['bank'], doc.amount),
            Line(acc['receivable'], -doc.amount, '内部往来', aux=aux)], \
        '内部收款(%s)' % doc.counterparty


def _internal_payment(book: Book, rules: RuleBook, doc: Document,
                      net_investment: bool = False) -> Tuple[List[Line], str]:
    """内部付款: 偿付对集团内主体的债务, 与内部收款镜像

    :param book: 账套
    :param rules: 规则集
    :param doc: 票据
    :param net_investment: 是否构成对境外经营的净投资
    :return: `(分录, 摘要)`
    """
    acc = rules.of(doc.event).era(doc.issued).accounts
    aux = NET_INVESTMENT_AUX if net_investment else ()
    return [Line(acc['payable'], doc.amount, '内部往来', aux=aux),
            Line(acc['bank'], -doc.amount)], '内部付款(%s)' % doc.counterparty


def _fx_receipt(book: Book, rules: RuleBook, doc: Document) -> Tuple[List[Line], str]:
    """外币收款: 按交易日汇率折算本位币入账, 本例不计税额

    :param book: 账套
    :param rules: 规则集
    :param doc: 票据
    :return: `(分录, 摘要)`
    """
    acc = rules.of(doc.event).era(doc.issued).accounts
    return [Line(acc['bank'], doc.amount, '外币户'),
            Line(acc['revenue'], -doc.amount, '主营业务收入')],         '外币收款(%s %s 折 %s)' % (doc.currency, doc.fx_amount, doc.amount)


def _fx_credit_sale(book: Book, rules: RuleBook, doc: Document) -> Tuple[List[Line], str]:
    """外币赊销: 挂外币应收, 本位币按交易日汇率折算

    :param book: 账套
    :param rules: 规则集
    :param doc: 票据
    :return: `(分录, 摘要)`
    """
    acc = rules.of(doc.event).era(doc.issued).accounts
    return [Line(acc['receivable'], doc.amount, '外币户'),
            Line(acc['revenue'], -doc.amount, '主营业务收入')],         '外币赊销(%s %s 折 %s)' % (doc.currency, doc.fx_amount, doc.amount)


def _fx_credit_purchase(book: Book, rules: RuleBook, doc: Document) -> Tuple[List[Line], str]:
    """外币赊购: 挂外币应付, 本位币按交易日汇率折算

    :param book: 账套
    :param rules: 规则集
    :param doc: 票据
    :return: `(分录, 摘要)`
    """
    acc = rules.of(doc.event).era(doc.issued).accounts
    return [Line(acc['inventory'], doc.amount),
            Line(acc['payable'], -doc.amount, '外币户')],         '外币赊购(%s %s 折 %s)' % (doc.currency, doc.fx_amount, doc.amount)


def _simple_expense(book: Book, rules: RuleBook, doc: Document) -> Tuple[List[Line], str]:
    """费用支出: 利息、研发等一借一贷的业务, 科目按当期映射取

    :param book: 账套
    :param rules: 规则集
    :param doc: 票据
    :return: `(分录, 摘要)`
    """
    era = rules.of(doc.event).era(doc.issued)
    acc = era.accounts
    tag = era.flags.get('aux')
    aux = (tag,) if tag else ()
    return [Line(acc['expense'], doc.amount, aux=aux),
            Line(acc['bank'], -doc.amount)], '费用支出(%s)' % (tag or doc.event)


def _tax(book: Book, rules: RuleBook, doc: Document) -> Tuple[List[Line], str]:
    """缴税: 已交税金冲减应交增值税

    :param book: 账套
    :param rules: 规则集
    :param doc: 票据
    :return: `(分录, 摘要)`
    """
    acc = rules.of(doc.event).era(doc.issued).accounts
    return [Line(acc['tax'], doc.amount, '应交增值税(已交税金)'),
            Line(acc['bank'], -doc.amount)], '缴纳增值税'


HANDLERS = {
    'office_purchase': _office,
    'purchase': _purchase,
    'sales': _sales,
    'payroll': _payroll,
    'asset_purchase': _asset_purchase,
    'input_transfer': _input_transfer,
    'disposal': _disposal,
    'fx_receipt': _fx_receipt,
    'fx_credit_sale': _fx_credit_sale,
    'fx_credit_purchase': _fx_credit_purchase,
    'internal_sale': _internal_sale,
    'internal_purchase': _internal_purchase,
    'internal_receipt': _internal_receipt,
    'internal_payment': _internal_payment,
    'tax': _tax,
    'interest': _simple_expense,
    'rd_expense': _simple_expense,
}


INTERNAL_EVENTS = ('internal_sale', 'internal_purchase',
                   'internal_receipt', 'internal_payment')


def build_lines(book: Book, rules: RuleBook, doc: Document,
                net_investment: bool = False,
                accounting_regime: str = 'cas',
                discontinued: bool = False) -> Tuple[List[Line], str]:
    """翻译分录: 按业务类型分派到对应处理函数, 期间内临时切换准则口径

    :param book: 账套
    :param rules: 规则集
    :param doc: 票据
    :param net_investment: 是否构成对境外经营的净投资
    :param accounting_regime: 当期施行的会计制度
    :param discontinued: 是否按终止经营列报, 为真时给损益行打上标记
    :return: `(分录, 摘要)`
    :raises KeyError: 该业务类型没有对应的处理函数
    """
    from dataclasses import replace

    from .rules import reset_regime, use_regime
    handler = HANDLERS.get(doc.event)
    if handler is None:
        raise KeyError('未实现的业务类型: %s' % doc.event)
    token = use_regime(accounting_regime)
    try:
        if doc.event in INTERNAL_EVENTS:
            lines, memo = handler(book, rules, doc, net_investment)
        else:
            lines, memo = handler(book, rules, doc)
    finally:
        reset_regime(token)
    if discontinued:
        # 终止经营是列报口径: 给损益行打 aux, 资产/负债不动
        coa = {a.code: a for a in book.coa(doc.issued, accounting_regime)}
        lines = [replace(line, aux=tuple(line.aux) + ('终止经营',))
                 if '终止经营' not in line.aux and coa.get(line.account)
                 and coa[line.account].category == '损益' else line
                 for line in lines]
    return lines, memo
