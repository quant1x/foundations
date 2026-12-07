// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! `mpr::yaml` 的离线回归 —— 与 `yaml_test.py` 同一批语义边界。
//!
//! 覆盖类型解析、块 / 流式集合、块标量、注释四种位置、往返与幂等、文件读写与失败约定。
//! 期望值由 Python spec 生成, Rust 只做比对。

use std::fs;
use std::path::PathBuf;
use std::time::{SystemTime, UNIX_EPOCH};

use super::*;

const SAMPLE: &str = concat!(
    "# 顶部说明
",
    "# 第二行
",
    "
",
    "service: api  # 行尾
",
    "ports:
",
    "- 80
",
    "- 443
",
    "# 分组: 数据库
",
    "database:
",
    "  host: db.local
",
    "  # 端口注释
",
    "  port: 5432
",
    "
",
    "  replicas: 2  # 副本
",
    "# 尾部
",
);

const EXPECTED: &str = concat!(
    "# 顶部说明
",
    "# 第二行
",
    "
",
    "service: api  # 行尾
",
    "ports:
",
    "  - 80
",
    "  - 443
",
    "# 分组: 数据库
",
    "database:
",
    "  host: db.local
",
    "  # 端口注释
",
    "  port: 5432
",
    "
",
    "  replicas: 2  # 副本
",
    "# 尾部
",
);

fn parsed(text: &str) -> Document {
    loads(text).expect("应当解析成功")
}

fn lookup<'a>(value: &'a Value, key: &str) -> &'a Value {
    let Value::Mapping(entries) = value else {
        panic!("应当是映射")
    };
    entries
        .iter()
        .find(|(name, _)| name == key)
        .map(|(_, item)| item)
        .expect("缺键")
}

fn temp_path(tag: &str) -> PathBuf {
    let nanos = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .expect("时钟")
        .as_nanos();
    std::env::temp_dir().join(format!(
        "mpr-yaml-{tag}-{}-{nanos}.yaml",
        std::process::id()
    ))
}

fn mapping(entries: Vec<(&str, Value)>) -> Value {
    Value::Mapping(
        entries
            .into_iter()
            .map(|(key, value)| (key.to_string(), value))
            .collect(),
    )
}

#[test]
fn plain_types() {
    let document = parsed(
        "a: hello\nb: true\nc: off\nd: 12\ne: -3\nf: 1.5\ng: .inf\nh: ~\ni:\n\
         j: 0049\nk: 0x1f\nl: 0o17\nm: 0b101\nn: 1_000\no: 2004-03-31\n",
    );
    let value = document.value().expect("有根节点");
    assert_eq!(lookup(&value, "a"), &Value::Str("hello".into()));
    assert_eq!(lookup(&value, "b"), &Value::Bool(true));
    assert_eq!(lookup(&value, "c"), &Value::Bool(false));
    assert_eq!(lookup(&value, "d"), &Value::Int(12));
    assert_eq!(lookup(&value, "e"), &Value::Int(-3));
    assert_eq!(lookup(&value, "f"), &Value::Float(1.5));
    assert_eq!(lookup(&value, "g"), &Value::Float(f64::INFINITY));
    assert_eq!(lookup(&value, "h"), &Value::Null);
    assert_eq!(lookup(&value, "i"), &Value::Null);
    assert_eq!(lookup(&value, "j"), &Value::Str("0049".into()));
    assert_eq!(lookup(&value, "k"), &Value::Int(31));
    assert_eq!(lookup(&value, "l"), &Value::Int(15));
    assert_eq!(lookup(&value, "m"), &Value::Int(5));
    assert_eq!(lookup(&value, "n"), &Value::Int(1000));
    assert_eq!(
        lookup(&value, "o"),
        &Value::Date(Date {
            year: 2004,
            month: 3,
            day: 31
        })
    );
}

#[test]
fn quoted_strings_keep_type() {
    let document = parsed("a: '1001'\nb: \"true\"\nc: 'it''s'\nd: \"a\\tb\\u4e2d\"\n");
    let value = document.value().expect("有根节点");
    assert_eq!(lookup(&value, "a"), &Value::Str("1001".into()));
    assert_eq!(lookup(&value, "b"), &Value::Str("true".into()));
    assert_eq!(lookup(&value, "c"), &Value::Str("it's".into()));
    assert_eq!(lookup(&value, "d"), &Value::Str("a\tb中".into()));
}

#[test]
fn empty_string_is_not_null() {
    let value = parsed("a: ''\nb:\n").value().expect("有根节点");
    assert_eq!(lookup(&value, "a"), &Value::Str(String::new()));
    assert_eq!(lookup(&value, "b"), &Value::Null);
}

#[test]
fn special_floats_round_trip() {
    let document = parsed("a: .inf\nb: -.inf\nc: .nan\n");
    let again = parsed(&dumps(&document));
    let value = again.value().expect("有根节点");
    assert_eq!(lookup(&value, "a"), &Value::Float(f64::INFINITY));
    assert_eq!(lookup(&value, "b"), &Value::Float(f64::NEG_INFINITY));
    match lookup(&value, "c") {
        Value::Float(number) => assert!(number.is_nan()),
        other => panic!("应当为 NaN: {other:?}"),
    }
}

#[test]
fn bad_quotes_and_escapes() {
    for text in ["a: 'x\n", "a: \"x\\\"\n", "a: \"\\x1\"\n", "a: \"\\q\"\n"] {
        assert!(loads(text).is_err(), "{text:?} 应当报错");
    }
}

#[test]
fn flow_anchor_null() {
    let value = parsed("a: [&x]\n").value().expect("文档");
    assert_eq!(lookup(&value, "a"), &Value::Sequence(vec![Value::Null]));
}

#[test]
fn quoted_key_forms() {
    let value = parsed("\"a\\tb\": 1\n'it''s': 2\n")
        .value()
        .expect("有根节点");
    assert_eq!(lookup(&value, "a\tb"), &Value::Int(1));
    assert_eq!(lookup(&value, "it's"), &Value::Int(2));
}

