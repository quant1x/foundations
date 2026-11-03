# handlers：按语言扫描第三方依赖

每种语言一个扫描器，统一暴露 `run(root, report=None) -> int`：读该语言的依赖声明或缓存、把组件与
许可证写进报告，返回退出码。`handlers/__init__.py` 的 `run_language(lang, root, report=None)`
负责按语言名分派，`cli.py` 调用它。

| 文件 | 扫描对象 |
| --- | --- |
| `python.py` | `pyproject.toml` 声明 + site-packages 归档 |
| `cpp.py` | Conan 2 依赖图 |
| `rust.py` | cargo 依赖闭包 |
| `go.py` | `go-licenses` 输出 |
| `java.py` | `pom.xml` 依赖 |

**边界**：内置包名与目录表按单一仓库布局写死（`_INTERNAL_TOP` / `_INTERNAL_PREFIXES` 等常量），
换到别的目录结构需要先改这些常量。
