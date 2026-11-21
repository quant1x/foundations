# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""`base/console` 的离线回归: 标准流切到 UTF-8 的字节结果、幂等性与降级.

Windows 下标准流不接控制台时按 ANSI 代码页编码, 中文落成该代码页的字节; 本用例用
带非 UTF-8 编码的文本流替身验证切换结果, 不依赖运行环境的实际代码页.
"""

import io
import unittest
from unittest.mock import patch

from . import console


def _stream(encoding: str) -> tuple[io.TextIOWrapper, io.BytesIO]:
    """造一条指定编码的文本流

    :param encoding: 初始编码
    :return: (文本流, 其底层字节缓冲)
    """
    buffer = io.BytesIO()
    return io.TextIOWrapper(buffer, encoding=encoding, newline=""), buffer


class ConsoleTest(unittest.TestCase):
    def test_switches_all_standard_streams(self) -> None:
        """三条标准流都切到 UTF-8
        """
        stdin, _ = _stream("cp1250")
        stdout, _ = _stream("gbk")
        stderr, _ = _stream("cp1250")
        with patch.object(console.sys, "stdin", stdin), \
                patch.object(console.sys, "stdout", stdout), \
                patch.object(console.sys, "stderr", stderr):
            console.utf8_stdio()
        for stream in (stdin, stdout, stderr):
            self.assertEqual("utf-8", stream.encoding)

    def test_output_bytes_are_utf8(self) -> None:
        """切换后写出的中文按 UTF-8 落字节, 不再跟随原代码页
        """
        stdout, buffer = _stream("gbk")
        with patch.object(console.sys, "stdout", stdout):
            console.utf8_stdio()
            stdout.write("中文")
            stdout.flush()
        self.assertEqual("中文".encode("utf-8"), buffer.getvalue())

    def test_idempotent(self) -> None:
        """重复调用不改写已是 UTF-8 的流
        """
        stdout, _ = _stream("utf-8")
        with patch.object(console.sys, "stdout", stdout):
            console.utf8_stdio()
            console.utf8_stdio()
        self.assertEqual("utf-8", stdout.encoding)

    def test_missing_and_non_text_streams(self) -> None:
        """标准流缺失或不是文本流时不抛错
        """
        with patch.object(console.sys, "stdin", None), \
                patch.object(console.sys, "stdout", io.StringIO()), \
                patch.object(console.sys, "stderr", io.StringIO()):
            console.utf8_stdio()


if __name__ == "__main__":
    unittest.main()