#[test]
fn indentless_sequence_and_nested_mapping() {
    let value = parsed("keywords:\n- 现金\n- 存款\nnext:\n  - id: 1\n    name: 甲\n")
        .value()
        .expect("有根节点");
    assert_eq!(
        lookup(&value, "keywords"),
        &Value::Sequence(vec![Value::Str("现金".into()), Value::Str("存款".into())])
    );
    assert_eq!(
        lookup(&value, "next"),
        &Value::Sequence(vec![mapping(vec![
            ("id", Value::Int(1)),
            ("name", Value::Str("甲".into()))
        ])])
    );
}

#[test]
fn sequence_item_spacing_sets_indent() {
    let value = parsed("-   a: 1\n    b: 2\n").value().expect("有根节点");
    assert_eq!(
        value,
        Value::Sequence(vec![mapping(vec![
            ("a", Value::Int(1)),
            ("b", Value::Int(2))
        ])])
    );
}

#[test]
fn flow_collections_multiline() {
    let value = parsed(
        "a: {x: 1, y: [1, 2,],}\nb: [\n  {label: 甲, accounts: [\"1001\"]},\n  {label: 乙}\n]\n",
    )
    .value()
    .expect("有根节点");
    assert_eq!(
        lookup(&value, "a"),
        &mapping(vec![
            ("x", Value::Int(1)),
            ("y", Value::Sequence(vec![Value::Int(1), Value::Int(2)])),
        ])
    );
    assert_eq!(
        lookup(&value, "b"),
        &Value::Sequence(vec![
            mapping(vec![
                ("label", Value::Str("甲".into())),
                ("accounts", Value::Sequence(vec![Value::Str("1001".into())])),
            ]),
            mapping(vec![("label", Value::Str("乙".into()))]),
        ])
    );
}

#[test]
fn empty_collections() {
    let document = parsed("a: {}\nb: []\n");
    assert_eq!(
        document.value().expect("有根节点"),
        mapping(vec![
            ("a", Value::Mapping(Vec::new())),
            ("b", Value::Sequence(Vec::new()))
        ])
    );
    assert_eq!(dumps(&document), "a: {}\nb: []\n");
}

#[test]
fn multiline_plain_scalar_folds() {
    let value = parsed("a: 第一行\n  第二行\nb: 一\n\n  二\n")
        .value()
        .expect("有根节点");
    assert_eq!(lookup(&value, "a"), &Value::Str("第一行 第二行".into()));
    assert_eq!(lookup(&value, "b"), &Value::Str("一\n二".into()));
}

#[test]
fn comments_keep_their_positions() {
    let document = parsed(SAMPLE);
    assert_eq!(dumps(&document), EXPECTED);
    assert_eq!(dumps(&parsed(EXPECTED)), EXPECTED);
}

#[test]
fn comments_inside_sequence() {
    let text = "# 列表\nitems:\n  # 首项\n  - 甲  # 行尾\n  # 次项\n  - 乙\n";
    assert_eq!(dumps(&parsed(text)), text);
}

#[test]
fn comment_indent_follows_entry() {
    assert_eq!(
        dumps(&parsed("a:\n    # 深注释\n    b: 1\n")),
        "a:\n  # 深注释\n  b: 1\n"
    );
}

#[test]
fn comment_only_and_empty_document() {
    assert_eq!(
        dumps(&parsed("# 只有注释\n# 第二行\n")),
        "# 只有注释\n# 第二行\n"
    );
    assert!(parsed("").value().is_none());
    assert_eq!(dumps(&parsed("")), "");
    assert_eq!(dumps(&parsed("\n\n")), "");
}

#[test]
fn hash_inside_quoted_value_is_not_comment() {
    let document = parsed("a: \"x # y\"  # 真注释\n");
    assert_eq!(
        document.value().expect("有根节点"),
        mapping(vec![("a", Value::Str("x # y".into()))])
    );
    assert_eq!(dumps(&document), "a: \"x # y\"  # 真注释\n");
}

#[test]
fn root_sequence_and_tail() {
    let text = "# 头\n- a  # x\n- b\n\n# 尾\n";
    assert_eq!(dumps(&parsed(text)), text);
}

#[test]
fn root_flow_keeps_trailing_comment() {
    let document = parsed("[1, 2]  # 注释\n");
    assert_eq!(
        document.value().expect("有根节点"),
        Value::Sequence(vec![Value::Int(1), Value::Int(2)])
    );
    assert_eq!(dumps(&document), "- 1  # 注释\n- 2\n");
}

#[test]
fn root_shapes() {
    assert_eq!(
        parsed("hello\n").value().expect("有根节点"),
        Value::Str("hello".into())
    );
    assert_eq!(
        parsed("|\n  x\n").value().expect("有根节点"),
        Value::Str("x\n".into())
    );
    assert_eq!(
        parsed("{a: 1}\n").value().expect("有根节点"),
        mapping(vec![("a", Value::Int(1))])
    );
}

#[test]
fn block_scalars_and_chomping() {
    let value = parsed("a: |\n  x\n  y\nb: |-\n  x\nc: |+\n  x\n\nd: >\n  x\n  y\n")
        .value()
        .expect("有根节点");
    assert_eq!(lookup(&value, "a"), &Value::Str("x\ny\n".into()));
    assert_eq!(lookup(&value, "b"), &Value::Str("x".into()));
    assert_eq!(lookup(&value, "c"), &Value::Str("x\n\n".into()));
    assert_eq!(lookup(&value, "d"), &Value::Str("x y\n".into()));
}

#[test]
fn multiline_string_written_as_literal() {
    for text in ["a\nb", "a\nb\n", "a\n\nb"] {
        let document = Document::from_value(mapping(vec![("k", Value::Str(text.into()))]));
        assert_eq!(
            parsed(&dumps(&document)).value().expect("有根节点"),
            mapping(vec![("k", Value::Str(text.into()))])
        );
    }
}

#[test]
fn block_scalar_header_comment() {
    let text = "a: |  # 说明\n  line\n";
    let document = parsed(text);
    assert_eq!(
        document.value().expect("有根节点"),
        mapping(vec![("a", Value::Str("line\n".into()))])
    );
    assert_eq!(dumps(&document), text);
}

