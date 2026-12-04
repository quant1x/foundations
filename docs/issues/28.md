# #28 把 weekend 拆成独立模块，不与 calendar 整合

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/数据 / kind/任务 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-01T00:26:43+01:00 |
| 关闭 | 2026-11-01T00:26:54+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/28 |

## 正文

前几轮把 `weekend` 和 calendar 体系搅在了一起: 先是把作息表搬进 `weekend.py`, 又让
`trading_calendar` 反过来依赖它, 最后把文莱 / 伊朗 / 澳门直接写进了 calendar 侧的
`_REST_DAYS`。结果是"设计一个 Weekend 类"变成了"改造日历规则", 澳门的汇市交易日因此
凭空多了近百天。

拆开, 两回事:

- `weekend.py` **自成一体**: 自带作息表(周六日 / 周五六 / 文莱 / 伊朗 / 空集)与
  `Weekend` 类, 不 import 任何 calendar 侧模块;
- calendar 侧 `_REST_DAYS` 恢复为"HK + 18 个周五六", 不含文莱 / 伊朗 / 澳门;
- 两份表暂时并存, 合并留到下一步。

验证:
- 19 地区 × 2022 ~ 2032 共 209 组汇市交易日与语言修复后**逐组相等**(0 组差异);
- 澳门闭市日恢复 19 / 19 / 19;
- `Weekend` 形态: `CN`(5,6) `DJ`(4,5) `BN`(4,6) `IR`(4,) `MO`() 均正确;
- 只 import `panshi.data.weekend` 时 `sys.modules` 里没有 calendar / trading_calendar。

## 评论（0）
