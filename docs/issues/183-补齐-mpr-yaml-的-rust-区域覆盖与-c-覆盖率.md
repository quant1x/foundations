# #183 特性[mpr]:补齐 mpr.yaml 的 Rust 区域覆盖与 C++ 覆盖率

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-07T07:08:46+01:00 |
| 关闭 | 2026-12-07T07:09:59+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/183 |

## 正文

## 背景

`mpr.yaml` 的 Python / Rust / C++ / Go / Zig 五门实现中，Python 已到行 / 分支 100%、Go 到语句
100%，Rust 行 / 函数 100% 但区域停在 98.29%（27 个未覆盖区域），C++ 行只有 82.86%、分支
75.96%。覆盖率缺口集中在错误传播与转义 / 数值边界，不补掉就无法确认这些路径确实可用。

## 需求

- Rust：把 27 个未覆盖区域补齐。它们都是 `?` 错误传播与 `&&` / `||` 单边路径，需要用最小失败
  输入逐个触发，不加排除标注。
- C++：补双引号转义全表、UTF-8 多字节编码、数值边界（含负数溢出与浮点格式各分支）、流式集合
  的引号与转义、空集合写出、文件 IO 错误前缀等用例。
- C++ 里确认不可达的防御点（`FlowParser` 的 EOF 守卫、`dump` 写失败）记录原因，不投机取巧。
- 顺带清理为覆盖率而暴露的死分支：`parse_float` 中 `strtod` 的结束位置检查、`format_float`
  的 `e` 缺失与 `stoi` 异常回落、`parse_plain` 折叠后多余的回车清理。

## 不在本次范围

- 不改任何语言的解析 / 格式化语义；仓内 201 个 YAML 的格式化文本必须保持逐字节一致。
- Zig 仍无源码插桩（`zig test` 无开关、`-ffuzz` 在 PE/COFF 上编译不过），不在本次范围。
- C++ 分支覆盖没有收紧为门槛，未覆盖项留作后续。

## 验收

- `cargo llvm-cov --lib -p quant1x-mpr -- yaml`：行 / 函数 / 区域三项 100%。
- C++ `llvm-cov` 报告：行 ≥ 99.4%、区域 ≥ 99.5%、函数 100%；剩余不可达点在 `yaml.md` §4.2 说明。
- `cargo test`、`ctest -R mpr_yaml`、`go test`、`zig test`、Python 用例全通过。
- 跨语言对拍：Python 生成 201 个 YAML 的格式化文本，Rust / C++ / Go / Zig 输出逐字节一致。
- `cargo fmt --check`、`cargo clippy -D warnings`、`clang-format --dry-run -Werror`、`gofmt`、
  `zig fmt --check` 全部干净。

## 评论（1）

### 1. 2026-12-07T07:09:48+01:00 · wangfeng

已随 0e58a25 落地：Rust 用例 49 条，行 / 函数 / 区域 100%；C++ 断言 141 条，行 99.44% / 区域 99.50% / 函数 100%；剩余四处不可达（FlowParser 三处 EOF 防御、dump 写失败）已在 yaml.md §4.2 记录。C++ 201 个 YAML 对拍仍逐字节一致，MSVC + ctest 通过。
