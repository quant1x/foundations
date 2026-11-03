# mpr：存量代码寄放处

这里放的是**历史实现**，不是 `panshi` 的契约层：Python 的 `base/`（配置、文件、日志、时间戳、
网络、交易所适配、数值）与 `core/`（因子、波浪、期权、VIX），以及冻结的 Go 实现 `scoring/`。
新语义一律在 Python spec → Rust 生产实现这条轴线上落地（见 [CONTRIBUTING.md](../../CONTRIBUTING.md)
§2.2），不在这里扩面。

## 位置与导入

本目录由仓库顶层的 `mpr/` 整体迁入。导入前缀随之改为 `panshi.mpr.*`：

```python
from panshi.mpr.base.timestamp import Timestamp
from panshi.mpr.core import waves
```

`base/__init__.py` 是面向使用方的再导出面；`core/` 下几个 `_test.py` 是演示脚本（绘图、联网取数后
打印），无断言、无退出码判据，不作为验证依据。

## 分发边界

**只有 `base/` 随 wheel / sdist 分发**：`panshi/tool` 下移植来的工具要用它的项目布局
（`environment.py` / `filesystem.py` / `dotenv.py`），所以 `panshi.mpr.base` 进包；`core/`
（策略与样本数据）与 `scoring/`（Go）仍被 `pyproject.toml` 的 `[tool.setuptools.packages.find]`
与 `MANIFEST.in` 挡在外面。因此装发布版后 `import panshi.mpr.core` 会失败；源码树里
`pip install -e .` 全部可见，跑存量代码所需的依赖在可选组 `foundations[legacy]` 与
`foundations[full]` 里。

`base/__init__.py` 按需加载（PEP 562），只取 `panshi.mpr.base.environment` 这类子模块时不会连带
`loguru` / `numpy`。

## 其它语言

- `scoring/` 是冻结的 Go 实现，包名仍为 `scoring`，`go.mod` 的 module 名不变；
  验证用 `go build ./panshi/mpr/scoring` 与 `go test ./panshi/mpr/scoring`。
- `Cargo.toml` + `mod.rs` 是一个只有注释的 Rust 实验 crate（`publish = false`），
  作为 Cargo 工作区成员 `panshi/mpr` 保留，不含实现。

## 数据与已知问题

- `core/output/` 下的 CSV / JSON 是已入库的历史回测产物，由 `core/power.py` 生成；`core/` 下另有若干
  CSV 与 ipynb 样本，随源码保留。
- 既有断链不在本次迁移范围内：`types.py` 的 `from . import strings`、`waves_klines.ipynb` 的
  `from q1x.base import cache`、`types.md` 里指向不存在的 `base/types.py`。

## 目录

| 目录 | 内容 |
| --- | --- |
| `base/` | 通用基础设施（Python） |
| `core/` | 策略与算法、样本数据与产物（Python） |
| `scoring/` | 冻结的 Go 实现与单测 |
