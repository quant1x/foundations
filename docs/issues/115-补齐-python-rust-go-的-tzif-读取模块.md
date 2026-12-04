# #115 特性[data.zone]:补齐 Python/Rust/Go 的 tzif 读取模块

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-19T10:25:18+01:00 |
| 关闭 | 2026-11-19T10:26:29+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/115 |

## 正文

## 背景

`tzif` 在 C++ 与 Zig 有独立模块（标准库没有 TZif 解析），Python / Rust / Go 则直接在 `zone`
里调用 `zoneinfo` / jiff / `time`。文件词干对不齐，`tzif` 的职责在五侧也不一致。

## 需求

- 新增 `panshi/data/tzif.py`、`tzif.rs`、`tzif.go`：只做“TZif 字节 → 运行时对象”，
  解析分别委托 `zoneinfo`、jiff、`time.LoadLocationFromTZData`。
- `zone` 的加载改走 `tzif.parse` / `tzif::parse` / `Parse`；行为不变。
- C++ / Zig 的 `tzif` 保持自解析（它们的标准库没有该能力）。
- 文档：`data/README.md` 与 `zone.md` 写明五侧 `tzif` 的分工。

## 不在本次范围

- 让 Python / Rust / Go 自己实现 TZif 解析（等于重复运行时已有的能力）。
- 新增解析能力或改变语义。

## 验收

1. `python -m panshi.data.zone_test`、`cargo test -p panshi data::zone`、`go test ./panshi/data/` 全过。
2. `ruff` / `pyright`、`cargo fmt --check`、`gofmt -l` 通过。
3. 三侧 `zone` 的公开 API 与行为不变。

## 评论（0）
