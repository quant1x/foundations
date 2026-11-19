// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 数据域: 与业务无关的数据口径。
//!
//! 语义以 Python spec(`panshi/data/`)为准。当前落地时区契约 [`zone`] 及其数据引导
//! `tzdb`; 工作日与交易日历尚未迁入。

pub mod region;
pub(crate) mod tzdb;
pub mod tzif;
pub mod zone;
