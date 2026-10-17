# 美国(US)节假日与交易日历

总纲见 [holidays.md](holidays.md)。本文档只写美国一地的数据。

## 一、取数配置

| 项 | 值 |
| --- | --- |
| `Region` | `Region.US` |
| rili.pro `regionCode` | `usa` |
| ISO 3166-1 alpha-2 | `US` |
| holidays 库分类 | `("public", "unofficial")` |
| 时区 | `America/New_York` |
| CFETS 验证币种 | `USD` |

额外取 `unofficial` 是**为了拿到 `Good Friday`** —— 它只收录在那个分类里, 而它是
"股市休、汇市不休"的典型。只取 `public` 会漏掉。

跨 2022 ~ 2032 枚举, US 共 **30 个**节假日名(含 `(observed)` 变体与 `"; "` 拼合名)。

## 二、映射表

名字以 holidays 库为准; 与 rili.pro 叫法不同的在注释里标出原名。

### A. 汇市与股市都休 — `HolidayMask.ALL`

| holidays 库名字 | rili.pro 名字 | type |
| --- | --- | --- |
| `New Year's Day` | 同 | 9 |
| `Martin Luther King Jr. Day` | 同 | 9 |
| `Washington's Birthday` | **President's Day** | 9 |
| `Memorial Day` | 同 | 9 |
| `Juneteenth National Independence Day` | **Juneteenth** | 9 |
| `Independence Day` | 同 | 9 |
| `Labor Day` | 同 | 9 |
| `Thanksgiving Day` | **Thanksgiving** | 9 |
| `Christmas Day` | 同 | 9 |

### B. 只有汇市休, 股市照常 — `HolidayMask.FX`

| holidays 库名字 | rili.pro 名字 | type | 说明 |
| --- | --- | --- | --- |
| `Columbus Day` | 同 | 9 | 纽交所不休 |
| `Veterans Day` | 同 | 9 | 纽交所不休 |

### C. 只有股市休, 汇市照常 — `HolidayMask.EQUITY`

| holidays 库名字 | 说明 |
| --- | --- |
| `Good Friday` | 仅 `unofficial` 分类收录; rili.pro 无记录 |

### D. 两边都照常 — `HolidayMask.NONE`

纪念日 / 节日, 不算休市日:

`Easter Sunday`、`Mother's Day`、`Father's Day`、`Christmas Eve`、
`New Year's Eve`、`Groundhog Day`、`Valentine's Day`、`Saint Patrick's Day`、
`Halloween`、`Election Day`

> `Christmas Eve` 美股是**半天**(提前收盘), 不是全天休市, 按全天口径记 `NONE`。

## 三、跨年一致性

rili.pro `usa` 2022 ~ 2026 逐年实测: **每个名字的 `holiday_type` 跨年不冲突**,
因此可以固化成"名字 → 掩码"。

已知的 `name_en` 缺失: `President's Day`、`Juneteenth`、`Veterans Day`、
`US Indigenous People's Day` —— 名字存在中文字段里, 需人工核对后登记。

## 四、两口径差异

| 日子 | 汇市 CFETS | 股市 NYSE |
| --- | --- | --- |
| 哥伦布日 `10-11` | **休** | 开 |
| 退伍军人日 `11-11` | **休** | 开 |
| 耶稣受难日 `03-26` | 开 | **休** |
| 六月节补假 `06-18` | 开 | **休** |
| 圣诞补假 `12-24` | 开 | **休** |

CFETS 的 USD 休市日跟的是**银行 / 债券结算口径**, 故收哥伦布日、退伍军人日而不收
耶稣受难日。rili.pro 的 `holiday_type` 与 CFETS 同口径。

## 五、验证

基准: CFETS 官方 USD 休市日 (`~/.mopr/meta/calendar/holidays.json`)。

| 年 | 闭市(日历 / 官方) | 交易日(日历 / 官方) | 不一致 |
| --- | --- | --- | --- |
| 2026 | 10 / 10 | 251 / 251 | 0 |
| 2027 | 9 / 9 | 252 / 252 | 0 |

覆盖检查: 2022 ~ 2032 全部 30 个名字, 未覆盖 0 个, 无 warning。

## 六、本地区边界

- **rili 独有名字**(`Christmas Eve`、`Cabrini Day`、`Ulysses S. Grant Day`、
  `US Indigenous People's Day` 等)不出现在 holidays 库清单里, 不参与判定。
- **半天 / 提前收盘**不建模: `Christmas Eve`、感恩节次日为美股半天, 当前按开市算。
- **补假不采信上游**: 见总纲第三节。
