# #23 为每周休息日抽象 Weekend 类

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/数据 / kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-01T00:12:01+01:00 |
| 关闭 | 2026-11-01T00:12:13+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/23 |

## 正文

`rest_days_of()` 只回答"某个 ISO 码每周休哪两天", 要"某段日子里哪些天是周末"还得
调用方自己写循环。抽象成对象:

```python
Weekend("DJ").dates(date(2026, 1, 1), date(2026, 12, 31))   # 104 天
```

- 构造参数: ISO 3166-1 alpha-2 大写码, 非法直接 `ValueError`;
- `days` 属性给 `date.weekday()` 口径的星期号(0=周一 … 6=周日);
- `dates(start, end)` 闭区间枚举, `end < start` 返回空列表;
- 规则仍只在 `trading_calendar._REST_DAYS` 一处, 本类不复制。

验证: DJ / CN / HK / SA 2026 全年均 104 天, DJ 首末为 01-02 / 12-26, CN 为 01-03 /
12-27; 非法码全部拦截; ruff 与 text_check 通过。

## 评论（0）
