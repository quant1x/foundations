# #30 引入 workday 工作日规则模块

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/数据 / kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-01T00:52:17+01:00 |
| 关闭 | 2026-11-01T00:52:31+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/30 |

## 正文

mopr 的 `data/meta/workday.py` + `workday.md` 迁入, 按 foundations 口径精修。

内容: 按作息判"这天是否上班"(GLB / CN / US + 五地双休约定), 含 CN 的单休 / 大小周 /
双休历史分段; 另带默认 09:00-18:00 的工作时段 `WorkSpan` 与泛型日内区间 `TimeRange`。
不处理法定节假日与调休。

精修点:
- 许可头由 AGPL-3.0-only 改为 MIT, 与 foundations 一致;
- `Optional[...]` / `Union[...]` 收敛为 `X | None` / `X | Y`, 清掉对应 import;
- 文档串去掉 mopr 内部说法("全仓唯一口径""C3 年份截断""找死的做法"), 规则表改为
  中文代码块, `base.Region` / `base.Timestamp` 改成 `mopr.base.*`;
- `workday.md` 重写: 删掉 mopr 的 C++ / Rust / Go 对齐大表与迁移史, 补上与
  `weekend.py` / `holiday_rules.py` 的分工说明。

验证: CN 三个历史边界抽查正确(1993-06-05 周六上班 / 1994-03-05 大周周六休息 /
1996-06-08 周六休息); `ruff` 与 `text_check` 通过。

## 评论（0）
