// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! YAML 读取与保注释格式化, 语义以 `mpr/yaml/yaml.py` 为准。
//!
//! 读入 YAML 文本得到 [`Document`]: 数据是普通 [`Value`], 注释与空行按「文件首、条目之间、
//! 条目行尾、文件尾」四种位置保留。写出时按统一版式重新排版, 注释落回原来的条目, 因此
//! 「读 → 写 → 再读」数据不变、重复格式化逐字节一致。
//!
//! 只覆盖配置型 YAML 的常用子集: 块映射 / 块序列 (含无缩进序列)、流式映射与序列、单双引号、
//! 字面与折叠块标量、跨行裸标量、锚点与别名、core 标签、多文档流, 以及 null / 布尔 / 整数 /
//! 浮点数。**不**实现 `%` 指令、行内 `--- content`, 命中时返回
//! [`ErrorKind::Unsupported`]; 多行引号标量按语法错误拒绝。
//! 整数按 `i64` 承载, 超出范围报错; 其余标量语义与 Python spec 一致。规则口径见同目录 `yaml.md`。

use std::collections::{HashMap, HashSet};
use std::fmt;
use std::fs;
use std::io;
use std::path::{Path, PathBuf};

/// 日历日期 —— `YYYY-MM-DD` 标量
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Date {
    /// 年 (1–9999)
    pub year: i32,
    /// 月 (1–12)
    pub month: u32,
    /// 日 (1–31)
    pub day: u32,
}

/// 标量值 —— 与 Python `Scalar.value` 对应的基础类型
#[derive(Debug, Clone, PartialEq)]
pub enum ScalarValue {
    /// YAML `null` / `~` / 空值
    Null,
    /// YAML 布尔 (`true` / `false` 与 `yes` / `no` / `on` / `off`)
    Bool(bool),
    /// 十进制 / `0b` / `0o` / `0x` 整数, 按 `i64` 承载
    Int(i64),
    /// 浮点数, 含 `.inf` / `.nan`
    Float(f64),
    /// 日历日期
    Date(Date),
    /// 字符串
    Str(String),
}

/// 普通数据值 —— 与 Python `Document.value` 对应的嵌套结构
#[derive(Debug, Clone, PartialEq)]
pub enum Value {
    /// `null`
    Null,
    /// 布尔
    Bool(bool),
    /// 整数
    Int(i64),
    /// 浮点
    Float(f64),
    /// 日历日期
    Date(Date),
    /// 字符串
    Str(String),
    /// 映射, 保持插入顺序
    Mapping(Vec<(String, Value)>),
    /// 序列
    Sequence(Vec<Value>),
}

/// 标量节点 —— 一个已解析的值加行尾注释
#[derive(Debug, Clone, PartialEq)]
pub struct Scalar {
    /// 标量值
    pub value: ScalarValue,
    /// 根节点首行的行尾注释 (含 `#`); 条目内的行尾注释由条目持有
    pub trailing: Option<String>,
}

/// 映射条目 —— 键、值与绑定的注释
#[derive(Debug, Clone, PartialEq)]
pub struct MappingEntry {
    /// 键 (一律为字符串)
    pub key: String,
    /// 值节点
    pub value: Node,
    /// 条目之前的独立注释与空行 (`""` 为空行)
    pub head: Vec<String>,
    /// 该条目首行的行尾注释 (含 `#`)
    pub trailing: Option<String>,
}

/// 映射节点 —— 按插入顺序保存的条目表
#[derive(Debug, Clone, PartialEq)]
pub struct Mapping {
    /// 条目表, 键不重复
    pub entries: Vec<MappingEntry>,
    /// 根节点首行的行尾注释
    pub trailing: Option<String>,
}

/// 序列项 —— 值与绑定的注释
#[derive(Debug, Clone, PartialEq)]
pub struct SequenceItem {
    /// 值节点
    pub value: Node,
    /// 该项之前的独立注释与空行 (`""` 为空行)
    pub head: Vec<String>,
    /// 该项首行的行尾注释
    pub trailing: Option<String>,
}

/// 序列节点 —— 有序项表
#[derive(Debug, Clone, PartialEq)]
pub struct Sequence {
    /// 项表
    pub items: Vec<SequenceItem>,
    /// 根节点首行的行尾注释
    pub trailing: Option<String>,
}

/// 节点 —— 标量、映射或序列
#[derive(Debug, Clone, PartialEq)]
pub enum Node {
    /// 标量节点
    Scalar(Scalar),
    /// 映射节点
    Mapping(Mapping),
    /// 序列节点
    Sequence(Sequence),
}

/// 一份 YAML 文档 —— 根节点加上文件首尾的注释
#[derive(Debug, Clone, PartialEq)]
pub struct Document {
    /// 根节点; 空文档为 `None`
    pub root: Option<Node>,
    /// 根节点之前的注释与空行 (`""` 为空行)
    pub head: Vec<String>,
    /// 根节点之后的注释与空行
    pub tail: Vec<String>,
}

impl Document {
    /// 取普通数据值: 映射转 `Vec<(String, Value)>`、序列转 `Vec<Value>`
    ///
    /// # Returns
    ///
    /// 与 YAML 数据对应的 `Value`; 空文档为 `None`。
    pub fn value(&self) -> Option<Value> {
        self.root.as_ref().map(node_value)
    }

    /// 由普通数据值构造文档 (注释为空)
    ///
    /// # Arguments
    ///
    /// * `value` - 映射 / 序列 / 标量
    ///
    /// # Returns
    ///
    /// 可直接交给 [`dumps`] 的文档。
    pub fn from_value(value: Value) -> Self {
        Document {
            root: Some(node_from_value(value)),
            head: Vec::new(),
            tail: Vec::new(),
        }
    }
}

fn node_value(node: &Node) -> Value {
    match node {
        Node::Scalar(scalar) => scalar_value(&scalar.value),
        Node::Mapping(mapping) => Value::Mapping(
            mapping
                .entries
                .iter()
                .map(|entry| (entry.key.clone(), node_value(&entry.value)))
                .collect(),
        ),
        Node::Sequence(sequence) => Value::Sequence(
            sequence
                .items
                .iter()
                .map(|item| node_value(&item.value))
                .collect(),
        ),
    }
}

fn scalar_value(value: &ScalarValue) -> Value {
    match value {
        ScalarValue::Null => Value::Null,
        ScalarValue::Bool(flag) => Value::Bool(*flag),
        ScalarValue::Int(number) => Value::Int(*number),
        ScalarValue::Float(number) => Value::Float(*number),
        ScalarValue::Date(date) => Value::Date(*date),
        ScalarValue::Str(text) => Value::Str(text.clone()),
    }
}

fn node_from_value(value: Value) -> Node {
    match value {
        Value::Mapping(entries) => Node::Mapping(Mapping {
            entries: entries
                .into_iter()
                .map(|(key, item)| MappingEntry {
                    key,
                    value: node_from_value(item),
                    head: Vec::new(),
                    trailing: None,
                })
                .collect(),
            trailing: None,
        }),
        Value::Sequence(items) => Node::Sequence(Sequence {
            items: items
                .into_iter()
                .map(|item| SequenceItem {
                    value: node_from_value(item),
                    head: Vec::new(),
                    trailing: None,
                })
                .collect(),
            trailing: None,
        }),
        Value::Null => Node::Scalar(Scalar {
            value: ScalarValue::Null,
            trailing: None,
        }),
        Value::Bool(flag) => Node::Scalar(Scalar {
            value: ScalarValue::Bool(flag),
            trailing: None,
        }),
        Value::Int(number) => Node::Scalar(Scalar {
            value: ScalarValue::Int(number),
            trailing: None,
        }),
        Value::Float(number) => Node::Scalar(Scalar {
            value: ScalarValue::Float(number),
            trailing: None,
        }),
        Value::Date(date) => Node::Scalar(Scalar {
            value: ScalarValue::Date(date),
            trailing: None,
        }),
        Value::Str(text) => Node::Scalar(Scalar {
            value: ScalarValue::Str(text),
            trailing: None,
        }),
    }
}

/// 错误类别 —— 与 Python `YamlError` / `YamlUnsupportedError` 对应
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ErrorKind {
    /// 语法错误
    Syntax,
    /// 写法合法但本轮未实现
    Unsupported,
}

/// YAML 解析或格式化失败 —— 带 1 起算的行号
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct YamlError {
    kind: ErrorKind,
    message: String,
    line: Option<u32>,
}

impl YamlError {
    fn syntax(line: usize, message: impl Into<String>) -> Self {
        YamlError {
            kind: ErrorKind::Syntax,
            message: message.into(),
            line: Some(line as u32),
        }
    }

    fn unsupported(line: usize, message: impl Into<String>) -> Self {
        YamlError {
            kind: ErrorKind::Unsupported,
            message: message.into(),
            line: Some(line as u32),
        }
    }

    fn rebase(mut self, offset: usize) -> Self {
        self.line = self.line.map(|line| line.saturating_add(offset as u32));
        self
    }

    /// 错误类别
    ///
    /// # Returns
    ///
    /// 语法错误或未实现。
    pub fn kind(&self) -> ErrorKind {
        self.kind
    }

    /// 1 起算的行号; 无法定位时为 `None`
    ///
    /// # Returns
    ///
    /// 行号。
    pub fn line(&self) -> Option<u32> {
        self.line
    }

    /// 失败原因
    ///
    /// # Returns
    ///
    /// 不含行号的消息。
    pub fn message(&self) -> &str {
        &self.message
    }
}

impl fmt::Display for YamlError {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self.line {
            Some(line) => write!(formatter, "第 {line} 行: {}", self.message),
            None => formatter.write_str(&self.message),
        }
    }
}

impl std::error::Error for YamlError {}

/// 读取文件失败 —— 区分 IO 错误与解析错误
#[derive(Debug)]
pub enum LoadError {
    /// 文件不存在或不可读
    Io {
        /// 文件路径
        path: PathBuf,
        /// 底层 IO 错误
        source: io::Error,
    },
    /// 文件内容的 YAML 错误
    Yaml {
        /// 文件路径
        path: PathBuf,
        /// 解析错误
        source: YamlError,
    },
}

