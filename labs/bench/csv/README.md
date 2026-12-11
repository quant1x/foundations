# csv：五语言 CSV 解析与格式化的生态对照基准

五份 harness 各用原生工具链构建、各测各的：Python 走 `python -m`，Rust 走 `cargo bench`，
C++ 走根目录 CMake 的 `mpr_csv_bench`，Go 走 `go test -bench`，Zig 走 `zig build csv-bench`；
没有跨语言绑定，也不把 CSV 包进别的语言。

每门语言除本仓实现外，都取该语言生态里的对照实现，读同一份 `corpus.csv`、跑同一组场景，
打印同一组字段（`scene= lib= rows= fields= bytes= med_ms= mib_per_sec= ns_per_row=`），可直接对表。

机器与结果按架构分册：固定口径（语料、场景、对照调用方式、边界）留在本文件，机器、运行命令与
数字各写一份。两份分册的章节与表头对齐 —— 换机器时照同一骨架加一份，不要把两台的数字混进一份。

| 架构 | 机器 | 系统 | 备注 | 分册 |
| --- | --- | --- | --- | --- |
| amd64 | 12th Gen Intel(R) Core(TM) i7-12700T，20 逻辑核 | Windows 11 x86_64 | 五侧齐全 | [amd64.md](amd64.md) |
| arm64 | Apple M5 Pro，15 逻辑核 | macOS 27.2.1 | Rust 走 `mpr/simd` 的通用实现 | [arm64.md](arm64.md) |

## 语料

`corpus.csv` 是本目录唯一输入，五侧只读、不写：**5000 行 × 6 字段，244 650 字节**，UTF-8
无 BOM、LF 行尾。每条记录 `code,name,price,volume,flag,note`：

| 列 | 内容 |
| --- | --- |
| `code` | `sh600000` 起逐行递增的 6 位代码 |
| `name` | 4 个中文名轮转（各 12 字节，走多字节路径） |
| `price` | 整数，按 `1000 + (i × 37) % 90000` 取值 |
| `volume` | 整数 |
| `flag` | `true` / `false` 交替 |
| `note` | 6 种轮转：普通、含逗号、含转义引号、引号内换行、空字段、中文字段 |

`note` 的第 4 种带换行，因此约 1/6 的记录跨两行 —— 解析器要按引号状态跨行读，而不是按行切分。
改动语料等于换负载，两份分册的结果与 `csv.md` §4.5 必须同批更新。

另有 `corpus_singleline.csv`：与主语料同构（同样 5000 行 × 6 字段，242 984 字节），只把 `note`
的第 4 种从引号内换行改成 `line break`。它只服务**不支持引号内换行**的解析器（目前是
Ben Strasser 的 fast-cpp-csv-parser），场景名 `loads_singleline`；两份语料的数字不能互相比较。

## 负载

三个场景，五侧同名同口径：

| 场景 | 做什么 |
| --- | --- |
| `loads` | 整份文本解析成记录表；每次迭代重新分配整张表，结果写进 volatile / `black_box` 防止被优化掉 |
| `dumps` | 已解析的记录表格式化成文本；`bytes` 取输出文本长度 |
| `loads_into` | 零拷贝行构造：工厂只取首字段，其余字段仍要解析；生态里无对应 API，只测本仓 |

对照实现与调用方式：

| 语言 | 本仓 | 对照实现 | 对照侧怎么调用 |
| --- | --- | --- | --- |
| Python | `mpr.csv` | 标准库 `csv`；pandas 3.1.1 | `csv.reader` / `csv.writer`；`read_csv(dtype=str, na_filter=False)` / `to_csv` |
| Rust | `mpr::csv` | `csv` 1.4 | `Reader::records()` 逐条 `StringRecord`；`Writer::write_record` |
| C++ | `mpr::csv` | csv2 0.2；csv-parser 2.3.0 | `Reader::parse_view` + 每格 `read_value` 还原转义；`Writer::write_rows`；`parse_no_header` + 每格 `get<std::string>` |
| C++ | `mpr::csv` | fast-cpp-csv-parser（vendor，单行语料） | `io::CSVReader<6, trim_chars<>, double_quote_escape<',','"'>>` 逐行 `read_row` 到 6 个 `std::string`；该库读侧零拷贝，字段以 `char*` 给出，这里每格再 `assign` 一次 |
| Go | `mpr.csv` | `encoding/csv` | `Reader.ReadAll`；`Writer.WriteAll` + `Flush` |
| Zig | `mpr.csv` | **无兼容包** | 只用 `std.mem` 的按字节切分（不还原 `""`、不去 BOM），当作"自己写"的成本下限 |

