// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package wal

import (
	"crypto/rand"
	"os"
)

// 文件与随机源统一走变量，便于用例注入失败分支；生产路径即标准库实现。
var (
	osMkdirAll  = os.MkdirAll
	osOpen      = os.Open
	osOpenFile  = os.OpenFile
	osReadFile  = os.ReadFile
	osWriteFile = os.WriteFile
	osRemove    = os.Remove
	osStat      = os.Stat
	osReadDir   = os.ReadDir

	fileRead     = (*os.File).Read
	fileReadAt   = (*os.File).ReadAt
	fileWrite    = (*os.File).Write
	fileWriteAt  = (*os.File).WriteAt
	fileSync     = (*os.File).Sync
	fileTruncate = (*os.File).Truncate
	fileStat     = (*os.File).Stat
	fileClose    = (*os.File).Close

	randRead = rand.Read

	syncDirectory = syncDir
)