#[test]
fn block_scalar_edges() {
    for text in ["a: |+-\n  x\n", "a: |x\n  x\n"] {
        assert!(loads(text).is_err());
    }
    assert_eq!(
        parsed("a: |2\n  x\n").value().expect("有根节点"),
        mapping(vec![("a", Value::Str("x\n".into()))])
    );
    let blank = parsed("a: |\n  x\n\nb: 1\n");
    assert_eq!(
        blank.value().expect("有根节点"),
        mapping(vec![("a", Value::Str("x\n".into())), ("b", Value::Int(1))])
    );
    assert_eq!(dumps(&blank), "a: |\n  x\n\nb: 1\n");
    let empty = parsed("a: |\nb: 1\n");
    assert_eq!(
        empty.value().expect("有根节点"),
        mapping(vec![("a", Value::Str(String::new())), ("b", Value::Int(1))])
    );
    assert_eq!(dumps(&empty), "a: \"\"\nb: 1\n");
}

#[test]
fn canonical_sequence_mapping() {
    assert_eq!(
        dumps(&parsed("- id: 1\n  name: 甲\n- id: 2\n")),
        "- id: 1\n  name: 甲\n- id: 2\n"
    );
    assert_eq!(dumps(&parsed("- [1, 2]\n")), "-\n  - 1\n  - 2\n");
    assert_eq!(
        dumps(&parsed("- - a\n  - b\n- c\n")),
        "-\n  - a\n  - b\n- c\n"
    );
    assert_eq!(dumps(&parsed("-\n")), "- null\n");
    assert_eq!(dumps(&parsed("- []\n- []  # c\n")), "- []\n- []  # c\n");
}

#[test]
fn sequence_item_comments_and_blocks() {
    assert_eq!(dumps(&parsed("- {a: 1}  # c\n")), "-  # c\n  a: 1\n");
    assert_eq!(dumps(&parsed("- {}  # c\n")), "-  # c\n  {}\n");
    assert_eq!(
        dumps(&parsed("a:\n  - |\n    l1\n    l2\n")),
        "a:\n  - |\n    l1\n    l2\n"
    );
}

#[test]
fn strings_quote_only_when_needed() {
    assert_eq!(
        dumps(&Document::from_value(mapping(vec![
            ("a", Value::Str("true".into())),
            ("b", Value::Str("1001".into())),
            ("c", Value::Str("0049".into())),
            ("d", Value::Str("hello".into())),
        ]))),
        "a: \"true\"\nb: \"1001\"\nc: 0049\nd: hello\n"
    );
    assert_eq!(
        dumps(&Document::from_value(mapping(vec![("a:b", Value::Int(1))]))),
        "\"a:b\": 1\n"
    );
}

#[test]
fn escaping_backslash_quote_control() {
    let value = mapping(vec![("a", Value::Str("x\\y\"z\x01".into()))]);
    assert_eq!(
        parsed(&dumps(&Document::from_value(value)))
            .value()
            .expect("有根节点"),
        mapping(vec![("a", Value::Str("x\\y\"z\x01".into()))])
    );
}

#[test]
fn plain_safe_edges() {
    for text in ["#tag", "x,", "!x", "x:", "a # b", "  x", "", "x\ty", "a,b"] {
        let value = mapping(vec![("a", Value::Str(text.into()))]);
        assert_eq!(
            parsed(&dumps(&Document::from_value(value)))
                .value()
                .expect("有根节点"),
            mapping(vec![("a", Value::Str(text.into()))])
        );
    }
}

#[test]
fn round_trip_plain_values() {
    let value = mapping(vec![
        (
            "a",
            Value::Sequence(vec![
                Value::Int(1),
                Value::Float(2.5),
                Value::Bool(true),
                Value::Null,
                Value::Str("甲".into()),
            ]),
        ),
        ("b", mapping(vec![("c", Value::Str(String::new()))])),
    ]);
    assert_eq!(
        parsed(&dumps(&Document::from_value(value.clone())))
            .value()
            .expect("有根节点"),
        value
    );
}

#[test]
fn round_trip_is_idempotent() {
    let first = dumps(&parsed(SAMPLE));
    assert_eq!(dumps(&parsed(&first)), first);
}

#[test]
fn document_value_is_plain_tree() {
    assert_eq!(
        parsed("a:\n  - b: 1\n").value().expect("有根节点"),
        mapping(vec![(
            "a",
            Value::Sequence(vec![mapping(vec![("b", Value::Int(1))])])
        )])
    );
}

#[test]
fn file_dump_and_load() {
    let path = temp_path("io");
    dump(
        &Document::from_value(mapping(vec![("a", Value::Str("甲".into()))])),
        &path,
    )
    .expect("写文件");
    let payload = fs::read(&path).expect("读文件");
    assert!(payload.ends_with(b"\n"));
    assert!(!payload.contains(&b'\r'));
    assert_eq!(payload, "a: 甲\n".as_bytes());
    assert_eq!(
        load(&path).expect("读 YAML").value().expect("有根节点"),
        mapping(vec![("a", Value::Str("甲".into()))])
    );
    fs::remove_file(&path).ok();
}

#[test]
fn load_error_names_the_file() {
    let path = temp_path("bad");
    fs::write(&path, "a: [1\n").expect("写文件");
    let error = load(&path).expect_err("应当报错");
    assert!(error.to_string().contains(&path.display().to_string()));
    fs::remove_file(&path).ok();
}

#[test]
fn rejected_inputs() {
    for text in [
        "a:\n\tb: 1\n",
        "a: 1\na: 2\n",
        "a: \"x\n",
        "a: [1, 2\n",
        "a: 1\n  b: 2\n",
        "a: [1]\n  b: 2\n",
        "a:\n  b: \"x\"\n    c: 2\n",
        "a:\n  b: 1\n  - c\n",
        "a:\n  b: 1\n  c\n",
        "a: [1] x\n",
        "a: {a: }\n",
        "a: [[1] 2]\n",
        "a: {a: [1] b}\n",
        "a: {a}\n",
        "a: {a: 1, a: 2}\n",
        "a: {[1]: 2}\n",
        "[1]]\n",
        "hello\nworld\n",
        ": 1\n",
        "a: text\n  - item\n",
        "- \"a\"\n  - b\n",
    ] {
        assert!(loads(text).is_err(), "{text:?} 应当报错");
    }
}

