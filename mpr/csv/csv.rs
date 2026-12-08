// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! CSV 行级读写与零拷贝行构造, 语义以 `mpr/csv/csv.py` 为准。
//!
//! [`loads`] / [`load`] 返回 [`Rows`]（`Vec<Vec<String>>`），字段是原样的字符串；[`dumps`] /
//! [`dump`] 接受 [`CellRow`]，按最小必要加引号。零拷贝入口 [`loads_into`] 把字段以
//! [`Cow`] 交给工厂：无转义字段借用输入，含 `""` 的字段只在该字段上分配一次。
//! [`load_into`] 把文件读进调用方提供的缓冲区，返回的行借用该缓冲区，避免自引用结构。
//!
//! 读取遵循 RFC 4180 的核心规则：引号内允许 CR / LF 并原样保留，LF / CRLF / CR 三种记录行尾
//! 都接受；开头的 UTF-8 BOM 去掉；完全空行跳过。读方言的 `delimiter` / `quotechar` 必须是
//! 单字节 ASCII，写方言允许任意非 CR / LF 字符。整数按 `i64` 承载；规则口径见同目录 `csv.md`。

use std::borrow::Cow;
use std::fmt;
use std::fmt::Write as _;
use std::fs;
use std::io;
use std::path::{Path, PathBuf};

/// 解析或格式化失败 —— 带 1 起算的行号
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CsvError {
    message: String,
    line: Option<u32>,
}

impl CsvError {
    fn at(line: u32, message: impl Into<String>) -> Self {
        CsvError {
            message: message.into(),
            line: Some(line),
        }
    }

    fn plain(message: impl Into<String>) -> Self {
        CsvError {
            message: message.into(),
            line: None,
        }
    }

    /// 1 起算的行号; 方言错误等无法定位时为 `None`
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

impl fmt::Display for CsvError {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self.line {
            Some(line) => write!(formatter, "第 {line} 行: {}", self.message),
            None => formatter.write_str(&self.message),
        }
    }
}

impl std::error::Error for CsvError {}

/// 文件读写失败 —— 区分 IO 错误与 CSV 错误
#[derive(Debug)]
pub enum FileError {
    /// 文件不存在、不可读或不可写
    Io {
        /// 文件路径
        path: PathBuf,
        /// 底层 IO 错误
        source: io::Error,
    },
    /// 文件内容的 CSV 错误
    Csv {
        /// 文件路径
        path: PathBuf,
        /// CSV 错误
        source: CsvError,
    },
}

impl fmt::Display for FileError {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            FileError::Io { path, source } => write!(formatter, "{}: {source}", path.display()),
            FileError::Csv { path, source } => write!(formatter, "{}: {source}", path.display()),
        }
    }
}

impl std::error::Error for FileError {
    fn source(&self) -> Option<&(dyn std::error::Error + 'static)> {
        match self {
            FileError::Io { source, .. } => Some(source),
            FileError::Csv { source, .. } => Some(source),
        }
    }
}

/// 读取方言
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct ReadOptions {
    /// 字段分隔符
    pub delimiter: char,
    /// 引号字符
    pub quotechar: char,
}

impl Default for ReadOptions {
    fn default() -> Self {
        ReadOptions {
            delimiter: ',',
            quotechar: '"',
        }
    }
}

/// 写出行方
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct WriteOptions {
    /// 字段分隔符
    pub delimiter: char,
    /// 引号字符
    pub quotechar: char,
    /// 记录行尾
    pub lineterminator: String,
}

impl Default for WriteOptions {
    fn default() -> Self {
        WriteOptions {
            delimiter: ',',
            quotechar: '"',
            lineterminator: "\n".to_string(),
        }
    }
}

/// 零拷贝读取选项
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct IntoOptions {
    /// 字段分隔符
    pub delimiter: char,
    /// 引号字符
    pub quotechar: char,
    /// 是否跳过第一条记录
    pub header: bool,
}

impl Default for IntoOptions {
    fn default() -> Self {
        IntoOptions {
            delimiter: ',',
            quotechar: '"',
            header: false,
        }
    }
}

/// 一条记录: 字段是原样的字符串
pub type Row = Vec<String>;

/// 记录表
pub type Rows = Vec<Row>;

/// 写出单元格: 空值 / 布尔 / 整数 / 浮点 / 字符串
#[derive(Debug, Clone, PartialEq)]
pub enum Cell {
    /// 空值, 写空串
    Null,
    /// 布尔, 写 `true` / `false`
    Bool(bool),
    /// 整数, 十进制文本
    Int(i64),
    /// 浮点, 最短往返文本
    Float(f64),
    /// 字符串, 原样写出
    Text(String),
}

/// 写出记录
pub type CellRow = Vec<Cell>;

