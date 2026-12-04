# #42 任务[panshi]:清理 panshi/mpr 的 IDE 文件头注释

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/任务 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-04T00:09:57+01:00 |
| 关闭 | 2026-11-04T01:51:01+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/42 |

## 正文

## 背景

`panshi/mpr/core/` 下 7 个 Python 文件带着 IDE 模板生成的文件头注释（`@Project` / `@Package` /
`@File` / `@Author` / `@Date` / `@Desc`）。这些字段对读者没有信息量，`@File` 还常与真实文件名不一致
（如 `option_test.py` 里写的是 `@File : option.py`），属于噪声。

## 需求

去掉这类注释，只保留 `@Desc` 的描述内容，作为单行 module docstring：

```python
# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""通达信函数"""
```

范围：`panshi/mpr` 下全部 `.py`。SPDX 三行头保持不动，不动任何业务代码。

## 不在本次范围

- 不改函数级 docstring；
- 不动 `panshi/mpr/base/` 与 `types.py`（本来就没有这类头注释）。

## 验收

- `panshi/mpr` 下 `.py` 无 `@Project` / `@Package` / `@File` / `@Author` / `@Date` / `@Desc` 残留；
- `python -m compileall panshi/mpr` 与 `ruff check panshi/mpr` 通过；
- 除文件头外无其它改动（`git diff` 只涉及文件开头）。

## 评论（1）

### 1. 2026-11-04T01:52:14+01:00 · wangfeng

已由 fe96d33 落地: 7 个文件的 IDE 头注释删除, @Desc 提成单行 module docstring; 模板占位 $END$ 整段删除。
