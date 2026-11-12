# panshi（磐石）

数据域基础设施：把"同一份数据在不同语言、不同服务里必须算出同一个结果"的口径钉成契约。
Python 是 spec，Rust 是生产主线，Go / C++ / Zig 按需对等实现，各语言跑同一批用例
（[CONTRIBUTING.md](../CONTRIBUTING.md) §2.2）。

**收什么**：与业务无关的数据口径（日历、交易日、节假日、地区码、时区），以及支撑这些契约的通用小工具
（命令行解析等）。
**不收什么**：取数与行情落盘（`panshi.mpr.base.cache`）、策略与因子（`panshi.mpr.core`）、会计与账套
（`labs.sta`）。这些存量代码寄放在 `panshi/mpr/`，其中 `base/` 随发行物分发（工具依赖），其余不分发，
见该目录 README。

## 文件

| 文件 | 职责 |
| --- | --- |
| `__init__.py` | 包标记 |
| `mod.rs` | Rust 侧模块骨架，语义以 Python 实现为准 |

## 子目录

| 目录 | 内容 | 入口 |
| --- | --- | --- |
| `cache/` | 按 cron 表达式过期的缓存装饰器 `cron_cache`（表达式对象在 `cron.py`） | [cache/README.md](cache/README.md) |
| `cli/` | 命令行解析：与 Go `flag` 包同形的参数解析（Python / Rust / Go / C++ / Zig） | [cli/README.md](cli/README.md) |
| `data/` | 数据域契约：日历、交易日历、节假日、地区码与银行名录 | [data/README.md](data/README.md) |
| `tool/` | 工程任务工具：工单、发布，以及版权头/许可证审计/VS Code 同步/模块运行器 | [tool/README.md](tool/README.md) |
| `mpr/` | 存量代码寄放处：基础设施、策略算法与冻结的 Go 实现（**不属于契约层**）；只有 `base/` 随发行物分发 | [mpr/README.md](mpr/README.md) |

## 约定

命名、目录布局、文档同批、编码与行尾见 [CONTRIBUTING.md](../CONTRIBUTING.md)；临时脚本与探针放仓库根
`temp/`，层级复刻源码结构，不入库（§3.5）。子目录一功能一目录，不在本层新增单文件模块 —— 需要扩展时
开子目录，代码进门脸 + `_api.py`（§5.5）。