impl fmt::Display for LoadError {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            LoadError::Io { path, source } => write!(formatter, "{}: {source}", path.display()),
            LoadError::Yaml { path, source } => write!(formatter, "{}: {source}", path.display()),
        }
    }
}

impl std::error::Error for LoadError {
    fn source(&self) -> Option<&(dyn std::error::Error + 'static)> {
        match self {
            LoadError::Io { source, .. } => Some(source),
            LoadError::Yaml { source, .. } => Some(source),
        }
    }
}

#[derive(Debug, Clone)]
struct Segment {
    lines: Vec<String>,
    base: usize,
    marker: Option<usize>,
}

fn normalize(text: &str) -> Vec<String> {
    let text = text.strip_prefix('\u{feff}').unwrap_or(text);
    let normalized = text.replace("\r\n", "\n").replace('\r', "\n");
    let mut lines: Vec<String> = normalized.split('\n').map(str::to_string).collect();
    if lines.last().is_some_and(|line| line.is_empty()) {
        lines.pop();
    }
    lines
}

fn marker(line: &str) -> Option<(&'static str, &str)> {
    let bytes = line.as_bytes();
    if line.starts_with("---") && (bytes.len() == 3 || matches!(bytes[3], b' ' | b'\t')) {
        return Some(("start", line[3..].trim()));
    }
    if line.starts_with("...") && (bytes.len() == 3 || matches!(bytes[3], b' ' | b'\t')) {
        return Some(("end", line[3..].trim()));
    }
    None
}

fn split_stream(lines: &[String]) -> Result<Vec<Segment>, YamlError> {
    let mut segments = Vec::new();
    let mut buffer: Vec<String> = Vec::new();
    let mut buffer_start = 0usize;
    let mut doc_open = false;
    let mut ended = false;
    let mut index = 0usize;
    while index < lines.len() {
        let line = &lines[index];
        if let Some((kind, rest)) = marker(line) {
            if !rest.is_empty() && !rest.starts_with('#') {
                return Err(YamlError::unsupported(index + 1, "文档标记后请换行"));
            }
            if kind == "start" {
                if doc_open {
                    segments.push(Segment {
                        lines: std::mem::take(&mut buffer),
                        base: buffer_start,
                        marker: Some(index + 1),
                    });
                    buffer_start = index + 1;
                } else if buffer.is_empty() {
                    buffer_start = index + 1;
                }
                doc_open = true;
                ended = false;
                if !rest.is_empty() {
                    buffer.push(rest.to_string());
                }
            } else {
                if !rest.is_empty() {
                    buffer.push(rest.to_string());
                }
                if doc_open || !buffer.is_empty() {
                    segments.push(Segment {
                        lines: std::mem::take(&mut buffer),
                        base: buffer_start,
                        marker: Some(index + 1),
                    });
                } else {
                    segments.push(Segment {
                        lines: Vec::new(),
                        base: index + 1,
                        marker: Some(index + 1),
                    });
                }
                buffer_start = index + 1;
                doc_open = false;
                ended = true;
            }
            index += 1;
            continue;
        }
        if line.starts_with('%') {
            return Err(YamlError::unsupported(index + 1, "指令未实现"));
        }
        if ended && !(is_blank(line) || is_comment(line)) {
            return Err(YamlError::syntax(index + 1, "文档结束标记之后出现内容"));
        }
        buffer.push(line.clone());
        if !(is_blank(line) || is_comment(line)) {
            doc_open = true;
        }
        index += 1;
    }
    if doc_open || !buffer.is_empty() || segments.is_empty() {
        segments.push(Segment {
            lines: buffer,
            base: buffer_start,
            marker: None,
        });
    }
    Ok(segments)
}

/// 解析 YAML 文本, 保留注释与空行位置
///
/// # Arguments
///
/// * `text` - YAML 全文; 接受 LF / CRLF / CR 行尾与 UTF-8 BOM
///
/// # Returns
///
/// 文档对象, 数据见 [`Document::value`], 版式见 [`dumps`]。
///
/// # Errors
///
/// 语法错误返回 `ErrorKind::Syntax`; 命中未实现的写法返回 `ErrorKind::Unsupported`。
pub fn loads_all(text: &str) -> Result<Vec<Document>, YamlError> {
    let segments = split_stream(&normalize(text))?;
    let mut documents = Vec::with_capacity(segments.len());
    for segment in segments {
        let mut parser = Parser::from_lines(segment.lines);
        match parser.parse() {
            Ok(document) => documents.push(document),
            Err(error) => return Err(error.rebase(segment.base)),
        }
    }
    Ok(documents)
}

/// 解析单份 YAML 文档; 输入含多份文档时报错
///
/// # Arguments
///
/// * `text` - YAML 全文; 接受 LF / CRLF / CR 行尾与 UTF-8 BOM
///
/// # Returns
///
/// 文档对象。
///
/// # Errors
///
/// 语法错误、多文档或命中未实现的写法。
pub fn loads(text: &str) -> Result<Document, YamlError> {
    let segments = split_stream(&normalize(text))?;
    let marker = segments
        .get(1)
        .and_then(|segment| segment.marker)
        .unwrap_or(1);
    let mut documents = Vec::with_capacity(segments.len());
    for segment in segments {
        let mut parser = Parser::from_lines(segment.lines);
        documents.push(parser.parse().map_err(|error| error.rebase(segment.base))?);
    }
    if documents.len() != 1 {
        return Err(YamlError::syntax(marker, "存在多份文档, 请用 loads_all"));
    }
    Ok(documents.remove(0))
}

/// 读取 YAML 文件, 按 UTF-8 解码后解析
///
/// # Arguments
///
/// * `path` - 文件路径
///
/// # Returns
///
/// 文档对象。
///
/// # Errors
///
/// 文件不可读返回 [`LoadError::Io`]; 语法错误返回 [`LoadError::Yaml`]。
pub fn load(path: &Path) -> Result<Document, LoadError> {
    let text = fs::read_to_string(path).map_err(|source| LoadError::Io {
        path: path.to_path_buf(),
        source,
    })?;
    loads(&text).map_err(|source| LoadError::Yaml {
        path: path.to_path_buf(),
        source,
    })
}

/// 读取多份 YAML 文档
///
/// # Arguments
///
/// * `path` - 文件路径
///
/// # Returns
///
/// 文档表。
///
/// # Errors
///
/// 文件不可读返回 [`LoadError::Io`]; 语法错误返回 [`LoadError::Yaml`]。
pub fn load_all(path: &Path) -> Result<Vec<Document>, LoadError> {
    let text = fs::read_to_string(path).map_err(|source| LoadError::Io {
        path: path.to_path_buf(),
        source,
    })?;
    loads_all(&text).map_err(|source| LoadError::Yaml {
        path: path.to_path_buf(),
        source,
    })
}

/// 格式化输出, 注释按原结构落回条目
///
/// # Arguments
///
/// * `document` - 文档
///
/// # Returns
///
/// UTF-8 文本, LF 行尾, 非空时末尾恰好一个换行。
pub fn dumps(document: &Document) -> String {
    let mut lines: Vec<String> = document.head.clone();
    if let Some(root) = &document.root {
        emit_root(root, &mut lines);
    }
    lines.extend(document.tail.iter().cloned());
    while lines.last().is_some_and(|line| line.is_empty()) {
        lines.pop();
    }
    if lines.is_empty() {
        String::new()
    } else {
        lines.join("\n") + "\n"
    }
}

/// 格式化多份文档: 每份文档前写 `---`
///
/// # Arguments
///
/// * `documents` - 文档表
///
/// # Returns
///
/// UTF-8 文本; 空表返回空串。
pub fn dumps_all(documents: &[Document]) -> String {
    documents
        .iter()
        .map(|document| format!("---\n{}", dumps(document)))
        .collect()
}

/// 写出 YAML 文件: UTF-8、LF、末尾一个换行
///
/// # Arguments
///
/// * `document` - 文档
/// * `path` - 目标路径; 父目录必须已存在
///
/// # Errors
///
/// 目录不存在或不可写时返回 IO 错误。
pub fn dump(document: &Document, path: &Path) -> io::Result<()> {
    fs::write(path, dumps(document))
}

const INLINE_START: &str = "-?:,[]{}#&*!|>'\"%@`";
const NULLS: [&str; 5] = ["", "~", "null", "Null", "NULL"];
const TRUES: [&str; 9] = [
    "true", "True", "TRUE", "yes", "Yes", "YES", "on", "On", "ON",
];
const FALSES: [&str; 9] = [
    "false", "False", "FALSE", "no", "No", "NO", "off", "Off", "OFF",
];
const SPECIAL_FLOATS: [&str; 12] = [
    ".inf", ".Inf", ".INF", "+.inf", "+.Inf", "+.INF", "-.inf", "-.Inf", "-.INF", ".nan", ".NaN",
    ".NAN",
];

enum IntParse {
    NotInt,
    Int(i64),
    Overflow,
}

fn strip_underscores(text: &str) -> Option<String> {
    if text.starts_with('_') || text.ends_with('_') || text.contains("__") {
        return None;
    }
    Some(text.replace('_', ""))
}

fn parse_int(text: &str) -> IntParse {
    let cleaned = match strip_underscores(text) {
        Some(value) => value,
        None => return IntParse::NotInt,
    };
    let (sign, body) = if let Some(rest) = cleaned.strip_prefix('-') {
        (-1i128, rest)
    } else if let Some(rest) = cleaned.strip_prefix('+') {
        (1i128, rest)
    } else {
        (1i128, cleaned.as_str())
    };
    let (radix, digits) =
        if let Some(rest) = body.strip_prefix("0b").or_else(|| body.strip_prefix("0B")) {
            (2u32, rest)
        } else if let Some(rest) = body.strip_prefix("0o").or_else(|| body.strip_prefix("0O")) {
            (8u32, rest)
        } else if let Some(rest) = body.strip_prefix("0x").or_else(|| body.strip_prefix("0X")) {
            (16u32, rest)
        } else {
            (10u32, body)
        };
    if digits.is_empty() || !digits.chars().all(|char| char.is_digit(radix)) {
        return IntParse::NotInt;
    }
    if radix == 10 && digits.len() > 1 && digits.starts_with('0') {
        return IntParse::NotInt;
    }
    let magnitude = match i128::from_str_radix(digits, radix) {
        Ok(value) => value,
        Err(_) => return IntParse::Overflow,
    };
    let number = sign * magnitude;
    if number < i64::MIN as i128 || number > i64::MAX as i128 {
        IntParse::Overflow
    } else {
        IntParse::Int(number as i64)
    }
}

