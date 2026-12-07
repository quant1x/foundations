# `csv`：只依赖标准库的 CSV 行级读写

CSV 文本与文件的读写：读入得到记录表 `list[list[str]]`，每个字段都是原样的字符串，不做类型推断；
写出时按最小必要加引号，字段内的分隔符、引号与换行都能往返。另提供字节级零拷贝入口，字段以
`memoryview` 交给调用方传入的行工厂或类，直接构造行对象。**不做**表头语义、字段类型转换与
dataclass 字段名 / 类型注解的自动映射 —— 这些属于调用方；也**不**提供 `QUOTE_ALL` /
`QUOTE_NONNUMERIC` 等扩展引用模式与流式迭代。

## 1. 路线图

**当前位置**：Python spec 与 Rust / C++ 对等实现已落地 —— 文本读写、字节级零拷贝、失败约定与行覆盖
都在 `mpr/csv/` 下。下一步是按这份 spec 补 Go / Zig。

| 阶段 | 语言（角色） | 载体 / 文件 | 状态 | 说明 |
| --- | --- | --- | --- | --- |
| spec 定语义 | Python（spec） | `mpr/csv/csv.py` | 已落地 | 定 API、引号与失败口径，是各语言的准绳 |
| 生产实现 | Rust（生产） | `mpr/csv/csv.rs` | 已落地 | `mpr::csv`, 零三方依赖, `Cow` 字段零拷贝 |
| 扩展 | C++（存量依赖） | `mpr/csv/csv.h` / `csv.cpp` | 已落地 | `mpr_csv` 静态库, MSVC v143 + CMake, 与 Python 同批样本 |
| 扩展 | Go（工具链 / 对等） | — | 未落地 | 见 §5 TODO |
| 扩展 | Zig（技术储备） | — | 未落地 | 见 §5 TODO |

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

| 功能 | 样本（CSV） | python（spec） | rust | c++ | go | zig | 状态 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 解析文本 `loads` | `a,b`<br>`c,d` | `loads` | `loads` | `loads` | — | — | 已落地 |
| 读取文件 `load` | `a,b`<br>`c,d` | `load` | `load` | `load` | — | — | 已落地 |
| 格式化 `dumps` | `a,b`<br>`c,d` | `dumps` | `dumps` | `dumps` | — | — | 已落地 |
| 写出文件 `dump` | `a,b`<br>`c,d` | `dump` | `dump` | `dump` | — | — | 已落地 |
| 零拷贝解析 `loads_into` | `a,b`<br>`c,d` | `loads_into` | `loads_into` | `loads_into` | — | — | 已落地 |
| 零拷贝读文件 `load_into` | `a,b`<br>`c,d` | `load_into` | `load_into` | `load_into` | — | — | 已落地 |
| 零拷贝跳表头 | `a,b`<br>`c,d` | `header` | `IntoOptions::header` | `IntoOptions::header` | — | — | 已落地 |
| 视图字段 | `a,b` | `_parse_byte_field` | `Cow<str>` | `std::string_view` | — | — | 已落地 |
| 可替换方言 | `a;b` | `delimiter` / `quotechar` / `lineterminator` | `ReadOptions` / `WriteOptions` | `ReadOptions` / `WriteOptions` | — | — | 已落地 |
| 引号与转义 | `"a,b"`<br>`"c""d"` | `_parse_field` / `_parse_byte_field` / `_format_cell` | `parse_field` / `append_cell` | `parse_field` / `append_cell` | — | — | 已落地 |
| 引号内换行 | `"a`<br>`b"` | `_parse_field` / `_parse_byte_field` | `parse_field` | `parse_field` | — | — | 已落地 |
| BOM 处理 | `\ufeffa,b` | `loads` / `_strip_bom` | `strip_prefix` | `strip_bom` | — | — | 已落地 |
| 空行跳过 | `a`<br><br>`b` | `loads` / `_iter_byte_rows` | `loads_into` | `parse_into` | — | — | 已落地 |
| 空字段 | `a,,b`<br>`""` | `loads` / `_format_cell` | `parse_field` / `append_cell` | `parse_field` / `append_cell` | — | — | 已落地 |
| 单元格类型 | `true,1,1.5` | `_cell_text` | `Cell` | `Cell` | — | — | 已落地 |
| 失败带行号 | `"a` | `CsvError` | `CsvError` | `Error` | — | — | 已落地 |

## 3. 依赖

本模块无三方运行时依赖：Python 只用 `collections.abc` / `math` / `pathlib` / `typing` 等标准库；
C++ 只用 `<charconv>` / `<filesystem>` / `<string_view>` / `<variant>` 等标准库。解析器与格式化器
都是本模块自己实现，不转调标准库 `csv`，以保证各语言的语义由同一份 spec 决定。

**出向依赖（本模块依赖的东西）**：空，只用标准库。

**入向依赖（谁依赖本模块）**：暂无。现有 `pandas.read_csv` 调用方尚未切换（见 §5 TODO）。

## 4. 测试

### 4.1 单元测试

