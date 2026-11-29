// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package base

import (
	"fmt"
	"os"
)

// getpagesize 便于用例注入非法返回值; 正常运行即 os.Getpagesize。
var getpagesize = os.Getpagesize

// OSPageSize 返回操作系统的内存页大小, 即页缓存的读改写粒度。
//
// 该值只用于决定一次读写覆盖几个缓存页, 不进任何持久化格式: 库的页大小由调用方显式
// 配置, 否则同一份数据在不同主机上无法互相打开。
func OSPageSize() (int, error) {
	size := getpagesize()
	if size <= 0 || size&(size-1) != 0 {
		return 0, fmt.Errorf("系统页大小异常: %d", size)
	}
	return size, nil
}
