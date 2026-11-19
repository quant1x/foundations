// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package data

// TZif 读取 —— 字节 → *time.Location。
//
// 解析交给标准库 time，这里只做"把 TZif 字节交给运行时"这一件事，与 tzif.{hpp,cpp} /
// tzif.zig（标准库没有该能力，自己解析）同名同职。

import "time"

// Parse 把 TZif 字节解析成 *time.Location。
func Parse(name string, data []byte) (*time.Location, error) {
	return time.LoadLocationFromTZData(name, data)
}