/// 写出记录表
pub type CellRows = Vec<CellRow>;

/// 解析 CSV 文本
///
/// # Arguments
///
/// * `text` - CSV 全文; 接受 LF / CRLF / CR 行尾与开头的 UTF-8 BOM
/// * `options` - 读取方言
///
/// # Returns
///
/// 记录表; 空文本与完全空行不产生记录。
///
/// # Errors
///
/// 引号未闭合、引号闭合后有多余字符、未加引号的字段里出现引号, 或方言不合法。
pub fn loads(text: &str, options: ReadOptions) -> Result<Rows, CsvError> {
    let (delimiter, quotechar) = check_read_dialect(options.delimiter, options.quotechar)?;
    let data = text.strip_prefix('\u{feff}').unwrap_or(text);
    let bytes = data.as_bytes();
    let mut rows: Rows = Vec::with_capacity(bytes.len() / 48 + 1);
    let mut index = 0usize;
    let mut line = 1u32;
    while index < bytes.len() {
        if matches!(bytes[index], b'\r' | b'\n') {
            index = consume_newline(bytes, index);
            line += 1;
            continue;
        }
        let mut row: Row = Vec::with_capacity(8);
        loop {
            match parse_field(data, bytes, &mut index, &mut line, delimiter, quotechar)? {
                Cow::Borrowed(field) => row.push(field.to_owned()),
                Cow::Owned(field) => row.push(field),
            }
            if index >= bytes.len() {
                break;
            }
            if bytes[index] == delimiter {
                index += 1;
                continue;
            }
            index = consume_newline(bytes, index);
            line += 1;
            break;
        }
        rows.push(row);
    }
    Ok(rows)
}

/// 读取 CSV 文件, 按 UTF-8 解码后解析
///
/// # Arguments
///
/// * `path` - 文件路径
/// * `options` - 读取方言
///
/// # Returns
///
/// 记录表。
///
/// # Errors
///
/// 文件不可读返回 [`FileError::Io`]; 解析失败返回 [`FileError::Csv`]。
pub fn load(path: &Path, options: ReadOptions) -> Result<Rows, FileError> {
    let text = fs::read_to_string(path).map_err(|source| FileError::Io {
        path: path.to_path_buf(),
        source,
    })?;
    loads(&text, options).map_err(|source| FileError::Csv {
        path: path.to_path_buf(),
        source,
    })
}

