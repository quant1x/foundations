# #68 refactor: 将 types 迁入 mpr/base

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-12T11:24:57+01:00 |
| 关闭 | 2026-11-12T11:26:52+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/68 |

## 正文

## 背景

`mpr/types.py` 与 `mpr/types.md` 放在 `mpr` 包根，作为公共类型模块容易在包层面形成循环引用；按语义应归入 `mpr/base`，与其它通用基础定义同层。

## 目标

- `git mv mpr/types.py mpr/base/types.py`、`mpr/types.md mpr/base/types.md`
- `types` 作为 `mpr.base` 的子模块可按需加载（`from mpr.base import types`）
- 更新 base README、mpr README、CONTRIBUTING 与 types 文档中的路径
- 清理已过时的“types.py 断链”说明

## 验收

- `python -c "from mpr.base.types import SCALAR_SPECS"`
- `python -m mpr.flag.flag_test`、`python -m mpr.base.dotenv_test` 通过
- wheel/sdist 仍包含 `mpr/base/types.py` 与 `types.md`

## 评论（0）