#[test]
fn unsupported_inputs() {
    for text in [
        "? [1]\n: x\n",
        "?\n: 1\n",
        "? a: 1\n",
        "- ? a\n  : 1\n",
        "{? a: 1}\n",
    ] {
        assert_eq!(
            loads(text).expect_err("应当报错").kind(),
            ErrorKind::Unsupported,
            "{text:?}"
        );
    }
    assert_eq!(
        loads("%YAML 1.2\n---\na: 1\n")
            .expect_err("应当报错")
            .kind(),
        ErrorKind::Unsupported
    );
    assert!(loads("&x: 1\n").is_err());
}

#[test]
fn integer_overflow_is_explicit() {
    let error = loads("a: 9223372036854775808\n").expect_err("超出 i64");
    assert_eq!(error.kind(), ErrorKind::Syntax);
    assert!(error.message().contains("i64"));
}

#[test]
fn flow_null_key_and_quoted_scalars() {
    let value = parsed("a: {null: 1}\nb: ['it''s', \"a\\\"b\"]\n")
        .value()
        .expect("有根节点");
    assert_eq!(lookup(&value, "a"), &mapping(vec![("null", Value::Int(1))]));
    assert_eq!(
        lookup(&value, "b"),
        &Value::Sequence(vec![Value::Str("it's".into()), Value::Str("a\"b".into())])
    );
}

#[test]
fn error_accessors() {
    let error = loads("a: [1\n").expect_err("应当报错");
    assert_eq!(error.kind(), ErrorKind::Syntax);
    assert_eq!(error.line(), Some(1));
    assert!(error.message().contains("流式集合"));
    let bare = YamlError {
        kind: ErrorKind::Syntax,
        message: "裸错误".into(),
        line: None,
    };
    assert_eq!(bare.line(), None);
    assert_eq!(bare.to_string(), "裸错误");
}

#[test]
fn load_io_error() {
    let path = temp_path("missing");
    let error = load(&path).expect_err("文件不存在");
    assert!(matches!(error, LoadError::Io { .. }));
    assert!(error.to_string().contains(&path.display().to_string()));
    assert!(std::error::Error::source(&error).is_some());

    let path = temp_path("bad-source");
    fs::write(&path, "a: [1\n").expect("写文件");
    let error = load(&path).expect_err("解析失败");
    assert!(matches!(error, LoadError::Yaml { .. }));
    assert!(std::error::Error::source(&error).is_some());
    fs::remove_file(&path).ok();
}

#[test]
fn numeric_edges() {
    let value = parsed("a: +3\nb: 1e5\nc: +1.5\nd: 1__0\ne: 1e\nf: 0x\ng: 1e+5\n")
        .value()
        .expect("有根节点");
    assert_eq!(lookup(&value, "a"), &Value::Int(3));
    assert_eq!(lookup(&value, "b"), &Value::Float(100000.0));
    assert_eq!(lookup(&value, "c"), &Value::Float(1.5));
    assert_eq!(lookup(&value, "d"), &Value::Str("1__0".into()));
    assert_eq!(lookup(&value, "e"), &Value::Str("1e".into()));
    assert_eq!(lookup(&value, "f"), &Value::Str("0x".into()));
    assert_eq!(lookup(&value, "g"), &Value::Float(100000.0));
    assert!(loads("a: 999999999999999999999999999999999999999\n").is_err());
}

#[test]
fn double_quote_escapes() {
    let text = concat!(
        r#"a: "\0\a\b\n\v\f\r\e\/\ \N\_\L\P\x41\u0042\U0001F600""#,
        "\n"
    );
    let value = parsed(text).value().expect("有根节点");
    assert_eq!(
        lookup(&value, "a"),
        &Value::Str("\0\u{7}\u{8}\n\u{b}\u{c}\r\u{1b}/ \u{85}\u{a0}\u{2028}\u{2029}AB😀".into())
    );
    for text in [r#"a: "\U00110000""#, r#"a: "\uZZZZ""#, r#"a: "\U0001F60""#] {
        assert!(loads(text).is_err(), "{text:?} 应当报错");
    }
}

#[test]
fn flow_mapping_key_types() {
    let value = parsed("a: {1: x, 1.5: y, true: z}\n")
        .value()
        .expect("有根节点");
    assert_eq!(
        lookup(&value, "a"),
        &mapping(vec![
            ("1", Value::Str("x".into())),
            ("1.5", Value::Str("y".into())),
            ("true", Value::Str("z".into())),
        ])
    );
}

#[test]
fn dash_only_nested_node() {
    let document = parsed("a:\n  -\n    hello\n");
    assert_eq!(
        document.value().expect("有根节点"),
        mapping(vec![(
            "a",
            Value::Sequence(vec![Value::Str("hello".into())])
        )])
    );
    assert_eq!(dumps(&document), "a:\n  - hello\n");
}

#[test]
fn root_emission_shapes() {
    assert_eq!(dumps(&parsed("{}\n")), "{}\n");
    assert_eq!(dumps(&parsed("[]\n")), "[]\n");
    assert_eq!(dumps(&parsed("{}  # c\n")), "{}  # c\n");
    assert_eq!(dumps(&parsed("[]  # c\n")), "[]  # c\n");
    assert_eq!(dumps(&parsed("hello\n")), "hello\n");
    assert_eq!(dumps(&parsed("|\n  x\n")), "|\n  x\n");
}

#[test]
fn format_control_escapes() {
    let value = mapping(vec![(
        "a",
        Value::Str("\0\u{7}\u{8}\t\n\u{b}\u{c}\r\u{1b}".into()),
    )]);
    assert_eq!(
        parsed(&dumps(&Document::from_value(value.clone())))
            .value()
            .expect("有根节点"),
        value
    );
}

