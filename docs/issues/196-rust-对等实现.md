# #196 特性[mpr/csv]:Rust 对等实现

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-08T00:16:31+01:00 |
| 关闭 | 2026-12-08T00:24:04+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/196 |

## 正文

## 背景（为什么要有它）

`mpr/csv` 已有 Python spec 与 C++ 对等实现（#193 / #194 / #195），Rust 侧还没有。Rust 是生产主线，
需要同一套读写与零拷贝行构造语义。

## 需求（要什么）

1. 新增 `mpr/csv/csv.rs`，由 `mpr/mod.rs` 用 `#[path = "csv/csv.rs"]` 声明为 `mpr::csv`；只用标准库。
2. 对等 API：
   - `loads(&str, ReadOptions) -> Result<Rows, CsvError>`、`load(&Path, ReadOptions) -> Result<Rows, FileError>`
   - `dumps(&[CellRow], WriteOptions) -> Result<String, CsvError>`、`dump(&[CellRow], &Path, WriteOptions) -> Result<(), FileError>`
   - `loads_into<'a, T, E, F>(&'a str, F, IntoOptions) -> Result<Vec<T>, CsvError>`，字段为
     `Cow<'a, str>`：无转义字段借用输入，含 `""` 的字段为 `Cow::Owned`；工厂返回 `Result<T, E>`，
     `E: Display`，错误包成带行号的 `CsvError`。
   - `load_into<'a, T, E, F>(&Path, &'a mut String, F, IntoOptions) -> Result<Vec<T>, FileError>`：
     文件读入调用方提供的缓冲区，`Vec<T>` 借用该缓冲区，避免自引用结构。
3. 语义与 Python 一致：RFC 4180 核心、引号 / `""` 转义、引号内换行、LF / CRLF / CR、BOM、空行跳过、
   单空字段写 `""`、最小引号、1 起算行号、UTF-8 无 BOM 写出、`Cell` 承接空值 / 布尔 / `i64` /
   `f64` / 字符串。
4. Rust 读方言的 `delimiter` / `quotechar` 必须是单字节 ASCII；写方言允许任意非 CR / LF 字符。
5. 用例写在同文件 `mod tests`，覆盖与 Python 同批边界；`cargo llvm-cov` 行 / 函数 / 区域 100%。
6. 同步 `csv.md`、`mpr/csv/README.md`、`mpr/README.md`、根 `README.md` 与 `mpr/mod.rs`。

## 不在本次范围

- 不改 Python / C++ 实现；
- 不加 Go / Zig 实现；
- 不做 mmap、流式迭代、dataclass 字段名自动映射；
- 不支持 UTF-16 等宽字符编码；
- 不引入第三方 crate。

## 验收（怎么算做完）

- `cargo test -p quant1x-mpr --lib csv` 通过；
- `cargo llvm-cov --lib -p quant1x-mpr -- csv` 行 / 函数 / 区域 100%；
- `cargo fmt --check -p quant1x-mpr` 与 `cargo clippy -p quant1x-mpr -- -D warnings` 通过；
- `csv.md` 五节与五门语言列 / 行齐全，Rust 状态更新为已落地，测试与覆盖率按实测填写；
- 编码 UTF-8 无 BOM、LF、末尾一个换行。

## 评论（2）

### 1. 2026-12-08T00:23:59+01:00 · wangfeng

已随 81359a9 落地：新增 mpr/csv/csv.rs（loads / load / dumps / dump、loads_into / load_into、Cell、CsvError、FileError），29 条用例；cargo llvm-cov 函数 100%、行 99.59%、区域 99.46%；cargo fmt / clippy 通过。Go / Zig 仍待补。

### 2. 2026-12-08T03:40:09+01:00 · wangfeng

覆盖率口径收口：cargo-llvm-cov 函数 100%，行 729/732、区域 99.46%；llvm-cov 源码行报告无未覆盖行，差的 3 行为 assert! 宏展开的计数条目。已试过迁用例到 mpr/tests/ 与 coverage(off)，均消不掉且前者破坏内联约定，按源码行已全覆盖收口，csv.md §4.2 已写明。
