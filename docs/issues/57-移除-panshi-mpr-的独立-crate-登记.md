# #57 fix[rust]:移除 panshi/mpr 的独立 crate 登记

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | kind/缺陷 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-09T00:42:59+01:00 |
| 关闭 | 2026-11-09T00:47:45+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/57 |

## 正文

`panshi/mpr/` 是存量代码寄放处（Python `base/` / `core/` + 冻结的 Go `scoring/`），不是独立 crate，但目录里有一份 `Cargo.toml`（crate 名 `mpr`）和一个只有注释的 `mod.rs`，并被登记为根 Cargo 工作区成员。

## 目标

- 删除 `panshi/mpr/Cargo.toml` 与 `panshi/mpr/mod.rs`（两者是一套只有注释的空壳 crate，不含实现）。
- 根 `Cargo.toml` 的 `members` 去掉 `panshi/mpr`，注释同步；`Cargo.lock` 去掉 `mpr` 条目。
- 文档同步：`CONTRIBUTING.md` §3.1、§9 与 `panshi/mpr/README.md` 的「其它语言」段不再把 mpr 描述成 Rust 实验 crate。

## 不影响

- Python 侧 `panshi.mpr.base` 随 wheel/sdist 分发不变；`panshi.mpr.core` / `scoring` 的排除规则不变。
- `panshi` / `labs` / `macros` 三个 crate 的结构与版本来源不变。

## 验收

- `cargo metadata` 的工作区成员只剩 `panshi` / `labs` / `macros`，`Cargo.lock` 无 `mpr`；
- Python 侧包发现与既有用例不回归：`python -m panshi.tool.git.issue.issue_test`、`python -m panshi.mpr.base.dotenv_test`；
- ruff / pyright 全过。

## 评论（0）
