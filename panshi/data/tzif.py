# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""TZif 读取 —— 字节 → 时区对象。

解析本身交给标准库 `zoneinfo`：这里只做"把 TZif 字节交给运行时"这一件事，与
`tzif.{hpp,cpp}` / `tzif.zig`（标准库没有该能力，自己解析）同名同职。
"""

import io
from zoneinfo import ZoneInfo

__all__ = ["parse"]


def parse(name: str, data: bytes) -> ZoneInfo:
    """把 TZif 字节解析成 `ZoneInfo`。

    :param name: IANA 时区名, 作为返回对象的 key
    :param data: TZif 字节
    :return: 解析出的时区对象
    :raises ValueError: 字节不是合法的 TZif
    """
    return ZoneInfo.from_file(io.BytesIO(data), key=name)
