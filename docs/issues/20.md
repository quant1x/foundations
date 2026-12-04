# #20 特性[rust]:改造为 Cargo 工作区并新增 cron_cache 过程宏

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-10-31T12:24:09+01:00 |
| 关闭 | 2026-10-31T12:43:33+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/20 |

## 正文

## 背景（为什么要有它）

当前 Rust 侧是"根即 crate"的单一包：`Cargo.toml` 在仓库根，`lib.rs` 把 `panshi` / `mpr` / `labs`
三个模块塞进同一个 crate。这带来两个问题：

1. crate 名是 `quant1x-foundations`，代码路径是 `quant1x_foundations::panshi::cache::...`，
   与 Python 的 `panshi.cache...` 不同形；
2. 过程宏必须是独立 crate，单包结构下无法提供 `#[cron_cache]`。

## 需求（要什么）

1. 根 `Cargo.toml` 改为虚拟工作区，成员：`panshi`、`mpr`、`labs`、`macros`；
2. `panshi` 成为可发布 crate（crates.io 上 `panshi` 未被占用），lib 根指向 `panshi/mod.rs`，
   公开路径变为 `panshi::cache::cron::CronSchedule`；`mpr` 与 `labs` 为实验性成员，`publish = false`
   （`mpr` 名字已被 crates.io 上的 makedeb CLI 占用）；
3. 新增 `macros/`（`panshi-macros`，`proc-macro = true`），提供属性宏：
   `#[cron_cache("0 9 * * 1-5", tz = "Asia/Shanghai", maxsize = 128)]`；
4. 宏的边界写清：只支持**非泛型、同步**函数；参数需 owned 且 `Hash + Eq + Clone`；
   `async fn`、接收者方法、模式参数一律报编译错误；返回值需 `Clone`；
5. 语义与函数形态的 `cron_cache` 完全一致（写入时刻之后的下一个触发点失效）。

## 不在本次范围

- `cargo publish` 流程与 tag 联动（Python 发布工具不涉及 Cargo，本次只保证工作区可构建）；
- 泛型函数与 `async fn` 的宏支持；
- 三个 Rust crate 之间的依赖（当前无跨成员引用）。

## 验收（怎么算做完）

- `cargo test --workspace` 通过，既有 8 项用例不受影响；
- 宏用例覆盖：命中只计算一次、按参数分键、`tz` 参数生效；
- `cargo clippy --workspace --all-targets -- -D warnings` 与 `rustfmt --check` 通过；
- `python -m panshi.cache.cron_test`、`python -m panshi.cache.store_test` 不受影响；
- 布局变更同步写进 CONTRIBUTING §3.1 与 README 的目录树。

## 评论（0）
