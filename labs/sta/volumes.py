# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""业务量: 民航 21/22 表要的班次、飞行小时、耗油量、旅客人数这类**非金额**数据。

业务量不进分录——它没有借贷方向, 塞进 Line 会破坏试算平衡。这里单独存一份, 按(航线, 机型)
归集, 报表取数时按航线汇总后再参与分摊。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

import yaml

METRICS = ('班次', '飞行小时', '耗油量', '旅客人数', '起降架次', '飞行公里', '可供座位',
           '货邮行运量', '行李运量', '货物运量', '邮件运量',
           '最大吨公里', '最大客公里', '客公里', '吨公里',
           # 周转量按客运/行李/货物/邮件拆开——21 表的 16–22 栏和 11 表的客运、货邮运口径要用
           '客运客公里', '客运吨公里', '行李吨公里', '货物吨公里', '邮件吨公里',
           # 专包机是独立的周转量口径(02/11 表把它和普通客运/货邮分开列), 已含在 `吨公里` 里;
           # 21 表原文没有这两栏, 所以只在 11 表用
           '专包机客运吨公里', '专包机货邮吨公里',
           '飞机架数')


@dataclass
class Volumes:
    """(航线, 机型) → {指标: 数量}。缺的指标按 0 处理, 不猜也不插补。"""
    rows: dict = field(default_factory=dict)

    def put(self, route: str, plane: str, values: dict, period: str = '本年') -> None:
        """登记一组业务量。`period` 区分本年/上年——11 表要两栏对比。"""
        unknown = set(values) - set(METRICS)
        if unknown:
            raise ValueError('未知业务量指标: %s' % '/'.join(sorted(unknown)))
        self.rows[(period, route, plane)] = {k: Decimal(str(v)) for k, v in values.items()}

    def get(self, route: str, plane: str, metric: str, period: str = '本年') -> Decimal:
        return self.rows.get((period, route, plane), {}).get(metric, Decimal('0'))

    def by_route(self, metric: str, period: str = '本年') -> dict:
        """把各机型的同一指标按航线加总——22 表是按航线看的。"""
        out: dict = {}
        for (row_period, route, _plane), values in self.rows.items():
            if row_period != period:
                continue
            out[route] = out.get(route, Decimal('0')) + values.get(metric, Decimal('0'))
        return out

    def by_plane(self, metric: str, period: str = '本年') -> dict:
        """按机型汇总——民航企 03 表是按机型看的。"""
        out: dict = {}
        for (row_period, _route, plane), values in self.rows.items():
            if row_period != period:
                continue
            out[plane] = out.get(plane, Decimal('0')) + values.get(metric, Decimal('0'))
        return out

    def planes(self, period: str = '本年') -> tuple:
        return tuple(sorted({plane for (p, _r, plane) in self.rows if p == period}))

    def routes(self, period: str = '本年') -> tuple:
        return tuple(sorted({route for (p, route, _) in self.rows if p == period}))


def load_volumes(path) -> Volumes:
    """从 YAML 读业务量, 形如:

    - 航线: 国内
      机型: B737
      班次: 100
      飞行小时: 2000
    """
    volumes = Volumes()
    for item in yaml.safe_load(Path(path).read_text(encoding='utf-8')) or []:
        route, plane = item.pop('航线'), item.pop('机型')
        volumes.put(route, plane, item)
    return volumes
