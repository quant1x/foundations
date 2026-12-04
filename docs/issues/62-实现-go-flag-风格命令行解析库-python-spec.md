# #62 feat: 实现 Go flag 风格命令行解析库（Python spec）

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-12T09:17:16+01:00 |
| 关闭 | 2026-11-12T10:58:42+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/62 |

## 正文

## 背景

`panshi/tool` 下的工具都用 argparse，参数风格与 Go 的 flag 包不同：Go 只认 `-name` / `--name` /
`-name=value`，遇到第一个非 flag 参数就停止解析，布尔 flag 不需要参数。需要在 Python 侧实现同一套
语义，作为后续 Rust 实现的 spec。

## 目标

新增 `panshi/cli/flag.py`，提供 Go `flag` 包的 Python 等价物：

- `FlagSet` / `Flag` / `Value` 接口，支持 `-flag`、`--flag`、`-flag=x`、`-flag x`、`--` 终止符、
  首个非 flag 参数即停止解析
- 内建 `string` / `bool` / `int` / `float` 类型，`var` / `func` 扩展自定义类型
- Go 风格的错误消息与 usage 输出，`-h` / `-help` 打印 usage
- 覆盖空值、布尔显式赋值、重复 flag 后者覆盖等边界

## 验收

- `python -m panshi.cli.flag_test` 通过
- 模块文档 `panshi/cli/flag.md` 的状态与功能清单同步

## 评论（0）