#[test]
fn region_edges() {
    // 短路操作数与 `?` 错误边: 每条构造一个最小输入。
    let accepted = [
        ("a: .5\n", "a: 0.5\n"),
        ("a: 1\t# c\n", "a: 1  # c\n"),
        ("a:\t1\n", "a: 1\n"),
    ];
    for (text, want) in accepted {
        assert_eq!(dumps(&parsed(text)), want, "{text:?}");
    }
    let rejected = [
        "\tx\n",
        "|x\n  y\n",
        "hello\n  a: 1\n",
        "a: 1\n\tb: 2\n",
        "- <<: 1\n",
        "a:\n  b: 1\n\tc: 2\n",
        "a:\n- [1\n",
        "a: x\n\n\ty\n",
        "a: x\n\ty\n",
        "- - [1\n",
        "- \"a\"\n\tb\n",
        "- a\n- [1\n",
        "-\n\tx\n",
        "-\n  [1\n",
        "- |x\n  y\n",
        "- [1\n",
        "- [1]\n  x\n",
        "- a\n  b: 1\n",
        "a: [\"\\q\"]\n",
        "a: {\"\\q\": 1}\n",
        "a: [1]\n\tb\n",
        "a:\n  b: \"x\"\n\tc: 2\n",
    ];
    for text in rejected {
        assert!(loads(text).is_err(), "{text:?} 应当报错");
    }
}

#[test]
fn flow_internal_eof_guards() {
    let mut anchors = std::collections::HashMap::new();
    assert!(FlowParser::new("[", 1, &mut anchors).parse().is_err());
    assert!(FlowParser::new("{", 1, &mut anchors).parse().is_err());
    assert!(FlowParser::new("", 1, &mut anchors).value(false).is_err());
}

#[test]
fn dash_only_followed_by_sibling() {
    let document = parsed("a:\n  -\nb: 1\n");
    assert_eq!(
        document.value().expect("有根节点"),
        mapping(vec![
            ("a", Value::Sequence(vec![Value::Null])),
            ("b", Value::Int(1))
        ])
    );
    assert_eq!(dumps(&document), "a:\n  - null\nb: 1\n");
}

#[test]
fn advanced_anchors_and_aliases() {
    let value = parsed("a: &x 1\nb: *x\n").value().expect("文档");
    assert_eq!(lookup(&value, "b"), &Value::Int(1));
    let value = parsed("a: &x\n  k: 1\nb: *x\n").value().expect("文档");
    assert_eq!(lookup(&value, "b"), lookup(&value, "a"));
    let value = parsed("- &i 1\n- *i\n").value().expect("文档");
    assert_eq!(value, Value::Sequence(vec![Value::Int(1), Value::Int(1)]));
    let value = parsed("a: [&x 1, *x]\n").value().expect("文档");
    assert_eq!(
        lookup(&value, "a"),
        &Value::Sequence(vec![Value::Int(1), Value::Int(1)])
    );
    let value = parsed("&k key: 1\nv: *k\n").value().expect("文档");
    assert_eq!(lookup(&value, "v"), &Value::Str("key".to_string()));
    let value = parsed("a: &v x\n*v: 1\n").value().expect("文档");
    assert_eq!(lookup(&value, "x"), &Value::Int(1));
    let value = parsed("a: &x 1\nb: &x 2\nc: *x\n").value().expect("文档");
    assert_eq!(lookup(&value, "c"), &Value::Int(2));
    let value = parsed("a: [&x]\n").value().expect("文档");
    assert_eq!(lookup(&value, "a"), &Value::Sequence(vec![Value::Null]));
}

#[test]
fn advanced_anchor_errors() {
    for text in [
        "a: *x\n",
        "&a [*a]\n",
        "&a\n  *a\n",
        "a: &\n",
        "a: &x &y 1\n",
        "a: !!str !!int 1\n",
        "a: *\n",
        "a: *x y\n",
        "a: &x 1\nb: !!str *x\n",
    ] {
        assert!(loads(text).is_err(), "{text:?} 应当报错");
    }
    assert_eq!(
        loads("a: &m {k: 1}\n*m: 2\n").expect_err("非标量键").kind(),
        ErrorKind::Unsupported
    );
}

#[test]
fn advanced_tags() {
    let value = parsed(
        "a: !!str 1\nb: !!str null\nc: !!int '12'\nd: !!float 1\ne: !!bool yes\nf: !!null ~\n",
    )
    .value()
    .expect("文档");
    assert_eq!(lookup(&value, "a"), &Value::Str("1".to_string()));
    assert_eq!(lookup(&value, "b"), &Value::Str("null".to_string()));
    assert_eq!(lookup(&value, "c"), &Value::Int(12));
    assert_eq!(lookup(&value, "d"), &Value::Float(1.0));
    assert_eq!(lookup(&value, "e"), &Value::Bool(true));
    assert_eq!(lookup(&value, "f"), &Value::Null);
    let value = parsed("a: &x !!str 1\nb: !!str &y 2\n")
        .value()
        .expect("文档");
    assert_eq!(lookup(&value, "a"), &Value::Str("1".to_string()));
    assert_eq!(lookup(&value, "b"), &Value::Str("2".to_string()));
    let value = parsed("!!str 1: x\n").value().expect("文档");
    assert_eq!(lookup(&value, "1"), &Value::Str("x".to_string()));
    let value = parsed("a: !!str |\n  x\n").value().expect("文档");
    assert_eq!(lookup(&value, "a"), &Value::Str("x\n".to_string()));
    let value = parsed("a: !!map {b: 1}\nb: !!seq [1]\n")
        .value()
        .expect("文档");
    assert_eq!(lookup(&value, "a"), lookup(&value, "a"));
    assert_eq!(lookup(&value, "b"), &Value::Sequence(vec![Value::Int(1)]));
}

#[test]
fn advanced_tag_errors() {
    for text in [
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
    ] {
        assert!(loads(text).is_err(), "{text:?} 应当报错");
    }
}

#[test]
fn advanced_multi_document() {
    let documents = loads_all("---\na: 1\n---\nb: 2\n").expect("多文档");
    assert_eq!(documents.len(), 2);
    assert_eq!(
        documents[0].value().expect("文档"),
        mapping(vec![("a", Value::Int(1))])
    );
    assert_eq!(
        documents[1].value().expect("文档"),
        mapping(vec![("b", Value::Int(2))])
    );
    assert_eq!(dumps_all(&documents), "---\na: 1\n---\nb: 2\n");
    assert_eq!(loads_all("---\n---\n").expect("空文档").len(), 2);
    assert_eq!(
        dumps_all(&loads_all("---\n---\n").expect("空文档")),
        "---\n---\n"
    );
    assert_eq!(
        loads_all("a: 1\n...\n---\nb: 2\n").expect("多文档").len(),
        2
    );
    let documents = loads_all("a: 1\n# t\n---\n# h\nb: 2\n").expect("多文档");
    assert_eq!(documents[0].tail, vec!["# t".to_string()]);
    assert_eq!(documents[1].head, vec!["# h".to_string()]);
    assert_eq!(
        loads_all("\u{feff}---\r\na: 1\r\n---\r\nb: 2\r\n")
            .expect("多文档")
            .len(),
        2
    );
    assert_eq!(dumps_all(&[]), "");
}

