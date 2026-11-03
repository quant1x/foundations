# output：回测产物

`panshi/mpr/core/power.py` 运行时写入的产物：

| 文件 | 内容 |
| --- | --- |
| `all_signals.csv` | 逐标的信号明细 |
| `trades.csv` | 成交记录 |
| `backtest_summary.json` | 汇总指标 |

文件已入库，用于保留一份可对照的回测结果；重跑 `power.py` 会覆盖同名文件。
