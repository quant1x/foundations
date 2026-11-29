// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#pragma once

#include <cstddef>

namespace mpr::base::device {

    /// 操作系统的内存页大小, 即页缓存的读改写粒度。
    ///
    /// 该值只用于决定一次读写覆盖几个缓存页, **不进任何持久化格式**: 库的页大小由调用方
    /// 显式配置, 否则同一份数据在不同主机上无法互相打开。
    ///
    /// @return 页大小 (字节), 恒为 2 的幂
    /// @throws std::runtime_error 取不到系统页大小
    std::size_t os_page_size();

}// namespace mpr::base::device
