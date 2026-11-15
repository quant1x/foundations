// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 命令行解析: Python `argparse` 的语义 + Rust `clap` 的交互。
//!
//! 语义以 `labs/argparser/*.py` 为准。公开路径即语义路径, 不做再导出:
//! `labs::argparser::spec::Argument`、`labs::argparser::error::UsageError`。
//!
//! - [`spec`] —— 参数本体: 取值、动作、数量形态、转换器、参数定义与命名空间;
//! - [`error`] —— 失败口径: 用法错误类别、帮助 / 版本控制流、相似项建议;
//! - [`parser`] —— 命令定义与解析引擎: 选项匹配、位置参数分配、子命令、校验。
//!
//! 帮助渲染 (`help`) 尚未落地, 见 `labs/argparser/argparser.md` 的路线图。

pub mod error;
pub mod parser;
pub mod spec;
