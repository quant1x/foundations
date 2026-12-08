# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""`mpr.csv` 的离线回归: 解析、格式化、往返一致、文件读写与失败约定。

用例内联样本, 不依赖网络或外部数据源; 覆盖 RFC 4180 的引号 / 换行 / 转义、BOM、三种行尾、
空行与空字段、非法输入的报错行号, 以及写出时的类型转换与最小引号。
"""

import datetime
import tempfile
import unittest
from array import array
from pathlib import Path
from typing import Any, cast

from . import csv


class LoadsTest(unittest.TestCase):
    def test_basic_rows(self) -> None:
        """逗号分列, 每行一个记录
        """
        self.assertEqual([["a", "b"], ["c", "d"]], csv.loads("a,b\nc,d\n"))

    def test_empty_text(self) -> None:
        """空文本与只有空行都得到空表
        """
        self.assertEqual([], csv.loads(""))
        self.assertEqual([], csv.loads("\n\r\n\r"))

    def test_line_endings(self) -> None:
        """LF / CRLF / CR 都当作记录行尾
        """
        self.assertEqual([["a"], ["b"], ["c"], ["d"]], csv.loads("a\nb\r\nc\rd"))

    def test_no_final_newline(self) -> None:
        """末行没有换行也能读
        """
        self.assertEqual([["a", "b"]], csv.loads("a,b"))

    def test_blank_lines_skipped(self) -> None:
        """完全空行跳过, 末尾换行不产生空记录
        """
        self.assertEqual([["a"], ["b"]], csv.loads("\n\na\n\n\nb\n\n"))

    def test_bom_removed(self) -> None:
        """开头的 UTF-8 BOM 去掉
        """
        self.assertEqual([["a", "b"]], csv.loads("\ufeffa,b\n"))

    def test_quoted_fields(self) -> None:
        """引号包裹的字段可以含分隔符 / 引号 / 换行
        """
        text = '"a,b","c""d","e\nf"\n'
        self.assertEqual([["a,b", 'c"d', "e\nf"]], csv.loads(text))

    def test_quoted_crlf_and_cr(self) -> None:
        """引号内的 CRLF 与单独 CR 原样保留, 同时只算一个行号
        """
        self.assertEqual([["a\r\nb", "c\r"]], csv.loads('"a\r\nb","c\r"'))
        self.assertEqual("a\r\nb", csv.loads('"a\r\nb"')[0][0])

    def test_quoted_empty(self) -> None:
        """`""` 是一个空字段, 不是空记录
        """
        self.assertEqual([[""]], csv.loads('""\n'))
        self.assertEqual([["a", ""]], csv.loads('a,""\n'))

    def test_trailing_delimiter(self) -> None:
        """行尾分隔符产生一个空字段
        """
        self.assertEqual([["a", ""]], csv.loads("a,"))
        self.assertEqual([["", ""]], csv.loads(","))
        self.assertEqual([["a", "", "b"]], csv.loads("a,,b"))

    def test_whitespace_preserved(self) -> None:
        """字段两端的空白原样保留
        """
        self.assertEqual([[" a ", " b "]], csv.loads(" a , b \n"))

    def test_custom_dialect(self) -> None:
        """分隔符与引号字符可以替换
        """
        self.assertEqual([["a;b", "c"]], csv.loads("|a;b|;c", delimiter=";", quotechar="|"))
        self.assertEqual([["a", "b"]], csv.loads("a\tb\n", delimiter="\t"))
        self.assertEqual([["a*b", "c*d"]], csv.loads(".a*b.*.c*d.", delimiter="*",
                                                    quotechar="."))

    def test_unclosed_quote(self) -> None:
        """引号未闭合报错并带当前行号
        """
        with self.assertRaises(csv.CsvError) as caught:
            csv.loads('a,b\n"c')
        self.assertEqual(2, caught.exception.line)
        self.assertIn("第 2 行", str(caught.exception))

    def test_unclosed_quote_across_lines(self) -> None:
        """引号内换行后仍未闭合, 行号按失败位置算
        """
        with self.assertRaises(csv.CsvError) as caught:
            csv.loads('"a\r\nb')
        self.assertEqual(2, caught.exception.line)

    def test_junk_after_closing_quote(self) -> None:
        """引号闭合后还有字符报错
        """
        with self.assertRaises(csv.CsvError) as caught:
            csv.loads('a\n"b"c')
        self.assertEqual(2, caught.exception.line)
        self.assertIn("多余字符", caught.exception.message)

    def test_quote_in_unquoted_field(self) -> None:
        """未加引号的字段里出现引号报错
        """
        with self.assertRaises(csv.CsvError) as caught:
            csv.loads('a"b,c\n')
        self.assertEqual(1, caught.exception.line)
        self.assertIn("未加引号", caught.exception.message)

    def test_bad_dialect(self) -> None:
        """分隔符 / 引号字符必须是互不相同的单个非换行字符
        """
        for kwargs in (
            {"delimiter": ""},
            {"delimiter": "ab"},
            {"delimiter": "\n"},
            {"quotechar": "\r"},
            {"delimiter": ",", "quotechar": ","},
            {"delimiter": cast(str, 1)},
            {"quotechar": cast(str, None)},
        ):
            with self.assertRaises(ValueError):
                csv.loads("a", **kwargs)


class DumpsTest(unittest.TestCase):
    def test_basic_rows(self) -> None:
        """每条记录一行, 默认 LF 结尾
        """
        self.assertEqual("a,b\nc,d\n", csv.dumps([["a", "b"], ["c", "d"]]))

    def test_empty_rows(self) -> None:
        """空记录表写出空串
        """
        self.assertEqual("", csv.dumps([]))

    def test_minimal_quoting(self) -> None:
        """只在含分隔符 / 引号 / CR / LF 时加引号
        """
        self.assertEqual('"a,b"\n', csv.dumps([["a,b"]]))
        self.assertEqual('"a""b"\n', csv.dumps([['a"b']]))
        self.assertEqual('"a\nb"\n', csv.dumps([["a\nb"]]))
        self.assertEqual('"a\rb"\n', csv.dumps([["a\rb"]]))
        self.assertEqual("plain\n", csv.dumps([["plain"]]))

    def test_empty_cells(self) -> None:
        """单字段空值写 `""`, 多字段里的空值写空
        """
        self.assertEqual('""\n', csv.dumps([[""]]))
        self.assertEqual("a,\n", csv.dumps([["a", ""]]))
        self.assertEqual("a,\n", csv.dumps([["a", None]]))

    def test_scalar_types(self) -> None:
        """布尔、整数、浮点按固定文本写出
        """
        self.assertEqual(
            "true,false,12,-3,1.5,1.0,inf,-inf,nan\n",
            csv.dumps([[True, False, 12, -3, 1.5, 1.0, float("inf"),
                        float("-inf"), float("nan")]]),
        )

    def test_float_repr(self) -> None:
        """有限浮点按最短往返表示写出
        """
        self.assertEqual("1e+20\n", csv.dumps([[1e20]]))

    def test_custom_dialect(self) -> None:
        """分隔符、引号字符与行尾都可以替换
        """
        self.assertEqual("|a;b|;c\r\n", csv.dumps([["a;b", "c"]], delimiter=";",
                                                  quotechar="|", lineterminator="\r\n"))
        self.assertEqual("a\rb\r", csv.dumps([["a"], ["b"]], lineterminator="\r"))
        self.assertEqual(".a*b.*c\n", csv.dumps([["a*b", "c"]], delimiter="*",
                                                  quotechar="."))

    def test_text_subclass(self) -> None:
        """`str` 的子类按文本写出
        """
        class Code(str):
            """股票代码"""

        self.assertEqual("sh600000\n", csv.dumps([[Code("sh600000")]]))

    def test_iterables(self) -> None:
        """记录表与记录都可以是生成器
        """
        self.assertEqual("a,b\n", csv.dumps((row for row in [("a", "b")])))
        self.assertEqual("a,b\n", csv.dumps([(char for char in "ab")]))

    def test_bad_row(self) -> None:
        """记录是字符串 / 字节串时拒绝
        """
        with self.assertRaises(TypeError):
            csv.dumps(["ab"])
        with self.assertRaises(TypeError):
            csv.dumps([b"ab"])

    def test_empty_row(self) -> None:
        """空记录无法表示, 拒绝写出
        """
        with self.assertRaises(ValueError):
            csv.dumps([[]])

    def test_bad_cell(self) -> None:
        """不支持的单元格类型拒绝写出
        """
        with self.assertRaises(TypeError):
            csv.dumps([[datetime.date(2026, 12, 8)]])
        with self.assertRaises(TypeError):
            csv.dumps([[["nested"]]])

    def test_bad_lineterminator(self) -> None:
        """行尾只接受三种写法
        """
        for value in ("", "\n\r", "x"):
            with self.assertRaises(ValueError):
                csv.dumps([["a"]], lineterminator=value)

    def test_round_trip(self) -> None:
        """读入再写出逐字节一致
        """
        rows = [["a", "b"], ["c,d", 'e"f'], ["line\nbreak", ""], [""]]
        text = csv.dumps(rows)
        self.assertEqual(rows, csv.loads(text))
        self.assertEqual(text, csv.dumps(csv.loads(text)))


class FileTest(unittest.TestCase):
    def test_dump_and_load(self) -> None:
        """写出后读回, 文件是 UTF-8 无 BOM、LF 行尾
        """
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.csv"
            rows = [["code", "name"], ["sh600000", "浦发银行"]]
            csv.dump(rows, path)
            self.assertEqual(rows, csv.load(path))
            data = path.read_bytes()
            self.assertFalse(data.startswith(b"\xef\xbb\xbf"))
            self.assertNotIn(b"\r", data)
            self.assertEqual(b"code,name\nsh600000,\xe6\xb5\xa6\xe5\x8f\x91\xe9\x93\xb6\xe8\xa1\x8c\n",
                             data)

    def test_crlf_written(self) -> None:
        """指定 CRLF 时文件里就是 CRLF
        """
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "crlf.csv"
            csv.dump([["a"], ["b"]], path, lineterminator="\r\n")
            self.assertEqual(b"a\r\nb\r\n", path.read_bytes())

    def test_load_bom_and_encoding(self) -> None:
        """默认编码能去 BOM, 也可以指定其它编码
        """
        with tempfile.TemporaryDirectory() as directory:
            directory_path = Path(directory)
            bom = directory_path / "bom.csv"
            bom.write_bytes(b"\xef\xbb\xbfa,b\n")
            self.assertEqual([["a", "b"]], csv.load(bom))
            latin = directory_path / "latin.csv"
            latin.write_bytes(b"caf\xe9\n")
            self.assertEqual([["caf\xe9"]], csv.load(latin, encoding="latin-1"))

    def test_load_error_has_path_and_line(self) -> None:
        """文件解析失败时消息带路径与行号
        """
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.csv"
            path.write_bytes(b'a,b\n"c')
            with self.assertRaises(csv.CsvError) as caught:
                csv.load(path)
            message = str(caught.exception)
            self.assertIn(str(path), message)
            self.assertIn("第 2 行", message)

    def test_load_missing(self) -> None:
        """文件不存在时抛 OSError
        """
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(FileNotFoundError):
                csv.load(Path(directory) / "missing.csv")

    def test_dump_missing_directory(self) -> None:
        """父目录不存在时抛 OSError, 不代建
        """
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(OSError):
                csv.dump([["a"]], Path(directory) / "missing" / "out.csv")
            self.assertFalse((Path(directory) / "missing").exists())


class LoadsIntoTest(unittest.TestCase):
    def test_zero_copy_unquoted(self) -> None:
        """无引号字段是输入 buffer 上的视图
        """
        data = b"a,b\nc,d\n"
        rows = csv.loads_into(data, lambda *fields: fields)
        self.assertEqual(2, len(rows))
        self.assertEqual(b"a", bytes(rows[0][0]))
        self.assertIs(data, rows[0][0].obj)
        self.assertEqual(b"d", bytes(rows[1][1]))

    def test_quoted_zero_copy(self) -> None:
        """引号内没有转义时仍指向原 buffer
        """
        data = b'"a,b",c\n'
        rows = csv.loads_into(data, lambda *fields: fields)
        self.assertEqual(b"a,b", bytes(rows[0][0]))
        self.assertIs(data, rows[0][0].obj)

    def test_escaped_field_copied_once(self) -> None:
        """含 `""` 的字段复制一次, 逻辑值正确
        """
        data = b'"a""b""c",d\n'
        rows = csv.loads_into(data, lambda *fields: fields)
        self.assertEqual(b'a"b"c', bytes(rows[0][0]))
        self.assertIsNot(data, rows[0][0].obj)
        self.assertEqual(b'a"', bytes(csv.loads_into(b'"a"""\n', lambda *f: f)[0][0]))

    def test_class_factory(self) -> None:
        """类作为行工厂, 按列顺序接收 memoryview
        """
        class Row:
            def __init__(self, code: memoryview, price: memoryview) -> None:
                self.code = str(code, "utf-8")
                self.price = float(cast(Any, price))

        rows = csv.loads_into(b"sh600000,12.5\n", Row)
        self.assertIsInstance(rows[0], Row)
        self.assertEqual("sh600000", rows[0].code)
        self.assertEqual(12.5, rows[0].price)

    def test_numeric_from_view(self) -> None:
        """数值可以直接从视图解析, 不经过中间 str
        """
        def factory(*fields: memoryview) -> tuple[int, float]:
            return int(cast(Any, fields[0])), float(cast(Any, fields[1]))

        self.assertEqual([(12, 1.5)], csv.loads_into(b"12,1.5\n", factory))

    def test_header(self) -> None:
        """header=True 跳过第一条记录
        """
        rows = csv.loads_into(b"code,price\nsh,1.5\n", lambda *fields: fields, header=True)
        self.assertEqual(1, len(rows))
        self.assertEqual(b"sh", bytes(rows[0][0]))
        self.assertEqual([], csv.loads_into(b"a,b\n", lambda *fields: fields, header=True))

    def test_header_false(self) -> None:
        """默认不跳表头
        """
        rows = csv.loads_into(b"code,price\nsh,1.5\n", lambda *fields: fields)
        self.assertEqual(2, len(rows))

    def test_empty_and_bom(self) -> None:
        """空输入、单独 BOM 与开头 BOM
        """
        self.assertEqual([], csv.loads_into(b"", lambda *fields: fields))
        self.assertEqual([], csv.loads_into(b"\xef\xbb\xbf", lambda *fields: fields))
        rows = csv.loads_into(b"\xef\xbb\xbfa,b\n", lambda *fields: fields)
        self.assertEqual(b"a", bytes(rows[0][0]))

    def test_line_endings_and_blank(self) -> None:
        """LF / CRLF / CR 与空行
        """
        rows = csv.loads_into(b"a\n\r\nb\r\nc\rd", lambda *fields: fields)
        self.assertEqual([b"a", b"b", b"c", b"d"], [bytes(row[0]) for row in rows])

    def test_quoted_newlines(self) -> None:
        """引号内的 CRLF / CR / LF 原样保留
        """
        self.assertEqual(b"a\r\nb", bytes(csv.loads_into(b'"a\r\nb"', lambda *f: f)[0][0]))
        self.assertEqual(b"a\rb", bytes(csv.loads_into(b'"a\rb"', lambda *f: f)[0][0]))
        self.assertEqual(b"a\nb", bytes(csv.loads_into(b'"a\nb"', lambda *f: f)[0][0]))

    def test_empty_fields(self) -> None:
        """空字段与行尾分隔符
        """
        rows = csv.loads_into(b",\n", lambda *fields: fields)
        self.assertEqual([b"", b""], [bytes(field) for field in rows[0]])
        self.assertEqual([b"a", b""],
                         [bytes(field) for field in csv.loads_into(b"a,\n",
                                                                   lambda *f: f)[0]])
        self.assertEqual([b""],
                         [bytes(field) for field in csv.loads_into(b'""\n',
                                                                   lambda *f: f)[0]])

    def test_custom_dialect(self) -> None:
        """分隔符与引号字符可以替换
        """
        rows = csv.loads_into(b"|a;b|;c\n", lambda *fields: fields,
                              delimiter=";", quotechar="|")
        self.assertEqual([b"a;b", b"c"], [bytes(field) for field in rows[0]])
        rows = csv.loads_into(b"a\tb\n", lambda *fields: fields, delimiter="\t")
        self.assertEqual([b"a", b"b"], [bytes(field) for field in rows[0]])

    def test_buffer_types(self) -> None:
        """bytes / bytearray / memoryview / array 都可以作输入
        """
        data = bytearray(b"a,b\n")
        rows = csv.loads_into(data, lambda *fields: fields)
        self.assertIs(data, rows[0][0].obj)

        rows = csv.loads_into(memoryview(b"a,b\n"), lambda *fields: fields)
        self.assertEqual(b"a", bytes(rows[0][0]))

        rows = csv.loads_into(array("b", b"a,b\n"), lambda *fields: fields)
        self.assertEqual(b"a", bytes(rows[0][0]))

    def test_bad_input(self) -> None:
        """非缓冲对象拒绝
        """
        with self.assertRaises(TypeError):
            csv.loads_into(cast(Any, "a,b"), lambda *fields: fields)

    def test_bad_dialect(self) -> None:
        """零拷贝入口只接受单字节 ASCII 分隔符与引号字符
        """
        for kwargs in ({"delimiter": "；"}, {"quotechar": "”"}):
            with self.assertRaises(ValueError):
                csv.loads_into(b"a,b", lambda *fields: fields, **cast(Any, kwargs))

    def test_parse_errors(self) -> None:
        """解析失败带行号
        """
        for data, line in ((b'a,b\n"c', 2), (b'a\n"b"c', 2), (b'a"b,c\n', 1)):
            with self.assertRaises(csv.CsvError) as caught:
                csv.loads_into(data, lambda *fields: fields)
            self.assertEqual(line, caught.exception.line)

    def test_factory_type_error(self) -> None:
        """工厂参数个数不匹配时包成 CsvError, 行号是记录起始行
        """
        def one(field: memoryview) -> str:
            return str(field, "utf-8")

        with self.assertRaises(csv.CsvError) as caught:
            csv.loads_into(b"a,b\nc,d\n", one, header=True)
        self.assertEqual(2, caught.exception.line)
        self.assertIn("one", caught.exception.message)


