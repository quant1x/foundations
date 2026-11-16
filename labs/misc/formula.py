# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""通达信函数"""

import numpy as np

from typing import Callable, Any


def rolling_apply(S, N, func: Callable[..., Any], window_shift: int = 0) -> np.ndarray:
    """滚动计算: 对序列逐点取窗口交给 `func`, 结果长度与输入一致

    :param S: 输入序列, 可为 list / ndarray / Series
    :param N: 窗口大小; 标量表示各点相同, 数组表示逐点不同
    :param func: 计算函数, 收 `(窗口数据, 窗口长度)` 两个参数
    :param window_shift: 窗口右移的位置数, 0 表示含当前点的标准窗口
    :return: 结果数组; 窗口不足的位置为 `NaN`
    """
    s_len = len(S)
    ret = np.repeat(np.nan, s_len)

    if isinstance(N, (int, float)):
        N = np.repeat(N, s_len)

    for i in range(s_len):
        if np.isnan(N[i]):
            continue

        window = int(N[i])
        if window_shift > 0:
            # 偏移窗口：S[i+1-window-window_shift : i+1-window_shift]
            start = max(0, i + 1 - window - window_shift)
            end = max(0, i + 1 - window_shift)
            T = S[start:end]
        else:
            # 标准窗口：S[i+1-window : i+1]
            if window <= i + 1:
                T = S[i + 1 - window: i + 1]

        # 只有当窗口数据不为空时才计算
        if 'T' in locals() and len(T) > 0:
            ret[i] = func(T, len(T))

    return ret


def MA(S, N, window_shift: int = 0):
    """算移动平均: 对每点取窗口均值

    :param S: 输入序列
    :param N: 窗口大小
    :param window_shift: 窗口右移的位置数
    :return: 移动平均序列
    """
    return rolling_apply(S, N, lambda T, W: np.mean(T), window_shift)


VOLUME_SPIKE_THRESHOLD = 0.005  # 全大写表示常量
