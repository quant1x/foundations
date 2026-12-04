# #69 refactor: 将 core 从 mpr 迁入 labs

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-12T11:27:33+01:00 |
| 关闭 | 2026-11-12T11:29:26+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/69 |

## 正文

## 背景

`mpr/core` 是策略、因子、指标与回测代码，属于实验性质，不适合留在基础库 `mpr` 下；应归入 `labs`。

## 目标

- `git mv mpr/core labs/core`
- 导入从 `mpr.core` 改为 `labs.core`，对 `mpr.base` 的引用保持不变
- 更新 `mpr`/`labs`/`panshi` README、CONTRIBUTING、pyproject 与 MANIFEST 中的路径
- `labs` 不随发行物分发，core 仍不进 wheel/sdist

## 验收

- `python -m labs.core.option_test`（联网演示，按需）或导入检查通过
- `python -m mpr.flag.flag_test`、`python -m mpr.base.dotenv_test` 通过
- wheel/sdist 不含 `labs/core`

## 评论（0）
