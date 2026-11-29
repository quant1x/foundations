// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 操作系统页大小, 与 Python 侧 `mpr/base/device.py` 的 `os_page_size` 同义。
//!
//! 该值只用于决定一次读写覆盖几个缓存页, **不进任何持久化格式**: 库的页大小由调用方
//! 显式配置, 否则同一份数据在不同主机上无法互相打开。

use std::io;

/// 操作系统的内存页大小, 即页缓存的读改写粒度。
///
/// # 返回
/// 页大小(字节), 恒为 2 的幂。
///
/// # 错误
/// 当前平台不支持, 或系统返回值不是合法的 2 的幂时返回 [`io::Error`]。
#[cfg(unix)]
pub fn os_page_size() -> io::Result<usize> {
    unsafe extern "C" {
        fn getpagesize() -> i32;
    }
    // SAFETY: getpagesize 无参数、无全局副作用, 只返回当前进程的页大小。
    let size = unsafe { getpagesize() };
    validate(i64::from(size))
}

/// 操作系统的内存页大小, 即页缓存的读改写粒度。
///
/// # 返回
/// 页大小(字节), 恒为 2 的幂。
///
/// # 错误
/// 当前平台不支持, 或系统返回值不是合法的 2 的幂时返回 [`io::Error`]。
#[cfg(windows)]
pub fn os_page_size() -> io::Result<usize> {
    // SYSTEM_INFO 在 x64 上是 48 字节: 前面 8 字节后接两个指针与若干整数。
    #[repr(C)]
    struct SystemInfo {
        processor_architecture: u16,
        reserved: u16,
        page_size: u32,
        minimum_application_address: *mut core::ffi::c_void,
        maximum_application_address: *mut core::ffi::c_void,
        active_processor_mask: usize,
        number_of_processors: u32,
        processor_type: u32,
        allocation_granularity: u32,
        processor_level: u16,
        processor_revision: u16,
    }

    #[link(name = "kernel32")]
    unsafe extern "system" {
        #[allow(non_snake_case)]
        fn GetSystemInfo(info: *mut SystemInfo);
    }

    // SAFETY: SystemInfo 是 POD, 全零是合法初值; GetSystemInfo 只写入该结构。
    let mut info: SystemInfo = unsafe { std::mem::zeroed() };
    unsafe { GetSystemInfo(&mut info) };
    validate(i64::from(info.page_size))
}

/// 操作系统的内存页大小, 即页缓存的读改写粒度。
///
/// # 返回
/// 页大小(字节), 恒为 2 的幂。
///
/// # 错误
/// 当前平台不支持, 或系统返回值不是合法的 2 的幂时返回 [`io::Error`]。
#[cfg(not(any(unix, windows)))]
pub fn os_page_size() -> io::Result<usize> {
    Err(io::Error::new(
        io::ErrorKind::Unsupported,
        "当前平台不支持获取系统页大小",
    ))
}

fn validate(size: i64) -> io::Result<usize> {
    let size =
        usize::try_from(size).map_err(|_| io::Error::other(format!("系统页大小异常: {size}")))?;
    if size == 0 || !size.is_power_of_two() {
        return Err(io::Error::other(format!("系统页大小异常: {size}")));
    }
    Ok(size)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn page_size_is_sane() {
        let size = os_page_size().expect("取得页大小");
        assert!(size >= 512, "size={size}");
        assert!(size.is_power_of_two(), "size={size}");
        assert_eq!(os_page_size().unwrap(), size);
    }

    #[test]
    fn invalid_values_are_rejected() {
        assert!(validate(-1).is_err());
        assert!(validate(0).is_err());
        assert!(validate(3).is_err());
    }
}
