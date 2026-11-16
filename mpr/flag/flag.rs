// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! Go `flag` 包语义的命令行解析。
//!
//! 与 Python spec `mpr/flag/flag.py` 同口径: `-name` / `--name` 等价, 值写在 `=` 之后或紧跟
//! 下一个参数; 布尔 flag 省略取值即为真; 遇到第一个非 flag 参数或 `--` 即停止解析。
//!
//! ```
//! use mpr::flag::FlagSet;
//!
//! let mut fs = FlagSet::new("demo");
//! let verbose = fs.bool("v", false, "verbose");
//! let count = fs.int("count", 1, "how many");
//! fs.parse(["-v", "-count=3", "file.txt"]).unwrap();
//! assert!(verbose.get());
//! assert_eq!(count.get(), 3);
//! assert_eq!(fs.args(), ["file.txt"]);
//! ```

use std::cell::{Cell, RefCell};
use std::collections::{BTreeMap, BTreeSet};
use std::error::Error;
use std::fmt;
use std::io::{self, Write};
use std::rc::Rc;

/// 参数出错时的处理方式, 对应 Go 的 `ErrorHandling`。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ErrorHandling {
    /// 打印错误与 usage 后返回 `Err`。
    ContinueOnError,
    /// 打印错误与 usage 后退出: 帮助为 0, 解析失败为 2。
    ExitOnError,
    /// 打印错误与 usage 后 panic。
    PanicOnError,
}

/// 解析失败的原因。
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum FlagError {
    /// 参数非法; 文本已是 Go 风格的完整消息。
    Invalid(String),
    /// `-h` / `-help` 请求帮助, usage 已打印。
    Help,
}

impl fmt::Display for FlagError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Invalid(message) => f.write_str(message),
            Self::Help => f.write_str("flag: help requested"),
        }
    }
}

impl Error for FlagError {}

/// flag 取值的统一接口, 对应 Go 的 `flag.Value`。
///
/// 自定义类型实现本 trait 后交给 [`FlagSet::var`]; `set` 以 `Err(消息)` 表示取值非法。
pub trait Value {
    /// 当前值的字符串形式。
    fn string(&self) -> String;

    /// 解析并写入取值; 非法输入返回 `Err(消息)`。
    fn set(&mut self, text: &str) -> Result<(), String>;

    /// 是否布尔 flag: 为真时省略值即取 `true`, 不再消费下一个参数。
    fn is_bool_flag(&self) -> bool {
        false
    }

    /// 零值的字符串形式, 用于决定 usage 里是否打印 `(default ...)`。
    fn zero_string(&self) -> String {
        String::new()
    }

    /// usage 里未用反引号指定占位名时展示的类型名; 布尔 flag 为空串。
    fn type_name(&self) -> &'static str {
        "value"
    }

    /// 默认值是否按字符串加引号展示。
    fn quotes_default(&self) -> bool {
        false
    }
}

/// 布尔 flag 的句柄; 克隆共享同一份取值。
#[derive(Clone)]
pub struct BoolFlag(Rc<Cell<bool>>);

impl BoolFlag {
    /// 以给定初值新建句柄。
    fn new(value: bool) -> Self {
        Self(Rc::new(Cell::new(value)))
    }

    /// 当前取值。
    pub fn get(&self) -> bool {
        self.0.get()
    }
}

impl Value for BoolFlag {
    fn string(&self) -> String {
        if self.get() {
            "true".to_string()
        } else {
            "false".to_string()
        }
    }

    fn set(&mut self, text: &str) -> Result<(), String> {
        self.0.set(parse_bool(text)?);
        Ok(())
    }

    fn is_bool_flag(&self) -> bool {
        true
    }

    fn zero_string(&self) -> String {
        "false".to_string()
    }

    fn type_name(&self) -> &'static str {
        ""
    }
}

/// 字符串 flag 的句柄; 克隆共享同一份取值。
#[derive(Clone)]
pub struct StringFlag(Rc<RefCell<String>>);

impl StringFlag {
    /// 以给定初值新建句柄。
    fn new(value: String) -> Self {
        Self(Rc::new(RefCell::new(value)))
    }

    /// 当前取值。
    pub fn get(&self) -> String {
        self.0.borrow().clone()
    }
}

impl Value for StringFlag {
    fn string(&self) -> String {
        self.0.borrow().clone()
    }

    fn set(&mut self, text: &str) -> Result<(), String> {
        *self.0.borrow_mut() = text.to_string();
        Ok(())
    }

    fn type_name(&self) -> &'static str {
        "string"
    }

    fn quotes_default(&self) -> bool {
        true
    }
}

/// `int` flag 的句柄(int64 口径); 克隆共享同一份取值。
#[derive(Clone)]
pub struct IntFlag(Rc<Cell<i64>>);

impl IntFlag {
    /// 以给定初值新建句柄。
    fn new(value: i64) -> Self {
        Self(Rc::new(Cell::new(value)))
    }

    /// 当前取值。
    pub fn get(&self) -> i64 {
        self.0.get()
    }
}

impl Value for IntFlag {
    fn string(&self) -> String {
        self.0.get().to_string()
    }

    fn set(&mut self, text: &str) -> Result<(), String> {
        self.0.set(parse_int64(text)?);
        Ok(())
    }

    fn zero_string(&self) -> String {
        "0".to_string()
    }

    fn type_name(&self) -> &'static str {
        "int"
    }
}

