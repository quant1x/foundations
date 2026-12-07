# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

import os
import time
from enum import Enum
from functools import cache

import pandas as pd

from mpr.base import timestamp
from mpr.config import config


class MarketType(Enum):
    """市场 —— 证券所属的交易场所

    成员取值即该市场的数字代码, 跨语言落盘与传输按此值对齐。
    """
    SHENZHEN = 0  # 深圳
    SHANGHAI = 1  # 上海
    BEIJING = 2  # 北京
    HONGKONG = 21  # 香港
    USA = 22  # 美国


STOCK_DELISTING = "DELISTING"  # 退市

MARKET_SHANGHAI = "sh"  # 上海
MARKET_SHENZHEN = "sz"  # 深圳
MARKET_BEIJING = "bj"  # 北京
MARKET_HONGKONG = "hk"  # 香港
MARKET_USA = "us"  # 美国

MARKET_CN_FIRST_DATE = "19901219"  # 上证指数的第一个交易日
MARKET_CH_FIRST_LISTTIME = "1990-12-19"  # 个股上市日期

MARKET_FLAGS = ["sh", "sz", "SH", "SZ", "bj", "BJ", "hk", "HK", "us", "US"]
MARKET_A_SHARE_FLAGS = ["sh", "sz", "SH", "SZ", "bj", "BJ"]


# Helper functions for string operations
def starts_with(s: str, prefixes) -> bool:
    """判前缀: `s` 是否以 `prefixes` 中任意一个前缀开头

    :param s: 待判字符串
    :param prefixes: 前缀集合, 可迭代
    :return: 命中任一前缀即为 `True`
    """
    return any(s.startswith(prefix) for prefix in prefixes)


def ends_with(s: str, suffixes) -> bool:
    """判后缀: `s` 是否以 `suffixes` 中任意一个后缀结尾

    :param s: 待判字符串
    :param suffixes: 后缀集合, 可迭代
    :return: 命中任一后缀即为 `True`
    """
    return any(s.endswith(suffix) for suffix in suffixes)


def get_security_code(market: MarketType, symbol: str) -> str:
    """拼代码: 按市场把裸代码拼成带市场前缀的证券代码

    港股取前 5 位、其余市场取前 6 位, 多余位数截掉。

    :param market: 目标市场
    :param symbol: 裸代码, 前后空白会被去掉
    :return: `<市场前缀><代码>`, 形如 `sh600519`
    """
    symbol = symbol.strip()
    if market == MarketType.USA:
        return f"{MARKET_USA}{symbol}"
    elif market == MarketType.HONGKONG:
        return f"{MARKET_HONGKONG}{symbol[:5]}"
    elif market == MarketType.BEIJING:
        return f"{MARKET_BEIJING}{symbol[:6]}"
    elif market == MarketType.SHENZHEN:
        return f"{MARKET_SHENZHEN}{symbol[:6]}"
    else:  # 默认上海
        return f"{MARKET_SHANGHAI}{symbol[:6]}"


def get_market(symbol: str) -> str:
    """取市场前缀: 从代码的前缀、后缀或号段推断所属市场

    先看是否自带前缀 (`sh600519`), 再看是否自带后缀 (`600519.SH`), 两者都没有才按号段推断; 认不出时归上海。

    :param symbol: 证券代码, 前后空白会被去掉
    :return: 市场前缀, 取 `sh` / `sz` / `bj` / `hk` / `us` 之一
    """
    symbol = symbol.strip()
    # 检查前缀
    if starts_with(symbol, MARKET_FLAGS):
        return symbol[:2].lower()
    # 检查后缀（如.SZ）
    if ends_with(symbol, MARKET_FLAGS):
        return symbol[-2:].lower()
    # 详细匹配规则
    if starts_with(symbol, ["50", "51", "60", "68", "90", "110", "113", "132", "204"]):
        return "sh"
    elif starts_with(symbol, ["00", "12", "13", "18", "15", "16", "20", "30", "39", "115", "1318"]):
        return "sz"
    elif starts_with(symbol, ["5", "6", "9", "7"]) or starts_with(symbol, ["88"]):
        return "sh"
    elif starts_with(symbol, ["4", "8"]):
        return "bj"
    return "sh"  # 默认上海


