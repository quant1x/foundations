# #65 refactor: 拆分 mpr 为独立模块并重组 crates

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-12T10:43:23+01:00 |
| 关闭 | 2026-11-12T10:58:06+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/65 |

## 正文

## 背景

`mpr` 目前是 `panshi` 下的模块，`flag` 又单独放在 `panshi/cli`，基础库与契约层边界不清；过程宏 crate 也还挂在仓库根，`lib.rs` 混着实现。

## 目标

- `mpr` 独立为仓库一级模块，Python 发行名 `quant1x-mpr`、import 名 `mpr`；Rust 包名 `quant1x-mpr`、lib 名 `mpr`
- `flag` 从 `panshi/cli` 迁到 `mpr/flag.*`，删除 `panshi/cli`
- `panshi` 与 `mpr` 作为两个独立发行/发布单元；`panshi/tool` 对 `mpr.base` 的依赖显式声明
- 新建 `crates/` 收录过程宏等 Rust 大型功能库，`macros` 迁入 `crates/macros`
- 过程宏实现从 `lib.rs` 拆到 `cron_cache.rs`，`lib.rs` 只留入口
- 同步 Python 打包、Go/C++/Zig 路径与全部文档

## 验收

- Python: `python -m mpr.flag_test`、`python -m mpr.base.dotenv_test` 通过
- Rust: `cargo test --workspace`、clippy、fmt 通过
- Go: `go test ./mpr/...` 通过
- C++: `ctest --preset release-dynamic` 通过
- Zig: `zig test mpr/flag_test.zig` 通过
- 分别构建 `quant1x-mpr` 与 `panshi` 的 wheel/sdist，核对包内容与依赖

## 评论（0）