/// `float` flag 的句柄(float64 口径); 克隆共享同一份取值。
#[derive(Clone)]
pub struct FloatFlag(Rc<Cell<f64>>);

impl FloatFlag {
    /// 以给定初值新建句柄。
    fn new(value: f64) -> Self {
        Self(Rc::new(Cell::new(value)))
    }

    /// 当前取值。
    pub fn get(&self) -> f64 {
        self.0.get()
    }
}

impl Value for FloatFlag {
    fn string(&self) -> String {
        format_float(self.0.get())
    }

    fn set(&mut self, text: &str) -> Result<(), String> {
        self.0.set(parse_float64(text)?);
        Ok(())
    }

    fn zero_string(&self) -> String {
        "0".to_string()
    }

    fn type_name(&self) -> &'static str {
        "float"
    }
}

/// 取值回调: 成功返回 `Ok(())`, 非法输入返回 `Err(消息)`。
pub type FuncCallback = dyn Fn(&str) -> Result<(), String>;

/// 把取值直接交给回调的 flag; 不保存状态, 对应 Go 的 `Func`。
#[derive(Clone)]
pub struct FuncFlag(Rc<FuncCallback>);

impl FuncFlag {
    /// 用回调构造。
    pub fn new<F>(callback: F) -> Self
    where
        F: Fn(&str) -> Result<(), String> + 'static,
    {
        Self(Rc::new(callback))
    }
}

impl Value for FuncFlag {
    fn string(&self) -> String {
        String::new()
    }

    fn set(&mut self, text: &str) -> Result<(), String> {
        (self.0)(text)
    }
}

/// 注册到 [`FlagSet`] 的一项 flag。
pub struct Flag {
    /// 名字, 不含前导横线。
    pub name: String,
    /// usage 文本; 反引号包住的词作为占位名。
    pub usage: String,
    /// 取值。
    pub value: Box<dyn Value>,
    /// 注册时的取值快照。
    pub default: String,
}

/// 一组 flag 及其解析状态, 对应 Go 的 `flag.FlagSet`。
pub struct FlagSet {
    name: String,
    error_handling: ErrorHandling,
    output: Box<dyn Write>,
    formal: BTreeMap<String, Flag>,
    actual: BTreeSet<String>,
    args: Vec<String>,
    parsed: bool,
}

impl FlagSet {
    /// 新建解析器; 默认 `ContinueOnError`, 错误输出到 stderr。
    pub fn new(name: &str) -> Self {
        Self {
            name: name.to_string(),
            error_handling: ErrorHandling::ContinueOnError,
            output: Box::new(io::stderr()),
            formal: BTreeMap::new(),
            actual: BTreeSet::new(),
            args: Vec::new(),
            parsed: false,
        }
    }

    /// 新建解析器并指定错误处理方式。
    pub fn with_error_handling(name: &str, error_handling: ErrorHandling) -> Self {
        let mut set = Self::new(name);
        set.error_handling = error_handling;
        set
    }

    /// 修改错误处理方式。
    pub fn set_error_handling(&mut self, error_handling: ErrorHandling) {
        self.error_handling = error_handling;
    }

