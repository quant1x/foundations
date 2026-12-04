# #101 文档[panshi]:globmatch 与忽略清单文档去掉 gitignore 参照

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-19T01:37:05+01:00 |
| 关闭 | 2026-11-19T01:37:35+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/101 |

## 正文

## 背景（为什么要有它）

`globmatch` 与 license header 忽略清单的文档、注释把 `.gitignore` 当成了参照系：

- 规则描述写成「与 … gitignore 的 `**` 同义」；
- 边界写成「不支持 gitignore 的 `!` 反选与结尾 `/` 目录写法」，§5 还留了一条「补齐 gitignore 写法」的待办。

但忽略清单是工具自己的配置段，从来不是 `.gitignore`：没有逐目录的相对定位、没有反选、也不按 git 的
优先级工作。拿它当参照，既解释不了本模块的规则，也把「不实现 gitignore 语法」写成了缺口。

## 需求（要什么）

1. 规则只按自身的名字描述：**锚定仓库根的 glob，`**` 为 globstar（零到多段）**，与 Python 3.13
   `PurePath.full_match()`、bash `globstar` 同义；
2. 删除 `mpr/base/globmatch.{py,rs,zig}`、`globmatch.md`、`panshi/tool/license/header/{cli,core}.py`、
   header `README.md`、`mpr/base/README.md` 里对 `.gitignore` 的同义比较与「不支持 `!` / 结尾 `/`」的
   负向清单；
3. 删除 `globmatch.md` §5 里「补齐 gitignore 写法」的待办行（它不是本模块的缺口），路线图 §1 的
   「下一步」改为真实状态（只剩接口形态统一）；
4. 保留 `core.py` 里「`.gitignore` 追踪的文件不纳入写头」那处既有说明 —— 它讲的是 git 追踪，与本模块无关。

## 不在本次范围

- 不改匹配语义、五语言实现与用例；
- 不改忽略清单的配置结构、优先级与输出；
- 不新增对 `.gitignore` 语法的支持，也不为它保留占位文档。

## 验收（怎么算做完）

- `grep -rn gitignore mpr/base panshi/tool/license/header` 只剩 `core.py` 那处「gitignore 追踪的文件」说明；
- `mpr/base/globmatch.md` 的 §1 / §2 / §5 不再出现 gitignore，五节结构与五语言列行不变；
- `python -m mpr.base.globmatch_test`、`panshi.tool.license.header.header_test` 通过；
- `cargo fmt --check`、`gofmt -l mpr/base/`、`zig fmt --check`、`ruff check`、`pyright` 无告警。

## 评论（1）

### 1. 2026-11-19T01:37:33+01:00 · wangfeng

已随 02dcac3 落地：globmatch.{py,rs,zig,md} 与 header 的 cli/core/README 去掉 .gitignore 同义比较与负向清单，§5 的 gitignore 待办删除，§1 下一步改为仅剩接口形态统一；core.py 里「.gitignore 追踪的文件」那处既有说明保留。验证：grep 仅剩该处；globmatch_test 8 项、header_test 13 项通过；ruff/pyright/cargo fmt/gofmt/zig fmt 无告警。