fn float_syntax(text: &str) -> bool {
    let bytes = text.as_bytes();
    let mut index = 0;
    if bytes.first() == Some(&b'+') || bytes.first() == Some(&b'-') {
        index = 1;
    }
    let integer_start = index;
    while index < bytes.len() && bytes[index].is_ascii_digit() {
        index += 1;
    }
    let integer_digits = index - integer_start;
    let mut fraction_digits = 0;
    let mut has_dot = false;
    if index < bytes.len() && bytes[index] == b'.' {
        has_dot = true;
        index += 1;
        let start = index;
        while index < bytes.len() && bytes[index].is_ascii_digit() {
            index += 1;
        }
        fraction_digits = index - start;
    }
    let mut has_exponent = false;
    if index < bytes.len() && (bytes[index] == b'e' || bytes[index] == b'E') {
        has_exponent = true;
        index += 1;
        if index < bytes.len() && (bytes[index] == b'+' || bytes[index] == b'-') {
            index += 1;
        }
        let start = index;
        while index < bytes.len() && bytes[index].is_ascii_digit() {
            index += 1;
        }
        if index == start {
            return false;
        }
    }
    index == bytes.len()
        && (has_dot || has_exponent)
        && (integer_digits > 0 || fraction_digits > 0)
        && (integer_digits == 0 || bytes[integer_start].is_ascii_digit())
}

fn parse_float(text: &str) -> Option<f64> {
    let cleaned = strip_underscores(text)?;
    if !float_syntax(&cleaned) {
        return None;
    }
    cleaned.parse::<f64>().ok()
}

fn resolve_plain(text: &str, line: usize) -> Result<ScalarValue, YamlError> {
    if NULLS.contains(&text) {
        return Ok(ScalarValue::Null);
    }
    if TRUES.contains(&text) {
        return Ok(ScalarValue::Bool(true));
    }
    if FALSES.contains(&text) {
        return Ok(ScalarValue::Bool(false));
    }
    if SPECIAL_FLOATS.contains(&text) {
        let lowered = text.to_ascii_lowercase();
        let value = if lowered.ends_with("nan") {
            f64::NAN
        } else if lowered.starts_with('-') {
            f64::NEG_INFINITY
        } else {
            f64::INFINITY
        };
        return Ok(ScalarValue::Float(value));
    }
    match parse_int(text) {
        IntParse::Int(number) => Ok(ScalarValue::Int(number)),
        IntParse::Overflow => Err(YamlError::syntax(line, "整数超出 i64 范围")),
        IntParse::NotInt => match parse_float(text) {
            Some(number) => Ok(ScalarValue::Float(number)),
            None => {
                if date_syntax(text) {
                    return parse_date(text, line);
                }
                Ok(ScalarValue::Str(text.to_string()))
            }
        },
    }
}

fn date_syntax(text: &str) -> bool {
    let bytes = text.as_bytes();
    bytes.len() == 10
        && bytes[4] == b'-'
        && bytes[7] == b'-'
        && bytes
            .iter()
            .enumerate()
            .all(|(index, byte)| index == 4 || index == 7 || byte.is_ascii_digit())
}

fn parse_date(text: &str, line: usize) -> Result<ScalarValue, YamlError> {
    let year = text[0..4].parse::<i32>().unwrap_or(0);
    let month = text[5..7].parse::<u32>().unwrap_or(0);
    let day = text[8..10].parse::<u32>().unwrap_or(0);
    if valid_date(year, month, day) {
        Ok(ScalarValue::Date(Date { year, month, day }))
    } else {
        Err(YamlError::syntax(line, format!("日期 {text} 不合法")))
    }
}

fn valid_date(year: i32, month: u32, day: u32) -> bool {
    if !(1..=9999).contains(&year) || !(1..=12).contains(&month) || day == 0 {
        return false;
    }
    let leap = (year % 4 == 0 && year % 100 != 0) || year % 400 == 0;
    let last = match month {
        2 if leap => 29,
        2 => 28,
        4 | 6 | 9 | 11 => 30,
        _ => 31,
    };
    day <= last
}

fn format_date(date: Date) -> String {
    format!("{:04}-{:02}-{:02}", date.year, date.month, date.day)
}

fn split_comment(text: &str) -> (&str, Option<&str>) {
    let bytes = text.as_bytes();
    let mut quote = 0u8;
    let mut index = 0;
    while index < bytes.len() {
        let char = bytes[index];
        if quote == b'\'' {
            if char == b'\'' {
                if bytes.get(index + 1) == Some(&b'\'') {
                    index += 2;
                    continue;
                }
                quote = 0;
            }
        } else if quote == b'"' {
            if char == b'\\' {
                index += 2;
                continue;
            }
            if char == b'"' {
                quote = 0;
            }
        } else if char == b'\'' || char == b'"' {
            quote = char;
        } else if char == b'#'
            && (index == 0 || bytes[index - 1] == b' ' || bytes[index - 1] == b'\t')
        {
            return (text[..index].trim_end(), Some(text[index..].trim_end()));
        }
        index += 1;
    }
    (text.trim_end(), None)
}

fn split_key(text: &str) -> Option<(&str, &str)> {
    let bytes = text.as_bytes();
    let mut quote = 0u8;
    let mut depth = 0i32;
    let mut index = 0;
    while index < bytes.len() {
        let char = bytes[index];
        if quote == b'\'' {
            if char == b'\'' {
                if bytes.get(index + 1) == Some(&b'\'') {
                    index += 2;
                    continue;
                }
                quote = 0;
            }
        } else if quote == b'"' {
            if char == b'\\' {
                index += 2;
                continue;
            }
            if char == b'"' {
                quote = 0;
            }
        } else if char == b'\'' || char == b'"' {
            quote = char;
        } else if char == b'[' || char == b'{' {
            depth += 1;
        } else if char == b']' || char == b'}' {
            depth -= 1;
        } else if char == b':'
            && depth == 0
            && (index + 1 == bytes.len() || bytes[index + 1] == b' ' || bytes[index + 1] == b'\t')
        {
            return Some((text[..index].trim_end(), text[index + 1..].trim()));
        }
        index += 1;
    }
    None
}

fn is_explicit_key(text: &str) -> bool {
    text == "?" || text.starts_with("? ")
}

fn is_value_indicator(text: &str) -> bool {
    text == ":" || text.starts_with(": ")
}

fn is_sequence_line(text: &str) -> bool {
    text == "-" || text.starts_with("- ")
}

fn leading_spaces(text: &str, line: usize) -> Result<usize, YamlError> {
    let bytes = text.as_bytes();
    let mut count = 0;
    while count < bytes.len() && bytes[count] == b' ' {
        count += 1;
    }
    if count < bytes.len() && bytes[count] == b'\t' {
        return Err(YamlError::syntax(line, "缩进不能用 Tab"));
    }
    Ok(count)
}

fn is_blank(text: &str) -> bool {
    text.trim().is_empty()
}

fn is_comment(text: &str) -> bool {
    text.trim_start_matches(' ').starts_with('#')
}

fn flow_balanced(text: &str) -> bool {
    let bytes = text.as_bytes();
    let mut depth = 0i32;
    let mut quote = 0u8;
    let mut index = 0;
    while index < bytes.len() {
        let char = bytes[index];
        if quote == b'\'' {
            if char == b'\'' {
                if bytes.get(index + 1) == Some(&b'\'') {
                    index += 1;
                } else {
                    quote = 0;
                }
            }
        } else if quote == b'"' {
            if char == b'\\' {
                index += 1;
            } else if char == b'"' {
                quote = 0;
            }
        } else if char == b'\'' || char == b'"' {
            quote = char;
        } else if char == b'[' || char == b'{' {
            depth += 1;
        } else if char == b']' || char == b'}' {
            depth -= 1;
            if depth < 0 {
                return true;
            }
        }
        index += 1;
    }
    depth == 0 && quote == 0
}

fn unquote_single(text: &str, line: usize) -> Result<String, YamlError> {
    if text.len() < 2 || !text.ends_with('\'') {
        return Err(YamlError::syntax(line, "单引号未闭合"));
    }
    Ok(text[1..text.len() - 1].replace("''", "'"))
}

fn unquote_double(text: &str, line: usize) -> Result<String, YamlError> {
    if text.len() < 2 || !text.ends_with('"') {
        return Err(YamlError::syntax(line, "双引号未闭合"));
    }
    let body = &text[1..text.len() - 1];
    let bytes = body.as_bytes();
    let mut out = String::new();
    let mut index = 0;
    while index < bytes.len() {
        let char = bytes[index];
        if char != b'\\' {
            let start = index;
            while index < bytes.len() && bytes[index] != b'\\' {
                index += 1;
            }
            out.push_str(&body[start..index]);
            continue;
        }
        index += 1;
        if index >= bytes.len() {
            return Err(YamlError::syntax(line, "双引号转义不完整"));
        }
        let marker = bytes[index] as char;
        match marker {
            '0' => out.push('\0'),
            'a' => out.push('\x07'),
            'b' => out.push('\x08'),
            't' => out.push('\t'),
            'n' => out.push('\n'),
            'v' => out.push('\x0b'),
            'f' => out.push('\x0c'),
            'r' => out.push('\r'),
            'e' => out.push('\x1b'),
            '"' => out.push('"'),
            '\\' => out.push('\\'),
            '/' => out.push('/'),
            ' ' => out.push(' '),
            'N' => out.push('\u{85}'),
            '_' => out.push('\u{a0}'),
            'L' => out.push('\u{2028}'),
            'P' => out.push('\u{2029}'),
            'x' | 'u' | 'U' => {
                let width = match marker {
                    'x' => 2,
                    'u' => 4,
                    _ => 8,
                };
                let start = index + 1;
                let end = start + width;
                if end > bytes.len() {
                    return Err(YamlError::syntax(
                        line,
                        format!("双引号转义 \\{marker} 缺十六进制位"),
                    ));
                }
                let digits = &body[start..end];
                if !digits.chars().all(|char| char.is_ascii_hexdigit()) {
                    return Err(YamlError::syntax(
                        line,
                        format!("双引号转义 \\{marker} 缺十六进制位"),
                    ));
                }
                let code = u32::from_str_radix(digits, 16).unwrap_or(0);
                match char::from_u32(code) {
                    Some(value) => out.push(value),
                    None => {
                        return Err(YamlError::syntax(
                            line,
                            format!("双引号转义 \\{marker} 码点非法"),
                        ));
                    }
                }
                index = end;
                continue;
            }
            other => {
                return Err(YamlError::syntax(
                    line,
                    format!("双引号转义 \\{other} 不认识"),
                ));
            }
        }
        index += 1;
    }
    Ok(out)
}

