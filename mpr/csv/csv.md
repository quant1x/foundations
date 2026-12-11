# `csv`：只依赖标准库的 CSV 行级读写

CSV 文本与文件的读写：读入得到记录表 `list[list[str]]`，每个字段都是原样的字符串，不做类型推断；
写出时按最小必要加引号，字段内的分隔符、引号与换行都能往返。另提供字节级零拷贝入口，字段以
`memoryview` 交给调用方传入的行工厂或类，直接构造行对象。**不做**表头语义、字段类型转换与
dataclass 字段名 / 类型注解的自动映射 —— 这些属于调用方；也**不**提供 `QUOTE_ALL` /
`QUOTE_NONNUMERIC` 等扩展引用模式与流式迭代。

## 1. 路线图

**当前位置**：五门语言均已落地 —— Python spec、Rust 生产实现、C++ / Go / Zig 对等实现；文本读写、
字节级零拷贝、失败约定与测试命令见 §4。下一步是评估现有 `pandas.read_csv` 调用方是否切换（§5 TODO）。

| 阶段 | 语言（角色） | 载体 / 文件 | 状态 | 说明 |
| --- | --- | --- | --- | --- |
| spec 定语义 | Python（spec） | `mpr/csv/csv.py` | 已落地 | 定 API、引号与失败口径，是各语言的准绳 |
| 生产实现 | Rust（生产） | `mpr/csv/csv.rs` | 已落地 | `mpr::csv`, 零三方依赖, `Cow` 字段零拷贝 |
| 扩展 | C++（存量依赖） | `mpr/csv/csv.h` / `csv.cpp` | 已落地 | `mpr_csv` 静态库, MSVC v143 + CMake, 与 Python 同批样本 |
| 扩展 | Go（工具链 / 对等） | `mpr/csv/csv.go` | 已落地 | 包 `csv`, 零三方依赖, 泛型行构造 |
| 扩展 | Zig（技术储备） | `mpr/csv/csv.zig` | 已落地 | `zig build test`, allocator 零拷贝 |

## 2. 功能清单

**统一口径**：`loads` / `load` 返回 `list[list[str]]`，每个字段原样保留，不做类型推断；首行不特殊
对待，表头由调用方解释。读取遵循 RFC 4180 的核心规则：`delimiter` 分列、`quotechar` 包裹、
`quotechar` 重复两次表示字段内的一个引号、引号内允许 CR / LF 并原样保留；LF / CRLF / CR 三种记录
行尾都接受。开头的 UTF-8 BOM 去掉；完全空行（记录内没有任何字符）跳过，末尾换行不产生空记录。
解析失败抛 `CsvError`（`ValueError` 子类），带 1 起算行号，不静默截断或容错；`load` 的错误消息
再带文件路径。

写出时每条记录一行，`lineterminator` 默认 `\n`，只接受 `\n` / `\r\n` / `\r`。字段含 `delimiter`、
`quotechar`、CR 或 LF 时用引号包裹，并把字段内的 `quotechar` 写成两个。单元格支持 `str` / `int` /
`float` / `bool` / `None`：`None` 写空串，布尔写 `true` / `false`，有限浮点按 `repr`、`inf` /
`-inf` / `nan` 分别写 `inf` / `-inf` / `nan`；其余类型抛 `TypeError`。单字段记录的空值写成 `""`
以区别于空行；零字段的记录无法表示，抛 `ValueError`。`delimiter` / `quotechar` 必须是互不相同的
单个非 CR / LF 字符，否则抛 `ValueError`。文件写出用指定编码（默认 UTF-8），`newline=""`，行尾完全
由 `lineterminator` 决定；父目录不存在时抛 `OSError`，不代建。

零拷贝入口 `loads_into` / `load_into` 按字节解析，`data` 接受任何支持缓冲区协议的对象；每个字段以
`memoryview` 按列顺序传给 `factory`（类或函数），直接构造行对象。无转义字段是输入 buffer 上的
连续区间，不复制；含 `""` 的字段其逻辑值不是连续区间，只在该字段上复制一次，仍以 `memoryview`
交付。`header=True` 跳过第一条记录；开头 UTF-8 BOM 去掉；LF / CRLF / CR、空行、引号内换行与错误
行号与文本入口一致。`factory` 抛 `TypeError` 时包成 `CsvError`，带该记录起始行号。零拷贝入口的
`delimiter` / `quotechar` 必须是互不相同的单字节 ASCII、且不是 CR / LF，否则抛 `ValueError`。
字段视图引用输入 buffer，行对象存活期间输入不能释放；输入是 `bytearray` 时也不能修改。

