// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! mpr(基础库) —— 与 Python 包 `mpr` 对应的 Rust crate。
//!
//! 承载通用能力与命令行解析; 不依赖 `panshi`, 需要时由 `panshi` 通过 `quant1x-mpr` 依赖引入。
//! 语义以 Python `mpr/` 为准, 代码路径与 Python 同形: `mpr::flag::FlagSet` ↔ `mpr.flag.FlagSet`。

pub mod flag;
