# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

# 缓存的数据
import json
import os
from functools import cache
from typing import Dict, Any, cast

import pandas as pd
from dateutil import parser
from pandas import DataFrame

from mpr.base import base
from mpr.base import exchange


@cache
def securities() -> pd.DataFrame:
    """取证券列表: 从 `meta_path` 下的 `securities.csv` 读证券代码与名称

    列名统一转小写后只留 `code` / `name` 两列; 文件不存在时给空表。

    :return: 含 `code` / `name` 两列的表
    """
    full_path = os.path.join(base.config.meta_path, 'securities.csv')
    if not os.path.isfile(full_path):
        return pd.DataFrame()
    df = pd.read_csv(full_path)
    # 转换为小写
    df.columns = df.columns.str.lower()
    return df[['code', 'name']]


@cache
def block_list():
    """取板块列表: 从证券列表里筛出板块

    板块代码在沪市以 `sh880` / `sh881` 开头。

    :return: 板块的 `code` / `name` 两列
    """
    df = securities()
    return df[df['code'].astype(str).str.startswith(('sh880', 'sh881'))]


def stock_name(code: str) -> str:
    """取证券名称: 按代码查证券名称

    :param code: 证券代码, 可带市场前缀或后缀
    :return: 证券名称
    :raises IndexError: 代码不在证券列表里
    """
    corrected_symbol = exchange.correct_security_code(code)
    df = securities()
    tmp = df[df['code'] == corrected_symbol]
    name = tmp['name'].iloc[0]
    return name


def klines(code: str) -> pd.DataFrame | None:
    """取日线: 读缓存的日线 CSV

    路径为 `<kline_path>/<代码去掉末 3 位>/<完整代码>.csv`。

    :param code: 证券代码, 可带市场前缀或后缀
    :return: 日线表; 文件不存在时为 `None`
    """
    corrected_symbol = exchange.correct_security_code(code)
    suffix_length = 3  # 修正拼写并明确表示后缀长度
    symbol_directory = os.path.join(base.config.kline_path, corrected_symbol[:-suffix_length])  # 更清晰表达目录用途
    file_extension = '.csv'
    filename = f"{corrected_symbol}{file_extension}"  # 使用f-string格式化
    full_path = os.path.join(symbol_directory, filename)

    if os.path.isfile(full_path):
        return pd.read_csv(full_path)
    return None


def get_period_name(period: str = 'D') -> str:
    """周期中文名: 把周期标识换成中文名

    :param period: 周期标识, 取 `D` / `W` / `M` / `Q` / `Y`, 大小写不敏感
    :return: 中文周期名; 认不出的标识原样返回
    """
    period_names = {
        'W': '周',
        'M': '月',
        'Q': '季',
        'Y': '年',
        'D': '日'
    }
    period = period.upper()
    return period_names.get(period, period)


def convert_klines_trading(klines, period='D'):
    """转周期: 按实际交易日把日线聚合成周 / 月 / 季 / 年线

    `date` 取分组内最后一个交易日; 开高低收按首开、最高、最低、末收聚合, 量与额求和。空表原样返回副本; 周期不在 `W` / `M` / `Q` / `Y` 内时只排序、不改周期。

    :param klines: 日线数据, 需含 `date` / `open` / `high` / `low` / `close` / `volume` / `amount` 列
    :param period: 目标周期, 取 `W` / `M` / `Q` / `Y`, 大小写不敏感
    :return: 转换后的表, `date` 为实际交易日
    """
    if klines.empty:
        return klines.copy()

    df = klines.copy()
    df['date'] = pd.to_datetime(df['date'])
    df = df.sort_values('date').reset_index(drop=True)

    # 直接使用简化的周期标识
    period = period.upper()
    if period not in ['W', 'M', 'Q', 'Y']:
        return df

    # 根据周期分组
    groups = df['date'].dt.to_period(period)

    # 聚合数据，date字段保留实际的交易日
    result = df.groupby(groups).agg({
        'date': 'last',  # 实际最后一个交易日
        'open': 'first',
        'high': 'max',
        'low': 'min',
        'close': 'last',
        'volume': 'sum',
        'amount': 'sum'
    }).reset_index(drop=True)

    return result


# SectorFilename 板块缓存文件名
def sector_filename(date: str = '') -> str:
    """拼板块文件名: 给出某交易日的板块缓存文件路径

    :param date: 交易日, 格式 `YYYY-MM-DD`; 传空串则取 `last_trade_date()`
    :return: `<meta_path>/blocks.<日期>` 路径
    """
    name = 'blocks'
    cache_date = date.strip()
    if len(cache_date) == 0:
        cache_date = exchange.last_trade_date()
    filename = os.path.join(base.config.meta_path, f'{name}.{cache_date}')
    return filename


@cache
def get_sector_list() -> pd.DataFrame:
    """取板块表: 读当日板块缓存文件, 并给代码补上沪市前缀

    :return: 板块表, `code` 列已带 `sh` 前缀
    """
    sfn = sector_filename()
    df = pd.read_csv(sfn)
    df['code'] = 'sh' + df['code'].astype(str)
    return df


