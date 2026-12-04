# #91 文档[docs]:模块文档模板入协作规范并按新规范重写 argparser 文档

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-15T01:59:49+01:00 |
| 关闭 | 2026-11-19T11:04:58+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/91 |

## 正文

## 背景

`docs/MODULE-TEMPLATE.md` 已从另一项目复制进本仓，作为功能级模块 `.md` 的骨架。但本仓的协作规范
（`CONTRIBUTING.md` §6.3）仍写着旧的「六段结构」，与模板不一致；`labs/argparser/argparser.md` 也按旧结构写。

## 需求

1. 把模板落进协作规范：`CONTRIBUTING.md` §6.3 改为引用 `docs/MODULE-TEMPLATE.md` 作为唯一权威骨架，并把
   硬规则写清（五节结构、缺节视为未完成、占位符与指令块的处置、状态三值判据、可追溯性）；§6.4 的落地状态
   判据与模板对齐。
2. 模板按本仓校准：模板来自另一项目，里面的语言角色、章节交叉引用、包名与命令不适用于本仓（本仓按
   §2.2 是 Python spec + Rust 生产主线，C++ / Go / Zig 按需；静态检查用 `pyright` 而非 `mypy`；无 jscpd /
   benchmark 基础设施）。
3. `labs/argparser/argparser.md` 按新规范重写：§1 路线图表、§2 统一口径段 + 跨语言功能表、§3 出入向依赖表、
   §4 测试六小节、§5 TODO 表。

## 验收

- `CONTRIBUTING.md` §6.3 / §6.4 与 `docs/MODULE-TEMPLATE.md` 口径一致，无互相矛盾的表述；
- `labs/argparser/argparser.md` 无残留 `<...>` 占位符、无 `>` 指令块，五节齐全；
- 用例仍全绿（`python -m labs.argparser.parser_test`、`python -m labs.argparser.help_test`）。

## 评论（0）
