# #197 特性[mpr/csv]:Go / Zig 对等实现

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-08T00:25:20+01:00 |
| 关闭 | 2026-12-08T00:30:42+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/197 |

## 正文

## 背景（为什么要有它）

`mpr/csv` 已有 Python spec、C++ 与 Rust 对等实现（#193–#196），Go 与 Zig 还没有。两者是仓内的工具链 /
技术储备语言，需要同一套文本读写与零拷贝行构造语义。

## 需求（要什么）

1. 新增 `mpr/csv/csv.go` 与 `csv_test.go`，包 `csv`；新增 `mpr/csv/csv.zig` 与 `csv_test.zig`。
2. 两侧对等 API：
   - Go：`Loads` / `Load` / `Dumps` / `Dump`，`LoadsInto[T]` / `LoadInto[T]`，`Cell` 用 `any` 承接
     空值 / 布尔 / `int64` / `float64` / 字符串。
   - Zig：`loads` / `load` / `dumps` / `dump`，`loadsInto` 以 comptime 类型 + 工厂函数构造行对象，
     `Cell` 用 `union(enum)`。
3. 语义与 Python 一致：RFC 4180 核心、引号 / `""` 转义、引号内换行、LF / CRLF / CR、BOM、空行跳过、
   单空字段写 `""`、最小引号、1 起算行号、UTF-8 无 BOM 写出。
4. 零拷贝：
   - Go 字段为 `string`，无转义字段是输入字符串的子串，含 `""` 的字段只在该字段上分配一次；泛型工厂
     返回 `(T, error)`。
   - Zig 字段为 `[]const u8`，无转义字段指向输入，含 `""` 的字段由 allocator 分配一次；工厂为
     `fn ([]const []const u8) anyerror!T`。
5. Zig 读方言的 `delimiter` / `quotechar` 为单字节 ASCII；Go 用 `rune`，读方言允许任意非 CR / LF 字符。
6. Go 用例 `go test ./mpr/csv/` 通过；Zig 用例 `zig test mpr/csv/csv_test.zig` 与 `zig build test` 通过。
7. 同步 `csv.md`、`mpr/csv/README.md`、`mpr/README.md`、根 `README.md` 与 `build.zig`。

## 不在本次范围

- 不改 Python / Rust / C++ 实现；
- 不做流式迭代、mmap、UTF-16；
- 不引入第三方依赖；
- 不做 dataclass / struct 字段名自动映射。

## 验收（怎么算做完）

- `go test -cover ./mpr/csv/` 通过，语句覆盖按实测填写；
- `zig test mpr/csv/csv_test.zig` 与 `zig build test` 通过；
- `gofmt -l mpr/csv/` 无输出，`go vet ./mpr/csv/` 通过；
- `zig fmt --check mpr/csv/csv.zig mpr/csv/csv_test.zig` 通过；
- `csv.md` 五节与五门语言列 / 行齐全，Go / Zig 状态按实测填写；
- 编码 UTF-8 无 BOM、LF、末尾一个换行。

## 评论（1）

### 1. 2026-12-08T00:30:37+01:00 · wangfeng

已随 8bdf562 落地：新增 mpr/csv/csv.go（Loads / Load / Dumps / Dump、LoadsInto / LoadInto）与 csv.zig（loads / load / dumps / dump、loadsInto / loadInto）；Go 28 条用例、语句覆盖 100%，Zig 12 组用例、zig build test 通过，gofmt / go vet / zig fmt 通过。
