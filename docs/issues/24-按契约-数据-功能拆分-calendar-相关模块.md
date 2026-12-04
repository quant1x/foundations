# #24 按契约/数据/功能拆分 calendar 相关模块

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/数据 / kind/任务 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-01T00:15:06+01:00 |
| 关闭 | 2026-11-01T00:17:23+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/24 |

## 正文

`trading_calendar.py` 1068 行里塞了四件事: 文档 111 行、规则数据 584 行、判定函数 218 行、
日历类 113 行。数据与功能混在一处, 改一条节假日要翻 700 行, `HolidayMask` 这种类型定义
埋在两张表中间, `_REST_DAYS` 与 `Weekend` 类分居两个文件。

按"契约 / 数据 / 功能"三层拆:

| 层 | 模块 | 内容 |
| --- | --- | --- |
| 契约 | `calendar.py` | `CalendarType` + `HolidayMask` + `Calendar` + `MarketCalendar` |
| 数据 | `holiday_rules.py`(新) | 后缀 / 分类 / 语言 / 补假策略 / 名称模式 / `_HOLIDAY_TYPES` |
| 数据 + 行为 | `weekend.py` | 星期常量 + `_REST_DAYS` + `rest_days_of()` + `Weekend` |
| 功能 | `trading_calendar.py` | 判定与推导函数 + `TradingCalendar` |

依赖单向: `calendar` ← `weekend` ← `holiday_rules` ← `trading_calendar`。

验证: DJ 2025 ~ 2027、UEMOA 三年、2026 名字覆盖率、`Weekend` 探针全部重跑; ruff(F821
能兜住搬运漏掉的未定义名)与 text_check 通过。

## 评论（0）
