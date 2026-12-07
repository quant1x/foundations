# yaml：YAML 读取与保注释格式化

只依赖标准库的配置型 YAML 读写：解析成普通数据值的同时保留注释与空行的位置，写出时按统一版式
重新排版、把注释落回原条目。与 `base/` 平级独立成包，不依赖 `mpr.base` 或 `panshi`。Python 为
spec，Rust / C++ / Go / Zig 为对等实现，五侧语义一致。

**收什么**：YAML 文本与文件的解析、格式化输出、注释保真、类型解析、锚点与别名、core 标签、
多文档流。
**不收什么**：YAML 1.2 全量特性（`%` 指令、复杂键、合并键、行内文档标记）、业务字段校验、
调用方文件的自动改写。

## 文件

| 文件 | 职责 |
| --- | --- |
| `__init__.py` | Python 包门脸，只曝光公开 API |
| `yaml.py` | Python spec：解析器、节点树、格式化器 |
| `yaml_test.py` | Python 离线用例（76 条，行 / 分支覆盖 100%） |
| `yaml.rs` | Rust 生产实现，由 `mpr/mod.rs` 的 `#[path]` 指向，路径 `mpr::yaml` |
| `yaml_test.rs` | Rust 离线用例（64 条，行 / 函数 / 区域覆盖 100%） |
| `yaml.h` / `yaml.cpp` | C++ 实现，CMake 目标 `mpr_yaml` |
| `yaml_test.cpp` | C++ 离线用例（312 条断言，行 / 区域 / 函数 / 分支覆盖 100%） |
| `yaml.go` | Go 实现，包 `yaml` |
| `yaml_test.go` | Go 离线用例（55 条，语句覆盖 100%） |
| `yaml.zig` | Zig 实现，由 `build.zig` 的 `zig build test` 驱动 |
| `yaml_test.zig` | Zig 离线用例（34 组，行覆盖 100%，kcov / Linux） |
| `yaml.md` | 功能清单、类型与版式口径、测试与 TODO |

## 用法

```python
from mpr.yaml import dumps, loads

document = loads("# 说明\nport: 5432  # 行尾\n")
document.value                 # {'port': 5432}
dumps(document)                # '# 说明\nport: 5432  # 行尾\n'
```

```rust
use mpr::yaml::{dumps, loads};

let document = loads("# 说明\nport: 5432  # 行尾\n").expect("YAML");
document.value();               // Some(Value::Mapping(...))
dumps(&document);               // "# 说明\nport: 5432  # 行尾\n"
```

各语言进度与测试命令见 [yaml.md](yaml.md) §1 / §4。

