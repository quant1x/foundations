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
    """取行次余额: 行次到余额的字典

    :param table: 报表矩阵
    :return: 行次到余额的字典, 取每行最后一列
    """
    return {line_no: row[-1] for (_label, line_no), row in table.rows}


def _by_label(table) -> dict:
    """取行: 项目名到整行的字典 (01 表的行没有行次, 键就是项目名)

    :param table: 报表矩阵
    :return: 项目名到整行的字典
    """
    return {label: values for label, values in table.rows}


def check_minhang(tables: dict) -> list:
    """勾稽民航各表: 检查表内小计与明细的等式

    :param tables: 表号到矩阵的字典, 缺哪张就跳过哪张
    :return: 差异说明列表; 空列表表示全部成立
    """
    errs = []

    def tie(name, left, right):
        """记差异: 两侧不等就记一条说明

        :param name: 等式名
        :param left: 左侧金额
        :param right: 右侧金额
        """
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
        detail = ['3'] + [str(i) for i in range(6, 25)]      # 4、5 是 3 的"其中"
        tie('03 直接营运费 = 明细之和', rows.get('2', ZERO),
            sum((rows.get(k, ZERO) for k in detail), ZERO))
    if '05' in tables:
        rows = _rows(tables['05'])
        detail = [str(i) for i in range(1, 22) if i not in (2, 3, 4, 12)]
        tie('05 间接营运费合计 = 明细之和', rows.get('22', ZERO),
            sum((rows.get(k, ZERO) for k in detail), ZERO))
    if '04' in tables:
        rows = _rows(tables['04'])
        tie('04 通用航空成本 = 直接 + 间接', rows.get('1', ZERO),
            rows.get('2', ZERO) + rows.get('23', ZERO))
        detail = ['3'] + [str(i) for i in range(6, 23)]
        tie('04 直接营运费 = 明细之和', rows.get('2', ZERO),
            sum((rows.get(k, ZERO) for k in detail), ZERO))
    if '10' in tables:
        rows = _rows(tables['10'])
        tie('10 其他业务利润 = 收入 − 支出', rows.get('15', ZERO),
            rows.get('2', ZERO) - rows.get('8', ZERO))
        tie('10 营业外净额 = 收入 − 支出', rows.get('38', ZERO),
            rows.get('16', ZERO) - rows.get('26', ZERO))
    if '07' in tables:
        rows = _rows(tables['07'])
        tie('07 国内销售机构费用 = 明细之和', rows.get('1', ZERO),
            sum((rows.get(str(k), ZERO) for k in list(range(2, 15))), ZERO)
            + sum((rows.get(k, ZERO) for k in ('23', '24', '25')), ZERO))
        tie('07 国内代理业务手续费 = 四类之和', rows.get('14', ZERO),
            sum((rows.get(k, ZERO) for k in ('15', '17', '19', '21')), ZERO))
        tie('07 驻外办事处费用 = 明细之和', rows.get('26', ZERO),
            sum((rows.get(str(k), ZERO) for k in list(range(27, 39))), ZERO)
            + sum((rows.get(k, ZERO) for k in ('47', '48', '49')), ZERO))
        tie('07 驻外代理业务手续费 = 四类之和', rows.get('38', ZERO),
            sum((rows.get(k, ZERO) for k in ('39', '41', '43', '45')), ZERO))
        tie('07 营业费用合计 = 国内 + 驻外', rows.get('50', ZERO),
            rows.get('1', ZERO) + rows.get('26', ZERO))
    if '08' in tables:
        rows = _rows(tables['08'])
        tie('08 公司经费 = 工资 + 福利..其他公司经费', rows.get('1', ZERO),
            rows.get('2', ZERO)
            + sum((rows.get(str(k), ZERO) for k in range(6, 14)), ZERO))
        tie('08 税金 = 四税之和', rows.get('17', ZERO),
            sum((rows.get(str(k), ZERO) for k in range(18, 22)), ZERO))
        tie('08 管理费用合计 = 各项之和', rows.get('38', ZERO),
            sum((rows.get(k, ZERO) for k in ('1', '14', '15', '16', '17')), ZERO)
            + sum((rows.get(str(k), ZERO) for k in range(22, 38)), ZERO))
    if '11' in tables:
        # 本年栏是倒数第二列; 四段周转量与四段收入都是"合计 = 客运 + 专包机客运 + 货邮 + 专包机货邮"
        this_year = {no: row[-2] for (_label, no), row in tables['11'].rows}
        tie('11 运输总收入 = 四条航线之和', this_year.get('22', ZERO),
            sum((this_year.get(k, ZERO) for k in ('23', '28', '33', '38')), ZERO))
        for base in ('2', '7', '12', '17', '23', '28', '33', '38'):
            start = int(base)
            tie('11 行%s = 客运 + 专包机客运 + 货邮 + 专包机货邮' % base,
                this_year.get(base, ZERO),
                sum((this_year.get(str(start + k), ZERO) for k in (1, 2, 3, 4)), ZERO))
    if '12' in tables:
        rows = _rows(tables['12'])
        tie('12 运输收入 = 四航线 + 通用航空', rows.get('1', ZERO),
            sum((rows.get(k, ZERO) for k in ('2', '3', '4', '5', '6')), ZERO))
        tie('12 机型总成本 = 运输 + 通用 + 三项期间费用', rows.get('7', ZERO),
            sum((rows.get(k, ZERO) for k in ('8', '9', '10', '11', '12')), ZERO))
        tie('12 运输飞行总周转量 = 四航线之和', rows.get('14', ZERO),
            sum((rows.get(k, ZERO) for k in ('15', '16', '17', '18')), ZERO))
        tie('12 飞行小时合计 = 生产 + 熟练 + 公务 + 训练', rows.get('20', ZERO),
            sum((rows.get(k, ZERO) for k in ('21', '27', '28', '29')), ZERO))
        tie('12 生产飞行小时 = 运输四航线 + 通用航空', rows.get('21', ZERO),
            sum((rows.get(k, ZERO) for k in ('22', '23', '24', '25', '26')), ZERO))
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
            # 小计 = 分项, 这几栏在公式里已保证, 但没被断言覆盖
            tie('22 %s 客公里成本小计' % route, row['L75'], row['L76'] + row['L77'])
            tie('22 %s 每班次成本小计' % route, row['L81'], row['L82'] + row['L83'])
            tie('22 %s 飞行小时成本小计' % route, row['L85'], row['L86'] + row['L87'])
            tie('22 %s 代理费合计 = 客运 + 货运' % route, row['L38'],
                row['L39'] + row['L42'])
    if '15' in tables:
        rows = _rows(tables['15'])
        # (段首行, 年初, 增加, 减少, 年末) —— 每组中间夹着借入数/利息/汇差, 行次不连续, 逐段写死
        for base, opening, added, reduced, closing in (
                ('1', '2', '3', '6', '7'), ('8', '9', '10', '13', '14'),
                ('15', '16', '17', '20', '21'), ('22', '23', '24', '28', '29'),
                ('30', '31', '32', '36', '37'), ('38', '39', '40', '44', '45')):
            tie('15 第 %s 段: 年初 + 增加 − 减少 = 年末' % base,
                rows.get(closing, ZERO),
                rows.get(opening, ZERO) + rows.get(added, ZERO) - rows.get(reduced, ZERO))
    if '14' in tables:
        # 工资总额按"主要构成"与"各类人员"两种切法各出一套合计(行 9 / 行 29), 都要等于行 1
        rows = _rows(tables['14'])
        tie('14 工资总额 = 构成合计', rows.get('1', ZERO), rows.get('9', ZERO))
        tie('14 工资总额 = 各类人员合计', rows.get('1', ZERO), rows.get('29', ZERO))
        tie('14 年末结余 = 年初 + 调整 + 提取 − 支出', rows.get('46', ZERO),
            rows.get('31', ZERO) + rows.get('32', ZERO) + rows.get('33', ZERO) - rows.get('39', ZERO))
    if '16' in tables:
        rows = _rows(tables['16'])
        tie('16 年末数 = 年初 + 增加 − 减少', rows.get('13', ZERO),
            rows.get('3', ZERO) + rows.get('4', ZERO) - rows.get('9', ZERO))
        tie('16 本年增加 = 购入 + 融资租入 + 盘盈 + 其他', rows.get('4', ZERO),
            sum((rows.get(k, ZERO) for k in ('5', '6', '7', '8')), ZERO))
        tie('16 本年减少 = 报废 + 盘亏 + 其他', rows.get('9', ZERO),
            sum((rows.get(k, ZERO) for k in ('10', '11', '12')), ZERO))
        tie('16 年末原价 = 生产用 + 非生产用 + 租出 + 未使用 + 不需用 + 土地', rows.get('13', ZERO),
            sum((rows.get(k, ZERO) for k in ('14', '22', '27', '28', '29', '30')), ZERO))
        tie('16 生产用 = 飞机 + 发动机 + 房屋 + 车辆 + 设备 + 其他', rows.get('14', ZERO),
            sum((rows.get(k, ZERO) for k in ('15', '16', '17', '19', '20', '21')), ZERO))
        tie('16 非生产用 = 房屋 + 车辆 + 设备 + 其他', rows.get('22', ZERO),
            sum((rows.get(k, ZERO) for k in ('23', '24', '25', '26')), ZERO))
        tie('16 融资租入原价 = 飞机 + 发动机 + 设备 + 特种车辆', rows.get('33', ZERO),
            sum((rows.get(k, ZERO) for k in ('34', '35', '36', '38')), ZERO))
        # 三组"其中"都要等于下方四行航线明细之和; 47 最大吨公里投入原文没有航线拆分, 49–52 属 48
        for total, parts, name in (('48', ('49', '50', '51', '52'), '最大客公里投入'),
                                   ('54', ('55', '56', '57', '58'), '客公里产出'),
                                   ('59', ('60', '61', '62', '63'), '旅客运输量')):
            tie('16 %s = 四航线之和' % name, rows.get(total, ZERO),
                sum((rows.get(k, ZERO) for k in parts), ZERO))
        tie('16 年末净值 = 原价 − 累计折旧', rows.get('32', ZERO),
            rows.get('13', ZERO) - rows.get('31', ZERO))
    return errs


