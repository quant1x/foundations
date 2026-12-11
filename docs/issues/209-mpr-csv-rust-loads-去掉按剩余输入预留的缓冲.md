# #209 优化[rust]:mpr/csv Rust loads 去掉按剩余输入预留的缓冲

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-11T03:17:42+01:00 |
| 关闭 | 2026-12-11T03:27:51+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/209 |

## 正文

## 背景（为什么要有它）

#208 在 C++ 侧修掉一处容量预留：`parse_field` 里含 `""` 的字段第一次遇到转义时按 `length - start`
预留缓冲，而 `length` 是**全文长度**，等于每个含转义的字段都按「字段起点到文末」备容量。主语料
5000 行里 833 个这样的字段，单次解析累计预留约 200 MB，随后整份丢弃。改成从空串按需增长后，主语料
`loads` 39.2 → 202.5 MiB/s（5.2×）、`loads_into` 61.9 → 516.8（8.3×）。

Rust 实现是同一形态：`mpr/csv/csv.rs` 的 `parse_field` 在第一次遇到 `""` 时执行
`String::with_capacity(length - start)`（`length` 是 `bytes.len()`）。833 个转义字段各备一份到文末的
容量，交给 `loads` 之后又只按实际长度 `to_owned`，预留的部分全部作废。amd64 上 Rust `loads` 现为
33.7 MiB/s / 1383 ns/row，对照 `csv` 1.4 是 199.8 MiB/s / 234 ns/row（5.9×）；分册把差距全归到
「3 万次 `String` 分配」，这处预留是其中可省的一部分，但不知道占多少。

Go 用 `strings.Builder`、Zig 用 `ArrayList.appendSlice`，都没有这个问题。

## 需求（要什么）

- `parse_field` 的转义缓冲不再按剩余输入预留：从空串按需增长（`String::new()` + `push_str`），
  容量由字段自身长度决定。
- 语义零变化：`Cow::Borrowed` / `Cow::Owned` 的区分、引号、`""` 还原、引号内换行、行尾、行号与
  错误消息，仍与 Python spec 逐值一致。
- 同机 A/B 复测 `loads` / `dumps` / `loads_into`（`cargo bench -p labs --bench csv_bench`），
  更新 `labs/bench/csv/amd64.md`、`mpr/csv/csv.md` §4.5；改不到 arm64 就在分册里标注为改动前。
- 提升明显时，把分册「Rust 的差距由 `Rows` 的所有权模型决定」的结论改成「其中一部分来自这处预留」；
  提升不明显也要写清实测，不为了叙事改结论。

## 不在本次范围

- 不改 `Rows = Vec<Vec<String>>` 的返回类型，也不引入 `StringRecord` 式的共享缓冲。
- 不动扫描算法（未加引号字段的 SWAR 已就位）。
- 不碰 C++ / Go / Zig 与两份语料。

## 验收（怎么算做完）

- `cargo test -p quant1x-mpr --lib csv` 通过；`cargo fmt --check` 与
  `cargo clippy -p quant1x-mpr -- -D warnings` 通过；`cargo llvm-cov` 的行覆盖不下降。
- `amd64.md` 的 Rust 行、`csv.md` §4.5 的 Rust 行与结论，数字均为同轮实测，并给出 A/B。

## 评论（2）

### 1. 2026-12-11T03:27:46+01:00 · wangfeng

已落地：`csv.rs` 的 `parse_field` 不再 `String::with_capacity(length - start)`，改 `get_or_insert_with(String::new)`，转义字段从空串按需增长。同机同日、旧/新两个 bench 二进制成对交错六轮：`loads` 5.58 → 2.36 ms（2.4×，41.8 → 98.8 MiB/s）、`loads_into` 1.02 → 0.92 ms（1.1×）。与 `csv` 1.4 的差距从 5.9× 收到 1.9×（本批对照 187.6 MiB/s）。`cargo test -p quant1x-mpr --lib csv` 30 条通过，fmt / clippy 通过，llvm-cov 函数 100%，`csv.rs` 只有测试模块里的宏计数未命中。分册：amd64 的 Rust 行与 A/B 已更新，arm64 的 Rust 两行标注为 #209 之前。

### 2. 2026-12-11T03:29:17+01:00 · wangfeng

已提交：60767cd（perf[rust]:#209）。本地 0.5.x 领先 origin 9 个提交，未 push。
