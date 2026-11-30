# labs

实验室：收纳**完整可运行的项目**（全栈应用），与 `panshi/`（数据标准化契约）、
`mpr/`（基础库）分开。这里的代码可以依赖 panshi / mpr，但不反过来污染契约层与基础库。

| 项目 | 说明 | 状态 |
| --- | --- | --- |
| [sta](sta/) | 溯源式记账引擎（Source-Traceable Accounting）：无源不入账，入账必可溯 | 可用：票据→凭证→报表/申报全链路，A0–A102 自检全绿，HTTP 接口已开 |
| [misc](misc/) | 策略与算法实验：因子、公式、期权 / VIX、波浪、控盘度 | 存量代码，按需运行 |
| [bench](bench/) | 分配器自计时基准：`slab_mt`（Zig / C11 两份实现）与 mimalloc 各用原生工具链对比 | 可用：见 [bench/README.md](bench/README.md) |
| [ext](ext/) | CPython 扩展的本地开发构建：目前只有 `slab_mt` 一份，产物落进 `mpr/base/`；发行用根目录 `setup.py` | 可用：见 [ext/slab_mt/CMakeLists.txt](ext/slab_mt/CMakeLists.txt) |

> 项目代号统一用 `sta`，不使用 finance 之类的领域词做目录名。

约定：

- 一个项目一个目录，自带 `DESIGN.md` 说明设计口径，代码与契约同目录，便于整体迁出；
- 运行入口统一 `python -m labs.<项目>.<模块>`，例如 `python -m labs.sta.validate`；
- 项目内产生的数据契约（YAML）随项目走，不放进 `docs/`；`docs/` 只放外部资料原文。
