# argparser：合并 argparse 语义与 clap 交互的命令行解析

把 Python `argparse` 的语义（选项 / 位置参数 / `nargs` / 取值动作 / 子命令 / 互斥组）与 Rust `clap` 的交互
（富错误与建议、长短双解帮助、环境变量兜底、默认值标注、`--` 与 `=` 语法、短选项聚合）合到一处。
只做定义与解析，不做 shell 补全、命令分发与业务校验。

## 1. 路线图

| 语言 | 角色 | 载体 | 状态 |
| --- | --- | --- | --- |
| Python | spec | `labs/argparser/*.py` | 已落地（缺口见 §5） |
| Rust | 生产 | 对标 `clap`，尚未落地 | 未落地 |

下一里程碑：Rust 侧按本文件 §2 的口径逐项落地，用 §4 的同一批边界样本对拍；落地前不引入 Python 侧
没有的行为分支。

## 2. 功能清单

先钉死两侧必须一致的口径：

1. **扫描是单趟左到右**：选项就地取走它的取值，其余 token 攒起来交给位置参数；命中子命令名后，其余 token
   整段交给子命令，此前攒下的 token 仍归本命令的位置参数。子命令名只在「本命令位置参数的最小需求已满足」
   时才当子命令。
2. **token 形态**：`--key`、`--key=value`、`-k`、`-kvalue`、`-k=value` 等价；`-abc` 按短选项聚合拆开
   （首个短选项必须是不吃取值的开关，吃到吃取值的那个时，余下字符就是它的取值）；`--` 之后全是位置参数；
   单个 `-` 是位置参数；`-1` / `-.5` 一律当取值 —— 因此负数形态的名字不能作选项名。
3. **长选项前缀**：`allow_abbrev=True` 时唯一前缀可用，命中多个报歧义（列出候选）；关掉后只认全名。
4. **数量形态**：`nargs` 取 `None`（一个）、整数 N、`?` / `*` / `+`、`REMAINDER`（`"..."`）。变长位置参数
   先给后面的位置参数留够最小值，剩下的归自己，因此 `src*` 之后仍有一个位置参数时，最后一个 token 一定归后者；
   `REMAINDER` 必须是最后一个位置参数，一旦轮到自己就把余下 token 全收下（含看起来像选项的）。
5. **落值形态**：`nargs` 为整数、`*` / `+` / `REMAINDER`，或配了 `value_delimiter` 时恒为列表，其余为单值
   （与 `argparse` 一致）；`nargs="?"` 裸写时取 `const`，没有 `const` 则 `None`。
6. **缺省值来源与优先级**：命令行 > 环境变量（`env`，命中即算「出现过」）> `default` >
   `Parser(argument_default=...)` > 动作的隐式缺省（`store` → `None`、`count` → 0、`store_true` → `False`、
   `store_false` → `True`）。`SUPPRESS` 表示不写进命名空间。默认值不算「出现过」，因此不满足必填。
7. **校验顺序**：互斥组（多于一个 / 必选组为空）→ `conflicts_with` → `requires` → 必填（选项与位置参数）。
   报第一处问题，不汇总。
8. **失败约定**：`parse_args` 与 `parse_known_args` 只抛异常、不打印不退出 —— 用法错误抛 `UsageError`
   （`kind` 取 `ErrorKind` 之一：`UNKNOWN_ARGUMENT` / `AMBIGUOUS_ARGUMENT` / `MISSING_VALUE` /
   `INVALID_VALUE` / `MISSING_REQUIRED` / `CONFLICT`），`-h` / `--help` 抛 `HelpRequested(long=...)`，
   `-V` / `--version` 抛 `VersionRequested`。`parse_or_exit` 负责输出与退出码：帮助与版本写 stdout 退 0，
   用法错误写 stderr 退 2。
9. **文案语言**：错误正文与 usage 版式为英文且与 `clap` 同形（`error: ...` / `tip: ...` /
   `For more information, try '--help'.`），跨语言对拍与用例断言都按这套；`about` / `help` 等用户文字由
   调用方提供，不做翻译层。
10. **帮助版式**：章节顺序 `Usage` → `Commands` → `Arguments` → `Options` → 自定义分组（按登记顺序）→
    `epilog`；`-h` / `-V` 永远排在选项末尾；标注顺序 `[default: ...] [env: ...] [possible values: ...]`，
    开关类动作不标默认值；`-h` 用 `help`、`--help` 用 `long_help` 并附可选值逐条说明；左列超过半幅时
    说明换行并对齐说明列；宽度固定为 `max_width`，不探测终端。
11. **着色**：`color` 取 `auto` / `always` / `never`；`auto` 看目标流是否终端且未设 `NO_COLOR`。着色只加在
    标题、选项字面量与 `error:` / `tip:` 前缀上，不影响可见宽度与文本断言。

