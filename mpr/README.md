# mpr：panshi 的基础库

与 `panshi` 平级的一级源码模块，承载与数据域无关的通用能力：配置、文件、日志、时间戳、网络、
项目布局推演、CSV / YAML 读写，以及命令行解析 `flag` / `argparser`。不依赖 `panshi`；`panshi` 的工具有需要时直接
`from mpr...` 引用。

**mpr 不单独发行**：它随 `panshi` 的 wheel / sdist 一起分发，版本跟随 `panshi`；其它项目做研究
时可以从 `panshi` 安装、用 git / path 引用源码，或按目录复制。Rust crate 标为 `publish = false`，
不单独上 crates.io。

## 路径与名称

| 项 | 名称 |
| --- | --- |
| 目录 / import | `mpr`（`import mpr`、`mpr::flag`、`mpr::argparser`） |
| Python 分发 | 随 `panshi` 发行包分发，不是独立 distribution |
| Rust crate | 工作区成员 `quant1x-mpr`，`[lib] name = "mpr"`，`publish = false` |
| Go 包路径 | `github.com/quant1x/foundations/mpr` |

```python
from mpr.argparser import Parser
from mpr.base.timestamp import Timestamp
from mpr.config import config
from mpr.flag import FlagSet
```

## 目录

| 路径 | 内容 |
| --- | --- |
| `base/` | 通用基础设施：文件、日志、时间戳、网络、交易所适配、数值、项目布局；`globmatch` 为五语言对等实现，`slab` 为 Zig 实现 + C11 对等实现 + Python 绑定 |
| `flag/` | Go `flag` 语义的命令行解析（Python / Rust / Go / C++ / Zig），见 [flag/README.md](flag/README.md) |
| `simd/` | 定长向量原语：逐元素运算、比较、取整、转换、归约与洗牌（Zig 实现 + Go 的 AVX2 汇编，语义锚点 xsimd 14.3.0），见 [simd/README.md](simd/README.md) |
| `argparser/` | argparse 语义的命令行解析：定义、解析、帮助版式与补全生成（Python / Rust / Go / C++ / Zig），见 [argparser/README.md](argparser/README.md) |
| `yaml/` | 只依赖标准库的 YAML 读取与保注释格式化（Python / Rust / C++ / Go / Zig），见 [yaml/README.md](yaml/README.md) |
| `csv/` | 只依赖标准库的 CSV 行级读写：RFC 4180 核心、可替换方言、引号内换行、失败行号与字节级零拷贝行构造（Python / Rust / C++ / Go / Zig），见 [csv/README.md](csv/README.md) |
| `config/` | 用户配置：`quant1x.yaml` 定位与解析、`~/.quant1x` 下的目录派生，见 [config/README.md](config/README.md) |
| `__init__.py` | Python 包入口（不做重导入，保持轻量） |
| `mod.rs` | Rust crate 入口 |
| `Cargo.toml` | Rust crate `quant1x-mpr`（lib 名 `mpr`，不发布） |

`flag` 的解析口径、跨语言功能清单与测试见 [flag/flag.md](flag/flag.md)；`argparser` 的同名内容见
[argparser/argparser.md](argparser/argparser.md)。两者语义互不相关：`flag` 只认 `-name`、遇到第一个非 flag
即停、没有子命令；`argparser` 是完整语义（选项取值、位置参数、子命令、帮助版式、补全）。

## 分发边界

- **Python**：`mpr`、`mpr.base`、`mpr.config`、`mpr.argparser`、`mpr.csv`、`mpr.yaml` 与 `mpr/flag/flag.py` 随 `panshi` 的 wheel / sdist 分发。
- **Rust**：`quant1x-mpr` 只打包 `**/*.rs` 与 `**/*.md`，且 `publish = false`；其它项目用
  git / path 依赖取用。当前 Rust 实现有 `flag`、`argparser`、`base/globmatch`、`yaml` 与 `csv`；`base/` 其余模块按需补齐。
- **Go**：`flag.go`、`argparser/`、`simd/`、`yaml/`、`csv/` 与 `base/globmatch.go` 是对等实现；包路径在 `mpr/` 下。
- **C++**：`flag`、`argparser`、`globmatch` 与 `csv` 有对等实现，CMake 目标分别为 `mpr_flag`、`mpr_argparser`、`mpr_globmatch` 与 `mpr_csv`。
- `base/` 的 `__init__.py` 按需加载，只取 `mpr.base.environment` 这类子模块时不会连带
  `loguru` / `numpy`；需要 pandas / loguru 等能力时安装 `panshi[legacy]`。

## 构建

```bash
pip install -e .                        # 从仓库根安装 panshi, 同时得到 mpr
python -m mpr.argparser.parser_test     # argparser 的 Python 用例
python -m mpr.csv.csv_test              # csv 的 Python 用例
python -m mpr.yaml.yaml_test            # yaml 的 Python 用例
cargo test -p quant1x-mpr               # Rust
cargo test -p quant1x-mpr --lib yaml    # Rust (yaml)
cargo test -p quant1x-mpr --lib csv     # Rust (csv)
go test ./mpr/yaml/                     # Go (yaml)
go test ./mpr/csv/                      # Go (csv)
zig test mpr/yaml/yaml_test.zig         # Zig (yaml)
zig test mpr/csv/csv_test.zig           # Zig (csv)
ctest --test-dir build/release-dynamic -C Release -R mpr_yaml  # C++ (yaml)
ctest --test-dir build/release-dynamic -C Release -R mpr_csv   # C++ (csv)
go test ./mpr/flag/... ./mpr/argparser ./mpr/base  # Go
GOAMD64=v3 go test ./mpr/simd               # Go (simd, AVX2)
zig test mpr/flag/flag_test.zig         # Zig
zig test mpr/base/globmatch_test.zig    # Zig (globmatch)
zig test mpr/simd/simd_test.zig         # Zig (simd)
zig build test                          # Zig 全量离线用例 (含 slab / simd)
zig build slab-lib                      # slab 的 C ABI 动态库 (ctypes 绑定的前置)
```

C++ 的 `flag`、`argparser` 与 `globmatch` 与 `panshi` 共用仓库根 `CMakeLists.txt` / `conanfile.py`，目标分别为
`mpr_flag`、`mpr_argparser` 与 `mpr_globmatch`。
