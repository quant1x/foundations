# #47 fix[python]:修正 license_audit 的两处类型检查错误

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | kind/缺陷 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-08T01:11:57+01:00 |
| 关闭 | 2026-11-08T15:17:41+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/47 |

## 正文

pyright 在 license_audit 报两处类型错误:

- handlers/java.py:206 `_artifact_spdx` 返回 `str | None`, 而声明的返回类型是 `str`。根因是 `names = []` 未标注, 空列表被推成 `list[Unknown]`, `names[0]` 随之是 `Unknown`, `dict.get(Unknown, Unknown)` 落到返回 Optional 的重载上;
- license_audit_test.py:50 对 `todo.dump()` 的返回值直接调用 `read_text`, 而它声明为 `Path | None`; unittest 的 `assertIsNotNone` 不做类型收窄。

## 验收

- `python -m pyright panshi/tool/license_audit/` 0 errors;
- `python -m panshi.tool.license_audit.license_audit_test` 通过。

## 评论（0）