/// 零拷贝解析: 字段以 [`Cow`] 交给工厂, 直接构造行对象
///
/// 无转义字段是 [`Cow::Borrowed`], 指向输入; 含 `""` 的字段是 [`Cow::Owned`], 只在该字段上
/// 分配一次。工厂返回 `Result<T, E>`, 错误会包成带记录起始行号的 [`CsvError`]。
///
/// # Arguments
///
/// * `data` - CSV 全文
/// * `factory` - 行工厂, 按列顺序接收字段
/// * `options` - 读取选项
///
/// # Returns
///
/// 行对象表; 行对象可以借用 `data`。
///
/// # Errors
///
/// 解析失败或工厂返回错误。
pub fn loads_into<'a, T, E, F>(
    data: &'a str,
    mut factory: F,
    options: IntoOptions,
) -> Result<Vec<T>, CsvError>
where
    F: FnMut(Vec<Cow<'a, str>>) -> Result<T, E>,
    E: fmt::Display,
{
    let (delimiter, quotechar) = check_read_dialect(options.delimiter, options.quotechar)?;
    let data = data.strip_prefix('\u{feff}').unwrap_or(data);
    let bytes = data.as_bytes();
    let mut index = 0;
    let mut line = 1u32;
    let mut skipped = !options.header;
    let mut rows = Vec::new();
    while index < bytes.len() {
        if matches!(bytes[index], b'\r' | b'\n') {
            index = consume_newline(bytes, index);
            line += 1;
            continue;
        }
        let row_line = line;
        let fields = parse_row(data, bytes, &mut index, &mut line, delimiter, quotechar)?;
        if !skipped {
            skipped = true;
            continue;
        }
        match factory(fields) {
            Ok(row) => rows.push(row),
            Err(error) => {
                return Err(CsvError::at(row_line, format!("构造行对象失败: {error}")));
            }
        }
    }
    Ok(rows)
}

/// 零拷贝读取文件: 文件读入 `buffer`, 返回的行借用该缓冲区
///
/// # Arguments
///
/// * `path` - 文件路径
/// * `buffer` - 接收文件内容的缓冲区; 行对象存活期间不能再修改
/// * `factory` - 行工厂
/// * `options` - 读取选项
///
/// # Returns
///
/// 行对象表; 借用 `buffer`。
///
/// # Errors
///
/// 文件不可读返回 [`FileError::Io`]; 解析失败或工厂返回错误返回 [`FileError::Csv`]。
pub fn load_into<'a, T, E, F>(
    path: &Path,
    buffer: &'a mut String,
    factory: F,
    options: IntoOptions,
) -> Result<Vec<T>, FileError>
where
    F: FnMut(Vec<Cow<'a, str>>) -> Result<T, E>,
    E: fmt::Display,
{
    let text = fs::read_to_string(path).map_err(|source| FileError::Io {
        path: path.to_path_buf(),
        source,
    })?;
    *buffer = text;
    loads_into(buffer.as_str(), factory, options).map_err(|source| FileError::Csv {
        path: path.to_path_buf(),
        source,
    })
}

/// 格式化 CSV 文本
///
/// # Arguments
///
/// * `rows` - 记录表; 每条记录至少一个字段
/// * `options` - 写出行方
///
/// # Returns
///
/// CSV 文本; 空记录表返回空串。
///
/// # Errors
///
/// 记录为空或方言不合法。
pub fn dumps(rows: &[CellRow], options: WriteOptions) -> Result<String, CsvError> {
    check_dialect(options.delimiter, options.quotechar)?;
    if options.lineterminator != "\n"
        && options.lineterminator != "\r\n"
        && options.lineterminator != "\r"
    {
        return Err(CsvError::plain("lineterminator 只能是 \\n / \\r\\n / \\r"));
    }
    let mut out = String::with_capacity(rows.len() * 24);
    for row in rows {
        if row.is_empty() {
            return Err(CsvError::plain("空记录无法表示; 请至少给一个字段"));
        }
        let single = row.len() == 1;
        for (index, cell) in row.iter().enumerate() {
            if index > 0 {
                out.push(options.delimiter);
            }
            append_cell(&mut out, cell, &options, single);
        }
        out.push_str(&options.lineterminator);
    }
    Ok(out)
}

/// 写出 CSV 文件: UTF-8、无 BOM, 行尾由 `lineterminator` 决定
///
/// # Arguments
///
/// * `rows` - 记录表
/// * `path` - 目标路径; 父目录必须已存在
/// * `options` - 写出行方
///
/// # Errors
///
/// 记录为空或方言不合法返回 [`FileError::Csv`]; 文件不可写返回 [`FileError::Io`]。
pub fn dump(rows: &[CellRow], path: &Path, options: WriteOptions) -> Result<(), FileError> {
    let text = dumps(rows, options).map_err(|source| FileError::Csv {
        path: path.to_path_buf(),
        source,
    })?;
    fs::write(path, text).map_err(|source| FileError::Io {
        path: path.to_path_buf(),
        source,
    })
}

fn check_dialect(delimiter: char, quotechar: char) -> Result<(), CsvError> {
    if delimiter == '\r' || delimiter == '\n' || quotechar == '\r' || quotechar == '\n' {
        return Err(CsvError::plain("delimiter / quotechar 不能是 CR 或 LF"));
    }
    if delimiter == quotechar {
        return Err(CsvError::plain("delimiter 与 quotechar 不能相同"));
    }
    Ok(())
}

fn check_read_dialect(delimiter: char, quotechar: char) -> Result<(u8, u8), CsvError> {
    check_dialect(delimiter, quotechar)?;
    if !delimiter.is_ascii() || !quotechar.is_ascii() {
        return Err(CsvError::plain(
            "delimiter / quotechar 必须是单字节 ASCII 字符",
        ));
    }
    Ok((delimiter as u8, quotechar as u8))
}

fn consume_newline(bytes: &[u8], index: usize) -> usize {
    if bytes[index] == b'\r' && index + 1 < bytes.len() && bytes[index + 1] == b'\n' {
        index + 2
    } else {
        index + 1
    }
}

fn parse_row<'a>(
    data: &'a str,
    bytes: &[u8],
    index: &mut usize,
    line: &mut u32,
    delimiter: u8,
    quotechar: u8,
) -> Result<Vec<Cow<'a, str>>, CsvError> {
    let mut fields = Vec::new();
    loop {
        fields.push(parse_field(data, bytes, index, line, delimiter, quotechar)?);
        if *index >= bytes.len() {
            break;
        }
        if bytes[*index] == delimiter {
            *index += 1;
            continue;
        }
        *index = consume_newline(bytes, *index);
        *line += 1;
        break;
    }
    Ok(fields)
}

