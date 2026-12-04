# #137 缺陷[panshi/license]:合规骨架按目标项目填充项目信息,并订正本仓 LICENSE 版权人

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-29T03:16:55+01:00 |
| 关闭 | 2026-11-29T03:22:20+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/137 |

## 正文

## 背景

`panshi.tool.license.audit` 在目标仓库缺 `THIRD-PARTY-NOTICES.md` 时，按同目录的 `notices-template.md` 生成骨架。该模板实为本仓自己那份声明文件的副本，头部与正文写死了本仓信息：

- 第 4 行「panshi 本体版权与许可见根 `LICENSE`（Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>，MIT）」——项目名与版权行被带进每一个生成结果，对被生成的仓库全是错的；
- 第 53 / 77 / 81 行断言「本仓 `conanfile.py` / `go.mod` / `pom.xml` 当前状态」，第 110 行给出「python 17 + rust 39 = 56 个组件目录」的归档数量，同样只对本仓为真。

另：本仓根 `LICENSE` 的版权行是 `Copyright (c) 2026 王布衣`，与 `pyproject.toml` 的 `[project].authors`（Quant1X <wangfengxy@sina.cn>）不一致。

## 需求

1. 本仓根 `LICENSE` 的版权行与 `pyproject.toml` 的 `[project].authors` 对齐；
2. `notices-template.md` 的目标项目信息改为占位符（项目名 / 版权持有人 / SPDX），由 `write_template()` 从目标仓库的标准项目配置解析后填充；解析不到时退化为中性表述，仍由既有生成待办提示人工补充；
3. 模板里「本仓……」式断言改成条件表述，不携带本仓的具体状态。

## 不在本次范围

- 不改 `refresh()` 的围栏替换逻辑，围栏外正文仍一律人工维护；
- 不新增「分发形态」等新小节（另行讨论）；
- 不改其他仓库已生成的 `THIRD-PARTY-NOTICES.md`。

## 验收

- `python -m panshi.tool.license.audit.audit_test` 全部通过；新增用例覆盖「有标准项目配置时占位符被替换」与「无任何配置时生成中性骨架」两条路径；
- 在只含 `pyproject.toml` 的临时目录执行骨架生成，产物头部出现该配置里的项目名、版权持有人与 SPDX，且全文不含 `panshi`；
- `LICENSE` 版权行与 `pyproject.toml` 的 `authors` 一致。

## 评论（1）

### 1. 2026-11-29T03:22:15+01:00 · wangfeng

已随 4f8e39e 落地：audit_test（8 条骨架用例含 3 条新增）与 header_test 通过，ruff / pyright 无报错；用本仓 pyproject 生成骨架核对，头部为 panshi 本体 + Quant1X <wangfengxy@sina.cn> / MIT，无残留占位符。
