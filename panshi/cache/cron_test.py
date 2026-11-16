# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""`CronSchedule` 的用例: 触发点计算与非法表达式。

运行: python -m panshi.cache.cron_test
"""

from datetime import datetime, timezone

from panshi.cache.cron import CronSchedule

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

print()
if _failures:
    print(f"FAILED: {', '.join(_failures)}")
    raise SystemExit(1)
print("all checks passed")
