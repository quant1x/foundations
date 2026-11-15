# argparser：把 argparse 的语义与 clap 的交互合到一处

做参数定义与解析：选项 / 位置参数、数量形态、取值动作与类型转换、子命令、互斥与校验、帮助与错误版式。
**不做** shell 补全、命令分发与业务校验；与 `mpr/flag` 无关（那是 Go `flag` 语义的最小实现，两者互不调用）。

## 1. 路线图

**当前位置与下一步**：Python spec 已落地 —— 取值形态、十种动作、校验、子命令、帮助版式与错误类别都已铺开，
用例 182 条全绿（§4.1）。Rust 侧已落 `spec` + `error` + `parser` 三层（`labs/argparser/spec.rs` / `error.rs` /
`parser.rs`，43 条内联用例），下一步补 `help`（usage / 分节帮助 / 错误着色），落地后按 §4.6 与 Python 对拍；
`c++` / `go` / `zig` 可选，当前无调用方，按需再说。

| 阶段 | 语言（角色） | 载体 / 文件 | 状态 | 说明 |
| --- | --- | --- | --- | --- |
| spec 定语义 | Python（spec） | `labs/argparser/spec.py` / `parser.py` / `help.py` / `error.py` | 已落地 | 由它确定语义、API 与失败口径 |
| 生产实现 | Rust（生产） | `labs/argparser/spec.rs` / `error.rs` / `parser.rs` | 部分落地 | 参数本体、失败口径与解析引擎已落；`help` 未落，见 §5 |
| 扩展 | C++（存量依赖） | — | 未落地 | 可选，当前无调用方，见 §5 |
| 扩展 | Go（工具链 / 对等） | — | 未落地 | 可选，当前无调用方，见 §5 |
| 扩展 | Zig（技术储备） | — | 未落地 | 可选，当前无调用方，见 §5 |

## 2. 功能清单

**统一口径（成稿必须保留本段）**：

1. **扫描是单趟左到右**：选项就地取走它的取值，其余 token 攒起来交给位置参数；命中子命令名后其余 token 整段
   交给子命令，此前攒下的 token 仍归本命令。子命令名只在本命令位置参数的最小需求已满足时才当子命令。
2. **token 形态**：`--key`、`--key=value`、`-k`、`-kvalue`、`-k=value` 等价；`-abc` 按短选项聚合拆开（首个
   短选项必须是不吃取值的开关，碰到吃取值的那个短选项时，余下字符就是它的取值）；`--` 之后全是位置参数；单个 `-`
   是位置参数；`-1` / `-.5` 一律当取值，因此负数形态的名字不能作选项名。
3. **长选项前缀**：`allow_abbrev=True` 时唯一前缀可用，命中多个报歧义并列候选；关掉后只认全名。
4. **数量形态与落值**：`nargs` 取 `None`（一个）、整数 N、`?` / `*` / `+`、`REMAINDER`；整数、`*` / `+` /
   `REMAINDER` 或配了 `value_delimiter` 时落值恒为列表，其余为单值；`nargs="?"` 裸写取 `const`（无 `const`
   则 `None`）。变长位置参数先给后面的位置参数留够最小值，`REMAINDER` 必须是最后一个且一旦轮到自己就把余下
   token 全收下（含看起来像选项的）。
5. **缺省值优先级**：命令行 > 环境变量（`env`，命中即算「出现过」）> `default` > `argument_default` >
   动作的隐式缺省（`store` → `None`、`count` → 0、`store_true` → `False`、`store_false` → `True`）；
   `SUPPRESS` 表示不写进命名空间。默认值不算「出现过」，不满足必填。
6. **校验顺序**：互斥组（多于一个 / 必选组为空）→ `conflicts_with` → `requires` → 必填（选项与位置参数），
   报第一处问题，不汇总。
7. **返回值**：解析成功返回 `Namespace`（属性与下标两种读法，`as_dict()` 取普通字典）；`parse_known_args`
   额外返回认不出的 token 列表，按命令行顺序排列。未知选项只收该 token 本身、不连带吞掉其后的 token
   （那些 token 照常按位置参数分配，与 `argparse` 一致）；`parse_args` 仍严格报错并保留相似项建议。