#[test]
fn advanced_multi_document_errors() {
    assert!(loads("a: 1\n---\nb: 2\n").is_err());
    assert!(loads_all("a: 1\n...\nb: 2\n").is_err());
    assert_eq!(
        loads("--- a\n").expect_err("行内标记").kind(),
        ErrorKind::Unsupported
    );
    assert_eq!(
        loads("%YAML 1.2\n---\na: 1\n").expect_err("指令").kind(),
        ErrorKind::Unsupported
    );
    let error = loads_all("---\na: 1\n---\nb: [1\n").expect_err("第二份文档");
    assert_eq!(error.line(), Some(4));
}

#[test]
fn advanced_stream_edges() {
    let document = loads_all("--- # c\na: 1\n").expect("文档")[0].clone();
    assert_eq!(document.head, vec!["# c".to_string()]);
    let document = loads_all("a: 1\n... # c\n").expect("文档")[0].clone();
    assert_eq!(document.tail, vec!["# c".to_string()]);
    assert_eq!(loads_all("...\n").expect("空文档").len(), 1);
    assert_eq!(loads_all("").expect("空文档").len(), 1);
    assert_eq!(loads_all("# pre\n---\na: 1\n").expect("文档").len(), 1);
    assert_eq!(loads_all("a: 1\n...\n").expect("文档").len(), 1);
}

#[test]
fn advanced_load_all_file() {
    let path = temp_path("multi");
    fs::write(&path, "---\na: 1\n---\nb: 2\n").expect("写入");
    let documents = load_all(&path).expect("多文档");
    assert_eq!(documents.len(), 2);
    fs::write(&path, "---\na: 1\n---\nb: [1\n").expect("写入");
    assert!(load_all(&path).is_err());
    fs::remove_file(&path).ok();
}

#[test]
fn advanced_tag_coercions() {
    let value = parsed(
        "a: !!bool no\nb: !!int 0b101\nc: !!int 0o17\nd: !!int 0x1f\ne: !!float .inf\nf: !!float 1.5\ng: !!float -0.5\n",
    )
    .value()
    .expect("文档");
    assert_eq!(lookup(&value, "a"), &Value::Bool(false));
    assert_eq!(lookup(&value, "b"), &Value::Int(5));
    assert_eq!(lookup(&value, "c"), &Value::Int(15));
    assert_eq!(lookup(&value, "d"), &Value::Int(31));
    assert_eq!(lookup(&value, "e"), &Value::Float(f64::INFINITY));
    assert_eq!(lookup(&value, "f"), &Value::Float(1.5));
    assert_eq!(lookup(&value, "g"), &Value::Float(-0.5));
}

#[test]
fn advanced_key_bool() {
    let value = parsed("a: &x true\n*x: 1\n").value().expect("文档");
    assert_eq!(lookup(&value, "true"), &Value::Int(1));
}

#[test]
fn advanced_finish_scalar_tag() {
    for text in ["a: !!map\n", "a: !!seq\n"] {
        assert!(loads(text).is_err(), "{text:?} 应当报错");
    }
    let value = parsed("a: !!map\n  b: 1\n").value().expect("文档");
    assert_eq!(lookup(&value, "a"), lookup(&value, "a"));
}

#[test]
fn advanced_node_property_edges() {
    assert!(parsed("&x  # c\n").value().is_some());
    assert!(loads("&x\nb: 1\n").is_err());
    assert_eq!(
        parsed("&x [1, 2]\n").value().expect("文档"),
        Value::Sequence(vec![Value::Int(1), Value::Int(2)])
    );
    assert_eq!(
        parsed("&x |\n  t\n").value().expect("文档"),
        Value::Str("t\n".to_string())
    );
    assert!(loads("&x - a\n").is_err());
    assert!(loads("a: &x 1\nb:\n  !!str *x\n").is_err());
    assert!(loads("a: &x - b\n").is_err());
    assert!(loads("&x [1]: 2\n").is_err());
    let value = parsed("a: !!str one\n  two\n").value().expect("文档");
    assert_eq!(lookup(&value, "a"), &Value::Str("one two".to_string()));
    assert!(loads("a: &x 1\nb:\n  - !!str *x\n").is_err());
}

#[test]
fn advanced_flow_property_edges() {
    for text in [
        "a: [&]\n",
        "a: [&x &y 1]\n",
        "a: [!]\n",
        "a: [!!str !!int 1]\n",
        "a: [&x 1, *]\n",
        "a: [&x 1, !!str *x]\n",
    ] {
        assert!(loads(text).is_err(), "{text:?} 应当报错");
    }
    assert_eq!(
        loads("a: [!foo 1]\n").expect_err("未知标签").kind(),
        ErrorKind::Unsupported
    );
    let value = parsed("a: [&x 1, &y *x]\n").value().expect("文档");
    assert_eq!(
        lookup(&value, "a"),
        &Value::Sequence(vec![Value::Int(1), Value::Int(1)])
    );
    let value = parsed("a: [&x \"s\", *x]\n").value().expect("文档");
    assert_eq!(
        lookup(&value, "a"),
        &Value::Sequence(vec![
            Value::Str("s".to_string()),
            Value::Str("s".to_string())
        ])
    );
    assert!(loads("a: [!!map [1]]\n").is_err());
    assert!(loads("a: [!!seq {b: 1}]\n").is_err());
    let value = parsed("a: [&x [1], *x]\n").value().expect("文档");
    assert_eq!(
        lookup(&value, "a"),
        &Value::Sequence(vec![
            Value::Sequence(vec![Value::Int(1)]),
            Value::Sequence(vec![Value::Int(1)])
        ])
    );
    let value = parsed("a: [!!map {}]\n").value().expect("文档");
    assert_eq!(
        lookup(&value, "a"),
        &Value::Sequence(vec![Value::Mapping(Vec::new())])
    );
    let value = parsed("a: [!!seq []]\n").value().expect("文档");
    assert_eq!(
        lookup(&value, "a"),
        &Value::Sequence(vec![Value::Sequence(Vec::new())])
    );
    let value = parsed("a: [!!str]\n").value().expect("文档");
    assert_eq!(lookup(&value, "a"), &Value::Sequence(vec![Value::Null]));
    assert_eq!(
        loads("a:\n  %foo: 1\n").expect_err("指令").kind(),
        ErrorKind::Unsupported
    );
}

