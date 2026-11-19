// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 地区码 → IANA 时区: **业务默认映射**。
//!
//! 这是业务口径，不是 tzdb 的能力边界：基础设施（`zone.zig`）提供全量时区，
//! 哪个地区用哪个时区由业务决定。表外地区返回 `UTC`。

const std = @import("std");

const pairs = .{
    .{ "CN", "Asia/Shanghai" },
    .{ "HK", "Asia/Hong_Kong" },
    .{ "MO", "Asia/Macau" },
    .{ "TW", "Asia/Taipei" },
    .{ "SG", "Asia/Singapore" },
    .{ "JP", "Asia/Tokyo" },
    .{ "US", "America/New_York" },
    .{ "GB", "Europe/London" },
    .{ "EU", "Europe/Berlin" },
    .{ "GH", "Africa/Accra" },
    .{ "DJ", "Africa/Djibouti" },
    .{ "SL", "Africa/Freetown" },
    // UEMOA 八国
    .{ "BJ", "Africa/Porto-Novo" },
    .{ "BF", "Africa/Ouagadougou" },
    .{ "CI", "Africa/Abidjan" },
    .{ "GW", "Africa/Bissau" },
    .{ "ML", "Africa/Bamako" },
    .{ "NE", "Africa/Niamey" },
    .{ "SN", "Africa/Dakar" },
    .{ "TG", "Africa/Lome" },
};

/// 某地区的默认时区；未登记的返回 `UTC`。
pub fn timezoneOf(iso_code: []const u8) []const u8 {
    inline for (pairs) |pair| {
        if (std.mem.eql(u8, iso_code, pair[0])) return pair[1];
    }
    return "UTC";
}