const CORE_TAGS: [&str; 7] = [
    "!!str", "!!int", "!!float", "!!bool", "!!null", "!!map", "!!seq",
];

fn coerce_text(tag: &str, text: &str, line: usize) -> Result<ScalarValue, YamlError> {
    match tag {
        "!!str" => Ok(ScalarValue::Str(text.to_string())),
        "!!null" => {
            if NULLS.contains(&text) {
                Ok(ScalarValue::Null)
            } else {
                Err(YamlError::syntax(
                    line,
                    format!("标签 {tag} 与标量 `{text}` 不匹配"),
                ))
            }
        }
        "!!bool" => {
            if TRUES.contains(&text) {
                Ok(ScalarValue::Bool(true))
            } else if FALSES.contains(&text) {
                Ok(ScalarValue::Bool(false))
            } else {
                Err(YamlError::syntax(
                    line,
                    format!("标签 {tag} 与标量 `{text}` 不匹配"),
                ))
            }
        }
        "!!int" => match parse_int(text) {
            IntParse::Int(value) => Ok(ScalarValue::Int(value)),
            _ => Err(YamlError::syntax(
                line,
                format!("标签 {tag} 与标量 `{text}` 不匹配"),
            )),
        },
        "!!float" => {
            if SPECIAL_FLOATS.contains(&text) {
                let lowered = text.to_ascii_lowercase();
                return Ok(ScalarValue::Float(if lowered.starts_with('-') {
                    f64::NEG_INFINITY
                } else if lowered.ends_with("nan") {
                    f64::NAN
                } else {
                    f64::INFINITY
                }));
            }
            if let Some(value) = parse_float(text) {
                return Ok(ScalarValue::Float(value));
            }
            if let IntParse::Int(value) = parse_int(text) {
                return Ok(ScalarValue::Float(value as f64));
            }
            Err(YamlError::syntax(
                line,
                format!("标签 {tag} 与标量 `{text}` 不匹配"),
            ))
        }
        _ => Err(YamlError::syntax(line, format!("标签 {tag} 不能用于标量"))),
    }
}

fn read_properties(
    text: &str,
    line: usize,
) -> Result<(Option<String>, Option<String>, &str), YamlError> {
    let mut anchor: Option<String> = None;
    let mut tag: Option<String> = None;
    let mut rest = text.trim_start();
    while rest.starts_with('&') || rest.starts_with('!') {
        if rest.starts_with('&') {
            let end = rest
                .find(|character: char| character.is_whitespace() || "[]{}:,".contains(character))
                .unwrap_or(rest.len());
            if end == 1 {
                return Err(YamlError::syntax(line, "锚点名不能为空"));
            }
            if anchor.is_some() {
                return Err(YamlError::syntax(line, "重复的锚点"));
            }
            anchor = Some(rest[1..end].to_string());
            rest = rest[end..].trim_start();
        } else {
            let end = rest
                .find(|character: char| character.is_whitespace() || "[]{}, ".contains(character))
                .unwrap_or(rest.len());
            let token = &rest[..end];
            if token == "!" {
                return Err(YamlError::syntax(line, "标签不能为空"));
            }
            if tag.is_some() {
                return Err(YamlError::syntax(line, "重复的标签"));
            }
            if !CORE_TAGS.contains(&token) {
                return Err(YamlError::unsupported(line, format!("标签 {token} 未实现")));
            }
            tag = Some(token.to_string());
            rest = rest[end..].trim_start();
        }
    }
    Ok((anchor, tag, rest))
}

fn scalar_from_text(text: &str, line: usize, tag: Option<&str>) -> Result<ScalarValue, YamlError> {
    let text = text.trim();
    let (raw, quoted) = if text.starts_with('\'') {
        (unquote_single(text, line)?, true)
    } else if text.starts_with('"') {
        (unquote_double(text, line)?, true)
    } else {
        (text.to_string(), false)
    };
    if let Some(tag) = tag {
        return coerce_text(tag, &raw, line);
    }
    if quoted {
        Ok(ScalarValue::Str(raw))
    } else {
        resolve_plain(&raw, line)
    }
}

struct Parser {
    lines: Vec<String>,
    pos: usize,
    anchors: HashMap<String, Node>,
}

impl Parser {
    fn from_lines(lines: Vec<String>) -> Self {
        Parser {
            lines,
            pos: 0,
            anchors: HashMap::new(),
        }
    }

    fn parse(&mut self) -> Result<Document, YamlError> {
        let first = match self.peek_content() {
            Some(index) => index,
            None => {
                return Ok(Document {
                    root: None,
                    head: self.take_pending(self.lines.len()),
                    tail: Vec::new(),
                });
            }
        };
        let line = self.lines[first].clone();
        let indent = leading_spaces(&line, first + 1)?;
        let head = self.take_pending(first);
        let root = self.parse_node(indent, first)?;
        let mut tail = Vec::new();
        while self.pos < self.lines.len() {
            let current = self.lines[self.pos].clone();
            if is_blank(&current) {
                tail.push(String::new());
            } else if is_comment(&current) {
                tail.push(current.trim_start_matches(' ').trim_end().to_string());
            } else {
                return Err(YamlError::syntax(self.pos + 1, "文档内容之后还有多余的行"));
            }
            self.pos += 1;
        }
        Ok(Document {
            root: Some(root),
            head,
            tail,
        })
    }

    fn peek_content(&self) -> Option<usize> {
        let mut index = self.pos;
        while index < self.lines.len() {
            let line = &self.lines[index];
            if !is_blank(line) && !is_comment(line) {
                return Some(index);
            }
            index += 1;
        }
        None
    }

    fn take_pending(&mut self, index: usize) -> Vec<String> {
        let mut pending = Vec::new();
        while self.pos < index {
            let line = &self.lines[self.pos];
            pending.push(if is_blank(line) {
                String::new()
            } else {
                line.trim_start_matches(' ').trim_end().to_string()
            });
            self.pos += 1;
        }
        pending
    }

    fn resolve_alias(&self, text: &str, line: usize) -> Result<Node, YamlError> {
        let trimmed = text.trim();
        if !trimmed.starts_with('*')
            || trimmed.len() < 2
            || trimmed[1..]
                .chars()
                .any(|character| character.is_whitespace() || "[]{},:".contains(character))
        {
            return Err(YamlError::syntax(line, "别名之后还有内容"));
        }
        let name = &trimmed[1..];
        self.anchors
            .get(name)
            .cloned()
            .ok_or_else(|| YamlError::syntax(line, format!("未知别名: {name}")))
    }

    fn finish(
        &mut self,
        node: Node,
        anchor: Option<String>,
        tag: Option<String>,
        line: usize,
    ) -> Result<Node, YamlError> {
        if let Some(tag) = &tag {
            match &node {
                Node::Mapping(_) if tag != "!!map" => {
                    return Err(YamlError::syntax(
                        line,
                        format!("标签 {tag} 与节点形状不符"),
                    ));
                }
                Node::Sequence(_) if tag != "!!seq" => {
                    return Err(YamlError::syntax(
                        line,
                        format!("标签 {tag} 与节点形状不符"),
                    ));
                }
                Node::Scalar(_) if tag == "!!map" || tag == "!!seq" => {
                    return Err(YamlError::syntax(line, format!("标签 {tag} 不能用于标量")));
                }
                _ => {}
            }
        }
        if let Some(anchor) = anchor {
            self.anchors.insert(anchor, node.clone());
        }
        Ok(node)
    }

    fn finish_node(&mut self, node: Node, anchor: Option<String>) -> Node {
        if let Some(anchor) = anchor {
            self.anchors.insert(anchor, node.clone());
        }
        node
    }