Zig 生态现存的 CSV 包（`DISTREAT/zig-csv`、`beho/zig-csv`、`bensu/csv-zig` 等）都停在 Zig
0.11 / 0.12 的 `std.fs.File.Reader` 与 `std.io` 时代，与 0.17 的 `std.Io` 不兼容，无法直接拉进来跑；
硬要对照只能 vendor 旧包再移植，测到的也不是那个包原样。因此 Zig 这一行是与标准库切分基线比，
并在分册的结果里标明它是基线而非第三方库。

**读数的含义**：`loads` 那一列不是"同算法快慢"—— 各语言按自己的返回类型交付记录表：

| 语言 | `loads` 的字段 | 字段是否复制 | 与自身 `loads_into` 的关系 |
| --- | --- | --- | --- |
| Python | `list[list[str]]` | 复制（切片成 `str`） | `loads_into` 是字节级另实现，两列不可比 |
| Rust | `Vec<Vec<String>>` | 复制（`to_owned`） | `loads` 明显慢于 `loads_into` |
| C++ | `vector<vector<string>>` | 复制（构造 `std::string`） | `loads` 慢于 `loads_into`，差的是每字段一个 `std::string` 与每行一次 `std::vector` |
| Go | `[][]string` | 不复制（子串共享底层数组） | 两者同量级 |
| Zig | `[]const []const u8` | 不复制（指向输入） | 两者基本相同 |

Go / Zig 把字段"借"给调用方，行对象存活期间输入不能释放；Python / Rust / C++ 返回拥有字段的新表，
表可以脱离输入。两种契约都合理，但读数时要知道：`loads` 的跨语言倍率读的是"按各自契约返回一张表"
的成本；`loads_into` 才是零拷贝口径的对照（生态里没有等价 API，只测本仓；Python 的字节实现慢，不能
当成解析上限）。

Zig 那一行还要再扣一层分配器：`csv_bench.zig` 每轮用 `std.heap.ArenaAllocator` 分配「每行一组切片」，
都是 bump 分配；`round.deinit()` 又在 `defer` 里、跑在计时窗口之后，整块回收不计入耗时。C++ / Rust 的
`Rows` 走系统分配器，析构发生在计时区间内。所以 Zig 的 `loads` 与它自己的 `loads_into` 几乎相等——
落表在这套分配器下不花钱，那个数读的是解析本身。Zig 的入口本来就显式收 `Allocator`，用 arena 是调用方
的正常选择；只是跨语言对表时要把这一段扣掉。

单行语料上的 fast-cpp-csv-parser 也要按这条读：它读侧零拷贝（字段以 `char*` 指回内部缓冲），但对照组
为交付同样的 `vector<vector<string>>` 把 6 列各 `assign` 了一次，所以它落在 `loads` 列、量的仍是
「零拷贝解析 + 落表」；拿它跟本仓 `loads_into` 比会把「落表」这段成本算反。

计时口径：预热一次后重复 9 次取中位数；Go 由 `-bench` 自适应迭代次数，指标按实际迭代数折算。
每个数字的会话数、HEAD 与机器状态写在各分册里。所有场景只在内存里跑，不测 `load` / `dump` 的文件
IO —— 那部分由页缓存与磁盘主导，属 [../wal](../wal/) 的口径。

## 口径与边界

- 只做同机、同次运行的相对比较；结果受 CPU 频率、后台负载与预热影响，不设 CI 门槛。
- 对照侧的入参都是"已读入内存的同一份文本/字节"，不含文件 IO；`bytes` 用各自输出文本长度。
- 对照实现只用于基准，不进入任何生产依赖：Rust 的 `csv` 在 `labs` 的 `[dev-dependencies]`，C++ 的
  csv2 只在 `mpr_csv_bench` 目标上链接。
- Python 是 spec 侧，用于确认语义一致的实现大概在什么量级，不作性能基线。
- Zig 的对照是 `std.mem` 基线而非第三方库（原因见「负载」一节）；它不还原 `""`、不去 BOM，与
  `mpr.csv` 的工作量并不等价。
- 数字变化时同步更新对应分册与 [../../mpr/csv/csv.md](../../../mpr/csv/csv.md) §4.5。
