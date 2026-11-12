# mpr：独立基础库

与 `panshi` 平级的一级模块，承载与数据域无关的通用能力：配置、文件、日志、时间戳、网络、
项目布局推演，以及命令行解析 `flag`。不依赖 `panshi`；`panshi` 的工具在需要时通过
`quant1x-mpr` 引用。

## 工程名与导入路径

| 项 | 名称 |
| --- | --- |
| 目录 / import | `mpr`（`import mpr`、`mpr::flag`） |
| PyPI 发行包 | `quant1x-mpr` |
| crates.io 包 | `quant1x-mpr`，`[lib] name = "mpr"` |
| Go 包路径 | `codeberg.org/quant1x/foundations/mpr` |

```python
from mpr.base.timestamp import Timestamp
from mpr.flag import FlagSet
```

## 目录

| 路径 | 内容 |
| --- | --- |
| `base/` | 通用基础设施：配置、文件、日志、时间戳、网络、交易所适配、数值、项目布局 |
| `core/` | 策略与算法：因子、通达信风格函数、期权 / VIX、波浪、控盘度（存量） |
| `scoring/` | 加权评分（Go 存量） |
| `flag.py` / `flag.rs` / `flag.go` / `flag.hpp` / `flag.cpp` / `flag.zig` | Go `flag` 语义的命令行解析，跨语言同口径 |
| `types.py` / `types.md` | 公共类型定义 |
| `__init__.py` | Python 包入口（不做重导入，保持轻量） |
| `mod.rs` | Rust crate 入口 |
| `pyproject.toml` | Python 发行包 `quant1x-mpr` |
| `Cargo.toml` | Rust crate `quant1x-mpr`（lib 名 `mpr`） |

`flag` 的解析口径、跨语言功能清单与测试见 [flag.md](flag.md)。

## 分发边界

- **Python**：`quant1x-mpr` 只分发 `mpr`、`mpr.base` 与 `mpr/flag.py`；`core/` 与 `scoring/`
  不进 wheel / sdist（`mpr/pyproject.toml` 只登记这两个包，`MANIFEST.in` 同步裁剪）。
- **Rust**：`quant1x-mpr` 只打包 `**/*.rs` 与 `**/*.md`；当前 Rust 实现只有 `flag`，`base/` 与
  `core/` 的 Rust 对等实现按需补齐。
- **Go**：`scoring/` 是存量实现，`flag.go` 是对等实现；包路径均在 `mpr/` 下。
- `base/` 的 `__init__.py` 按需加载，只取 `mpr.base.environment` 这类子模块时不会连带
  `loguru` / `numpy`；需要 pandas / loguru 等能力时安装 `quant1x-mpr[legacy]`。

## 构建

```bash
pip install -e ./mpr                 # Python 基础库
cargo test -p quant1x-mpr          # Rust
go test ./mpr/...                  # Go
zig test mpr/flag_test.zig         # Zig
```

C++ 的 `flag` 与 `panshi` 共用仓库根 `CMakeLists.txt` / `conanfile.py`，目标为 `mpr_flag`。

## 数据与已知问题

- `core/` 下的 CSV 与 ipynb 是样本，随源码保留；`power.py` 运行产生的 `output/` 属临时产物，不入库。
- 已知断链：`types.py` 的 `from . import strings`、`waves_klines.ipynb` 的
  `from q1x.base import cache`、`types.md` 里指向不存在的 `base/types.py`。
