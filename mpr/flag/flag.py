# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""Go `flag` 包语义的命令行解析。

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
        """当前取值; 具体类型由子类收窄。"""
        return None

    def is_bool_flag(self) -> bool:
        """是否布尔 flag: 为真时省略值即取 `true`, 不再消费下一个参数。"""
        return False

    def zero_string(self) -> str:
        """零值的字符串形式, 用于决定 usage 里是否打印 `(default ...)`。"""
        return ""

    @abstractmethod
    def string(self) -> str:
        """当前值的字符串形式。"""

    @abstractmethod
    def set(self, text: str) -> None:
        """解析并写入取值; 非法输入抛 `ValueError`。"""


class StringValue(Value):
    type_name = "string"

    def __init__(self, value: str = "") -> None:
        self._value = value

    @property
    def value(self) -> str:
        return self._value

    def string(self) -> str:
        return self._value

    def set(self, text: str) -> None:
        self._value = text


class BoolValue(Value):
    type_name = ""

    def __init__(self, value: bool = False) -> None:
        self._value = bool(value)

    @property
    def value(self) -> bool:
        return self._value

    def is_bool_flag(self) -> bool:
        return True

    def zero_string(self) -> str:
        return "false"

    def string(self) -> str:
        return "true" if self._value else "false"

    def set(self, text: str) -> None:
        self._value = _parse_bool(text)


class IntValue(Value):
    type_name = "int"

    def __init__(self, value: int = 0) -> None:
        self._value = int(value)

    @property
    def value(self) -> int:
        return self._value

    def zero_string(self) -> str:
        return "0"

    def string(self) -> str:
        return str(self._value)

    def set(self, text: str) -> None:
        self._value = _parse_int64(text)


class FloatValue(Value):
    type_name = "float"

    def __init__(self, value: float = 0.0) -> None:
        self._value = float(value)

    @property
    def value(self) -> float:
        return self._value

    def zero_string(self) -> str:
        return "0"

    def string(self) -> str:
        return _format_float(self._value)

    def set(self, text: str) -> None:
        self._value = _parse_float64(text)


class FuncValue(Value):
    """把取值直接交给回调, 不保存状态, 对应 Go 的 `Func`。"""

    def __init__(self, fn: Callable[[str], None]) -> None:
        self._fn = fn

    def string(self) -> str:
        return ""

    def set(self, text: str) -> None:
        self._fn(text)


@dataclass(slots=True)
class Flag:
    """注册到 `FlagSet` 的一项 flag。"""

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
        return self._name

    @property
    def output(self) -> TextIO:
        """错误与 usage 的输出去向; 未指定时取当前的 `sys.stderr`。"""
        return sys.stderr if self._output is None else self._output

    @output.setter
    def output(self, stream: TextIO | None) -> None:
        self._output = stream

    @property
    def parsed(self) -> bool:
        return self._parsed

    @property
    def nflag(self) -> int:
        """本次解析实际设置过的 flag 数。"""
        return len(self._actual)

    @property
    def narg(self) -> int:
        """解析停止后剩余的参数个数。"""
        return len(self._args)

    @property
    def args(self) -> list[str]:
        """解析停止后剩余的参数, 原样保留(含 `--` 之后的内容)。"""
        return list(self._args)

    def arg(self, index: int) -> str:
        return self._args[index]

    def var(self, value: _V, name: str, usage: str) -> _V:
        """注册自定义 `Value`; 重名时抛 `ValueError`。"""
        if name in self._formal:
            prefix = f"{self._name} " if self._name else ""
            raise ValueError(f"{prefix}flag redefined: {name}")
        self._formal[name] = Flag(name, usage, value, value.string())
        return value

    def bool(self, name: str, default: bool, usage: str) -> BoolValue:
        return self.var(BoolValue(default), name, usage)

    def string(self, name: str, default: str, usage: str) -> StringValue:
        return self.var(StringValue(default), name, usage)

    def int(self, name: str, default: int, usage: str) -> IntValue:
        return self.var(IntValue(default), name, usage)

    def float(self, name: str, default: float, usage: str) -> FloatValue:
        return self.var(FloatValue(default), name, usage)

    def func(self, name: str, usage: str, fn: Callable[[str], None]) -> FuncValue:
        return self.var(FuncValue(fn), name, usage)

    def lookup(self, name: str) -> Flag | None:
        return self._formal.get(name)

    def set(self, name: str, value: str) -> None:
        """按名字设置取值, 不经过命令行参数。"""
        flag = self._formal.get(name)
        if flag is None:
            raise FlagError(f"no such flag -{name}")
        flag.value.set(value)
        self._actual[name] = flag

    def visit_all(self, fn: Callable[[Flag], None]) -> None:
        """按名字升序遍历全部已注册 flag。"""
        for name in sorted(self._formal):
            fn(self._formal[name])

    def visit(self, fn: Callable[[Flag], None]) -> None:
        """按名字升序遍历本次实际设置过的 flag。"""
        for name in sorted(self._actual):
            fn(self._actual[name])

    def parse(self, args: Sequence[str] | None = None) -> None:
        """解析参数; 不传时取 `sys.argv[1:]`。"""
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
        if self._name:
            print(f"Usage of {self._name}:", file=self.output)
        else:
            print("Usage:", file=self.output)
        self.print_defaults()

    def _failf(self, message: str) -> FlagError:
        """打印错误与 usage, 返回待抛出的异常。"""
        err = FlagError(message)
        print(err, file=self.output)
        self.usage()
        return err

    def _parse_one(self) -> bool:
        """解析一个 flag; 没有可解析的 flag 时返回假, `--` 亦终止解析。"""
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
    """取出 usage 里反引号包住的占位名, 对应 Go 的 `UnquoteUsage`。"""
    usage = flag.usage
    start = usage.find("`")
    if start >= 0:
        end = usage.find("`", start + 1)
        if end >= 0:
            name = usage[start + 1:end]
            return name, usage[:start] + name + usage[end + 1:]
    return flag.value.type_name, usage


def _quote(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _parse_bool(text: str) -> bool:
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
    """按 Go `strconv.ParseInt(s, 0, 64)` 的口径解析: 支持 0x / 0b / 0o / 前导 0 与下划线。"""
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
    return ValueError("parse error")


def _parse_float64(text: str) -> float:
    """按 Go `strconv.ParseFloat(s, 64)` 的口径解析十进制 / 十六进制浮点与 Inf / NaN。"""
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
    """下划线只能夹在两个数字之间; `allow_leading` 放行紧跟进制前缀的那一个。"""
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
    """校验十进制浮点写法并去掉下划线; 非法返回 `None`。"""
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
    """校验 Go 的十六进制浮点写法(p 指数必需)并去掉下划线; 非法返回 `None`。"""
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
    return ValueError("parse error")


def _format_float(value: float) -> str:
    """浮点的最短十进制写法: 整数值去掉 `.0`, 与 Go `%v` 在常见范围内一致。"""
    if math.isnan(value):
        return "NaN"
    if math.isinf(value):
        return "+Inf" if value > 0 else "-Inf"
    text = repr(value)
    if "e" in text or "E" in text:
        return text
    return text[:-2] if text.endswith(".0") else text