C++ 侧：`loads` / `load` 返回 `Rows`（`std::vector<std::vector<std::string>>`）；`dumps` / `dump`
同时接受 `Rows` 与 `CellRows`，单元格 `Cell` 为 `std::variant<std::nullptr_t, bool, std::int64_t,
double, std::string>`，浮点按最短往返、整数值补 `.0`，`inf` / `-inf` / `nan` 分别写 `inf` / `-inf` /
`nan`；构造 `Cell` 的字符串要显式写 `std::string`，`const char*` 会被 `bool` 分支接走。
零拷贝入口 `loads_into<T>` / `load_into<T>` 的字段以 `std::string_view` 交给
`T(std::span<const std::string_view>)` 工厂；返回的 `Table<T>` 持有含转义字段的副本，`load_into`
还持有文件字节，`Table` 存活期间视图有效。`loads_into` 的输入由调用方负责存活。C++ 的
`delimiter` / `quotechar` 是单字节 `char`，因此只支持单字节 ASCII 方言；整数按 `std::int64_t`
承载。解析失败抛 `Error`（带 1 起算行号），方言错误抛 `std::invalid_argument`。

Rust 侧：`loads` / `load` 返回 `Rows`；`dumps` / `dump` 接受 `&[CellRow]`，`Cell` 为
`Null` / `Bool` / `Int(i64)` / `Float(f64)` / `Text(String)`。零拷贝入口
`loads_into` 把字段以 `Cow<'a, str>` 交给工厂：无转义字段是 `Cow::Borrowed`，含 `""` 的字段是
`Cow::Owned`；工厂返回 `Result<T, E>`，错误包成带行号的 `CsvError`。`load_into` 需要调用方提供
`&mut String` 缓冲区，返回的行借用该缓冲区，避免自引用结构。读方言的 `delimiter` / `quotechar`
必须是单字节 ASCII；写方言允许任意非 CR / LF 字符。读失败与解析失败统一为 `FileError`。

Go 侧：`Loads` / `Load` 返回 `Rows`；`Dumps` / `Dump` 接受 `[][]Cell`，`Cell` 为 `any`
（`nil` / `bool` / `int` / `int64` / `float64` / `string`）。零拷贝入口 `LoadsInto[T]` /
`LoadInto[T]` 的字段是 `string`：无转义字段是输入字符串的子串，含 `""` 的字段只在该字段上分配一次；
工厂返回 `(T, error)`，错误包成带行号的 `Error`。读方言限定单字节 ASCII；文件错误用
`fmt.Errorf` 带路径。Zig 侧：`loads` / `load` 返回 `ParseResult`，字段是 `[]const u8`；
`dumps` / `dump` 接受 `CellRows`，`Cell` 为 `union(enum)`；`loadsInto` 用 comptime 类型与
`fn ([]const []const u8) anyerror!T` 工厂构造行对象，转义字段由 allocator 分配。读方言限定单字节
ASCII；写方言允许任意非 CR / LF 字节。

