// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! `panshi-macros` —— `panshi` 的过程宏入口集合。
//!
//! 每个宏的实现放在同目录的独立模块里, 本文件只保留 `#[proc_macro_attribute]` /
//! `#[proc_macro]` 入口, 新增宏时按同一形态追加模块与入口。

mod cron_cache;

use proc_macro::TokenStream;

/// 把 `panshi::cache` 的按键缓存包装成属性宏; 语义见 `cron_cache` 模块文档。
#[proc_macro_attribute]
pub fn cron_cache(attr: TokenStream, item: TokenStream) -> TokenStream {
    cron_cache::expand_entry(attr, item)
}
