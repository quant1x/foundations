# crates：Rust 大型功能库

收录体积或职责足够独立、值得单 crate 的 Rust 功能库；过程宏是其中之一。与 `panshi/`、`mpr/`
平级，但只作为 Cargo 工作区成员存在 —— 本目录本身不是 crate。

## 成员

| 目录 | 包名 | 职责 |
| --- | --- | --- |
| `macros/` | `panshi-macros` | 过程宏：`#[cron_cache]`；`lib.rs` 只留入口，实现在同目录 `cron_cache.rs` |

新增成员时：建独立 `Cargo.toml`，在根 `Cargo.toml` 的 `members` 与 `[workspace.dependencies]`
登记，并按 [CONTRIBUTING.md](../CONTRIBUTING.md) §6.1 补本目录 README 与成员 README。
