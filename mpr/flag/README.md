# flag：命令行解析

Go `flag` 语义的参数解析，跨语言同口径。只做解析，不管子命令分发与 shell 补全。

## 文件

| 文件 | 职责 |
| --- | --- |
| `flag.py` | Python spec；包门脸是 `__init__.py` |
| `flag.rs` | Rust 实现，由 `mpr/mod.rs` 的 `#[path]` 指向，路径 `mpr::flag` |
| `flag.go` | Go 实现，包 `flag` |
| `flag.hpp` / `flag.cpp` | C++ 实现，命名空间 `mpr::flag` |
| `flag.zig` | Zig 实现（技术储备） |
| `flag.md` | 功能清单、解析口径、测试与 TODO |
| `flag_test.py` / `.go` / `.cpp` / `.zig` | 各语言用例 |

构建入口见 [../README.md](../README.md)；解析规则见 [flag.md](flag.md)。
