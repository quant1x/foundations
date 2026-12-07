# `csv`：只依赖标准库的 CSV 行级读写

CSV 文本与文件的读写：读入得到记录表 `list[list[str]]`，每个字段都是原样的字符串，不做类型推断；
写出时按最小必要加引号，字段内的分隔符、引号与换行都能往返。另提供字节级零拷贝入口，字段以
`memoryview` 交给调用方传入的行工厂或类，直接构造行对象。**不做**表头语义、字段类型转换与
dataclass 字段名 / 类型注解的自动映射 —— 这些属于调用方；也**不**提供 `QUOTE_ALL` /
`QUOTE_NONNUMERIC` 等扩展引用模式与流式迭代。

## 1. 路线图

**当前位置**：Python spec 已落地 —— 文本读写、字节级零拷贝、失败约定与 100% 行 / 分支覆盖都在
`mpr/csv/csv.py` 与 `mpr/csv/csv_test.py`。下一步是按这份 spec 补 Rust 对等实现，再按需补
C++ / Go / Zig。

| 阶段 | 语言（角色） | 载体 / 文件 | 状态 | 说明 |
| --- | --- | --- | --- | --- |
| spec 定语义 | Python（spec） | `mpr/csv/csv.py` | 已落地 | 定 API、引号与失败口径，是各语言的准绳 |
| 生产实现 | Rust（生产） | — | 未落地 | 见 §5 TODO |
| 扩展 | C++（存量依赖） | — | 未落地 | 见 §5 TODO |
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

| 功能 | 样本（CSV） | python（spec） | rust | c++ | go | zig | 状态 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 解析文本 `loads` | `a,b`<br>`c,d` | `loads` | — | — | — | — | 部分落地（缺 rust） |
| 读取文件 `load` | `a,b`<br>`c,d` | `load` | — | — | — | — | 部分落地（缺 rust） |
| 格式化 `dumps` | `a,b`<br>`c,d` | `dumps` | — | — | — | — | 部分落地（缺 rust） |
| 写出文件 `dump` | `a,b`<br>`c,d` | `dump` | — | — | — | — | 部分落地（缺 rust） |
| 零拷贝解析 `loads_into` | `a,b`<br>`c,d` | `loads_into` | — | — | — | — | 部分落地（缺 rust） |
| 零拷贝读文件 `load_into` | `a,b`<br>`c,d` | `load_into` | — | — | — | — | 部分落地（缺 rust） |
| 零拷贝跳表头 | `a,b`<br>`c,d` | `header` | — | — | — | — | 部分落地（缺 rust） |
| 视图字段 | `a,b` | `_parse_byte_field` | — | — | — | — | 部分落地（缺 rust） |
| 可替换方言 | `a;b` | `delimiter` / `quotechar` / `lineterminator` | — | — | — | — | 部分落地（缺 rust） |
| 引号与转义 | `"a,b"`<br>`"c""d"` | `_parse_field` / `_parse_byte_field` / `_format_cell` | — | — | — | — | 部分落地（缺 rust） |
| 引号内换行 | `"a`<br>`b"` | `_parse_field` / `_parse_byte_field` | — | — | — | — | 部分落地（缺 rust） |
| BOM 处理 | `\ufeffa,b` | `loads` / `_strip_bom` | — | — | — | — | 部分落地（缺 rust） |
| 空行跳过 | `a`<br><br>`b` | `loads` / `_iter_byte_rows` | — | — | — | — | 部分落地（缺 rust） |
| 空字段 | `a,,b`<br>`""` | `loads` / `_format_cell` | — | — | — | — | 部分落地（缺 rust） |
| 单元格类型 | `true,1,1.5` | `_cell_text` | — | — | — | — | 部分落地（缺 rust） |
| 失败带行号 | `"a` | `CsvError` | — | — | — | — | 部分落地（缺 rust） |

## 3. 依赖