    fn parse_node(&mut self, indent: usize, index: usize) -> Result<Node, YamlError> {
        let text = self.lines[index].trim().to_string();
        let (content, trailing) = split_comment(&text);
        let content = content.to_string();
        let trailing = trailing.map(str::to_string);
        if content.starts_with('%') {
            return Err(YamlError::unsupported(index + 1, "指令未实现"));
        }
        if is_explicit_key(&content) {
            return Ok(Node::Mapping(self.parse_mapping(indent, None)?));
        }
        if is_sequence_line(&content) {
            return Ok(Node::Sequence(self.parse_sequence(indent, None)?));
        }
        if content.starts_with('[') || content.starts_with('{') {
            let mut node = self.parse_flow_at(&content, index)?;
            if let Node::Mapping(mapping) = &mut node {
                mapping.trailing = trailing.clone();
            }
            if let Node::Sequence(sequence) = &mut node {
                sequence.trailing = trailing;
            }
            return Ok(node);
        }
        if content.starts_with('|') || content.starts_with('>') {
            return Ok(Node::Scalar(
                self.parse_block_scalar(&content, indent, index, None)?,
            ));
        }
        if split_key(&content).is_some() {
            return Ok(Node::Mapping(self.parse_mapping(indent, None)?));
        }
        let (anchor, tag, rest) = read_properties(&content, index + 1)?;
        let line = index + 1;
        if rest.is_empty() {
            self.pos = index + 1;
            let node = if let Some(following) = self.peek_content() {
                let text = self.lines[following].clone();
                let column = leading_spaces(&text, following + 1)?;
                if column > indent {
                    self.parse_node(column, following)?
                } else {
                    Node::Scalar(Scalar {
                        value: ScalarValue::Null,
                        trailing: None,
                    })
                }
            } else {
                Node::Scalar(Scalar {
                    value: ScalarValue::Null,
                    trailing: None,
                })
            };
            let mut node = self.finish(node, anchor, tag, line)?;
            if let Some(trailing) = trailing {
                match &mut node {
                    Node::Scalar(scalar) => scalar.trailing = Some(trailing),
                    Node::Mapping(mapping) => mapping.trailing = Some(trailing),
                    Node::Sequence(sequence) => sequence.trailing = Some(trailing),
                }
            }
            return Ok(node);
        }
        if rest.starts_with('*') {
            if tag.is_some() {
                return Err(YamlError::syntax(line, "别名不能带标签"));
            }
            self.pos = index + 1;
            let node = self.resolve_alias(rest, line)?;
            return self.finish(node, anchor, tag, line);
        }
        if rest.starts_with('[') || rest.starts_with('{') {
            let mut node = self.parse_flow_at(rest, index)?;
            if let Node::Mapping(mapping) = &mut node {
                mapping.trailing = trailing.clone();
            }
            if let Node::Sequence(sequence) = &mut node {
                sequence.trailing = trailing;
            }
            return self.finish(node, anchor, tag, line);
        }
        if rest.starts_with('|') || rest.starts_with('>') {
            let scalar = self.parse_block_scalar(rest, indent, index, tag.as_deref())?;
            return self.finish(Node::Scalar(scalar), anchor, tag, line);
        }
        if is_sequence_line(rest) || split_key(rest).is_some() {
            return Err(YamlError::unsupported(line, "锚点 / 标签后的块集合请换行"));
        }
        let value = self.parse_plain(rest, indent, index, tag.as_deref())?;
        let node = Node::Scalar(Scalar { value, trailing });
        self.finish(node, anchor, tag, line)
    }

    fn reject_continuation(&self, indent: usize, line: usize) -> Result<(), YamlError> {
        if let Some(index) = self.peek_content() {
            let text = &self.lines[index];
            if leading_spaces(text, index + 1)? > indent {
                return Err(YamlError::syntax(line, "值之后出现更深缩进的行"));
            }
        }
        Ok(())
    }

    fn parse_mapping(
        &mut self,
        indent: usize,
        first: Option<(String, String, usize, Option<String>)>,
    ) -> Result<Mapping, YamlError> {
        let mut mapping = Mapping {
            entries: Vec::new(),
            trailing: None,
        };
        let mut explicit: HashSet<String> = HashSet::new();
        let mut merged: HashMap<String, usize> = HashMap::new();
        if let Some((raw_key, rest, first_index, first_trailing)) = first {
            self.add_entry(
                &mut mapping,
                &raw_key,
                &rest,
                indent,
                first_index,
                first_trailing,
                Vec::new(),
                &mut explicit,
                &mut merged,
            )?;
        }
        while let Some(index) = self.peek_content() {
            let line = self.lines[index].clone();
            let column = leading_spaces(&line, index + 1)?;
            if column < indent {
                break;
            }
            if column > indent {
                return Err(YamlError::syntax(index + 1, "缩进不一致"));
            }
            let text = line.trim().to_string();
            if is_sequence_line(&text) {
                return Err(YamlError::syntax(index + 1, "此处应为映射键, 却读到序列项"));
            }
            let (content, inline_comment) = split_comment(&text);
            if is_explicit_key(content) {
                let head = self.take_pending(index);
                self.add_explicit(
                    &mut mapping,
                    content,
                    indent,
                    index,
                    inline_comment.map(str::to_string),
                    head,
                    &mut explicit,
                    &mut merged,
                )?;
                continue;
            }
            let Some((raw_key, rest)) = split_key(content) else {
                return Err(YamlError::syntax(index + 1, "此处应为映射键"));
            };
            let head = self.take_pending(index);
            self.add_entry(
                &mut mapping,
                raw_key,
                rest,
                indent,
                index,
                inline_comment.map(str::to_string),
                head,
                &mut explicit,
                &mut merged,
            )?;
        }
        Ok(mapping)
    }

    #[allow(clippy::too_many_arguments)]
    fn add_explicit(
        &mut self,
        mapping: &mut Mapping,
        content: &str,
        indent: usize,
        index: usize,
        trailing: Option<String>,
        head: Vec<String>,
        explicit: &mut HashSet<String>,
        merged: &mut HashMap<String, usize>,
    ) -> Result<(), YamlError> {
        let rest = content[1..].trim();
        if rest.is_empty() || rest.starts_with('[') || rest.starts_with('{') {
            return Err(YamlError::unsupported(index + 1, "非标量键未实现"));
        }
        if split_key(rest).is_some() {
            return Err(YamlError::unsupported(index + 1, "复杂键的值请另起一行"));
        }
        let key = self.parse_key(rest, index + 1)?;
        self.pos = index + 1;
        let (value, comment) = self.parse_explicit_value(indent)?;
        let entry = MappingEntry {
            key,
            value,
            head,
            trailing: trailing.or(comment),
        };
        place_entry(mapping, entry, explicit, merged, index + 1)
    }

    fn parse_explicit_value(&mut self, indent: usize) -> Result<(Node, Option<String>), YamlError> {
        let Some(next_index) = self.peek_content() else {
            return Ok((
                Node::Scalar(Scalar {
                    value: ScalarValue::Null,
                    trailing: None,
                }),
                None,
            ));
        };
        let next_line = self.lines[next_index].clone();
        if leading_spaces(&next_line, next_index + 1)? != indent {
            return Ok((
                Node::Scalar(Scalar {
                    value: ScalarValue::Null,
                    trailing: None,
                }),
                None,
            ));
        }
        let (content, inline_comment) = split_comment(next_line.trim());
        if !is_value_indicator(content) {
            return Ok((
                Node::Scalar(Scalar {
                    value: ScalarValue::Null,
                    trailing: None,
                }),
                None,
            ));
        }
        self.pos = next_index + 1;
        let value = self.parse_value(content[1..].trim(), indent, next_index)?;
        Ok((value, inline_comment.map(str::to_string)))
    }

    #[allow(clippy::too_many_arguments)]
    fn add_entry(
        &mut self,
        mapping: &mut Mapping,
        raw_key: &str,
        rest: &str,
        indent: usize,
        index: usize,
        trailing: Option<String>,
        head: Vec<String>,
        explicit: &mut HashSet<String>,
        merged: &mut HashMap<String, usize>,
    ) -> Result<(), YamlError> {
        if raw_key == "<<" {
            self.pos = index + 1;
            let value = self.parse_value(rest, indent, index)?;
            let sources = merge_sources(value, index + 1)?;
            merge_into(mapping, sources, explicit, merged);
            return Ok(());
        }
        let mut entry = self.parse_entry(raw_key, rest, indent, index, trailing)?;
        entry.head = head;
        place_entry(mapping, entry, explicit, merged, index + 1)
    }

    fn parse_entry(
        &mut self,
        raw_key: &str,
        rest: &str,
        indent: usize,
        index: usize,
        trailing: Option<String>,
    ) -> Result<MappingEntry, YamlError> {
        let key = self.parse_key(raw_key, index + 1)?;
        self.pos = index + 1;
        let value = self.parse_value(rest, indent, index)?;
        Ok(MappingEntry {
            key,
            value,
            head: Vec::new(),
            trailing,
        })
    }

    fn parse_key(&mut self, text: &str, line: usize) -> Result<String, YamlError> {
        if text.is_empty() {
            return Err(YamlError::syntax(line, "键不能为空"));
        }
        if text.starts_with('\'') {
            return unquote_single(text, line);
        }
        if text.starts_with('"') {
            return unquote_double(text, line);
        }
        if text.starts_with('*') {
            let node = self.resolve_alias(text, line)?;
            return match node {
                Node::Scalar(scalar) => Ok(scalar_to_key(&scalar.value)),
                _ => Err(YamlError::unsupported(line, "非标量键未实现")),
            };
        }
        let (anchor, tag, rest) = read_properties(text, line)?;
        if rest.is_empty() {
            return Err(YamlError::syntax(line, "键不能为空"));
        }
        if rest.starts_with('[') || rest.starts_with('{') {
            return Err(YamlError::unsupported(line, "非标量键未实现"));
        }
        if anchor.is_none() && tag.is_none() {
            return Ok(rest.to_string());
        }
        let value = scalar_from_text(rest, line, tag.as_deref())?;
        if let Some(anchor) = anchor {
            self.anchors.insert(
                anchor,
                Node::Scalar(Scalar {
                    value: value.clone(),
                    trailing: None,
                }),
            );
        }
        Ok(scalar_to_key(&value))
    }

    fn parse_value(&mut self, rest: &str, indent: usize, index: usize) -> Result<Node, YamlError> {
        let line = index + 1;
        let (anchor, tag, body) = read_properties(rest, line)?;
        if body.is_empty() {
            if let Some(following) = self.peek_content() {
                let text = self.lines[following].clone();
                let column = leading_spaces(&text, following + 1)?;
                if column > indent {
                    let node = self.parse_node(column, following)?;
                    return self.finish(node, anchor, tag, line);
                }
                if column == indent && is_sequence_line(text.trim()) {
                    let node = Node::Sequence(self.parse_sequence(indent, None)?);
                    return self.finish(node, anchor, tag, line);
                }
            }
            return self.finish(
                Node::Scalar(Scalar {
                    value: ScalarValue::Null,
                    trailing: None,
                }),
                anchor,
                tag,
                line,
            );
        }
        if body.starts_with('*') {
            if tag.is_some() {
                return Err(YamlError::syntax(line, "别名不能带标签"));
            }
            let node = self.resolve_alias(body, line)?;
            return self.finish(node, anchor, tag, line);
        }
        if body.starts_with('|') || body.starts_with('>') {
            let scalar = self.parse_block_scalar(body, indent, index, tag.as_deref())?;
            return self.finish(Node::Scalar(scalar), anchor, tag, line);
        }
        if body.starts_with('[') || body.starts_with('{') {
            let node = self.parse_flow_at(body, index)?;
            self.reject_continuation(indent, line)?;
            return self.finish(node, anchor, tag, line);
        }
        if (anchor.is_some() || tag.is_some())
            && (is_sequence_line(body) || split_key(body).is_some())
        {
            return Err(YamlError::unsupported(line, "锚点 / 标签后的块集合请换行"));
        }
        let value = self.parse_plain(body, indent, index, tag.as_deref())?;
        self.finish(
            Node::Scalar(Scalar {
                value,
                trailing: None,
            }),
            anchor,
            tag,
            line,
        )
    }

