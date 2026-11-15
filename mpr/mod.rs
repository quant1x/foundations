// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! mpr(基础库) —— 与 Python 包 `mpr` 对应的 Rust crate。
//!
//! 承载通用能力与命令行解析; 不依赖 `panshi`, 需要时由 `panshi` 通过 `quant1x-mpr` 依赖引入。
//! 语义以 Python `mpr/` 为准, 代码路径与 Python 同形: `mpr::flag::FlagSet` ↔ `mpr.flag.FlagSet`。

// flag 的源文件与 Python/Go/C++/Zig 实现同处 `mpr/flag/`; Rust 用 path 属性把它保持为
// `mpr::flag`, 避免多一层 `mpr::flag::flag`。
#[path = "flag/flag.rs"]
pub mod flag;

// argparser 的模块入口即 `mpr/argparser/mod.rs`, 与目录同形, 无需 path 属性。
pub mod argparser;