/// 未加引号字段的结尾: 找到分隔符 / 引号 / CR / LF, 8 字节一组用 SWAR, 尾部逐字节。
fn scan_unquoted(bytes: &[u8], mut index: usize, delimiter: u8, quotechar: u8) -> usize {
    const ONES: u64 = 0x0101_0101_0101_0101;
    const HIGHS: u64 = 0x8080_8080_8080_8080;
    let needles = [
        u64::from(delimiter) * ONES,
        u64::from(quotechar) * ONES,
        u64::from(b'\r') * ONES,
        u64::from(b'\n') * ONES,
    ];
    while index + 8 <= bytes.len() {
        let mut word = [0u8; 8];
        word.copy_from_slice(&bytes[index..index + 8]);
        let word = u64::from_le_bytes(word);
        if needles.iter().any(|&needle| {
            let diff = word ^ needle;
            (diff.wrapping_sub(ONES) & !diff & HIGHS) != 0
        }) {
            break;
        }
        index += 8;
    }
    while index < bytes.len() {
        let byte = bytes[index];
        if byte == delimiter || byte == quotechar || byte == b'\r' || byte == b'\n' {
            break;
        }
        index += 1;
    }
    index
}

fn parse_field<'a>(
    data: &'a str,
    bytes: &[u8],
    index: &mut usize,
    line: &mut u32,
    delimiter: u8,
    quotechar: u8,
) -> Result<Cow<'a, str>, CsvError> {
    let length = bytes.len();
    if *index >= length || bytes[*index] != quotechar {
        let start = *index;
        let end = scan_unquoted(bytes, start, delimiter, quotechar);
        if end < length && bytes[end] == quotechar {
            return Err(CsvError::at(*line, "未加引号的字段里出现引号"));
        }
        *index = end;
        return Ok(Cow::Borrowed(&data[start..end]));
    }

    *index += 1;
    let start = *index;
    let mut segment = start;
    let mut owned: Option<String> = None;
    loop {
        if *index >= length {
            return Err(CsvError::at(*line, "引号未闭合"));
        }
        let current = bytes[*index];
        if current == quotechar {
            if *index + 1 < length && bytes[*index + 1] == quotechar {
                let buffer = owned.get_or_insert_with(|| String::with_capacity(length - start));
                buffer.push_str(&data[segment..*index]);
                buffer.push(quotechar as char);
                *index += 2;
                segment = *index;
                continue;
            }
            *index += 1;
            break;
        }
        if current == b'\r' {
            *index += if *index + 1 < length && bytes[*index + 1] == b'\n' {
                2
            } else {
                1
            };
            *line += 1;
            continue;
        }
        if current == b'\n' {
            *index += 1;
            *line += 1;
            continue;
        }
        *index += 1;
    }
    if *index < length
        && bytes[*index] != delimiter
        && bytes[*index] != b'\r'
        && bytes[*index] != b'\n'
    {
        return Err(CsvError::at(*line, "引号闭合后有多余字符"));
    }
    let end = *index - 1;
    if let Some(mut buffer) = owned {
        buffer.push_str(&data[segment..end]);
        Ok(Cow::Owned(buffer))
    } else {
        Ok(Cow::Borrowed(&data[start..end]))
    }
}

fn append_cell(out: &mut String, cell: &Cell, options: &WriteOptions, single: bool) {
    match cell {
        Cell::Null => append_text(out, "", options, single),
        Cell::Bool(true) => append_text(out, "true", options, single),
        Cell::Bool(false) => append_text(out, "false", options, single),
        Cell::Int(value) => {
            let _ = write!(out, "{value}");
        }
        Cell::Float(value) => {
            let text = format_float(*value);
            append_text(out, &text, options, single);
        }
        Cell::Text(value) => append_text(out, value, options, single),
    }
}

/// 字段是否含分隔符 / 引号 / CR / LF; 8 字节一组用 SWAR, 尾部逐字节。
fn contains_special(bytes: &[u8], delimiter: u8, quotechar: u8) -> bool {
    const ONES: u64 = 0x0101_0101_0101_0101;
    const HIGHS: u64 = 0x8080_8080_8080_8080;
    let needles = [
        u64::from(delimiter) * ONES,
        u64::from(quotechar) * ONES,
        u64::from(b'\r') * ONES,
        u64::from(b'\n') * ONES,
    ];
    let mut index = 0;
    while index + 8 <= bytes.len() {
        let mut word = [0u8; 8];
        word.copy_from_slice(&bytes[index..index + 8]);
        let word = u64::from_le_bytes(word);
        if needles.iter().any(|&needle| {
            let diff = word ^ needle;
            (diff.wrapping_sub(ONES) & !diff & HIGHS) != 0
        }) {
            return true;
        }
        index += 8;
    }
    bytes[index..]
        .iter()
        .any(|&byte| byte == delimiter || byte == quotechar || byte == b'\r' || byte == b'\n')
}