    fn parse_plain(
        &mut self,
        text: &str,
        parent: usize,
        index: usize,
        tag: Option<&str>,
    ) -> Result<ScalarValue, YamlError> {
        if text.starts_with('\'') || text.starts_with('"') {
            self.pos = index + 1;
            return scalar_from_text(text, index + 1, tag);
        }
        let mut pieces = vec![text.to_string()];
        let mut cursor = index + 1;
        while cursor < self.lines.len() {
            let line = self.lines[cursor].clone();
            if is_comment(&line) {
                break;
            }
            if is_blank(&line) {
                let mut look = cursor;
                while look < self.lines.len() && is_blank(&self.lines[look]) {
                    look += 1;
                }
                if look >= self.lines.len() || is_comment(&self.lines[look]) {
                    break;
                }
                if leading_spaces(&self.lines[look], look + 1)? <= parent {
                    break;
                }
                for _ in cursor..look {
                    pieces.push(String::new());
                }
                cursor = look;
                continue;
            }
            if leading_spaces(&line, cursor + 1)? <= parent {
                break;
            }
            let (content, _) = split_comment(line.trim());
            if split_key(content).is_some() {
                return Err(YamlError::syntax(cursor + 1, "标量续行不能含 `: `"));
            }
            if is_sequence_line(content) {
                return Err(YamlError::syntax(cursor + 1, "标量续行不能以 `- ` 开头"));
            }
            pieces.push(content.trim().to_string());
            cursor += 1;
        }
        if pieces.len() == 1 {
            self.pos = index + 1;
            return scalar_from_text(text, index + 1, tag);
        }
        self.pos = cursor;
        let folded = fold(&pieces).trim_end_matches('\n').to_string();
        if let Some(tag) = tag {
            return coerce_text(tag, &folded, index + 1);
        }
        Ok(ScalarValue::Str(folded))
    }

    fn parse_sequence(
        &mut self,
        indent: usize,
        first: Option<(String, usize, Option<String>)>,
    ) -> Result<Sequence, YamlError> {
        let mut sequence = Sequence {
            items: Vec::new(),
            trailing: None,
        };
        if let Some((text, index, trailing)) = first {
            sequence
                .items
                .push(self.parse_item(&text, indent, index, trailing, None)?);
        }
        while let Some(index) = self.peek_content() {
            let line = self.lines[index].clone();
            let column = leading_spaces(&line, index + 1)?;
            if column < indent {
                break;
            }
            if column > indent {
                return Err(YamlError::syntax(index + 1, "缩进不一致"));
            }
            let text = line.trim().to_string();
            if !is_sequence_line(&text) {
                break;
            }
            let head = self.take_pending(index);
            let body = &text[1..];
            let child = indent + 1 + body.len() - body.trim_start_matches(' ').len();
            let mut item = self.parse_item(
                body.trim_start_matches(' '),
                indent,
                index,
                None,
                Some(child),
            )?;
            item.head = head;
            sequence.items.push(item);
        }
        Ok(sequence)
    }

    fn parse_item(
        &mut self,
        text: &str,
        indent: usize,
        index: usize,
        trailing: Option<String>,
        child: Option<usize>,
    ) -> Result<SequenceItem, YamlError> {
        let child = child.unwrap_or(indent + 2);
        let (content, inline_comment) = split_comment(text);
        let content = content.to_string();
        let comment = trailing.or_else(|| inline_comment.map(str::to_string));
        let line = index + 1;
        let (anchor, tag, body) = read_properties(&content, line)?;
        if body.is_empty() {
            self.pos = index + 1;
            let mut value = Node::Scalar(Scalar {
                value: ScalarValue::Null,
                trailing: None,
            });
            if let Some(following) = self.peek_content() {
                let text = self.lines[following].clone();
                let column = leading_spaces(&text, following + 1)?;
                if column > indent {
                    value = self.parse_node(column, following)?;
                }
            }
            return Ok(SequenceItem {
                value: self.finish(value, anchor, tag, line)?,
                head: Vec::new(),
                trailing: comment,
            });
        }
        if body.starts_with('*') {
            if tag.is_some() {
                return Err(YamlError::syntax(line, "别名不能带标签"));
            }
            self.pos = index + 1;
            let node = self.resolve_alias(body, line)?;
            return Ok(SequenceItem {
                value: self.finish_node(node, anchor),
                head: Vec::new(),
                trailing: comment,
            });
        }
        if is_explicit_key(body) {
            return Err(YamlError::unsupported(line, "序列项里的复杂键请换行"));
        }
        if is_sequence_line(body) {
            self.pos = index;
            let nested = self.parse_sequence(
                child,
                Some((body[1..].trim_start().to_string(), index, comment)),
            )?;
            return Ok(SequenceItem {
                value: self.finish(Node::Sequence(nested), anchor, tag, line)?,
                head: Vec::new(),
                trailing: None,
            });
        }
        if let Some((raw_key, rest)) = split_key(body) {
            self.pos = index;
            let compact = self.parse_mapping(
                child,
                Some((raw_key.to_string(), rest.to_string(), index, comment)),
            )?;
            return Ok(SequenceItem {
                value: self.finish(Node::Mapping(compact), anchor, tag, line)?,
                head: Vec::new(),
                trailing: None,
            });
        }
        if body.starts_with('|') || body.starts_with('>') {
            let scalar = self.parse_block_scalar(body, indent, index, tag.as_deref())?;
            return Ok(SequenceItem {
                value: self.finish_node(Node::Scalar(scalar), anchor),
                head: Vec::new(),
                trailing: comment,
            });
        }
        if body.starts_with('[') || body.starts_with('{') {
            let node = self.parse_flow_at(body, index)?;
            self.reject_continuation(indent, line)?;
            return Ok(SequenceItem {
                value: self.finish(node, anchor, tag, line)?,
                head: Vec::new(),
                trailing: comment,
            });
        }
        let value = self.parse_plain(body, indent, index, tag.as_deref())?;
        Ok(SequenceItem {
            value: self.finish_node(
                Node::Scalar(Scalar {
                    value,
                    trailing: None,
                }),
                anchor,
            ),
            head: Vec::new(),
            trailing: comment,
        })
    }

    fn parse_flow_at(&mut self, text: &str, index: usize) -> Result<Node, YamlError> {
        let mut chunk = text.to_string();
        let mut cursor = index;
        while !flow_balanced(&chunk) {
            cursor += 1;
            if cursor >= self.lines.len() {
                return Err(YamlError::syntax(index + 1, "流式集合未闭合"));
            }
            let line = self.lines[cursor].clone();
            let (part, _) = split_comment(line.trim());
            chunk.push(' ');
            chunk.push_str(part);
        }
        let mut parser = FlowParser::new(&chunk, index + 1, &mut self.anchors);
        let node = parser.parse()?;
        if parser.pos != chunk.len() {
            return Err(YamlError::syntax(index + 1, "流式集合之后还有多余内容"));
        }
        self.pos = cursor + 1;
        Ok(node)
    }

    fn parse_block_scalar(
        &mut self,
        header: &str,
        parent: usize,
        index: usize,
        tag: Option<&str>,
    ) -> Result<Scalar, YamlError> {
        if tag.is_some_and(|tag| tag != "!!str") {
            return Err(YamlError::syntax(
                index + 1,
                format!("标签 {} 不能用于块标量", tag.unwrap_or_default()),
            ));
        }
        let style = header.chars().next().unwrap_or('|');
        let suffix = header[1..].trim();
        let mut chomp = '\0';
        let mut explicit = 0usize;
        for char in suffix.chars() {
            if char == '+' || char == '-' {
                if chomp != '\0' {
                    return Err(YamlError::syntax(index + 1, "块标量只能有一个截断指示符"));
                }
                chomp = char;
            } else if char.is_ascii_digit() && char != '0' {
                explicit = char.to_digit(10).unwrap_or(0) as usize;
            } else {
                return Err(YamlError::syntax(
                    index + 1,
                    format!("块标量指示符 `{suffix}` 不合法"),
                ));
            }
        }
        let mut cursor = index + 1;
        let mut collected: Vec<&str> = Vec::new();
        while cursor < self.lines.len() {
            let line = &self.lines[cursor];
            if is_blank(line) {
                collected.push("");
                cursor += 1;
                continue;
            }
            let column = line.len() - line.trim_start_matches(' ').len();
            if column <= parent {
                break;
            }
            collected.push(line.as_str());
            cursor += 1;
        }
        if chomp != '+' {
            let mut trimmed = 0usize;
            while collected.last() == Some(&"") {
                collected.pop();
                trimmed += 1;
            }
            cursor -= trimmed;
        }
        if collected.iter().all(|line| line.trim().is_empty()) {
            self.pos = index + 1;
            return Ok(Scalar {
                value: ScalarValue::Str(String::new()),
                trailing: None,
            });
        }
        let content_indent = if explicit > 0 {
            parent + explicit
        } else {
            collected
                .iter()
                .filter(|line| !line.trim().is_empty())
                .map(|line| line.len() - line.trim_start_matches(' ').len())
                .min()
                .unwrap_or(parent + 2)
        };
        let body: Vec<String> = collected
            .iter()
            .map(|line| {
                if line.is_empty() {
                    String::new()
                } else {
                    line[content_indent.min(line.len())..].to_string()
                }
            })
            .collect();
        let text = if style == '>' {
            fold(&body)
        } else {
            body.join("\n")
        };
        self.pos = cursor;
        Ok(Scalar {
            value: ScalarValue::Str(chomp_value(&text, chomp)),
            trailing: None,
        })
    }
}

