// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package data

// 地区码 → IANA 时区: 业务默认映射。
//
// 这是业务口径, 不是 tzdb 的能力边界: 基础设施(zone.go)提供全量时区, 哪个地区用哪个时区
// 由业务决定。表里只收本仓库用得到的地区; 表外地区返回 UTC —— 明确的默认值, 不在这里猜
// 属地规则。

const defaultTimezone = "UTC"

// timezones 地区码 → IANA 时区; 只收本仓库用得到的地区。
var timezones = map[string]string{
	"CN": "Asia/Shanghai",
	"HK": "Asia/Hong_Kong",
	"MO": "Asia/Macau",
	"TW": "Asia/Taipei",
	"SG": "Asia/Singapore",
	"JP": "Asia/Tokyo",
	"US": "America/New_York",
	"GB": "Europe/London",
	"EU": "Europe/Berlin",
	"GH": "Africa/Accra",
	"DJ": "Africa/Djibouti",
	"SL": "Africa/Freetown",
	// UEMOA 八国
	"BJ": "Africa/Porto-Novo",
	"BF": "Africa/Ouagadougou",
	"CI": "Africa/Abidjan",
	"GW": "Africa/Bissau",
	"ML": "Africa/Bamako",
	"NE": "Africa/Niamey",
	"SN": "Africa/Dakar",
	"TG": "Africa/Lome",
}

// TimezoneOf 返回某地区的默认时区; 未登记的返回 UTC。
func TimezoneOf(isoCode string) string {
	if zone, ok := timezones[isoCode]; ok {
		return zone
	}
	return defaultTimezone
}
