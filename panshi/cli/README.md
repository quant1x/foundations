# cli：命令行解析

命令行程序共用的一层参数解析。只收解析语义（flag 定义、取值、错误、usage），不收子命令分发、
shell 补全与帮助排版主题。

## 文件

| 文件 | 职责 |
| --- | --- |
| `flag.py` | Python spec：Go `flag` 语义的 `FlagSet` / `Flag` / `Value` |
| `flag.rs` / `mod.rs` | Rust 实现与模块根，与 `flag.py` 同口径 |
| `flag.go` | Go 实现，包 `cli` |
| `flag.zig` | Zig 实现（技术储备） |
| `flag.hpp` / `flag.cpp` | C++ 实现，命名空间 `panshi::cli` |
| `flag.md` | 功能清单、解析口径、测试与 TODO |
| `flag_test.py` | Python 用例，`python -m panshi.cli.flag_test` |
| `flag_test.go` | Go 用例，`go test ./panshi/cli` |
| `flag_test.zig` | Zig 用例，`zig test panshi/cli/flag_test.zig` |
| `flag_test.cpp` | C++ 用例，由根 `CMakeLists.txt` 注册为 CTest |

## 边界

- 只依赖标准库；Rust 不新增 crate，C++ 不引入第三方库。
- C++ 构建走 MSVC v143 + CMake + Conan，入口在仓库根 `CMakeLists.txt` / `conanfile.py` /
  `CMakePresets.json`。
- 与 `panshi/tool` 无关：工具当前仍用 argparse，迁移未排期；本目录不反向依赖工具层。