fn append_text(out: &mut String, text: &str, options: &WriteOptions, single: bool) {
    if text.is_empty() && single {
        out.push(options.quotechar);
        out.push(options.quotechar);
        return;
    }
    if options.delimiter.is_ascii() && options.quotechar.is_ascii() {
        let bytes = text.as_bytes();
        let delimiter = options.delimiter as u8;
        let quotechar = options.quotechar as u8;
        if !contains_special(bytes, delimiter, quotechar) {
            out.push_str(text);
            return;
        }
        out.push(options.quotechar);
        let mut start = 0;
        for (index, &byte) in bytes.iter().enumerate() {
            if byte == quotechar {
                out.push_str(&text[start..index]);
                out.push(options.quotechar);
                out.push(options.quotechar);
                start = index + 1;
            }
        }
        out.push_str(&text[start..]);
        out.push(options.quotechar);
        return;
    }
    let need_quote = text.chars().any(|character| {
        character == options.delimiter
            || character == options.quotechar
            || character == '\r'
            || character == '\n'
    });
    if !need_quote {
        out.push_str(text);
        return;
    }
    out.push(options.quotechar);
    for character in text.chars() {
        if character == options.quotechar {
            out.push(options.quotechar);
        }
        out.push(character);
    }
    out.push(options.quotechar);
}

fn format_float(value: f64) -> String {
    if value.is_nan() {
        return "nan".to_string();
    }
    if value.is_infinite() {
        return if value.is_sign_negative() {
            "-inf".to_string()
        } else {
            "inf".to_string()
        };
    }
    let scientific = format!("{value:e}");
    let (mantissa, exponent_text) = scientific.split_once('e').expect("科学计数法必带指数");
    let exponent: i32 = exponent_text.parse().expect("指数是整数");
    if !(-4..16).contains(&exponent) {
        let sign = if exponent < 0 { '-' } else { '+' };
        return format!("{mantissa}e{sign}{:02}", exponent.unsigned_abs());
    }
    let (negative, unsigned) = match mantissa.strip_prefix('-') {
        Some(rest) => (true, rest),
        None => (false, mantissa),
    };
    let digits: String = unsigned
        .chars()
        .filter(|character| *character != '.')
        .collect();
    let decimal = exponent + 1;
    let mut fixed = if decimal <= 0 {
        format!("0.{}{}", "0".repeat((-decimal) as usize), digits)
    } else if decimal as usize >= digits.len() {
        format!("{digits}{}", "0".repeat(decimal as usize - digits.len()))
    } else {
        format!(
            "{}.{}",
            &digits[..decimal as usize],
            &digits[decimal as usize..]
        )
    };
    if !fixed.contains('.') {
        fixed.push_str(".0");
    }
    if negative { format!("-{fixed}") } else { fixed }
}
#[cfg(test)]
mod tests {
    use super::*;
    use std::fs;
    use std::path::PathBuf;

    fn text(value: &str) -> Cell {
        Cell::Text(value.to_string())
    }

    fn temp_path(name: &str) -> PathBuf {
        std::env::temp_dir().join(format!("mpr_csv_{}_{name}.csv", std::process::id()))
    }

    fn csv_error(result: Result<Rows, CsvError>) -> CsvError {
        result.unwrap_err()
    }

    fn one(_: Vec<Cow<'_, str>>) -> Result<i32, CsvError> {
        Ok(1)
    }

    #[test]
    fn loads_basic() {
        let rows = loads("a,b\nc,d\n", ReadOptions::default()).unwrap();
        assert_eq!(rows, vec![vec!["a", "b"], vec!["c", "d"]]);
    }

    #[test]
    fn loads_empty_and_blank() {
        assert!(loads("", ReadOptions::default()).unwrap().is_empty());
        assert!(
            loads("\n\r\n\r", ReadOptions::default())
                .unwrap()
                .is_empty()
        );
        assert_eq!(
            loads("\n\na\n\n\nb\n\n", ReadOptions::default()).unwrap(),
            vec![vec!["a"], vec!["b"]]
        );
    }

    #[test]
    fn loads_line_endings() {
        let rows = loads("a\nb\r\nc\rd", ReadOptions::default()).unwrap();
        assert_eq!(rows, vec![vec!["a"], vec!["b"], vec!["c"], vec!["d"]]);
        assert_eq!(
            loads("a,b", ReadOptions::default()).unwrap(),
            vec![vec!["a", "b"]]
        );
    }

    #[test]
    fn loads_bom() {
        let rows = loads("\u{feff}a,b\n", ReadOptions::default()).unwrap();
        assert_eq!(rows, vec![vec!["a", "b"]]);
    }

    #[test]
    fn loads_quoted() {
        let rows = loads("\"a,b\",\"c\"\"d\",\"e\nf\"\n", ReadOptions::default()).unwrap();
        assert_eq!(rows, vec![vec!["a,b", "c\"d", "e\nf"]]);
        let rows = loads("\"a\r\nb\",\"c\r\"", ReadOptions::default()).unwrap();
        assert_eq!(rows, vec![vec!["a\r\nb", "c\r"]]);
    }

