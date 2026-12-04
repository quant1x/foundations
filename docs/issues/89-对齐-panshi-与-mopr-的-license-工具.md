# #89 fix[python]:对齐 panshi 与 mopr 的 license 工具

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-13T22:29:03+01:00 |
| 关闭 | 2026-11-13T22:29:57+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/89 |

## 正文

## 背景

`panshi/tool/license_*` 与 `mopr/tools/license_*` 同源。对比后有两处 mopr 已修、panshi 未跟：

1. `license_audit/notices.py` 写 `THIRD-PARTY-NOTICES.md` 未带 `newline="\n"`，Windows 上产出 CRLF；
2. `license_audit/handlers/python.py` 未读 PEP 639 的 `License-Expression`，只声明表达式的包会被判为未标注。

另有若干无行为差异的写法分叉（`removeprefix`、`__slots__` 顺序、未使用变量 `_hit_dir`）。

## 目标

- 补齐上述两处修复；
- 把无行为差异的写法对齐到 mopr，保留 panshi 独有部分（MIT、`panshi.tool` 路径、vendor 与 `docs/`/`temp/` 跳过、测试）。

## 验收

- `python -m panshi.tool.license_audit --help` 正常；
- `python -m panshi.tool.license_header --check` 不引入新缺失；
- `panshi/tool/license_audit/license_audit_test.py`、`license_header_test.py` 通过；
- 与 mopr 的残余差异只剩许可标识、包路径与 panshi 独有逻辑。

## 评论（0）
