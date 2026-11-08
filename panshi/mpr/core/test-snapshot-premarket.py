# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""盘前集合竞价"""

import akshare as ak  # pyright: ignore[reportMissingImports]  # 可选依赖 [full] 里的包, 手工探针脚本
stock_zh_a_hist_pre_min_em_df = ak.stock_zh_a_hist_pre_min_em(symbol="000158")
print(stock_zh_a_hist_pre_min_em_df)