class LoadIntoTest(unittest.TestCase):
    def test_file(self) -> None:
        """按字节读文件并直接构造行对象
        """
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "rows.csv"
            path.write_bytes(b"a,b\nc,d\n")
            rows = csv.load_into(path, lambda *fields: fields)
            self.assertEqual(2, len(rows))
            self.assertEqual(b"d", bytes(rows[1][1]))

    def test_file_header(self) -> None:
        """文件入口也支持跳表头
        """
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "rows.csv"
            path.write_bytes(b"code,price\nsh,1.5\n")
            rows = csv.load_into(path, lambda *fields: fields, header=True)
            self.assertEqual(1, len(rows))

    def test_file_error_has_path_and_line(self) -> None:
        """文件解析失败时消息带路径与行号
        """
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.csv"
            path.write_bytes(b'a,b\n"c')
            with self.assertRaises(csv.CsvError) as caught:
                csv.load_into(path, lambda *fields: fields)
            message = str(caught.exception)
            self.assertIn(str(path), message)
            self.assertIn("第 2 行", message)

    def test_file_missing(self) -> None:
        """文件不存在时抛 OSError
        """
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(FileNotFoundError):
                csv.load_into(Path(directory) / "missing.csv", lambda *fields: fields)


if __name__ == "__main__":
    unittest.main()
