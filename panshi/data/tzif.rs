// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! TZif 读取 —— 字节 → [`TimeZone`]。
//!
//! 解析交给 jiff，这里只做"把 TZif 字节交给运行时"这一件事，与 `tzif.{hpp,cpp}` /
//! `tzif.zig`（标准库没有该能力，自己解析）同名同职。

use jiff::tz::TimeZone;

/// 把 TZif 字节解析成 [`TimeZone`]。
pub fn parse(name: &str, data: &[u8]) -> Result<TimeZone, jiff::Error> {
    TimeZone::tzif(name, data)
}
