# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""因子"""


import numpy as np

def hidden_spread(mid_price, bid, ask):
    """算隐性价差: 买卖价差相对中间价的比率

    隐性价差大于 0.03% 时视为流动性缺口信号。

    :param mid_price: 中间价
    :param bid: 买入价
    :param ask: 卖出价
    :return: 隐性价差, 即 `(ask - bid) / mid_price`
    """
    return (ask - bid) / mid_price


def volatility(price_series, window=30):
    """算波动率: 对数收益的滚动标准差, 按 252 个交易日年化

    :param price_series: 价格序列
    :param window: 滑动窗口
    :return: 年化波动率序列
    """
    returns = np.log(price_series / price_series.shift(1)).dropna()
    return returns.rolling(window).std() * np.sqrt(252)