def get_market_id(symbol: str) -> MarketType:
    """取市场枚举: 把证券代码换成 `MarketType`

    :param symbol: 证券代码
    :return: 对应的 `MarketType`, 市场认不出时归上海
    """
    market = get_market(symbol)
    if market == "sh":
        return MarketType.SHANGHAI
    elif market == "sz":
        return MarketType.SHENZHEN
    elif market == "bj":
        return MarketType.BEIJING
    elif market == "hk":
        return MarketType.HONGKONG
    elif market == "us":
        return MarketType.USA
    return MarketType.SHANGHAI


def detect_market(symbol: str) -> tuple[MarketType, str, str]:
    """拆解代码: 一次取出市场枚举、市场前缀与剥离前缀后的裸代码

    前缀 (`sh600000`) 与后缀 (`600000.SH`) 两种写法都支持, 剥离时兼容中间带点。

    :param symbol: 证券代码, 前后空白会被去掉
    :return: `(市场枚举, 市场前缀, 裸代码)` 三元组
    """
    code = symbol.strip()
    market = "sh"
    # 处理前缀（如sh600000）
    if starts_with(code, MARKET_FLAGS):
        market = code[:2].lower()
        code = code[2:].lstrip('.')  # 兼容带点的格式
    # 处理后缀（如600000.SH）
    elif ends_with(code, MARKET_FLAGS):
        market = code[-2:].lower()
        code = code[:-3].rstrip('.')  # 移除后缀
    # 详细匹配规则
    elif starts_with(code, ["50", "51", "60", "68", "90", "110", "113", "132", "204"]):
        market = "sh"
    elif starts_with(code, ["00", "12", "13", "18", "15", "16", "20", "30", "39", "115", "1318"]):
        market = "sz"
    elif starts_with(code, ["5", "6", "9", "7"]) or starts_with(code, ["88"]):
        market = "sh"
    elif starts_with(code, ["4", "8"]):
        market = "bj"
    # 确定MarketType
    market_id = get_market_id(market)
    return market_id, market, code


# 判断函数系列
def assert_index_by_market_and_code(market_id: MarketType, symbol: str) -> bool:
    """判指数: 按市场与裸代码判断是否为指数

    沪市看 `000` / `880` / `881` 开头, 深市看 `399` 开头。

    :param market_id: 市场
    :param symbol: 裸代码, 前后空白会被去掉
    :return: 是指数为 `True`
    """
    symbol = symbol.strip()
    if market_id == MarketType.SHANGHAI and starts_with(symbol, ["000", "880", "881"]) or market_id == MarketType.SHENZHEN and starts_with(symbol, ["399"]):
        return True
    return False


def assert_index_by_security_code(security_code: str) -> bool:
    """判指数: 按完整证券代码判断是否为指数

    先拆出市场与裸代码, 再交给 `assert_index_by_market_and_code`。

    :param security_code: 证券代码, 可带市场前缀或后缀
    :return: 是指数为 `True`
    """
    market_id, _, code = detect_market(security_code)
    return assert_index_by_market_and_code(market_id, code)


def assert_etf_by_market_and_code(market_id: MarketType, symbol: str) -> bool:
    """判 ETF: 按市场与裸代码判断是否为 ETF

    仅沪市 `510` 开头算 ETF。

    :param market_id: 市场
    :param symbol: 裸代码, 前后空白会被去掉
    :return: 是 ETF 为 `True`
    """
    symbol = symbol.strip()
    return market_id == MarketType.SHANGHAI and starts_with(symbol, ["510"])


