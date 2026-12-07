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

// base 的 Rust 侧实现与 Python 同目录同形: `mpr::base::globmatch` ↔
// `mpr.base.globmatch`; 模块入口为 `mpr/base/mod.rs`, 与目录同形。
pub mod base;

// simd 的源文件与 Go / Zig 实现同处 `mpr/simd/`; Rust 用 path 属性把它保持为
// `mpr::simd`, 避免多一层 `mpr::simd::simd`。
#[path = "simd/simd.rs"]
pub mod simd;

// yaml 的源文件与 Python 实现同处 `mpr/yaml/`; Rust 用 path 属性把它保持为
// `mpr::yaml`, 避免多一层 `mpr::yaml::yaml`。
#[path = "yaml/yaml.rs"]
pub mod yaml;

// csv 的源文件与 Python / C++ 实现同处 `mpr/csv/`; Rust 用 path 属性把它保持为
// `mpr::csv`, 避免多一层 `mpr::csv::csv`。
#[path = "csv/csv.rs"]
pub mod csv;