fn scalar_to_key(value: &ScalarValue) -> String {
    match value {
        ScalarValue::Null => "null".to_string(),
        ScalarValue::Bool(flag) => flag.to_string(),
        ScalarValue::Int(number) => number.to_string(),
        ScalarValue::Float(number) => format_float(*number),
        ScalarValue::Date(date) => format_date(*date),
        ScalarValue::Str(text) => text.clone(),
    }
}

fn fold(lines: &[String]) -> String {
    let mut parts: Vec<String> = Vec::new();
    let mut previous = "";
    for line in lines {
        if line.is_empty() {
            parts.push("\n".to_string());
        } else if previous.is_empty() {
            parts.push(line.clone());
        } else {
            parts.push(" ".to_string());
            parts.push(line.clone());
        }
        previous = line;
    }
    parts.concat()
}

fn chomp_value(text: &str, chomp: char) -> String {
    let body = text.trim_end_matches('\n');
    match chomp {
        '-' => body.to_string(),
        '+' => format!("{text}\n"),
        _ => format!("{body}\n"),
    }
}

struct FlowParser<'a> {
    text: &'a str,
    line: usize,
    pos: usize,
    anchors: &'a mut HashMap<String, Node>,
}

impl<'a> FlowParser<'a> {
    fn new(text: &'a str, line: usize, anchors: &'a mut HashMap<String, Node>) -> Self {
        FlowParser {
            text,
            line,
            pos: 0,
            anchors,
        }
    }

    fn read_properties(&mut self) -> Result<(Option<String>, Option<String>), YamlError> {
        self.skip();
        let rest = &self.text[self.pos..];
        let (anchor, tag, tail) = read_properties(rest, self.line)?;
        self.pos += rest.len() - tail.len();
        Ok((anchor, tag))
    }

    fn finish(
        &mut self,
        node: Node,
        anchor: Option<String>,
        tag: Option<String>,
    ) -> Result<Node, YamlError> {
        if let Some(tag) = &tag {
            match &node {
                Node::Mapping(_) if tag != "!!map" => {
                    return Err(YamlError::syntax(
                        self.line,
                        format!("标签 {tag} 与节点形状不符"),
                    ));
                }
                Node::Sequence(_) if tag != "!!seq" => {
                    return Err(YamlError::syntax(
                        self.line,
                        format!("标签 {tag} 与节点形状不符"),
                    ));
                }
                _ => {}
            }
        }
        if let Some(anchor) = anchor {
            self.anchors.insert(anchor, node.clone());
        }
        Ok(node)
    }

    fn parse(&mut self) -> Result<Node, YamlError> {
        self.value(false)
    }

    fn skip(&mut self) {
        while self.pos < self.text.len() && matches!(self.text.as_bytes()[self.pos], b' ' | b'\t') {
            self.pos += 1;
        }
    }

    fn value(&mut self, key: bool) -> Result<Node, YamlError> {
        self.skip();
        let (anchor, tag) = self.read_properties()?;
        self.skip();
        if self.pos >= self.text.len() {
            return Err(YamlError::syntax(self.line, "流式集合意外结束"));
        }
        let char = self.text.as_bytes()[self.pos];
        if (matches!(char, b',' | b']' | b'}') || (key && char == b':'))
            && (anchor.is_some() || tag.is_some())
        {
            let node = Node::Scalar(Scalar {
                value: ScalarValue::Null,
                trailing: None,
            });
            if let Some(anchor) = anchor {
                self.anchors.insert(anchor, node.clone());
            }
            return Ok(node);
        }
        if char == b'*' {
            let start = self.pos;
            self.pos += 1;
            while self.pos < self.text.len() {
                let current = self.text.as_bytes()[self.pos];
                if matches!(current, b',' | b']' | b'}' | b':')
                    || current == b' '
                    || current == b'\t'
                {
                    break;
                }
                self.pos += 1;
            }
            let name = &self.text[start + 1..self.pos];
            if name.is_empty() {
                return Err(YamlError::syntax(self.line, "别名之后还有内容"));
            }
            if tag.is_some() {
                return Err(YamlError::syntax(self.line, "别名不能带标签"));
            }
            let node = self
                .anchors
                .get(name)
                .cloned()
                .ok_or_else(|| YamlError::syntax(self.line, format!("未知别名: {name}")))?;
            if let Some(anchor) = anchor {
                self.anchors.insert(anchor, node.clone());
            }
            return Ok(node);
        }
        if char == b'[' {
            let node = Node::Sequence(self.sequence()?);
            return self.finish(node, anchor, tag);
        }
        if char == b'{' {
            let node = Node::Mapping(self.mapping()?);
            return self.finish(node, anchor, tag);
        }
        if char == b'\'' || char == b'"' {
            let start = self.pos;
            self.pos += 1;
            while self.pos < self.text.len() {
                let current = self.text.as_bytes()[self.pos];
                if char == b'\'' && current == b'\'' {
                    if self.text.as_bytes().get(self.pos + 1) == Some(&b'\'') {
                        self.pos += 2;
                        continue;
                    }
                    self.pos += 1;
                    break;
                }
                if char == b'"' && current == b'\\' {
                    self.pos += 2;
                    continue;
                }
                if char == b'"' && current == b'"' {
                    self.pos += 1;
                    break;
                }
                self.pos += 1;
            }
            let value = scalar_from_text(&self.text[start..self.pos], self.line, tag.as_deref())?;
            let node = Node::Scalar(Scalar {
                value,
                trailing: None,
            });
            if let Some(anchor) = anchor {
                self.anchors.insert(anchor, node.clone());
            }
            return Ok(node);
        }
        let start = self.pos;
        while self.pos < self.text.len() {
            let current = self.text.as_bytes()[self.pos];
            if matches!(current, b',' | b']' | b'}') || (key && current == b':') {
                break;
            }
            self.pos += 1;
        }
        let raw = self.text[start..self.pos].trim();
        if raw.is_empty() {
            return Err(YamlError::syntax(self.line, "流式集合里的标量为空"));
        }
        let value = scalar_from_text(raw, self.line, tag.as_deref())?;
        let node = Node::Scalar(Scalar {
            value,
            trailing: None,
        });
        if let Some(anchor) = anchor {
            self.anchors.insert(anchor, node.clone());
        }
        Ok(node)
    }

    fn sequence(&mut self) -> Result<Sequence, YamlError> {
        self.pos += 1;
        let mut sequence = Sequence {
            items: Vec::new(),
            trailing: None,
        };
        loop {
            self.skip();
            if self.pos >= self.text.len() {
                return Err(YamlError::syntax(self.line, "流式序列未闭合"));
            }
            if self.text.as_bytes()[self.pos] == b']' {
                self.pos += 1;
                return Ok(sequence);
            }
            let item = self.value(false)?;
            sequence.items.push(SequenceItem {
                value: item,
                head: Vec::new(),
                trailing: None,
            });
            self.skip();
            if self.pos < self.text.len() && self.text.as_bytes()[self.pos] == b',' {
                self.pos += 1;
                self.skip();
                if self.pos < self.text.len() && self.text.as_bytes()[self.pos] == b']' {
                    self.pos += 1;
                    return Ok(sequence);
                }
            } else if self.pos < self.text.len() && self.text.as_bytes()[self.pos] == b']' {
                self.pos += 1;
                return Ok(sequence);
            } else {
                return Err(YamlError::syntax(self.line, "流式序列缺 `,` 或 `]`"));
            }
        }
    }

    fn mapping(&mut self) -> Result<Mapping, YamlError> {
        self.pos += 1;
        let mut mapping = Mapping {
            entries: Vec::new(),
            trailing: None,
        };
        let mut explicit: HashSet<String> = HashSet::new();
        let mut merged: HashMap<String, usize> = HashMap::new();
        loop {
            self.skip();
            if self.pos >= self.text.len() {
                return Err(YamlError::syntax(self.line, "流式映射未闭合"));
            }
            if self.text.as_bytes()[self.pos] == b'}' {
                self.pos += 1;
                return Ok(mapping);
            }
            let quoted = matches!(self.text.as_bytes()[self.pos], b'\'' | b'"');
            let key_node = self.value(true)?;
            let key_value = match &key_node {
                Node::Scalar(scalar) => scalar.value.clone(),
                _ => return Err(YamlError::unsupported(self.line, "非标量键未实现")),
            };
            let key = scalar_to_key(&key_value);
            if !quoted && is_explicit_key(&key) {
                return Err(YamlError::unsupported(self.line, "流式复杂键未实现"));
            }
            self.skip();
            if self.pos >= self.text.len() || self.text.as_bytes()[self.pos] != b':' {
                return Err(YamlError::syntax(self.line, "流式映射缺 `:`"));
            }
            self.pos += 1;
            let value = self.value(false)?;
            if key == "<<" && !quoted {
                let sources = merge_sources(value, self.line)?;
                merge_into(&mut mapping, sources, &explicit, &mut merged);
            } else {
                place_entry(
                    &mut mapping,
                    MappingEntry {
                        key,
                        value,
                        head: Vec::new(),
                        trailing: None,
                    },
                    &mut explicit,
                    &merged,
                    self.line,
                )?;
            }
            self.skip();
            if self.pos < self.text.len() && self.text.as_bytes()[self.pos] == b',' {
                self.pos += 1;
                self.skip();
                if self.pos < self.text.len() && self.text.as_bytes()[self.pos] == b'}' {
                    self.pos += 1;
                    return Ok(mapping);
                }
            } else if self.pos < self.text.len() && self.text.as_bytes()[self.pos] == b'}' {
                self.pos += 1;
                return Ok(mapping);
            } else {
                return Err(YamlError::syntax(self.line, "流式映射缺 `,` 或 `}`"));
            }
        }
    }
}

