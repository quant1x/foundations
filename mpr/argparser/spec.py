# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""参数本体: 取值动作、取值形态、类型转换器与单个参数的定义。

动作名沿用 `argparse` 的写法, 语义与 Rust `clap` 的 `ArgAction` 一一对应
(`store` ↔ `Set`、`store_true` ↔ `SetTrue`、`count` ↔ `Count`), 跨语言对照见 `argparser.md`。
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable, Mapping, Sequence

__all__ = [
    "REMAINDER",
    "SUPPRESS",
    "Action",
    "Argument",
    "Namespace",
    "ValueParser",
    "parse_bool",
    "parse_float",
    "parse_int",
]


class _Sentinel:
    """用作哨兵的单例标记, `repr` 即其名字。"""

    __slots__ = ("_name",)

    def __init__(self, name: str) -> None:
        self._name = name

    def __repr__(self) -> str:
        return self._name


#: 默认值取本标记表示"不写进命名空间", 对应 `argparse.SUPPRESS`。
SUPPRESS = _Sentinel("SUPPRESS")

#: 内部哨兵: 没有显式给出默认值, 与"默认值是 `None`"区分。
MISSING = _Sentinel("MISSING")

#: 位置参数的取值形态: 其余未匹配的 token 全部收进来, 对应 `argparse.REMAINDER`。
REMAINDER = "..."


class Action(Enum):
    """参数出现时怎么取值、怎么落进命名空间。"""

    STORE = "store"
    STORE_TRUE = "store_true"
    STORE_FALSE = "store_false"
    STORE_CONST = "store_const"
    APPEND = "append"
    APPEND_CONST = "append_const"
    EXTEND = "extend"
    COUNT = "count"
    HELP = "help"
    VERSION = "version"

    def takes_values(self) -> bool:
        """该动作是否从命令行吃掉取值。"""
        return self in (Action.STORE, Action.APPEND, Action.EXTEND)


@dataclass(frozen=True, slots=True)
class ValueParser:
    """取值的类型转换器: 把命令行上的字符串翻成目标值, 非法取值抛 `ValueError`。

    `type_name` 只用于文案 (帮助里的取值说明), 不参与转换。
    """

    func: Callable[[str], Any]
    type_name: str = ""

    def __call__(self, text: str) -> Any:
        return self.func(text)

    @classmethod
    def of(cls, func: Callable[[str], Any], type_name: str = "") -> ValueParser:
        """把任意 `str -> Any` 的可调用包成转换器; 缺省取函数名当类型名。"""
        return cls(func, type_name or getattr(func, "__name__", ""))


def _range_text(minimum: int | float | None, maximum: int | float | None) -> str:
    """把上下界写成 clap 风格的开区间记法。"""
    if minimum is None and maximum is None:
        return ""
    if minimum is None:
        return f"..={maximum}"
    if maximum is None:
        return f"{minimum}.."
    return f"{minimum}..={maximum}"


def _check_range(value: int | float, minimum: int | float | None, maximum: int | float | None) -> None:
    """越界即抛 `ValueError`, 文案与 clap 的 ranged parser 同形。"""
    if minimum is not None and value < minimum:
        raise ValueError(f"{value} is not in {_range_text(minimum, maximum)}")
    if maximum is not None and value > maximum:
        raise ValueError(f"{value} is not in {_range_text(minimum, maximum)}")


def parse_int(minimum: int | None = None, maximum: int | None = None) -> ValueParser:
    """十进制整数转换器, 可带闭区间上下界。"""

    def convert(text: str) -> int:
        try:
            value = int(text, 10)
        except ValueError:
            raise ValueError("invalid digit found in string") from None
        _check_range(value, minimum, maximum)
        return value

    return ValueParser(convert, "INTEGER")


def parse_float(minimum: float | None = None, maximum: float | None = None) -> ValueParser:
    """浮点转换器, 可带闭区间上下界。"""

    def convert(text: str) -> float:
        try:
            value = float(text)
        except ValueError:
            raise ValueError("invalid float literal") from None
        _check_range(value, minimum, maximum)
        return value

    return ValueParser(convert, "FLOAT")


#: 布尔取值的可识别写法, 大小写不敏感。
_BOOL_WORDS = {
    "true": True,
    "yes": True,
    "on": True,
    "1": True,
    "false": False,
    "no": False,
    "off": False,
    "0": False,
}


def parse_bool() -> ValueParser:
    """布尔转换器: `true/false`、`yes/no`、`on/off`、`1/0`, 大小写不敏感。"""

    def convert(text: str) -> bool:
        try:
            return _BOOL_WORDS[text.strip().lower()]
        except KeyError:
            raise ValueError("provided string was not one of true/false/yes/no/on/off/1/0") from None

    return ValueParser(convert, "BOOL")


