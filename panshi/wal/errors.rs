// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 崩溃安全页存储的异常口径, 与 Python 侧 `panshi/wal/errors.py` 一一对应。
//!
//! Python 抛异常, Rust 返回 `Result`; 变体名对应 Python 异常名, 消息形态保持一致。

use std::fmt;
use std::io;

/// WAL/页存储的统一错误类型。
#[derive(Debug)]
pub enum WalError {
    /// 磁盘格式不兼容: magic、版本、页大小、段大小或 `store_id` 与配置不一致。
    Format(String),
    /// 数据损坏: CRC 不符、长度越界、批链断裂、页号越界或数据文件缺页。
    Corrupt(String),
    /// 请求的 LSN 早于最旧的 WAL 段。
    Purged(String),
    /// 尺寸参数非法或单条记录放不进一个段。
    Size(String),
    /// 调用顺序错误, 或 checkpoint 与写事务冲突。
    State(String),
    /// 底层 I/O 失败。
    Io(io::Error),
    /// 测试注入的崩溃点被触发。
    Injected(String),
}

impl fmt::Display for WalError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            WalError::Format(message) => write!(f, "格式错误: {message}"),
            WalError::Corrupt(message) => write!(f, "数据损坏: {message}"),
            WalError::Purged(message) => write!(f, "日志已回收: {message}"),
            WalError::Size(message) => write!(f, "尺寸非法: {message}"),
            WalError::State(message) => write!(f, "状态错误: {message}"),
            WalError::Io(error) => write!(f, "I/O 错误: {error}"),
            WalError::Injected(message) => write!(f, "注入崩溃: {message}"),
        }
    }
}

impl std::error::Error for WalError {
    fn source(&self) -> Option<&(dyn std::error::Error + 'static)> {
        match self {
            WalError::Io(error) => Some(error),
            _ => None,
        }
    }
}

impl From<io::Error> for WalError {
    fn from(error: io::Error) -> Self {
        WalError::Io(error)
    }
}

/// 本模块统一的结果类型。
pub type Result<T> = std::result::Result<T, WalError>;

#[cfg(test)]
mod tests {
    use super::*;
    use std::error::Error as _;

    #[test]
    fn display_source_and_conversion() {
        for error in [
            WalError::Format("f".to_string()),
            WalError::Corrupt("c".to_string()),
            WalError::Purged("p".to_string()),
            WalError::Size("s".to_string()),
            WalError::State("t".to_string()),
            WalError::Injected("i".to_string()),
        ] {
            assert!(!error.to_string().is_empty());
            assert!(error.source().is_none());
        }

        let io = WalError::Io(io::Error::other("x"));
        assert!(io.to_string().contains("I/O"));
        assert!(io.source().is_some());

        let converted: WalError = io::Error::other("y").into();
        assert!(matches!(converted, WalError::Io(_)));
    }
}