    /// 替换错误与 usage 的输出去向。
    pub fn set_output<W: Write + 'static>(&mut self, output: W) {
        self.output = Box::new(output);
    }

    /// 解析器名, 用于 `Usage of ...:`。
    pub fn name(&self) -> &str {
        &self.name
    }

    /// 是否调用过 [`FlagSet::parse`]。
    pub fn parsed(&self) -> bool {
        self.parsed
    }

    /// 本次解析实际设置过的 flag 数。
    pub fn nflag(&self) -> usize {
        self.actual.len()
    }

    /// 解析停止后剩余的参数个数。
    pub fn narg(&self) -> usize {
        self.args.len()
    }

    /// 解析停止后剩余的参数。
    pub fn args(&self) -> &[String] {
        &self.args
    }

    /// 第 `index` 个剩余参数。
    pub fn arg(&self, index: usize) -> Option<&str> {
        self.args.get(index).map(String::as_str)
    }

    /// 注册自定义取值; 重名时 panic(对应 Python 的 `ValueError`)。
    pub fn var<V: Value + Clone + 'static>(&mut self, value: V, name: &str, usage: &str) -> V {
        if self.formal.contains_key(name) {
            let prefix = if self.name.is_empty() {
                String::new()
            } else {
                format!("{} ", self.name)
            };
            panic!("{prefix}flag redefined: {name}");
        }
        let default = value.string();
        self.formal.insert(
            name.to_string(),
            Flag {
                name: name.to_string(),
                usage: usage.to_string(),
                value: Box::new(value.clone()),
                default,
            },
        );
        value
    }

    /// 注册布尔 flag。
    pub fn bool(&mut self, name: &str, default: bool, usage: &str) -> BoolFlag {
        self.var(BoolFlag::new(default), name, usage)
    }

    /// 注册字符串 flag。
    pub fn string(&mut self, name: &str, default: &str, usage: &str) -> StringFlag {
        self.var(StringFlag::new(default.to_string()), name, usage)
    }

    /// 注册整数 flag。
    pub fn int(&mut self, name: &str, default: i64, usage: &str) -> IntFlag {
        self.var(IntFlag::new(default), name, usage)
    }

    /// 注册浮点 flag。
    pub fn float(&mut self, name: &str, default: f64, usage: &str) -> FloatFlag {
        self.var(FloatFlag::new(default), name, usage)
    }

    /// 注册回调 flag。
    pub fn func<F>(&mut self, name: &str, usage: &str, callback: F) -> FuncFlag
    where
        F: Fn(&str) -> Result<(), String> + 'static,
    {
        self.var(FuncFlag::new(callback), name, usage)
    }

    /// 按名字取已注册的 flag。
    pub fn lookup(&self, name: &str) -> Option<&Flag> {
        self.formal.get(name)
    }

    /// 按名字设置取值, 不经过命令行参数。
    pub fn set(&mut self, name: &str, value: &str) -> Result<(), FlagError> {
        {
            let flag = self
                .formal
                .get_mut(name)
                .ok_or_else(|| FlagError::Invalid(format!("no such flag -{name}")))?;
            flag.value.set(value).map_err(FlagError::Invalid)?;
        }
        self.actual.insert(name.to_string());
        Ok(())
    }

    /// 按名字升序遍历全部已注册 flag。
    pub fn visit_all(&self, mut visit: impl FnMut(&Flag)) {
        for flag in self.formal.values() {
            visit(flag);
        }
    }

    /// 按名字升序遍历本次实际设置过的 flag。
    pub fn visit(&self, mut visit: impl FnMut(&Flag)) {
        for name in &self.actual {
            if let Some(flag) = self.formal.get(name) {
                visit(flag);
            }
        }
    }

    /// 打印 `Usage of <name>:` 与全部 flag 的用法。
    pub fn usage(&mut self) {
        if self.name.is_empty() {
            let _ = writeln!(self.output, "Usage:");
        } else {
            let _ = writeln!(self.output, "Usage of {}:", self.name);
        }
        self.print_defaults();
    }

    /// 打印全部 flag 的用法, 版式与 Go `PrintDefaults` 一致。
    pub fn print_defaults(&mut self) {
        let lines: Vec<String> = self.formal.values().map(default_line).collect();
        for line in lines {
            let _ = writeln!(self.output, "{line}");
        }
    }

    /// 解析参数; 返回 `Err(FlagError::Help)` 表示请求帮助。
    pub fn parse<I, S>(&mut self, args: I) -> Result<(), FlagError>
    where
        I: IntoIterator<Item = S>,
        S: Into<String>,
    {
        self.parsed = true;
        self.args = args.into_iter().map(Into::into).collect();
        loop {
            match self.parse_one() {
                Ok(true) => continue,
                Ok(false) => return Ok(()),
                Err(err) => return self.finish(err),
            }
        }
    }

    /// 解析进程参数(跳过 `argv[0]`)。
    pub fn parse_env(&mut self) -> Result<(), FlagError> {
        self.parse(std::env::args().skip(1))
    }

    /// 按 `error_handling` 处置解析错误: 返回、退出(帮助退 0、其余退 2)或 panic。
    fn finish(&mut self, err: FlagError) -> Result<(), FlagError> {
        match self.error_handling {
            ErrorHandling::ContinueOnError => Err(err),
            ErrorHandling::ExitOnError => {
                std::process::exit(if err == FlagError::Help { 0 } else { 2 });
            }
            ErrorHandling::PanicOnError => panic!("{err}"),
        }
    }

    /// 打印错误与用法, 返回 Invalid 错误; 是否继续由 `error_handling` 决定。
    fn failf(&mut self, message: String) -> FlagError {
        let err = FlagError::Invalid(message);
        let _ = writeln!(self.output, "{err}");
        self.usage();
        err
    }

    /// 把文本写进已有 flag 的取值; 类型转换失败原样返回错误。
    fn set_value(&mut self, name: &str, value: &str) -> Result<(), String> {
        self.formal
            .get_mut(name)
            .expect("flag registered")
            .value
            .set(value)
    }

    /// 解析一个选项: 拆出名字、内联值与粘连值, 按类型写入; 返回 false 表示本词不是选项。
    fn parse_one(&mut self) -> Result<bool, FlagError> {
        if self.args.is_empty() {
            return Ok(false);
        }
        let text = self.args[0].clone();
        if text.len() < 2 || !text.starts_with('-') {
            return Ok(false);
        }

        let mut minuses = 1;
        if text.as_bytes()[1] == b'-' {
            minuses += 1;
            if text.len() == 2 {
                // `--` 终止 flag 解析
                self.args.remove(0);
                return Ok(false);
            }
        }

        let name_part = &text[minuses..];
        if name_part.is_empty() || name_part.starts_with('-') || name_part.starts_with('=') {
            return Err(self.failf(format!("bad flag syntax: {text}")));
        }
        self.args.remove(0);

        let mut name = name_part.to_string();
        let mut value = String::new();
        let mut has_value = false;
        if let Some(eq) = name.find('=')
            && eq > 0
        {
            value = name[eq + 1..].to_string();
            has_value = true;
            name.truncate(eq);
        }

        if !self.formal.contains_key(&name) {
            if name == "help" || name == "h" {
                self.usage();
                return Err(FlagError::Help);
            }
            return Err(self.failf(format!("flag provided but not defined: -{name}")));
        }

        let is_bool = self.formal[&name].value.is_bool_flag();
        if is_bool {
            if has_value {
                if let Err(message) = self.set_value(&name, &value) {
                    return Err(self.failf(format!(
                        "invalid boolean value {} for -{name}: {message}",
                        quote(&value)
                    )));
                }
            } else if let Err(message) = self.set_value(&name, "true") {
                return Err(self.failf(format!("invalid boolean flag {name}: {message}")));
            }
        } else {
            if !has_value && !self.args.is_empty() {
                value = self.args.remove(0);
                has_value = true;
            }
            if !has_value {
                return Err(self.failf(format!("flag needs an argument: -{name}")));
            }
            if let Err(message) = self.set_value(&name, &value) {
                return Err(self.failf(format!(
                    "invalid value {} for flag -{name}: {message}",
                    quote(&value)
                )));
            }
        }

        self.actual.insert(name);
        Ok(true)
    }
}

