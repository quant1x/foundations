// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//go:build windows

package wal

// syncDir 在 Windows 上没有等价的目录 fsync，依赖 NTFS 元数据日志。
func syncDir(string) error { return nil }
