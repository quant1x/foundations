// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 以 WAL 为核心的崩溃安全页存储。
//!
//! - [`format`] —— 段头、记录头、页 0 头的编解码与 CRC-32C;
//! - [`errors`] —— 与 Python 异常一一对应的错误类型;
//! - [`lock`] —— 整文件共享 / 排它锁;
//! - [`log`] —— 段追加、轮转、`fsync` 与整段回收;
//! - [`reader`] —— 只读扫描、批次聚合与撕裂定位;
//! - [`pager`] —— 数据文件、缓冲池与脏页写回;
//! - [`store`] —— 事务、分配、checkpoint 与打开即恢复。
//!
//! Python 侧的对应实现见 `panshi/wal/`, 语义对照见 `wal.md`。

pub mod errors;
pub mod format;
pub mod lock;
pub mod log;
pub mod pager;
pub mod reader;
pub mod store;
