# #48 fix[python]:清理 panshi/tool 剩余的类型检查错误

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | kind/缺陷 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-08T01:14:45+01:00 |
| 关闭 | 2026-11-08T15:17:45+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/48 |

## 正文

`pyright panshi/tool/` 剩余 22 处错误 (与 #47 同一批检查里暴露), 分三类:

1. `git/issue/sync.py` 的 `provider_of()` 返回 `object`, 于是 `provider.repo_name / list_labels / create_issue` 等 19 处被判成「未知名属性」。provider 运行时是模块, 声明类型应与实情一致;
2. `sync.py:201` `int(issue.issue_id)` 收到 `int | str | None`, 而 None 在运行时靠异常兜底 —— 类型层面没有体现;
3. `license_header/project_meta.py:205/244` 把 `dict.get("authors")` 的 `Unknown | None` 传给 `_holder_from(entries: list)`, 函数体本就按 `entries or []` 处理 None。

## 验收

- `python -m pyright panshi/tool/` 0 errors;
- `git/issue` 与 `license_*` 的用例全部通过。

## 评论（0）
