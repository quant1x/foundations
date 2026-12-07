# foundations

Quant1X 基础设施库 —— monorepo、多语言、偏数据标准化。

**Python 是 spec，Rust 是生产实现。** 任何语义都先在 Python 侧落成可读的契约与用例，再由 Rust 逐项对齐、扛生产流量。

> 当前仅收录 **panshi（磐石）**，其余目录为存量代码，尚未纳入新契约体系。

## 仓库与镜像

开发、工单与发布都在 Codeberg（`quant1x/foundations`）；GitHub（`github.com/quant1x/foundations`）是定时
同步过去的只读镜像。Go 模块路径取 GitHub 侧，所以 `go get github.com/quant1x/foundations/...` 可以直接解析；
提交与工单仍然走 Codeberg。

## 项目定位

金融数据的难点不在算得快，而在算得**一样**：同一份数据在不同语言、不同服务、不同批次里，如果边界语义各说各话（`T+1` 到底踩哪一天、非交易日要不要出点、缺失值填 0 还是 NaN），下游所有结论都不可复现。

foundations 的做法是把这些语义从业务代码里抽出来，做成一层可共享的基础设施：

- **数据标准化**：交易日历、证券代码、时区与时间粒度、数值精度与缺失值表示 —— 凡是需要跨服务对齐的东西，先在这层钉死定义；
- **多语言同构**：同一套语义在每种语言里有一份同名实现，跑同一批测试用例，杜绝“Python 原型是一套、生产是另一套”；
- **monorepo 收拢**：所有语言实现放在一个仓库、按模块并列，语义改动一次提交同步走完。

## 与组织内其它项目的关系

本仓是 **Quant1X（鲲腾）组织的并行研究项目**：为组织内其它项目（如集成项目 `quant1x`、工具库 `mopr`）
做功能研究与试错 —— 语义先在 Python 侧成形，用多语言对等实现与同一批用例验证；功能稳定后，由需要它的
项目按需迁入。

由此有三条边界：

- **仓内自足**：本仓不依赖组织内其它项目的实现，能力在仓内自足；
- **允许阶段性重复**：同一能力在某一阶段可能两处各有一份，本仓负责试错与收敛，迁入方按自身依赖面
  与发布节奏取舍；
- **迁出即各自发展**：功能迁入其它项目后，本仓是否保留该实现由本仓按需决定，不做跨仓双向同步。

## 多语言角色分工

| 角色 | 语言 | 职责 | 产物 |
| --- | --- | --- | --- |
| **spec** | Python | 定义数据契约、算法语义、边界条件；以可执行用例把语义固化下来；负责人工校对与快速试错 | `panshi/**/*.py`、`mpr/**/*.py` |
| **production** | Rust | 按 spec 逐项实现，面向服务的性能与内存/类型安全；不允许自行发明语义 | Cargo 工作区：`panshi` crate + `mpr` 基础库（`publish = false`）+ `crates/macros` 过程宏 |
| **tooling** | Go | 工具链与对等实现 | `panshi/**/*.go`、`mpr/**/*.go` |
| **legacy** | C++ | 早期项目依赖的兼容实现；MSVC + CMake + Conan | `panshi/**/*.cpp` / `*.h`、`mpr/**/*.cpp` / `*.h` |
| **reserve** | Zig | 技术验证，不承诺生产 | `panshi/**/*.zig`、`mpr/**/*.zig` |

一致性规则（违反即视为缺陷）：

1. **语义先落地再实现**：能在 Python 侧跑出确定结果的语义，才允许进 Rust 或其它对等实现；任何语言不得引入 spec 中没有的行为分支。
2. **同一批用例各语言都跑**：用例以数据边界（节假日、跨时区、跨粒度、缺失输入）为重点，不允许只对某一侧放宽。
3. **冲突以 spec 为准**：结果不一致时，判定依据是 Python 侧的描述与用例，修正方向永远是改非 Python 实现（除非确认 spec 描述错了，那先改 spec 再同步）。
4. **同义同名**：模块名、类型名、枚举成员名跨语言保持一致，便于按名字回溯。

> 语言轴线以 Python 为语义源、Rust 为生产主线；Go / C++ / Zig 按需对等实现，不反向定义语义。

## 当前收录：panshi 与 mpr

- **panshi（磐石）**：数据域基础设施，承接上面说的“数据标准化”，是契约层。
- **mpr（基础库）**：与 panshi 平级的一级源码模块，承载配置、文件、日志、项目布局、命令行解析与
  向量运算等通用能力。**不单独发行**，随 `panshi` 的 wheel / sdist 分发；Rust crate 为 `publish = false`。

`panshi/tool` 的项目布局与 `.env` 读取直接引用随包分发的 `mpr`；其它项目可用 git / path 取用。

### 日历契约 `panshi/data/calendar.py`

两个概念，一个管“是什么”、一个管“怎么答”：

- `CalendarType`（`IntFlag` 类型位掩码）：一个日期承担哪些角色就是一组 bit。`CALENDAR` 自然日 → `BUSINESS` 工作日 → `TRADING` 交易日，前三位逐级收窄、位序越高收得越紧；`SETTLEMENT` 结算日、`REPORTING` 报告日、`FINANCIAL` 财务日不决定在册与否，只是叠加在其上的业务概念，可与前三位按位组合（例：`CalendarType.TRADING | CalendarType.FINANCIAL` 表示“交易日且为财务日”）。
- `Calendar`（抽象基类，日历本体）：约定一份日历必须回答什么 —— `mask_of`（某天承担什么角色）与 `select`（哪些日子承担这些角色）为抽象方法；`test`（某天是否承担指定角色）与 `latest`（不晚于基准时刻的最近日期）由这两个派生，子类不必各写一遍。数据源可以是静态预计算表、按规则推导或远端接口。
- `MarketCalendar`（`Calendar` 的预计算实现）：升序日期序列 + 逐项对齐的类型掩码。`MarketCalendarRegistry` 按交易所代码注册/取用，注册的是 `Calendar` 而非具体类。