#[test]
fn advanced_remaining_edges() {
    assert!(load_all(&temp_path("missing-multi")).is_err());
    let value = parsed("a: !!float -.inf\nb: !!float .nan\n")
        .value()
        .expect("文档");
    assert_eq!(lookup(&value, "a"), &Value::Float(f64::NEG_INFINITY));
    assert!(matches!(lookup(&value, "b"), Value::Float(number) if number.is_nan()));
    let value = parsed("&x  # c\n  k: 1\n").value().expect("文档");
    assert_eq!(value, mapping(vec![("k", Value::Int(1))]));
    let value = parsed("&x  # c\n  - 1\n").value().expect("文档");
    assert_eq!(value, Value::Sequence(vec![Value::Int(1)]));
    let value = parsed("a: &x 1\nb:\n  &y *x\n").value().expect("文档");
    assert_eq!(lookup(&value, "b"), &Value::Int(1));
    assert_eq!(
        parsed("&x [1]  # c\n").value().expect("文档"),
        Value::Sequence(vec![Value::Int(1)])
    );
    assert_eq!(
        parsed("&x {a: 1}  # c\n").value().expect("文档"),
        mapping(vec![("a", Value::Int(1))])
    );
}

#[test]
fn advanced_error_regions() {
    for text in [
        "&\n",
        "&x\n\tb: 1\n",
        "!!map\n  - 1\n",
        "&x |x\n  t\n",
        "*x: 1\n",
        "&: 1\n",
        "!!int x: 1\n",
        "- &\n",
        "- *x\n",
        "- !!map\n  - 1\n",
        "- !!map - 1\n",
        "- !!seq a: 1\n",
        "- !!map [1]\n",
        "[!!int x]\n",
    ] {
        assert!(loads(text).is_err(), "{text:?} 应当报错");
    }
}

#[test]
fn merge_block() {
    let value = parsed("base: &b\n  a: 1\n  b: 2\nchild:\n  <<: *b\n  b: 3\n")
        .value()
        .expect("文档");
    assert_eq!(
        lookup(&value, "base"),
        &mapping(vec![("a", Value::Int(1)), ("b", Value::Int(2))])
    );
    assert_eq!(
        lookup(&value, "child"),
        &mapping(vec![("a", Value::Int(1)), ("b", Value::Int(3))])
    );
}

#[test]
fn merge_order() {
    let value = parsed(
        "a: &a {x: 1, y: 1}\nb: &b {y: 2, z: 2}\nc:\n  <<: [*a, *b]\nd:\n  x: 9\n  <<: *a\n",
    )
    .value()
    .expect("文档");
    assert_eq!(
        lookup(&value, "c"),
        &mapping(vec![
            ("x", Value::Int(1)),
            ("y", Value::Int(1)),
            ("z", Value::Int(2))
        ])
    );
    assert_eq!(
        lookup(&value, "d"),
        &mapping(vec![("x", Value::Int(9)), ("y", Value::Int(1))])
    );
}

#[test]
fn merge_keeps_position() {
    let value = parsed("b: &b\n  a: 1\n  c: 2\nchild:\n  <<: *b\n  a: 9\n")
        .value()
        .expect("文档");
    assert_eq!(
        lookup(&value, "child"),
        &mapping(vec![("a", Value::Int(9)), ("c", Value::Int(2))])
    );
}

#[test]
fn merge_forms() {
    assert_eq!(
        parsed("<<: {a: 1}\n").value().expect("文档"),
        mapping(vec![("a", Value::Int(1))])
    );
    let value = parsed("a: &b {x: 1}\nc: {<<: *b, y: 2}\n")
        .value()
        .expect("文档");
    assert_eq!(
        lookup(&value, "c"),
        &mapping(vec![("x", Value::Int(1)), ("y", Value::Int(2))])
    );
    let value = parsed("a: &b {x: 1}\nc: {y: 2, <<: *b}\n")
        .value()
        .expect("文档");
    assert_eq!(
        lookup(&value, "c"),
        &mapping(vec![("y", Value::Int(2)), ("x", Value::Int(1))])
    );
}

#[test]
fn merge_quoted_key_is_literal() {
    for text in ["'<<': 1\n", "{'<<': 1}\n", "{\"<<\": 1}\n"] {
        assert_eq!(
            parsed(text).value().expect("文档"),
            mapping(vec![("<<", Value::Int(1))]),
            "{text:?}"
        );
    }
}

#[test]
fn merge_errors() {
    for text in [
        "a: 1\n<<: 2\n",
        "a: 1\n<<: [1]\n",
        "a: &s 1\nb:\n  <<: *s\n",
        "a: {<<: 1}\n",
        "a: {<<: [1]}\n",
        "a: &s 1\nb: {<<: *s}\n",
        "<<: *x\n",
    ] {
        assert!(loads(text).is_err(), "{text:?} 应当报错");
    }
}

#[test]
fn merge_round_trip() {
    let document = parsed("b: &b\n  a: 1\nc:\n  <<: *b\n  d: 2\n");
    let text = dumps(&document);
    assert!(!text.contains("<<"), "{text:?}");
    let value = loads(&text).expect("往返").value().expect("文档");
    assert_eq!(
        lookup(&value, "c"),
        &mapping(vec![("a", Value::Int(1)), ("d", Value::Int(2))])
    );
}

#[test]
fn explicit_scalar_key() {
    assert_eq!(
        parsed("? a\n: 1\n").value().expect("文档"),
        mapping(vec![("a", Value::Int(1))])
    );
    assert_eq!(
        parsed("? a\n: 1\n? b\n: 2\n").value().expect("文档"),
        mapping(vec![("a", Value::Int(1)), ("b", Value::Int(2))])
    );
    assert_eq!(
        parsed("? 'a:b'\n: 1\n").value().expect("文档"),
        mapping(vec![("a:b", Value::Int(1))])
    );
}

