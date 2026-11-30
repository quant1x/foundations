// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! mpr.base —— 与 Python 包 `mpr/base/` 对应的通用能力。
//!
//! 只声明已有 Rust 实现的模块; Python 独占的模块(如 `dotenv` / `environment`)
//! 不在此处出现, 语义仍以 Python 为准。

pub mod device;
pub mod globmatch;
pub mod slab;