本模块无三方运行时依赖：Python 只用 `collections.abc` / `math` / `pathlib` / `typing` 等标准库。
解析器与格式化器都是本模块自己实现，不转调标准库 `csv`，以保证各语言的语义由同一份 spec 决定。

**出向依赖（本模块依赖的东西）**：空，只用标准库。

**入向依赖（谁依赖本模块）**：暂无。现有 `pandas.read_csv` 调用方尚未切换（见 §5 TODO）。

## 4. 测试

### 4.1 单元测试

用例内联样本，不依赖网络或外部数据源；覆盖引号 / 转义 / 引号内换行、三种记录行尾、BOM、空行与
空字段、方言替换、写出时的类型转换、往返与幂等，以及文件读写的编码与失败约定；零拷贝入口另覆盖
视图引用、转义字段复制、表头跳过、缓冲类型与工厂参数错误。

| 语言 | 测试文件 | 用例数 | 运行命令 |
| --- | --- | --- | --- |
| Python（spec） | `mpr/csv/csv_test.py` | 56 | `python -m mpr.csv.csv_test` |
| Rust | — | — | 未落地 |
| C++ | — | — | 未落地 |
| Go | — | — | 未落地 |
| Zig | — | — | 未落地 |

### 4.2 覆盖率

Python 门槛为 **100% 行覆盖与分支覆盖**：用例覆盖了文本解析器与字节解析器的每个状态、格式化器的每个类型分支。

| 语言 | 工具 | 门槛 | 运行命令 |
| --- | --- | --- | --- |
| Python | `coverage` | 100%（行 / 分支） | `python -m coverage run --branch --source=mpr.csv.csv -m mpr.csv.csv_test && python -m coverage report` |
| Rust | — | — | 未落地 |
| C++ | — | — | 未落地 |
| Go | — | — | 未落地 |
| Zig | — | — | 未落地 |

### 4.3 重复度

本模块不涉及 —— 本仓尚未引入 jscpd 门禁；模块内没有从其它模块复制的私有实现。

### 4.4 静态检查

| 语言 | 工具 | 运行命令 | 备注 |
| --- | --- | --- | --- |
| Python | `ruff` ＋ `pyright` | `python -m ruff check mpr/csv/csv*.py` ＋ `python -m pyright mpr/csv/csv*.py` | 规则集取根 `pyproject.toml` |
| Rust | — | 未落地 | — |
| C++ | — | 未落地 | — |
| Go | — | 未落地 | — |
| Zig | — | 未落地 | — |

### 4.5 基准测试

本模块不涉及 —— 没有性能契约；CSV 面向配置表与行情表，规模由输入文件决定。

### 4.6 契约 / 一致性测试

本模块不涉及 —— 当前只有 Python spec，跨语言对拍在 Rust 落地后补（§5 TODO）。

## 5. TODO

| 待办项 | 缺什么 | 卡在哪 | 关联章节 | 关联 issue | 优先级 |
| --- | --- | --- | --- | --- | --- |
| Rust 对等实现 | `mpr/csv/csv.rs` 与用例，覆盖全部方言、引号、错误行号、文件读写与零拷贝入口 | 无技术阻塞，待排期 | §1 / §2 / §4.1 | [#193](https://codeberg.org/quant1x/foundations/issues/193) / [#194](https://codeberg.org/quant1x/foundations/issues/194) | 高 |
| C++ / Go / Zig 对等实现 | 三侧实现与用例 | 可选语言，待 Rust 落地后再排期 | §1 / §2 / §4.1 | [#193](https://codeberg.org/quant1x/foundations/issues/193) | 低 |
| 现有调用方切换 | `mpr/base/cache.py`、`mpr/base/exchange.py` 仍在用 `pandas.read_csv` | 待 Rust 落地与调用方评估 | §3 | [#193](https://codeberg.org/quant1x/foundations/issues/193) | 中 |