@dataclass(kw_only=True)
class Argument:
    """单个命令行参数的定义, 由 `Parser.add_argument` 构造并登记。

    位置参数没有 `names`; 选项至少有一个以 `-` 开头的名字。字段一律关键字传参,
    避免把字符串当成名字序列塞进 `names`。
    """

    names: tuple[str, ...] = ()
    dest: str = ""
    action: Action = Action.STORE
    nargs: int | str | None = None
    type: ValueParser | None = None
    choices: Sequence[Any] | Mapping[Any, str] | None = None
    default: Any = MISSING
    const: Any = MISSING
    required: bool = False
    metavar: str | None = None
    help: str | None = None
    long_help: str | None = None
    env: str | None = None
    alias: tuple[str, ...] = ()
    visible_alias: tuple[str, ...] = ()
    conflicts_with: tuple[str, ...] = ()
    requires: tuple[str, ...] = ()
    overrides_with: tuple[str, ...] = ()
    required_unless_present: tuple[str, ...] = ()
    value_delimiter: str | None = None
    hide: bool = False
    hide_default: bool = False
    allow_hyphen_values: bool = False
    global_: bool = False
    group: str | None = None

    def is_positional(self) -> bool:
        """位置参数: 没有选项名, 按命令行顺序吃取值。"""
        return not self.names

    def takes_values(self) -> bool:
        """是否吃取值; `store_true` / `count` 这类开关为假。"""
        return self.action.takes_values()

    def collects(self) -> bool:
        """取值是否恒以列表形态落进命名空间。

        `nargs` 为整数、`*` / `+` / REMAINDER, 或配了 `value_delimiter` 时成立;
        `nargs` 缺省与 `?` 是单值。
        """
        if self.value_delimiter is not None:
            return True
        if self.nargs in ("*", "+", REMAINDER):
            return True
        return isinstance(self.nargs, int)

    def min_count(self) -> int:
        """最少吃几个取值。"""
        nargs = self.nargs
        if nargs in ("?", "*", REMAINDER):
            return 0
        if nargs == "+":
            return 1
        if isinstance(nargs, int):
            return nargs
        return 1

    def max_count(self) -> int | None:
        """最多吃几个取值, `None` 表示无上限。"""
        nargs = self.nargs
        if nargs in ("*", "+", REMAINDER):
            return None
        if isinstance(nargs, int):
            return nargs
        return 1

    def value_name(self) -> str:
        """取值的显示名: `metavar` 优先, 其次大写化的 `dest`。"""
        return self.metavar or self.dest.upper()

    def value_spec(self) -> str:
        """取值占位, 如 `<FILE>`。"""
        return f"<{self.value_name()}>"

    def primary_name(self) -> str:
        """指代该参数时优先用长选项; 只有短选项时退回它。"""
        for name in self.names:
            if name.startswith("--"):
                return name
        return self.names[0] if self.names else self.dest

    def error_name(self) -> str:
        """错误文案里的指代, 如 `--output <FILE>` / `<FILE>` / `-v`。"""
        if self.is_positional():
            return self.value_spec()
        name = self.primary_name()
        return f"{name} {self.value_spec()}" if self.takes_values() else name

    def help_names(self) -> str:
        """帮助左列: `-o, --output <FILE>`; 位置参数按是否必填写成 `<FILE>` / `[FILE]...`。"""
        if self.is_positional():
            return self.usage_spec()
        head = ", ".join((*self.names, *self.visible_alias))
        if self.action is Action.COUNT:
            head += "..."
        return f"{head} {self.value_spec()}" if self.takes_values() else head

    def usage_spec(self) -> str:
        """usage 行里的位置参数占位: `<FILE>` / `[FILE]` / `<FILE>...`。"""
        name = self.value_name()
        nargs = self.nargs
        if nargs == "?":
            return f"[{name}]"
        if nargs in ("*", REMAINDER):
            return f"[{name}]..."
        if nargs == "+" or isinstance(nargs, int):
            return f"<{name}>..."
        return f"<{name}>"

    def choice_values(self) -> list[Any] | None:
        """可选值集合; 字典形态取其键。"""
        if self.choices is None:
            return None
        return list(self.choices.keys()) if isinstance(self.choices, Mapping) else list(self.choices)

    def choice_help(self, value: Any) -> str | None:
        """字典形态可选值的说明文字。"""
        if isinstance(self.choices, Mapping):
            return self.choices.get(value)
        return None


class Namespace:
    """解析结果的属性式容器, 对应 `argparse.Namespace`, 另支持下标读取。"""

    def __init__(self, **kwargs: Any) -> None:
        self.__dict__.update(kwargs)

    def __getattr__(self, name: str) -> Any:
        """属性名不在命名空间里时按 `AttributeError` 报; 类型检查据此认可任意属性名。"""
        raise AttributeError(name)

    def __getitem__(self, key: str) -> Any:
        try:
            return self.__dict__[key]
        except KeyError:
            raise KeyError(key) from None

    def __setitem__(self, key: str, value: Any) -> None:
        self.__dict__[key] = value

    def __delitem__(self, key: str) -> None:
        try:
            del self.__dict__[key]
        except KeyError:
            raise KeyError(key) from None

    def __contains__(self, key: object) -> bool:
        return key in self.__dict__

    def __iter__(self):
        return iter(self.__dict__)

    def __len__(self) -> int:
        return len(self.__dict__)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Namespace) and self.__dict__ == other.__dict__

    def __repr__(self) -> str:
        body = ", ".join(f"{key}={value!r}" for key, value in self.__dict__.items())
        return f"Namespace({body})"

    def keys(self):
        return self.__dict__.keys()

    def values(self):
        return self.__dict__.values()

    def items(self):
        return self.__dict__.items()

    def get(self, key: str, default: Any = None) -> Any:
        return self.__dict__.get(key, default)

    def as_dict(self) -> dict[str, Any]:
        """浅拷贝成普通字典。"""
        return dict(self.__dict__)
