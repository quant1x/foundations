# #27 收回 weekend 对 calendar 体系的依赖

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/数据 / kind/任务 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-01T00:23:48+01:00 |
| 关闭 | 2026-11-01T00:24:00+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/27 |

## 正文

`weekend.py` 上一轮被改成了作息表的定义处, 又让 `trading_calendar` / `holiday_rules`
反过来 import 它 —— 一个查询对象成了 calendar 体系的底座, 属于越界。

收回边界, 依赖回到单向:

```
calendar ← holiday_rules ← trading_calendar ← weekend
```

- 作息表(`_REST_DAYS` / `_FRIDAY_SATURDAY_REGIONS` / 星期常量)归 `holiday_rules`
- `rest_days_of()` 归 `trading_calendar`
- `weekend.py` 只剩 `Weekend` 类, 单向依赖 `trading_calendar`

行为零变化: DJ 2025 ~ 2027 仍 9/7/8 天、UEMOA 24 格全中、2026 名字覆盖全中、
澳门闭市日仍为 23 / 25 / 25。

## 评论（0）