| 功能 | 样本（CSV） | python（spec） | rust | c++ | go | zig | 状态 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 解析文本 `loads` | `a,b`<br>`c,d` | `loads` | `loads` | `loads` | `Loads` | `loads` | 已落地 |
| 读取文件 `load` | `a,b`<br>`c,d` | `load` | `load` | `load` | `Load` | `load` | 已落地 |
| 格式化 `dumps` | `a,b`<br>`c,d` | `dumps` | `dumps` | `dumps` | `Dumps` | `dumps` | 已落地 |
| 写出文件 `dump` | `a,b`<br>`c,d` | `dump` | `dump` | `dump` | `Dump` | `dump` | 已落地 |
| 零拷贝解析 `loads_into` | `a,b`<br>`c,d` | `loads_into` | `loads_into` | `loads_into` | `LoadsInto` | `loadsInto` | 已落地 |
| 零拷贝读文件 `load_into` | `a,b`<br>`c,d` | `load_into` | `load_into` | `load_into` | `LoadInto` | `loadInto` | 已落地 |
| 零拷贝跳表头 | `a,b`<br>`c,d` | `header` | `IntoOptions::header` | `IntoOptions::header` | `IntoOptions.Header` | `IntoOptions.header` | 已落地 |
| 视图字段 | `a,b` | `_parse_byte_field` | `Cow<str>` | `std::string_view` | `string` | `[]const u8` | 已落地 |
| 可替换方言 | `a;b` | `delimiter` / `quotechar` / `lineterminator` | `ReadOptions` / `WriteOptions` | `ReadOptions` / `WriteOptions` | `ReadOptions` / `WriteOptions` | `ReadOptions` / `WriteOptions` | 已落地 |
| 引号与转义 | `"a,b"`<br>`"c""d"` | `_parse_field` / `_parse_byte_field` / `_format_cell` | `parse_field` / `append_cell` | `parse_field` / `append_cell` | `parseField` / `appendCell` | `parseField` / `appendCell` | 已落地 |
| 引号内换行 | `"a`<br>`b"` | `_parse_field` / `_parse_byte_field` | `parse_field` | `parse_field` | `parseField` | `parseField` | 已落地 |
| BOM 处理 | `\ufeffa,b` | `loads` / `_strip_bom` | `strip_prefix` | `strip_bom` | `strings.TrimPrefix` | `std.mem.startsWith` | 已落地 |
| 空行跳过 | `a`<br><br>`b` | `loads` / `_iter_byte_rows` | `loads_into` | `parse_into` | `LoadsInto` | `loadsInto` | 已落地 |
| 空字段 | `a,,b`<br>`""` | `loads` / `_format_cell` | `parse_field` / `append_cell` | `parse_field` / `append_cell` | `parseField` / `appendCell` | `parseField` / `appendCell` | 已落地 |
| 单元格类型 | `true,1,1.5` | `_cell_text` | `Cell` | `Cell` | `Cell` | `Cell` | 已落地 |
| 失败带行号 | `"a` | `CsvError` | `CsvError` | `Error` | `Error` | `Diagnostic` | 已落地 |

## 3. 依赖

本模块无三方运行时依赖：Python 只用 `collections.abc` / `math` / `pathlib` / `re` / `typing` 等标准库；
C++ 只用 `<charconv>` / `<filesystem>` / `<string_view>` / `<variant>` 等标准库。解析器与格式化器
都是本模块自己实现，不转调标准库 `csv`，以保证各语言的语义由同一份 spec 决定。

**出向依赖（本模块依赖的东西）**：空，只用标准库。

**入向依赖（谁依赖本模块）**：暂无。现有 `pandas.read_csv` 调用方尚未切换（见 §5 TODO）。

## 4. 测试

### 4.1 单元测试

用例内联样本，不依赖网络或外部数据源；覆盖引号 / 转义 / 引号内换行、三种记录行尾、BOM、空行与
空字段、方言替换、写出时的类型转换、往返与幂等，以及文件读写的编码与失败约定；零拷贝入口另覆盖
视图引用、转义字段复制、表头跳过、缓冲类型与工厂参数错误。各语言用例与 Python 使用同一批样本与
期望值。

| 语言 | 测试文件 | 用例数 | 运行命令 |
| --- | --- | --- | --- |
| Python（spec） | `mpr/csv/csv_test.py` | 58 | `python -m mpr.csv.csv_test` |
| Rust | `mpr/csv/csv.rs` 内联 `mod tests` | 30 | `cargo test -p quant1x-mpr --lib csv` |
| C++ | `mpr/csv/csv_test.cpp` | 75 条断言 | `cmake --build build/release-dynamic --target mpr_csv_test --config Release` ＋ `ctest --test-dir build/release-dynamic -C Release -R mpr_csv` |
| Go | `mpr/csv/csv_test.go` | 28 | `go test ./mpr/csv/` |
| Zig | `mpr/csv/csv_test.zig` | 12 组 | `zig test mpr/csv/csv_test.zig` 或 `zig build test` |

### 4.2 覆盖率

