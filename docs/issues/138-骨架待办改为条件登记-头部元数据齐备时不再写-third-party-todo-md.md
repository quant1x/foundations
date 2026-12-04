# #138 缺陷[panshi/license]:骨架待办改为条件登记,头部元数据齐备时不再写 THIRD-PARTY-TODO.md

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-29T03:30:22+01:00 |
| 关闭 | 2026-11-29T03:32:19+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/138 |

## 正文

## 背景

骨架生成时无条件登记一条待办（`TEMPLATE_TODO`：「仓库根不存在第三方声明文件：已按模板生成骨架，请补充头部说明与各组件表「版权 / 主页」列后重跑」）。头部已由模板占位符按目标仓库配置渲染，表格「版权 / 主页」列由扫描填充、缺项另有逐条待办，元数据齐备时这条待办没有对应的人工动作，却仍会写出 `THIRD-PARTY-TODO.md`。

实测：在 quant1x 仓删掉声明文件后重跑 `labs-license-audit`，头部与表格均已齐备，待办文件里只剩这一条——它要到下次重跑才消失，期间让人误以为还有未完成事项。

## 需求

把骨架生成的待办改成条件登记：仅当目标仓库的标准项目配置取不到项目名 / 版权持有人 / SPDX 时登记，文案写明缺哪几项、去哪个配置补；三项齐备时不登记，待办文件不被写出。

## 不在本次范围

- 不改占位符渲染与退化规则（`_render_template` 的缺项处理保持现状）；
- 不改归档、组件表列的其它待办来源。

## 验收

- 空目录生成骨架：`report.issues` 含一条写明缺项的待办；
- 带完整 `pyproject.toml`（name / license / authors）的目录生成骨架：`report.issues` 为空；
- `python -m panshi.tool.license.audit.audit_test`、`python -m panshi.tool.license.header.header_test` 通过；ruff / pyright 无报错。

## 评论（1）

### 1. 2026-11-29T03:32:16+01:00 · wangfeng

已随 d84646d 落地：骨架待办改为条件登记，元数据齐备时不写 THIRD-PARTY-TODO.md；新增 test_refresh_with_meta_reports_no_todo，NoticesTemplateTest 9 条与 audit_test 全过，ruff / pyright 无报错。
