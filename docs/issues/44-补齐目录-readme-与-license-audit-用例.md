# #44 任务[panshi]:补齐目录 README 与 license_audit 用例

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/任务 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-04T00:45:51+01:00 |
| 关闭 | 2026-11-04T01:51:08+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/44 |

## 正文

## 背景

`panshi` 下有几处目录没有 README（`mpr/core`、`mpr/core/data`、`mpr/core/output`、`tool/git`），
`mpr/scoring/README.md` 只有一行公式，`license_audit` 没有入库用例。使用者要判断"这个目录放什么、
这些文件干什么"只能翻代码。

## 需求

- 补 `panshi/mpr/core`、`mpr/core/data`、`mpr/core/output`、`tool/git` 四份 README：目录职责与边界、
  文件清单、与上下层的引用；
- 重写 `panshi/mpr/scoring/README.md`：说明 Go 包的角色、文件职责与验证命令；
- 新增 `panshi/tool/license_audit/license_audit_test.py`：覆盖组件去重、待办落盘与 markdown 表格解析，
  离线、有断言、可 `python -m` 运行。

## 验收

- `panshi` 下每个目录都有 `README.md`；
- `python -m panshi.tool.license_audit.license_audit_test` 通过；
- `ruff check` 通过。

## 评论（1）

### 1. 2026-11-04T01:52:16+01:00 · wangfeng

已由 2fcb16c 落地: 补 mpr/core、core/data、core/output、tool/git 四份 README, 重写 scoring 的 README, 新增 license_audit 的 8 条离线用例。样本与回测产物随后移到 temp (269edbc、ddeb0b4), scripts 注释逐条拆分 (922fbd4)。