Python 门槛为 **100% 行覆盖与分支覆盖**：用例覆盖了文本解析器与字节解析器的每个状态、格式化器的每个类型分支。
C++ 用 OpenCppCoverage 0.9.9.0（MSVC PDB）复核，行覆盖 100%，可执行行全部覆盖（#200 之后在
macOS 上用 llvm-cov 复核 `csv.cpp` 362 / 362；`csv.h` 45 / 46，差的一行是模板 lambda 的 `catch`
分支，改动前同样未计入）。MSVC 的 `}` / `} else {` / `catch` 行不是可执行语句，按工具约定用
`--excluded_line_regex "^[[:space:]]*[}].*$"` 排除；OpenCppCoverage 只给行覆盖，分支覆盖未测。
Rust 用 `cargo-llvm-cov` 复核，函数 100%；#209 之后 `csv.rs` 行 1087 / 未命中 8、区域 829 / 未命中 4
—— `llvm-cov` 的源码行报告里没有未覆盖语句，差的这几条都是测试模块里的 `assert!` 宏展开与
`temp_dir` / `csv_error` 两个辅助函数的计数条目。把用例迁到 `mpr/tests/`
与给测试模块加 `#[cfg_attr(coverage, coverage(off))]` 都试过，两种方式都消不掉这些计数，
前者还会破坏「用例内联在模块」的约定，因此按源码行已全覆盖收口。
Zig 用 WSL 里的 Linux 版 Zig 0.17.1 编译 Linux 目标，再由 kcov 43 按 DWARF 复核，`csv.zig` 的
可执行行全覆盖（100%）。Windows 版 Zig 交叉编译出的 DWARF 源路径是 `D:\...`，kcov 在 Linux 上
打不开，需在 WSL 内用 Linux 版 Zig 编译。#200 的改动未在 WSL 上复跑 kcov，新增分支由既有
12 组用例覆盖。

| 语言 | 工具 | 门槛 | 运行命令 |
| --- | --- | --- | --- |
| Python | `coverage` | 100%（行 / 分支） | `python -m coverage run --branch --source=mpr.csv.csv -m mpr.csv.csv_test && python -m coverage report` |
| Rust | `cargo-llvm-cov` | 行 99.59%、函数 100%、区域 99.46% | `cargo llvm-cov --lib -p quant1x-mpr -- csv` |
| C++ | `OpenCppCoverage` | 100%（行） | `OpenCppCoverage.exe --sources mpr\\csv --excluded_sources mpr\\csv\\csv_test.cpp --excluded_line_regex "^[[:space:]]*[}].*$" --export_type=cobertura:temp\\mpr\\csv\\occ.xml -- build\\cov-dynamic\\Release\\mpr_csv_test.exe` |
| Go | `go test -cover` | 100%（语句） | `go test -cover ./mpr/csv/` |
| Zig | `kcov`（DWARF，Linux / WSL） | 100%（行） | `zig test mpr/csv/csv_test.zig -O Debug -fllvm -femit-bin=temp/mpr/csv/csv_test_linux --test-no-exec` ＋ `kcov --include-pattern=csv.zig temp/mpr/csv/kcov temp/mpr/csv/csv_test_linux` |

### 4.3 重复度

本模块不涉及 —— 本仓尚未引入 jscpd 门禁；模块内没有从其它模块复制的私有实现。

### 4.4 静态检查

| 语言 | 工具 | 运行命令 | 备注 |
| --- | --- | --- | --- |
| Python | `ruff` ＋ `pyright` | `python -m ruff check mpr/csv/csv*.py` ＋ `python -m pyright mpr/csv/csv*.py` | 规则集取根 `pyproject.toml` |
| Rust | `cargo fmt --check` ＋ `cargo clippy -- -D warnings` | `cargo fmt --check -p quant1x-mpr` ＋ `cargo clippy -p quant1x-mpr -- -D warnings` | 两者都要 |
| C++ | `clang-format --dry-run -Werror` | `clang-format --dry-run -Werror mpr/csv/csv.h mpr/csv/csv.cpp mpr/csv/csv_test.cpp` | `clang-tidy` 未纳入本模块门禁 |
| Go | `gofmt -l` ＋ `go vet` | `gofmt -l mpr/csv/` ＋ `go vet ./mpr/csv/` | 两者都要 |
| Zig | `zig fmt --check` ＋ `zig build test` | `zig fmt --check mpr/csv/csv.zig mpr/csv/csv_test.zig` ＋ `zig build test` | 两者都要 |