用例内联样本，不依赖网络或外部数据源；覆盖引号 / 转义 / 引号内换行、三种记录行尾、BOM、空行与
空字段、方言替换、写出时的类型转换、往返与幂等，以及文件读写的编码与失败约定；零拷贝入口另覆盖
视图引用、转义字段复制、表头跳过、缓冲类型与工厂参数错误。C++ 用例与 Python 使用同一批样本与
期望值。

| 语言 | 测试文件 | 用例数 | 运行命令 |
| --- | --- | --- | --- |
| Python（spec） | `mpr/csv/csv_test.py` | 56 | `python -m mpr.csv.csv_test` |
| Rust | `mpr/csv/csv.rs` 内联 `mod tests` | 29 | `cargo test -p quant1x-mpr --lib csv` |
| C++ | `mpr/csv/csv_test.cpp` | 75 条断言 | `cmake --build build/release-dynamic --target mpr_csv_test --config Release` ＋ `ctest --test-dir build/release-dynamic -C Release -R mpr_csv` |
| Go | — | — | 未落地 |
| Zig | — | — | 未落地 |

### 4.2 覆盖率

Python 门槛为 **100% 行覆盖与分支覆盖**：用例覆盖了文本解析器与字节解析器的每个状态、格式化器的每个类型分支。
C++ 用 OpenCppCoverage 0.9.9.0（MSVC PDB）复核，行覆盖 100%：`csv.cpp` 213 / 213、`csv.h` 21 / 21。
MSVC 的 `}` / `} else {` / `catch` 行不是可执行语句，按工具约定用
`--excluded_line_regex "^[[:space:]]*[}].*$"` 排除；OpenCppCoverage 只给行覆盖，分支覆盖未测。

| 语言 | 工具 | 门槛 | 运行命令 |
| --- | --- | --- | --- |
| Python | `coverage` | 100%（行 / 分支） | `python -m coverage run --branch --source=mpr.csv.csv -m mpr.csv.csv_test && python -m coverage report` |
| Rust | `cargo-llvm-cov` | 行 99.59%、函数 100%、区域 99.46% | `cargo llvm-cov --lib -p quant1x-mpr -- csv` |
| C++ | `OpenCppCoverage` | 100%（行） | `OpenCppCoverage.exe --sources mpr\\csv --excluded_sources mpr\\csv\\csv_test.cpp --excluded_line_regex "^[[:space:]]*[}].*$" --export_type=cobertura:temp\\mpr\\csv\\occ.xml -- build\\cov-dynamic\\Release\\mpr_csv_test.exe` |
| Go | — | — | 未落地 |
| Zig | — | — | 未落地 |

### 4.3 重复度

本模块不涉及 —— 本仓尚未引入 jscpd 门禁；模块内没有从其它模块复制的私有实现。

### 4.4 静态检查

| 语言 | 工具 | 运行命令 | 备注 |
| --- | --- | --- | --- |
| Python | `ruff` ＋ `pyright` | `python -m ruff check mpr/csv/csv*.py` ＋ `python -m pyright mpr/csv/csv*.py` | 规则集取根 `pyproject.toml` |
| Rust | `cargo fmt --check` ＋ `cargo clippy -- -D warnings` | `cargo fmt --check -p quant1x-mpr` ＋ `cargo clippy -p quant1x-mpr -- -D warnings` | 两者都要 |
| C++ | `clang-format --dry-run -Werror` | `clang-format --dry-run -Werror mpr/csv/csv.h mpr/csv/csv.cpp mpr/csv/csv_test.cpp` | `clang-tidy` 未纳入本模块门禁 |
| Go | — | 未落地 | — |
| Zig | — | 未落地 | — |

### 4.5 基准测试

本模块不涉及 —— 没有性能契约；CSV 面向配置表与行情表，规模由输入文件决定。

### 4.6 契约 / 一致性测试

Python、Rust 与 C++ 使用同一批边界样本：`csv_test.py`、`csv.rs` 的内联用例与 `csv_test.cpp` 对记录、
字段、错误行号与写出文本断言同一结果；C++ / Rust 用例的期望文本取自 Python spec。

| 场景 | 测试位置 | 断言内容 | 运行命令 |
| --- | --- | --- | --- |
| 同一批 CSV 样本的读写 | `csv_test.py` / `csv_test.cpp` | 记录与字段逐值一致, 错误行号一致, `dumps` 输出一致 | Python: `python -m mpr.csv.csv_test`；C++: `ctest --test-dir build/release-dynamic -C Release -R mpr_csv` |

## 5. TODO

| 待办项 | 缺什么 | 卡在哪 | 关联章节 | 关联 issue | 优先级 |
| --- | --- | --- | --- | --- | --- |
| Go / Zig 对等实现 | 两侧实现与用例 | 可选语言，待排期 | §1 / §2 / §4.1 | [#193](https://codeberg.org/quant1x/foundations/issues/193) | 低 |
| 现有调用方切换 | `mpr/base/cache.py`、`mpr/base/exchange.py` 仍在用 `pandas.read_csv` | 待调用方评估 | §3 | [#193](https://codeberg.org/quant1x/foundations/issues/193) | 中 |
