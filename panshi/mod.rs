// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! panshi(磐石) —— 数据域基础设施, 偏数据标准化
//!
//! Rust 侧的语义与 Python spec(`panshi/`) 同名对齐, 逐项实现后再落到生产。
//! 公开路径与 Python 同形: `panshi::cache::cron::CronSchedule` ↔ `panshi.cache.cron.CronSchedule`。
//!
//! 过程宏 `#[cron_cache]` 由 `panshi-macros` 提供, 用法见 `crates/macros/README.md`。

// 过程宏展开使用 `::panshi::...` 绝对路径; 在本 crate 内部同样要能解析。
extern crate self as panshi;

pub mod cache;
pub mod data;
pub mod wal;
