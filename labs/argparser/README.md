# argparser：借鉴 Python argparse 与 Rust clap 实现的命令行参数解析器

本目录只收「一条命令怎么定义、怎么解析、怎么把错误说清楚、怎么给补全」，不收命令分发与业务校验。

与 `mpr/flag` 无关：`mpr/flag` 是 Go `flag` 语义的最小实现（只认 `-name`、遇到第一个非 flag 即停、没有子命令），
两者各自独立、互不调用。`panshi/tool` 下的工具仍用标准库 `argparse`，是否迁移未排期。

## 文件

| 文件 | 职责 |
| --- | --- |
| `__init__.py` | 包门脸：只做曝光，不写业务 |
| `spec.py` | 参数本体：取值动作、数量形态、类型转换器、单个参数定义、命名空间 |
| `error.py` | 异常、错误类别、相似项建议（Jaro-Winkler） |
| `parser.py` | 命令定义与解析引擎：选项匹配、位置参数分配、子命令、校验 |
| `help.py` | 版式：usage 行、分节帮助、错误块、ANSI 着色 |
| `complete.py` | 补全：由命令定义生成 bash / zsh / fish 脚本 |
| `derive.py` | 派生式声明：dataclass 的字段与类型注解直接派生成参数定义（仅 Python 侧） |
| `mod.rs` / `spec.rs` / `error.rs` / `parser.rs` / `help.rs` | Rust 侧：模块入口、参数本体、失败口径、解析引擎、版式与着色 |
| `complete.rs` | Rust 侧的补全：由命令定义生成 bash / zsh / fish 脚本，输出与 `complete.py` 逐字节一致 |
| `spec.hpp` / `spec.cpp` / `error.hpp` / `error.cpp` / `parser.hpp` / `parser.cpp` / `help.hpp` / `help.cpp` / `complete.hpp` / `complete.cpp` | C++ 侧：四层齐（含分节帮助与着色）＋补全生成，由根 `CMakeLists.txt` 的 `labs_argparser` 目标构建 |
| `spec.go` / `error.go` / `parser.go` / `help.go` / `complete.go` | Go 侧：四层齐（含分节帮助与着色）＋补全生成，包名 `argparser` |
| `spec.zig` / `error.zig` / `parser.zig` / `help.zig` / `complete.zig` | Zig 侧：四层齐（含分节帮助与着色）＋补全生成，无 `build.zig` |
| `parser_test.py` / `help_test.py` / `complete_test.py` / `derive_test.py` | 用例（有断言、失败非零退出码）；Rust 侧用例内联在各 `.rs` 的 `mod tests` |
| `parser_test.cpp` / `parser_test.go` / `parser_test.zig` | 同一批样本的 C++ / Go / Zig 版本 |
| `complete_test.cpp` / `complete_test.go` / `complete_test.zig` | `complete_test.py` 的对等用例（三种 shell 的脚本逐字节比对） |
| `help_test.go` / `help_test.zig` | `help_test.py` 的对等用例（版式、折行、分组、错误块与着色） |
| `argparser.md` | 模块文档：按 [docs/MODULE-TEMPLATE.md](../../docs/MODULE-TEMPLATE.md) 骨架写的解析口径 / 功能清单 / 依赖 / 测试 / TODO |

## 用法

```python
from labs.argparser import Parser

parser = Parser("demo", about="演示命令行", version="1.0.0")
parser.add_argument("-v", "--verbose", action="count", help="输出更详细")
parser.add_argument("-o", "--output", required=True, help="输出文件")
parser.add_argument("--level", choices={"debug": "逐条打印", "info": "常规"}, default="info", help="日志级别")
parser.add_argument("files", nargs="+", help="输入文件")

namespace = parser.parse_args()  # 非法输入抛 UsageError, 不打印也不退出

commands = parser.add_subparsers(dest="command")
build = commands.add_parser("build", about="构建", visible_aliases=["b"])
build.add_argument("-j", "--jobs", type=int, default=4, env="DEMO_JOBS", help="并发数")
```

- `parse_args`：严格，多出来的 token 直接报错；`parse_known_args`：认不出的 token 收进返回的 `extras`
  （未知选项只收自身，不吞它后面的 token）。两者都抛异常。`UsageError` 带 `kind`（见 `ErrorKind`），
  `-h` / `--help` 与自动生成的 `help` 子命令抛 `HelpRequested`，`-V` / `--version` 抛 `VersionRequested`。
- `parse_or_exit`：打印并落到退出码 —— 帮助与版本为 0，用法错误为 2。
- `fromfile_prefix_chars`：登记后 `@文件` 形态的 token 展开成文件里的行（每行原样一个 token，嵌套继续展开，
  打不开文件按用法错误报）。
- `overrides_with`：一对里命令行上后出现的留下，先出现的退回默认值（双向，环境变量与默认值不参与）。
- `add_value_group`：组内参数可同时出现，`required=True` 时至少要出现一个，缺了报在 `<组名>` 那一行；
  `required_unless_present`：列出的参数里只要有一个出现过，本参数就不算必填（被覆盖掉的不算出现过）。
- `auto_width`：登记后帮助宽度按 `COLUMNS` 取，取不到或非法时退回 `max_width`。
- `format_help(long=False)` / `format_usage()`：拿文本，不打印；`print_help()` 才写流。
- `complete(parser, shell)`：由定义生成 `bash` / `zsh` / `fish` 的补全脚本（`shell` 只认这三种），候选按已敲定的
  子命令链给 —— 选项名（`hide` 的不列）、可见子命令名、位置参数的 `choices`；不判断「正在写取值」的语境。
- `from_dataclass(cls, prog=None)` / `add_arguments(parser, cls)`：一条 dataclass 就是一条命令 —— 字段名去下划线
  加 `--` 成选项名，注解决定转换器与数量形态（`int` / `float` 转数值，`bool` 当开关，`X | None` 可省取值，
  `list[X]` 收成列表，`Literal[...]` / `Enum` 进 `choices`），无默认值的字段必填；
  `field(metadata={"positional": True})` 标位置参数、`metadata={"help": "..."}` 给说明文字。认不出的注解在定义期
  报错，不静默退回字符串。仅 Python 侧（其余四侧没有运行期注解）。

运行用例：

```bash
python -m labs.argparser.parser_test
python -m labs.argparser.help_test
python -m labs.argparser.complete_test
python -m labs.argparser.derive_test
cargo test -p labs
cmake --build build/debug-dynamic --config Debug --target labs_argparser_test labs_argparser_complete_test
ctest -C Debug -R labs_argparser
go test ./labs/argparser
zig test labs/argparser/parser_test.zig
zig test labs/argparser/help_test.zig
zig test labs/argparser/complete_test.zig
```
