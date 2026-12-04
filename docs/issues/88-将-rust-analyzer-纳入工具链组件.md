# #88 build[rust]:将 rust-analyzer 纳入工具链组件

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-13T22:22:03+01:00 |
| 关闭 | 2026-11-13T22:22:28+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/88 |

## 正文

## 背景

编辑器自带的 rust-analyzer 固定在 0.3.3113（2026-11-08），比锁定的 rustc 1.100.0（2026-11-09）
旧一天，`proc-macro-srv` 读不了 `panshi-macros` 的 metadata，报
`invalid metadata version`。

## 目标

- 在 `rust-toolchain.toml` 的 `components` 中加入 `rust-analyzer`，由 rustup 自动安装与
  编译器同版本的 server；
- 编辑器改用 `rustup` 代理（`$CARGO_HOME/bin/rust-analyzer.exe`），随工具链切换自动解析。

## 验收

- `rustup component list --installed` 含 rust-analyzer；
- `rust-analyzer --version` 输出 1.100.0；
- `cargo test --workspace` 不受影响。

## 评论（0）
