# cli：命令行解析

命令行程序共用的一层参数解析。只收解析语义（flag 定义、取值、错误、usage），不收子命令分发、
shell 补全与帮助排版主题。

## 文件

| 文件 | 职责 |
| --- | --- |
| `flag.py` | Python spec：Go `flag` 语义的 `FlagSet` / `Flag` / `Value` |
| `flag.rs` | Rust 实现，与 `flag.py` 同口径 |
| `mod.rs` | Rust 模块根，声明 `pub mod flag` |
| `flag.md` | 功能清单、解析口径、测试与 TODO |
| `flag_test.py` | Python 用例，`python -m panshi.cli.flag_test` |

## 边界

- 只依赖标准库；Rust 侧不新增 crate。
- 与 `panshi/tool` 无关：工具当前仍用 argparse，迁移未排期；本目录不反向依赖工具层。
