# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""jsonc (JSONC 读取) 单元测试: 锁定"去注释 + 容忍尾逗号, 但不放宽到 JSON5".

钉死三件事:

- 注释只在**字符串字面量之外**生效: ``"http://x"``、``"say \\"hi\\" // x"`` 里的
  ``//`` 不是注释; 块注释未闭合要报错;
- 注释与尾逗号被替换为**等量空白**, 故 json 报错的行列号仍指向原文;
- 口径是 VS Code 的 JSONC 而非 JSON5: 裸键 / 单引号 / NaN 这类 VS Code 同样不认的
  写法必须照旧报错 —— 不放过"工具通过、VS Code 报错"的配置。
"""

import json
import unittest

from .jsonc import loads, strip_comments, strip_trailing_commas


class StripCommentsTest(unittest.TestCase):
    """行注释 / 块注释 / 字符串字面量内的伪注释."""

    def test_line_comment(self):
        """**用例**: `//` 行注释(独占一行与行尾)被剔除后仍是合法 JSON
        """
        self.assertEqual(
            json.loads(strip_comments('{\n  // 注释\n  "a": 1 // 行尾\n}\n')),
            {"a": 1},
        )

    def test_block_comment_inline_and_multiline(self):
        """**用例**: 块注释单行内联与跨行两种写法都能剔除
        """
        text = '{\n  /* 块注释\n     跨行 */\n  "a": /* 内联 */ 1\n}\n'
        self.assertEqual(json.loads(strip_comments(text)), {"a": 1})

    def test_url_and_slashes_in_string_untouched(self):
        """**用例**: 字符串里的 `//` 与 `/*c*/` 不是注释, 原样保留
        """
        text = '{"url": "http://example.com", "path": "a//b/*c*/"}'
        self.assertEqual(
            json.loads(strip_comments(text)),
            {"url": "http://example.com", "path": "a//b/*c*/"},
        )

    def test_escaped_quote_in_string(self):
        """**用例**: 转义引号之后的 `//` 仍在字符串内, 不当注释
        """
        text = r'{"a": "say \"hi\" // not a comment"}'
        self.assertEqual(json.loads(strip_comments(text)), {"a": 'say "hi" // not a comment'})

    def test_unterminated_block_comment_raises(self):
        """**用例**: 块注释未闭合抛 `ValueError`, 消息指明原因
        """
        with self.assertRaises(ValueError) as ctx:
            strip_comments('{"a": 1 /* 忘了闭合 }')
        self.assertIn("块注释未闭合", str(ctx.exception))

    def test_line_and_column_preserved(self):
        """注释换成等量空白: 报错行列仍指向原文（便于定位分层源）."""
        text = '{\n    // 这是一行注释\n    "a": 1,\n    "b": oops\n}\n'
        with self.assertRaises(json.JSONDecodeError) as ctx:
            json.loads(strip_comments(text))
        self.assertEqual(ctx.exception.lineno, 4)
        self.assertEqual(ctx.exception.colno, 10)


class StripTrailingCommasTest(unittest.TestCase):
    """尾逗号容忍, 且不动字面量内的逗号."""

    def test_object_and_array(self):
        """**用例**: 对象与数组里的尾逗号被容忍
        """
        self.assertEqual(json.loads(strip_trailing_commas('{"a": [1, 2,],}')), {"a": [1, 2]})

    def test_comma_inside_string_untouched(self):
        """**用例**: 字符串里的 `,]` 不是尾逗号, 原样保留
        """
        self.assertEqual(json.loads(strip_trailing_commas('{"a": "x,]"}')), {"a": "x,]"})

    def test_nested_trailing_commas(self):
        """**用例**: 嵌套结构的尾逗号逐层剔除
        """
        text = '{"a": {"b": [1,],},}'
        self.assertEqual(json.loads(strip_trailing_commas(text)), {"a": {"b": [1]}})


class LoadsTest(unittest.TestCase):
    """对外入口: JSONC 可解析, 但 JSON5 的超集写法照旧报错."""

    def test_jsonc_document(self):
        """**用例**: 含行注释、块注释与尾逗号的完整文档可解析
        """
        text = """{
    // 共享层
    "a": 1,
    /* 块注释
       跨行 */
    "list": [1, 2,],
}"""
        self.assertEqual(loads(text), {"a": 1, "list": [1, 2]})

    def test_plain_json_still_parses(self):
        """**用例**: 标准 JSON 照常解析
        """
        self.assertEqual(loads('{"a": [1, 2]}'), {"a": [1, 2]})

    def test_json5_extras_rejected(self):
        """裸键 / 单引号 / NaN 不是 JSONC: VS Code 不认, 本工具也不认."""
        for text in ('{a: 1}', "{'a': 1}", '{"a": NaN}', '{"a": +1}', '{"a": .5}'):
            with self.assertRaises(ValueError, msg=text):
                loads(text)


if __name__ == "__main__":
    unittest.main()
