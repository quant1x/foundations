# #72 fix[rust]:将 panshi-macros 调整为 dev-dependency

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-13T00:31:26+01:00 |
| 关闭 | 2026-11-13T00:32:07+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/72 |

## 正文

## 现象

`cargo check -p panshi` 报：

```text
warning: unused dependency `panshi-macros`
  --> panshi\Cargo.toml:21:1
   |
21 | panshi-macros.workspace = true
   |
   = note: `cargo::unused_dependencies` is set to `warn` by default
```

## 原因

`panshi` 的 lib 代码不引用宏，只有 `panshi/cache/store.rs` 的 `#[cfg(test)] mod macro_tests` 使用 `panshi_macros::cron_cache`；`cargo check` 的默认 target 不含测试，因此判定依赖未使用。

宏本身是给使用方直接引用的公开 API（文档写法为 `use panshi_macros::cron_cache;`），不需要 `panshi` 在库代码里引用。

## 目标

- 将 `panshi-macros` 从 `[dependencies]` 移到 `[dev-dependencies]`。
- 保留发布顺序约束：`cargo package` 对 dev-dependency 的 path 依赖同样要求 registry 存在，因此仍是先发 `panshi-macros`、再发 `panshi`。

## 验收

- `cargo check -p panshi` 无警告。
- `cargo test -p panshi` 通过。
- `cargo clippy --workspace --all-targets -- -D warnings` 通过。

## 评论（0）
