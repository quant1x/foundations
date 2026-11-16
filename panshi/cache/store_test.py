# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""`cron_cache` 的用例: 失效、淘汰、计数与异常口径。

运行: python -m panshi.cache.store_test
"""

from datetime import datetime, timezone

from panshi.cache import cron_cache

UTC = timezone.utc

_failures = []


def _dt(*args: int) -> datetime:
    """按 UTC 组一个时刻, 省掉每处都写 `tzinfo=UTC`

    :param args: 透传给 `datetime.datetime` 的位置参数(年月日时分秒)
    :return: 带 UTC 时区的时刻
    """
    return datetime(*args, tzinfo=UTC)


def check(name: str, condition: bool, detail: str = "") -> None:
    """记一条断言结果: 通过打印 `ok`, 失败登记并打印失败详情

    :param name: 用例名
    :param condition: 断言结果
    :param detail: 失败时附带的说明
    """
    if condition:
        print(f"ok   {name}")
    else:
        _failures.append(name)
        print(f"FAIL {name}" + (f" | {detail}" if detail else ""))


class FakeClock:
    """可拨动的时钟, 只用于用例。"""

    def __init__(self, moment: datetime):
        """**建时钟**: 定在某个时刻上, 之后由用例手工拨动

        :param moment: 初始时刻
        """
        self.moment = moment

    def __call__(self) -> datetime:
        """取当前时刻(供 `debug_clock` 调用)

        :return: 最后一次拨到的时刻
        """
        return self.moment


_clock = FakeClock(_dt(2026, 10, 31, 9, 0))
_calls = []


@cron_cache("0 * * * *", debug_clock=_clock)
def load(name: str = "x") -> int:
    """被装饰的取样函数: 每次真实调用都记一笔

    :param name: 调用标识, 参与组键
    :return: 截至本次的调用次数
    """
    _calls.append(name)
    return len(_calls)


check("首次未命中", load() == 1 and load.cache_info().misses == 1)
check("同分钟内命中", load() == 1 and load.cache_info().hits == 1)
_clock.moment = _dt(2026, 10, 31, 9, 59, 59)
check("触发点前仍命中", load() == 1 and len(_calls) == 1)
_clock.moment = _dt(2026, 10, 31, 10, 0)
check("到触发点重算", load() == 2 and len(_calls) == 2)
check("计数", load.cache_info() == (2, 2, 128, 1), f"cache_info={load.cache_info()}")

_clock = FakeClock(_dt(2026, 10, 31, 9, 0))


@cron_cache("0 * * * *", maxsize=1, debug_clock=_clock)
def one(value: int) -> int:
    """容量为 1 的被装饰函数, 用于验证 LRU 淘汰

    :param value: 原样返回的取值
    :return: 传入的取值
    """
    return value


one(1)
one(2)
one(1)
check("LRU 淘汰", one.cache_info() == (0, 3, 1, 1), f"cache_info={one.cache_info()}")

_clock = FakeClock(_dt(2026, 10, 31, 9, 0))


@cron_cache("0 * * * *", maxsize=0, debug_clock=_clock)
def passthrough(value: int) -> int:
    """`maxsize=0` 下的被装饰函数: 只透传, 不缓存

    :param value: 原样返回的取值
    :return: 传入的取值
    """
    return value


passthrough(1)
passthrough(1)
check(
    "maxsize=0 只透传",
    passthrough.cache_info() == (0, 2, 0, 0),
    f"cache_info={passthrough.cache_info()}",
)

_clock = FakeClock(_dt(2026, 10, 31, 9, 0))


@cron_cache("0 * * * *", debug_clock=_clock)
def boom() -> None:
    """必然抛异常的被装饰函数, 用于验证异常不入缓存

    :raises RuntimeError: 每次调用都抛
    """
    raise RuntimeError("boom")


for _ in range(2):
    try:
        boom()
    except RuntimeError:
        pass
check("异常不入缓存", boom.cache_info() == (0, 2, 128, 0), f"cache_info={boom.cache_info()}")

_clock = FakeClock(_dt(2026, 10, 31, 9, 0))


@cron_cache("0 * * * *", debug_clock=_clock)
def keyed(a: int, b: int = 0) -> str:
    """多参数被装饰函数, 用于验证按键隔离

    :param a: 第一个位置参数
    :param b: 第二个参数, 以关键字形式传入
    :return: `a-b` 文本
    """
    return f"{a}-{b}"


keyed(1, b=2)
keyed(1, b=2)
keyed(2, b=2)
check("按键隔离", keyed.cache_info() == (1, 2, 128, 2), f"cache_info={keyed.cache_info()}")

keyed.cache_clear()
check("cache_clear 清空", keyed.cache_info() == (0, 0, 128, 0), f"cache_info={keyed.cache_info()}")

_clock = FakeClock(_dt(2026, 10, 31, 9, 0))


@cron_cache("0 * * * *", debug_clock=_clock)
def purged(key: str) -> str:
    """用于验证 `purge_expired` 的被装饰函数

    :param key: 原样返回的取值, 也是组键
    :return: 传入的取值
    """
    return key


purged("a")  # 09:00 写入, 10:00 到期
_clock.moment = _dt(2026, 10, 31, 10, 0)
purged("b")  # 10:00 写入, 11:00 到期
check("purge_expired 删过期", purged.purge_expired() == 1, f"info={purged.cache_info()}")
check("purge_expired 保留未过期", purged.cache_info().currsize == 1, f"info={purged.cache_info()}")
check("purge_expired 不动计数", purged.cache_info().misses == 2, f"info={purged.cache_info()}")
check("再次 purge 无过期", purged.purge_expired() == 0, f"info={purged.cache_info()}")

check(
    "cache_parameters",
    load.cache_parameters() == {"expr": "0 * * * *", "maxsize": 128, "tz": "UTC"},
    f"parameters={load.cache_parameters()}",
)
check("保留 __wrapped__", load.__wrapped__.__name__ == "load" and load.__name__ == "load")

try:
    cron_cache("0 * * * *", maxsize=-1)
except ValueError:
    check("非法 maxsize", True)
else:
    check("非法 maxsize", False, "maxsize=-1 未抛 ValueError")

print()
if _failures:
    print(f"FAILED: {', '.join(_failures)}")
    raise SystemExit(1)
print("all checks passed")