```python
from panshi.data.calendar import CalendarType, MarketCalendar, registry

# days 与 masks 逐项对应, masks 是 CalendarType 的位组合
registry.register("SSE", MarketCalendar(days, masks))

# "上交所截至此刻最近一个交易日且为结算日的日期"
latest = registry.get_calendar("SSE").latest(utc_ts, CalendarType.TRADING | CalendarType.SETTLEMENT)
```

## 目录布局

```
foundations/
├── AGENTS.md            # 智能体入口: 读什么 / 不许做什么 / 改完怎么验
├── CONTRIBUTING.md      # 协作规范唯一来源: 命名 / 目录 / 文档 / 测试 / 提交 / 工作准则
├── Cargo.toml           # rust 工作区清单: 成员 panshi / mpr / labs / crates/macros
├── CMakeLists.txt       # c++ 清单(MSVC + CMake + Conan)
├── conanfile.py         # conan 依赖与工具链生成
├── go.mod               # go 模块清单
├── pyproject.toml       # panshi 的 python 清单
├── panshi/              # 契约层: data / cache / wal / tool
│   ├── Cargo.toml       # crate 清单, lib 根指向 mod.rs
│   ├── mod.rs           # crate 入口
│   ├── cache/           # 按 cron 触发点过期的缓存(python + rust)
│   ├── data/
│   │   └── calendar.py  # python spec: 日历契约
│   ├── wal/             # WAL 页存储(python + rust + c++ + go + zig)
│   └── tool/            # 工程任务工具(依赖 mpr.base 的项目布局)
├── mpr/                 # 基础库(随 panshi 分发): 配置 / 文件 / 日志 / YAML / CSV / 命令行解析
│   ├── Cargo.toml       # quant1x-mpr, lib 名 mpr, publish = false
│   ├── base/
│   ├── config/          # 用户配置定位与目录派生
│   ├── yaml/            # YAML 读取与保注释格式化(python + rust + c++ + go + zig)
│   │   └── yaml.md
│   ├── csv/             # CSV 行级读写与零拷贝行构造(python + rust + c++ + go + zig)
│   │   └── csv.md
│   ├── flag/            # Go flag 语义的命令行解析(python + rust + c++ + go + zig)
│   │   └── flag.md
│   ├── argparser/       # argparse 语义的命令行解析(python + rust + c++ + go + zig)
│   │   └── argparser.md
│   └── simd/            # 定长向量原语(zig 与 go 实现, 语义锚点 xsimd 14.3.0)
│       └── simd.md
├── crates/              # Rust 大型功能库
│   ├── README.md
│   └── macros/          # 过程宏 crate panshi-macros
│       ├── Cargo.toml
│       ├── lib.rs       # 只保留宏入口
│       └── cron_cache.rs
├── labs/                # 实验室: 完整可运行的项目与算法实验, 与契约层分开
│   ├── Cargo.toml       # rust 实验 crate(publish = false)
│   ├── misc/            # 策略与算法实验: 因子 / 公式 / 期权 / VIX / 波浪
│   └── sta/             # 溯源式记账引擎: 无源不入账, 按日期与属地适配当时当地财税规则
└── …
```

Rust 侧是 **Cargo 工作区**：根 `Cargo.toml` 只放成员与共享元数据，`panshi` / `mpr` / `labs`
各是一个 crate，`crates/macros` 是过程宏 crate；`mpr` 不依赖 `panshi`，两者代码路径分别与
`panshi/`、`mpr/` 同形。`panshi` 的 lib 根是 `panshi/mod.rs`；`mpr` 的 lib 根是 `mpr/mod.rs`，
库名 `mpr`。`labs` 只作实验、`publish = false`。`Cargo.lock` 按库的惯例不入库。

Go 侧是单模块（根 `go.mod`），包路径与目录同形（`mpr`、`mpr/flag`、`mpr/argparser`）；C++ 侧由根
`CMakeLists.txt` + `conanfile.py` 驱动，Windows 用 MSVC v143、CMake ≥ 3.25、Conan 2；
Zig 侧按需在各模块目录提供 `build.zig`。

## 快速开始

```bash
python -m mpr.flag.flag_test
python -m mpr.base.dotenv_test
python -m mpr.argparser.parser_test
cargo test --workspace
go test ./mpr/flag/... ./mpr/argparser
zig test mpr/flag/flag_test.zig
```

C++ 侧（Windows / MSVC）先 `conan install . -s build_type=Release -s compiler.runtime=dynamic`，
再 `cmake --preset release-dynamic` 与 `cmake --build --preset release-dynamic`。

## 规范

- 规范正文见 [`CONTRIBUTING.md`](CONTRIBUTING.md)（唯一来源）：语言角色、目录布局、命名与注释、文档、测试、
  变更流程、git 提交、工作准则；
- 智能体入口见 [`AGENTS.md`](AGENTS.md)：开工前必读、硬约束、常用命令与交付自检；
- 提交信息主题模板 `<type>[<language>]:<中文摘要>`，`<language>` 取 `python` / `rust` / `multi`；
- Windows 下提交中文信息一律写 `.git/msg-<主题>.tmp` 用 `git commit -F` 传，别跟 PowerShell 的转义死磕。

## License

[MIT](LICENSE)
