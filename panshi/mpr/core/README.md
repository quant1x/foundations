# core：策略与算法

因子、通达信风格函数、期权与 VIX、波浪与波峰、控盘度与回测。不属于 `panshi` 的契约层。

**收什么**：策略、指标与回测代码。
**不收什么**：契约层的数据口径（`panshi/data`）、通用基础设施（`panshi/mpr/base`）。

## 文件

| 文件 | 内容 |
| --- | --- |
| `factors.py` | 因子计算（隐形价差率等） |
| `formula.py` | 通达信风格滚动函数 |
| `option.py` | 期权数据接口 |
| `power.py` | 控盘度分析与回测，产物写 `output/` |
| `vix_option.py` / `vix_stock.py` | VIX 计算（期权链 / 标的） |
| `vix_algorithm.md` | VIX 算法说明 |
| `w1.py` / `w2.py` | 左侧单调上升波峰检测 |
| `waves.py` | 波浪检测（分段、交叉验证） |

`waves_test.py`、`option_test.py`、`test-snapshot-premarket.py` 是演示脚本：绘图或联网取数后打印，
无断言，不作为验证依据。

## 子目录

| 目录 | 内容 |
| --- | --- |
| `data/` | VIX 历史样本 |
| `output/` | `power.py` 的回测产物 |

依赖 numpy / pandas / TA-Lib / matplotlib / akshare，见 `pyproject.toml` 的 `legacy` 与 `full` 可选组。
