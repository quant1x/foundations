# #58 refactor[rust]:把 mpr 收敛为 panshi 的模块

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-09T00:52:29+01:00 |
| 关闭 | 2026-11-09T00:55:46+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/58 |

## 正文

上一轮把 `panshi/mpr/Cargo.toml` 从工作区移除是对的，但把 `mod.rs` 一并删掉理解偏了。

## 本意

foundations 的 Rust 侧：除过程宏 `panshi-macros` 必须独立成 crate 外，只有 `panshi` 一个 crate。
`mpr` 位于 `panshi/` 树之下，应收敛为 `panshi` 的一个模块（`panshi::mpr`），而不是独立 crate，
也不该从 Rust 树里整个消失。

## 落地

- 恢复 `panshi/mpr/mod.rs` 作为 `panshi::mpr` 的模块根（由 `panshi/mod.rs` 用 `pub mod mpr;` 声明）。
- `panshi/mpr/Cargo.toml` 保持删除，根 `Cargo.toml` 的 `members` 不列 mpr。
- 文档同步：`CONTRIBUTING.md` §3.1 / §9、`README.md`、`panshi/mpr/README.md`、根 `Cargo.toml`
  注释，把 mpr 表述为「panshi 的模块」而非「没有 Rust crate」。

## 验收

- `cargo check --workspace --offline` 能编译 `panshi::mpr` 模块；
- `cargo metadata` 工作区成员不变（panshi / labs / panshi-macros）；
- ruff / pyright 与 Python 用例零回归。

## 评论（0）