#[test]
fn explicit_empty_value() {
    assert_eq!(
        parsed("? a\n").value().expect("文档"),
        mapping(vec![("a", Value::Null)])
    );
    assert_eq!(
        parsed("? a\n:\n").value().expect("文档"),
        mapping(vec![("a", Value::Null)])
    );
    assert_eq!(
        parsed("? a\n? b\n: 2\n").value().expect("文档"),
        mapping(vec![("a", Value::Null), ("b", Value::Int(2))])
    );
    assert_eq!(
        parsed("? a\nb: 2\n").value().expect("文档"),
        mapping(vec![("a", Value::Null), ("b", Value::Int(2))])
    );
}

#[test]
fn explicit_block_value() {
    assert_eq!(
        parsed("? a\n: |\n  x\n").value().expect("文档"),
        mapping(vec![("a", Value::Str("x\n".to_string()))])
    );
    assert_eq!(
        parsed("? a\n: [1, 2]\n").value().expect("文档"),
        mapping(vec![(
            "a",
            Value::Sequence(vec![Value::Int(1), Value::Int(2)])
        )])
    );
    assert_eq!(
        parsed("? a\n:\n  b: 1\n").value().expect("文档"),
        mapping(vec![("a", mapping(vec![("b", Value::Int(1))]))])
    );
}

#[test]
fn explicit_nested() {
    assert_eq!(
        parsed("outer:\n  ? a\n  : 1\n").value().expect("文档"),
        mapping(vec![("outer", mapping(vec![("a", Value::Int(1))]))])
    );
    assert_eq!(
        parsed("outer:\n  ? a\nnext: 1\n").value().expect("文档"),
        mapping(vec![
            ("outer", mapping(vec![("a", Value::Null)])),
            ("next", Value::Int(1))
        ])
    );
}

#[test]
fn explicit_comment() {
    assert_eq!(dumps(&parsed("? a  # 说明\n: 1\n")), "a: 1  # 说明\n");
    assert_eq!(dumps(&parsed("? a\n: 1  # 后置\n")), "a: 1  # 后置\n");
}

#[test]
fn explicit_merge_is_literal() {
    assert_eq!(
        parsed("? <<\n: 1\n").value().expect("文档"),
        mapping(vec![("<<", Value::Int(1))])
    );
}

#[test]
fn explicit_duplicate() {
    assert!(loads("? a\n: 1\n? a\n: 2\n").is_err());
    assert!(loads("? a\n: 1\na: 2\n").is_err());
}

#[test]
fn explicit_round_trip() {
    let document = parsed("? a\n: 1\n? b\n: [1]\n");
    let text = dumps(&document);
    assert!(!text.contains("? "), "{text:?}");
    assert_eq!(
        loads(&text).expect("往返").value().expect("文档"),
        mapping(vec![
            ("a", Value::Int(1)),
            ("b", Value::Sequence(vec![Value::Int(1)]))
        ])
    );
}

#[test]
fn explicit_errors() {
    for text in ["? \"a\\q\"\n: 1\n", "? a\n: [1\n", "\u{3f} a\n\t: 1\n"] {
        assert!(loads(text).is_err(), "{text:?} 应当报错");
    }
}

#[test]
fn date_scalar() {
    assert_eq!(
        lookup(&parsed("a: 2004-03-31\n").value().expect("文档"), "a"),
        &Value::Date(Date {
            year: 2004,
            month: 3,
            day: 31
        })
    );
    assert_eq!(
        lookup(&parsed("a: '2004-03-31'\n").value().expect("文档"), "a"),
        &Value::Str("2004-03-31".into())
    );
    assert_eq!(
        lookup(&parsed("a: !!str 2004-03-31\n").value().expect("文档"), "a"),
        &Value::Str("2004-03-31".into())
    );
    assert_eq!(
        parsed("2004-03-31: 1\n").value().expect("文档"),
        mapping(vec![("2004-03-31", Value::Int(1))])
    );
    for (text, date) in [
        (
            "a: 2004-02-29\n",
            Date {
                year: 2004,
                month: 2,
                day: 29,
            },
        ),
        (
            "a: 2000-02-29\n",
            Date {
                year: 2000,
                month: 2,
                day: 29,
            },
        ),
        (
            "a: 2003-02-01\n",
            Date {
                year: 2003,
                month: 2,
                day: 1,
            },
        ),
        (
            "a: 2004-04-30\n",
            Date {
                year: 2004,
                month: 4,
                day: 30,
            },
        ),
        (
            "a: 2004-06-15\n",
            Date {
                year: 2004,
                month: 6,
                day: 15,
            },
        ),
    ] {
        assert_eq!(
            lookup(&parsed(text).value().expect("文档"), "a"),
            &Value::Date(date),
            "{text:?}"
        );
    }
    let value = parsed("a: &d 2004-03-31\n*d: 1\n").value().expect("文档");
    assert_eq!(lookup(&value, "2004-03-31"), &Value::Int(1));
}

#[test]
fn date_invalid() {
    for text in [
        "a: 2004-02-31\n",
        "a: 2004-13-01\n",
        "a: 0000-01-01\n",
        "a: 1900-02-29\n",
        "a: 2003-02-30\n",
        "a: 2004-04-31\n",
    ] {
        assert!(loads(text).is_err(), "{text:?} 应当报错");
    }
    assert_eq!(dumps(&parsed("a: \"2004-02-31\"\n")), "a: \"2004-02-31\"\n");
}

#[test]
fn date_emit() {
    let document = parsed("a: 2004-03-31\n");
    assert_eq!(dumps(&document), "a: 2004-03-31\n");
    assert_eq!(
        dumps(&Document::from_value(mapping(vec![(
            "a",
            Value::Date(Date {
                year: 2004,
                month: 3,
                day: 31
            })
        )]))),
        "a: 2004-03-31\n"
    );
    assert_eq!(
        loads(&dumps(&document))
            .expect("往返")
            .value()
            .expect("文档"),
        document.value().expect("文档")
    );
}
