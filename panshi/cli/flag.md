# flag：Go 风格命令行解析

与 Go 标准库 `flag` 同形的参数解析：`-name` 与 `--name` 等价、值可写在 `=` 之后或紧跟下一个参数、
布尔 flag 省略取值即为真、遇到第一个非 flag 参数即停止。只做解析，不管子命令分发与 shell 补全。

## 1. 路线图

| 语言 | 角色 | 载体 | 状态 |
| --- | --- | --- | --- |
| Python | spec | `panshi/cli/flag.py` | 已落地 |
| Rust | 生产 | 未建（同目录 `flag.rs`） | 未落地 |

下一步：Rust 侧按 §2 的功能清单逐项对齐，错误类型与 Python 异常一一对应。

## 2. 功能清单

先钉死两侧必须一致的口径：

- **参数形态**：`-name`、`--name`、`-name=value`、`--name=value` 等价；非布尔 flag 的值可以紧跟
  下一个参数；布尔 flag 只认 `=` 形式取值，省略即为 `true`，不消费下一个参数。
- **停止条件**：遇到第一个不以 `-` 开头的参数、单独的 `-`，或 `--` 即停止；`--` 自身不保留，
  其后的内容原样成为剩余参数。
- **错误文案**：与 Go 1.27 一致。数字 / 布尔 / 浮点的语法错误归一为 `parse error`，越界为
  `value out of range`；错误先打印到 output，再打印 usage。
- **退出码**：`EXIT_ON_ERROR` 下 `-h` / `-help` 退出 0，解析错误退出 2；其余模式抛异常。
- **默认值展示**：注册时的取值快照，等于零值时不打印 `(default ...)`；字符串类默认值带双引号。

| 功能 | Python | Rust | 状态 |
| --- | --- | --- | --- |
| 注册、查找、遍历 | `FlagSet.var` / `lookup` / `visit` / `visit_all` | — | Python 已落地 |
| 参数解析 | `FlagSet.parse` | — | Python 已落地 |
| 内建类型 | `string` / `bool` / `int`（int64 口径）/ `float`（float64 口径） | — | Python 已落地 |
| 自定义类型 | 继承 `Value` 后 `var`；`func` 直接收回调 | — | Python 已落地 |
| usage | `print_defaults`、`unquote_usage` | — | Python 已落地 |
| 错误与退出码 | `FlagError` / `HelpRequested` / `ErrorHandling` | — | Python 已落地 |
| duration / uint / uint64 | — | — | 未落地，见 TODO |

`PANIC_ON_ERROR` 在 Python 里与 `CONTINUE_ON_ERROR` 一样向上抛异常：Python 没有 Go 的 `recover`，
调用方以捕获异常承担 panic 的职责。

## 3. 依赖

- 出向：只用标准库（`math`、`sys`、`abc`、`dataclasses`、`enum`、`typing`）。
- 入向：暂无调用方。`panshi/tool` 下的工具仍用 argparse，是否迁移未排期。

## 4. 测试

- 用例位置：`panshi/cli/flag_test.py`，运行 `python -m panshi.cli.flag_test`。
- 覆盖：参数形态与停止条件、布尔省略取值、重复 flag 后者覆盖、整数进制（0x / 0b / 0o / 前导 0 /
  下划线）与 int64 边界、浮点特殊值（十六进制浮点、Inf、NaN、溢出）、错误文案、help 与退出码、
  usage 版式、重复注册、自定义 `Value`、`func`、遍历与 `set`。
- 对拍：与本机 Go 1.27.3 的 `flag` 按同一批参数向量逐例核对（解析结果、错误首行、usage 输出）。
- 未覆盖：duration / uint / uint64；Rust 侧尚未实现。

## 5. TODO

- **duration**：Go 的 `time.Duration` 在 Python 没有同义类型，需先定契约（纳秒整数还是
  `timedelta`）再落地；未定之前不提供 `duration` 注册方法。
- **uint / uint64**：Python 无无符号整型，是否只作为非负校验提供待定。
- **Rust 落地**：按 §2 逐项实现，`FlagError` / `HelpRequested` 对应 Rust 的错误枚举。
