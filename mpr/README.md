# mpr：panshi 的基础库

与 `panshi` 平级的一级源码模块，承载与数据域无关的通用能力：配置、文件、日志、时间戳、网络、
项目布局推演，以及命令行解析 `flag`。不依赖 `panshi`；`panshi` 的工具有需要时直接
`from mpr...` 引用。

**mpr 不单独发行**：它随 `panshi` 的 wheel / sdist 一起分发，版本跟随 `panshi`；其它项目做研究
时可以从 `panshi` 安装、用 git / path 引用源码，或按目录复制。Rust crate 标为 `publish = false`，
不单独上 crates.io。

## 路径与名称

| 项 | 名称 |
| --- | --- |
| 目录 / import | `mpr`（`import mpr`、`mpr::flag`） |
| Python 分发 | 随 `panshi` 发行包分发，不是独立 distribution |
| Rust crate | 工作区成员 `quant1x-mpr`，`[lib] name = "mpr"`，`publish = false` |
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
| `flag/` | Go `flag` 语义的命令行解析（Python / Rust / Go / C++ / Zig），见 [flag/README.md](flag/README.md) |
| `types.py` / `types.md` | 公共类型定义 |
| `__init__.py` | Python 包入口（不做重导入，保持轻量） |
| `mod.rs` | Rust crate 入口 |
| `Cargo.toml` | Rust crate `quant1x-mpr`（lib 名 `mpr`，不发布） |

`flag` 的解析口径、跨语言功能清单与测试见 [flag/flag.md](flag/flag.md)。

## 分发边界

- **Python**：`mpr`、`mpr.base` 与 `mpr/flag/flag.py` 随 `panshi` 的 wheel / sdist 分发；`core/` 与
  `scoring/` 仍不随发行物走（根 `pyproject.toml` 与 `MANIFEST.in` 同步裁剪）。
- **Rust**：`quant1x-mpr` 只打包 `**/*.rs` 与 `**/*.md`，且 `publish = false`；其它项目用
  git / path 依赖取用。当前 Rust 实现只有 `flag`，`base/` 与 `core/` 的 Rust 对等实现按需补齐。
- **Go**：`scoring/` 是存量实现，`flag.go` 是对等实现；包路径均在 `mpr/` 下。
- `base/` 的 `__init__.py` 按需加载，只取 `mpr.base.environment` 这类子模块时不会连带
  `loguru` / `numpy`；需要 pandas / loguru 等能力时安装 `panshi[legacy]`。

## 构建

```bash
pip install -e .                   # 从仓库根安装 panshi, 同时得到 mpr
cargo test -p quant1x-mpr          # Rust
go test ./mpr/flag/...                  # Go
zig test mpr/flag/flag_test.zig         # Zig
```

C++ 的 `flag` 与 `panshi` 共用仓库根 `CMakeLists.txt` / `conanfile.py`，目标为 `mpr_flag`。

## 数据与已知问题

- `core/` 下的 CSV 与 ipynb 是样本，随源码保留；`power.py` 运行产生的 `output/` 属临时产物，不入库。
- 已知断链：`types.py` 的 `from . import strings`、`waves_klines.ipynb` 的
  `from q1x.base import cache`、`types.md` 里指向不存在的 `base/types.py`。
