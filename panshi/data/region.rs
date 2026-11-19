// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 地区码 → IANA 时区: **业务默认映射**。
//!
//! 这是业务口径, 不是 tzdb 的能力边界: 基础设施(`panshi::data::zone`)提供全量时区,
//! 哪个地区用哪个时区由业务决定。表里只收本仓库用得到的地区; 表外地区返回 `UTC` ——
//! 明确的默认值, 不在这里猜属地规则。

const DEFAULT_TIMEZONE: &str = "UTC";

/// 地区码 → IANA 时区; 只收本仓库用得到的地区。
const TIMEZONES: &[(&str, &str)] = &[
    ("CN", "Asia/Shanghai"),
    ("HK", "Asia/Hong_Kong"),
    ("MO", "Asia/Macau"),
    ("TW", "Asia/Taipei"),
    ("SG", "Asia/Singapore"),
    ("JP", "Asia/Tokyo"),
    ("US", "America/New_York"),
    ("GB", "Europe/London"),
    ("EU", "Europe/Berlin"),
    ("GH", "Africa/Accra"),
    ("DJ", "Africa/Djibouti"),
    ("SL", "Africa/Freetown"),
    // UEMOA 八国
    ("BJ", "Africa/Porto-Novo"),
    ("BF", "Africa/Ouagadougou"),
    ("CI", "Africa/Abidjan"),
    ("GW", "Africa/Bissau"),
    ("ML", "Africa/Bamako"),
    ("NE", "Africa/Niamey"),
    ("SN", "Africa/Dakar"),
    ("TG", "Africa/Lome"),
];

/// 某地区的默认时区; 未登记的返回 `UTC`。
pub fn timezone_of(iso_code: Option<&str>) -> &'static str {
    match iso_code {
        Some(code) => TIMEZONES
            .iter()
            .find(|(key, _)| *key == code)
            .map(|(_, zone)| *zone)
            .unwrap_or(DEFAULT_TIMEZONE),
        None => DEFAULT_TIMEZONE,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn maps_known_region() {
        assert_eq!(timezone_of(Some("CN")), "Asia/Shanghai");
    }

    #[test]
    fn unknown_region_falls_back() {
        assert_eq!(timezone_of(Some("DE")), "UTC");
    }

    #[test]
    fn none_falls_back() {
        assert_eq!(timezone_of(None), "UTC");
    }
}
