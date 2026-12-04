# #67 refactor: 将 flag 收拢到 mpr/flag 目录

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-12T11:17:37+01:00 |
| 关闭 | 2026-11-12T11:21:14+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/67 |

## 正文

## 背景

`flag` 的源文件目前平铺在 `mpr/` 根，和 `base/`、`core/`、`scoring/` 混在一起；应作为一个功能目录收拢，同时保持跨语言路径 `mpr::flag` / `mpr.flag` / `mpr/flag`。

## 目标

- 新建 `mpr/flag/`，把 `flag.py/.rs/.go/.hpp/.cpp/.zig`、`flag.md` 与各语言用例迁入
- Python 改为包 `mpr.flag`（`__init__.py` 门脸 + `flag.py` 实现）
- Rust 用 `#[path = "flag/flag.rs"] pub mod flag;` 保持 `mpr::flag`
- Go 包名 `flag`，C++ 命名空间 `mpr::flag`，CMake 源路径同步
- 更新根 README、mpr README、flag.md 与测试命令

## 验收

- `python -m mpr.flag.flag_test`
- `cargo test -p quant1x-mpr --lib flag`
- `go test ./mpr/flag`
- `ctest --preset release-dynamic`
- `zig test mpr/flag/flag_test.zig`

## 评论（0）
