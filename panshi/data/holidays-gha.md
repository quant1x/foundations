# 加纳(GH)节假日与交易日历

总纲见 [holidays.md](holidays.md)。本文档只写加纳一地的数据。

## 一、取数配置

| 项 | 值 |
| --- | --- |
| `Region` | `Region.GH` |
| rili.pro `regionCode` | `ghana` |
| ISO 3166-1 alpha-2 | `GH` |
| holidays 库 subdivision | 无(该库未收录) |
| holidays 库分类 | `("public",)`(该库仅此一个分类) |
| 时区 | `Africa/Accra` |
| CFETS 验证币种 | **无 `GHS`**(CFETS 未发布该币种休市日) |

**无官方基准**: CFETS 没有 `GHS`, 掩码一律按 rili 类型推定, 与 TW 同档, 未经官方核对。

## 二、映射表

18 条基础名, 全部 `HolidayMask.ALL`(汇市与股市都休)。
加纳在 rili 里**一条 type 1 都没有** —— 14 条公众假期全走 **type 2**, 即 `holiday.py`
第二节里"只读 type 1 会整片漏掉加纳"的那个坑。

| holidays 库名字 | rili.pro 名字 | rili type |
| --- | --- | --- |
| `New Year's Day` | 元旦节 | 2 |
| `Constitution Day` | 宪法日 | 2 |
| `Independence Day` | 独立日 | 2 |
| `Good Friday` | 耶稣受难日 | 2 |
| `Easter Monday` | 复活节次日/复活节星期一 | 2 |
| `Workers' Day` | 劳动节 | 2 |
| `Labour Day` | 劳动节 | 2 |
| `Founders' Day` | Founders' Day | 2 |
| `Kwame Nkrumah Memorial Day` | Kwame Nkrumah Memorial Day | 2 |
| `Founder's Day` | Kwame Nkrumah Memorial Day | 2 |
| `Republic Day` | 共和国日 | 2 |
| `Farmers' Day` | Farmer's Day | 2 |
| `Christmas Day` | 圣诞节 | 2 |
| `Boxing Day` | 节礼日 | 2 |
| `Eid-ul-Fitr` | 开斋节 | 2 |
| `Eid-ul-Adha` | Eidul-Adha | 2 |
| `Shaqq Day` | 开斋节(rili 写成连着的第二条) | 2 |
| `Public Holiday` | —(rili 无, 见 §四) | — |

### 改名: 同一套日期三个叫法

加纳这几年改了三次名, 库按年份给出不同的名字, 同一张表里都得登记:

| 日期 | 2022 ~ 2024 | 2025 | 2026 起 |
| --- | --- | --- | --- |
| `05-01` | `Workers' Day` | `Workers' Day` | `Labour Day` |
| `08-04` | `Founders' Day` | (取消) | (取消) |
| `09-21` | `Kwame Nkrumah Memorial Day` | `Founder's Day` | `Founder's Day` |

2025 起 `08-04` 的创始人纪念日与 `09-21` 的恩克鲁玛纪念日**合并成一天** `Founder's Day`。
总纲 §一要求日期推算规则一律不搬 —— 上游按年给名字, 这边只是把它们登记下来。

### `(estimated)` 后缀

三个伊斯兰历节日(`Eid-ul-Fitr` / `Shaqq Day` / `Eid-ul-Adha`)按推算给日期,
官方尚未公布的年份里名字括号内带后缀 `estimated`(2027 起)。后缀已登记在
`_FALLBACK_SUFFIXES`, 精确匹配未中时剥掉再查基础名。

## 三、与 rili 的差异(逐条已核)

没有 CFETS 可当基准, 只能拿 rili 对着看。差异分三类, 都不改掩码:

| 差异 | 实例 | 处理 |
| --- | --- | --- |
| **伊斯兰历差一天** | 2025 `Eid-ul-Adha` 库给 `06-06`(周五), rili 给 `06-07`(周六); 2026 库给 `05-27`, rili 给 `05-28` | 按 holidays 库的日期 |
| **rili 滞后** | 2025 它仍带 `08-04` Founders' Day(那年已取消), 且缺 `07-01` Republic Day | 按 holidays 库 |
| **rili 不收补假条目** | `Public Holiday` 一条都没有 | 单独处理, 见 §四 |

## 四、补假: 一律叫 `Public Holiday`

加纳也不走 ` (observed)` 后缀 —— 法定假日落周末时, 顺延那天在库里就叫 **`Public Holiday`**,
2022 ~ 2032 共 18 条。名字是固定的一个词, 直接进静态表。

- 2022 `01-01`(周六)→ `01-03`;`03-06`(周日)→ `03-07`;`05-01`(周日)→ `05-02`
- 2022 `12-25`(周日)→ `12-27`(周二)—— `12-26` 已是 Boxing Day, 顺延再推一天
- 2025 `03-30`(周日)Eid-ul-Fitr → `03-31`、`04-01`, 连休两天
- 2025 `09-21`(周日)Founder's Day → `09-22`(周一)

## 五、验证

**无 CFETS `GHS`, 拿不到官方休市日, 本节不适用。** 掩码全部是推定值, 未经官方基准核对。

参考量(供日后取得基准时核对):

| 年 | 闭市 | 交易日 |
| --- | --- | --- |
| 2025 | 15 | 246 |
| 2026 | 14 | 247 |
| 2027 | 9 | 252 |

覆盖检查: 2022 ~ 2032 全部名字(含 `estimated` 变体), 无遗漏。

## 六、边界

- **两条不知来源的 `Public Holiday`**: 2025-07-04、2026-07-03 在库里有条目,
  但推不出对应的法定假日是哪一条; 无基准可判, 暂与其他 `Public Holiday` 同口径。
- **非洲联盟日**(`05-25`, rili type 3 非公众假期)两边都不算休市, 未登记。
- **半天**不建模: 只判全天。

## 七、TODO

- 取得加纳银行(BoG)官方休市日公告后回补 §五, 校一遍掩码。
