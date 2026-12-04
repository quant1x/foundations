# #63 feat: 命令解析库 Rust 落地

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-12T09:41:35+01:00 |
| 关闭 | 2026-11-12T10:58:33+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/63 |

## 正文

## 背景

`panshi/cli/flag.py` 已作为 Go `flag` 语义的 Python spec 落地（#62）。按仓库 Python → Rust 的落地顺序，需要把同一语义在 Rust 侧逐项实现，并与 Python 用例对齐。

## 目标

- 新增 `panshi/cli/flag.rs` 与 `panshi/cli/mod.rs`，由 `panshi/mod.rs` 声明 `pub mod cli;`
- 覆盖注册/查找/遍历、解析、string/bool/int/float、自定义 `Value`、`func`、usage、错误与 help
- 解析口径与 Python 一致：`-name`/`--name`、`-name=value`/`-name value`、`--`、首个非 flag 参数停止、错误文案与退出码
- 同批更新 `panshi/cli/flag.md` 与 `panshi/cli/README.md`

## 验收

- `cargo test -p panshi --lib cli::flag` 通过
- `cargo clippy -p panshi --all-targets -- -D warnings` 通过
- `cargo fmt --all -- --check` 通过
- 用例期望值与 Python spec 的同批边界一致

## 评论（0）
