# #107 特性[data.zone]:zone 暴露全量时区清单，地区映射移交业务

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-19T09:10:03+01:00 |
| 关闭 | 2026-11-19T09:14:18+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/107 |

## 正文

## 背景

tzdb 已经是全量（598 个时区名），但 `zone` 只有按名取值的入口，没有"有哪些时区、某个名字在不在"的
接口；调用方只能靠猜或自己扫目录。

同时，`zone.py` 里的 `_TIMEZONES`（20 条 ISO 码 → 时区）是**业务默认映射**，不是基础设施能力：
它让 `zone` 看起来像"只支持 20 个地区"，未登记还返回 UTC，把"不知道"伪装成"知道"。基础设施只应
提供全量时区，地区怎么对应由业务决定。

## 需求

- `zone` 增加两个全量入口：
  - `zones() -> tuple[str, ...]`：当前 tzdb 的全部时区名，去重后排序；
  - `contains(name) -> bool`：名字是否可用（固定偏移如 `UTC` / `Etc/GMT±n` 直接为真，不触盘）。
- 安装 wheel 时把包内的 `tzdata/zones` 清单落到 `<版本>/zones`，作为 `zones()` 的权威来源；
  老缓存没有该文件时退化为遍历 `tzdata/zoneinfo/`。
- 新建 `panshi/data/region.py`，把 `timezone_of` 与那张表移过去，明确标注"业务默认映射"，
  行为不变（表外仍返回 UTC）；`workday` / `trading_calendar` / `holiday._api` 改从 `region` 导入。
- `zone` 不再提供 `timezone_of`，也不再承载任何地区映射。

## 不在本次范围

- Rust / Go 的同步（`zones` / `contains` / `region` 迁移另开单）。
- 扩充地区表，或改变"未登记返回 UTC"的业务口径。
- 多时区国家的主时区选择。

## 验收

1. `python -m panshi.data.zone_test` 覆盖：`zones()` 有序且含 `Asia/Shanghai`、`contains` 对
   已知/未知/固定偏移的判定、老缓存无 `zones` 文件时的退化扫描。
2. 新增 `python -m panshi.data.region_test`：已登记、未登记、`None` 三种输入。
3. `workday` / `trading_calendar` / `holiday._api` 导入与行为不变，现有用例全过。
4. `zone.md`、`data/README.md`、`workday.md` 与代码一致；Rust / Go 的现状写清楚，不留假一致。
5. `ruff` / `pyright` 无告警。

## 评论（0）
