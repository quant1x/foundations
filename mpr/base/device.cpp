// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#include "mpr/base/device.h"

#ifdef _WIN32
#include <windows.h>
#else
#include <unistd.h>
#endif

#include <stdexcept>

namespace mpr::base::device {

    std::size_t os_page_size() {
#ifdef _WIN32
        SYSTEM_INFO info{};
        GetSystemInfo(&info);
        return static_cast<std::size_t>(info.dwPageSize);
#else
        const long size = sysconf(_SC_PAGESIZE);
        if (size <= 0) {
            throw std::runtime_error("无法获取系统页大小");
        }
        return static_cast<std::size_t>(size);
#endif
    }

}// namespace mpr::base::device
