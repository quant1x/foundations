# #213 任务[rust]:Cargo.lock 升 serde 系三件套到 1.0.230

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-11T04:13:35+01:00 |
| 关闭 | 2026-12-11T04:14:18+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/213 |

## 正文

## 背景（为什么要有它）

`Cargo.lock` 锁着 `serde 1.0.229` / `serde_core 1.0.229` / `serde_derive 1.0.229`，这三版已被
crates.io 撤回（yanked）。`cargo` 每次构建都会提示：

```text
warning: package `serde v1.0.229` in Cargo.lock is yanked in registry `crates-io`
```

yank 之后新环境仍能按锁文件构建，但告警常驻，且后续任何一次重新解析依赖都会被动升级，
版本状态不可控。

## 需求（要什么）

1. 把 `serde` 系三件套（`serde` / `serde_core` / `serde_derive`）从 yanked 的 1.0.229
   升到当前可用的 1.0.230，只动 `Cargo.lock`，不改各 `Cargo.toml` 的约束；
2. 依赖约束保持原样：`serde_json` 仍为工作区的 `1.0.154` 段，`serde` 仍由它传递引入；
3. 验证构建期不再出现 yanked 告警。

## 不在本次范围

- 不升级 `serde_json` 及其它 crate（非必要不动锁文件）；
- 不改任何 Rust 源码与公共 API；
- 不调整 `rust-toolchain.toml` 与 `Cargo.toml` 的 `[workspace.dependencies]`。

## 验收（怎么算做完）

1. `Cargo.lock` 里 `serde` / `serde_core` / `serde_derive` 均为 1.0.230，其余条目无变化；
2. `cargo tree -i serde --workspace --target=all` 正常解析，无 yanked 告警；
3. `cargo check --workspace` 通过。

## 评论（1）

### 1. 2026-12-11T04:14:16+01:00 · wangfeng

结论：Cargo.lock 按库的惯例不入库（CONTRIBUTING §5.6 / .gitignore），本单没有可提交的仓库改动。本机锁文件已把 serde / serde_core / serde_derive 从 yanked 的 1.0.229 升到 1.0.230（serde_json 仍为 1.0.157），cargo check --workspace 通过，构建期不再出现 yanked 告警；新环境重新解析依赖同样会直接取 1.0.230。