def assert_stock_by_market_and_code(market_id: MarketType, symbol: str) -> bool:
    """判个股: 按市场与裸代码判断是否为个股

    沪市 `60` / `68` / `510` 开头、深市 `00` / `30` 开头算个股。

    :param market_id: 市场
    :param symbol: 裸代码, 前后空白会被去掉
    :return: 是个股为 `True`
    """
    symbol = symbol.strip()
    if market_id == MarketType.SHANGHAI and starts_with(symbol, ["60", "68", "510"]) or market_id == MarketType.SHENZHEN and starts_with(symbol, ["00", "30"]):
        return True
    return False


# 其他工具函数
def correct_security_code(security_code: str) -> str:
    """规整代码: 把任意写法的代码统一成 `<市场前缀><裸代码>`

    :param security_code: 证券代码, 可带市场前缀或后缀
    :return: 规整后的代码; 入参为空串时原样返回空串
    """
    if not security_code:
        return ""
    _, market, code = detect_market(security_code)
    return f"{market}{code}"


class TargetKind(Enum):
    """标的类型 —— 证券代码对应的品种

    成员取值为品种代码: `STOCK`=0 / `INDEX`=1 / `BLOCK`=2 / `ETF`=3。
    """
    STOCK = 0
    INDEX = 1
    BLOCK = 2
    ETF = 3


def assert_code(security_code: str) -> TargetKind:
    """判标的类型: 按市场与裸代码判断标的属于哪个品种

    :param security_code: 证券代码, 可带市场前缀或后缀
    :return: `TargetKind` 之一, 认不出的归 `STOCK`
    """
    market_id, market, code = detect_market(security_code)
    # 板块指数
    if market_id == MarketType.SHANGHAI and starts_with(code, ["880", "881"]):
        return TargetKind.BLOCK
    # 指数
    if market_id == MarketType.SHANGHAI and starts_with(code, ["000"]):
        return TargetKind.INDEX
    if market_id == MarketType.SHENZHEN and starts_with(code, ["399"]):
        return TargetKind.INDEX
    # ETF
    if market_id == MarketType.SHANGHAI and starts_with(code, ["510"]):
        return TargetKind.ETF
    return TargetKind.STOCK


exchange_start_time = '09:15:00'
exchange_end_time = '15:00:00'
# time_range = "09:15:00~11:30:00,13:00:00~15:00:00"
trade_session = timestamp.TimeRange(f'{exchange_start_time}~{exchange_end_time}')


@cache
def __calendar() -> pd.Series:
    """建日历: 从 `meta_path` 下的 `calendar` 文件读交易日序列并缓存

    :return: 交易日一列, 元素为 `YYYY-MM-DD` 文本
    """
    fn = os.path.join(config.meta_path, "calendar")
    df = pd.read_csv(fn)
    return df['date']


def calendar() -> pd.Series:
    """取日历: 取全部交易日

    :return: 交易日一列, 元素为 `YYYY-MM-DD` 文本
    """
    return __calendar()


def fix_trade_date(date_str: str, fmt: str = "%Y-%m-%d") -> str:
    """规整日期: 把日期字符串按指定格式重排

    入参按 `%Y-%m-%d` 解析 (分隔符用 `/` 也能解析), 再按 `fmt` 输出。

    :param date_str: 输入日期字符串, 空串原样返回
    :param fmt: 输出格式
    :return: 指定格式的日期字符串
    :raises ValueError: 入参不是可解析的日期
    """
    from datetime import datetime
    return datetime.strptime(date_str, "%Y-%m-%d").strftime(fmt) if date_str else date_str


def get_today() -> str:
    """取今日: 取系统当前日期

    :return: 当前日期, 形如 `2026-11-16`
    """
    date = time.strftime(timestamp.FORMAT_ONLY_DATE)
    return date