| 功能 | Python | Rust | 状态 |
| --- | --- | --- | --- |
| 选项注册（短 / 长 / 别名） | `add_argument` + `alias` / `visible_alias` | 未落地 | 已落地 |
| 位置参数与数量形态 | `add_argument("name", nargs=...)` | 未落地 | 已落地 |
| 取值动作 | `Action` 十种；字符串形式兼容 clap 的 `SetTrue` 一类拼法 | 未落地 | 已落地 |
| 类型转换 | `type=`（`ValueParser` / 可调用 / 内置类型）；`default` 类型推断；`parse_int` / `parse_float` 带闭区间、`parse_bool` | 未落地 | 已落地 |
| 可选值 | `choices`：列表，或 `{值: 说明}` 字典（说明只在长帮助里列） | 未落地 | 已落地 |
| 环境变量兜底 | `env=`（取值走同一套转换与可选值校验） | 未落地 | 已落地 |
| 帮助标注 | 默认值 / 环境变量 / 可选值自动附加，`hide_default` 可关 | 未落地 | 已落地 |
| 帮助分组 | `add_group(title, description)` | 未落地 | 已落地 |
| 互斥组 | `add_mutually_exclusive_group(required=...)` | 未落地 | 已落地 |
| 冲突与依赖 | `conflicts_with` / `requires`（接受 `dest` 或选项名） | 未落地 | 已落地 |
| 子命令 | `add_subparsers`：别名、展示别名、必填、`dest` 落名 | 未落地 | 已落地 |
| 全局参数 | `global_=True`：子命令内可用，并出现在子命令帮助 | 未落地 | 已落地 |
| 长短双解帮助 | `-h` / `--help`，`long_about` / `long_help` | 未落地 | 已落地 |
| 错误类别 | `UsageError.kind`（`ErrorKind`） | 未落地 | 已落地 |
| 相似项建议 | 未知参数与非法可选值（Jaro-Winkler > 0.8） | 未落地 | 已落地 |
| 着色 | `color` + `NO_COLOR` | 未落地 | 已落地 |
| 已知参数解析 | `parse_known_args`：只容忍多余**位置** token | 未落地 | 部分落地（未知选项仍报错，见 §5） |
| 退出码 | `parse_or_exit`：帮助 / 版本 0，用法错误 2 | 未落地 | 已落地 |
| 派生式声明 | 未提供（逐条 `add_argument`） | 未落地 | 未落地 |
| shell 补全 | 未提供 | 未落地 | 未落地 |
| `@file` 前缀取参 | 未提供 | 未落地 | 未落地 |
| `help` 子命令自动生成 | 未提供 | 未落地 | 未落地 |
| `overrides_with` / `required_unless_present` / 多值组 | 未提供 | 未落地 | 未落地 |

## 3. 依赖

- **出向**：只用标准库 —— `os` / `re` / `sys` / `dataclasses` / `enum` / `typing` / `textwrap`。
  相似项建议的 Jaro-Winkler 写在本目录的 `error.py`：阈值与匹配口径是 CLI 特有（clap 用 0.8），
  不是通用字符串工具，因此不进 `mpr/base`。
- **入向**：暂无调用方。`mpr/flag` 与之无关（Go `flag` 语义，无子命令）；`panshi/tool` 下的工具仍用标准库
  `argparse`。

## 4. 测试

- `python -m labs.argparser.parser_test`：选项取值形态（空格 / `=` / 粘值 / 聚合）、负数与 `--`、`nargs` 全形态、
  `REMAINDER`、十种动作、`value_delimiter`、长选项前缀与歧义、未知参数建议、必填 / 互斥 / 冲突 / 依赖、
  环境变量兜底与非法环境变量、子命令（别名 / `dest` / 全局参数 / 必填 / 帮助 prog）、`parse_known_args`、
  `SUPPRESS` 与 `argument_default`、类型转换与区间、错误类别、退出码与输出流、定义期校验（重名 / 未知关键字 /
  `REMAINDER` 位置）。
- `python -m labs.argparser.help_test`：usage 组成（必填选项、`[OPTIONS]`、位置参数占位、`<COMMAND>`、`usage=`
  覆盖）、章节顺序、`about` / `long_about` 切换、标注与 `hide` / `hide_default`、分组、左列对齐、
  窄幅折行、子命令帮助继承全局参数、`-h` 与 `--help` 的区分、错误块版式、着色的开与关。
- 未覆盖：`color="auto"` 的真实终端判定（需要 TTY，用例只断言 `always` / `never`）；三层以上子命令嵌套；
  线程安全不在契约内（`Parser` 定义期可变、解析期只读）。

## 5. TODO

- **Rust 侧未落地**：按 §2 口径用 `clap` 落地，并用 §4 的样本对拍；对拍前不改 Python 侧语义。
- **`parse_known_args` 不容忍未知选项**：未知选项后面的取值归属无法推断，静默收进 `extras` 会把错位传到
  业务层。要做到 clap `ignore_errors` 那样的容忍，需要先定「未知选项是否连带吞掉一个取值」的口径。
- **派生式声明**：`clap` 的 derive 宏在 Python 侧的对等物是「dataclass / 装饰器 + 类型注解」，涉及类型注解到
  `type=` / `nargs` 的映射规则，尚未定口径。
- **`help` 子命令自动生成**：`clap` 给带子命令的命令自动加 `help` 子命令；当前只能靠 `-h` / `--help`。
- **shell 补全与 `@file` 前缀取参**：`argparse` 的 `fromfile_prefix_chars` 与 clap 的补全生成都未做。
- **`overrides_with` / `required_unless_present` / 多值组**：三者的组合语义未定，先不提供，避免半套规则。
- **负数形态的选项名**（`-1`）：当前一律当取值；要支持需引入「像选项的负数」判定，与 clap 的
  `allow_negative_numbers` 一并设计。
- **终端宽度自适应**：宽度固定为 `max_width`，不读 `COLUMNS` 与终端尺寸；`clap` 会按终端换行。
