# panshi（磐石）

数据域基础设施：把"同一份数据在不同语言、不同服务里必须算出同一个结果"的口径钉成契约。
Python 是 spec，Rust 是生产主线，Go / C++ / Zig 按需对等实现，各语言跑同一批用例
（[CONTRIBUTING.md](../CONTRIBUTING.md) §2.2）。

**收什么**：与业务无关的数据口径（日历、交易日、节假日、地区码、时区）、以 WAL 为核心的崩溃安全页存储，
以及支撑工程任务的工具。
**不收什么**：取数与行情落盘、策略与因子、命令行解析与通用基础设施 —— 这些由平级的基础库
[`mpr/`](../mpr/README.md) 提供。`panshi/tool` 的项目布局与 `.env` 读取直接引用随 panshi 分发的
`mpr`，其余通用能力按需引用。

## 文件

| 文件 | 职责 |
| --- | --- |
| `__init__.py` | 包标记 |
| `mod.rs` | Rust crate 入口，声明 `cache` / `data` / `wal` 等契约模块 |

## 子目录

| 目录 | 内容 | 入口 |
| --- | --- | --- |
| `cache/` | 按 cron 表达式过期的缓存装饰器 `cron_cache`（表达式对象在 `cron.py`） | [cache/README.md](cache/README.md) |
| `data/` | 数据域契约：日历、交易日历、节假日、地区码与银行名录 | [data/README.md](data/README.md) |
| `tool/` | 工程任务工具：工单、发布，以及版权头/许可证审计/VS Code 同步/模块运行器 | [tool/README.md](tool/README.md) |
| `wal/` | WAL 页存储：缓冲池、事务、脏页写回、页校验、checkpoint 与崩溃恢复 | [wal/README.md](wal/README.md) |

## 约定

命名、目录布局、文档同批、编码与行尾见 [CONTRIBUTING.md](../CONTRIBUTING.md)；临时脚本与探针放仓库根
`temp/`，层级复刻源码结构，不入库（§3.5）。子目录一功能一目录，不在本层新增单文件模块 —— 需要扩展时
开子目录，代码进门脸 + `_api.py`（§5.5）。
