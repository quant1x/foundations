# #70 refactor: labs/core 改名为 labs/misc

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-12T11:29:52+01:00 |
| 关闭 | 2026-11-12T11:30:38+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/70 |

## 正文

## 背景

`labs/core` 只是策略与算法的实验代码，不具备“core”地位；在 labs 下改名为 `misc`，避免与真正的核心模块混淆。

## 目标

- `git mv labs/core labs/misc`
- 导入与文档路径 `labs.core` / `labs/core` 改为 `labs.misc` / `labs/misc`
- 更新 labs/README、labs/misc/README、CONTRIBUTING、panshi/mpr 相关引用

## 验收

- `import labs.misc.option` 通过
- `python -m mpr.flag.flag_test` 通过
- wheel/sdist 仍不含 labs/misc

## 评论（0）