    #[test]
    fn loads_empty_fields() {
        assert_eq!(
            loads("\"\",a,\n", ReadOptions::default()).unwrap(),
            vec![vec!["", "a", ""]]
        );
        assert_eq!(
            loads(" a , b \n", ReadOptions::default()).unwrap(),
            vec![vec![" a ", " b "]]
        );
    }

    #[test]
    fn loads_custom_dialect() {
        let options = ReadOptions {
            delimiter: ';',
            quotechar: '|',
        };
        assert_eq!(loads("|a;b|;c", options).unwrap(), vec![vec!["a;b", "c"]]);
    }

    #[test]
    fn loads_errors() {
        let error = csv_error(loads("a,b\n\"c", ReadOptions::default()));
        assert_eq!(error.line(), Some(2));
        assert!(error.message().contains("引号未闭合"));
        assert!(error.to_string().contains("第 2 行"));

        let error = csv_error(loads("a\n\"b\"c", ReadOptions::default()));
        assert_eq!(error.line(), Some(2));
        assert!(error.message().contains("多余字符"));

        let error = csv_error(loads("a\"b,c\n", ReadOptions::default()));
        assert_eq!(error.line(), Some(1));
        assert!(error.message().contains("未加引号"));
    }

    #[test]
    fn loads_bad_dialect() {
        for options in [
            ReadOptions {
                delimiter: '\n',
                quotechar: '"',
            },
            ReadOptions {
                delimiter: ',',
                quotechar: ',',
            },
            ReadOptions {
                delimiter: '；',
                quotechar: '"',
            },
        ] {
            let error = csv_error(loads("a", options));
            assert_eq!(error.line(), None);
            assert!(!error.to_string().starts_with("第 "));
        }
    }

    #[test]
    fn dumps_basic() {
        let rows = vec![vec![text("a"), text("b")], vec![text("c"), text("d")]];
        assert_eq!(dumps(&rows, WriteOptions::default()).unwrap(), "a,b\nc,d\n");
        assert_eq!(dumps(&[], WriteOptions::default()).unwrap(), "");
    }

    #[test]
    fn dumps_quoting() {
        let cases = [
            (vec![text("a,b")], "\"a,b\"\n"),
            (vec![text("a\"b")], "\"a\"\"b\"\n"),
            (vec![text("a\nb")], "\"a\nb\"\n"),
            (vec![text("a\rb")], "\"a\rb\"\n"),
            (vec![text("plain")], "plain\n"),
            (vec![text("")], "\"\"\n"),
            (vec![text("a"), text("")], "a,\n"),
            (vec![text("a"), Cell::Null], "a,\n"),
        ];
        for (row, want) in cases {
            assert_eq!(dumps(&[row], WriteOptions::default()).unwrap(), want);
        }
    }

    #[test]
    fn dumps_scalars() {
        let row = vec![
            Cell::Bool(true),
            Cell::Bool(false),
            Cell::Int(12),
            Cell::Int(-3),
            Cell::Float(1.5),
            Cell::Float(1.0),
            Cell::Float(f64::INFINITY),
            Cell::Float(f64::NEG_INFINITY),
            Cell::Float(f64::NAN),
        ];
        assert_eq!(
            dumps(&[row], WriteOptions::default()).unwrap(),
            "true,false,12,-3,1.5,1.0,inf,-inf,nan\n"
        );
    }

    #[test]
    fn dumps_float_cases() {
        let cases = [
            (1e20, "1e+20\n"),
            (1e-5, "1e-05\n"),
            (-1e20, "-1e+20\n"),
            (-1.5, "-1.5\n"),
            (0.001, "0.001\n"),
            (1e-4, "0.0001\n"),
            (1e15, "1000000000000000.0\n"),
            (-0.0, "-0.0\n"),
        ];
        for (value, want) in cases {
            assert_eq!(
                dumps(&[vec![Cell::Float(value)]], WriteOptions::default()).unwrap(),
                want
            );
        }
    }

    #[test]
    fn dumps_custom_dialect() {
        let options = WriteOptions {
            delimiter: ';',
            quotechar: '|',
            lineterminator: "\r\n".to_string(),
        };
        assert_eq!(
            dumps(&[vec![text("a;b"), text("c")]], options).unwrap(),
            "|a;b|;c\r\n"
        );
        let options = WriteOptions {
            delimiter: '；',
            quotechar: '”',
            lineterminator: "\n".to_string(),
        };
        assert_eq!(
            dumps(&[vec![text("a；b"), text("c")]], options).unwrap(),
            "”a；b”；c\n"
        );
        let options = WriteOptions {
            delimiter: ',',
            quotechar: '"',
            lineterminator: "\r".to_string(),
        };
        assert_eq!(
            dumps(&[vec![text("a")], vec![text("b")]], options).unwrap(),
            "a\rb\r"
        );
    }

