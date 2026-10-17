# 新加坡(SG)节假日与交易日历

总纲见 [holidays.md](holidays.md)。本文档只写新加坡一地的数据。

## 一、取数配置

| 项 | 值 |
| --- | --- |
| `Region` | `Region.SG` |
| rili.pro `regionCode` | `singapore` |
| ISO 3166-1 alpha-2 | `SG` |
| holidays 库 subdivision | 无(该库未收录) |
| holidays 库分类 | `("public",)`(该库仅此一个分类) |
| 时区 | `Asia/Singapore` |
| CFETS 验证币种 | `SGD` |

## 二、映射表

基础名 11 条, 全部 `HolidayMask.ALL`(汇市与股市都休)。rili 给的都是 **type 1**(公众假期, 休市), 一条不少。

| holidays 库名字 | rili.pro 名字 | rili type |
| --- | --- | --- |
| `New Year's Day` | 元旦节 | 1 |
| `Chinese New Year` | 中国春节 | 1 |
| `Good Friday` | 耶稣受难日 | 1 |
| `Labour Day` | 劳动节 | 1 |
| `Vesak Day` | Vesak Day | 1 |
| `Hari Raya Puasa` | 开斋节 | 1 |
| `Hari Raya Haji` | 哈芝节 | 1 |
| `National Day` | 国庆日 | 1 |
| `Deepavali` | 屠妖节 | 1 |
| `Christmas Day` | 圣诞节 | 1 |
| `Polling Day` | —(rili 无) | — |

### `(estimated)` 后缀

伊斯兰历与佛历的三个节日(`Hari Raya Puasa` / `Hari Raya Haji` / `Vesak Day`)按推算给日期,
官方尚未公布的年份里名字括号内带后缀 `estimated`, 补假的叠加成 `observed, estimated`。
名字每年都不同, 不进静态表 —— 已登记进 `_FALLBACK_SUFFIXES`, 精确匹配未中时剥掉后缀再查基础名。

2025 年起才是定案值, 2028 及以后全部是推算值。

## 三、补假策略

**直接采信上游给的日期**(`_RECOMPUTE_OBSERVED` 未标, 即缺省 `False`)。

新加坡落在**周日**的正日补到下一个工作日, 落在**周六**的不补 —— 这一点与 US 不同:
US 会把周六正日补到前一个周五, 而 CFETS `USD` 不认那一补。SG 上游本来就不产这种条目,
2022 ~ 2032 全部补假条目无一落周五。

`(observed)` 条目与 CFETS 口径一致:

- 2026 `05-31`(周日)Vesak Day → 补假 `06-01`(周一), 官方列 ✓
- 2026 `08-09`(周日)National Day → 补假 `08-10`(周一), 官方列 ✓
- 2026 `11-08`(周日)Deepavali → 补假 `11-09`(周一), 官方列 ✓
- 2027 `02-06`、`02-07`(周六日)Chinese New Year → 补假仅 `02-08`(周一)一天, 官方列 ✓

## 四、验证

基准: CFETS 官方 `SGD` 休市日。

| 年 | 闭市(日历 / 官方) | 交易日(日历 / 官方) | 不一致 |
| --- | --- | --- | --- |
| 2025 | 9 / 9 | 252 / 252 | **0** |
| 2026 | 10 / 10 | 251 / 251 | **0** |
| 2027 | 8 / 8 | 253 / 253 | **0** |

三年「官方有/日历无」与「日历有/官方无」双向都是 0。

覆盖检查: 2022 ~ 2032 全部名字, 无遗漏。

## 五、边界

- **`Polling Day`(大选投票日)无基准**: 2022 ~ 2032 只出现两次(2023-09-01、2025-05-03),
  都落周末被剔掉, CFETS 无从验证; rili 也没收这条记录。掩码暂按 `ALL` 推定。
- **2028 及以后都是推算值**: `Hari Raya Puasa` / `Hari Raya Haji` / `Vesak Day` 的日期由上游推算,
  官方公布后可能变动; 届时以上游更新的清单为准, 不动映射表。
