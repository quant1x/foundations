# 英国(GB)节假日与交易日历

总纲见 [holidays.md](holidays.md)。本文档只写英国一地的数据。

## 一、取数配置

| 项 | 值 |
| --- | --- |
| `Region` | `Region.UK` |
| rili.pro `regionCode` | `united-kingdom` |
| ISO 3166-1 alpha-2 | `GB` |
| holidays 库 subdivision | `England` |
| holidays 库分类 | `("public",)`(该库仅此一个分类) |
| 时区 | `Europe/London` |
| CFETS 验证币种 | `GBP` |

**业务依据: `GBP` 取伦敦市场口径的银行假日。**

## 二、subdivision 是必需的

不带 subdivision 只能拿到全境共有假日, **每年会少 `Easter Monday` 与
`Late Summer Bank Holiday` 两天** —— CFETS `GBP` 三年都列这两天。

```python
_HOLIDAY_SUBDIVISIONS: Dict[str, str] = {"GB": "England"}
```

| 口径 | 2026 条目 |
| --- | --- |
| 不带 subdivision | 7 |
| `England` | 9 |

三年「官方有/日历无」与「日历有/官方无」**双向都是 0**, 即这一档与 `GBP` 完全吻合。

## 三、映射表

基础名 11 条, 全部 `HolidayMask.ALL`(汇市与股市都休)。

| holidays 库名字 | rili.pro 名字 | rili type |
| --- | --- | --- |
| `New Year's Day` | 元旦节 | 7 |
| `Good Friday` | 耶稣受难日 | 7 |
| `Easter Monday` | 复活节次日/复活节星期一 | **5**(见 §五) |
| `May Day` | 五月银行假日 | 7 |
| `Spring Bank Holiday` | 春季银行假日 | 7 |
| `Late Summer Bank Holiday` | 夏季银行假日 / 八月银行假日 | **5**(见 §五) |
| `Christmas Day` | 圣诞节 | 7 |
| `Boxing Day` | 圣诞节次日/节礼日 | 7 |
| `Coronation of Charles III` | 查尔斯三世加冕日 | 7 |
| `Platinum Jubilee of Elizabeth II` | 白金禧年庆典 | 7 |
| `State Funeral of Queen Elizabeth II` | —(rili 无) | — |

后三条是一次性假日, 只在 2022 / 2023 出现。

## 四、补假策略

**直接采信上游给的日期**(`_RECOMPUTE_OBSERVED` 未标, 即缺省 `False`)。

`(observed)` 条目与 CFETS 口径一致, 例如:

- 2026 `12-26` 落周六 → 补假 `12-28`(周一), 官方列 ✓
- 2027 `12-25` 落周六、`12-26` 落周日 → 补假 `12-27`、`12-28`, 官方均列 ✓

## 五、与 rili 的一处冲突

`holiday.py` 头部文档第二节的定义: type `7` = 银行假日(**休市**, 英国靠这个);
type `5` = 区域假期(**不休**)。

rili 给 `Easter Monday` 与 `Late Summer Bank Holiday` 标的是 **5**, 按其口径不算休市;
但 **CFETS `GBP` 三年都把它们列为休市日**。

**以 CFETS 为准**(总纲 §一: CFETS 是官方基准), 故这两条掩码置 `ALL`。

## 六、验证

基准: CFETS 官方 `GBP` 休市日。

| 年 | 闭市(日历 / 官方) | 交易日(日历 / 官方) | 不一致 |
| --- | --- | --- | --- |
| 2025 | 8 / 8 | 253 / 253 | **0** |
| 2026 | 8 / 8 | 253 / 253 | **0** |
| 2027 | 8 / 8 | 253 / 253 | **0** |

覆盖检查: 2022 ~ 2032 全部名字, 无遗漏。

## 七、边界

- **半天**不建模: 平安夜、新年前夜为半天(提前收盘), 当前按全天开市算。
- 一次性假日(2022 / 2023)无 CFETS 数据可验, 掩码按"是银行假日"推定。