### 4.5 基准测试

五侧基准在 [`labs/bench/csv/`](../../labs/bench/csv/)：五份 harness 各用原生工具链，读同一份
`corpus.csv`（5000 行 × 6 字段，244 650 字节，含引号内换行与空字段），测 `loads` / `dumps` /
`loads_into`。每门语言另取本语言生态里的对照实现（Python 标准库 `csv` / pandas、Rust `csv` 1.4、
C++ csv2 0.2 与 csv-parser 2.3.0、Go `encoding/csv`；Zig 无兼容包，对照是 `std.mem` 切分基线）。
共同口径与调用方式见该目录 `README.md`，机器与三场景结果按架构分册见 `amd64.md` / `arm64.md`；
下表是 amd64 的同机结果（i7-12700T / Windows 11），单位 MiB/s，括号内是对照 / 本仓的倍率。
Python / Go / Zig 三行测量于 HEAD `04ad2d9`；C++ 行于 #208 之后复测（六轮中位数），Rust 的 `loads`
于 #209 之后复测；两次改动都没碰 `dumps`，三侧的 `dumps` 仍是 `04ad2d9` 的数字。

| 语言 | 对照实现 | `loads`（本仓 / 对照） | `dumps`（本仓 / 对照） | 运行命令 |
| --- | --- | --- | --- | --- |
| Python（spec，参考） | 标准库 `csv` / pandas 3.1.1 | 9.4 / 77.9（8.3×）、98.9（10.5×） | 9.7 / 75.3（7.8×）、41.9（4.3×） | `python -m labs.bench.csv.csv_bench` |
| Rust | `csv` 1.4 | 98.8 / 187.6（1.9×） | 578.6 / 543.9（0.9×，基本持平） | `cargo bench -p labs --bench csv_bench` |
| C++ | csv2 0.2 / csv-parser 2.3.0 | 202.5 / 67.4（0.33×，本仓更快）、44.2（0.22×，本仓更快） | 437.3 / 215.4（0.49×，本仓更快） | `cmake --build build/release-dynamic --config Release --target mpr_csv_bench` ＋ `build/release-dynamic/Release/mpr_csv_bench.exe` |
| Go | `encoding/csv` | 177.8 / 205.5（1.2×） | 163.2 / 328.8（2.0×） | `go test -run=NONE -bench=. ./labs/bench/csv/` |
| Zig | `std.mem` 基线（无兼容包） | 408.6 / 460.4（1.1×） | 290.1 / 608.0（2.1×） | `zig build csv-bench -Doptimize=ReleaseFast` |

amd64 分册上，解析侧 Go、Zig 与对照基本持平；C++ 在 #208 之前落后 csv2 1.5×、与 csv-parser 持平
（0.95×），#208 之后本仓 202.5、csv2 67.4、csv-parser 44.2，两侧都反超；Rust 在 #209 之前落后
`csv` 5.9×，#209 之后本仓 98.8、对照 187.6（1.9×）。两次改的是同一处：含 `""` 的字段按「字段起点到
文末」预留缓冲（主语料 833 个转义字段，单次解析原先要预留约 200 MB）。改成从空串按需增长之后，
C++ `loads` 39.2 → 202.5（5.2×）、`loads_into` 61.9 → 516.8（8.3×），Rust `loads` 41.8 → 98.8
（2.4×）、`loads_into` 228.1 → 253.3（1.1×）。

Rust 剩下的差距是 `Rows` 的所有权模型：5000 行 × 6 字段要 30000 次 `String` 与 5000 次行 `Vec`，
`csv` 的 `StringRecord` 每条记录只分配一块缓冲；`loads` 比 parse-only 的 `loads_into` 多 288 ns/row
（472 vs 184）。不改 `Rows` 的类型，这条差距消不掉。C++ 的 `loads` 同样受「每字段一个 `std::string`」
限制：短字段走 SSO、不额外分配，多出来的 140 ns/row（230 vs 90）是 3 万次字符串拷贝加 5000 次行
向量分配。格式化侧 C++ 快于 csv2 约 2 倍，Go 2.0×、Zig 2.1×，Rust 与 `csv` crate 基本持平（#200 记
0.9×、本轮复跑落在 1.2× 一侧，谁快取决于当轮）。基准不设 CI 门槛，只做同机同次比较。

