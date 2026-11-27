# handlers：按语言扫描第三方依赖

每种语言一个扫描器，统一暴露 `run(root, report=None) -> int`：读该语言的依赖声明或缓存、把组件与
许可证写进报告，返回退出码。`handlers/__init__.py` 的 `run_language(lang, root, report=None)`
负责按语言名分派，`cli.py` 调用它。

同一库的多版本在扫描阶段收敛：各实现先用 `report.latest_index` / `report.latest_components`
取最高版本，再归档与登记，因此表格、闭包、归档与待办指向同一个版本。归档目录与声明的
一致性（缺目录 / 同库多版本 / 版本不符）不在这里判，由 `cli.py` 收尾调 `archive.check_archives`
统一校验并记待办。

| 文件 | 扫描对象 |
| --- | --- |
| `python.py` | `pyproject.toml` 声明 + site-packages 归档 |
| `cpp.py` | Conan 2 依赖图 |
| `rust.py` | cargo 依赖闭包 |
| `go.py` | go.mod 构建列表 + 本机模块缓存中的模块根许可证 |
| `java.py` | `pom.xml` 依赖 |

**边界**：`python.py` 的扫描目录与内部包名按**目标仓库**的 `pyproject.toml` 推导（setuptools 的
`packages` / `packages.find.include` / `package-dir`，推导不出时兜底取仓库根下含 `__init__.py` 的目录；
`[project].name` 归一为 import 形态后也计入内部名，覆盖「仓库根自身即包」的布局），
换仓库不用改代码；`java.py` 的主代码目录与内置包前缀仍按 Maven 布局写死（`_INTERNAL_PREFIXES` /
`_SCAN_DIRS`），换布局需要先改常量。
