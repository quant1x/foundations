# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""panshi.tool.profile 包: 多语言 CPU 火焰图与 PGO 辅助.

覆盖五门语言的采样结果, 但采集后端按平台落地:

- Linux: `perf record` + `perf script`;
- Windows: ETW (`xperf`, 需要管理员或性能日志用户权限);
- Java: JDK Flight Recorder (`jcmd` / `jfr print --json`, JDK 17+);
- Go: 任意平台都可直接读 `go test -cpuprofile` 的 pprof 产物.

渲染、解析与 PGO 参数生成只依赖标准库; 不做免提权原生采样, 也不自动修改构建系统.
"""

from __future__ import annotations

__all__: list[str] = []
