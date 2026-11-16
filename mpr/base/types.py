# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""跨语言标量类型契约（本项目类型的唯一权威声明）。

============================================================================
一、本文件的存在意义
============================================================================

本文件明确本项目下所有出现的标量类型。即便 Python 底层是内置 int，
需要 i8 就必须是 i8，需要 u16 就必须是 u16。

目的：AI 或人工协助扩展其它语言（C++ / Rust / Go / Java）的等价实现时，
      以本文件为唯一权威，不走偏、不自行引入、不擅自变宽。

============================================================================
二、文件命名约定（重要）
============================================================================

本模块基名为 types，与 Python 标准库 types 同名。
这是 monorepo 跨语言统一约定的结果：

    types.py / types.rs / types.go / types.h / Types.java

Python 侧约束：
    - 包内引用一律使用相对导入：``from .types import i8, u16, SCALAR_SPECS``
    - 严禁裸 ``import types`` 后当作本模块使用（会命中 stdlib）
    - 外部脚本用 ast / importlib 解析时，走全限定路径（如 mpr.base.types）

============================================================================
三、跨语言翻译规则（AI 请严格遵守）
============================================================================

规则 1：本文件出现的类型名，其它语言必须使用 SCALAR_SPECS 中对应类型。
规则 2：本文件未出现的类型，其它语言不得自行引入（见“四、排除清单”）。
规则 3：平台相关类型（usize / size_t / uint / isize 等）禁止出现在协议、
        存储、跨语言边界；落边界统一收敛为 u64 或 i64
        （见 PLATFORM_DEPENDENT_TYPES）。
规则 4：任何窄化转换必须显式进行，禁止依赖语言的隐式截断。
规则 5：所有整型均为定宽，与平台位数无关。

============================================================================
四、排除清单（其它语言亦不得引入）
============================================================================

以下类型本项目不使用，其它语言等价实现时不得自行补充：

- char / rune / wchar_t / 单字符类型
      → Unicode 码点统一用 u32 表示。
- usize / isize / size_t / ssize_t / uintptr / uint / ulong
      → 平台相关类型，禁止出现在协议、存储、跨语言边界；
        业务内部若必须使用，落边界统一收敛为 u64 / i64。
- BigInteger / BigDecimal / decimal / 任意精度数值
      → 超出定宽语义，禁止出现在协议层。
- 语言特有的布尔包装类型（Java Boolean、C++ std::bitset 等）
      → 布尔见 SCALAR_SPECS["bool"]：取值仅 0/1，协议 / 存储按 u8 承载，
        语言内部可用各语言原生 bool。
- 变长字符串直接参与位宽讨论
      → 字符串长度用 u32，字符串编码用 UTF-8，另见字符串 spec。

============================================================================
五、Python 侧使用约定
============================================================================

Python 变量赋值本身不会自动触发转换：

    x = 1000           # 仍是内置 int
    x = i8(1000)       # 显式收窄 → i8(-24)
    x = u16(i8(-1))    # 显式收窄 → u16(65535)

推荐用法：

1. 仅在“需要对齐协议 / 二进制位宽”的边界显式转换一次：
     推荐：``seq = u16(raw_seq)``（入库前、发包前、写 WAL 前）；
     不推荐：在核心业务流程中反复 ``u16(...)`` / ``i8(...)`` 包裹同一值。

2. 保持“运算用 int，落边界再收窄”：
     先用 Python int 完成计算；
     最后一步再做位宽收敛（u8 / i32 等）。

3. 读到窄位值后继续参与通用计算时，可直接当 int 使用：
     i8/u8/... 继承自 int，与现有 Python 算术兼容；
     仅在再次写回窄位字段时再显式收窄一次。

4. 需要“越界报错”而非自动截断的场景，不要使用 i8/u8：
     请在业务层先做范围检查，再决定是否转换。

运算语义说明：
    窄类型参与 + - * // << >> 等运算后，返回值是内置 int
    （Python 的 int 子类不会自动回写为窄类型），
    这与“运算用 int，落边界再收窄”的约定一致。