/// 取出 usage 里反引号包住的占位名, 对应 Go 的 `UnquoteUsage`。
pub fn unquote_usage(flag: &Flag) -> (String, String) {
    let usage = &flag.usage;
    if let Some(start) = usage.find('`')
        && let Some(offset) = usage[start + 1..].find('`')
    {
        let end = start + 1 + offset;
        let name = &usage[start + 1..end];
        let replaced = format!("{}{}{}", &usage[..start], name, &usage[end + 1..]);
        return (name.to_string(), replaced);
    }
    (flag.value.type_name().to_string(), usage.clone())
}

/// 拼一行帮助文本: 名字、占位符、用法, 非零默认值再追 `(default ...)`。
fn default_line(flag: &Flag) -> String {
    let mut line = format!("  -{}", flag.name);
    let (placeholder, usage) = unquote_usage(flag);
    if !placeholder.is_empty() {
        line.push(' ');
        line.push_str(&placeholder);
    }
    if line.len() <= 4 {
        line.push('\t');
    } else {
        line.push_str("\n    \t");
    }
    line.push_str(&usage.replace('\n', "\n    \t"));
    if flag.default != flag.value.zero_string() {
        if flag.value.quotes_default() {
            line.push_str(&format!(" (default {})", quote(&flag.default)));
        } else {
            line.push_str(&format!(" (default {})", flag.default));
        }
    }
    line
}

/// 给默认值加引号, 并转义反斜杠与引号。
fn quote(text: &str) -> String {
    let mut out = String::with_capacity(text.len() + 2);
    out.push('"');
    for ch in text.chars() {
        match ch {
            '\\' => out.push_str("\\\\"),
            '"' => out.push_str("\\\""),
            _ => out.push(ch),
        }
    }
    out.push('"');
    out
}

/// 统一的解析失败说明; 调用方负责补上下文。
fn parse_error() -> String {
    "parse error".to_string()
}

/// 统一的越界说明; 调用方负责补上下文。
fn range_error() -> String {
    "value out of range".to_string()
}

/// 按 `1/0`、`t/f`、`true/false`(各大小写) 解析布尔。
fn parse_bool(text: &str) -> Result<bool, String> {
    match text {
        "1" | "t" | "T" | "TRUE" | "true" | "True" => Ok(true),
        "0" | "f" | "F" | "FALSE" | "false" | "False" => Ok(false),
        _ => Err(parse_error()),
    }
}

/// 解析整数: 可选正负号、`0x`/`0o`/`0b` 前缀与下划线分隔, 越界报错。
fn parse_int64(text: &str) -> Result<i64, String> {
    let (negative, body) = match text.as_bytes().first() {
        Some(b'+') => (false, &text[1..]),
        Some(b'-') => (true, &text[1..]),
        _ => (false, text),
    };
    if body.is_empty() {
        return Err(parse_error());
    }

    let mut base: u32 = 10;
    let mut digits = body;
    let mut prefixed = false;
    if body.len() > 1 && body.starts_with('0') {
        match body.as_bytes()[1].to_ascii_lowercase() {
            b'x' => {
                base = 16;
                digits = &body[2..];
            }
            b'b' => {
                base = 2;
                digits = &body[2..];
            }
            b'o' => {
                base = 8;
                digits = &body[2..];
            }
            _ => {
                base = 8;
                digits = &body[1..];
            }
        }
        prefixed = true;
    }
    if prefixed && let Some(rest) = digits.strip_prefix('_') {
        digits = rest;
    }
    if digits.is_empty() {
        return Err(parse_error());
    }
    for ch in digits.chars() {
        if ch != '_' && ch.to_digit(base).is_none() {
            return Err(parse_error());
        }
    }
    if !valid_underscores(digits, base) {
        return Err(parse_error());
    }

    let cleaned: String = digits.chars().filter(|ch| *ch != '_').collect();
    let magnitude = u128::from_str_radix(&cleaned, base).map_err(|_| parse_error())?;
    let limit: u128 = if negative {
        1u128 << 63
    } else {
        (1u128 << 63) - 1
    };
    if magnitude > limit {
        return Err(range_error());
    }
    let value = if negative {
        (magnitude as i64).wrapping_neg()
    } else {
        magnitude as i64
    };
    Ok(value)
}

/// 解析浮点: 支持 `nan`/`inf`、十进制与带 `p` 指数的十六进制形式。
fn parse_float64(text: &str) -> Result<f64, String> {
    if text.is_empty() || text.trim() != text {
        return Err(parse_error());
    }
    let lower = text.to_ascii_lowercase();
    let (has_sign, negative, body) = match lower.as_bytes().first() {
        Some(b'+') => (true, false, &lower[1..]),
        Some(b'-') => (true, true, &lower[1..]),
        _ => (false, false, lower.as_str()),
    };
    if body == "nan" {
        if has_sign {
            return Err(parse_error());
        }
        return Ok(f64::NAN);
    }
    if body == "inf" || body == "infinity" {
        return Ok(if negative {
            f64::NEG_INFINITY
        } else {
            f64::INFINITY
        });
    }

    let value = if body.starts_with("0x") {
        let cleaned = clean_hex_float(negative, body)?;
        parse_hex_float(&cleaned)?
    } else {
        let cleaned = clean_decimal(negative, body)?;
        cleaned.parse::<f64>().map_err(|_| parse_error())?
    };
    if value.is_infinite() {
        return Err(range_error());
    }
    Ok(value)
}

