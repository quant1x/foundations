# `yaml`：只依赖标准库的 YAML 读取与保注释格式化

配置型 YAML 的读写：解析成普通 Python 值的同时保留注释与空行的位置，写出时按统一版式重新排版、
把注释落回原条目。**不做** YAML 1.2 全量实现：锚点与别名、标签、多文档、复杂键、多行双引号标量
都不支持，命中时抛明确异常；也**不**校验业务字段、不改写调用方文件。

## 1. 路线图

**当前位置与下一步**：Python spec 与 Rust 生产实现均已落地 —— 解析、格式化、注释保真与失败约定在
`yaml.py` / `yaml.rs` 两侧对齐，用例分别为 63 条与 48 条；开发期用 Python 生成 201 份仓内 YAML 的
格式化文本，Rust 输出逐字节一致且二次格式化稳定。C++ / Go / Zig 为可选对等实现，随需要再排。

| 阶段 | 语言（角色） | 载体 / 文件 | 状态 | 说明 |
| --- | --- | --- | --- | --- |
| spec 定语义 | Python（spec） | `mpr/yaml/yaml.py` | 已落地 | 定 API、类型表、版式与失败口径, 是各语言的准绳 |
| 生产实现 | Rust（生产） | `mpr/yaml/yaml.rs` | 已落地 | `mpr::yaml`, 零三方依赖, 与 Python 逐字节对拍 |
| 扩展 | C++（存量依赖） | — | 未落地 | 可选语言, 见 §5 TODO |
| 扩展 | Go（工具链 / 对等） | — | 未落地 | 可选语言, 见 §5 TODO |
| 扩展 | Zig（技术储备） | — | 未落地 | 可选语言, 见 §5 TODO |

## 2. 功能清单

**统一口径**：`loads` / `load` 返回 `Document`，数据经 `Document.value` / `Document::value` 取普通
映射 / 序列 / 标量；`dumps` / `dump` 在 Python 侧接受 `Document` 或普通值，Rust 侧收 `&Document`，
普通值先经 `Document::from_value`。语法错误在 Python 抛 `YamlError`、Rust 返回 `ErrorKind::Syntax`；
未实现写法在 Python 抛 `YamlUnsupportedError`（同时是 `YamlError` 与 `NotImplementedError`），
Rust 返回 `ErrorKind::Unsupported`。两侧都带 1 起算行号。版式固定为
2 空格缩进、LF 行尾、非空文档末尾一个换行；注释文本原样保留，缩进按所在条目规整。类型解析只认
`null` / `~`、布尔（`true` / `false` 与 `yes` / `no` / `on` / `off`，大小写不敏感）、整数（十进制、
`0b`、`0o`、`0x`）与浮点数（含 `.inf` / `.nan`），其余都是字符串；时间戳、前导零数字（如 `0049`）
与旧式八进制（`010`）保持字符串，不做隐式转换。映射键一律按字符串处理，不做类型解析。Python 的
整数无界；Rust 以 `i64` 承载，超出范围返回语法错误，两侧仅在这一点上有可预期的宽度差异。

| 功能 | python（spec） | rust | c++ | go | zig | 状态 |
| --- | --- | --- | --- | --- | --- | --- |
| 解析文本 `loads` | `loads` | `loads` | — | — | — | 已落地 |
| 读取文件 `load` | `load` | `load` | — | — | — | 已落地 |
| 格式化 `dumps` | `dumps` | `dumps` | — | — | — | 已落地 |
| 写出文件 `dump` | `dump` | `dump` | — | — | — | 已落地 |
| 注释保真 | `Document` / `MappingEntry` / `SequenceItem` 的 `head` / `trailing` | `Document` / `MappingEntry` / `SequenceItem` 的 `head` / `trailing` | — | — | — | 已落地 |
| 类型解析 | `_resolve_plain` | `resolve_plain` | — | — | — | 已落地 |

支持的写法：块映射、块序列（含无缩进序列与 `-   key` 的键列缩进）、单行与跨行流式集合、单双引号、
字面 / 折叠块标量（含 `-` / `+` 截断与显式缩进位）、跨行裸标量。未实现：锚点 / 别名、标签、多文档
与 `%` 指令、复杂键 (`? `)、合并键 `<<`；多行双引号 / 单引号标量按语法错误拒绝。

### 2.1 两层 API

两层是同一份解析结果的两个入口：节点树保留注释，`Document.value` 是丢弃注释后的普通值快照。

| 层 | 定位 | python（spec） | rust | c++ | go | zig |
| --- | --- | --- | --- | --- | --- | --- |
| 节点树 | 需要保留注释或检查注释位置时用 | `Document` / `Mapping` / `Sequence` / `Scalar` | `Document` / `Mapping` / `Sequence` / `Scalar` | — | — | — |
| 普通值 | 只关心数据时用 | `Document.value`、`dumps(value)` | `Document::value`、`Document::from_value` + `dumps` | — | — | — |

**注释归属**：条目之前的独立注释与空行属于该条目 (`head`)；行尾注释属于该条目 / 项 (`trailing`)；
文件首尾的注释属于 `Document.head` / `Document.tail`。块末尾的注释若下一行已回到外层缩进，则归属
外层下一条目；块标量内部的 `#` 是内容，不是注释。格式化只规整缩进与空白，注释文本（含 `#`）
除行尾空白外不改。

