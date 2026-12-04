# #31 workday 改用 ISO 码作键并移除 mopr 依赖

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/数据 / kind/任务 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-01T01:00:07+01:00 |
| 关闭 | 2026-11-01T01:00:25+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/31 |

## 正文

mopr 的 workday 以 `Region` 枚举为键、以 `Timestamp` 为时间类型, 两者都来自 `mopr.base`。
panshi 侧不应引入 mopr 依赖, 且 `Region` 根本没有澳门(`MO`), 挂不上。

按方案 B 改造:

- **键**: `Region` -> ISO 3166-1 alpha-2 字符串, 空串表示"不指定地区"走兜底双休;
  未收录的码报错。去掉 `EU` / `UEMOA`(非 ISO 码), 新增 `MO` 走周六日双休。
- **时间**: `Timestamp` -> 标准库 `datetime.date` / `datetime` / `time`;
  工作日判定直接吃 `date`, 不再做时区投影。
- **时区**: `Region.timezone` -> `_TIMEZONES` 表 + `zoneinfo`, 未登记返回 `UTC`;
  新增 `timezone_of(iso_code)`。
- **健壮性**: `WorkSpan` / `is_work_time` / `TimeRange` 遇到不带时区的 `datetime`
  按该地区时区解释, 不抛 naive/aware 比较错误。
- `workday.md` 同步改口径, 并记录 `DJ` 仍按周六日、与 `weekend.py` 的 `(4, 5)` 不一致。

验证: CN 三段边界(1993-06-05 上班 / 1994-03-05 大周周六休 / 1996-06-08 双休周六休)、
兜底与 1970 前 `None`、未收录地区报错、澳门周六日双休、工作时段与 `TimeRange` 边界
均正确; 模块导入不再拉起 `mopr`; `ruff` 与 `text_check` 通过。

## 评论（0）
