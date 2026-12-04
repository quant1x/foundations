# #32 去掉 holiday_rules 与 trading_calendar 对 mopr 的依赖

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/数据 / kind/任务 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-01T01:03:38+01:00 |
| 关闭 | 2026-11-01T01:03:57+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/32 |

## 正文

`holiday_rules.py` 的唯一 mopr 依赖是 `_REGION_ISO`(`Region -> ISO`), `trading_calendar`
也还挂着 `Region`(日历入口)与 `mopr.config`(事实数据目录), 一起去掉。

- 新增 `zone.py`: ISO 3166-1 alpha-2 -> IANA 时区, `workday` 与 `trading_calendar` 共用
- `holiday_rules.py` 删 `_REGION_ISO` 与 `Region` 导入
- `trading_calendar.py` 删 `iso_of()`、`Region`、`mopr_config`; `TradingCalendar(region, years)`
  改为 `TradingCalendar(iso_code, years)`, `region` 属性改为 `iso_code`
- 事实数据目录改由 `PANSHI_META_PATH`(缺省 `~/.mopr/meta`)加 `calendar` 拼出
- `workday.py` 的时区表并入 `zone.py`, 不再各自维护

验证: `import panshi.data.trading_calendar` 不再拉起 mopr; CN / DJ / MO 2026 闭市仍
19 / 7 / 19 天; DJ 2025 ~ 2027、UEMOA 24 格、2026 名字覆盖全部通过; ruff / text_check 通过。

## 评论（0）
