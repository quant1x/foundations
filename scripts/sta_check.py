# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""统一门禁: 跑 STA 全量自检, 退出码即结果。

用法:
    python scripts/sta_check.py
CI 里直接作为一步执行, 非 0 即阻断合并。
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    """跑 labs.sta.validate, 原样回传其退出码。

    :return: 校验模块的退出码
    """
    proc = subprocess.run([sys.executable, '-m', 'labs.sta.validate'], cwd=ROOT)
    return proc.returncode


if __name__ == '__main__':
    raise SystemExit(main())
