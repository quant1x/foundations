# `yaml`：只依赖标准库的 YAML 读取与保注释格式化

配置型 YAML 的读写：解析成普通数据值的同时保留注释与空行的位置，写出时按统一版式重新排版、
把注释落回原条目。**不做** YAML 1.2 全量实现：`%` 指令、行内 `--- content` 与多行引号标量
都不支持，命中时给出明确失败；也**不**校验业务字段、不改写调用方文件。

## 1. 路线图

**当前位置**：五门语言均已落地 —— Python 定语义，Rust / C++ / Go / Zig 对等实现，
解析、格式化、注释保真与失败约定一致；锚点 / 别名、core 标签、多文档流五门都已实现。用例：
Python 95 条、Rust 83 条、C++ 401 条断言、Go 89 条、Zig 54 组。开发期用 Python 生成仓内 201 个
YAML 的格式化文本，各实现对等输出的逐字节对拍在每轮改动后重跑。调用方已切到本实现
（`mpr/config` 与 `labs/sta`），不再经 PyYAML。

| 阶段 | 语言（角色） | 载体 / 文件 | 状态 | 说明 |
| --- | --- | --- | --- | --- |
| spec 定语义 | Python（spec） | `mpr/yaml/yaml.py` | 已落地 | 定 API、类型表、版式与失败口径, 是各语言的准绳 |
| 生产实现 | Rust（生产） | `mpr/yaml/yaml.rs` | 已落地 | `mpr::yaml`, 零三方依赖, 与 Python 逐字节对拍 |
| 扩展 | C++（存量依赖） | `mpr/yaml/yaml.h` / `yaml.cpp` | 已落地 | `mpr_yaml` 静态库, MSVC v143 + CMake |
| 扩展 | Go（工具链 / 对等） | `mpr/yaml/yaml.go` | 已落地 | 包 `yaml`, 零三方依赖 |
| 扩展 | Zig（技术储备） | `mpr/yaml/yaml.zig` | 已落地 | `mpr_yaml` 测试目标, `zig build test` |

## 2. 功能清单

**统一口径**：`loads` / `load` 返回 `Document`，数据经节点树读取；Python / Rust / Go 另有普通值快照
（`Document.value` / `Document::value` / `Document.Value`），C++ / Zig 只提供节点树入口。`dumps` /
`dump` 在各语言都接受本语言的 `Document`。语法错误的表达按语言习惯：Python 抛 `YamlError`，Rust
返回 `ErrorKind::Syntax`，C++ 抛 `Error`，Go 返回 `*Error`，Zig 返回 `ParseResult.failure`；未实现
写法分别对应 `YamlUnsupportedError` / `ErrorKind::Unsupported` / `ErrorKind::unsupported` /
`KindUnsupported` / `.unsupported`。失败都带 1 起算行号。版式固定为 2 空格缩进、LF 行尾、非空文档
末尾一个换行；注释文本原样保留，缩进按所在条目规整。类型解析只认 `null` / `~`、布尔（`true` /
`false` 与 `yes` / `no` / `on` / `off`，大小写不敏感）、整数（十进制、`0b`、`0o`、`0x`）与浮点数
（含 `.inf` / `.nan`），`YYYY-MM-DD` 按 PyYAML 口径解析成日期，其余都是字符串；带时间的完整时间戳、
前导零数字（如 `0049`）与旧式八进制（`010`）保持字符串，不做隐式转换。映射键一律按字符串处理，不做类型解析。整数宽度：Python 无界，其余四门按
`i64` 承载，超出范围报错。

「样本」是该功能的最小输入，`<br>` 表示换行，按文件原文抄写即可。`loads` / `load` / `dumps` /
`dump` 四行的 `a: 1` 只表示「任意一份单文档」，多文档、锚点、标签等样本才是对应语法的形状。

