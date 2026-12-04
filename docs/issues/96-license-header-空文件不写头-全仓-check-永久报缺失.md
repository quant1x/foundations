# #96 缺陷[panshi]:license header 空文件不写头，全仓 --check 永久报缺失

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-19T00:21:50+01:00 |
| 关闭 | 2026-11-19T00:44:24+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/96 |

## 正文

## 背景（为什么要有它）

`labs-license-header` 是统一全仓版权头的工具，不带参数就从仓库根扫全部源码。但**空文件永远补不上头**，
两类判定自相矛盾：

- 写模式：`core.transform` 在 `lines` 为空时直接 `return None`（`core.py:448-449`），`process_file` 把它记成
  「skip — 已含目标头部」；
- 检查模式：`cli.check` 只问 `handler.has_target_header(text, year)`（`cli.py:127`），空文本必然为假，于是报
  `[missing]`。

结果：`labs-license-header --check` 在不带参数的正常用法下**永久非零**。本仓实测唯一命中项是
`panshi/data/__init__.py`（0 字节，HEAD 里就是空的），工具既不会给它写头，也一直报缺失 —— 只能人工补、
或者长期容忍检查红。

## 需求（要什么）

1. `core.transform` 对空文本（含只有 BOM 的文件）按「无头部」处理：生成该语言的头部行并以文件自身的行
   结束符补一个末尾换行，动作记为 `add`；不再返回 `None`；
2. 写模式与检查模式对空文件的判定对齐：写完再 `--check` 必须通过；
3. 用该工具把本仓 `panshi/data/__init__.py` 的头部补上（不手工拼，由工具写）；
4. 头部内容与其它 `.py` 完全一致：编码声明行 + 版权行 + SPDX 行。

## 不在本次范围

- 不改 traversal 范围（`docs` / `temp` / `build` 等排除规则）；
- 不改 `_version.py` 这类生成物豁免；
- 不修「给 `--check` 传相对路径的单个文件时 `f.relative_to(repo_root)` 抛 ValueError」的既有缺陷，另开单；
- 不动 `header_action` 的对外语义（空文本仍返回 `add`）。

## 验收（怎么算做完）

- `panshi/tool/license/header/header_test.py` 新增用例：空文件 `transform` 返回 `add` + 带编码声明 / 版权行 /
  SPDX 行的文本、以换行结尾，且该文本能通过 `has_target_header`；`process_file` 落盘后再 `check` 不报缺失；
- `python -m panshi.tool.license.header --check`（不带参数、全仓）退出码 0；
- `git diff` 显示 `panshi/data/__init__.py` 只多了头部三行，无其它文件被动；
- `ruff check` / `pyright` 零报错，`python -m panshi.tool.license.header.header_test` 通过。

## 评论（1）

### 1. 2026-11-19T00:44:13+01:00 · wangfeng

已随 0fb3e73 落地：transform 对空文本按纯新增写头并以自身行结束符收尾，写模式与 --check 口径一致；panshi/data/__init__.py 由工具补头。验证：labs-license-header --check 全仓 258 文件通过。
