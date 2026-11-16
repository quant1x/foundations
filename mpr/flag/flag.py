# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""Go `flag` 包语义的命令行解析 —— 解析规则、报错文本与 usage 版式都对齐 Go。

解析规则与 Go 一致: flag 以 `-` 或 `--` 开头, 值写在 `=` 之后或紧跟下一个参数;
布尔 flag 不带值即为真; 遇到第一个非 flag 参数或 `--` 即停止解析, 其余原样留给调用方。

    fs = FlagSet("demo")
    verbose = fs.bool("v", False, "verbose")
    count = fs.int("count", 1, "how many")
    fs.parse(["-v", "-count=3", "file.txt"])
    verbose.value, count.value, fs.args  # -> True, 3, ["file.txt"]

`-h` / `-help` 在未定义同名 flag 时打印 usage 并抛出 `HelpRequested`; 其余错误打印错误与
usage 后抛出 `FlagError`。`ErrorHandling.EXIT_ON_ERROR` 改为 `SystemExit(0)` / `SystemExit(2)`,
与 Go 的退出码一致。

本模块只做解析与 usage 渲染, **不读环境变量、不读配置文件、不做子命令分发**。
"""

from __future__ import annotations

import math
import sys
from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum, auto
from typing import Any, Callable, Sequence, TextIO, TypeVar

__all__ = [
    "BoolValue",
    "ErrorHandling",
    "Flag",
    "FlagError",
    "FlagSet",
    "FloatValue",
    "FuncValue",
    "HelpRequested",
    "IntValue",
    "StringValue",
    "Value",
    "unquote_usage",
]


class ErrorHandling(Enum):
    """参数出错时的处理方式, 对应 Go 的 `ErrorHandling`。

    Python 没有 recover, `PANIC_ON_ERROR` 与 `CONTINUE_ON_ERROR` 都表现为向上抛出异常。
    """

    CONTINUE_ON_ERROR = auto()
    EXIT_ON_ERROR = auto()
    PANIC_ON_ERROR = auto()


class FlagError(ValueError):
    """参数解析失败; Continue / Panic 模式下由 `FlagSet.parse` 抛出。"""


class HelpRequested(FlagError):
    """`-h` / `-help` 请求帮助: usage 已打印, 不消费未定义的 flag。"""


class Value(ABC):
    """flag 取值的统一接口, 对应 Go 的 `flag.Value`。

    自定义类型继承本类并实现 `string()` / `set()`; `set()` 以 `ValueError` 表示取值非法,
    错误文本会原样带进 Go 风格的报错里。
    """

    #: usage 里未用反引号指定占位名时展示的类型名; 布尔 flag 为空串。
    type_name = "value"

    @property
    def value(self) -> Any:
        """当前取值; 具体类型由子类收窄。

        :return: 已解析的取值; 基类无状态, 恒为 `None`
        """
        return None

    def is_bool_flag(self) -> bool:
        """是否布尔 flag: 为真时省略值即取 `true`, 不再消费下一个参数。

        :return: 布尔 flag 为真, 其余为假
        """
        return False

    def zero_string(self) -> str:
        """零值的字符串形式, 用于决定 usage 里是否打印 `(default ...)`。

        :return: 零值的字符串形式; 基类为空串
        """
        return ""

    @abstractmethod
    def string(self) -> str:
        """**渲染取值**: 当前值的字符串形式, usage 与默认值比较都用它。

        :return: 当前值的字符串形式
        """
        raise NotImplementedError(f"{type(self).__name__} 未提供取值渲染: 须实现 string()")

    @abstractmethod
    def set(self, text: str) -> None:
        """**写入取值**: 解析并写入, 非法输入抛 `ValueError`。

        :param text: 命令行上给出的原始文本(已去掉 flag 名与 `=`)
        :raises ValueError: 文本不符合该类型的取值语法
        """
        raise NotImplementedError(f"{type(self).__name__} 未提供取值解析: 须实现 set()")


class StringValue(Value):
    """字符串取值: 原样保存, 不做转义与去引号。"""

    type_name = "string"

    def __init__(self, value: str = "") -> None:
        """**建值**: 以给定字符串作为初值

        :param value: 初值
        """
        self._value = value

    @property
    def value(self) -> str:
        """当前取值

        :return: 已保存的字符串
        """
        return self._value

    def string(self) -> str:
        """当前取值的字符串形式

        :return: 已保存的字符串
        """
        return self._value

    def set(self, text: str) -> None:
        """写入取值, 任何文本都合法

        :param text: 待保存的文本
        """
        self._value = text


class BoolValue(Value):
    """布尔取值: 只认 Go `strconv.ParseBool` 的写法(1/0、t/f、TRUE/FALSE 等)。"""

    type_name = ""

    def __init__(self, value: bool = False) -> None:
        """**建值**: 以给定布尔作为初值

        :param value: 初值, 按真值性转换
        """
        self._value = bool(value)

    @property
    def value(self) -> bool:
        """当前取值

        :return: 已保存的布尔
        """
        return self._value

    def is_bool_flag(self) -> bool:
        """是否布尔 flag

        :return: 恒为真
        """
        return True

    def zero_string(self) -> str:
        """零值的字符串形式

        :return: 恒为 `false`
        """
        return "false"

    def string(self) -> str:
        """当前取值的字符串形式

        :return: `true` 或 `false`
        """
        return "true" if self._value else "false"

    def set(self, text: str) -> None:
        """按 Go 的布尔写法解析并写入

        :param text: 布尔文本
        :raises ValueError: 不在 Go 接受的写法内
        """
        self._value = _parse_bool(text)


class IntValue(Value):
    """64 位有符号整型取值: 语法与范围按 Go `strconv.ParseInt(s, 0, 64)`。"""

    type_name = "int"

    def __init__(self, value: int = 0) -> None:
        """**建值**: 以给定整数作为初值

        :param value: 初值
        """
        self._value = int(value)

    @property
    def value(self) -> int:
        """当前取值

        :return: 已保存的整数
        """
        return self._value

    def zero_string(self) -> str:
        """零值的字符串形式

        :return: 恒为 `0`
        """
        return "0"

    def string(self) -> str:
        """当前取值的字符串形式

        :return: 十进制整数文本
        """
        return str(self._value)

    def set(self, text: str) -> None:
        """按 Go 的整型写法解析并写入

        :param text: 整数文本, 支持 0x / 0b / 0o / 前导 0 与下划线
        :raises ValueError: 语法非法或超出 int64 范围
        """
        self._value = _parse_int64(text)


class FloatValue(Value):
    """64 位浮点取值: 语法与范围按 Go `strconv.ParseFloat(s, 64)`。"""

    type_name = "float"

    def __init__(self, value: float = 0.0) -> None:
        """**建值**: 以给定浮点作为初值

        :param value: 初值
        """
        self._value = float(value)

    @property
    def value(self) -> float:
        """当前取值

        :return: 已保存的浮点
        """
        return self._value

    def zero_string(self) -> str:
        """零值的字符串形式

        :return: 恒为 `0`
        """
        return "0"

    def string(self) -> str:
        """当前取值的字符串形式

        :return: 最短十进制写法, 与 Go `%v` 在常见范围内一致
        """
        return _format_float(self._value)

    def set(self, text: str) -> None:
        """按 Go 的浮点写法解析并写入

        :param text: 浮点文本, 支持十进制、十六进制与 Inf / NaN
        :raises ValueError: 语法非法或溢出
        """
        self._value = _parse_float64(text)


class FuncValue(Value):
    """把取值直接交给回调, 不保存状态, 对应 Go 的 `Func`。"""

    def __init__(self, fn: Callable[[str], None]) -> None:
        """**建值**: 绑定接收取值的回调

        :param fn: 每次 `set()` 时被调用的函数, 入参是命令行上的原始文本
        """
        self._fn = fn

    def string(self) -> str:
        """当前取值的字符串形式

        :return: 恒为空串 —— 回调式 flag 没有可渲染的状态
        """
        return ""

    def set(self, text: str) -> None:
        """把文本原样交给回调

        :param text: 命令行上给出的原始文本
        """
        self._fn(text)


@dataclass(slots=True)
class Flag:
    """注册到 `FlagSet` 的一项 flag。

    :param name: flag 名, 不含前导 `-`
    :param usage: 用法说明, 可用反引号包住占位名(如 `` `file` ``)
    :param value: 取值对象, 承担解析与渲染
    :param default: 注册时的取值快照文本, 用于 usage 的 `(default ...)`
    """

    name: str
    usage: str
    value: Value
    #: 注册时的取值快照, 用于 usage 的 `(default ...)`。
    default: str


_V = TypeVar("_V", bound=Value)


class FlagSet:
    """一组 flag 及其解析状态, 对应 Go 的 `flag.FlagSet`。

    每个解析器各自持有注册表与剩余参数, 不使用模块级全局状态。
    """

    def __init__(
        self,
        name: str = "",
        error_handling: ErrorHandling = ErrorHandling.CONTINUE_ON_ERROR,
        output: TextIO | None = None,
    ) -> None:
        """**建解析器**: 空注册表, 尚未解析

        :param name: 解析器名, 只用于 usage 首行(`Usage of <name>:`)与报错前缀
        :param error_handling: 出错时的处理方式
        :param output: 错误与 usage 的去向; 缺省取 `sys.stderr`
        """
        self._name = name
        self.error_handling = error_handling
        self._output = output
        self._formal: dict[str, Flag] = {}
        self._actual: dict[str, Flag] = {}
        self._args: list[str] = []
        self._parsed = False
        self.usage: Callable[[], None] = self._default_usage

    @property
    def name(self) -> str:
        """解析器名

        :return: 构造时给出的名字, 未给出则为空串
        """
        return self._name

    @property
    def output(self) -> TextIO:
        """错误与 usage 的输出去向; 未指定时取当前的 `sys.stderr`。

        :return: 输出去向
        """
        return sys.stderr if self._output is None else self._output

    @output.setter
    def output(self, stream: TextIO | None) -> None:
        """改输出方向

        :param stream: 新的输出去向; `None` 表示回到 `sys.stderr`
        """
        self._output = stream

    @property
    def parsed(self) -> bool:
        """是否已调用过 `parse()`

        :return: 已解析为真
        """
        return self._parsed

    @property
    def nflag(self) -> int:
        """本次解析实际设置过的 flag 数。

        :return: 设置过的 flag 个数
        """
        return len(self._actual)

    @property
    def narg(self) -> int:
        """解析停止后剩余的参数个数。

        :return: 剩余参数个数
        """
        return len(self._args)

    @property
    def args(self) -> list[str]:
        """解析停止后剩余的参数, 原样保留(含 `--` 之后的内容)。

        :return: 剩余参数的副本
        """
        return list(self._args)

    def arg(self, index: int) -> str:
        """取第 `index` 个剩余参数

        :param index: 从 0 开始的序号
        :return: 该位置的参数
        :raises IndexError: 序号越界
        """
        return self._args[index]

    def var(self, value: _V, name: str, usage: str) -> _V:
        """注册自定义 `Value`; 重名时抛 `ValueError`。

        :param value: 取值对象
        :param name: flag 名, 不含前导 `-`
        :param usage: 用法说明
        :return: 传入的取值对象, 便于直接持有
        :raises ValueError: 同名 flag 已注册
        """
        if name in self._formal:
            prefix = f"{self._name} " if self._name else ""
            raise ValueError(f"{prefix}flag redefined: {name}")
        self._formal[name] = Flag(name, usage, value, value.string())
        return value

    def bool(self, name: str, default: bool, usage: str) -> BoolValue:
        """注册布尔 flag

        :param name: flag 名
        :param default: 缺省值
        :param usage: 用法说明
        :return: 取值对象
        :raises ValueError: 同名 flag 已注册
        """
        return self.var(BoolValue(default), name, usage)

    def string(self, name: str, default: str, usage: str) -> StringValue:
        """注册字符串 flag

        :param name: flag 名
        :param default: 缺省值
        :param usage: 用法说明
        :return: 取值对象
        :raises ValueError: 同名 flag 已注册
        """
        return self.var(StringValue(default), name, usage)

    def int(self, name: str, default: int, usage: str) -> IntValue:
        """注册整型 flag

        :param name: flag 名
        :param default: 缺省值
        :param usage: 用法说明
        :return: 取值对象
        :raises ValueError: 同名 flag 已注册
        """
        return self.var(IntValue(default), name, usage)

    def float(self, name: str, default: float, usage: str) -> FloatValue:
        """注册浮点 flag

        :param name: flag 名
        :param default: 缺省值
        :param usage: 用法说明
        :return: 取值对象
        :raises ValueError: 同名 flag 已注册
        """
        return self.var(FloatValue(default), name, usage)

    def func(self, name: str, usage: str, fn: Callable[[str], None]) -> FuncValue:
        """注册回调式 flag: 解析到的值交给 `fn`

        :param name: flag 名
        :param usage: 用法说明
        :param fn: 接收取值的回调
        :return: 取值对象
        :raises ValueError: 同名 flag 已注册
        """
        return self.var(FuncValue(fn), name, usage)

    def lookup(self, name: str) -> Flag | None:
        """按名字查已注册的 flag

        :param name: flag 名, 不含前导 `-`
        :return: 已注册的 flag; 未注册返回 `None`
        """
        return self._formal.get(name)

    def set(self, name: str, value: str) -> None:
        """按名字设置取值, 不经过命令行参数。

        :param name: flag 名, 不含前导 `-`
        :param value: 待解析的文本
        :raises FlagError: 该名字未注册
        :raises ValueError: 文本不符合该 flag 的取值语法
        """
        flag = self._formal.get(name)
        if flag is None:
            raise FlagError(f"no such flag -{name}")
        flag.value.set(value)
        self._actual[name] = flag

    def visit_all(self, fn: Callable[[Flag], None]) -> None:
        """按名字升序遍历全部已注册 flag。

        :param fn: 逐项回调
        """
        for name in sorted(self._formal):
            fn(self._formal[name])

    def visit(self, fn: Callable[[Flag], None]) -> None:
        """按名字升序遍历本次实际设置过的 flag。

        :param fn: 逐项回调
        """
        for name in sorted(self._actual):
            fn(self._actual[name])

    def parse(self, args: Sequence[str] | None = None) -> None:
        """解析参数; 不传时取 `sys.argv[1:]`。

        :param args: 参数序列(不含程序名); 缺省取 `sys.argv[1:]`
        :raises HelpRequested: 遇到 `-h` / `-help` 且未定义同名 flag
        :raises FlagError: 语法错误、未定义 flag 或取值非法
        :raises SystemExit: `EXIT_ON_ERROR` 模式下以 0(帮助)或 2(出错)退出
        """
        self._parsed = True
        self._args = list(sys.argv[1:] if args is None else args)
        try:
            while self._parse_one():
                pass
        except HelpRequested:
            if self.error_handling is ErrorHandling.EXIT_ON_ERROR:
                raise SystemExit(0) from None
            raise
        except FlagError:
            # Continue 与 Panic 在 Python 里都向上抛; Go 侧 panic 可 recover, 这里由调用方捕获。
            if self.error_handling is ErrorHandling.EXIT_ON_ERROR:
                raise SystemExit(2) from None
            raise

    def print_defaults(self) -> None:
        """打印全部 flag 的用法, 版式与 Go `PrintDefaults` 一致。"""
        for name in sorted(self._formal):
            flag = self._formal[name]
            line = f"  -{flag.name}"
            placeholder, usage = unquote_usage(flag)
            if placeholder:
                line += " " + placeholder
            if len(line) <= 4:
                line += "\t"
            else:
                line += "\n    \t"
            line += usage.replace("\n", "\n    \t")
            if flag.default != flag.value.zero_string():
                if isinstance(flag.value, StringValue):
                    line += f" (default {_quote(flag.default)})"
                else:
                    line += f" (default {flag.default})"
            print(line, file=self.output)

    def _default_usage(self) -> None:
        """打印 usage 首行与全部 flag 用法, 是 `self.usage` 的缺省实现。"""
        if self._name:
            print(f"Usage of {self._name}:", file=self.output)
        else:
            print("Usage:", file=self.output)
        self.print_defaults()

    def _failf(self, message: str) -> FlagError:
        """打印错误与 usage, 返回待抛出的异常。

        :param message: 报错文本
        :return: 已打印、待由调用方 `raise` 的异常
        """
        err = FlagError(message)
        print(err, file=self.output)
        self.usage()
        return err

    def _parse_one(self) -> bool:
        """解析一个 flag; 没有可解析的 flag 时返回假, `--` 亦终止解析。

        :return: 消费掉一个 flag 为真, 解析应就此停止为假
        :raises HelpRequested: 遇到 `-h` / `-help`
        :raises FlagError: 语法错误、未定义 flag 或取值非法
        """
        if not self._args:
            return False
        text = self._args[0]
        if len(text) < 2 or text[0] != "-":
            return False

        minuses = 1
        if text[1] == "-":
            minuses += 1
            if len(text) == 2:  # "--" 终止 flag 解析
                self._args.pop(0)
                return False

        name = text[minuses:]
        if not name or name[0] in ("-", "="):
            raise self._failf(f"bad flag syntax: {text}")
        self._args.pop(0)

        has_value = False
        value = ""
        eq = name.find("=")
        if eq > 0:  # 等号不能是名字首字符
            value = name[eq + 1:]
            has_value = True
            name = name[:eq]

        flag = self._formal.get(name)
        if flag is None:
            if name in ("help", "h"):
                self.usage()
                raise HelpRequested("flag: help requested")
            raise self._failf(f"flag provided but not defined: -{name}")

        if flag.value.is_bool_flag():
            if has_value:
                try:
                    flag.value.set(value)
                except ValueError as exc:
                    raise self._failf(
                        f"invalid boolean value {_quote(value)} for -{name}: {exc}"
                    ) from None
            else:
                try:
                    flag.value.set("true")
                except ValueError as exc:
                    raise self._failf(f"invalid boolean flag {name}: {exc}") from None
        else:
            if not has_value and self._args:
                value = self._args.pop(0)
                has_value = True
            if not has_value:
                raise self._failf(f"flag needs an argument: -{name}")
            try:
                flag.value.set(value)
            except ValueError as exc:
                raise self._failf(f"invalid value {_quote(value)} for flag -{name}: {exc}") from None

        self._actual[name] = flag
        return True


def unquote_usage(flag: Flag) -> tuple[str, str]:
    """取出 usage 里反引号包住的占位名, 对应 Go 的 `UnquoteUsage`。

    :param flag: 待渲染的 flag
    :return: `(占位名, 去掉反引号后的 usage)`; 未指定时占位名取 `flag.value.type_name`
    """
    usage = flag.usage
    start = usage.find("`")
    if start >= 0:
        end = usage.find("`", start + 1)
        if end >= 0:
            name = usage[start + 1:end]
            return name, usage[:start] + name + usage[end + 1:]
    return flag.value.type_name, usage


def _quote(text: str) -> str:
    """给文本加上双引号并转义反斜杠与双引号, 用于报错与 usage 的默认值展示

    :param text: 原文
    :return: 可直接打印的带引号文本
    """
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _parse_bool(text: str) -> bool:
    """按 Go `strconv.ParseBool` 的写法解析布尔

    :param text: 布尔文本
    :return: 解析结果
    :raises ValueError: 不在 Go 接受的写法内
    """
    if text in ("1", "t", "T", "TRUE", "true", "True"):
        return True
    if text in ("0", "f", "F", "FALSE", "false", "False"):
        return False
    # Go 1.27 起 flag 把 strconv 的语法错误归一为 "parse error"; 详细原因不再外露。
    raise ValueError("parse error")


_INT64_MIN = -(1 << 63)
_INT64_MAX = (1 << 63) - 1
_DIGITS = {
    2: frozenset("01"),
    8: frozenset("01234567"),
    10: frozenset("0123456789"),
    16: frozenset("0123456789abcdefABCDEF"),
}


def _parse_int64(text: str) -> int:
    """按 Go `strconv.ParseInt(s, 0, 64)` 的口径解析: 支持 0x / 0b / 0o / 前导 0 与下划线。

    :param text: 整数文本
    :return: 解析出的整数
    :raises ValueError: 语法非法或超出 int64 范围
    """
    negative = False
    body = text
    if body[:1] in ("+", "-"):
        negative = body[0] == "-"
        body = body[1:]
    if not body:
        raise _bad_int()

    base = 10
    digits = body
    prefixed = False
    if len(body) > 1 and body[0] == "0":
        prefix = body[1].lower()
        if prefix in ("x", "b", "o"):
            base = {"x": 16, "b": 2, "o": 8}[prefix]
            digits = body[2:]
        else:
            base = 8
            digits = body[1:]
        prefixed = True
    if prefixed and digits.startswith("_"):  # 下划线可紧跟进制前缀, 如 0x_1
        digits = digits[1:]
    if not digits or any(ch != "_" and ch not in _DIGITS[base] for ch in digits):
        raise _bad_int()
    try:
        value = int(digits, base)
    except ValueError:
        raise _bad_int() from None

    value = -value if negative else value
    if value < _INT64_MIN or value > _INT64_MAX:
        raise ValueError("value out of range")
    return value


def _bad_int() -> ValueError:
    """构造整型语法错误的异常

    :return: 待抛出的 `ValueError`
    """
    return ValueError("parse error")


def _parse_float64(text: str) -> float:
    """按 Go `strconv.ParseFloat(s, 64)` 的口径解析十进制 / 十六进制浮点与 Inf / NaN。

    :param text: 浮点文本
    :return: 解析出的浮点
    :raises ValueError: 语法非法或溢出
    """
    if not text or text.strip() != text:
        raise _bad_float()
    lower = text.lower()
    sign = ""
    body = lower
    if body[:1] in ("+", "-"):
        sign, body = body[0], body[1:]
    if body == "nan":
        if sign:  # Go 只接受不带符号的 NaN
            raise _bad_float()
        return math.nan
    if body in ("inf", "infinity"):
        return -math.inf if sign == "-" else math.inf

    if body.startswith("0x"):
        cleaned = _clean_hex_float(sign + body)
        if cleaned is None:
            raise _bad_float()
        try:
            value = float.fromhex(cleaned)
        except OverflowError:
            raise ValueError("value out of range") from None
        except ValueError:
            raise _bad_float() from None
    else:
        cleaned = _clean_decimal(sign + body)
        if cleaned is None:
            raise _bad_float()
        try:
            value = float(cleaned)
        except ValueError:
            raise _bad_float() from None
    if math.isinf(value):  # 显式 Inf 已提前返回, 走到这里只能是溢出
        raise ValueError("value out of range")
    return value


def _valid_underscores(part: str, digits: frozenset[str], allow_leading: bool = False) -> bool:
    """下划线只能夹在两个数字之间; `allow_leading` 放行紧跟进制前缀的那一个。

    :param part: 待检查的片段(尾数或指数)
    :param digits: 该进制下合法的数字字符集
    :param allow_leading: 是否放行片段首位的下划线
    :return: 下划线位置全部合法为真
    """
    for index, ch in enumerate(part):
        if ch != "_":
            continue
        prev = part[index - 1] if index > 0 else ""
        nxt = part[index + 1] if index + 1 < len(part) else ""
        if prev and nxt and prev in digits and nxt in digits:
            continue
        if allow_leading and index == 0 and nxt and nxt in digits:
            continue
        return False
    return True


_DECIMAL_DIGITS = frozenset("0123456789")
_HEX_DIGITS = frozenset("0123456789abcdef")


def _clean_decimal(text: str) -> str | None:
    """校验十进制浮点写法并去掉下划线; 非法返回 `None`。

    :param text: 带符号的十进制浮点文本(小写)
    :return: 去掉下划线、可直接交给 `float()` 的文本; 写法非法返回 `None`
    """
    sign = ""
    body = text
    if body[:1] in ("+", "-"):
        sign, body = body[0], body[1:]
    mantissa, sep, exponent = body.partition("e")
    if not mantissa or not any(ch in _DECIMAL_DIGITS for ch in mantissa):
        return None
    if mantissa.count(".") > 1:
        return None
    if any(ch not in _DECIMAL_DIGITS and ch not in "._" for ch in mantissa):
        return None
    if not _valid_underscores(mantissa, _DECIMAL_DIGITS):
        return None
    cleaned = sign + mantissa.replace("_", "")
    if sep:
        esign = ""
        if exponent[:1] in ("+", "-"):
            esign, exponent = exponent[0], exponent[1:]
        if not exponent or any(ch not in _DECIMAL_DIGITS and ch != "_" for ch in exponent):
            return None
        if not _valid_underscores(exponent, _DECIMAL_DIGITS):
            return None
        cleaned += "e" + esign + exponent.replace("_", "")
    return cleaned


def _clean_hex_float(text: str) -> str | None:
    """校验 Go 的十六进制浮点写法(p 指数必需)并去掉下划线; 非法返回 `None`。

    :param text: 带符号的十六进制浮点文本(小写)
    :return: 交给 `float.fromhex()` 的文本; 写法非法返回 `None`
    """
    sign = ""
    body = text
    if body[:1] in ("+", "-"):
        sign, body = body[0], body[1:]
    if not body.startswith("0x"):
        return None
    mantissa, sep, exponent = body[2:].partition("p")
    if not sep or not exponent:
        return None
    if mantissa.count(".") > 1 or not any(ch in _HEX_DIGITS for ch in mantissa):
        return None
    if any(ch not in _HEX_DIGITS and ch not in "._" for ch in mantissa):
        return None
    if mantissa.startswith("_"):  # 下划线可紧跟 0x 前缀
        mantissa = mantissa[1:]
        if not mantissa:
            return None
    if not _valid_underscores(mantissa, _HEX_DIGITS):
        return None
    esign = ""
    if exponent[:1] in ("+", "-"):
        esign, exponent = exponent[0], exponent[1:]
    if not exponent or any(ch not in _DECIMAL_DIGITS and ch != "_" for ch in exponent):
        return None
    if not _valid_underscores(exponent, _DECIMAL_DIGITS):
        return None
    return f"{sign}0x{mantissa.replace('_', '')}p{esign}{exponent.replace('_', '')}"


def _bad_float() -> ValueError:
    """构造浮点语法错误的异常

    :return: 待抛出的 `ValueError`
    """
    return ValueError("parse error")


def _format_float(value: float) -> str:
    """浮点的最短十进制写法: 整数值去掉 `.0`, 与 Go `%v` 在常见范围内一致。

    :param value: 待渲染的浮点
    :return: 渲染后的文本
    """
    if math.isnan(value):
        return "NaN"
    if math.isinf(value):
        return "+Inf" if value > 0 else "-Inf"
    text = repr(value)
    if "e" in text or "E" in text:
        return text
    return text[:-2] if text.endswith(".0") else text
