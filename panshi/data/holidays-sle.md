# 塞拉利昂(SL)节假日与交易日历

总纲见 [holidays.md](holidays.md)。本文档只写塞拉利昂一地的数据。

## 一、取数配置

| 项 | 值 |
| --- | --- |
| `Region` | `Region.SL` |
| rili.pro `regionCode` | `sierra-leone` |
| ISO 3166-1 alpha-2 | `SL` |
| holidays 库 subdivision | 无(该库未收录) |
| holidays 库分类 | `("public",)`(该库仅此一个分类) |
| 时区 | `Africa/Freetown` |
| holidays 库定义的周末 | `{5, 6}`(周六日, 与全局口径一致) |
| CFETS 验证币种 | **无 `SLE`**(CFETS 未发布该币种休市日) |

**无官方基准**: 掩码按 rili 类型推定, 未经官方核对。

## 二、映射表

12 条基础名, 全部 `HolidayMask.ALL`(汇市与股市都休)。rili 的塞拉利昂 **12 条全是 type 1**
(公众假期, 休市), 名字与 holidays 库基本一致, 只有 `Prophet's Birthday` 那一别名不同。

| holidays 库名字 | rili.pro 名字 | rili type |
| --- | --- | --- |
| `New Year's Day` | 元旦节 | 1 |
| `Armed Forces Day` | 建军节 | 1 |
| `International Women's Day` | 国际妇女节 | 1 |
| `Good Friday` | 耶稣受难日 | 1 |
| `Easter Monday` | 复活节次日/复活节星期一 | 1 |
| `Independence Day` | 独立日 | 1 |
| `International Worker's Day` | 劳动节 | 1 |
| `Christmas Day` | 圣诞节 | 1 |
| `Boxing Day` | 圣诞节次日/节礼日 | 1 |
| `Eid al-Fitr` | 开斋节 | 1 |
| `Eid al-Adha` | 宰牲节 | 1 |
| `Prophet's Birthday` | Maulid-un-Nabi | 1 |

### `(estimated)` 后缀

三个伊斯兰历节日(`Eid al-Fitr` / `Eid al-Adha` / `Prophet's Birthday`)2025 起的名字带
后缀 `estimated`, 补假的叠加成 `observed, estimated`。后缀二元组合已登记在
`_FALLBACK_SUFFIXES`, 精确匹配未中时剥掉再查基础名。

## 三、补假策略

**直接采信上游给的日期**(`_RECOMPUTE_OBSERVED` 未标, 即缺省 `False`)。

2022 ~ 2032 共 33 条 ` (observed)` 条目, **全部落在周一或周二**, 没有一条落在周五 ——
这一点与 US 那种"周六正日补前一个周五"的做法不同, 也与 GH 那种补假改叫 `Public Holiday`
的做法不同。所以既不必进 `_RECOMPUTE_OBSERVED`, 也不必为它加兜底名。

两个例子:

- 2025 `Eid al-Fitr` 正日 `03-30` 落周日 → 补假 `03-31`(周一)
- 2026 `Boxing Day` 正日 `12-26` 落周六 → 补假 `12-28`(周一);`Christmas Day` 那天(`12-25`)是周五, 正日照休

## 四、与 rili 的差异(逐条已核)

没有 CFETS 可当基准, 只能拿 rili 对着看。差异两类, 都不改掩码:

| 差异 | 实例 | 处理 |
| --- | --- | --- |
| **伊斯兰历差 1 天** | 2025 `Eid al-Adha` 库给 `06-06`, rili 给 `06-07`; 2025 `Prophet's Birthday` 库给 `09-04`, rili 给 `09-05` | 按 holidays 库的日期 |
| **rili 不剔周末、不认补假** | 2025 `International Women's Day` 正日 `03-08` 落周六, rili 照写 `03-08`, 日历落到补假的 `03-10` | 统一按 §三补假 + 剔周末 |

## 五、验证

**无 CFETS `SLE`, 拿不到官方休市日, 本节不适用。** 掩码全部是推定值, 未经官方基准核对。

参考量(供日后取得基准时核对):

| 年 | 闭市 | 交易日 |
| --- | --- | --- |
| 2025 | 12 | 249 |
| 2026 | 12 | 249 |
| 2027 | 12 | 249 |

逐年 12 天闭市, 2022 ~ 2032 稳定不变。

覆盖检查: 2022 ~ 2032 全部名字(含 `estimated` / `observed, estimated` 变体), 无遗漏。

## 六、边界

- **半天**不建模: 只判全天。
- **`International Women's Day`**(国际妇女节,`03-08`)是少数国家才有的法定假日,
  按上游口径算了休市; 拿到官方基准后这一条要重点复核。

## 七、TODO

- 取得塞拉利昂银行(BSL)官方休市日公告后回补 §五, 校一遍掩码。
