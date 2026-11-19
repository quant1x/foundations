// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package data

// 地区映射的用例: 已登记、未登记与空值。这是业务口径, 与 tzdb 无关。

import "testing"

func TestTimezoneOf(t *testing.T) {
	cases := map[string]string{
		"CN": "Asia/Shanghai",
		"DE": defaultTimezone,
		"":   defaultTimezone,
	}
	for code, expected := range cases {
		if got := TimezoneOf(code); got != expected {
			t.Errorf("TimezoneOf(%q) = %q, 期望 %q", code, got, expected)
		}
	}
}
