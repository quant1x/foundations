# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""报表勾稽: 表内小计与明细的等式, 以及跨表之间的对应关系。

`validate.py` 里的断言是拿固定数据核对某次改动; 这里是对**任意账套**都能跑的恒等式——
换了数据、加了科目之后, 先跑一遍就知道报表自己跟自己还对不对得上。
"""

from __future__ import annotations

from decimal import Decimal

ZERO = Decimal('0.00')


def _rows(table) -> dict:
    return {line_no: row[-1] for (_label, line_no), row in table.rows}


def check_minhang(tables: dict) -> list:
    """对民航那几张表做表内勾稽, 返回差异说明; 空列表表示全部成立。

    `tables` 是 {表号: Matrix}, 缺哪张就跳过哪张。
    """
    errs = []

    def tie(name, left, right):
        if left != right:
            errs.append('%s: %s ≠ %s' % (name, left, right))

    if '02' in tables:
        rows = _rows(tables['02'])
        tie('02 合计 = 运输+通用+机场+代理+其他',
            rows.get('55', ZERO),
            sum((rows.get(k, ZERO) for k in ('1', '28', '34', '53', '54')), ZERO))
        tie('02 运输收入 = 未扣基金 − 应扣基金',
            rows.get('1', ZERO), rows.get('2', ZERO) - rows.get('23', ZERO))
    if '03' in tables:
        rows = _rows(tables['03'])
        tie('03 运输成本 = 直接 + 间接', rows.get('1', ZERO),
            rows.get('2', ZERO) + rows.get('25', ZERO))
    if '04' in tables:
        rows = _rows(tables['04'])
        tie('04 通用航空成本 = 直接 + 间接', rows.get('1', ZERO),
            rows.get('2', ZERO) + rows.get('23', ZERO))
    if '10' in tables:
        rows = _rows(tables['10'])
        tie('10 其他业务利润 = 收入 − 支出', rows.get('15', ZERO),
            rows.get('2', ZERO) - rows.get('8', ZERO))
        tie('10 营业外净额 = 收入 − 支出', rows.get('38', ZERO),
            rows.get('16', ZERO) - rows.get('26', ZERO))
    if '11' in tables:
        rows = _rows(tables['11'])
        # 本年栏是倒数第二列, 上年是最后一列; 只核本年
        this_year = {no: row[-2] for (label, no), row in tables['11'].rows}
        tie('11 运输总收入 = 四条航线之和', this_year.get('22', ZERO),
            sum((this_year.get(k, ZERO) for k in ('23', '28', '33', '38')), ZERO))
    if '12' in tables:
        rows = _rows(tables['12'])
        tie('12 机型总成本 = 运输 + 通用 + 三项费用', rows.get('7', ZERO),
            sum((rows.get(k, ZERO) for k in ('8', '9', '10', '11', '12')), ZERO))
    if '13' in tables:
        rows = _rows(tables['13'])
        for base in (1, 8, 15, 22):
            tie('13 行%d 合计 = 运输成本 + 三项费用' % base,
                rows.get(str(base), ZERO),
                sum((rows.get(str(base + k), ZERO) for k in (1, 4, 5, 6)), ZERO))
    if '22' in tables:
        for route, values in tables['22'].rows:
            row = dict(zip(tables['22'].columns, values))
            tie('22 %s 收入净额' % route, row['L28'], row['L21'] - row['L26'] - row['L27'])
            tie('22 %s 贡献毛益' % route, row['L46'], row['L28'] - row['L29'])
            tie('22 %s 利润' % route, row['L64'], row['L46'] - row['L48'])
    return errs