def is_session_pre() -> bool:
    """判盘前: 当前时刻是否早于开盘时刻

    :return: 早于 `exchange_start_time` 为 `True`
    """
    now = time.strftime(timestamp.FORMAT_ONLY_TIME)
    return now < exchange_start_time


def is_session_reg() -> bool:
    """判盘中: 当前时刻是否落在交易时段内

    :return: 落在 `trade_session` 内为 `True`
    """
    now = time.strftime(timestamp.FORMAT_ONLY_TIME)
    return trade_session.is_trading(now)


def is_session_post() -> bool:
    """判盘后: 当前时刻是否晚于收盘时刻

    :return: 晚于 `exchange_end_time` 为 `True`
    """
    now = time.strftime(timestamp.FORMAT_ONLY_TIME)
    return now > exchange_end_time


def last_trade_date(base_date: str | None = None) -> str:
    """取上一交易日: 取基准日之前最近的一个交易日

    基准日是交易日时算当日 (盘前除外, 此时退到上一个交易日); 基准日不是交易日时取它之前最近的一个。

    :param base_date: 基准日期, 格式 `YYYY-MM-DD`; 不传则用当天
    :return: 交易日, 格式 `YYYY-MM-DD`
    """
    calendar_series = __calendar()  # 获取交易日历
    ref_date = base_date if base_date is not None else get_today()  # 确定基准日期
    session_pre = trade_session.is_session_pre() if base_date is None else False  # 仅对当天检查盘前

    # 查找基准日期的位置 (标量入参, searchsorted 返回标量下标)
    idx = int(calendar_series.searchsorted(ref_date))

    # 获取候选日期
    date = calendar_series.iloc[idx]

    # 逻辑判断
    if (str(date) > ref_date) or (str(date) == ref_date and session_pre):
        date = calendar_series.iloc[idx - 1]

    # 确保返回字符串
    return str(date) if not isinstance(date, str) else date


def front_trade_date(n: int = 1, base_date: str | None = None) -> str:
    """取前 N 个交易日: 从基准日往前数第 `n` 个交易日

    基准日的下标按 `searchsorted` 取值后直接前移 `n` 位, 不判断基准日本身是否为交易日; 越过序列左端时取第一个交易日。

    :param n: 向前追溯的交易日数
    :param base_date: 基准日期, 格式 `YYYY-MM-DD`; 不传则用 `last_trade_date()`
    :return: 交易日, 格式 `YYYY-MM-DD`
    """
    dates = __calendar()
    ref_date = base_date if base_date is not None else last_trade_date()

    # searchsorted 对标量入参返回标量下标
    idx = int(dates.searchsorted(ref_date))

    return str(dates.iat[max(0, idx - n)])


def next_trade_date(base_date: str | None = None) -> str:
    """取下一交易日: 取基准日之后的第一个交易日

    :param base_date: 基准日期, 格式 `YYYY-MM-DD`; 不传则用 `last_trade_date()`
    :return: 交易日, 格式 `YYYY-MM-DD`; 基准日已到序列末尾时返回最后一个交易日
    """
    dates = __calendar()
    ref_date = base_date if base_date is not None else last_trade_date()

    # 使用searchsorted高效查找 (标量入参, 返回标量下标)
    idx = int(dates.searchsorted(ref_date, side='right'))

    return str(dates.iloc[min(idx, len(dates) - 1)])


if __name__ == '__main__':
    # 获取市场代码
    print(get_market("600519"))  # 输出: sh
    print(get_market("SZ000001"))  # 输出: sz

    # 修正证券代码
    print(correct_security_code("600519.SH"))  # 输出: sh600519

    # 判断标的类型
    print(assert_code("sh000001"))  # TargetKind.INDEX
    print(assert_code("sz399001"))  # TargetKind.INDEX
    print(assert_code("sh510500"))  # TargetKind.ETF

    a1 = last_trade_date()
    print(type(a1))
    print(a1)
    d1 = last_trade_date()
    print(d1)
    print(front_trade_date())
    print(next_trade_date())
