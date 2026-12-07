# #180 特性[mpr]:独立实现 YAML 读取与保注释格式化

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-07T03:25:32+01:00 |
| 关闭 | 2026-12-07T03:57:33+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/180 |

## 正文

## 背景

本仓读 YAML 目前只有 PyYAML：`mpr/base/config.py` 与 `labs/sta` 的取数模块都 `import yaml`，而
PyYAML 只在 `panshi[legacy]` 可选依赖里。想把 YAML 数据交给只装了 `panshi` 的环境使用，就必须
另外装 `legacy`，与 `mpr` 作为基础库的定位不符。

更关键的是注释：PyYAML 的 `safe_load` 只保留数据，`safe_dump` 会把整份文件的注释、空行与原有分组
全部丢掉。本仓的 YAML 数据（`labs/sta/data/*.yaml`、`labs/sta/spec/**/*.yaml`）是人工维护的，注释
写着口径与出处；程序改一处值再把文件写回去，注释就没了。

## 需求

在 `mpr` 下实现一个**只依赖 Python 标准库**的 YAML 读与格式化写模块：

- 读：把 YAML 文本解析成普通 Python 值（映射 / 序列 / 标量），同时保留注释与空行的位置；
- 写：把解析结果按统一版式重新排版，注释按原来的结构（行首独立注释、行尾注释、条目之间与文件
  首尾的注释块）落回对应条目；
- 读 → 写 → 再读，数据不变；同一份输入重复格式化，输出逐字节一致；
- 同一份输入重复解析，结果一致；写盘一律 UTF-8、LF、末尾一个换行；
- 不支持的 YAML 特性（锚点 / 别名、标签、多文档、复杂键、多行纯标量）抛明确异常并登记 TODO，
  不用空值或静默截断糊过去。

## 不在本次范围

- 不做 YAML 1.2 全量实现：锚点 / 别名 / 标签 / 多文档 / 多行纯标量 / 复杂键本轮都不支持；
- 不改动现有调用方（`mpr/base/config.py`、`labs/sta` 仍走 PyYAML），切换调用方另开一单；
- 不做 Rust 对等实现，本轮只落 Python spec（§2.2 / §8.3 的 Spec 先行），Rust 跟随另排；
- 不提供“改值后保留注释”的可编辑树：本轮只保证解析结果原样格式化，改值请用普通值重新生成。

## 验收

- `python -m mpr.yaml.yaml_test` 全绿，覆盖：块映射 / 块序列（含无缩进序列）、流式映射与序列、
  单双引号、字面与折叠块标量、`null` / 布尔 / 整数 / 浮点数、注释与空行的位置、文件尾注释、
  CRLF 输入与 UTF-8 输出、非法输入（缩进错、重复键、Tab 缩进、未支持特性）报错；
- 格式化幂等：`format(parse(format(parse(text))))` 与 `format(parse(text))` 逐字节相同；
- 数据往返：`parse(format(parse(text))).value == parse(text).value`；
- `python -m coverage run --branch --source=mpr.yaml.yaml -m mpr.yaml.yaml_test` 的行 / 分支覆盖率均为 100%；
- 模块档案 `mpr/yaml/yaml.md` 按 §6.3 五节落地，`mpr/yaml/README.md` 与 `mpr/README.md` 索引同步；
- `python -m ruff check mpr/yaml/yaml*.py` 与 `python -m pyright mpr/yaml/yaml*.py` 通过。

## 评论（1）

### 1. 2026-12-07T03:57:31+01:00 · wangfeng

已随 b140d49 落地：Python spec 与 63 条用例通过，行 / 分支覆盖率 100%；全仓 201 个 YAML 往返对拍一致；ruff / pyright 干净。Rust 对等实现另单跟踪。
