# flag：Go 风格命令行解析

与 Go 标准库 `flag` 同形的参数解析：`-name` 与 `--name` 等价、值可写在 `=` 之后或紧跟下一个参数、
布尔 flag 省略取值即为真、遇到第一个非 flag 参数即停止。只做解析，不管子命令分发与 shell 补全。

## 1. 路线图

| 语言 | 角色 | 载体 | 状态 |
| --- | --- | --- | --- |
| Python | spec | `mpr/flag/flag.py` | 已落地 |
| Rust | 生产 | `mpr/flag/flag.rs`（crate `quant1x-mpr`，lib 名 `mpr`，`publish = false`） | 已落地 |
| C++ | 存量依赖 | `mpr/flag/flag.hpp` / `flag.cpp`（根 CMake + Conan） | 已落地 |
| Go | 工具链 / 对等实现 | `mpr/flag/flag.go` | 已落地 |
| Zig | 技术储备 | `mpr/flag/flag.zig` | 部分落地（缺自定义 Value 与遍历） |

## 2. 功能清单

先钉死各语言必须一致的口径：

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

| 功能 | Python | Rust | Go | C++ | Zig | 状态 |
| --- | --- | --- | --- | --- | --- | --- |
| 注册、查找、遍历 | `var` / `lookup` / `visit` / `visit_all` | 同名 | `Var` / `Lookup` / `Visit` / `VisitAll` | `var` / `lookup` / `visit` / `visit_all` | `boolFlag` 等 / `lookup`；无遍历 | 部分落地 |
| 参数解析 | `parse` | `parse` / `parse_env` | `Parse` | `parse`（vector / argc+argv） | `parse` | 部分落地 |
| 内建类型 | `bool` / `string` / `int` / `float` | 同名 | `Bool` / `String` / `Int` / `Float` | `bool_flag` / `string_flag` / `int_flag` / `float_flag` | `boolFlag` / `stringFlag` / `intFlag` / `floatFlag` | 部分落地 |
| 自定义类型 | 继承 `Value` 后 `var`；`func` | `Value` + `Clone`；`func` | `Value` + `Var`；`Func` | `shared_ptr<Value>`；`func` | 仅 `func`；自定义 `Value` 未落地 | 部分落地 |
| usage | `print_defaults` / `unquote_usage` | 同名 | `PrintDefaults` / `UnquoteUsage` | 同名 | `printDefaults` | 部分落地 |
| 错误与退出码 | `FlagError` / `HelpRequested` / `ErrorHandling` | `FlagError::{Invalid, Help}` | `error` / `ErrHelp` / `ErrorHandling` | 异常类同名；`ErrorHandling` 同名 | `FlagError` 错误集 / `ErrorHandling` | 部分落地 |
| duration / uint / uint64 | — | — | — | — | — | 未落地，见 TODO |

失败与异常的对应关系：

- Python 与 C++ 用异常；Rust 用 `Result`；Go 用 `error`；Zig 用错误集。
- Python `HelpRequested` ↔ Rust `FlagError::Help` ↔ Go `ErrHelp` ↔ C++ `HelpRequested` ↔ Zig
  `error.HelpRequested`。
- Python `PANIC_ON_ERROR` 在 C++ 侧映射为 `std::terminate()`，`EXIT_ON_ERROR` 映射为 `std::exit`。
- 自定义值：Python 继承 `Value`；Rust 实现 `Value` 且需 `Clone`（句柄以 `Rc` 共享状态）；C++ 用
  `std::shared_ptr<Value>` 共享同一份状态。重名注册 Python 抛 `ValueError`，Rust panic，C++ 抛
  `std::invalid_argument`。

## 3. 依赖

- 出向：各语言都只用标准库。Python 用 `math` / `sys` / `abc` / `dataclasses` / `enum` / `typing`；
  Rust 用 `std` 的 `Rc` / `Cell` / `RefCell` / `BTreeMap` / `BTreeSet`；Go 用 `strconv` / `sort` /
  `strings`；C++ 用标准库的 `std::map` / `std::shared_ptr` / `std::from_chars` / `std::to_chars`；
  Zig 用 `std` 的 `StringHashMap` / `ArrayList` / `ArenaAllocator`。C++ 构建链为 MSVC v143、
  CMake ≥ 3.25、Conan 2，不引入第三方库。
- 入向：暂无调用方。`panshi/tool` 下的工具仍用 argparse，是否迁移未排期。

C++ 构建（Windows / MSVC）：

```bash
conan install . -s build_type=Release -s compiler.runtime=dynamic
cmake --preset release-dynamic
cmake --build --preset release-dynamic
ctest --preset release-dynamic
```

## 4. 测试

- Python：`mpr/flag/flag_test.py`，运行 `python -m mpr.flag.flag_test`。
- Rust：`mpr/flag/flag.rs` 内的 `#[cfg(test)] mod tests`，运行
  `cargo test -p quant1x-mpr --lib flag`；文档示例由 `cargo test -p quant1x-mpr --doc` 覆盖。
- Go：`mpr/flag/flag_test.go`，运行 `go test ./mpr/flag`。
- C++：`mpr/flag/flag_test.cpp`，由 CTest 注册为 `mpr_flag`，运行
  `ctest --preset release-dynamic`。
- Zig：`mpr/flag/flag_test.zig`，运行 `zig test mpr/flag/flag_test.zig`。
- 覆盖：参数形态与停止条件、布尔省略取值、重复 flag 后者覆盖、整数进制（0x / 0b / 0o / 前导 0 /
  下划线）与 int64 边界、浮点（十进制与十六进制下划线、p 指数、Inf / NaN / 溢出）、错误文案、
  help、usage 版式、重复注册、自定义 `Value`、`func`、遍历与 `set`。
- 对拍：各语言使用同一批边界与期望值；基准行为与本机 Go 1.27.3 的 `flag` 逐例核对。
- 未覆盖：duration / uint / uint64；Zig 的自定义 `Value` 与遍历尚未落地；`EXIT_ON_ERROR`
  的进程退出与 `PANIC_ON_ERROR` 的终止副作用未在进程内断言（需要子进程用例）。

## 5. TODO

- **duration**：Go 的 `time.Duration` 在 Python 没有同义类型，需先定契约（纳秒整数还是
  `timedelta`）再落地；未定之前各语言都不提供 `duration` 注册方法。
- **uint / uint64**：Python 无无符号整型，是否只作为非负校验提供待定。
- **Zig 补齐**：自定义 `Value` 与 `visit` / `visit_all`。