def check_cross(tables: dict) -> list:
    """勾稽跨表: 同一笔金额在不同表里应当对得上

    :param tables: 表号到矩阵的字典
    :return: 差异说明列表; 空列表表示全部成立
    """
    errs = []

    def tie(name, left, right):
        """记差异: 两侧不等就记一条说明

        :param name: 等式名
        :param left: 左侧金额
        :param right: 右侧金额
        """
        if left != right:
            errs.append('%s: %s ≠ %s' % (name, left, right))

    rows02 = _rows(tables['02']) if '02' in tables else {}
    rows03 = _rows(tables['03']) if '03' in tables else {}
    rows04 = _rows(tables['04']) if '04' in tables else {}
    rows12 = _rows(tables['12']) if '12' in tables else {}
    rows13 = _rows(tables['13']) if '13' in tables else {}
    rows07 = _rows(tables['07']) if '07' in tables else {}
    rows08 = _rows(tables['08']) if '08' in tables else {}
    rows09 = _rows(tables['09']) if '09' in tables else {}

    if rows02 and '20' in tables:
        # 20 表只采运输收入(客运/行李/货运/邮件四栏), 不含机场服务与通用航空; 02 表行 1 已扣基金,
        # 所以对的是行 2"未扣基金的收入"
        total20 = sum((row[3] for _key, row in tables['20'].rows), ZERO)
        tie('02 未扣基金收入 = 20 表运输收入合计', rows02.get('2', ZERO), total20)
    if '01' in tables and rows02:
        # 01 表按航线/业务分列, 02 表按收入类别分节: 同一个 5101 用两套标签切分, 应当逐列对得上
        revenue = _by_label(tables['01']).get('主营业务收入', ())
        for column, line_no in (('国内', '3'), ('国际', '8'), ('香港', '13'), ('澳门', '18'),
                                ('通用航空', '28'), ('机场服务', '34')):
            if column not in tables['01'].columns:
                continue
            tie('01 表%s收入 = 02 表行%s' % (column, line_no),
                revenue[tables['01'].columns.index(column)], rows02.get(line_no, ZERO))
    if rows02 and '22' in tables:
        # 应扣基金两边都取 5403: 02 表按航线汇总成一行, 22 表逐航线一栏
        fund22 = sum((dict(zip(tables['22'].columns, values))['L26']
                      for _route, values in tables['22'].rows), ZERO)
        tie('02 应扣基金 = 22 表 L26 合计', rows02.get('23', ZERO), fund22)
    if '05' in tables and rows03 and rows04:
        # 05 是 03/04"间接营运费"那一行的明细, 两边的合计必须同源同口径
        transport = general = ZERO
        for (_label, no), row in tables['05'].rows:
            if no == '22':
                transport, general = row[2], row[3]
        tie('05 运输成本合计 = 03 表间接营运费', transport, rows03.get('25', ZERO))
        tie('05 通用航空成本合计 = 04 表间接营运费', general, rows04.get('23', ZERO))
    if rows03 and rows12:
        tie('03 运输成本 = 12 表机型成本中的运输成本', rows03.get('1', ZERO), rows12.get('8', ZERO))
    if rows04 and rows12:
        tie('04 通用航空成本 = 12 表通用航空成本', rows04.get('1', ZERO), rows12.get('9', ZERO))
    if rows12 and '11' in tables:
        # 12 表按机型、11 表按航线, 总量应当一致
        this_year = {no: row[-2] for (_label, no), row in tables['11'].rows}
        tie('12 各机型周转量之和 = 11 表运输总周转量', rows12.get('14', ZERO),
            this_year.get('1', ZERO))
    if rows12 and '16' in tables:
        tie('12 各机型飞行小时之和 = 16 表完成飞行小时',
            rows12.get('20', ZERO), _rows(tables['16']).get('53', ZERO))
    for line_no, source, label in (('10', rows07, '营业费用'), ('11', rows08, '管理费用'),
                                   ('12', rows09, '财务费用')):
        if source and rows12:
            tie('12 表%s = %s表合计' % (label, label), rows12.get(line_no, ZERO), source.get(
                {'营业费用': '50', '管理费用': '38', '财务费用': '13'}[label], ZERO))
    if '20' in tables and '22' in tables:
        col = {name: i for i, name in enumerate(tables['20'].columns)}
        landing20 = sum((row[col['起降费']] for _key, row in tables['20'].rows), ZERO)
        landing22 = sum((dict(zip(tables['22'].columns, values))['L34']
                         for _route, values in tables['22'].rows), ZERO)
        tie('20 表起降费合计 = 22 表 L34 合计', landing20, landing22)
    if '21' in tables and '22' in tables:
        col = {name: i for i, name in enumerate(tables['21'].columns)}
        for metric, cell in (('班次', 'L1'), ('飞行小时', 'L2'), ('耗油量', 'L3'),
                             ('旅客人数', 'L4'), ('吨公里', 'L15')):
            agg = {}
            for _key, row in tables['21'].rows:
                agg[row[0]] = agg.get(row[0], ZERO) + row[col[metric]]
            for route, values in tables['22'].rows:
                want = agg.get(route, ZERO)
                got = dict(zip(tables['22'].columns, values))[cell]
                tie('21 表%s(%s) = 22 表 %s' % (metric, route, cell), got, want)
    if '11' in tables and '21' in tables:
        # 16 表 49–52 是最大客公里投入的航线拆分, 不再有分航线吨公里; 总周转量只能跟 21 表的吨公里合计对
        col = {name: i for i, name in enumerate(tables['21'].columns)}
        this_year = {no: row[-2] for (_label, no), row in tables['11'].rows}
        tie('11 表总周转量 = 21 表吨公里合计', this_year.get('1', ZERO),
            sum((row[col['吨公里']] for _key, row in tables['21'].rows), ZERO))
    if '16' in tables and '21' in tables:
        rows16 = _rows(tables['16'])
        col = {name: i for i, name in enumerate(tables['21'].columns)}
        for line_no, metric in (('47', '最大吨公里'), ('53', '飞行小时'), ('54', '客公里'),
                                ('59', '旅客人数'), ('64', '货邮行运量')):
            tie('16 行%s = 21 表%s合计' % (line_no, metric), rows16.get(line_no, ZERO),
                sum((row[col[metric]] for _key, row in tables['21'].rows), ZERO))
    if '20' in tables and '22' in tables:
        col = {name: i for i, name in enumerate(tables['20'].columns)}
        by_route = {}
        for key, row in tables['20'].rows:
            by_route[key[0]] = by_route.get(key[0], ZERO) + row[col['运输收入合计']]
        for route, values in tables['22'].rows:
            tie('20 表%s收入 = 22 表 %s 的 L21' % (route, route),
                by_route.get(route, ZERO), dict(zip(tables['22'].columns, values))['L21'])
    if rows13 and rows03:
        tie('13 四段油料之和 = 03 表航空油料消耗', sum((rows13.get(k, ZERO) for k in
                                                     ('3', '10', '17', '24')), ZERO),
            rows03.get('9', ZERO))
        tie('13 四段折旧之和 = 03 表飞发折旧费', sum((rows13.get(k, ZERO) for k in
                                                  ('4', '11', '18', '25')), ZERO),
            rows03.get('12', ZERO))
        shared = sum((rows13.get(str(base), ZERO) for base in (1, 8, 15, 22)), ZERO)
        expected = (rows03.get('1', ZERO) + rows07.get('50', ZERO)
                    + rows08.get('38', ZERO) + rows09.get('13', ZERO))
        tie('13 四段合计之和 = 运输成本 + 三项费用', shared, expected)
    return errs
