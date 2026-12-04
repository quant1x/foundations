# #90 特性[labs/argparser]:合并 argparse 与 clap 能力的命令行解析器

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-15T01:30:26+01:00 |
| 关闭 | 2026-11-19T11:04:53+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/90 |

## 正文

## 背景

仓库内的命令行解析有两处：`mpr/flag` 是 Go `flag` 语义的最小实现（只做解析、无子命令），其余工具一律用标准库
`argparse`。`argparse` 的组织方式偏弱：错误只说"参数非法"、不给相似项建议，没有环境变量兜底，默认值与可选值
散落在 help 里，长短帮助不分。Rust 侧 `clap` 的这几块更贴近工具类 CLI 的日常需求。缺一层把两者能力合起来的实现。

## 需求

在 `labs/argparser/` 落地 Python 版 `argparser`：

- 基底取 `argparse` 的语义：选项 / 位置参数、`nargs`、取值动作（`store` / `store_true` / `append` / `extend` /
  `count` / `store_const`）、子命令、互斥组、`parse_known_args`。
- 能力向 `clap` 看齐：富错误与相似项建议、`-h` 短帮助与 `--help` 长帮助、环境变量兜底、默认值与可选值在 help
  中标注、`conflicts_with` / `requires` / 必选组校验、`--` 与 `=` 语法、短选项聚合、全局参数下沉到子命令。
- 失败约定：`parse_args` 抛异常而不退出，`parse_or_exit` 负责打印与退出码（帮助 0、用法错误 2）。

不在本次范围：

- 与 `mpr/flag` 无关，不改动 `mpr/flag` 及其它既有模块；
- Rust（`clap`）侧实现只留路线图与功能清单，本轮不提交；
- shell 补全、`@file` 前缀取参、`help` 子命令自动生成等留 TODO。

## 验收

- `python -m labs.argparser.parser_test`、`python -m labs.argparser.help_test` 全绿，且有断言与非零退出码；
- `labs/argparser/argparser.md` 按六段结构写清口径、功能清单、落地状态与 TODO；
- `mpr/flag` 与其它既有模块零改动。

## 评论（0）