/// 校验十进制写法(单个小数点、下划线位置)并去掉下划线, 交给 `f64` 解析。
fn clean_decimal(negative: bool, body: &str) -> Result<String, String> {
    let (mantissa, exponent) = match body.split_once('e') {
        Some((mantissa, exponent)) => (mantissa, Some(exponent)),
        None => (body, None),
    };
    if mantissa.is_empty() || !mantissa.chars().any(|ch| ch.is_ascii_digit()) {
        return Err(parse_error());
    }
    if mantissa.matches('.').count() > 1 {
        return Err(parse_error());
    }
    if !mantissa
        .chars()
        .all(|ch| ch.is_ascii_digit() || ch == '.' || ch == '_')
    {
        return Err(parse_error());
    }
    if !valid_underscores(mantissa, 10) {
        return Err(parse_error());
    }

    let mut cleaned = String::new();
    if negative {
        cleaned.push('-');
    }
    cleaned.push_str(&mantissa.replace('_', ""));
    if let Some(exponent) = exponent {
        let (sign, digits) = split_exponent(exponent)?;
        cleaned.push('e');
        cleaned.push_str(sign);
        cleaned.push_str(&digits.replace('_', ""));
    }
    Ok(cleaned)
}

/// 校验十六进制浮点写法并去掉下划线, 保留 `0x`/`p` 供后续解析。
fn clean_hex_float(negative: bool, body: &str) -> Result<String, String> {
    let (mantissa, exponent) = body[2..].split_once('p').ok_or_else(parse_error)?;
    if mantissa.is_empty() || !mantissa.chars().any(|ch| ch.is_ascii_hexdigit()) {
        return Err(parse_error());
    }
    if mantissa.matches('.').count() > 1 {
        return Err(parse_error());
    }
    if !mantissa
        .chars()
        .all(|ch| ch.is_ascii_hexdigit() || ch == '.' || ch == '_')
    {
        return Err(parse_error());
    }
    let mantissa = mantissa.strip_prefix('_').unwrap_or(mantissa);
    if mantissa.is_empty() || !valid_underscores(mantissa, 16) {
        return Err(parse_error());
    }
    let (sign, digits) = split_exponent(exponent)?;

    let mut cleaned = String::new();
    if negative {
        cleaned.push('-');
    }
    cleaned.push_str("0x");
    cleaned.push_str(&mantissa.replace('_', ""));
    cleaned.push('p');
    cleaned.push_str(sign);
    cleaned.push_str(&digits.replace('_', ""));
    Ok(cleaned)
}

/// 拆出指数符号与数字部分, 顺带校验数字与下划线位置。
fn split_exponent(exponent: &str) -> Result<(&str, &str), String> {
    let (sign, digits) = match exponent.as_bytes().first() {
        Some(b'+') => ("+", &exponent[1..]),
        Some(b'-') => ("-", &exponent[1..]),
        _ => ("", exponent),
    };
    if digits.is_empty()
        || !digits.chars().all(|ch| ch.is_ascii_digit() || ch == '_')
        || !valid_underscores(digits, 10)
    {
        return Err(parse_error());
    }
    Ok((sign, digits))
}

/// 下划线只许夹在两个同进制数字之间。
fn valid_underscores(text: &str, base: u32) -> bool {
    let chars: Vec<char> = text.chars().collect();
    for (index, ch) in chars.iter().enumerate() {
        if *ch != '_' {
            continue;
        }
        let prev = index.checked_sub(1).and_then(|i| chars.get(i)).copied();
        let next = chars.get(index + 1).copied();
        let ok = matches!(
            (prev, next),
            (Some(prev), Some(next))
                if prev.is_digit(base) && next.is_digit(base)
        );
        if !ok {
            return false;
        }
    }
    true
}

/// 按 `0x` 前缀的十六进制浮点求值; 指数按二进制 `p` 解释。
fn parse_hex_float(text: &str) -> Result<f64, String> {
    let (negative, body) = match text.strip_prefix('-') {
        Some(rest) => (true, rest),
        None => (false, text),
    };
    let body = body.strip_prefix("0x").ok_or_else(parse_error)?;
    let (mantissa, exponent) = body.split_once('p').ok_or_else(parse_error)?;
    let exponent: i64 = exponent.parse().map_err(|_| range_error())?;

    let (int_part, frac_part) = match mantissa.split_once('.') {
        Some((int_part, frac_part)) => (int_part, frac_part),
        None => (mantissa, ""),
    };
    let all = format!("{int_part}{frac_part}");
    let significant = all.trim_start_matches('0');
    if significant.is_empty() {
        return Ok(if negative { -0.0 } else { 0.0 });
    }

    let total = significant.len();
    let consumed = total.min(28);
    let mut value: u128 = 0;
    let mut sticky = false;
    for (index, ch) in significant.chars().enumerate() {
        let digit = ch.to_digit(16).ok_or_else(parse_error)? as u128;
        if index < consumed {
            value = value * 16 + digit;
        } else if digit != 0 {
            sticky = true;
        }
    }
    if sticky {
        value |= 1;
    }

    let shift = exponent + 4 * (total as i64 - consumed as i64) - 4 * frac_part.len() as i64;
    let scaled = if shift > 1024 {
        f64::INFINITY
    } else if shift < -1200 {
        0.0
    } else {
        (value as f64) * 2f64.powi(shift as i32)
    };
    Ok(if negative { -scaled } else { scaled })
}

