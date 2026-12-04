# #108 特性[data.zone]:Rust 同步全量时区入口与 region 拆分

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-19T09:14:33+01:00 |
| 关闭 | 2026-11-19T09:17:21+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/108 |

## 正文

## 背景

Python 侧已完成（#107）：`zone` 增加 `zones()` / `contains()`，`timezone_of` 与地区表移到
`region.py`，wheel 的 `tzdata/zones` 清单随安装落到 `<版本>/zones`。Rust 侧仍是旧形态：
只有按名取值，`timezone_of` 还留在 `zone`，也没有全量入口。

## 需求

- `panshi/data/zone.rs` 增加 `zones() -> Result<Vec<String>, ZoneError>` 与
  `contains(name) -> Result<bool, ZoneError>`；固定偏移直接为真，不触盘。
- `panshi/data/tzdb.rs` 安装时把 `tzdata/zones` 落到 `<版本>/zones`；老缓存没有清单时，
  `zones()` 退化为遍历 `tzdata/zoneinfo/`。
- 新增 `panshi/data/region.rs`（业务默认映射），把 `timezone_of` 与那张表移过去；
  `zone` 不再提供 `timezone_of`，也不再承载任何地区映射。
- `data/mod.rs` 注册 `region`；`cache/cron.rs` 的 `parse_tz` 继续走 `zone::load`，不受影响。
- 文档：`zone.md` 的路线图 / 功能表 / 两层 API / 测试 / TODO 按 Rust 落地更新。

## 不在本次范围

- Go（#106）与 C++ / Zig 的同步。
- 扩充地区表或改变"未登记返回 UTC"的业务口径。

## 验收

1. `cargo test -p panshi`：`zones` 有序、`contains` 覆盖已知 / 未知 / 固定偏移、无清单时退化扫描；
   `region` 三条映射用例。
2. `cargo fmt --check`、`cargo clippy -p panshi --all-targets -- -D warnings` 通过。
3. `zone.md` 与代码一致，Rust 行标「已落地」，Go / C++ / Zig 的缺口写清。

## 评论（0）
