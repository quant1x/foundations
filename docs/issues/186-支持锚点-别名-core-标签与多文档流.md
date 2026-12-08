# #186 特性[mpr/yaml]:支持锚点、别名、core 标签与多文档流

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-07T11:40:04+01:00 |
| 关闭 | 2026-12-08T09:04:59+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/186 |

## 正文

# 特性[mpr/yaml]:支持锚点、别名、core 标签与多文档流

## 背景

`mpr/yaml` 的五门语言实现只覆盖配置型 YAML 子集。锚点与别名（`&name` / `*name`）、标签
（`!!str` 等）、多文档流（`---` / `...`）目前一律抛「未实现」。仓内 201 个 YAML 没有用到这些写法，
但外部数据源与调用方会碰到，遇到就只能绕开。

## 需求

- 解析锚点与别名：锚点绑定任意节点，别名按值展开；重复定义以最后一次为准；未知别名、递归别名、
  空锚点名、重复属性、别名带标签都报错。
- 解析 core 标签 `!!str` / `!!int` / `!!float` / `!!bool` / `!!null` / `!!map` / `!!seq`，
  按标签改写标量类型或校验容器形状；未知标签报未实现，标签与标量不匹配报语法错误。
- 多文档流：新增 `loads_all` / `load_all` / `dumps_all`（Rust `loads_all` / `load_all` /
  `dumps_all`，C++ `loads_all` / `load_all` / `dumps_all`，Go `LoadsAll` / `LoadAll` /
  `DumpsAll`，Zig `loadsAll` / `loadAll` / `dumpsAll`），保留每份文档的注释归属，错误行号
  按所在文档重定位。单文档入口遇到多份文档报错。
- 五门语言同步落地，语义以 Python spec 为准，输出逐字节对拍。

## 不在本次范围

- `%` 指令、复杂键（`? `）、合并键（`<<`）、行内 `--- content`、多行单/双引号标量：仍按
  未实现或语法错误拒绝。
- 调用方切换（`config.py`、`labs/sta`）：另开一轮，需先解决 PyYAML 把时间戳解析成
  `datetime.date` 与本文本实现按字符串保留的差异。

## 验收

- 五门语言用例覆盖新增语法与全部失败路径，Python 行 / 分支、Rust 行 / 函数 / 区域、C++ 行 /
  区域 / 函数 / 分支、Go 语句、Zig 行覆盖均为 100%。
- 仓内 201 个 YAML 的格式化输出与改动前逐字节一致，二次格式化稳定。
- `yaml.md`、`README.md` 与五门语言源码的说明同步更新，§5 删除「支持锚点 / 别名 / 标签 /
  多文档」一行。

## 评论（1）

### 1. 2026-12-07T11:51:13+01:00 · wangfeng

Go 侧补齐：

- 新增 `LoadsAll` / `LoadAll` / `DumpsAll`，`Loads` 遇到多份文档时按第二份文档的 `---` 行号报错。
- `parser.anchors` 承载锚点表，`readProperties` / `coerceText` / `resolveAlias` / `finish` 与 Python
  同口径；`flowParser` 借用同一张锚点表，流式集合里的锚点与别名一并支持。
- 用例 55 → 71 条，新增锚点 / 别名、core 标签、多文档流与全部失败路径；`go test -cover` 语句覆盖
  100%。与 Python 对拍 80 个高级语法输入，`dumps` 文本与错误类别全部一致。