/// 浮点的最短十进制写法, 与 Python 的 `repr` 去掉整数值 `.0` 后同形。
fn format_float(value: f64) -> String {
    if value.is_nan() {
        return "NaN".to_string();
    }
    if value.is_infinite() {
        return if value.is_sign_positive() {
            "+Inf".to_string()
        } else {
            "-Inf".to_string()
        };
    }
    let text = format!("{value:?}");
    if let Some((mantissa, exponent)) = text.split_once('e') {
        let exponent: i32 = exponent.parse().unwrap_or(0);
        let sign = if exponent < 0 { '-' } else { '+' };
        let mut mantissa = mantissa.to_string();
        if mantissa.ends_with(".0") {
            mantissa.truncate(mantissa.len() - 2);
        }
        return format!("{mantissa}e{sign}{:02}", exponent.abs());
    }
    text.strip_suffix(".0").unwrap_or(&text).to_string()
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::cell::RefCell;
    use std::rc::Rc;

    #[derive(Clone, Default)]
    struct Buffer(Rc<RefCell<Vec<u8>>>);

    impl Buffer {
        fn text(&self) -> String {
            String::from_utf8(self.0.borrow().clone()).unwrap()
        }
    }

    impl Write for Buffer {
        fn write(&mut self, buf: &[u8]) -> io::Result<usize> {
            self.0.borrow_mut().extend_from_slice(buf);
            Ok(buf.len())
        }

        fn flush(&mut self) -> io::Result<()> {
            Ok(())
        }
    }

    fn demo() -> FlagSet {
        FlagSet::new("demo")
    }

    fn args_of(fs: &FlagSet) -> Vec<&str> {
        fs.args().iter().map(String::as_str).collect()
    }

    fn error_case(argv: &[&str]) -> (String, String) {
        let mut fs = demo();
        let buffer = Buffer::default();
        fs.set_output(buffer.clone());
        fs.bool("v", false, "verbose");
        fs.int("n", 0, "count");
        let err = fs.parse(argv.iter().copied()).unwrap_err();
        (err.to_string(), buffer.text())
    }

    #[test]
    fn parse_basic_forms() {
        let mut fs = demo();
        let verbose = fs.bool("v", false, "verbose");
        let count = fs.int("n", 0, "count");
        let name = fs.string("s", "", "name");
        fs.parse(["-v", "-n", "3", "--s=x"]).unwrap();
        assert!(verbose.get());
        assert_eq!(count.get(), 3);
        assert_eq!(name.get(), "x");
        assert!(fs.parsed());
        assert_eq!(fs.nflag(), 3);
        assert!(fs.args().is_empty());
    }

    #[test]
    fn repeated_flag_takes_last() {
        let mut fs = demo();
        let count = fs.int("n", 0, "count");
        fs.parse(["-n=-5", "--n=7"]).unwrap();
        assert_eq!(count.get(), 7);
        assert_eq!(fs.nflag(), 1);
    }

    #[test]
    fn equals_value_may_contain_equals() {
        let mut fs = demo();
        let name = fs.string("s", "", "name");
        fs.parse(["-s=a=b"]).unwrap();
        assert_eq!(name.get(), "a=b");
        fs.parse(["-s="]).unwrap();
        assert_eq!(name.get(), "");
    }

    #[test]
    fn bool_forms() {
        let mut fs = demo();
        let verbose = fs.bool("v", false, "verbose");
        fs.parse(["-v=false", "rest"]).unwrap();
        assert!(!verbose.get());
        assert_eq!(args_of(&fs), ["rest"]);

        fs.parse(["--v=1"]).unwrap();
        assert!(verbose.get());

        fs.parse(["-v", "false"]).unwrap();
        assert!(verbose.get());
        assert_eq!(args_of(&fs), ["false"]);
    }

    #[test]
    fn non_bool_consumes_next_argument() {
        let mut fs = demo();
        let count = fs.int("n", 0, "count");
        fs.parse(["-n", "-5"]).unwrap();
        assert_eq!(count.get(), -5);
    }

    #[test]
    fn stops_at_first_positional() {
        let mut fs = demo();
        let verbose = fs.bool("v", false, "verbose");
        fs.parse(["run", "-v"]).unwrap();
        assert!(!verbose.get());
        assert_eq!(args_of(&fs), ["run", "-v"]);

        fs.parse(["-v", "--", "-v"]).unwrap();
        assert!(verbose.get());
        assert_eq!(args_of(&fs), ["-v"]);

        fs.parse(["--"]).unwrap();
        assert!(fs.args().is_empty());

        fs.parse(["-"]).unwrap();
        assert_eq!(args_of(&fs), ["-"]);

        fs.parse(["a", "b"]).unwrap();
        assert_eq!(args_of(&fs), ["a", "b"]);
        assert_eq!(fs.arg(1), Some("b"));
        assert_eq!(fs.narg(), 2);
    }

    #[test]
    fn unknown_flag_reports_and_prints_usage() {
        let (message, output) = error_case(&["-z"]);
        assert_eq!(message, "flag provided but not defined: -z");
        assert!(output.starts_with("flag provided but not defined: -z\nUsage of demo:\n"));
    }

    #[test]
    fn bad_syntax() {
        assert_eq!(error_case(&["---x"]).0, "bad flag syntax: ---x");
        assert_eq!(error_case(&["--=x"]).0, "bad flag syntax: --=x");
        assert_eq!(error_case(&["-=x"]).0, "bad flag syntax: -=x");
    }

    #[test]
    fn missing_value() {
        assert_eq!(error_case(&["-n"]).0, "flag needs an argument: -n");
    }

    #[test]
    fn negative_looks_like_flag() {
        assert_eq!(
            error_case(&["-n", "1", "-5"]).0,
            "flag provided but not defined: -5"
        );
    }

    #[test]
    fn bool_parse_error() {
        assert_eq!(
            error_case(&["-v=maybe"]).0,
            "invalid boolean value \"maybe\" for -v: parse error"
        );
    }

    #[test]
    fn help_returns_help_and_prints_usage() {
        let mut fs = demo();
        let buffer = Buffer::default();
        fs.set_output(buffer.clone());
        fs.bool("v", false, "verbose");
        assert_eq!(fs.parse(["-h"]).unwrap_err(), FlagError::Help);
        assert_eq!(buffer.text(), "Usage of demo:\n  -v\tverbose\n");

        let mut fs = demo();
        let buffer = Buffer::default();
        fs.set_output(buffer.clone());
        assert_eq!(fs.parse(["--help"]).unwrap_err(), FlagError::Help);
        assert!(buffer.text().starts_with("Usage of demo:\n"));
    }

    #[test]
    fn custom_h_overrides_help() {
        let mut fs = demo();
        let host = fs.string("h", "", "host");
        fs.parse(["-h", "example"]).unwrap();
        assert_eq!(host.get(), "example");
    }

    #[test]
    fn integer_forms() {
        for (text, expected) in [
            ("10", 10),
            ("+10", 10),
            ("-10", -10),
            ("0x10", 16),
            ("0X10", 16),
            ("0b101", 5),
            ("0o17", 15),
            ("017", 15),
            ("0", 0),
            ("0_7", 7),
            ("1_000", 1000),
            ("0x_10", 16),
        ] {
            let mut fs = demo();
            let count = fs.int("n", 0, "count");
            fs.parse([format!("-n={text}")]).unwrap();
            assert_eq!(count.get(), expected, "整数 {text}");
        }
    }

    #[test]
    fn integer_errors() {
        for text in ["", "abc", "08", "1_", "_1", "1__0", "0x"] {
            let mut fs = demo();
            let buffer = Buffer::default();
            fs.set_output(buffer.clone());
            fs.int("n", 0, "count");
            let err = fs.parse([format!("-n={text}")]).unwrap_err();
            assert_eq!(
                err.to_string(),
                format!("invalid value \"{text}\" for flag -n: parse error"),
                "非法整数 {text:?}"
            );
        }
        for text in ["9223372036854775808", "-9223372036854775809"] {
            let mut fs = demo();
            fs.set_output(Buffer::default());
            fs.int("n", 0, "count");
            let err = fs.parse([format!("-n={text}")]).unwrap_err();
            assert_eq!(
                err.to_string(),
                format!("invalid value \"{text}\" for flag -n: value out of range")
            );
        }

        let mut fs = demo();
        let count = fs.int("n", 0, "count");
        fs.parse(["-n=-9223372036854775808"]).unwrap();
        assert_eq!(count.get(), i64::MIN);
    }

    #[test]
    fn float_forms() {
        for (text, expected) in [
            ("3.5", 3.5),
            ("1e3", 1000.0),
            ("-2.25", -2.25),
            (".5", 0.5),
            ("5.", 5.0),
            ("1_0.5", 10.5),
            ("1e1_0", 1e10),
            ("0x1p-2", 0.25),
            ("0x1p0", 1.0),
            ("0x_1p0", 1.0),
            ("0x1p1_0", 1024.0),
            ("0x.8p0", 0.5),
            ("0x1.p0", 1.0),
            ("0x1.8p3", 12.0),
            ("Inf", f64::INFINITY),
            ("+Inf", f64::INFINITY),
            ("-Infinity", f64::NEG_INFINITY),
        ] {
            let mut fs = demo();
            let rate = fs.float("r", 0.0, "rate");
            fs.parse(["-r", text]).unwrap();
            assert_eq!(rate.get(), expected, "浮点 {text}");
        }

        let mut fs = demo();
        let rate = fs.float("r", 0.0, "rate");
        fs.parse(["-r=NaN"]).unwrap();
        assert!(rate.get().is_nan());
    }

    #[test]
    fn float_errors() {
        for text in [
            "", "1.2.3", "1e", " 1", "abc", "1_.5", "1._5", "1_e10", "_1.0", "1.0_", "1__0.5",
            "+NaN", "-NaN", "0x1.8", "0x1_p0", "0x1p_0", "0x1p", "0x.p0", "0x1p+", "0x1p1_",
        ] {
            let mut fs = demo();
            fs.set_output(Buffer::default());
            fs.float("r", 0.0, "rate");
            let err = fs.parse([format!("-r={text}")]).unwrap_err();
            assert_eq!(
                err.to_string(),
                format!("invalid value \"{text}\" for flag -r: parse error"),
                "非法浮点 {text:?}"
            );
        }
        for text in ["1e400", "0x1p99999"] {
            let mut fs = demo();
            fs.set_output(Buffer::default());
            fs.float("r", 0.0, "rate");
            let err = fs.parse([format!("-r={text}")]).unwrap_err();
            assert_eq!(
                err.to_string(),
                format!("invalid value \"{text}\" for flag -r: value out of range")
            );
        }
    }

    #[test]
    fn usage_layout() {
        let mut fs = demo();
        fs.bool("v", false, "verbose");
        fs.int("count", 3, "how many");
        fs.string("name", "", "who");
        fs.float("rate", 0.5, "rate `ratio`");
        fs.string("tag", "x", "tag");
        let buffer = Buffer::default();
        fs.set_output(buffer.clone());
        fs.print_defaults();
        assert_eq!(
            buffer.text(),
            concat!(
                "  -count int\n",
                "    \thow many (default 3)\n",
                "  -name string\n",
                "    \twho\n",
                "  -rate ratio\n",
                "    \trate ratio (default 0.5)\n",
                "  -tag string\n",
                "    \ttag (default \"x\")\n",
                "  -v\tverbose\n",
            )
        );
    }

    #[test]
    fn bool_default_is_shown() {
        let mut fs = demo();
        fs.bool("on", true, "enabled");
        let buffer = Buffer::default();
        fs.set_output(buffer.clone());
        fs.print_defaults();
        assert_eq!(buffer.text(), "  -on\n    \tenabled (default true)\n");
    }

    #[test]
    #[should_panic(expected = "demo flag redefined: n")]
    fn duplicate_registration_panics() {
        let mut fs = demo();
        fs.int("n", 0, "count");
        fs.string("n", "", "name");
    }

    #[test]
    fn visit_and_set() {
        let mut fs = demo();
        let count = fs.int("n", 0, "count");
        fs.bool("v", false, "verbose");
        fs.parse(["-v"]).unwrap();

        let mut visited = Vec::new();
        fs.visit(|flag| visited.push(flag.name.clone()));
        assert_eq!(visited.len(), 1);
        assert_eq!(visited[0], "v");

        let mut all = Vec::new();
        fs.visit_all(|flag| all.push(flag.name.clone()));
        assert_eq!(all, ["n", "v"]);

        fs.set("n", "7").unwrap();
        assert_eq!(count.get(), 7);
        assert_eq!(fs.nflag(), 2);
        assert_eq!(
            fs.set("x", "1").unwrap_err(),
            FlagError::Invalid("no such flag -x".to_string())
        );
    }

    #[derive(Clone)]
    struct Csv(Rc<RefCell<Vec<String>>>);

    impl Value for Csv {
        fn string(&self) -> String {
            self.0.borrow().join(",")
        }

        fn set(&mut self, text: &str) -> Result<(), String> {
            *self.0.borrow_mut() = text.split(',').map(str::to_string).collect();
            Ok(())
        }

        fn type_name(&self) -> &'static str {
            "csv"
        }
    }

    #[test]
    fn custom_value() {
        let mut fs = demo();
        let csv = fs.var(
            Csv(Rc::new(RefCell::new(Vec::new()))),
            "csv",
            "comma separated",
        );
        fs.parse(["-csv", "a,b", "-csv=c"]).unwrap();
        assert_eq!(csv.0.borrow().len(), 1);
        assert_eq!(csv.0.borrow()[0], "c");
    }

    #[test]
    fn func_callback() {
        let mut fs = demo();
        let seen = Rc::new(RefCell::new(Vec::new()));
        let sink = seen.clone();
        fs.func("f", "callback", move |text| {
            sink.borrow_mut().push(text.to_string());
            Ok(())
        });
        fs.parse(["-f", "a", "-f=b"]).unwrap();
        assert_eq!(*seen.borrow(), ["a", "b"]);
    }

    #[test]
    fn func_error_is_reported() {
        let mut fs = demo();
        fs.set_output(Buffer::default());
        fs.func("f", "callback", |_| Err("nope".to_string()));
        let err = fs.parse(["-f", "x"]).unwrap_err();
        assert_eq!(err.to_string(), "invalid value \"x\" for flag -f: nope");
    }

    #[test]
    fn default_is_a_snapshot() {
        let mut fs = demo();
        let count = fs.int("n", 0, "count");
        fs.parse(["-n", "3"]).unwrap();
        assert_eq!(count.get(), 3);
        assert_eq!(fs.lookup("n").unwrap().default, "0");
        assert_eq!(fs.lookup("n").unwrap().value.string(), "3");
    }

    #[test]
    fn unquote_usage_variants() {
        let mut fs = demo();
        fs.string("file", "", "read `path` now");
        let (placeholder, usage) = unquote_usage(fs.lookup("file").unwrap());
        assert_eq!(placeholder, "path");
        assert_eq!(usage, "read path now");

        let mut fs = demo();
        fs.string("file", "", "read `path now");
        let (placeholder, usage) = unquote_usage(fs.lookup("file").unwrap());
        assert_eq!(placeholder, "string");
        assert_eq!(usage, "read `path now");
    }

    #[test]
    fn float_format_matches_python() {
        assert_eq!(format_float(3.0), "3");
        assert_eq!(format_float(0.5), "0.5");
        assert_eq!(format_float(1e20), "1e+20");
        assert_eq!(format_float(1e-5), "1e-05");
        assert_eq!(format_float(-0.0), "-0");
        assert_eq!(format_float(f64::INFINITY), "+Inf");
        assert_eq!(format_float(f64::NEG_INFINITY), "-Inf");
        assert_eq!(format_float(f64::NAN), "NaN");
    }
}