8. **失败约定**：两个解析入口只抛异常、不打印不退出 —— 用法错误抛 `UsageError`（`kind` 取 `ErrorKind`
   之一：未知参数 / 前缀歧义 / 缺取值 / 取值非法 / 缺必填 / 冲突），`-h` / `--help` 抛 `HelpRequested(long=...)`，
   `-V` / `--version` 抛 `VersionRequested`。打印与退出码只由 `parse_or_exit` 承担：帮助与版本写 stdout 退 0，
   用法错误写 stderr 退 2。
9. **单位与精度**：本模块不涉数值计算，无单位与精度口径；数值类型只经 `type=` 转换器落地，精度由调用方给的
   转换器决定。
10. **文案语言**：错误正文与 usage 为英文且与 `clap` 同形（`error:` / `tip:` / `For more information, try
    '--help'.`），跨语言对拍与用例断言都按这套；`about` / `help` 等用户文字由调用方给，不做翻译层。
11. **平台差异**：只有两处且不改语义 —— 默认 `prog` 取 `sys.argv[0]` 的文件名（路径分隔符由
    `os.path.basename` 吸收）；`color="auto"` 依目标流是否终端与 `NO_COLOR` 判定着色。帮助宽度固定
    `max_width=100`、不读 `COLUMNS`，故各平台版式一致。
12. **自动 `help` 子命令**：登记子命令后自动生成 `help` —— `prog help` 打印本命令长帮助，`prog help a b`
    沿子命令名逐级下沉、打印最深一层的长帮助；走 `HelpRequested` 控制流，不写命名空间，也不进
    `SubParsers.commands()`，只在帮助的 `Commands` 节末行占一行。本命令位置参数尚未够填时 `help` 仍按普通
    位置 token 处理；用户自己登记了 `help` 子命令时以用户的为准、不生成。指向未登记的名字报 `UsageError`
    （`unrecognized subcommand '<名字>'`）。

| 功能 | python（spec） | rust | c++ | go | zig | 状态 |
| --- | --- | --- | --- | --- | --- | --- |
| 选项与位置参数登记 | `Parser.add_argument`（别名 / 展示别名 / `hide`） | `Parser::add_argument` / `Argument` | — | — | — | 已落地 |
| 数量形态与落值 | `nargs` / `REMAINDER` / `value_delimiter` | `Nargs` / `Argument::collects` | — | — | — | 已落地 |
| 取值动作 | `Action`（十种，兼容 clap 的 `SetTrue` 拼法） | `Action` | — | — | — | 已落地 |
| 类型转换 | `ValueParser` / `parse_int` / `parse_float` / `parse_bool`；按 `default` 类型推断 | `ValueParser` / `parse_int` / `parse_float` / `parse_bool` | — | — | — | 已落地 |
| 可选值 | `choices`（列表或 `{值: 说明}`） | `Choices` / `Argument::choice_values` | — | — | — | 已落地 |
| 缺省值与环境变量 | `default` / `argument_default` / `env` / `SUPPRESS` | `DefaultValue` / `Argument::env` | — | — | — | 已落地 |
| 校验 | `add_mutually_exclusive_group` / `conflicts_with` / `requires` / `required` | `Parser::add_mutually_exclusive_group` / `Argument::conflicts_with` / `Argument::requires` | — | — | — | 已落地 |
| 子命令与全局参数 | `add_subparsers`（别名 / 必填 / `dest`）/ `global_` | `SubParsers` / `Argument::global` | — | — | — | 已落地 |
| 自动 `help` 子命令 | `add_subparsers` 后自动生成，可被同名自定义子命令覆盖 | `Parser::help_target` | — | — | — | 已落地 |
| 帮助与 usage 渲染 | `format_help(long=)` / `format_usage` / `print_help` / `add_group` | `Argument::usage_spec` / `help_names` | — | — | — | 部分落地（rust 仅 usage 片段，分节渲染未落） |
| 错误与相似项建议 | `UsageError.kind` / `ErrorKind` / `best_match` | `UsageError` / `ErrorKind` / `best_match` | — | — | — | 已落地 |
| 解析入口与退出码 | `parse_args` / `parse_known_args` / `parse_or_exit` | `Parser::parse` / `Parser::parse_known` / `ParseError::exit_code` | — | — | — | 部分落地（缺 `parse_or_exit`） |
| 着色 | `color`（`auto` / `always` / `never`）+ `NO_COLOR` | `ColorChoice` / `Parser::color_enabled` | — | — | — | 部分落地（缺错误与帮助的着色版式） |