"""

from __future__ import annotations

import math
import struct
from typing import TYPE_CHECKING, TypeAlias, TypedDict, TypeVar

T = TypeVar("T")

# ============================================================================
# 权威类型映射表
# ============================================================================
#
# 本表是跨语言类型映射的唯一权威。新增 / 删除类型必须同步：
#   1) 更新本表；
#   2) 更新其它语言的 types.{rs,go,hpp} / Types.java；
#   3) 在评审清单里核对。
#
# 字段说明：
#   bits    : 位宽
#   signed  : 是否有符号
#   cpp     : C++ 对应类型
#   rust    : Rust 对应类型
#   go      : Go 对应类型
#   java    : Java 对应类型（Java 无原生无符号，需按注释语义使用）
#   usage   : 典型用途 + 禁用场景（用于指导 AI / 人工选型，不是装饰）
#
class ScalarSpec(TypedDict):
    """SCALAR_SPECS 的条目形态。漏键在类型检查期即暴露，不靠人工核对。"""

    bits: int
    signed: bool
    cpp: str
    rust: str
    go: str
    java: str
    usage: str


SCALAR_SPECS: dict[str, ScalarSpec] = {
    "i8": {
        "bits": 8, "signed": True,
        "cpp": "int8_t", "rust": "i8", "go": "int8", "java": "byte",
        "usage": "有符号字节、差值、增量；不做索引 / 长度 / 位掩码。",
    },
    "u8": {
        "bits": 8, "signed": False,
        "cpp": "uint8_t", "rust": "u8", "go": "uint8",
        "java": "byte /* 语义按无符号解释，0..255 */",
        "usage": "字节、标志位、布尔 0/1；不做有符号差值。",
    },
    "i16": {
        "bits": 16, "signed": True,
        "cpp": "int16_t", "rust": "i16", "go": "int16", "java": "short",
        "usage": "有符号短整型、偏移量；不做索引 / 长度。",
    },
    "u16": {
        "bits": 16, "signed": False,
        "cpp": "uint16_t", "rust": "u16", "go": "uint16",
        "java": "short /* 语义按无符号解释，0..65535 */",
        "usage": "序列号、端口、协议字段；Java 侧注意无符号语义。",
    },
    "i32": {
        "bits": 32, "signed": True,
        "cpp": "int32_t", "rust": "i32", "go": "int32", "java": "int",
        "usage": "通用有符号整型、计数、一般业务字段。",
    },
    "u32": {
        "bits": 32, "signed": False,
        "cpp": "uint32_t", "rust": "u32", "go": "uint32",
        "java": "int /* 语义按无符号解释，0..2^32-1 */",
        "usage": "容量、标识、Unicode 码点、字符串长度；不做有符号差值。",
    },
    "i64": {
        "bits": 64, "signed": True,
        "cpp": "int64_t", "rust": "i64", "go": "int64", "java": "long",
        "usage": "时间戳（有符号）、大额计数、通用长整型。",
    },
    "u64": {
        "bits": 64, "signed": False,
        "cpp": "uint64_t", "rust": "u64", "go": "uint64",
        "java": "long /* 语义按无符号解释，0..2^64-1 */",
        "usage": "时间戳（无符号）、哈希、序列号；平台相关类型的收敛目标。",
    },
    "f32": {
        "bits": 32, "signed": True,
        "cpp": "float", "rust": "f32", "go": "float32", "java": "float",
        "usage": "IEEE-754 binary32；协议中的紧凑浮点；不用于金额。"
                 "收窄语义：下溢归零、上溢饱和为 ±inf（与 C++ / Rust / Java 一致）。",
    },
    "f64": {
        "bits": 64, "signed": True,
        "cpp": "double", "rust": "f64", "go": "float64", "java": "double",
        "usage": "IEEE-754 binary64；通用浮点；金额需另见定点 spec。",
    },
    "bool": {
        "bits": 1, "signed": False,
        "cpp": "bool", "rust": "bool", "go": "bool", "java": "boolean",
        "usage": "逻辑真值；取值仅 0/1，协议 / 存储按 u8 承载，语言内部可用原生 bool。"
                 "不做算术、不参与位掩码；Python 侧无封装（原生 bool 即契约）。",
    },
}

# ============================================================================
# 平台相关类型（禁止进入协议 / 存储 / 跨语言边界）
# ============================================================================
#
# 平台相关类型只允许存在于“语言内部”的实现细节中。
# 一旦需要落协议、写存储、跨语言调用，必须先收敛到定宽类型（见 converge_to）。
#
# 本表与「四、排除清单」点名的平台相关类型一一对应：清单里出现过的类型
# （usize / isize / size_t / ssize_t / uintptr / uint / ulong）必须有收敛目标，
# 否则 AI / 人工在边界上没有可依据的判据。C++ 拼写 size_t / ptrdiff_t（ssize_t）
# 分别并入 usize / isize，不单列。
#
class PlatformDependentSpec(TypedDict):
    """PLATFORM_DEPENDENT_TYPES 的条目形态。"""

    cpp: str
    rust: str
    go: str
    java: str
    converge_to: str
    note: str


PLATFORM_DEPENDENT_TYPES: dict[str, PlatformDependentSpec] = {
    "usize": {
        "cpp": "size_t", "rust": "usize", "go": "uint",
        "java": "无原生对应（用 int / long 模拟）",
        "converge_to": "u64",
        "note": "仅用于内存 / 索引 / 长度；协议、存储、跨语言边界一律收敛为 u64。",
    },
    "isize": {
        "cpp": "ptrdiff_t / ssize_t", "rust": "isize", "go": "int",
        "java": "无原生对应（用 int / long 模拟）",
        "converge_to": "i64",
        "note": "仅用于内存 / 索引差值；协议、存储、跨语言边界一律收敛为 i64。",
    },
    "uint": {
        "cpp": "unsigned int", "rust": "无原生对应", "go": "uint",
        "java": "无原生对应",
        "converge_to": "u64",
        "note": "宽度随平台（>= 16 位）；协议、存储、跨语言边界一律收敛为 u64。",
    },
    "ulong": {
        "cpp": "unsigned long", "rust": "无原生对应", "go": "无原生对应",
        "java": "无原生对应",
        "converge_to": "u64",
        "note": "宽度随平台（LP64 为 64 位、LLP64 为 32 位）；落边界一律收敛为 u64。",
    },
    "uintptr": {
        "cpp": "uintptr_t", "rust": "无原生对应（用 usize）", "go": "uintptr",
        "java": "无原生对应",
        "converge_to": "u64",
        "note": "指针宽度；仅用于语言内部地址运算，落边界一律收敛为 u64。",
    },
}


# ============================================================================
# Python 侧运行时实现（其它语言不感知，仅作为契约的可执行形式）
# ============================================================================
#
# 说明：
#   - Python 没有定宽整型，这里用 int 子类 + 位宽截断来模拟 C 风格强制转换；
#   - 构造时按位宽自动截断（two's complement wrap）；
#   - 类型间转换同样走强制截断（例如 i8(u16(1000))）；
#   - 运算后返回内置 int（见模块 docstring “运算语义说明”）。
#

def _wrap_unsigned(value: int, bits: int) -> int:
    """按位宽做无符号截断(two's complement 回绕)

    :param value: 待截断的整数
    :param bits: 位宽
    :return: 落在 `[0, 2**bits)` 内的整数
    """
    return int(value) & ((1 << bits) - 1)


def _wrap_signed(value: int, bits: int) -> int:
    """按位宽做有符号截断(two's complement 回绕)

    :param value: 待截断的整数
    :param bits: 位宽
    :return: 落在 `[-2**(bits-1), 2**(bits-1))` 内的整数
    """
    mask = (1 << bits) - 1
    raw = int(value) & mask
    sign_bit = 1 << (bits - 1)
    return raw - (1 << bits) if (raw & sign_bit) else raw


class _SignedInt(int):
    __slots__ = ()
    _BITS: int = 0

    def __new__(cls, value=0, *args, **kwargs):
        """**建值**: 按 `_BITS` 做有符号截断

        :param value: 待转换的取值
        :param args: 透传给 `int()` 的位置参数
        :param kwargs: 透传给 `int()` 的关键字参数
        :return: 截断后的实例
        :raises TypeError: 子类没有覆盖 `_BITS`
        """
        if cls._BITS <= 0:
            raise TypeError(
                f"{cls.__name__} 未设置 _BITS，无法按位宽收窄；"
                "定宽子类必须覆盖 _BITS。"
            )
        return int.__new__(
            cls,
            _wrap_signed(int(value, *args, **kwargs), cls._BITS),
        )

    def __repr__(self) -> str:
        """可读形式: `i8(-24)` 这样的类型名加取值

        :return: 带类型名的文本
        """
        return f"{type(self).__name__}({int(self)})"


class _UnsignedInt(int):
    __slots__ = ()
    _BITS: int = 0

    def __new__(cls, value=0, *args, **kwargs):
        """**建值**: 按 `_BITS` 做无符号截断

        :param value: 待转换的取值
        :param args: 透传给 `int()` 的位置参数
        :param kwargs: 透传给 `int()` 的关键字参数
        :return: 截断后的实例
        :raises TypeError: 子类没有覆盖 `_BITS`
        """
        if cls._BITS <= 0:
            raise TypeError(
                f"{cls.__name__} 未设置 _BITS，无法按位宽收窄；"
                "定宽子类必须覆盖 _BITS。"
            )
        return int.__new__(
            cls,
            _wrap_unsigned(int(value, *args, **kwargs), cls._BITS),
        )

    def __repr__(self) -> str:
        """可读形式: `u16(65535)` 这样的类型名加取值

        :return: 带类型名的文本
        """
        return f"{type(self).__name__}({int(self)})"


if TYPE_CHECKING:
    # 静态检查视角：统一退化为内置 int，避免业务侧引入“名义类型”负担。
    # 真正的类型约束由 SCALAR_SPECS + 各语言声明 + CI 校验保证。
    i8: TypeAlias = int
    u8: TypeAlias = int
    i16: TypeAlias = int
    u16: TypeAlias = int
    i32: TypeAlias = int
    u32: TypeAlias = int
    i64: TypeAlias = int
    u64: TypeAlias = int
    f32: TypeAlias = float
    f64: TypeAlias = float
else:

    class i8(_SignedInt):
        """8 位有符号整数（int8_t / i8 / int8 / byte）。"""
        _BITS = 8

    class u8(_UnsignedInt):
        """8 位无符号整数（uint8_t / u8 / uint8 / byte 无符号语义）。"""
        _BITS = 8

    class i16(_SignedInt):
        """16 位有符号整数（int16_t / i16 / int16 / short）。"""
        _BITS = 16

    class u16(_UnsignedInt):
        """16 位无符号整数（uint16_t / u16 / uint16 / short 无符号语义）。"""
        _BITS = 16

    class i32(_SignedInt):
        """32 位有符号整数（int32_t / i32 / int32 / int）。"""
        _BITS = 32

    class u32(_UnsignedInt):
        """32 位无符号整数（uint32_t / u32 / uint32 / int 无符号语义）。"""
        _BITS = 32

    class i64(_SignedInt):
        """64 位有符号整数（int64_t / i64 / int64 / long）。"""
        _BITS = 64

    class u64(_UnsignedInt):
        """64 位无符号整数（uint64_t / u64 / uint64 / long 无符号语义）。"""
        _BITS = 64

    class f32(float):
        """32 位 IEEE-754 binary32 浮点。

        构造时按 binary32 精度截断，与 C++/Java 的 float 语义一致：
        下溢归零、上溢饱和为 ±inf（不抛异常）。
        仅用于协议 / 紧凑存储；金额禁用。
        """
        __slots__ = ()

        def __new__(cls, value=0.0):
            """**收窄**: 按 binary32 截断; 下溢归零、上溢饱和为 ±inf

            :param value: 待收窄的浮点
            :return: binary32 精度下的取值
            """
            raw = float(value)
            try:
                packed = struct.pack(">f", raw)
            except OverflowError:
                # struct 对超出 binary32 表示范围的 double 抛 OverflowError，
                # 而 C++ / Rust / Java 的 double→float 收窄是饱和到 ±inf；
                # 契约以后者为准，避免同一份数据在 Python 侧抛错、其它语言写 inf。
                return float.__new__(cls, math.inf if raw > 0.0 else -math.inf)
            return float.__new__(cls, struct.unpack(">f", packed)[0])

        def __repr__(self) -> str:
            """可读形式: `f32(1.5)`

            :return: 带类型名的文本
            """
            return f"f32({float(self)!r})"

    class f64(float):
        """64 位 IEEE-754 binary64 浮点（Python float 即 binary64）。"""
        __slots__ = ()

        def __repr__(self) -> str:
            """可读形式: `f64(1.5)`

            :return: 带类型名的文本
            """
            return f"f64({float(self)!r})"


# Dataclass 反射/序列化工具 (Python spec).
#
# 提供 dataclass 字段元信息提取 (get_field_names), 支撑 mopr.storage/csv 的
# dataclass <-> CSV 双向转换. 

import re
from dataclasses import fields, is_dataclass
from typing import List, Type


def _to_snake_case(word: str, trim_underline: bool = True) -> str:
    """驼峰/混合命名转 snake_case(连续大写视为一个词: XMLParser -> xml_parser)

    :param word: 待转换的名字
    :param trim_underline: 是否去掉转换后首尾的下划线
    :return: snake_case 形式的名字
    """
    s = re.sub('([a-z0-9])([A-Z])', r'\1_\2', word)
    s = re.sub('([A-Z]+)([A-Z][a-z])', r'\1_\2', s)
    s = re.sub(r'[^a-zA-Z0-9]+', '_', s).lower()
    return s.strip('_') if trim_underline else s


def get_field_names(cls: Type[T], trim_underline: bool = True) -> List[str]:
    """取 dataclass 的字段名列表(snake_case 化, 可选择去掉首尾下划线)

    :param cls: dataclass 类型
    :param trim_underline: 是否去掉字段名首尾的下划线
    :return: 字段名列表
    :raises TypeError: 传入的不是 dataclass 类型
    """
    if not is_dataclass(cls):
        raise TypeError(
            f"Expected a dataclass type, but got {cls!r}. "
            "Please decorate your class with @dataclass."
        )
    cls_fields = fields(cls)
    field_names = [_to_snake_case(f.name, trim_underline=trim_underline) for f in cls_fields]
    return field_names

__all__ = [
    # 契约（跨语言）
    "SCALAR_SPECS",
    "PLATFORM_DEPENDENT_TYPES",
    # 核心标量类型（跨语言）
    "i8", "u8",
    "i16", "u16",
    "i32", "u32",
    "i64", "u64",
    "f32", "f64",
    # 泛型变量（供业务类型标注使用）
    "T",
    "get_field_names",
]
