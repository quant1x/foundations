# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""从 mopr 生成即期汇率快照(labs/sta/data/fx/rates.yaml)。

用法(仓库根执行):
    python scripts/fx_sync.py                 # 只打印, 不写盘
    python scripts/fx_sync.py --write         # 覆写汇率表
    python scripts/fx_sync.py --start 2006 --end 2026

口径:
    - 每年取 12-31 的定盘价, 形成"年"粒度的区间快照; 要精确到日请用
      `sta.fx.quote_from_mopr(day, currency)`;
    - mopr 新接口口径为 `exchange_rate(base, quote)` = 1 base = ? quote; 这里统一取
      "1 外币 = ? CNY", 方向由 mopr 归一, 不再自己取倒数;
    - 源由记账主体注册地唯一定：本脚本生成的是中国主体(CN)的快照, 固定走人行 PBOC;
      非 CNY 主体请另用 `quote_from_mopr(..., jurisdiction=...)` 取价;
    - USD/HKD 由人行(PBOC)直接挂牌; GHS 由加纳银行(BOG)挂 CNY/GHS, 返回 `INVERSE`;
    - `formation`(DIRECT/INVERSE/CROSS_*) 一并写入, 它是审计口径, 数值相同不代表可信度相同;
    - 价与定盘日绑定, `publish_date` 是 mopr 实际取到价的那天(`value_date`, 节假日会前溯);
    - 只写事实, 不做插值、不跨源拼价。
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'labs' / 'sta' / 'data' / 'fx' / 'rates.yaml'
sys.path.insert(0, str(ROOT / 'labs'))

from sta.fx import quote_from_mopr

CURRENCIES = ('USD', 'HKD', 'GHS')
HEADER = '''# 即期汇率: 1 单位外币 = ? 人民币(CNY); 人民币为本位报价币, 恒为 1
# 本文件由 scripts/fx_sync.py 从 mopr 生成, 每年取 12-31 的定盘价
# 任意币种之间按 CNY 套算: amount × rate(source) ÷ rate(target)
# 区间不得重叠; publish_date 是价所属的定盘日(节假日会前溯)
# formation 是报价形成方式(DIRECT/INVERSE/CROSS_LOCAL/CROSS_USD), 直接挂牌与套算价不混用
currencies:'''


def build(start: int, end: int) -> str:
    """按年份生成汇率快照 YAML。

    :param start: 起始年
    :param end: 结束年; 当年取最新可得定盘价
    :return: YAML 文本
    """
    lines = [HEADER]
    for currency in CURRENCIES:
        lines.append('  %s:' % currency)
        for year in range(start, end + 1):
            day = min(date(year, 12, 31), date.today())   # 未来日期取最新可得定盘价
            quote = quote_from_mopr(day, currency, jurisdiction='CN')
            lines += ['    - effective:', '        from: %d-01-01' % year]
            if year != end:
                lines.append('        to: %d-12-31' % year)
            lines += ['      rate: %s' % quote['rate'],
                      '      source: %s 定盘价' % quote['source'],
                      '      jurisdiction: %s' % quote['jurisdiction'],
                      '      mechanism: %s' % quote['mechanism'],
                      '      fixing_time: ""',
                      '      formation: %s' % quote['formation'],
                      '      publish_date: "%s"' % quote['publish_date']]
        lines.append('')
    return '\n'.join(lines).rstrip() + '\n'


def main(argv=None) -> int:
    """生成或预览汇率快照。

    :param argv: 命令行参数; 不给则取 sys.argv
    :return: 退出码, 正常为 0
    """
    ap = argparse.ArgumentParser(description='从 mopr 生成即期汇率快照')
    ap.add_argument('--write', action='store_true')
    ap.add_argument('--start', type=int, default=2006)
    ap.add_argument('--end', type=int, default=date.today().year)
    args = ap.parse_args(argv)
    text = build(args.start, args.end)
    if args.write:
        OUT.write_text(text, encoding='utf-8')
        print('已写入 %s（%d 年）' % (OUT, args.end - args.start + 1))
    else:
        rows = [l for l in text.splitlines() if l.startswith('      rate:')]
        print('预览 %d 条（每年 %d 个币种），未写盘；加 --write 覆写' %
              (len(rows), len(CURRENCIES)))
        print('\n'.join(text.splitlines()[:18]))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
