# flag：Go 风格命令行解析

与 Go 标准库 `flag` 同形的参数解析：`-name` 与 `--name` 等价、值可写在 `=` 之后或紧跟下一个参数、
布尔 flag 省略取值即为真、遇到第一个非 flag 参数即停止。只做解析，不管子命令分发与 shell 补全。

## 1. 路线图

| 语言 | 角色 | 载体 | 状态 |
| --- | --- | --- | --- |
| Python | spec | `panshi/cli/flag.py` | 已落地 |
| Rust | 生产 | `panshi/cli/flag.rs`（模块根 `mod.rs`） | 已落地 |

## 2. 功能清单

先钉死两侧必须一致的口径：

- **参数形态**：`-name`、`--name`、`-name=value`、`--name=value` 等价；非布尔 flag 的值可以紧跟
  下一个参数；布尔 flag 只认 `=` 形式取值，省略即为 `true`，不消费下一个参数。
- **停止条件**：遇到第一个不以 `-` 开头的参数、单独的 `-`，或 `--` 即停止；`--` 自身不保留，
  其后的内容原样成为剩余参数。
- **错误文案**：与 Go 1.27 一致。数字 / 布尔 / 浮点的语法错误归一为 `parse error`，越界为
  `value out of range`；错误先打印到 output，再打印 usage。
- **退出码**：`EXIT_ON_ERROR` 下 `-h` / `-help` 退出 0，解析错误退出 2。
- **浮点**：十进制允许 `1_000.5`、`1e1_0`；十六进制必须带 `p` 指数（`0x1.8p3`），下划线按 Go
  字面量规则；`NaN` 不带符号，`Inf` / `Infinity` 可带符号。
- **默认值展示**：注册时的取值快照，等于零值时不打印 `(default ...)`；字符串类默认值带双引号。

| 功能 | Python | Rust | 状态 |
| --- | --- | --- | --- |
| 注册、查找、遍历 | `FlagSet.var` / `lookup` / `visit` / `visit_all` | 同名方法 | 两侧已落地 |
| 参数解析 | `FlagSet.parse` | `FlagSet::parse` / `parse_env` | 两侧已落地 |
| 内建类型 | `bool` / `string` / `int` / `float` | 同名方法，`i64` / `f64` | 两侧已落地 |
| 自定义类型 | 继承 `Value` 后 `var`；`func` 直接收回调 | 实现 `Value` 后 `var`（需 `Clone`）；`func` | 两侧已落地 |
| usage | `print_defaults` / `unquote_usage` | 同名 | 两侧已落地 |
| 错误与退出码 | `FlagError` / `HelpRequested` / `ErrorHandling` | `FlagError::{Invalid, Help}` / `ErrorHandling` | 两侧已落地 |
| duration / uint / uint64 | — | — | 未落地，见 TODO |

失败与异常的对应关系：

- Python 的 `parse` 直接抛异常；Rust 的 `parse` 返回 `Result<(), FlagError>`。
- Python `HelpRequested` ↔ Rust `FlagError::Help`；Python `FlagError` ↔ Rust `FlagError::Invalid`。
- Python 的 `PANIC_ON_ERROR` 与 `CONTINUE_ON_ERROR` 都向上抛异常（Python 没有 `recover`）；
  Rust 的 `PanicOnError` 用 `panic!`，`ContinueOnError` 返回 `Err`。
- 自定义值在 Rust 侧需 `Clone`，句柄与注册表通过 `Rc` 共享同一份状态；重名注册 Python 抛
  `ValueError`，Rust panic。

## 3. 依赖

- 出向：两侧都只用标准库。Python 用 `math` / `sys` / `abc` / `dataclasses` / `enum` / `typing`；
  Rust 用 `std` 的 `Rc` / `Cell` / `RefCell` / `BTreeMap` / `BTreeSet`，不新增 crate。
- 入向：暂无调用方。`panshi/tool` 下的工具仍用 argparse，是否迁移未排期。

## 4. 测试

- Python：`panshi/cli/flag_test.py`，运行 `python -m panshi.cli.flag_test`。
- Rust：`panshi/cli/flag.rs` 内的 `#[cfg(test)] mod tests`，运行
  `cargo test -p panshi --lib cli::flag`；文档示例由 `cargo test -p panshi --doc` 覆盖。
- 覆盖：参数形态与停止条件、布尔省略取值、重复 flag 后者覆盖、整数进制（0x / 0b / 0o / 前导 0 /
  下划线）与 int64 边界、浮点（十进制与十六进制下划线、p 指数、Inf / NaN / 溢出）、错误文案、
  help、usage 版式、重复注册、自定义 `Value`、`func`、遍历与 `set`。
- 对拍：Python 与 Rust 使用同一批边界与期望值；基准行为与本机 Go 1.27.3 的 `flag` 逐例核对。
- 未覆盖：duration / uint / uint64；`EXIT_ON_ERROR` 的进程退出与 `PANIC_ON_ERROR` 的 panic
  副作用未在进程内断言（需要子进程用例）。

## 5. TODO

- **duration**：Go 的 `time.Duration` 在 Python 没有同义类型，需先定契约（纳秒整数还是
  `timedelta`）再落地；未定之前两侧都不提供 `duration` 注册方法。
- **uint / uint64**：Python 无无符号整型，是否只作为非负校验提供待定。
- **其它语言**：按 [CONTRIBUTING.md](../../CONTRIBUTING.md) §2.2 的语言轴线，本模块只维护
  Python spec 与 Rust 生产实现。