def get_sector_constituents(code: str) -> list[str]:
    """取成分股: 取某板块的成分股代码列表

    成分股在缓存里是 JSON 数组文本, 逐个规整成 `<市场前缀><代码>`。

    :param code: 板块代码
    :return: 成分股代码列表; 板块不存在时为空列表
    """
    code = code.strip()
    security_code = exchange.correct_security_code(code)
    df = get_sector_list().copy()
    cs = df[df['code'] == security_code]['ConstituentStocks']
    list = []
    if cs.empty:
        return list
    cs1 = cs.iloc[0]
    ConstituentStocks = json.loads(cs1)
    list = []
    for sc in ConstituentStocks:
        sc = sc.strip()
        sc = exchange.correct_security_code(sc)
        list.append(sc)
    return list


def date_format(date: str, layout: str = '%Y-%m-%d') -> str:
    """重排日期: 自动识别常见日期写法后按指定格式输出

    :param date: 日期字符串, 写法不限
    :param layout: 输出格式
    :return: 指定格式的日期字符串
    :raises ValueError: 入参不是可解析的日期
    """
    dt = parser.parse(date)  # 自动识别各种常见日期格式
    return dt.strftime(layout)


@cache
def get_minutes_data(code: str, date: str) -> DataFrame | None:
    """取分时: 读某交易日的分时 CSV

    路径为 `<data_path>/minutes/<年>/<YYYYMMDD>/<代码>.csv`。

    :param code: 证券代码, 可带市场前缀或后缀
    :param date: 交易日; 传空串则取 `last_trade_date()`
    :return: 分时表; 文件不存在时为 `None`
    """
    code = code.strip()
    corrected_symbol = exchange.correct_security_code(code)
    file_extension = '.csv'
    filename = f"{corrected_symbol}{file_extension}"  # 使用f-string格式化
    cache_date = date.strip()
    if len(cache_date) == 0:
        cache_date = exchange.last_trade_date()
    # 获取年份
    cache_date = date_format(cache_date, layout='%Y%m%d')
    year = cache_date[:4]
    base_path = os.path.join(base.config.data_path, 'minutes')
    full_path = os.path.join(base_path, year, cache_date, filename)

    if os.path.isfile(full_path):
        return pd.read_csv(full_path)
    return None


@cache
def cache_f10(date: str | None = None) -> DataFrame:
    """取 F10 缓存: 读某交易日的 F10 快照

    路径为 `<data_path>/flash/<年>/f10.<YYYY-MM-DD>`。

    :param date: 交易日, 格式 `YYYY-MM-DD`; 不传则取 `last_trade_date()`
    :return: F10 全市场快照表
    """
    factor_name = 'f10'
    trade_date = date or exchange.last_trade_date()
    file_extension = exchange.fix_trade_date(trade_date)
    filename = f"{factor_name}.{file_extension}"
    year = trade_date[:4]
    base_path = os.path.join(base.config.data_path, 'flash')
    return pd.read_csv(os.path.join(base_path, year, filename))


def get_f10(code: str, date: str | None = None) -> Dict[str, Any]:
    """取 F10 记录: 取某只证券的 F10 数据

    :param code: 证券代码, 可带市场前缀或后缀
    :param date: 交易日, 格式 `YYYY-MM-DD`; 不传则取 `last_trade_date()`
    :return: 列名到取值的字典; 该证券当日没有记录时为空字典
    """
    security_code = exchange.correct_security_code(code)
    df = cache_f10(date)
    result_df = df[df['Code'] == security_code]
    if result_df.empty:
        return {}

    # 取第一行，转为字典 (列名即字符串, 由调用方按列名取值)
    return cast(Dict[str, Any], result_df.iloc[0].to_dict())


@cache
def get_tick_transaction(code: str, date: str) -> DataFrame | None:
    """取逐笔: 读某交易日的逐笔成交 CSV

    路径为 `<data_path>/trans/<年>/<YYYYMMDD>/<代码>.csv`。

    :param code: 证券代码, 可带市场前缀或后缀
    :param date: 交易日; 传空串则取 `last_trade_date()`
    :return: 逐笔表; 文件不存在时为 `None`
    """
    code = code.strip()
    corrected_symbol = exchange.correct_security_code(code)
    file_extension = '.csv'
    filename = f"{corrected_symbol}{file_extension}"  # 使用f-string格式化
    cache_date = date.strip()
    if len(cache_date) == 0:
        cache_date = exchange.last_trade_date()
    # 获取年份
    cache_date = date_format(cache_date, layout='%Y%m%d')
    year = cache_date[:4]
    base_path = os.path.join(base.config.data_path, 'trans')
    full_path = os.path.join(base_path, year, cache_date, filename)

    if os.path.isfile(full_path):
        return pd.read_csv(full_path)
    return None


if __name__ == '__main__':
    print(base.get_quant1x_config_filename())
    print('data_path', base.config.data_path)
    print('kline_path', base.config.kline_path)
    code = '600600'
    df = klines(code)
    print(df)
    name = stock_name(code)
    print(name)
    security_list = securities()
    print(security_list)
    index_list = block_list()
    print(index_list)
    sfn = sector_filename()
    df = pd.read_csv(sfn)
    print(df)
    print(df['code'].dtype)
    df['code'] = 'sh' + df['code'].astype(str)
    s1 = df[df['code'] == 'sh881478']
    print(s1)

    l1 = get_sector_constituents('880675')
    print(l1)
    print(type(l1))

    df2 = get_minutes_data(code, date='2025-06-20')
    print(df2)
    df3 = get_tick_transaction(code, date='2025-06-20')
    print(df3)
    df4 = get_f10(code)
    print(df4)
