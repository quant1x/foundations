# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""`mpr.yaml` 的离线回归: 类型解析、保注释格式化、往返一致与失败约定。

用例覆盖块映射 / 块序列 (含无缩进序列)、流式集合 (含跨行)、单双引号、字面与折叠块标量、
注释的四种位置 (文件首、条目之间、行尾、文件尾)、CRLF / BOM 输入与 LF 输出, 以及未实现
写法抛 `YamlUnsupportedError`。不含网络与外部数据源。
"""

import datetime
import tempfile
import unittest
from pathlib import Path

from . import yaml


class ScalarTest(unittest.TestCase):
    def test_plain_types(self) -> None:
        """裸标量按类型表解析
        """
        document = yaml.loads(
            "a: hello\n"
            "b: true\n"
            "c: off\n"
            "d: 12\n"
            "e: -3\n"
            "f: 1.5\n"
            "g: .inf\n"
            "h: ~\n"
            "i:\n"
            "j: 0049\n"
            "k: 0x1f\n"
            "l: 0o17\n"
            "m: 0b101\n"
            "n: 1_000\n"
            "o: 2004-03-31\n"
        )
        self.assertEqual(
            {
                "a": "hello", "b": True, "c": False, "d": 12, "e": -3, "f": 1.5,
                "g": float("inf"), "h": None, "i": None, "j": "0049", "k": 31,
                "l": 15, "m": 5, "n": 1000, "o": datetime.date(2004, 3, 31),
            },
            document.value,
        )

    def test_quoted_strings_keep_type(self) -> None:
        """带引号的数字 / 布尔写法仍是字符串
        """
        document = yaml.loads("a: '1001'\nb: \"true\"\nc: 'it''s'\nd: \"a\\tb\\u4e2d\"\n")
        self.assertEqual({"a": "1001", "b": "true", "c": "it's", "d": "a\tb中"}, document.value)

    def test_empty_string_is_not_null(self) -> None:
        """空引号是空串, 空值是 null
        """
        document = yaml.loads("a: ''\nb:\n")
        self.assertEqual({"a": "", "b": None}, document.value)

    def test_special_floats_round_trip(self) -> None:
        """`.inf` / `.nan` 能写出再读回
        """
        document = yaml.loads("a: .inf\nb: -.inf\nc: .nan\n")
        again = yaml.loads(yaml.dumps(document))
        self.assertEqual(float("inf"), again.value["a"])
        self.assertEqual(float("-inf"), again.value["b"])
        self.assertNotEqual(again.value["c"], again.value["c"])

    def test_unclosed_and_bad_escapes(self) -> None:
        """单引号未闭合、转义不完整 / 位不足 / 不认识都报错
        """
        for text in ("a: 'x\n", 'a: "x\\"\n', 'a: "\\x1"\n', 'a: "\\q"\n', 'a: "\\U00110000"\n'):
            with self.assertRaises(yaml.YamlError):
                yaml.loads(text)

    def test_flow_anchor_null(self) -> None:
        """流式集合里的锚点可以挂在空值上
        """
        self.assertEqual({"a": [None]}, yaml.loads("a: [&x]\n").value)

    def test_quoted_key_forms(self) -> None:
        """带转义的双引号键与含 `''` 的单引号键
        """
        document = yaml.loads('"a\\tb": 1\n\'it\'\'s\': 2\n')
        self.assertEqual({"a\tb": 1, "it's": 2}, document.value)


class StructureTest(unittest.TestCase):
    def test_indentless_sequence(self) -> None:
        """无缩进序列 (键列与 `-` 同列) 解析为序列值
        """
        document = yaml.loads("keywords:\n- 现金\n- 存款\nnext: 1\n")
        self.assertEqual({"keywords": ["现金", "存款"], "next": 1}, document.value)

    def test_indented_sequence_and_nested_mapping(self) -> None:
        """缩进序列与序列项内的映射都能解析
        """
        document = yaml.loads(
            "vouchers:\n"
            "  - id: 1\n"
            "    name: 甲\n"
            "  - id: 2\n"
            "    name: 乙\n"
        )
        self.assertEqual(
            {"vouchers": [{"id": 1, "name": "甲"}, {"id": 2, "name": "乙"}]}, document.value
        )

    def test_sequence_item_spacing_sets_indent(self) -> None:
        """`-   key` 的键列决定同一项内后续键的缩进
        """
        document = yaml.loads("-   a: 1\n    b: 2\n")
        self.assertEqual([{"a": 1, "b": 2}], document.value)

    def test_dash_only_item_nests_block(self) -> None:
        """单独的 `-` 后跟更深缩进的内容, 组成嵌套节点
        """
        document = yaml.loads("a:\n  -\n    b: 1\n")
        self.assertEqual({"a": [{"b": 1}]}, document.value)

    def test_flow_collections(self) -> None:
        """流式映射 / 序列 (含跨行与尾逗号) 解析为普通容器
        """
        document = yaml.loads(
            "a: {x: 1, y: [1, 2,],}\n"
            "b: [\n"
            "  {label: 甲, accounts: [\"1001\", \"1002\"]},\n"
            "  {label: 乙, accounts: [\"2001\"]}\n"
            "]\n"
        )
        self.assertEqual(
            {
                "a": {"x": 1, "y": [1, 2]},
                "b": [{"label": "甲", "accounts": ["1001", "1002"]}, {"label": "乙", "accounts": ["2001"]}],
            },
            document.value,
        )

    def test_empty_collections(self) -> None:
        """空映射 / 空序列保留容器类型
        """
        document = yaml.loads("a: {}\nb: []\n")
        self.assertEqual({"a": {}, "b": []}, document.value)
        self.assertEqual("a: {}\nb: []\n", yaml.dumps(document))

    def test_multiline_plain_scalar_folds(self) -> None:
        """跨行裸标量: 单行换行折成空格, 空行折成换行
        """
        document = yaml.loads("a: 第一行\n  第二行\nb: 一\n\n  二\n")
        self.assertEqual({"a": "第一行 第二行", "b": "一\n二"}, document.value)

    def test_multiline_plain_scalar_keeps_type_string(self) -> None:
        """跨行裸标量一律是字符串
        """
        document = yaml.loads("a: 12\n  34\n")
        self.assertEqual({"a": "12 34"}, document.value)

    def test_root_node_shapes(self) -> None:
        """根节点可以是标量、流式集合或块标量
        """
        self.assertEqual("hello", yaml.loads("hello\n").value)
        self.assertEqual([1, 2], yaml.loads("[1, 2]\n").value)
        self.assertEqual("x\n", yaml.loads("|\n  x\n").value)
        self.assertEqual({"a": 1}, yaml.loads("{a: 1}\n").value)

    def test_root_flow_keeps_trailing_comment(self) -> None:
        """根流式集合的行尾注释落到首项
        """
        document = yaml.loads("[1, 2]  # 注释\n")
        self.assertEqual([1, 2], document.value)
        self.assertEqual("- 1  # 注释\n- 2\n", yaml.dumps(document))

    def test_compact_nested_sequence(self) -> None:
        """`- - a` 的紧凑嵌套序列
        """
        document = yaml.loads("- - a\n  - b\n- c\n")
        self.assertEqual([["a", "b"], "c"], document.value)
        self.assertEqual("-\n  - a\n  - b\n- c\n", yaml.dumps(document))

    def test_flow_sequence_item(self) -> None:
        """序列项可以是流式集合
        """
        document = yaml.loads("- [1, 2]\n")
        self.assertEqual([[1, 2]], document.value)
        self.assertEqual("-\n  - 1\n  - 2\n", yaml.dumps(document))

    def test_dash_only_empty_item(self) -> None:
        """单独的 `-` 没有内容时是 null
        """
        self.assertEqual([None], yaml.loads("-\n").value)
        self.assertEqual("- null\n", yaml.dumps(yaml.loads("-\n")))

    def test_extra_document_content_rejected(self) -> None:
        """根标量之后还有同缩进内容时报错
        """
        with self.assertRaises(yaml.YamlError):
            yaml.loads("hello\nworld\n")

    def test_directive_unsupported(self) -> None:
        """`%YAML` 指令按未实现拒绝
        """
        with self.assertRaises(yaml.YamlUnsupportedError):
            yaml.loads("%YAML 1.2\n---\na: 1\n")

    def test_over_indented_blocks_rejected(self) -> None:
        """映射 / 序列里多缩进、错类型的行都报错
        """
        for text in (
            'a:\n  b: "x"\n    c: 2\n',
            "a:\n  b: 1\n  - c\n",
            "a:\n  b: 1\n  c\n",
            "a: [1]\n  b: 2\n",
        ):
            with self.assertRaises(yaml.YamlError):
                yaml.loads(text)

    def test_flow_errors(self) -> None:
        """流式集合的非法写法逐类报错
        """
        for text in (
            "a: [1] x\n",
            "a: {a: }\n",
            "a: [[1] 2]\n",
            "a: {a: [1] b}\n",
            "a: {a}\n",
            "a: {a: 1, a: 2}\n",
            "a: {[1]: 2}\n",
            "[1]]\n",
        ):
            with self.assertRaises(yaml.YamlError):
                yaml.loads(text)

    def test_flow_null_key_and_quoted_scalars(self) -> None:
        """流式映射的 null 键与流式集合里的单双引号
        """
        document = yaml.loads("a: {null: 1}\nb: ['it''s', \"a\\\"b\"]\n")
        self.assertEqual({"null": 1}, document.value["a"])
        self.assertEqual(["it's", 'a"b'], document.value["b"])


class CommentTest(unittest.TestCase):
    SAMPLE = (
        "# 顶部说明\n"
        "# 第二行\n"
        "\n"
        "service: api  # 行尾\n"
        "ports:\n"
        "- 80\n"
        "- 443\n"
        "# 分组: 数据库\n"
        "database:\n"
        "  host: db.local\n"
        "  # 端口注释\n"
        "  port: 5432\n"
        "\n"
        "  replicas: 2  # 副本\n"
        "# 尾部\n"
    )

    EXPECTED = (
        "# 顶部说明\n"
        "# 第二行\n"
        "\n"
        "service: api  # 行尾\n"
        "ports:\n"
        "  - 80\n"
        "  - 443\n"
        "# 分组: 数据库\n"
        "database:\n"
        "  host: db.local\n"
        "  # 端口注释\n"
        "  port: 5432\n"
        "\n"
        "  replicas: 2  # 副本\n"
        "# 尾部\n"
    )

    def test_comments_keep_their_positions(self) -> None:
        """首部 / 条目之间 / 行尾 / 尾部的注释都落回原位, 只有序列缩进被规整
        """
        document = yaml.loads(self.SAMPLE)
        self.assertEqual(self.EXPECTED, yaml.dumps(document))
        self.assertTrue(yaml.dumps(yaml.loads(self.EXPECTED)) == self.EXPECTED)

    def test_comments_inside_sequence(self) -> None:
        """序列项的独立注释与行尾注释各自跟随该项
        """
        text = "# 列表\nitems:\n  # 首项\n  - 甲  # 行尾\n  # 次项\n  - 乙\n"
        self.assertEqual(text, yaml.dumps(yaml.loads(text)))

    def test_comment_indent_follows_entry(self) -> None:
        """条目独立注释随条目缩进规整, 不改变归属
        """
        document = yaml.loads("a:\n    # 深注释\n    b: 1\n")
        self.assertEqual("a:\n  # 深注释\n  b: 1\n", yaml.dumps(document))

    def test_comment_only_and_empty_document(self) -> None:
        """只有注释的文档原样写出; 空文档写出空串
        """
        self.assertEqual("# 只有注释\n# 第二行\n", yaml.dumps(yaml.loads("# 只有注释\n# 第二行\n")))
        self.assertIsNone(yaml.loads("").value)
        self.assertEqual("", yaml.dumps(yaml.loads("")))
        self.assertEqual("", yaml.dumps(yaml.loads("\n\n")))

    def test_hash_inside_quoted_value_is_not_comment(self) -> None:
        """引号里的 `#` 不是注释, 行尾的才是
        """
        document = yaml.loads('a: "x # y"  # 真注释\n')
        self.assertEqual({"a": "x # y"}, document.value)
        self.assertEqual('a: "x # y"  # 真注释\n', yaml.dumps(document))

    def test_root_sequence_and_tail(self) -> None:
        """根节点是序列时, 首尾注释照旧
        """
        text = "# 头\n- a  # x\n- b\n\n# 尾\n"
        self.assertEqual(text, yaml.dumps(yaml.loads(text)))


class BlockScalarTest(unittest.TestCase):
    def test_literal_and_chomping(self) -> None:
        """字面块标量的三种截断
        """
        document = yaml.loads("a: |\n  x\n  y\nb: |-\n  x\nc: |+\n  x\n\nd: >\n  x\n  y\n")
        self.assertEqual("x\ny\n", document.value["a"])
        self.assertEqual("x", document.value["b"])
        self.assertEqual("x\n\n", document.value["c"])
        self.assertEqual("x y\n", document.value["d"])

    def test_multiline_string_is_written_as_literal(self) -> None:
        """含换行的字符串按字面块写出并读回原值
        """
        for value in ("a\nb", "a\nb\n", "a\n\n", "a\n\nb"):
            document = yaml.Document(root=yaml.Mapping([yaml.MappingEntry("k", yaml.Scalar(value))]))
            again = yaml.loads(yaml.dumps(document))
            self.assertEqual(value, again.value["k"])

    def test_block_scalar_header_comment(self) -> None:
        """块标量头行的行尾注释保留
        """
        text = "a: |  # 说明\n  line\n"
        document = yaml.loads(text)
        self.assertEqual({"a": "line\n"}, document.value)
        self.assertEqual(text, yaml.dumps(document))

    def test_block_scalar_as_sequence_item(self) -> None:
        """序列项里的块标量按缩进规整, 单行值回到行内写法
        """
        text = "a:\n  - |-\n    line\n"
        document = yaml.loads(text)
        self.assertEqual({"a": ["line"]}, document.value)
        self.assertEqual("a:\n  - line\n", yaml.dumps(document))

    def test_block_scalar_indicators(self) -> None:
        """块标量指示符: 重复截断 / 未知字符报错, 显式缩进位可用
        """
        for text in ("a: |+-\n  x\n", "a: |x\n  x\n"):
            with self.assertRaises(yaml.YamlError):
                yaml.loads(text)
        self.assertEqual({"a": "x\n"}, yaml.loads("a: |2\n  x\n").value)

    def test_block_scalar_blank_lines(self) -> None:
        """块标量末尾的空行不吞掉, 留在下一项之前
        """
        document = yaml.loads("a: |\n  x\n\nb: 1\n")
        self.assertEqual({"a": "x\n", "b": 1}, document.value)
        self.assertEqual("a: |\n  x\n\nb: 1\n", yaml.dumps(document))

    def test_empty_block_scalar(self) -> None:
        """没有内容行的块标量是空串
        """
        document = yaml.loads("a: |\nb: 1\n")
        self.assertEqual({"a": "", "b": 1}, document.value)
        self.assertEqual('a: ""\nb: 1\n', yaml.dumps(document))


class FormatTest(unittest.TestCase):
    def test_canonical_sequence_mapping(self) -> None:
        """序列项内的映射写成紧凑形式
        """
        document = yaml.loads("- id: 1\n  name: 甲\n- id: 2\n")
        self.assertEqual("- id: 1\n  name: 甲\n- id: 2\n", yaml.dumps(document))

    def test_nested_sequence_uses_block_form(self) -> None:
        """嵌套序列另起块
        """
        document = yaml.loads("a: [[1, 2], [3]]\n")
        self.assertEqual("a:\n  -\n    - 1\n    - 2\n  -\n    - 3\n", yaml.dumps(document))

    def test_strings_quote_only_when_needed(self) -> None:
        """会被误解析成其它类型的字符串加引号; 保留原类型的裸写法不加引号
        """
        self.assertEqual('a: "true"\nb: "1001"\nc: 0049\nd: hello\n', yaml.dumps(
            {"a": "true", "b": "1001", "c": "0049", "d": "hello"}
        ))
        self.assertEqual('"a:b": 1\n', yaml.dumps({"a:b": 1}))

    def test_special_characters_are_escaped(self) -> None:
        """双引号、反斜杠与控制字符转义
        """
        value = {"a": 'x"y', "b": "x\\y", "c": "x\ty"}
        again = yaml.loads(yaml.dumps(value))
        self.assertEqual(value, again.value)

    def test_round_trip_of_plain_values(self) -> None:
        """普通 Python 值的写出再读回一致
        """
        value = {"a": [1, 2.5, True, None, "甲"], "b": {"c": ""}}
        self.assertEqual(value, yaml.loads(yaml.dumps(value)).value)

    def test_round_trip_is_idempotent(self) -> None:
        """格式化两遍与一遍逐字节相同
        """
        first = yaml.dumps(yaml.loads(CommentTest.SAMPLE))
        second = yaml.dumps(yaml.loads(first))
        self.assertEqual(first, second)

    def test_document_value_is_plain_container(self) -> None:
        """`Document.value` 返回普通 `dict` / `list`, 不是节点对象
        """
        value = yaml.loads("a:\n  - b: 1\n").value
        self.assertIs(type(value), dict)
        self.assertIs(type(value["a"]), list)
        self.assertIs(type(value["a"][0]), dict)

    def test_root_emission_shapes(self) -> None:
        """空映射 / 空序列 / 根标量 / 根块标量的写出形态
        """
        self.assertEqual("{}\n", yaml.dumps(yaml.loads("{}\n")))
        self.assertEqual("[]\n", yaml.dumps(yaml.loads("[]\n")))
        self.assertEqual("hello  # c\n", yaml.dumps(yaml.loads("hello  # c\n")))
        self.assertEqual("|\n  x\n", yaml.dumps(yaml.loads("|\n  x\n")))
        self.assertEqual("a: 1\n", yaml.dumps(yaml.loads("{a: 1}\n")))

    def test_dumps_accepts_node_tree(self) -> None:
        """节点树也能直接写出, 不必包成 Document
        """
        node = yaml.Mapping([yaml.MappingEntry("a", yaml.Scalar(1))])
        self.assertEqual("a: 1\n", yaml.dumps(node))

    def test_sequence_item_comments_and_blocks(self) -> None:
        """序列项是映射 / 空映射 / 多行块标量时的写法
        """
        self.assertEqual("-  # c\n  a: 1\n", yaml.dumps(yaml.loads("- {a: 1}  # c\n")))
        self.assertEqual("-  # c\n  {}\n", yaml.dumps(yaml.loads("- {}  # c\n")))
        self.assertEqual(
            "a:\n  - |\n    l1\n    l2\n", yaml.dumps(yaml.loads("a:\n  - |\n    l1\n    l2\n"))
        )

    def test_plain_safe_edges(self) -> None:
        """需要引号的首尾字符与空白值都能往返
        """
        for value in ("#tag", "x,", "!x", "x:", "a # b", "  x", "", "x\ty", "a,b"):
            self.assertEqual({"a": value}, yaml.loads(yaml.dumps({"a": value})).value)

    def test_escaping_backslash_quote_control(self) -> None:
        """反斜杠、双引号与控制字符都转义
        """
        value = {"a": "x\\y\"z\x01"}
        self.assertEqual(value, yaml.loads(yaml.dumps(value)).value)


class FileTest(unittest.TestCase):
    def test_dump_writes_utf8_lf(self) -> None:
        """写盘是 UTF-8、LF、末尾一个换行
        """
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "out.yaml"
            yaml.dump({"a": "甲"}, path)
            payload = path.read_bytes()
            self.assertTrue(payload.endswith(b"\n"))
            self.assertNotIn(b"\r", payload)
            self.assertEqual("a: 甲\n", payload.decode("utf-8"))
            self.assertEqual({"a": "甲"}, yaml.load(path).value)

    def test_crlf_and_bom_input(self) -> None:
        """CRLF 与 UTF-8 BOM 输入解析为同一份文档
        """
        self.assertEqual({"a": 1}, yaml.loads("\ufeffa: 1\r\n").value)
        self.assertEqual({"a": 1, "b": 2}, yaml.loads("a: 1\r\nb: 2\r\n").value)

    def test_load_error_names_the_file(self) -> None:
        """文件的语法错误带路径前缀
        """
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bad.yaml"
            path.write_text("a: [1\n", encoding="utf-8", newline="\n")
            with self.assertRaises(yaml.YamlError) as caught:
                yaml.load(path)
            self.assertIn(str(path), str(caught.exception))


class PackageTest(unittest.TestCase):
    def test_package_exports(self) -> None:
        """包门脸曝光与实现模块相同的 API
        """
        from mpr import yaml as package
        self.assertIs(package.loads, yaml.loads)
        self.assertIs(package.Document, yaml.Document)
        self.assertIs(package.YamlUnsupportedError, yaml.YamlUnsupportedError)


class ErrorTest(unittest.TestCase):
    def test_tab_indent_rejected(self) -> None:
        """缩进里的 Tab 报错
        """
        with self.assertRaises(yaml.YamlError):
            yaml.loads("a:\n\tb: 1\n")

    def test_duplicate_key_rejected(self) -> None:
        """重复键报错而不是静默覆盖
        """
        with self.assertRaises(yaml.YamlError):
            yaml.loads("a: 1\na: 2\n")

    def test_unclosed_quote_rejected(self) -> None:
        """引号未闭合报错
        """
        with self.assertRaises(yaml.YamlError):
            yaml.loads('a: "x\n')

    def test_unclosed_flow_rejected(self) -> None:
        """流式集合未闭合报错
        """
        with self.assertRaises(yaml.YamlError):
            yaml.loads("a: [1, 2\n")

    def test_unexpected_indent_rejected(self) -> None:
        """映射里出现多余缩进报错
        """
        with self.assertRaises(yaml.YamlError):
            yaml.loads("a: 1\n  b: 2\n")

    def test_unsupported_features_raise(self) -> None:
        """非标量复杂键与流式复杂键仍抛 NotImplementedError
        """
        for text in (
            "? [1]\n: x\n",
            "?\n: 1\n",
            "? a: 1\n",
            "- ? a\n  : 1\n",
            "{? a: 1}\n",
        ):
            with self.assertRaises(NotImplementedError):
                yaml.loads(text)

    def test_non_string_key_rejected(self) -> None:
        """普通值里的非字符串映射键不可写出
        """
        with self.assertRaises(TypeError):
            yaml.dumps({1: "a"})

    def test_unknown_value_type_rejected(self) -> None:
        """不可写出的 Python 类型报错
        """
        with self.assertRaises(TypeError):
            yaml.dumps({"a": object()})
        with self.assertRaises(TypeError):
            yaml.dumps(yaml.Scalar(object()))

    def test_mapping_entry_edges_rejected(self) -> None:
        """空键、非标量键、续行以 `-` 开头、序列项后多缩进都报错
        """
        with self.assertRaises(yaml.YamlError):
            yaml.loads(": 1\n")
        with self.assertRaises(yaml.YamlError):
            yaml.loads("&x: 1\n")
        with self.assertRaises(yaml.YamlError):
            yaml.loads("a: text\n  - item\n")
        with self.assertRaises(yaml.YamlError):
            yaml.loads('- "a"\n  - b\n')


class AdvancedTest(unittest.TestCase):
    def test_anchors_and_aliases(self) -> None:
        """锚点/别名覆盖标量、块、序列项、流式、键与重定义
        """
        self.assertEqual({"a": 1, "b": 1}, yaml.loads("a: &x 1\nb: *x\n").value)
        self.assertEqual(
            {"a": {"k": 1}, "b": {"k": 1}},
            yaml.loads("a: &x\n  k: 1\nb: *x\n").value,
        )
        self.assertEqual([1, 1], yaml.loads("- &i 1\n- *i\n").value)
        self.assertEqual({"a": [1, 1]}, yaml.loads("a: [&x 1, *x]\n").value)
        self.assertEqual({"key": 1, "v": "key"}, yaml.loads("&k key: 1\nv: *k\n").value)
        self.assertEqual({"a": "x", "x": 1}, yaml.loads("a: &v x\n*v: 1\n").value)
        self.assertEqual(
            {"a": 1, "b": 2, "c": 2},
            yaml.loads("a: &x 1\nb: &x 2\nc: *x\n").value,
        )
        self.assertEqual({"a": [None]}, yaml.loads("a: [&x]\n").value)
        self.assertEqual(
            {"a": "t\n", "b": "t\n"},
            yaml.loads("a: &x |\n  t\nb: *x\n").value,
        )

    def test_anchor_errors(self) -> None:
        """未知/递归别名、空锚点、重复属性、别名带标签都报错
        """
        for text in (
            "a: *x\n",
            "&a [*a]\n",
            "&a\n  *a\n",
            "a: &\n",
            "a: &x &y 1\n",
            "a: !!str !!int 1\n",
            "a: *\n",
            "a: *x y\n",
            "a: &x 1\nb: !!str *x\n",
        ):
            with self.assertRaises(yaml.YamlError):
                yaml.loads(text)
        with self.assertRaises(yaml.YamlUnsupportedError):
            yaml.loads("a: &m {k: 1}\n*m: 2\n")

    def test_tags(self) -> None:
        """core 标签改变标量类型或校验容器形状
        """
        document = yaml.loads(
            "a: !!str 1\nb: !!str null\nc: !!int '12'\nd: !!float 1\ne: !!bool yes\nf: !!null ~\n"
        )
        self.assertEqual(
            {"a": "1", "b": "null", "c": 12, "d": 1.0, "e": True, "f": None},
            document.value,
        )
        self.assertEqual(
            {"a": "1", "b": "2"},
            yaml.loads("a: &x !!str 1\nb: !!str &y 2\n").value,
        )
        self.assertEqual({"1": "x"}, yaml.loads("!!str 1: x\n").value)
        self.assertEqual({"a": "x\n"}, yaml.loads("a: !!str |\n  x\n").value)
        self.assertEqual(
            {"a": {"b": 1}, "b": [1]},
            yaml.loads("a: !!map {b: 1}\nb: !!seq [1]\n").value,
        )

    def test_tag_errors(self) -> None:
        """标签不匹配、未知标签、重复标签、块标量标签都报错
        """
        for text in (
            "a: !!int 1.5\n",
            "a: !!int 0049\n",
            "a: !!bool 1\n",
            "a: !!null x\n",
            "a: !!float x\n",
            "a: !!map 1\n",
            "a: !!map [1]\n",
            "a: !!seq {a: 1}\n",
            "a: !!int |\n  x\n",
            "a: !foo 1\n",
            "a: !!binary 1\n",
            "a: ! 1\n",
        ):
            with self.assertRaises(yaml.YamlError):
                yaml.loads(text)

    def test_multi_document(self) -> None:
        """loads_all / dumps_all 覆盖分隔、空文档、结束标记与注释归属
        """
        documents = yaml.loads_all("---\na: 1\n---\nb: 2\n")
        self.assertEqual([{"a": 1}, {"b": 2}], [item.value for item in documents])
        self.assertEqual("---\na: 1\n---\nb: 2\n", yaml.dumps_all(documents))
        self.assertEqual([None, None], [item.value for item in yaml.loads_all("---\n---\n")])
        self.assertEqual("---\n---\n", yaml.dumps_all(yaml.loads_all("---\n---\n")))
        self.assertEqual(
            [{"a": 1}, {"b": 2}],
            [item.value for item in yaml.loads_all("a: 1\n...\n---\nb: 2\n")],
        )
        comments = yaml.loads_all("a: 1\n# t\n---\n# h\nb: 2\n")
        self.assertEqual(["# t"], comments[0].tail)
        self.assertEqual(["# h"], comments[1].head)
        self.assertEqual(
            2, len(yaml.loads_all("\ufeff---\r\na: 1\r\n---\r\nb: 2\r\n"))
        )
        self.assertEqual("", yaml.dumps_all([]))
        with self.assertRaises(TypeError):
            yaml.dumps_all([{"a": 1}])  # type: ignore[arg-type]

    def test_multi_document_errors(self) -> None:
        """单文档 API 拒绝多文档; 结束标记后出现内容、行内标记、指令都报错
        """
        with self.assertRaises(yaml.YamlError):
            yaml.loads("a: 1\n---\nb: 2\n")
        with self.assertRaises(yaml.YamlError):
            yaml.loads_all("a: 1\n...\nb: 2\n")
        with self.assertRaises(yaml.YamlUnsupportedError):
            yaml.loads("--- a\n")
        with self.assertRaises(yaml.YamlUnsupportedError):
            yaml.loads("%YAML 1.2\n---\na: 1\n")
        with self.assertRaises(yaml.YamlError) as caught:
            yaml.loads_all("---\na: 1\n---\nb: [1\n")
        self.assertEqual(4, caught.exception.line)


class AdvancedCoverageTest(unittest.TestCase):
    def test_stream_markers_and_comments(self) -> None:
        """文档标记的行尾注释、空流与前置注释
        """
        document = yaml.loads_all("--- # c\na: 1\n")[0]
        self.assertEqual(["# c"], document.head)
        self.assertEqual({"a": 1}, document.value)
        document = yaml.loads_all("a: 1\n... # c\n")[0]
        self.assertEqual(["# c"], document.tail)
        self.assertEqual(1, len(yaml.loads_all("...\n")))
        self.assertEqual(1, len(yaml.loads_all("")))
        self.assertEqual(1, len(yaml.loads_all("# pre\n---\na: 1\n")))
        self.assertEqual(1, len(yaml.loads_all("a: 1\n...\n")))

    def test_load_all_file(self) -> None:
        """load_all 读取多文档, 并把路径前缀加到错误上
        """
        with tempfile.TemporaryDirectory() as tmp:
            good = Path(tmp) / "multi.yaml"
            good.write_text("---\na: 1\n---\nb: 2\n", encoding="utf-8")
            self.assertEqual([{"a": 1}, {"b": 2}], [item.value for item in yaml.load_all(good)])
            bad = Path(tmp) / "bad.yaml"
            bad.write_text("---\na: 1\n---\nb: [1\n", encoding="utf-8")
            with self.assertRaises(yaml.YamlError) as caught:
                yaml.load_all(bad)
            self.assertIn("bad.yaml", str(caught.exception))

    def test_tag_coercions(self) -> None:
        """core 标签的布尔/二八十六进制/特殊浮点分支
        """
        document = yaml.loads(
            "a: !!bool no\nb: !!int 0b101\nc: !!int 0o17\nd: !!int 0x1f\n"
            "e: !!float .inf\nf: !!float 1.5\ng: !!float -0.5\n"
        )
        self.assertEqual(
            {"a": False, "b": 5, "c": 15, "d": 31, "e": float("inf"), "f": 1.5, "g": -0.5},
            document.value,
        )

    def test_key_text_bool(self) -> None:
        """别名键解析成布尔时按小写字符串落键
        """
        self.assertEqual({"a": True, "true": 1}, yaml.loads("a: &x true\n*x: 1\n").value)

    def test_finish_scalar_container_tag(self) -> None:
        """容器标签不能落在空标量上
        """
        for text in ("a: !!map\n", "a: !!seq\n"):
            with self.assertRaises(yaml.YamlError):
                yaml.loads(text)
        self.assertEqual({"a": {"b": 1}}, yaml.loads("a: !!map\n  b: 1\n").value)

    def test_node_property_edges(self) -> None:
        """根节点上的属性、空值、流式/块标量与同一行块集合限制
        """
        self.assertIsNone(yaml.loads("&x  # c\n").value)
        with self.assertRaises(yaml.YamlError):
            yaml.loads("&x\nb: 1\n")
        self.assertEqual([1, 2], yaml.loads("&x [1, 2]\n").value)
        self.assertEqual("t\n", yaml.loads("&x |\n  t\n").value)
        with self.assertRaises(yaml.YamlUnsupportedError):
            yaml.loads("&x - a\n")
        with self.assertRaises(yaml.YamlError):
            yaml.loads("a: &x 1\nb:\n  !!str *x\n")
        with self.assertRaises(yaml.YamlUnsupportedError):
            yaml.loads("a: &x - b\n")
        with self.assertRaises(yaml.YamlUnsupportedError):
            yaml.loads("&x [1]: 2\n")
        self.assertEqual({"a": "one two"}, yaml.loads("a: !!str one\n  two\n").value)
        with self.assertRaises(yaml.YamlError):
            yaml.loads("a: &x 1\nb:\n  - !!str *x\n")

    def test_flow_property_edges(self) -> None:
        """流式属性/别名的空名、重复、未知标签、锚点挂在别名/容器上
        """
        for text in (
            "a: [&]\n",
            "a: [&x &y 1]\n",
            "a: [!]\n",
            "a: [!!str !!int 1]\n",
            "a: [&x 1, *]\n",
            "a: [&x 1, !!str *x]\n",
        ):
            with self.assertRaises(yaml.YamlError):
                yaml.loads(text)
        with self.assertRaises(yaml.YamlUnsupportedError):
            yaml.loads("a: [!foo 1]\n")
        self.assertEqual({"a": [1, 1]}, yaml.loads("a: [&x 1, &y *x]\n").value)
        self.assertEqual({"a": ["s", "s"]}, yaml.loads('a: [&x "s", *x]\n').value)
        with self.assertRaises(yaml.YamlError):
            yaml.loads("a: [!!map [1]]\n")
        with self.assertRaises(yaml.YamlError):
            yaml.loads("a: [!!seq {b: 1}]\n")
        self.assertEqual({"a": [[1], [1]]}, yaml.loads("a: [&x [1], *x]\n").value)
        self.assertEqual({"a": [{}]}, yaml.loads("a: [!!map {}]\n").value)
        self.assertEqual({"a": [[]]}, yaml.loads("a: [!!seq []]\n").value)
        self.assertEqual({"a": [None]}, yaml.loads("a: [!!str]\n").value)
        with self.assertRaises(yaml.YamlUnsupportedError):
            yaml.loads("a:\n  %foo: 1\n")


class MergeKeyTest(unittest.TestCase):
    def test_block_merge(self) -> None:
        """块映射里的 `<<: *alias` 展开成来源条目
        """
        text = "base: &b\n  a: 1\n  b: 2\nchild:\n  <<: *b\n  b: 3\n"
        value = yaml.loads(text).value
        self.assertEqual({"a": 1, "b": 2}, value["base"])
        self.assertEqual({"a": 1, "b": 3}, value["child"])

    def test_merge_order(self) -> None:
        """先合并的优先; 显式键先出现时合并跳过同名键
        """
        text = (
            "a: &a {x: 1, y: 1}\n"
            "b: &b {y: 2, z: 2}\n"
            "c:\n  <<: [*a, *b]\n"
            "d:\n  x: 9\n  <<: *a\n"
        )
        value = yaml.loads(text).value
        self.assertEqual({"x": 1, "y": 1, "z": 2}, value["c"])
        self.assertEqual({"x": 9, "y": 1}, value["d"])

    def test_merge_keeps_position(self) -> None:
        """显式键覆盖合并值时保留原来的位置
        """
        text = "b: &b\n  a: 1\n  c: 2\nchild:\n  <<: *b\n  a: 9\n"
        child = yaml.loads(text).value["child"]
        self.assertEqual(["a", "c"], list(child))
        self.assertEqual(9, child["a"])

    def test_merge_forms(self) -> None:
        """根映射、内联映射与流式映射都支持合并键
        """
        self.assertEqual({"a": 1}, yaml.loads("<<: {a: 1}\n").value)
        self.assertEqual(
            {"x": 1, "y": 2},
            yaml.loads("a: &b {x: 1}\nc: {<<: *b, y: 2}\n").value["c"],
        )
        self.assertEqual(
            {"x": 1, "y": 2},
            yaml.loads("a: &b {x: 1}\nc: {y: 2, <<: *b}\n").value["c"],
        )

    def test_quoted_key_is_literal(self) -> None:
        """引号包起来的 `<<` 仍是普通键
        """
        self.assertEqual({"<<": 1}, yaml.loads("'<<': 1\n").value)
        self.assertEqual({"<<": 1}, yaml.loads("{'<<': 1}\n").value)
        self.assertEqual({"<<": 1}, yaml.loads('{"<<": 1}\n').value)

    def test_merge_errors(self) -> None:
        """合并值不是映射或映射序列时报错
        """
        for text in (
            "a: 1\n<<: 2\n",
            "a: 1\n<<: [1]\n",
            "a: &s 1\nb:\n  <<: *s\n",
            "a: {<<: 1}\n",
            "a: {<<: [1]}\n",
            "a: &s 1\nb: {<<: *s}\n",
        ):
            with self.assertRaises(yaml.YamlError):
                yaml.loads(text)

    def test_merge_round_trip(self) -> None:
        """写出时按合并后的结果展开, 往返数据一致
        """
        text = "b: &b\n  a: 1\nc:\n  <<: *b\n  d: 2\n"
        document = yaml.loads(text)
        self.assertEqual({"a": 1, "d": 2}, yaml.loads(yaml.dumps(document)).value["c"])
        self.assertNotIn("<<", yaml.dumps(document))

class ExplicitKeyTest(unittest.TestCase):
    def test_explicit_scalar_key(self) -> None:
        """`? key` 加 `: value` 解析成一个普通条目
        """
        self.assertEqual({"a": 1}, yaml.loads("? a\n: 1\n").value)
        self.assertEqual({"a": 1, "b": 2}, yaml.loads("? a\n: 1\n? b\n: 2\n").value)
        self.assertEqual({"a:b": 1}, yaml.loads("? 'a:b'\n: 1\n").value)

    def test_explicit_empty_value(self) -> None:
        """没有 `:` 行、`:` 行为空、或下一条还是键时, 值为空
        """
        self.assertEqual({"a": None}, yaml.loads("? a\n").value)
        self.assertEqual({"a": None}, yaml.loads("? a\n:\n").value)
        self.assertEqual({"a": None, "b": 2}, yaml.loads("? a\n? b\n: 2\n").value)
        self.assertEqual({"a": None, "b": 2}, yaml.loads("? a\nb: 2\n").value)

    def test_explicit_block_value(self) -> None:
        """`:` 行后面可以接块标量、流式集合或更深缩进的块
        """
        self.assertEqual({"a": "x\n"}, yaml.loads("? a\n: |\n  x\n").value)
        self.assertEqual({"a": [1, 2]}, yaml.loads("? a\n: [1, 2]\n").value)
        self.assertEqual({"a": {"b": 1}}, yaml.loads("? a\n:\n  b: 1\n").value)

    def test_explicit_dedent(self) -> None:
        """`?` 行之后出现更浅的行时, 该键的值为空, 解析回到外层
        """
        self.assertEqual(
            {"outer": {"a": None}, "next": 1},
            yaml.loads("outer:\n  ? a\nnext: 1\n").value,
        )

    def test_explicit_nested(self) -> None:
        """嵌套块里的复杂键按同一规则解析
        """
        self.assertEqual({"outer": {"a": 1}}, yaml.loads("outer:\n  ? a\n  : 1\n").value)

    def test_explicit_comment(self) -> None:
        """`?` 行与 `:` 行的行尾注释落到条目上
        """
        document = yaml.loads("? a  # 说明\n: 1\n")
        self.assertEqual({"a": 1}, document.value)
        self.assertIn("# 说明", yaml.dumps(document))
        document = yaml.loads("? a\n: 1  # 后置\n")
        self.assertEqual({"a": 1}, document.value)
        self.assertIn("# 后置", yaml.dumps(document))

    def test_explicit_merge_is_literal(self) -> None:
        """`? <<` 是普通键, 不参与合并
        """
        self.assertEqual({"<<": 1}, yaml.loads("? <<\n: 1\n").value)

    def test_explicit_duplicate(self) -> None:
        """复杂键与普通键共用同一套去重规则
        """
        with self.assertRaises(yaml.YamlError):
            yaml.loads("? a\n: 1\n? a\n: 2\n")
        with self.assertRaises(yaml.YamlError):
            yaml.loads("? a\n: 1\na: 2\n")

    def test_explicit_round_trip(self) -> None:
        """写出时不再带 `?`, 往返数据一致
        """
        document = yaml.loads("? a\n: 1\n? b\n: [1]\n")
        text = yaml.dumps(document)
        self.assertNotIn("? ", text)
        self.assertEqual({"a": 1, "b": [1]}, yaml.loads(text).value)

class DateTest(unittest.TestCase):
    def test_date_scalar(self) -> None:
        """`YYYY-MM-DD` 按 PyYAML 口径解析成 `datetime.date`
        """
        self.assertEqual({"a": datetime.date(2004, 3, 31)}, yaml.loads("a: 2004-03-31\n").value)
        self.assertEqual({"a": "2004-03-31"}, yaml.loads("a: '2004-03-31'\n").value)
        self.assertEqual("2004-03-31", yaml.loads("a: !!str 2004-03-31\n").value["a"])
        # 映射键一律按字符串处理, 不做类型解析
        self.assertEqual({"2004-03-31": 1}, yaml.loads("2004-03-31: 1\n").value)

    def test_date_invalid(self) -> None:
        """形如日期但日历上不存在时报错; 该文本作为字符串写出时退回加引号
        """
        for text in ("a: 2004-02-31\n", "a: 2004-13-01\n", "a: 0000-01-01\n"):
            with self.assertRaises(yaml.YamlError):
                yaml.loads(text)
        self.assertEqual('a: "2004-02-31"\n', yaml.dumps({"a": "2004-02-31"}))

    def test_date_emit(self) -> None:
        """日期按 `YYYY-MM-DD` 裸写, 往返一致
        """
        self.assertEqual("a: 2004-03-31\n", yaml.dumps({"a": datetime.date(2004, 3, 31)}))
        self.assertEqual("2004-03-31\n", yaml.dumps(datetime.date(2004, 3, 31)))
        document = yaml.loads("a: 2004-03-31\n")
        self.assertEqual("a: 2004-03-31\n", yaml.dumps(document))
        self.assertEqual(document.value, yaml.loads(yaml.dumps(document)).value)

if __name__ == "__main__":
    unittest.main()