| 功能 | 样本（YAML） | python（spec） | rust | c++ | go | zig | 状态 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 解析文本 `loads` | `a: 1` | `loads` | `loads` | `loads` | `Loads` | `loads` | 已落地 |
| 读取文件 `load` | `a: 1` | `load` | `load` | `load` | `Load` | `load` | 已落地 |
| 格式化 `dumps` | `a: 1` | `dumps` | `dumps` | `dumps` | `Dumps` | `dumps` | 已落地 |
| 写出文件 `dump` | `a: 1` | `dump` | `dump` | `dump` | `Dump` | `dump` | 已落地 |
| 多文档 `loads_all` | `---`<br>`a: 1`<br>`---`<br>`b: 2` | `loads_all` | `loads_all` | `loads_all` | `LoadsAll` | `loadsAll` | 已落地 |
| 多文档 `load_all` | `---`<br>`a: 1`<br>`---`<br>`b: 2` | `load_all` | `load_all` | `load_all` | `LoadAll` | `loadAll` | 已落地 |
| 多文档 `dumps_all` | `---`<br>`a: 1`<br>`---`<br>`b: 2` | `dumps_all` | `dumps_all` | `dumps_all` | `DumpsAll` | `dumpsAll` | 已落地 |
| 锚点 / 别名 | `a: &x 1`<br>`b: *x` | `_Parser.anchors` | `Parser.anchors` | `Parser::anchors_` | `parser.anchors` | `Parser.anchors` | 已落地 |
| core 标签 | `a: !!str 1`<br>`b: !!seq [1]` | `_CORE_TAGS` | `CORE_TAGS` | `core_tags` | `coreTags` | `core_tags` | 已落地 |
| 合并键 `<<` | `<<: {x: 1}` | `_merge_sources` | `merge_sources` | `merge_sources` | `mergeSources` | `mergeSources` | 已落地 |
| 复杂键 `? ` | `? key`<br>`: 1` | `_add_explicit` | `add_explicit` | `add_explicit` | `addExplicit` | `addExplicit` | 已落地 |
| 日期标量 | `d: 2004-03-31` | `datetime.date` | `Date` | `Date` | `Date` | `Date` | 已落地 |
| 注释保真 | `# 头注释`<br>`a: 1  # 行尾` | `Document` / `MappingEntry` / `SequenceItem` | 同名 `head` / `trailing` | `MappingEntry` / `SequenceItem` | `MappingEntry` / `SequenceItem` | `MappingEntry` / `SequenceItem` | 已落地 |
| 类型解析 | `a: null`<br>`b: true`<br>`c: 0x1f`<br>`d: 1.5` | `_resolve_plain` | `resolve_plain` | `resolve_plain` | `resolvePlain` | `resolvePlain` | 已落地 |

支持的写法：块映射、块序列（含无缩进序列与 `-   key` 的键列缩进）、单行与跨行流式集合、单双引号、
字面 / 折叠块标量（含 `-` / `+` 截断与显式缩进位）、跨行裸标量、锚点与别名、core 标签
（`!!str` / `!!int` / `!!float` / `!!bool` / `!!null` / `!!map` / `!!seq`）、多文档流
（列首的 `---` / `...`）、合并键 `<<`、复杂键（`? key` + `: value`）。未实现：`%` 指令、
行内 `--- content`；
多行双引号 / 单引号标量按语法错误拒绝。

### 2.1 两层 API

节点树保留注释；普通值是丢弃注释后的快照，只有 Python / Rust / Go 提供。

| 层 | 定位 | python（spec） | rust | c++ | go | zig |
| --- | --- | --- | --- | --- | --- | --- |
| 节点树 | 需要保留注释或检查注释位置时用 | `Document` / `Mapping` / `Sequence` / `Scalar` | `Document` / `Mapping` / `Sequence` / `Scalar` | `Document` / `Value` / `Mapping` / `Sequence` | `Document` / `Scalar` / `Mapping` / `Sequence` | `Document` / `Node` / `Value` / `Mapping` / `Sequence` |
| 普通值 | 只关心数据时用 | `Document.value`、`dumps(value)` | `Document::value`、`Document::from_value` | — | `Document.Value`、`NewDocument` | — |

**注释归属**：条目之前的独立注释与空行属于该条目 (`head`)；行尾注释属于该条目 / 项 (`trailing`)；
文件首尾的注释属于 `Document.head` / `Document.tail`。块末尾的注释若下一行已回到外层缩进，则归属
外层下一条目；块标量内部的 `#` 是内容，不是注释。格式化只规整缩进与空白，注释文本（含 `#`）
除行尾空白外不改。

## 3. 依赖

本模块无三方运行时依赖：Python 只用 `math` / `re` / `dataclasses` / `pathlib` / `typing` 等标准库，
Rust / C++ / Go / Zig 只用各自标准库。这是硬约束：`mpr` 随 `panshi` 分发，YAML 读取不应把 PyYAML
变成基础库的运行前置。

**出向依赖（本模块依赖的东西）**：空，只用标准库。

**入向依赖（谁依赖本模块）**：

| 调用方 | 用途 | 备注 |
| --- | --- | --- |
| `mpr/config` | 读 `quant1x.yaml` | 解析失败转成 `ValueError`, 由调用方按普通配置错误处理 |
| `labs/sta` | 读会计档案、规则、报表样例 | 48 处读取与 11 处写出都走本模块, 写出按统一版式重排 |

