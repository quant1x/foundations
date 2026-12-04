# #21 修复 holidays 0.106 默认英文名导致的节假日漏算

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/数据 / kind/缺陷 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-10-31T23:51:48+01:00 |
| 关闭 | 2026-10-31T23:52:10+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/21 |

## 正文

holidays 0.106 把默认语言改成了 `en_US`, 而 `_HOLIDAY_TYPES` 的键是各地区习惯的节日名
(CN/HK/MO/TW 中文、JP 日文、DJ 法文、SG 本地英文), 于是名字查不到、整年节假日被当成
未映射跳过。

2026 年实测: DJ 闭市从 7 天退化成 1 天, CN/HK/JP/MO/TW 全年 0 命中, SG 13 个名字里 5 个未命中。

处理: 新增 `_HOLIDAY_LANGUAGES` 钉住取名字的语言, `_closed_masks_of()` 传给
`country_holidays(language=...)`。

验证:
- `closed_dates_of("DJ", 2025/2026/2027)` = 9/7/8 天闭市, 交易日 252/254/252, 与 `dji.md` §六 全部一致;
- 2026 全年 19 个已登记地区的节日名, 映射表 0 未命中;
- UEMOA 八国 2025 ~ 2027 闭市/交易日与 `uemoa.md` §五 表逐格相等;
- CN 规则 vs 事实序列窗口内逐日对比, 2020 起差异仍是文档已登记的两天。

## 评论（0）