    #[test]
    fn dumps_errors() {
        let error = dumps(&[Vec::new()], WriteOptions::default()).unwrap_err();
        assert_eq!(error.line(), None);
        assert!(error.message().contains("空记录"));

        let error = dumps(
            &[vec![text("a")]],
            WriteOptions {
                delimiter: ',',
                quotechar: ',',
                lineterminator: "\n".to_string(),
            },
        )
        .unwrap_err();
        assert!(error.message().contains("不能相同"));

        let error = dumps(
            &[vec![text("a")]],
            WriteOptions {
                delimiter: ',',
                quotechar: '"',
                lineterminator: "x".to_string(),
            },
        )
        .unwrap_err();
        assert!(error.message().contains("lineterminator"));

        let error = dumps(
            &[vec![text("a")]],
            WriteOptions {
                delimiter: '\n',
                quotechar: '"',
                lineterminator: "\n".to_string(),
            },
        )
        .unwrap_err();
        assert!(error.message().contains("CR 或 LF"));
    }

    #[test]
    fn dumps_round_trip() {
        let rows = vec![
            vec![text("a"), text("b")],
            vec![text("c,d"), text("e\"f")],
            vec![text("line\nbreak"), text("")],
            vec![text("")],
        ];
        let encoded = dumps(&rows, WriteOptions::default()).unwrap();
        let decoded = loads(&encoded, ReadOptions::default()).unwrap();
        assert_eq!(
            decoded,
            vec![
                vec!["a", "b"],
                vec!["c,d", "e\"f"],
                vec!["line\nbreak", ""],
                vec![""]
            ]
        );
        let cells: Vec<CellRow> = decoded
            .iter()
            .map(|row| row.iter().map(|field| Cell::Text(field.clone())).collect())
            .collect();
        assert_eq!(dumps(&cells, WriteOptions::default()).unwrap(), encoded);
    }

    #[test]
    fn file_round_trip() {
        let path = temp_path("round_trip");
        let rows = vec![
            vec![text("code"), text("name")],
            vec![text("sh600000"), text("浦发银行")],
        ];
        dump(&rows, &path, WriteOptions::default()).unwrap();
        let decoded = load(&path, ReadOptions::default()).unwrap();
        assert_eq!(
            decoded,
            vec![vec!["code", "name"], vec!["sh600000", "浦发银行"]]
        );
        assert_eq!(
            fs::read(&path).unwrap(),
            "code,name\nsh600000,浦发银行\n".as_bytes()
        );
        fs::remove_file(&path).unwrap();
    }

    #[test]
    fn file_bom() {
        let path = temp_path("bom");
        fs::write(&path, "\u{feff}a,b\n").unwrap();
        assert_eq!(
            load(&path, ReadOptions::default()).unwrap(),
            vec![vec!["a", "b"]]
        );
        fs::remove_file(&path).unwrap();
    }

    #[test]
    fn file_errors() {
        let path = temp_path("missing");
        let _ = fs::remove_file(&path);
        let error = load(&path, ReadOptions::default()).unwrap_err();
        assert!(error.to_string().contains("mpr_csv"));
        assert!(std::error::Error::source(&error).is_some());

        let path = temp_path("bad");
        fs::write(&path, "a,b\n\"c").unwrap();
        let error = load(&path, ReadOptions::default()).unwrap_err();
        assert!(matches!(
            &error,
            FileError::Csv { source, .. } if source.line() == Some(2)
        ));
        assert!(error.to_string().contains("第 2 行"));
        assert!(std::error::Error::source(&error).is_some());
        assert!(error.to_string().contains("mpr_csv"));
        fs::remove_file(&path).unwrap();
    }

    #[test]
    fn file_dump_errors() {
        let path = temp_path("missing_dir").join("out.csv");
        let error = dump(&[vec![text("a")]], &path, WriteOptions::default()).unwrap_err();
        assert!(error.to_string().contains("mpr_csv"));
        assert!(std::error::Error::source(&error).is_some());

        let path = temp_path("empty_row");
        let error = dump(&[Vec::new()], &path, WriteOptions::default()).unwrap_err();
        assert!(matches!(
            &error,
            FileError::Csv { source, .. } if source.message().contains("空记录")
        ));
        assert!(!path.exists());
    }

