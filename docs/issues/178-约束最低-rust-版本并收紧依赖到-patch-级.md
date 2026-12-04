# #178 任务[rust]:约束最低 Rust 版本并收紧依赖到 patch 级

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/任务 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-04T13:50:40+01:00 |
| 关闭 | 2026-12-04T13:51:09+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/178 |

## 正文

## 背景

`[workspace.dependencies]` 的第三方 crate 只写到 major / minor（`1`、`0.11`、`3.5`），`Cargo.lock` 又
不入库，新解析可能落到很旧的 patch，甚至锁到已被撤回的版本（`sha2 0.11.2` 就是实例）。同时
`Cargo.toml` 没有声明 `rust-version`，低于基线的工具链要到用了新 API 才报错。

## 需求

- `[workspace.package]` 增加 `rust-version = "1.100.1"`，与 `rust-toolchain.toml` 的 `channel` 同值；
  四个成员 crate 继承。
- `[workspace.dependencies]` 的第三方 crate 写全 `major.minor.patch`，下限取当前已验证版本。
- `CONTRIBUTING.md` 的 §2.1 与 §9 记录这两条口径。

## 不在本次范围

- 把 `Cargo.lock` 纳入版本控制，或把依赖改成 `=x.y.z` 精确锁定。
- 提升或降低 Rust 基线本身。

## 验收

- `cargo metadata --no-deps` 里四个包的 `rust_version` 均为 `1.100.1`。
- `cargo check --workspace`、`cargo test --workspace` 通过，无 yanked 警告。
- `CONTRIBUTING.md` 的基线表与依赖条目和新声明一致。

## 评论（1）

### 1. 2026-12-04T13:51:06+01:00 · wangfeng

已随 9334d25 落地：rust-version 1.100.1 由四个 crate 继承；第三方依赖写全 patch；cargo check/test 通过。