**单元格记法**：单载体只写符号，文件路径在 §1 声明；同一语言多载体时写「符号 @ 文件」；空位一律写 `—`。

**Rust 侧的命名与类型对照**（语言机制导致的名字差异，语义不变；改口径时两侧一起改）：

| Python | Rust | 原因 |
| --- | --- | --- |
| `nargs=None` / `3` / `"?"` / `"*"` / `"+"` / `REMAINDER` | `Nargs::One` / `Count(3)` / `Optional` / `ZeroOrMore` / `OneOrMore` / `Remainder` | 形态收成枚举 |
| `Action.STORE` 等十种 | `Action::Store` 等 | 成员写法按 Rust 惯例 |
| `type=` | `Argument::value_parser` | `type` 是 Rust 关键字 |
| `const=` | `Argument::const_value` | `const` 是 Rust 关键字 |
| `global_=` | `Argument::global` | Python 侧带下划线才是为避开保留字 |
| `default=MISSING` / `SUPPRESS` / 任意值 | `DefaultValue::Missing` / `Suppress` / `Value(..)` | 两个哨兵收成枚举 |
| `choices=[..]` / `{值: 说明}` | `Choices::Values` / `Described` | |
| 任意 Python 值 | `Value::Null` / `Bool` / `Int(i64)` / `Float(f64)` / `Str` / `List` | 取值收成枚举；宽度按 §4.5 |
| 帮助 / 版本异常携带 `parser` 引用 | `ParseError::Help { long, prog }` | Rust 侧不持有借用，用命令全名回指 |
| `Namespace.as_dict()` | `Namespace::as_pairs()` | 保序形态，不转 `HashMap` |

## 3. 依赖

**出向依赖（本模块依赖的东西）**：本模块无三方运行时依赖 —— Python 侧只用标准库 `os` / `re` / `sys` /
`dataclasses` / `enum` / `typing` / `textwrap`；Rust 侧只用 `std`（`fmt` / `rc::Rc`）。相似项建议的
Jaro-Winkler 两侧都自带实现（`error.py` / `error.rs`）：阈值 0.8 与「宁缺勿滥」的匹配口径是 CLI 特有，
不属于通用字符串工具，因此不进 `mpr/base`。

**入向依赖（谁依赖本模块）**：

| 调用方 | 用途 | 备注 |
| --- | --- | --- |
| 暂无 | — | 新模块，尚未接入调用方；`mpr/flag` 是 Go `flag` 语义，与本模块互不依赖；`panshi/tool` 下的工具仍用标准库 `argparse`，是否迁移未排期 |

## 4. 测试

### 4.1 单元测试

| 语言 | 测试文件 | 用例数 | 运行命令 |
| --- | --- | --- | --- |
| Python（spec） | `labs/argparser/parser_test.py` | 128 | `python -m labs.argparser.parser_test` |
| Python（spec） | `labs/argparser/help_test.py` | 54 | `python -m labs.argparser.help_test` |
| Rust | `labs/argparser/spec.rs` / `error.rs`（内联 `mod tests`） | 23 | `cargo test -p labs` |
| C++ | 未落地 | — | — |
| Go | 未落地 | — | — |
| Zig | 未落地 | — | — |