fn merge_sources(node: Node, line: usize) -> Result<Vec<Mapping>, YamlError> {
    match node {
        Node::Mapping(mapping) => Ok(vec![mapping]),
        Node::Sequence(sequence) => {
            let mut sources = Vec::with_capacity(sequence.items.len());
            for item in sequence.items {
                match item.value {
                    Node::Mapping(mapping) => sources.push(mapping),
                    _ => return Err(YamlError::syntax(line, "合并键的值必须是映射或映射序列")),
                }
            }
            Ok(sources)
        }
        Node::Scalar(_) => Err(YamlError::syntax(line, "合并键的值必须是映射或映射序列")),
    }
}

fn merge_into(
    mapping: &mut Mapping,
    sources: Vec<Mapping>,
    explicit: &HashSet<String>,
    merged: &mut HashMap<String, usize>,
) {
    for source in sources {
        for item in source.entries {
            if explicit.contains(&item.key) || merged.contains_key(&item.key) {
                continue;
            }
            merged.insert(item.key.clone(), mapping.entries.len());
            mapping.entries.push(MappingEntry {
                key: item.key,
                value: item.value,
                head: Vec::new(),
                trailing: None,
            });
        }
    }
}

fn place_entry(
    mapping: &mut Mapping,
    entry: MappingEntry,
    explicit: &mut HashSet<String>,
    merged: &HashMap<String, usize>,
    line: usize,
) -> Result<(), YamlError> {
    if !explicit.insert(entry.key.clone()) {
        return Err(YamlError::syntax(line, format!("键重复: {}", entry.key)));
    }
    if let Some(position) = merged.get(&entry.key) {
        mapping.entries[*position] = entry;
        return Ok(());
    }
    mapping.entries.push(entry);
    Ok(())
}

fn emit_root(root: &Node, lines: &mut Vec<String>) {
    match root {
        Node::Mapping(mapping) => {
            if mapping.entries.is_empty() {
                lines.push(format!(
                    "{{}}{}",
                    trailing_text(mapping.trailing.as_deref())
                ));
                return;
            }
            emit_mapping(mapping, 0, lines, None, None, mapping.trailing.as_deref());
        }
        Node::Sequence(sequence) => {
            if sequence.items.is_empty() {
                lines.push(format!("[]{}", trailing_text(sequence.trailing.as_deref())));
                return;
            }
            emit_sequence(sequence, 0, lines, sequence.trailing.as_deref());
        }
        Node::Scalar(scalar) => {
            if let Some(text) = block_scalar_text(&scalar.value) {
                emit_block_scalar(
                    text,
                    "",
                    &trailing_text(scalar.trailing.as_deref()),
                    lines,
                    2,
                );
                return;
            }
            lines.push(format!(
                "{}{}",
                inline_scalar(&scalar.value),
                trailing_text(scalar.trailing.as_deref())
            ));
        }
    }
}

fn emit_mapping(
    mapping: &Mapping,
    indent: usize,
    lines: &mut Vec<String>,
    first_prefix: Option<&str>,
    head_indent: Option<usize>,
    first_trailing: Option<&str>,
) {
    let indent_text = " ".repeat(indent);
    for (position, entry) in mapping.entries.iter().enumerate() {
        let compact = position == 0 && first_prefix.is_some();
        let base = if compact {
            first_prefix.unwrap_or("")
        } else {
            indent_text.as_str()
        };
        let comments_indent = if compact {
            head_indent.unwrap_or(indent)
        } else {
            indent
        };
        emit_comments(&entry.head, comments_indent, lines);
        let key = format_key(&entry.key);
        let comment =
            entry
                .trailing
                .as_deref()
                .or(if position == 0 { first_trailing } else { None });
        let suffix = trailing_text(comment);
        match &entry.value {
            Node::Scalar(scalar) => {
                if let Some(text) = block_scalar_text(&scalar.value) {
                    emit_block_scalar(text, &format!("{base}{key}: "), &suffix, lines, indent + 2);
                } else {
                    lines.push(format!(
                        "{base}{key}: {}{suffix}",
                        inline_scalar(&scalar.value)
                    ));
                }
            }
            Node::Mapping(value) if !value.entries.is_empty() => {
                lines.push(format!("{base}{key}:{suffix}"));
                emit_mapping(value, indent + 2, lines, None, None, None);
            }
            Node::Mapping(_) => {
                lines.push(format!("{base}{key}: {{}}{suffix}"));
            }
            Node::Sequence(value) if !value.items.is_empty() => {
                lines.push(format!("{base}{key}:{suffix}"));
                emit_sequence(value, indent + 2, lines, None);
            }
            Node::Sequence(_) => {
                lines.push(format!("{base}{key}: []{suffix}"));
            }
        }
    }
}

fn emit_sequence(
    sequence: &Sequence,
    indent: usize,
    lines: &mut Vec<String>,
    first_trailing: Option<&str>,
) {
    let prefix = " ".repeat(indent);
    for (position, item) in sequence.items.iter().enumerate() {
        emit_comments(&item.head, indent, lines);
        let comment =
            item.trailing
                .as_deref()
                .or(if position == 0 { first_trailing } else { None });
        let suffix = trailing_text(comment);
        match &item.value {
            Node::Mapping(value) if !value.entries.is_empty() && comment.is_none() => {
                let first = format!("{prefix}- ");
                emit_mapping(value, indent + 2, lines, Some(&first), Some(indent), None);
            }
            Node::Mapping(value) => {
                lines.push(format!("{prefix}-{suffix}"));
                if value.entries.is_empty() {
                    lines.push(format!("{}{{}}", " ".repeat(indent + 2)));
                } else {
                    emit_mapping(value, indent + 2, lines, None, None, None);
                }
            }
            Node::Sequence(value) if !value.items.is_empty() => {
                lines.push(format!("{prefix}-{suffix}"));
                emit_sequence(value, indent + 2, lines, None);
            }
            Node::Sequence(_) => lines.push(format!("{prefix}- []{suffix}")),
            Node::Scalar(scalar) => {
                if let Some(text) = block_scalar_text(&scalar.value) {
                    emit_block_scalar(text, &format!("{prefix}- "), &suffix, lines, indent + 2);
                } else {
                    lines.push(format!(
                        "{prefix}- {}{suffix}",
                        inline_scalar(&scalar.value)
                    ));
                }
            }
        }
    }
}

fn emit_comments(comments: &[String], indent: usize, lines: &mut Vec<String>) {
    let prefix = " ".repeat(indent);
    for comment in comments {
        if comment.is_empty() {
            lines.push(String::new());
        } else {
            lines.push(format!("{prefix}{comment}"));
        }
    }
}

fn trailing_text(comment: Option<&str>) -> String {
    match comment {
        Some(text) if !text.is_empty() => format!("  {text}"),
        _ => String::new(),
    }
}

fn block_scalar_text(value: &ScalarValue) -> Option<&str> {
    let ScalarValue::Str(text) = value else {
        return None;
    };
    if !text.contains('\n') || text.ends_with("\n\n") || text.trim_matches('\n').is_empty() {
        return None;
    }
    if !text
        .chars()
        .all(|char| char == '\n' || char == '\t' || char >= ' ')
    {
        return None;
    }
    Some(text)
}

fn emit_block_scalar(
    value: &str,
    prefix: &str,
    suffix: &str,
    lines: &mut Vec<String>,
    content_indent: usize,
) {
    let body = value.trim_end_matches('\n');
    let trailing_breaks = value.len() - body.len();
    let indicator = if trailing_breaks == 1 { "|" } else { "|-" };
    lines.push(format!("{prefix}{indicator}{suffix}"));
    let content_prefix = " ".repeat(content_indent);
    for part in body.split('\n') {
        if part.is_empty() {
            lines.push(String::new());
        } else {
            lines.push(format!("{content_prefix}{part}"));
        }
    }
}

fn inline_scalar(value: &ScalarValue) -> String {
    match value {
        ScalarValue::Null => "null".to_string(),
        ScalarValue::Bool(flag) => flag.to_string(),
        ScalarValue::Int(number) => number.to_string(),
        ScalarValue::Float(number) => format_float(*number),
        ScalarValue::Date(date) => format_date(*date),
        ScalarValue::Str(text) => format_string(text, false),
    }
}

fn format_float(value: f64) -> String {
    if value.is_nan() {
        ".nan".to_string()
    } else if value.is_infinite() {
        if value.is_sign_negative() {
            "-.inf".to_string()
        } else {
            ".inf".to_string()
        }
    } else {
        format!("{value:?}")
    }
}

fn format_key(key: &str) -> String {
    format_string(key, true)
}

fn format_string(text: &str, key: bool) -> String {
    if plain_safe(text, key) {
        return text.to_string();
    }
    let mut out = String::new();
    out.push('"');
    for char in text.chars() {
        match char {
            '\\' => out.push_str("\\\\"),
            '"' => out.push_str("\\\""),
            '\0' => out.push_str("\\0"),
            '\x07' => out.push_str("\\a"),
            '\x08' => out.push_str("\\b"),
            '\t' => out.push_str("\\t"),
            '\n' => out.push_str("\\n"),
            '\x0b' => out.push_str("\\v"),
            '\x0c' => out.push_str("\\f"),
            '\r' => out.push_str("\\r"),
            '\x1b' => out.push_str("\\e"),
            other if (other as u32) < 0x20 => out.push_str(&format!("\\u{:04x}", other as u32)),
            other => out.push(other),
        }
    }
    out.push('"');
    out
}

fn plain_safe(text: &str, key: bool) -> bool {
    if text.is_empty() || text != text.trim() {
        return false;
    }
    if text
        .chars()
        .any(|char| (char as u32) < 0x20 || (char as u32) == 0x7f)
    {
        return false;
    }
    if !matches!(resolve_plain(text, 0), Ok(ScalarValue::Str(_))) {
        return false;
    }
    let first = text.chars().next().unwrap_or('\0');
    if INLINE_START.contains(first) {
        return false;
    }
    let last = text.chars().last().unwrap_or('\0');
    if ":,[]{}#&*!|>'\"%@`".contains(last) {
        return false;
    }
    if text.contains(": ") || text.contains(" #") {
        return false;
    }
    if key && text.contains(':') {
        return false;
    }
    true
}

#[cfg(test)]
#[path = "yaml_test.rs"]
mod tests;