    #[test]
    fn into_zero_copy() {
        let data = "a,b\nc,d\n";
        let rows: Vec<Cow<'_, str>> = loads_into(
            data,
            |mut fields| Ok::<_, CsvError>(fields.remove(0)),
            IntoOptions::default(),
        )
        .unwrap();
        assert_eq!(rows[0], Cow::Borrowed("a"));
        assert_eq!(rows[1], Cow::Borrowed("c"));
    }

    #[test]
    fn into_escaped() {
        let data = "\"a\"\"b\",c\n";
        let rows: Vec<Cow<'_, str>> = loads_into(
            data,
            |mut fields| Ok::<_, CsvError>(fields.remove(0)),
            IntoOptions::default(),
        )
        .unwrap();
        assert!(matches!(&rows[0], Cow::Owned(value) if value == "a\"b"));
    }

    #[test]
    fn into_header_and_bom() {
        let data = "\u{feff}code,price\nsh,1.5\n";
        let options = IntoOptions {
            header: true,
            ..IntoOptions::default()
        };
        let rows: Vec<Cow<'_, str>> = loads_into(
            data,
            |mut fields| Ok::<_, CsvError>(fields.remove(0)),
            options,
        )
        .unwrap();
        assert_eq!(rows, vec![Cow::Borrowed("sh")]);
        assert_eq!(loads_into(data, one, options).unwrap().len(), 1);
    }

    #[test]
    fn into_empty_and_header_only() {
        assert!(
            loads_into("", one, IntoOptions::default())
                .unwrap()
                .is_empty()
        );
        let options = IntoOptions {
            header: true,
            ..IntoOptions::default()
        };
        assert!(loads_into("a,b\n", one, options).unwrap().is_empty());
    }

    #[test]
    fn into_blank_lines_and_tail() {
        let rows: Vec<Cow<'_, str>> = loads_into(
            "\n\na,b\nc,d",
            |mut fields| Ok::<_, CsvError>(fields.remove(0)),
            IntoOptions::default(),
        )
        .unwrap();
        assert_eq!(rows, vec![Cow::Borrowed("a"), Cow::Borrowed("c")]);
    }

    #[test]
    fn into_errors() {
        let error = loads_into("a,b\n\"c", one, IntoOptions::default()).unwrap_err();
        assert_eq!(error.line(), Some(2));

        let error = loads_into(
            "a\nb\n",
            |_| Err::<i32, _>("bad"),
            IntoOptions {
                header: true,
                ..IntoOptions::default()
            },
        )
        .unwrap_err();
        assert_eq!(error.line(), Some(2));
        assert!(error.message().contains("构造行对象失败"));

        let error = loads_into(
            "a",
            one,
            IntoOptions {
                delimiter: '；',
                quotechar: '"',
                header: false,
            },
        )
        .unwrap_err();
        assert!(error.message().contains("ASCII"));
    }

    #[test]
    fn load_into_file() {
        let path = temp_path("into");
        fs::write(&path, "a,b\nc,d\n").unwrap();
        let mut buffer = String::new();
        let rows: Vec<Cow<'_, str>> = load_into(
            &path,
            &mut buffer,
            |mut fields| Ok::<_, CsvError>(fields.remove(0)),
            IntoOptions::default(),
        )
        .unwrap();
        assert_eq!(rows, vec![Cow::Borrowed("a"), Cow::Borrowed("c")]);
        fs::remove_file(&path).unwrap();
    }

    #[test]
    fn load_into_errors() {
        let path = temp_path("into_missing");
        let _ = fs::remove_file(&path);
        let mut buffer = String::new();
        let error = load_into(&path, &mut buffer, one, IntoOptions::default()).unwrap_err();
        assert!(matches!(error, FileError::Io { .. }));

        let path = temp_path("into_bad");
        fs::write(&path, "a,b\n\"c").unwrap();
        let mut buffer = String::new();
        let error = load_into(&path, &mut buffer, one, IntoOptions::default()).unwrap_err();
        assert!(matches!(
            &error,
            FileError::Csv { source, .. } if source.line() == Some(2)
        ));
        assert!(error.to_string().contains("第 2 行"));
        fs::remove_file(&path).unwrap();
    }

    #[test]
    fn error_display_and_accessors() {
        let error = CsvError::at(3, "坏值");
        assert_eq!(error.line(), Some(3));
        assert_eq!(error.message(), "坏值");
        assert_eq!(error.to_string(), "第 3 行: 坏值");
    }

    #[test]
    fn options_defaults() {
        assert_eq!(
            ReadOptions::default(),
            ReadOptions {
                delimiter: ',',
                quotechar: '"'
            }
        );
        assert_eq!(
            IntoOptions::default(),
            IntoOptions {
                delimiter: ',',
                quotechar: '"',
                header: false
            }
        );
        assert_eq!(
            WriteOptions::default(),
            WriteOptions {
                delimiter: ',',
                quotechar: '"',
                lineterminator: "\n".to_string()
            }
        );
    }
}