## 3. 依赖

本模块无三方运行时依赖：Python 只用 `math` / `re` / `dataclasses` / `pathlib` / `typing` 等标准库，
Rust 只用 `std`。这是硬约束：`mpr` 随 `panshi` 分发，YAML 读取不应把 PyYAML 变成基础库的运行前置。

**出向依赖（本模块依赖的东西）**：空，只用标准库。

**入向依赖（谁依赖本模块）**：

| 调用方 | 用途 | 备注 |
| --- | --- | --- |
| 暂无 | — | 现有 `mpr/base/config.py` 与 `labs/sta` 仍走 PyYAML, 切换调用方另排 |

## 4. 测试

### 4.1 单元测试

用例内联样本，不依赖网络或外部数据源；覆盖类型解析、块 / 流式集合、块标量、注释四种位置、
往返与幂等、CRLF / BOM、文件写出与失败约定。

| 语言 | 测试文件 | 用例数 | 运行命令 |
| --- | --- | --- | --- |
| Python（spec） | `mpr/yaml/yaml_test.py` | 63 | `python -m mpr.yaml.yaml_test` |
| Rust | `mpr/yaml/yaml_test.rs` | 48 | `cargo test -p quant1x-mpr --lib yaml` |
| C++ | — | 0 | 未落地 |
| Go | — | 0 | 未落地 |
| Zig | — | 0 | 未落地 |

### 4.2 覆盖率

口径按语言默认；Python 记行覆盖。本模块把门槛收紧到 **100% 行覆盖与分支覆盖**：对拍下一门语言
之前，Python spec 的每一行、每个分支都必须有用例经过。不可达的防御点按覆盖工具约定排除：`_FlowParser`
的三处 EOF 分支在 `_parse_flow_at` 先做括号配平之后不可达（`# pragma: no cover`），两处流式标量
扫描循环在配平后必然由 `break` 退出（`# pragma: no branch`），其余全部覆盖。

| 语言 | 工具 | 门槛 | 运行命令 |
| --- | --- | --- | --- |
| Python | `coverage` | 100%（行 / 分支） | `python -m coverage run --branch --source=mpr.yaml.yaml -m mpr.yaml.yaml_test && python -m coverage report` |
| Rust | `cargo-llvm-cov` | 100%（行 / 函数） | `cargo llvm-cov --lib -p quant1x-mpr -- yaml` |
| C++ | `lcov` 或 `gcovr` | 未设门槛 | 未落地 |
| Go | `go test -cover` | 未设门槛 | 未落地 |
| Zig | 待定 | 未设门槛 | 未落地 |

Rust 用 `cargo-llvm-cov` 复核：行覆盖 1363 / 1363、函数 88 / 88 均为 100%；区域覆盖 98.3%，
未覆盖的区域是 `?` 错误传播、短路判断等单边路径，不影响行覆盖结论。

### 4.3 重复度

本模块不涉及 —— 本仓尚未引入 jscpd 门禁；模块内没有从其它模块复制的私有实现。

### 4.4 静态检查

| 语言 | 工具 | 运行命令 | 备注 |
| --- | --- | --- | --- |
| Python | `ruff` ＋ `pyright` | `python -m ruff check mpr/yaml/yaml*.py` ＋ `python -m pyright mpr/yaml/yaml*.py` | 规则集取根 `pyproject.toml` |
| Rust | `cargo fmt --check` ＋ `cargo clippy -- -D warnings` | `cargo fmt --check -p quant1x-mpr` ＋ `cargo clippy -p quant1x-mpr -- -D warnings` | 两者都要 |
| C++ | `clang-tidy` ＋ `clang-format --dry-run -Werror` | — | 未落地 |
| Go | `gofmt -l` ＋ `go vet` | — | 未落地 |
| Zig | `zig fmt --check` ＋ `zig build test` | — | 未落地 |

### 4.5 基准测试

本模块不涉及 —— 没有性能契约；解析器面向配置文件，规模由输入文件决定。

### 4.6 契约 / 一致性测试

跨语言一致性已在开发期对拍：Python 对仓内 201 个 YAML（`labs` / `panshi` / `scripts` /
`docs/finance`）生成格式化文本，Rust 的 `dumps` 输出逐字节一致，且两侧二次格式化稳定。对拍脚本
一次性使用、不入库；期望值只由 Python 生成，Rust 只做比对。

## 5. TODO

| 待办项 | 缺什么 | 卡在哪 | 关联章节 | 关联 issue | 优先级 |
| --- | --- | --- | --- | --- | --- |
| 支持锚点 / 别名 / 标签 / 多文档 | YAML 高级特性 | 当前抛 `YamlUnsupportedError`; 本仓数据未使用 | §2 | #180 | 低 |
| 支持复杂键与合并键 | `? ` 键与 `<<` | 当前抛 `YamlUnsupportedError`; 本仓数据未使用 | §2 | #180 | 低 |
| 补 C++ / Go / Zig 对等实现 | 各语言实现与用例 | 可选语言, 无技术阻塞, 待排期 | §1 | #180 | 低 |
| 切换 `config.py` / `labs/sta` 的 YAML 读取 | 调用方改造与数据对拍 | 不在本模块范围, 需单独建单 | §3 | — | 中 |