覆盖到的边界：取值形态（空格 / `=` / 粘值 / 短选项聚合 / 未认出的尾巴）、负数与 `--`、`nargs` 全形态与
`REMAINDER`、十种动作与 `value_delimiter`、长选项前缀与歧义、未知参数与非法可选值的建议、必填 / 互斥 / 冲突 /
依赖、`env` 兜底与非法环境变量、子命令（别名 / `dest` / 全局参数 / 必填 / `subcommand_negates_reqs`）、
自动 `help` 子命令（本命令 / 下沉一二级 / 未知名字 / 被同名自定义子命令覆盖 / 位置参数未够填时让位）、
`parse_known_args` 与 `extras`（未知选项只收自身不吞取值、extras 保命令行顺序、短选项粘值与 `=` 形态整体收下）、
`SUPPRESS` / `argument_default`、类型转换与区间、错误类别、退出码与输出流、
定义期校验（重名 / 未知关键字 / `REMAINDER` 之后加位置参数 / 命令链 `dest` 重复）、usage 组成与章节顺序、
标注与 `hide`、分组、对齐与折行、`-h` 与 `--help` 的区分、着色开关。

未覆盖及原因：`color="auto"` 的真实终端判定（需 TTY，用例只断言 `always` / `never`）；三层以上子命令嵌套
（当前最深两层，无调用方需要）；线程安全不在契约内（定义期可变、解析期只读）。

Rust 侧当前覆盖 `spec` / `error` / `parser` 三层的可判定项：动作是否吃取值、`Nargs` 的数量与收集形态、`Value` 的
文本形态、命名空间的写入顺序与覆盖、三个转换器的合法 / 非法 / 越界文案、`Argument` 的占位与指代、Jaro-Winkler
相似度与 `best_match` 阈值、`UsageError` 的非着色版式、`ParseError` 的退出码，以及解析引擎本身（token 形态与短选项
聚合、长选项前缀与歧义、位置参数分配与 `REMAINDER`、`parse` / `parse_known` 的 `extras` 与相似项建议、`env` 兜底、
必填 / 互斥 / 冲突 / 依赖、子命令与自动 `help` 子命令、命令链 `dest` 重复的定义期错误）。Rust 未覆盖的是 `help` 层
—— 该层尚未落地，行位先留，落地后按 §4.6 与本节样本逐条对拍。C++ / Go / Zig 未落地，行位先留。

### 4.2 覆盖率

| 语言 | 工具 | 门槛 | 运行命令 |
| --- | --- | --- | --- |
| Python | `coverage` | 未设门槛（`pyproject.toml` 仅有 `[tool.coverage.report]` 的排除行） | `python -m coverage run --source=labs.argparser -m labs.argparser.parser_test && python -m coverage run --append --source=labs.argparser -m labs.argparser.help_test && python -m coverage report` |
| Rust | `cargo-llvm-cov` | 未设门槛（工具未纳入本机工具链） | `cargo llvm-cov -p labs`（未实测） |
| C++ | `lcov` 或 `gcovr` | 未落地 | — |
| Go | `go test -cover` | 未落地 | — |
| Zig | `zig build test` 的覆盖率导出（工具待定） | 未落地 | — |

### 4.3 重复度

本模块不涉及（本仓未引入 jscpd 门禁，根目录无 `.jscpd.json`）。引入后按
[MODULE-TEMPLATE.md](../../docs/MODULE-TEMPLATE.md) §4.3 的口径计入全仓指标。

### 4.4 静态检查

| 语言 | 工具 | 运行命令 | 备注 |
| --- | --- | --- | --- |
| Python | `ruff` ＋ `pyright` | `python -m ruff check labs/argparser` ＋ `python -m pyright labs/argparser` | 规则族见 `pyproject.toml` 的 `[tool.ruff.lint]`（`E4/E7/E9/F` + `UP037/UP045`），类型检查为 `basic` |
| Rust | `cargo fmt` ＋ `cargo clippy -D warnings` | `cargo fmt -p labs -- --check` ＋ `cargo clippy -p labs --all-targets -- -D warnings` | 组件见根 `rust-toolchain.toml` |
| C++ | `clang-tidy` ＋ `clang-format --dry-run -Werror` | 未落地 | — |
| Go | `gofmt -l` ＋ `go vet` | 未落地 | — |
| Zig | `zig fmt --check` ＋ `zig build test` | 未落地 | — |

