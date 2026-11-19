// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#pragma once

#include <string>
#include <string_view>

namespace panshi::data {

    /// 某地区的默认时区; 未登记的返回 UTC。
    ///
    /// 这是**业务默认映射**, 不是 tzdb 的能力边界: 基础设施提供全量时区,
    /// 哪个地区用哪个时区由业务决定。
    std::string timezone_of(std::string_view iso_code);

}  // namespace panshi::data