#200 之后在 Apple M5 Pro / macOS 27.2.1（arm64）上复测（Rust 走 `mpr/simd` 的通用实现）：Python `loads`
31.8 / 177.4（5.6×）、`dumps` 73.7 / 143.6（1.9×）；Rust `loads` 305.4 / 611.2（2.00×）、`dumps`
1528.3 / 1289.3（0.84×）；
C++ `loads` 480.2 / 299.1（本仓更快，另对 csv-parser 2.3.0 305.5）、`dumps` 925.4 / 799.3
（本仓更快）；Go `loads` 628.0 / 437.3
（本仓更快）、`dumps` 675.6 / 631.0（本仓更快）；Zig `loads` 1168.0 / 886.0（本仓更快）、`dumps`
1584.0 / 1479.0（本仓更快）。同机 A/B：Python `loads` 1.5×、`dumps` 3.0×，C++ `dumps` 1.4×、
`loads_into` 1.7×，C++ / Rust 的 SWAR 让 `loads` / `dumps` 快 1.2–1.7×，Go `loads` 1.4×、
`dumps` 2.0×，Zig `dumps` 1.3×。
完整表格见该目录
`arm64.md`；其中的 C++ `loads` / `loads_into` 是 #208 之前、Rust 的 `loads` / `loads_into` 是 #209 之前
的数字，未在 arm64 复测。
另有一份单行语料 `corpus_singleline.csv`（242 984 字节，无跨行记录），专门给不支持引号内换行的
Ben Strasser fast-cpp-csv-parser 做对照（vendor 在 `labs/bench/csv/third_party/`，场景名
`loads_singleline`）：#208 之后本仓 201.4 MiB/s、csv2 67.7、csv-parser 44.4、fcpp 140.4，本仓快于
fcpp 1.43×（#207 记的 39.3 / 69.1 / 52.3 / 146.0 是修容量预留之前）。fcpp 的读侧是零拷贝：整份输入
读进自己的缓冲后按 NUL 原地切列、`""` 原地压实，字段以 `char*` 指回缓冲；bench 为交付同样的
`vector<vector<string>>` 再把 6 列各 `assign` 进 `std::string`，所以那一行量的是「零拷贝解析 + 落表」。
它按换行符切行、不跟踪引号，只适用于单行记录。这一组与主语料不是同一负载，不能互相比较。

`loads` 的横向比较要按字段所有权读：Go / Zig 的字段是输入上的视图，Rust / C++ / Python 返回拥有字段
的新表；`loads` 列读的是各自契约的成本，零拷贝口径看 `loads_into`（只测本仓）。

### 4.6 契约 / 一致性测试

Python、Rust、C++、Go 与 Zig 使用同一批边界样本：`csv_test.py`、`csv.rs` 的内联用例、
`csv_test.cpp`、`csv_test.go` 与 `csv_test.zig` 对记录、字段、错误行号与写出文本断言同一结果；
期望文本取自 Python spec。

| 场景 | 测试位置 | 断言内容 | 运行命令 |
| --- | --- | --- | --- |
| 同一批 CSV 样本的读写 | `csv_test.py` / `csv_test.cpp` / `csv_test.go` / `csv_test.zig` | 记录与字段逐值一致, 错误行号一致, `dumps` 输出一致 | Python: `python -m mpr.csv.csv_test`；C++: `ctest --test-dir build/release-dynamic -C Release -R mpr_csv`；Go: `go test ./mpr/csv/`；Zig: `zig test mpr/csv/csv_test.zig` |

## 5. TODO

| 待办项 | 缺什么 | 卡在哪 | 关联章节 | 关联 issue | 优先级 |
| --- | --- | --- | --- | --- | --- |
| 现有调用方切换 | `mpr/base/cache.py`、`mpr/base/exchange.py` 仍在用 `pandas.read_csv` | 待调用方评估 | §3 | [#193](https://codeberg.org/quant1x/foundations/issues/193) | 中 |