## 4. 测试

### 4.1 单元测试

用例内联样本，不依赖网络或外部数据源；覆盖类型解析、块 / 流式集合、块标量、注释四种位置、
往返与幂等、CRLF / BOM、文件写出与失败约定。

| 语言 | 测试文件 | 用例数 | 运行命令 |
| --- | --- | --- | --- |
| Python（spec） | `mpr/yaml/yaml_test.py` | 95 | `python -m mpr.yaml.yaml_test` |
| Rust | `mpr/yaml/yaml_test.rs` | 83 | `cargo test -p quant1x-mpr --lib yaml` |
| C++ | `mpr/yaml/yaml_test.cpp` | 401 条断言 | `cmake --build --preset release-dynamic && ctest --test-dir build/release-dynamic -C Release -R mpr_yaml` |
| Go | `mpr/yaml/yaml_test.go` | 89 | `go test ./mpr/yaml/` |
| Zig | `mpr/yaml/yaml_test.zig` | 54 | `zig test mpr/yaml/yaml_test.zig` 或 `zig build test` |

### 4.2 覆盖率

口径按语言默认；Python 记行覆盖。本模块把门槛收紧到 **100% 行覆盖与分支覆盖**：对拍下一门语言
之前，Python spec 的每一行、每个分支都必须有用例经过。不可达的防御点按覆盖工具约定排除：`_FlowParser`
的三处 EOF 分支在 `_parse_flow_at` 先做括号配平之后不可达（`# pragma: no cover`），两处流式标量
扫描循环在配平后必然由 `break` 退出（`# pragma: no branch`），其余全部覆盖。

| 语言 | 工具 | 门槛 | 运行命令 |
| --- | --- | --- | --- |
| Python | `coverage` | 100%（行 / 分支） | `python -m coverage run --branch --source=mpr.yaml.yaml -m mpr.yaml.yaml_test && python -m coverage report` |
| Rust | `cargo-llvm-cov` | 100%（行 / 函数 / 区域） | `cargo llvm-cov --lib -p quant1x-mpr -- yaml` |
| C++ | `llvm-cov` / `OpenCppCoverage` | 100%（行 / 区域 / 函数 / 分支；OpenCppCoverage 行） | `clang++ -fprofile-instr-generate -fcoverage-mapping` ＋ `llvm-profdata` / `llvm-cov`；OpenCppCoverage 命令见 §4.2 |
| Go | `go test -cover` | 100%（语句） | `go test -cover ./mpr/yaml/` |
| Zig | `kcov`（DWARF，Linux / macOS） | 100%（行，Linux / WSL） | `zig test ... -O Debug -fllvm --test-no-exec` ＋ `kcov --include-pattern=mpr/yaml/yaml.zig` |

Rust 用 `cargo-llvm-cov` 复核：行 2023 / 2023、函数 127 / 127、区域 2389 / 2389 均为 100%。区域
原本缺 27 个，都是 `?` 错误传播与 `&&` / `||` 单边路径，逐个用最小失败输入补齐（根节点 Tab 缩进、
紧凑映射里的合并键、块标量指示符非法、流式标量转义非法等）；锚点 / 标签 / 多文档补进来后，
`finish` 的无标签路径与 `rebase` 的行号偏移也逐个补了用例。

C++ 用 clang 插桩复核：行 1991 / 1991、区域 1552 / 1552、函数 97 / 97、分支 1192 / 1192，四项均为
100%，未加排除标注。`FlowParser` 只在引号扫描保留显式的块尾判断，其余配平后不可达的边界读取改用
`at()`；`dump` 在 `close()` 后检查流状态。`dump` 的写失败分支用 Windows 文件锁（`LockFile`）触发，
覆盖了缓冲区直到 `close()` 才失败的路径。

OpenCppCoverage 0.9.9.0（MSVC PDB）复核行覆盖：用 `/Od /Zi` 编译、`/DEBUG` 链接（普通 Release
没有 PDB），`yaml.cpp` 1341 / 1341、`yaml.h` 10 / 10，均为 100%。MSVC 会把 `}` / `} else {` / `catch`
行单独映射成序列点，未排除时行数会多出一截且都算未执行；这些行不是可执行语句，按工具约定用
`--excluded_line_regex "^[[:space:]]*[}].*$"` 排除。OpenCppCoverage 只给行覆盖，分支仍以
llvm-cov 为准。

