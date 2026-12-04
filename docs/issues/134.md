# #134 修复[python]:清理 audit_test 的 pyright 类型告警

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-27T22:16:46+01:00 |
| 关闭 | 2026-11-27T22:18:59+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/134 |

## 正文

## 背景（为什么要有它）

`panshi/tool/license/audit/audit_test.py` 有 3 条 pyright 类型告警：fake `_Dist` 不能赋给 `Distribution` 参数、`parse_pkg_licenses` 的返回值未收窄就解包、`fetch_pkg_licenses` 的返回值未收窄就下标。

## 需求（要什么）

- 测试内显式 `cast(Distribution, ...)` 传 fake；
- 对可为 `None` 的解析结果用 `assert ... is not None` 收窄后再使用。

## 不在本次范围

- 不改生产代码类型签名。

## 验收（怎么算做完）

- `pyright panshi/tool/license/audit/audit_test.py` 0 报错；
- `audit_test` 与 `ruff` 通过。

## 评论（1）

### 1. 2026-11-27T22:18:57+01:00 · wangfeng

已随 2f29a25 落地