### 4.5 基准测试

本模块不涉及 —— 无性能契约：解析是进程启动时的一次性动作，规模由命令行长度决定，没有值得设基线的吞吐或延迟
指标；故五门语言（含 `zig`）都不设基准行，本节不建表。

### 4.6 契约 / 一致性测试

两侧 `spec` / `error` / `parser` 三层已可对拍，`help` 仍仅 Python 侧；已对拍的范围：

| 样本 | 期望值来源 | 说明 |
| --- | --- | --- |
| `Value` 的文本形态 | Python `_format_value` / `str` | 浮点补 `.0`、`inf` / `nan` 小写、布尔 `true` / `false`、列表 `a, b` |
| 转换器的合法 / 非法 / 越界 | Python `parse_int` / `parse_float` / `parse_bool` | 文案逐字一致，区间记法 `1..=10` / `..=10` / `1..` |
| `Argument` 的占位与指代 | Python `usage_spec` / `help_names` / `error_name` | 各 `nargs` 形态逐个比对 |
| Jaro-Winkler 相似度 | Python `jaro_winkler` | `--flah` ↔ `--flag` = 0.9333、`--verbose` ↔ `--version` = 0.8825 |
| `UsageError` 的非着色版式 | Python `render_error(color=False)` | 首行 / 明细 / `tip:` / usage / 帮助提示的段间空行位置 |
| `ParseError` 的退出码 | Python 三类异常的 `exit_code` | 用法错误 2，帮助与版本 0 |
| 解析结果与 `extras` | Python `parse_args` / `parse_known_args` | 同一命令行两侧落出同一个命名空间与同一顺序的 `extras` |
| 未知参数的建议 | Python `_unknown_argument` | 相似项建议优于 `-- <token>` 提示，两者的取舍两侧一致 |
| 版本行 | Python `version_text()` | 子命令沿用父命令版本，文本为 `<prog> <version>` |

`help` 落地后按 [CONTRIBUTING.md](../../CONTRIBUTING.md) §7.3 继续：样本按边界选取、清单写回本节，期望值只由
Python 生成，Rust 只被比对。着色版式（ANSI）不做文本对拍 —— 两侧都只断言「关着色时等价、开着色时版式不变」。

## 5. TODO

| 待办项 | 缺什么 | 卡在哪 | 关联章节 | 关联 issue | 优先级 |
| --- | --- | --- | --- | --- | --- |
| Rust `help` 落地 | usage / 分节帮助 / 错误着色 / `parse_or_exit` | 无技术阻塞，待排期 | §1 / §2 / §4.6 | #90 | 高 |
| 派生式声明 | 类型注解 / dataclass 到 `type=` 与 `nargs` 的映射规则 | 映射规则未定，硬推会出现「注解说一套、解析做一套」 | §2 | #90 | 中 |
| shell 补全与 `@file` 前缀取参 | 补全生成、`fromfile_prefix_chars` 对等物 | 无技术阻塞，待排期 | §2 | #90 | 低 |
| `overrides_with` / `required_unless_present` / 多值组 | 三者叠加时的优先级 | 组合语义未定，避免先落半套规则 | §2 | #90 | 低 |
| 负数形态的选项名（`-1`） | 「像选项的负数」判定 | 需与 clap 的 `allow_negative_numbers` 一并设计 | §2 | #90 | 低 |
| 终端宽度自适应 | 读 `COLUMNS` / 终端尺寸 | 无技术阻塞，待排期 | §2 / §4.1 | #90 | 低 |
| C++ / Go / Zig 对等实现 | §2 全部语义 | 可选语言，当前无调用方；有需求再按 spec 对等落地 | §1 | #90 | 低 |