```bat
cmake -S . -B build/cov-dynamic -G "Visual Studio 17 2022" -A x64 -T v143 ^
  -DCMAKE_TOOLCHAIN_FILE=build/release-dynamic/generators/conan_toolchain.cmake ^
  -DCMAKE_CONFIGURATION_TYPES=Release ^
  -DCMAKE_CXX_FLAGS_RELEASE="/Od /Zi" -DCMAKE_EXE_LINKER_FLAGS_RELEASE="/DEBUG"
cmake --build build/cov-dynamic --target mpr_yaml_test --config Release
OpenCppCoverage.exe --sources "%CD%\mpr\yaml" ^
  --excluded_sources "%CD%\mpr\yaml\yaml_test.cpp" ^
  --excluded_line_regex "^[[:space:]]*[}].*$" ^
  --export_type=cobertura:temp\occ.xml -- build\cov-dynamic\Release\mpr_yaml_test.exe
```

Zig 仍没有官方的 `zig test --coverage`（上游 #352 未实现），`-ffuzz` 的 sancov 插桩在 PE/COFF
上也编不过。但 kcov 走 DWARF、不需要插桩，可以在 Linux / macOS 上直接测 Zig。在本机用 Windows
版 Zig 0.17.1 交叉编译出 Linux 目标，再在 WSL（Debian，kcov 43）里跑：

```bash
zig test mpr/yaml/yaml_test.zig -target x86_64-linux -O Debug -fllvm \
    -femit-bin=temp/mpr/yaml/yaml_test_linux --test-no-exec
kcov --include-pattern=yaml.zig temp/mpr/yaml/kcov temp/mpr/yaml/yaml_test_linux
```

得到 `yaml.zig` 行覆盖 1211 / 1211（100%），54 组用例。`-fllvm` 必须保留：Zig 0.15 起 x86_64
Debug 默认走自研后端，kcov 会静默得到 0/0。Windows 原生没有 kcov，需在 WSL / Linux 容器里跑
Linux 目标；`zig-cov` 也是 Linux / macOS 方案，PE/COFF 尚未支持。

Windows 宿主交叉编译时 DWARF 里的源路径是 `D:\...` 且目录分隔符混用，kcov 在 Linux 上按原样
拼路径，打不开就静默跳过、报告为空。做法是在临时目录里按 DWARF 的路径复刻一棵树再把源码拷进去，
让 kcov 从这棵树里读源码；`--include-pattern=yaml.zig` 只按文件名筛，不参与路径拼接。kcov 的
`codecov.json` 还记录每行的 `taken/total`，那是行内基本块（含 `try` 的错误返回与分配失败），
不是分支覆盖；Zig 侧只以行覆盖为准。

### 4.3 重复度

本模块不涉及 —— 本仓尚未引入 jscpd 门禁；模块内没有从其它模块复制的私有实现。

### 4.4 静态检查

| 语言 | 工具 | 运行命令 | 备注 |
| --- | --- | --- | --- |
| Python | `ruff` ＋ `pyright` | `python -m ruff check mpr/yaml/yaml*.py` ＋ `python -m pyright mpr/yaml/yaml*.py` | 规则集取根 `pyproject.toml` |
| Rust | `cargo fmt --check` ＋ `cargo clippy -- -D warnings` | `cargo fmt --check -p quant1x-mpr` ＋ `cargo clippy -p quant1x-mpr -- -D warnings` | 两者都要 |
| C++ | `clang-format --dry-run -Werror` | `clang-format --dry-run -Werror mpr/yaml/yaml.h mpr/yaml/yaml.cpp mpr/yaml/yaml_test.cpp` | `clang-tidy` 未纳入本模块门禁 |
| Go | `gofmt -l` ＋ `go vet` | `gofmt -l mpr/yaml/` ＋ `go vet ./mpr/yaml/` | 两者都要 |
| Zig | `zig fmt --check` ＋ `zig build test` | `zig fmt --check mpr/yaml/yaml.zig mpr/yaml/yaml_test.zig` ＋ `zig build test` | 两者都要 |

### 4.5 基准测试

本模块不涉及 —— 没有性能契约；解析器面向配置文件，规模由输入文件决定。

### 4.6 契约 / 一致性测试

跨语言一致性已在开发期对拍：Python 对仓内 201 个 YAML（`labs` / `panshi` / `scripts` /
`docs/finance`）生成格式化文本，Rust / C++ / Go / Zig 的 `dumps` 输出逐字节一致，且各侧二次
格式化稳定。对拍程序一次性使用、不入库；期望值只由 Python 生成，其余语言只做比对。

## 5. TODO

当前无待办项。
