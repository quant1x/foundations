# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""`panshi.cache` 的用例: 触发点计算、非法表达式、缓存失效与淘汰。

运行: python -m panshi.cache._api_test
"""

from datetime import datetime, timezone

from panshi.cache import CronSchedule, cron_cache

UTC = timezone.utc

_failures = []


def _dt(*args: int) -> datetime:
    return datetime(*args, tzinfo=UTC)


def check(name: str, condition: bool, detail: str = "") -> None:
    if condition:
        print(f"ok   {name}")
    else:
        _failures.append(name)
        print(f"FAIL {name}" + (f" | {detail}" if detail else ""))


class FakeClock:
    """可拨动的时钟, 只用于用例。"""

    def __init__(self, moment: datetime):
        self.moment = moment

    def __call__(self) -> datetime:
        return self.moment


_SCHEDULE_CASES = (
    ("每分钟", "* * * * *", _dt(2026, 10, 31, 9, 0), _dt(2026, 10, 31, 9, 1)),
    ("每刻", "*/15 * * * *", _dt(2026, 10, 31, 9, 7), _dt(2026, 10, 31, 9, 15)),
    ("每日九点", "0 9 * * *", _dt(2026, 10, 31, 9, 0), _dt(2026, 11, 1, 9, 0)),
    ("工作日九点半", "30 9 * * 1-5", _dt(2026, 10, 30, 9, 30), _dt(2026, 11, 2, 9, 30)),
    ("日与周取或", "0 0 15 * 1", _dt(2026, 11, 10, 0, 0), _dt(2026, 11, 15, 0, 0)),
    ("日与周取或(周分支)", "0 0 15 * 1", _dt(2026, 11, 16, 0, 0), _dt(2026, 11, 23, 0, 0)),
    ("闰日", "0 0 29 2 *", _dt(2026, 3, 1), _dt(2028, 2, 29)),
    ("跳过不存在的日子", "0 0 31 * *", _dt(2026, 4, 1), _dt(2026, 5, 31)),
    ("周日写作 0", "0 0 * * 0", _dt(2026, 10, 31, 12, 0), _dt(2026, 11, 1, 0, 0)),
    ("周日写作 7", "0 0 * * 7", _dt(2026, 10, 31, 12, 0), _dt(2026, 11, 1, 0, 0)),
    ("列表与区间", "0 6,12,18 1-7 * *", _dt(2026, 10, 31, 20, 0), _dt(2026, 11, 1, 6, 0)),
)

for _name, _expr, _start, _expected in _SCHEDULE_CASES:
    _got = CronSchedule(_expr).next_after(_start)
    check(
        f"next_after/{_name}",
        _got == _expected,
        f"{_expr} 从 {_start.isoformat()} 得到 {_got.isoformat()}, 期望 {_expected.isoformat()}",
    )

_invalid = (
    ("段数不足", "0 0 * *"),
    ("分钟越界", "60 * * * *"),
    ("区间反了", "0 0 5-1 * *"),
    ("步长为零", "*/0 * * * *"),
    ("空列表项", "0 0 * * 1,,2"),
    ("永不触发", "0 0 30 2 *"),
)
for _name, _expr in _invalid:
    try:
        CronSchedule(_expr)
    except ValueError:
        check(f"invalid/{_name}", True)
    else:
        check(f"invalid/{_name}", False, f"{_expr!r} 未抛 ValueError")

_shanghai = CronSchedule("0 9 * * *", tz="Asia/Shanghai")
check(
    "时区按墙钟解释",
    _shanghai.next_after(_dt(2026, 10, 31, 0, 0)) == _dt(2026, 10, 31, 1, 0),
    "上海 09:00 应为 UTC 01:00",
)
check("matches 命中", CronSchedule("0 9 * * 1-5").matches(_dt(2026, 11, 2, 9, 0)))
check("matches 非整分", not CronSchedule("0 9 * * 1-5").matches(_dt(2026, 11, 2, 9, 0, 1)))
check("matches 周末", not CronSchedule("0 9 * * 1-5").matches(_dt(2026, 10, 31, 9, 0)))

_clock = FakeClock(_dt(2026, 10, 31, 9, 0))
_calls = []


@cron_cache("0 * * * *", debug_clock=_clock)
def load(name: str = "x") -> int:
    _calls.append(name)
    return len(_calls)


check("首次未命中", load() == 1 and load.cache_info().misses == 1)
check("同分钟内命中", load() == 1 and load.cache_info().hits == 1)
_clock.moment = _dt(2026, 10, 31, 9, 59, 59)
check("触发点前仍命中", load() == 1 and len(_calls) == 1)
_clock.moment = _dt(2026, 10, 31, 10, 0)
check("到触发点重算", load() == 2 and len(_calls) == 2)
check(
    "计数",
    load.cache_info() == (2, 2, 128, 1),
    f"cache_info={load.cache_info()}",
)

_clock = FakeClock(_dt(2026, 10, 31, 9, 0))


@cron_cache("0 * * * *", maxsize=1, debug_clock=_clock)
def one(value: int) -> int:
    return value


one(1)
one(2)
one(1)
check("LRU 淘汰", one.cache_info() == (0, 3, 1, 1), f"cache_info={one.cache_info()}")

_clock = FakeClock(_dt(2026, 10, 31, 9, 0))


@cron_cache("0 * * * *", maxsize=0, debug_clock=_clock)
def passthrough(value: int) -> int:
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
    return f"{a}-{b}"


keyed(1, b=2)
keyed(1, b=2)
keyed(2, b=2)
check(
    "按键隔离",
    keyed.cache_info() == (1, 2, 128, 2),
    f"cache_info={keyed.cache_info()}",
)

keyed.cache_clear()
check("cache_clear 清空", keyed.cache_info() == (0, 0, 128, 0), f"cache_info={keyed.cache_info()}")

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
