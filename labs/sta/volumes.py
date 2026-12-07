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

from mpr.yaml import loads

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
        """登记业务量: 记下一组 (航线, 机型) 的业务量

        :param route: 航线
        :param plane: 机型
        :param values: 指标到数量的映射
        :param period: 期间, 取 `本年` 或 `上年`
        :raises ValueError: 出现不认识的指标
        """
        unknown = set(values) - set(METRICS)
        if unknown:
            raise ValueError('未知业务量指标: %s' % '/'.join(sorted(unknown)))
        self.rows[(period, route, plane)] = {k: Decimal(str(v)) for k, v in values.items()}

    def get(self, route: str, plane: str, metric: str, period: str = '本年') -> Decimal:
        """取业务量: 取某个指标的数量

        :param route: 航线
        :param plane: 机型
        :param metric: 指标
        :param period: 期间
        :return: 数量; 没登记时为 0
        """
        return self.rows.get((period, route, plane), {}).get(metric, Decimal(0))

    def by_route(self, metric: str, period: str = '本年') -> dict:
        """按航线汇总: 把各机型的同一指标按航线加总

        :param metric: 指标
        :param period: 期间
        :return: 航线到数量的字典
        """
        out: dict = {}
        for (row_period, route, _plane), values in self.rows.items():
            if row_period != period:
                continue
            out[route] = out.get(route, Decimal(0)) + values.get(metric, Decimal(0))
        return out

    def by_plane(self, metric: str, period: str = '本年') -> dict:
        """按机型汇总: 把各航线的同一指标按机型加总

        :param metric: 指标
        :param period: 期间
        :return: 机型到数量的字典
        """
        out: dict = {}
        for (row_period, _route, plane), values in self.rows.items():
            if row_period != period:
                continue
            out[plane] = out.get(plane, Decimal(0)) + values.get(metric, Decimal(0))
        return out

    def planes(self, period: str = '本年') -> tuple:
        """列机型: 该期间出现过的机型

        :param period: 期间
        :return: 机型元组, 已排序
        """
        return tuple(sorted({plane for (p, _r, plane) in self.rows if p == period}))

    def routes(self, period: str = '本年') -> tuple:
        """列航线: 该期间出现过的航线

        :param period: 期间
        :return: 航线元组, 已排序
        """
        return tuple(sorted({route for (p, route, _) in self.rows if p == period}))


def load_volumes(path) -> Volumes:
    """读业务量: 从 YAML 读 `航线` / `机型` 加各指标的条目

    :param path: 业务量文件路径
    :return: 业务量表
    :raises KeyError: 某条缺 `航线` 或 `机型`
    """
    volumes = Volumes()
    for item in loads(Path(path).read_text(encoding='utf-8')).value or []:
        route, plane = item.pop('航线'), item.pop('机型')
        volumes.put(route, plane, item)
    return volumes
