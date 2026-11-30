# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""`FlagSet` 的用例: 解析规则、Go 风格的错误与 usage 输出。

运行: python -m mpr.flag.flag_test
"""

import io
import math

from typing import cast

from mpr.flag import (
    ErrorHandling,
    FlagError,
    FlagSet,
    HelpRequested,
    Value,
    unquote_usage,
)

_failures = []


def check(name: str, condition: bool, detail: str = "") -> None:
    """记一条断言: 失败时不中断, 跑完统一以非零退出码收尾

    :param name: 断言名, 输出与失败汇总都用它
    :param condition: 断言结果
    :param detail: 失败时附带的现场信息
    """
    if condition:
        print(f"ok   {name}")
    else:
        _failures.append(name)
        print(f"FAIL {name}" + (f" | {detail}" if detail else ""))


def output_text(fs: FlagSet) -> str:
    """读取测试写入的输出缓冲

    :param fs: 待解析的命令行集合
    :return: 缓冲中的文本
    """
    return cast(io.StringIO, fs.output).getvalue()


def _parse_error(args: list[str], **kwargs) -> tuple[str, str]:
    """跑一次注定失败的解析, 取异常文本与当时的输出

    :param args: 待解析的命令行
    :param kwargs: 透传给 `FlagSet` 的关键字参数
    :return: (异常文本, 输出内容); 没报错时异常文本为空串
    """
    fs = FlagSet("demo", **kwargs)
    fs.output = io.StringIO()
    fs.bool("v", False, "verbose")
    fs.int("n", 0, "count")
    try:
        fs.parse(args)
    except FlagError as exc:
        return str(exc), output_text(fs)
    return "", output_text(fs)


# ---- 取值形式 ----------------------------------------------------------

fs = FlagSet("demo")
verbose = fs.bool("v", False, "verbose")
count = fs.int("n", 0, "count")
name = fs.string("s", "", "name")
fs.parse(["-v", "-n", "3", "--s=x"])
check("基本解析", verbose.value is True and count.value == 3 and name.value == "x")
check("parsed", fs.parsed)
check("nflag", fs.nflag == 3)
check("args 为空", fs.args == [] and fs.narg == 0)

fs = FlagSet("demo")
count = fs.int("n", 0, "count")
fs.parse(["-n=-5", "--n=7"])
check("重复 flag 后者覆盖", count.value == 7 and fs.nflag == 1)

fs = FlagSet("demo")
name = fs.string("s", "", "name")
fs.parse(["-s=a=b", "-s="])
check("等号后的值可含等号且可为空", name.value == "")

fs = FlagSet("demo")
verbose = fs.bool("v", False, "verbose")
fs.parse(["-v=false", "rest"])
check("布尔显式取假", verbose.value is False)
check("布尔显式取值后继续解析", fs.args == ["rest"])

fs = FlagSet("demo")
verbose = fs.bool("v", False, "verbose")
fs.parse(["--v=1"])
check("布尔取 1", verbose.value is True)

fs = FlagSet("demo")
verbose = fs.bool("v", False, "verbose")
fs.parse(["-v", "false"])
check("布尔不消费下一个参数", verbose.value is True and fs.args == ["false"])

fs = FlagSet("demo")
count = fs.int("n", 0, "count")
fs.parse(["-n", "-5"])
check("非布尔取下一个参数(负号)", count.value == -5)

# ---- 停止条件 ----------------------------------------------------------

fs = FlagSet("demo")
verbose = fs.bool("v", False, "verbose")
fs.parse(["run", "-v"])
check("首个非 flag 参数即停止", verbose.value is False and fs.args == ["run", "-v"])

fs = FlagSet("demo")
verbose = fs.bool("v", False, "verbose")
fs.parse(["-v", "--", "-v"])
check("`--` 终止解析", verbose.value is True and fs.args == ["-v"])

fs = FlagSet("demo")
fs.parse(["--"])
check("`--` 不留在剩余参数里", fs.args == [])

fs = FlagSet("demo")
fs.parse(["-"])
check("单个 `-` 是位置参数", fs.args == ["-"])

fs = FlagSet("demo")
fs.parse(["a", "b"])
check("位置参数", fs.args == ["a", "b"] and fs.arg(1) == "b" and fs.narg == 2)

# ---- 错误 --------------------------------------------------------------

text, output = _parse_error(["-z"])
check("未定义 flag", text == "flag provided but not defined: -z", text)
check("错误后打印 usage", output.startswith("flag provided but not defined: -z\nUsage of demo:\n"), output)

text, _ = _parse_error(["---x"])
check("三连字符是非法语法", text == "bad flag syntax: ---x", text)

text, _ = _parse_error(["--=x"])
check("等号开头是非法语法", text == "bad flag syntax: --=x", text)

text, _ = _parse_error(["-=x"])
check("单横线后等号是非法语法", text == "bad flag syntax: -=x", text)

text, _ = _parse_error(["-n"])
check("缺少取值", text == "flag needs an argument: -n", text)

text, _ = _parse_error(["-n", "1", "-5"])
check("负数参数按 flag 名处理", text == "flag provided but not defined: -5", text)

text, _ = _parse_error(["-v=maybe"])
check(
    "布尔取值报错",
    text == 'invalid boolean value "maybe" for -v: parse error',
    text,
)

# ---- 帮助 --------------------------------------------------------------

fs = FlagSet("demo")
fs.output = io.StringIO()
fs.bool("v", False, "verbose")
try:
    fs.parse(["-h"])
except HelpRequested as exc:
    check("`-h` 抛 HelpRequested", str(exc) == "flag: help requested", str(exc))
else:
    check("`-h` 抛 HelpRequested", False, "未抛出")
check("`-h` 打印 usage", output_text(fs) == "Usage of demo:\n  -v\tverbose\n", output_text(fs))

fs = FlagSet("demo")
fs.output = io.StringIO()
try:
    fs.parse(["--help"])
except HelpRequested:
    check("`--help` 同样触发帮助", True)
else:
    check("`--help` 同样触发帮助", False)

fs = FlagSet("demo")
host = fs.string("h", "", "host")
fs.parse(["-h", "example"])
check("自定义 -h 覆盖内建帮助", host.value == "example")

# ---- 退出码 ------------------------------------------------------------

fs = FlagSet("demo", ErrorHandling.EXIT_ON_ERROR)
fs.output = io.StringIO()
try:
    fs.parse(["-h"])
except SystemExit as exc:
    check("帮助退出码 0", exc.code == 0, str(exc.code))
else:
    check("帮助退出码 0", False, "未退出")

fs = FlagSet("demo", ErrorHandling.EXIT_ON_ERROR)
fs.output = io.StringIO()
try:
    fs.parse(["-z"])
except SystemExit as exc:
    check("错误退出码 2", exc.code == 2, str(exc.code))
else:
    check("错误退出码 2", False, "未退出")

# ---- 整数 --------------------------------------------------------------

for _text, _expected in (
    ("10", 10),
    ("+10", 10),
    ("-10", -10),
    ("0x10", 16),
    ("0X10", 16),
    ("0b101", 5),
    ("0o17", 15),
    ("017", 15),
    ("0", 0),
    ("1_000", 1000),
    ("0x_10", 16),
):
    fs = FlagSet("demo")
    count = fs.int("n", 0, "count")
    fs.parse(["-n", _text])
    check(f"整数 {_text}", count.value == _expected, str(count.value))

for _text in ("", "abc", "08", "1_", "_1", "1__0", "0x"):
    fs = FlagSet("demo")
    fs.output = io.StringIO()
    fs.int("n", 0, "count")
    try:
        fs.parse([f"-n={_text}"])
    except FlagError as exc:
        expected = f'invalid value "{_text}" for flag -n: parse error'
        check(f"非法整数 {_text!r}", str(exc) == expected, str(exc))
    else:
        check(f"非法整数 {_text!r}", False, "未报错")

for _text in ("9223372036854775808", "-9223372036854775809"):
    fs = FlagSet("demo")
    fs.output = io.StringIO()
    fs.int("n", 0, "count")
    try:
        fs.parse([f"-n={_text}"])
    except FlagError as exc:
        expected = f'invalid value "{_text}" for flag -n: value out of range'
        check(f"整数越界 {_text}", str(exc) == expected, str(exc))
    else:
        check(f"整数越界 {_text}", False, "未报错")

fs = FlagSet("demo")
count = fs.int("n", 0, "count")
fs.parse(["-n=-9223372036854775808"])
check("int64 下界可取", count.value == -(1 << 63))

# ---- 浮点 --------------------------------------------------------------

for _text, _expected in (
    ("3.5", 3.5),
    ("1e3", 1000.0),
    ("-2.25", -2.25),
    (".5", 0.5),
    ("5.", 5.0),
    ("1_0.5", 10.5),
    ("1e1_0", 1e10),
    ("0x1p-2", 0.25),
    ("0x1p0", 1.0),
    ("0x_1p0", 1.0),
    ("0x1p1_0", 1024.0),
    ("0x.8p0", 0.5),
    ("0x1.p0", 1.0),
    ("0x1.8p3", 12.0),
    ("Inf", math.inf),
    ("+Inf", math.inf),
    ("-Infinity", -math.inf),
    ("NaN", math.nan),
):
    fs = FlagSet("demo")
    rate = fs.float("r", 0.0, "rate")
    fs.parse(["-r", _text])
    ok = math.isnan(_expected) and math.isnan(rate.value) or rate.value == _expected
    check(f"浮点 {_text}", ok, str(rate.value))

for _text in ("", "1.2.3", "1e", " 1", "abc", "1_.5", "1._5", "1_e10",
              "_1.0", "1.0_", "1__0.5", "+NaN", "-NaN",
              "0x1.8", "0x1_p0", "0x1p_0", "0x1p", "0x.p0", "0x1p+", "0x1p1_"):
    fs = FlagSet("demo")
    fs.output = io.StringIO()
    fs.float("r", 0.0, "rate")
    try:
        fs.parse([f"-r={_text}"])
    except FlagError as exc:
        expected = f'invalid value "{_text}" for flag -r: parse error'
        check(f"非法浮点 {_text!r}", str(exc) == expected, str(exc))
    else:
        check(f"非法浮点 {_text!r}", False, "未报错")

fs = FlagSet("demo")
fs.output = io.StringIO()
fs.float("r", 0.0, "rate")
for _text in ("1e400", "0x1p99999"):
    try:
        fs.parse([f"-r={_text}"])
    except FlagError as exc:
        expected = f'invalid value "{_text}" for flag -r: value out of range'
        check(f"浮点溢出 {_text}", str(exc) == expected, str(exc))
    else:
        check(f"浮点溢出 {_text}", False, "未报错")

# ---- 注册与遍历 --------------------------------------------------------

fs = FlagSet("demo")
fs.int("n", 0, "count")
try:
    fs.string("n", "", "name")
except ValueError as exc:
    check("重名注册报错", str(exc) == "demo flag redefined: n", str(exc))
else:
    check("重名注册报错", False, "未抛出")

fs = FlagSet("demo")
count = fs.int("n", 0, "count")
verbose = fs.bool("v", False, "verbose")
fs.parse(["-v"])
check("lookup", fs.lookup("n") is not None and fs.lookup("x") is None)

_visited = []
fs.visit(lambda flag: _visited.append(flag.name))
check("visit 只列已设置项", _visited == ["v"], str(_visited))

_all = []
fs.visit_all(lambda flag: _all.append(flag.name))
check("visit_all 升序列全量", _all == ["n", "v"], str(_all))

fs.set("n", "7")
check("programmatic set", count.value == 7 and fs.nflag == 2)

try:
    fs.set("x", "1")
except FlagError as exc:
    check("set 未定义 flag", str(exc) == "no such flag -x", str(exc))
else:
    check("set 未定义 flag", False, "未抛出")

# ---- 自定义类型与 func -------------------------------------------------

class CsvValue(Value):
    type_name = "csv"

    def __init__(self) -> None:
        """构造: 起一份空的取值列表
        """
        self.items: list[str] = []

    def string(self) -> str:
        """取值形式: 各段用逗号连起来

        :return: 逗号分隔的文本
        """
        return ",".join(self.items)

    def set(self, text: str) -> None:
        """收值: 按逗号拆成各段

        :param text: 命令行上的取值
        """
        self.items = text.split(",")


fs = FlagSet("demo")
csv = fs.var(CsvValue(), "csv", "comma separated")
fs.parse(["-csv", "a,b", "-csv=c"])
check("自定义 Value", csv.items == ["c"], str(csv.items))

_seen = []
fs = FlagSet("demo")
fs.func("f", "callback", _seen.append)
fs.parse(["-f", "a", "-f=b"])
check("func 每次调用", _seen == ["a", "b"], str(_seen))


def _reject(_text: str) -> None:
    """自定义类型的回调: 一律抛 `ValueError`, 供测报错透传

    :param _text: 命令行上的取值
    :raises ValueError: 恒抛
    """
    raise ValueError("nope")


fs = FlagSet("demo")
fs.output = io.StringIO()
fs.func("f", "callback", _reject)
try:
    fs.parse(["-f", "x"])
except FlagError as exc:
    check("func 报错透传", str(exc) == 'invalid value "x" for flag -f: nope', str(exc))
else:
    check("func 报错透传", False, "未抛出")

# ---- usage 输出 --------------------------------------------------------

fs = FlagSet("demo")
fs.bool("v", False, "verbose")
fs.int("count", 3, "how many")
fs.string("name", "", "who")
fs.float("rate", 0.5, "rate `ratio`")
fs.string("tag", "x", "tag")
fs.output = io.StringIO()
fs.print_defaults()
expected = (
    "  -count int\n"
    "    \thow many (default 3)\n"
    "  -name string\n"
    "    \twho\n"
    "  -rate ratio\n"
    "    \trate ratio (default 0.5)\n"
    "  -tag string\n"
    "    \ttag (default \"x\")\n"
    "  -v\tverbose\n"
)
check("usage 版式", output_text(fs) == expected, repr(output_text(fs)))

fs = FlagSet("demo")
fs.bool("on", True, "enabled")
fs.output = io.StringIO()
fs.print_defaults()
check("布尔默认值", output_text(fs) == "  -on\n    \tenabled (default true)\n", repr(output_text(fs)))

fs = FlagSet()
fs.string("file", "", "read `path` now")
file_flag = fs.lookup("file")
assert file_flag is not None
_placeholder, _usage = unquote_usage(file_flag)
check("反引号占位名", _placeholder == "path" and _usage == "read path now")

fs = FlagSet()
fs.string("file", "", "read `path now")
file_flag = fs.lookup("file")
assert file_flag is not None
_placeholder, _usage = unquote_usage(file_flag)
check("单个反引号退回类型名", _placeholder == "string" and _usage == "read `path now")

# ---- 状态快照 ----------------------------------------------------------

fs = FlagSet("demo")
count = fs.int("n", 0, "count")
fs.parse(["-n", "3"])
number_flag = fs.lookup("n")
assert number_flag is not None
check("default 保留注册时快照", number_flag.default == "0", number_flag.default)
check("string 去引号写入", number_flag.value.string() == "3")

print()
if _failures:
    print(f"FAILED: {', '.join(_failures)}")
    raise SystemExit(1)
print("all checks passed")
