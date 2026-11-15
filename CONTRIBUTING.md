# FOUNDATIONS — 协作规范

> 本文件是**架构与语义层的规范源**：语言角色、目录布局、命名、文档、测试、变更流程。
> git 提交规范与作业纪律的规范源是根目录 [AGENTS.md](AGENTS.md)（已含主题模板、Windows 传参与
> 核对清单），本文件不复制其细则。两处冲突时按主题归属判定：提交与作业纪律 → AGENTS.md，架构 /
> 语义 / 目录 / 文档 / 测试 → 本文件。

foundations 是**单仓多语言库（monolibrary）**：同一份语义，Python 写 spec，Rust 写生产实现，
两侧同名落地、跑同一批用例。

## 目录

| 节 | 主题 | 你大概想找 |
| --- | --- | --- |
| [1](#1-项目定位与核心概念) | 项目定位与核心概念 | Spec / 生产实现 / 用例 / 契约 |
| [2](#2-语言与版本基线) | 语言与版本基线 | 最低版本、语言角色、Go 存量定位 |
| [3](#3-目录与多语言布局) | 目录与多语言布局 | 根即实现根、同名不同后缀、`mod.rs` ↔ `__init__.py` |
| [4](#4-命名与数据契约) | 命名与数据契约 | snake_case、Rust 可见性、标量宽度、字段口径 |
| [5](#5-代码规范) | 代码规范 | 注释边界、base 优先、调试开关、幂等、导入、编码 |
| [6](#6-文档规范) | 文档规范 | 目录 README、模块 `.md` 五节、落地状态、文件名串形 |
| [7](#7-测试规范) | 测试规范 | `temp/` 临时脚本、入库用例、跨语言对拍 |
| [8](#8-变更流程) | 变更流程 | Spec → 实现 → 验证、何时先立提案 |
| [9](#9-版本与发布) | 版本与发布 | tag、setuptools_scm、autochangelog |

---

## 1. 项目定位与核心概念

金融数据的难点不在算得快，而在算得**一样**。foundations 把跨服务必须对齐的语义（交易日历、
证券代码、时区与时间粒度、数值精度与缺失值）从业务代码里抽出来，钉成一层可共享的基础设施。

| 概念 | 含义 | 载体 |
| --- | --- | --- |
| Spec | 语义的权威描述，含可执行用例 | `panshi/**/*.py` 与模块 `.md` |
| 生产实现 | 按 spec 逐项落地、面向服务的实现 | Rust（crate 根即仓库根） |
| 用例 | 把边界语义固化成可执行断言的脚本 | 模块旁 `*_test.py`、`temp/` 下的临时复现 |
| 契约 | 跨语言共享的类型、字段、返回值与失败约定 | 模块 `.md` 的功能清单段 |

设计原则（违反即视为缺陷）：

- **语义先落地再实现**：能在 Python 侧跑出确定结果的语义，才允许进 Rust；Rust 不得引入 spec 中
  没有的行为分支。
- **同义同名**：模块名、类型名、枚举成员名跨语言保持一致，便于按名字回溯。
- **冲突以 spec 为准**：两侧结果不一致时，修正方向永远是改 Rust；确认 spec 描述错了，先改 spec
  再同步 Rust。
- **一次提交同步两侧**：语义改动与两侧实现、模块文档同批提交，不留"先改 Python、Rust 以后补"的
  半成品提交（确实只落一侧时，模块 `.md` 状态须如实标注）。

## 2. 语言与版本基线

### 2.1 最低版本

| 语言 | 最低版本 | 权威出处 |
| --- | --- | --- |
| Python | 3.12+ | `pyproject.toml` 的 `requires-python` |
| Rust | 1.98.1（edition 2024） | `rust-toolchain.toml` 的 `channel` |
| Go | 1.27+ | `go.mod` 的 `go` 指令 |
| C++ | C++20，MSVC v143（19.4x） | 根 `CMakeLists.txt` 与 `conanfile.py` |
| Zig | 0.17+ | 各模块的 `build.zig`（按需） |

- 不得使用高于基线要求的语言特性与 API（含第三方依赖的最低版本要求）；确实需要时，同批提升基线
  并更新 `pyproject.toml` / `rust-toolchain.toml`。
- 版本基线变更时同批更新本表与 [README.md](README.md)。注意 `pyproject.toml` 的
  `[tool.pyright] pythonVersion` 是**类型检查目标**，不是运行基线，两者不要混用。

### 2.2 语言角色与演进顺序

| 顺序 | 语言（角色） | 职责 | 载体 |
| --- | --- | --- | --- |
| 1 | **Python（spec / 研究）** | 先行实现，确定语义、API、默认行为与失败约定；以用例固化边界 | `panshi/`、`mpr/` 与 `labs/` 下的 `.py` |
| 2 | **Rust（生产）** | spec 确定后逐项落地，面向服务的性能与内存 / 类型安全 | Cargo 工作区的 `panshi`、`mpr`（`publish = false`，lib 名 `mpr`）与 `crates/macros` |
| — | **Go（工具链 / 对等实现）** | 工具链与对等实现；`mpr/scoring` 存量维护 | `mpr/**/*.go` 与 `mpr/scoring` |
| — | **C++（存量依赖）** | 早期项目依赖的兼容实现，MSVC + CMake + Conan | `mpr/**/*.cpp` / `*.hpp` |
| — | **Zig（技术储备）** | 技术验证，不承诺生产 | `mpr/**/*.zig`（按需） |

- **主线是 Python → Rust**：语义先由 Python 定，Rust 为生产实现；Go / C++ / Zig 按需对等落地，
  不自行发明分支。
- **新增语言或调整角色**：同批更新本节与 README，再投入使用；各语言公共 API 以 Python spec 为准。
- **Go 不再"只冻不扩"**：`mpr/scoring` 仍原地维护；新语义需要 Go 版本时，按 spec 对等实现。
- **不得把某门语言当成全部语言的语义源头**（反例：文档写"以 Rust 为基准"）。语义判断以 Python
  为准。
- 某能力只在非 Python 侧存在时，先补 Python spec，再谈落地，不允许"某语言有、Python 没有"长期并存。

## 3. 目录与多语言布局

### 3.1 仓库根即实现根

模块目录直接平铺在仓库根（`panshi/`、`mpr/`、`labs/`），**不设 `src/` 层**。清单落在根
（`pyproject.toml` / `Cargo.toml` / `go.mod`）；`mpr` 的 Python 包由根 `pyproject.toml` 一并打包，
Rust 侧用 `mpr/Cargo.toml`。其中根 `Cargo.toml` 是**工作区清单**，成员目录各自还有一份
`Cargo.toml`。模块在两种语言里的路径取自同一目录相对路径，因此语义位置一致：
`panshi/data/calendar.py` ↔ `panshi/data/calendar.rs` ↔ `panshi::data::calendar`。

Rust 工作区成员：`panshi`（可发布，lib 根 `panshi/mod.rs`）、`mpr`（`quant1x-mpr`，lib 名 `mpr`，
根 `mpr/mod.rs`，不依赖 panshi，`publish = false`）、`labs`（实验性，`publish = false`）、
`crates/macros`（`panshi-macros`，过程宏）。crate 名 `panshi` 在 crates.io 上可用，代码路径与
Python 同形（`panshi::cache::cron::CronSchedule` ↔ `panshi.cache.cron.CronSchedule`）。

### 3.2 同一语义平铺、同名不同后缀

```text
panshi/data/
├── calendar.py        # spec
├── calendar.rs        # 生产实现(按 spec 逐项填充)
└── holiday/           # 节假日模块: 代码与按地区分册的文档同处一处
    ├── __init__.py    # spec: rili.pro 取数
    ├── README.md      # 总纲与索引
    ├── chn.md         # 中国
    └── …              # 其余地区, 一地区一份
```

同一功能需要 Go / C++ / Zig 版本时，在同目录再放同词干的 `*.go` / `*.cpp` + `*.hpp` / `*.zig`，
仍只换后缀、不按语言拆目录。

**不得**按语言拆目录（`python/`、`rust/`）把同一功能物理隔开 —— 同目录并列才能形成"看到
`calendar.py` 顺手去看 `calendar.rs` 和 `holiday/README.md`"的对照。工具链要求目录即成包时（Python 的
`__init__.py`、Rust 的 `mod.rs`），在**该功能目录内**加同名入口文件对齐，层级不因此改道。

### 3.3 包的登记

- Python 侧包清单以各级 `pyproject.toml` 的 `[tool.setuptools]` / `packages.find` 为准；
  **新增一级 / 二级子包必须同批核对**，否则装出来的包缺模块。本文件不抄清单 —— 抄下来就会过时。
- Rust 侧新增子模块时，在父级 `mod.rs` 里声明（`pub mod data;`），与 `__init__.py` 同批落地。
- 仓库根**不是** Python 顶层包：顶层包是 `panshi`、`mpr` 与 `labs`。`panshi` 与 `mpr` 是一级源码
  模块，但**只有一个发行单元**：根 `pyproject.toml` 同时打包 `panshi` 与 `mpr`，`mpr` 不单独发行；
  `labs` 不随发行物分发（见 §5.5）。

### 3.4 文件命名：前缀即物理命名空间

同一功能拆成多个文件时，文件名统一用「功能名前缀 + 下划线 / 连字符 + 角色名」：日历的按地区拆分
写作 `holiday/chn.md`、`holiday/hkg.md`，索引入口是 `holiday/README.md`；Python 模块的角色后缀用
`_test`。前缀只用于同族分组，功能名已唯一的文件直接以功能名命名（`calendar.py`、`types.py`）。

扩展名同样收口：**本仓自有的 YAML 一律 `.yaml`，禁止 `.yml`** —— 源码、配置与数据同等适用，
不因工具默认或外部样例而破例；`docs/` 下的外部资料不受此约束，保持原样。

### 3.5 `temp/`：仓库的垃圾站

- 临时验证、一次性复现、抓取或导出的数据、中间产物、半成品草稿，一律落在仓库根 `temp/` 下，
  **层级必须复刻源码结构，禁止扁平堆在 `temp/` 根目录**：
  - 单文件探针 / 用例按被验证对象的相对路径复刻：`panshi/data/holiday.py` →
    `temp/panshi/data/holiday_check.py`；`.githooks/text_check.py` → `temp/.githooks/text_check_test.py`。
  - 配套产物（截图、日志、导出数据）与产生它的脚本**同目录**，不单独摆在根上。
  - 跨目录的全仓审计 / 迁移脚本放 `temp/<最近的相关目录>/`（如 `temp/scripts/`），同样不得落在根。
  - 自检：`temp/` 根目录出现散落文件，就是放错了。
- **落点边界：只在项目目录内写**。智能体与脚本产生的临时文件、导出物、调试脚本都落 `temp/`，
  **不得写到项目目录之外** —— 家目录、桌面、系统临时目录、外部仓库一律不写，避免到处留垃圾。
  工具自身的缓存（`__pycache__/`、`target/`）例外，由工具管理。确需写到项目外（如修改编辑器配置）时，
  必须先得到用户明确要求，并在回复里点名具体路径。
- `temp/` 在 `.gitignore` 中，**不入库、不进提交**，也不属于交付物：里面允许乱，但只允许在 `temp/`
  里乱 —— 不要把这些文件塞进 `panshi/`、`mpr/`、`labs/` 等源码目录，会被下一个人当成契约。
- 文档、代码与提交信息**不得引用 `temp/` 里的路径**（那条路径在别人机器上不存在）。需要长期存在的
  用例见 §7.1，需要长期存在的资料见 §6.5。
- 与 `Cargo.lock`、`_version.py`、`target/`、`__pycache__/` 这类工具链产物区分：后者由 `.gitignore`
  与工具自己管理，不手工挪进 `temp/`。

## 4. 命名与数据契约

### 4.1 总纲：semantic name 优先

Python 与 Rust 的公开函数名一律 `snake_case`；Go 的导出名按语言惯例写 PascalCase，C++ / Zig 的
函数名写 `snake_case`。各语言都不得用字形差异推翻语义名。

跨语言"命名一致"指**语义名一致**，不是字形一致。反例：在 Python 侧写 `getQuarterByDate`，再声称
"Rust 那边就是这么叫的" —— 正确写法是 Python / Rust 都叫 `get_quarter_by_date`，Go 叫
`GetQuarterByDate`，谁都不能用自己的字形推翻语义名。

### 4.2 代码内书写惯例

| 语言 | 类型 / 类 | 函数 / 方法 | 变量 / 字段 | 常量 / 枚举成员 |
| --- | --- | --- | --- | --- |
| Python | PascalCase | snake_case | snake_case | UPPER_SNAKE（`IntFlag` 成员） |
| Rust | PascalCase | snake_case | snake_case | 变体 PascalCase、`const` SCREAMING_SNAKE |
| Go | PascalCase | PascalCase（导出）/ camelCase（私有） | camelCase | PascalCase |
| C++ | PascalCase | snake_case | snake_case | UPPER_SNAKE |
| Zig | PascalCase | snake_case | snake_case | UPPER_SNAKE |

### 4.3 Rust 模块树与可见性

- `panshi/mod.rs` ↔ `panshi/__init__.py`，`panshi/data/calendar.rs` ↔ `panshi/data/calendar.py`：
  同目录、同词干，只换后缀。
- **公开面最小化**：`pub` 只给 crate 外真正需要的项；模块间共享用 `pub(crate)`；其余私有。新增
  `pub` 条目等于新增契约，同批写进模块 `.md` 的功能清单。
- 公开路径即语义路径（`panshi::data::calendar::Calendar`），不得用 `pub use` 把符号
  搬到别的层级后当成新契约。

### 4.4 公开符号命名

- 类型名不受蛇形约束：类 / 枚举 / 结构体沿用 PascalCase，且**跨语言同名**（`Calendar`、
  `CalendarType`、`MarketCalendar`）。
- 枚举成员按语言惯例书写、按语义对应，并在模块 `.md` 的功能清单里给出对照（Python
  `CalendarType.TRADING` ↔ Rust `CalendarType::Trading`）。**不得以某一侧的字形推翻另一侧**。
- 语义名以 Python（spec）为准：新语义先在 Python 定名，Rust 沿用；只有 Rust 侧存在的名字一律视为
  待补的 spec 缺口。

### 4.5 标量类型

- **Python 不做名义类型**：整数就是 `int`、浮点就是 `float`，不引入 `i8` / `u8` 一类的注解层，也不
  靠它们做越界校验。
- **Rust 显式宽度**：整型写 `i32` / `i64` / `u32` / `u64`，浮点写 `f64`；**禁止** `usize` / `isize`
  穿过契约边界（长度与下标可在循环内部使用，但不进类型字段与序列化）。
- 宽度与单位（秒 / 毫秒 / 微秒、交易日序号 / Unix 时间戳）属契约，写进模块 `.md`，不靠读实现猜。

### 4.6 数据契约

跨语言共享的类型、字段名、默认值、缺失值表示与失败约定，以模块 `.md` 为准，禁止各语言各自定义；
字段名统一小写蛇形。日期与时间必须写明时区口径（UTC 时间戳 / 交易所本地日）与粒度，且两侧一致
（口径示例见 [panshi/data/holiday/README.md](panshi/data/holiday/README.md) 与 `calendar_zone.py`）。

## 5. 代码规范

### 5.1 注释：只说是什么、怎么做

**注释回答"这是什么、为什么这样"，不回答"它是怎么变成这样的"。**

- **该写**：功能语义、行为契约、边界条件、外部系统的怪癖与已知失效（上游不给 `Last-Modified`、
  某国补假要顺延、库标的估算节日与事实不符）。这类"为什么不得不这么写"最容易失传。
- **不该写**：变更叙事 ——「原来是 X，现在改成 Y」「本轮 / 上一版怎么做的」「这个函数曾被删掉又加
  回来」。它们描述的是过去某一版代码，下一次改动后立刻变成谎言。改造动机写进提交信息，由
  `git log` / `git blame` 承担。
- **自检**：把注释里的"本轮 / 上一版 / 现在改成 / 曾经"删掉后是否仍成立 —— 仍成立写的是功能；
  不成立写的是过程。描述现状的失效不算过程（「该式恒为真，别照着注释信它的返回值」是现状）。
- 跨语言差异、失败约定、平台与地区差异等**语义判据**写进模块 `.md`，不留在代码注释里。

### 5.2 通用能力优先落 `mpr/base`

`mpr/base/` 是基础库的通用能力层（配置、文件、日志、时间戳、网络、交易所适配、数值）。
与业务域无关的辅助能力，一律**先问 base、再写调用方**。

`mpr` 与 `panshi` 平级、随 `panshi` 分发，不属于 `panshi` 契约层；`panshi/tool` 等调用方直接
`from mpr...` 引用它。

- **先查后写**：写通用性辅助函数前先查 `mpr/base/` 对应模块；已有则复用，禁止在业务模块（含私有
  函数）另写等价实现 —— 私有副本必然分叉（精度、失败哨兵、单位口径各不相同），调用方看不出来。
  判据：**把函数名里的业务词去掉还能通用**，就是通用能力。
- **先补 base 再用**：base 没有该能力时，把实现落在 base 的对应模块（`mpr/base/*.py` 与其 Rust
  同名实现），业务模块只调用。
- **跨语言同口径**：base 的新能力先由 Python 定名定语义，再 Rust 跟随；共用同一语义名、同一返回
  口径、同一失败约定。
- **回扫既有实现**：base 统一某项能力后，把散落在调用方的私有实现收敛过来并确认已成死代码。
- **边界**：base 只收与业务域无关的通用能力；地区口径、会计科目、报表格式这类业务语义留在本模块
  （`panshi/`、`labs/sta/`）。

### 5.3 调试开关

**行为决策归模块自己，不由调用方干预**。凡属模块内部策略的事（要不要补假、补哪一段、何时刷新），
公开 API 不暴露"做不做"的开关 —— 调用方一干预，同一份语义就有两个判据。

仅为调试 / 测试保留的开关**一律 `debug_` 前缀**：

- 命名 `debug_auto_refresh`，不是 `auto_refresh` / `no_refresh` / `offline`；配套环境变量同样带前缀。
- 默认值即生产行为（不传 = 交给模块自己判），调试值只能显式给出。
- docstring 与模块 `.md` 写明「调试 / 自检用，生产路径不传、不设」。
- 不得把它当功能开关写进业务调用方。

### 5.4 重复触发与幂等

定时任务会被重复触发（进程重启补跑、调度窗口重叠、时钟回拨）。项目要求**模块自己幂等**：同一批
输入重复执行，结果与只执行一次相同。

- **落盘按业务主键覆盖，不追加**：先读全量、按主键覆盖、再整表回写。往文件尾部追加是典型反例 ——
  重复触发就多出一份重复行，且不会有任何报错。
- **聚合 / 计数不得"先读再改"**：用覆盖写或带唯一键的 upsert；`+= 1`、`append` 要么放进幂等事务，
  要么本身按事件唯一键去重。
- **marker / 判陈时间戳变化不算破坏幂等**：它是元数据，不是业务数据。
- **确实做不到幂等的路径必须登记**：在模块 `.md` 的 TODO 段写明"重复触发会怎样、为什么暂时接受"。
- **用例要能证明**：涉及写盘的模块，至少有一条"同一批输入跑两遍，产物一致"，能比字节就别只比行数。

### 5.5 Python 包形态与导入

- **顶层包是 `panshi` / `mpr` / `labs`**，不是仓库名，也不是 `panshi.data` 这种二级路径。
  根 `pyproject.toml` 同时打包 `panshi` 与 `mpr`；包清单见其 `[tool.setuptools]`（§3.3）。
- **包入口只做曝光，不写业务代码**：`__init__.py` 就是门脸 —— 只允许 `from .<模块> import ...` 与
  `__all__`，实现在同目录**按职责命名**的模块里（如 `cron.py`、`store.py`）。调用方只认包名 ——
  `from panshi.data.holiday import get_holidays`，不写具体实现文件。理由：`__init__.py` 是包的公开面，
  实现堆进去会让"改实现"与"改契约"无从区分，也会让调用方习惯性依赖内部文件路径，日后重排即破坏下游。
- **`_api.py` 只在必须收敛时用**：当若干实现需要聚合成单一入口（可选依赖、多后端切换、内部加载顺序
  有讲究）时，才加 `_api.py` 做二级门脸，由 `__init__.py` 从它导入；否则一律用职责命名的模块，
  不给每个包都套一层 `_api`。
- **只曝光功能，不曝光实现依赖**：接口地址、私有映射表、缓存路径这类"功能的依赖"留在实现侧，
  不进 `__all__`。调用方不需要知道数据从哪来 —— 换源、换端点时不该改到别人的代码。
- **开发期一律可编辑安装**：在仓库根 `pip install -e .` 一次装好 `panshi` 与随包分发的 `mpr`；
  可编辑安装把包映射回源码树，任意工作目录都能 `import panshi.data.calendar` / `import mpr.flag`。
  未安装时只能从仓库根运行，行为与安装态不同，不作为验证依据。
- **跨包一律绝对导入**：`from panshi.data.calendar import CalendarType`、
  `from mpr.base.timestamp import Timestamp`；包内部用相对导入（`from . import x`）。
  `mpr/` 内部统一用绝对前缀 `mpr.*`。
  **禁止**"省略顶层包"的写法（`from data.calendar import ...`），它在源码形态下偶然可用，装出来
  就断。
- **可执行验证走 `-m`**：`python -m labs.misc.option`、`python -m panshi.data.holiday._api`（后者
  是实现模块，门脸 `__init__.py` 没有 `__main__`）。禁止用 `python panshi/data/xxx.py` 这类路径
  形态 —— 模块会被当成脚本，包内相对导入失效。
- 第三方与本仓同名时看清楚：PyPI 上的 `mopr` 是**外部已发布库**（本仓用的是它的 `io` / `config` /
  `base.Region`），与本仓的 `mpr` 不是一回事。

### 5.6 Rust 侧约定

- 日常三件事：`cargo fmt`、`cargo clippy -- -D warnings`、`cargo check`，提交前跑一遍。
- **错误用 `Result`**：可恢复失败返回 `Result<T, E>`，不 `panic`、不 `unwrap` 上生产路径；错误类型
  与 Python 侧的异常语义一一对应，对应关系写进模块 `.md`。
- **未实现的语义用 `unimplemented!("<缺什么>")` 显式抛出**，不返回零值 / 空集合（见 §5.8）。
- **依赖控制在必要范围**：当前运行时依赖只有 `chrono` 与 `chrono-tz`（理由见
  [panshi/cache/cache.md](panshi/cache/cache.md) 的依赖段），过程宏 crate 的 `syn` / `quote` 只在编译期。
  新增依赖须在模块 `.md` 的依赖段写明"为什么必须是它"，并评估跨平台构建成本。
- `Cargo.lock` 与 `_version.py` 不入库（库的惯例），不要为它们添加提交。

### 5.7 文件编码与行尾

文本文件的编码与行尾由 [.editorconfig](.editorconfig) 定义、由 [.gitattributes](.gitattributes) 落
到 git 入库口径，**两处同改**。两处都只覆盖**本仓自有的源码、项目配置、YAML 与 Markdown 文档**（含
无扩展名的配置与钩子脚本）；`docs/` 下的外部资料，以及 pdf / doc(x) / xlsx / png / html / csv /
ipynb / wiki / txt 等不设任何属性，新增这类文件不必回来补规则 —— **不要用 `[*]` 兜底**。

- **一律 UTF-8 无 BOM、LF 行尾、末尾一个换行、不留行尾空白**（硬规定，不接受例外）。Markdown 例外：行尾双空格是硬换行
  语法，故 `.editorconfig` 对 `*.md` 关闭了 `trim_trailing_whitespace`。
- **Python 编码声明统一写 `# -*- coding: UTF-8 -*-`**：`UTF-8` 大写、保留整行。Python 3 默认就是 UTF-8，
  声明只为书写统一；ruff 的 `UP009` 主张删掉该行，本项目不采纳（见 `pyproject.toml` 的 `[tool.ruff.lint]` 注释）。
- **唯一例外是 Windows 批处理**：`.bat` / `.cmd` 必须 GBK + CRLF（`.editorconfig` 已单独配置）。
- **钩子已随仓库分发**：`.githooks/pre-commit` 查本次新增行是否混入 BOM，`.githooks/commit-msg` 查
  提交信息编码与署名尾注。clone 后执行一次 `git config core.hooksPath .githooks` 生效。
- **工具回写陷阱**：编辑器插件、`Set-Content`、跨平台拷贝可能把整份文件改成 CRLF 或加 BOM，而可见
  字符一字未变 —— 症状是 `git status` 报整个文件被改动、`git diff` 为空。按仓库口径重新检出，不要
  手工另存。
- 新增**源码 / 配置 / 文档**类型时，把 `text eol=lf` 同批写进 `.gitattributes`，否则该类型不受行尾归一化保护；
  资料类不要加。

### 5.8 卡点先抛"不支持"

对齐 spec 的过程中遇到明显卡点或无法决策（缺依赖、spec 未定义、外部机制不明），先把工程做"对"：
**抛明确异常并登记 TODO**，不许用空表 / 零值 / 静默降级糊过去。

三条一起做，缺一条都算没做完：

1. **抛明确异常**：Python `raise NotImplementedError("<哪一项不支持、为什么>")`，Rust
   `unimplemented!("<缺什么>")`；消息里写清缺的是依赖还是 spec 的哪处未定。
2. **登记 TODO**：写进模块 `.md` 的 TODO 段，回答"缺什么、卡在哪、满足什么条件能落"。
3. **状态如实**：模块 `.md` 记 `部分落地（缺 X）` 或 `未落地`，不写"计划中"。

**为什么**：空表会被下游读成"这一天 / 这只票没有数据"，把"没实现"伪装成事实；异常让缺口在第一次
调用就暴露，也让调用方有明确的分支可判。

## 6. 文档规范

文档与代码同目录、同生命周期：**没有 `README.md` 的目录、没有模块 `.md` 的跨语言实现，都视为未
完成**。

### 6.1 每个目录必须有 `README.md`

与第一个源文件**同一次提交**落地。内容至少包括：目录职责与边界（收什么、不收什么）、文件与子目录
清单、与上下层模块的关系。子目录只写自己的职责，引用上层条款给相对链接，不整段复制父目录的内容。
目录 `README.md` 是索引，功能级细节下沉到功能 `.md`。

### 6.2 跨语言实现必须有模块 `.md`

同一语义存在两种语言实现（`panshi/data/calendar.py` ↔ `panshi/data/calendar.rs`）时，必须有**同
目录、同词干**的模块文档（`panshi/data/calendar.md`）。单语言独有实现可并入目录 `README.md`，
**一旦落地第二门语言就必须补模块文档**。改语义、新增语言实现、新增公开 API 都在同一次提交里更新
该 `.md` —— 只改代码不改文档视同未完成。

### 6.3 模块 `.md` 的五节结构

**骨架的唯一来源是 [docs/MODULE-TEMPLATE.md](docs/MODULE-TEMPLATE.md)**：新写或重写模块 `.md` 时从该文件
复制一份、改名落到目标目录（同目录、同词干），就地填实。本节只记硬规则与判据的落点，不重复模板正文；
模板与本节冲突时，以本节与 §2.2 为准，并同批修正模板。

| 段 | 承载内容 |
| --- | --- |
| 标题 | 模块名 + 一句话定位，含边界（做什么 / 不做什么） |
| 1. 路线图 | 「当前位置与下一步」一段话 + 逐语言快照表（阶段 / 语言与角色 / 载体 / 状态 / 说明）；五门语言一律列出，未落地的行状态写「未落地」、载体写 `—` |
| 2. 功能清单 | 表前先写死必须一致的口径（返回值、失败约定、单位与精度、平台差异）；**一行一个功能**的跨语言对照表，列序固定 `python → rust → c++ → go → zig`，行尾是落地状态；API 分两层时补 §2.1 |
| 3. 依赖 | 出向（依赖了谁、为什么必须是它）与入向（谁依赖它、有无反向约束）两张表；只用标准库时写明「本模块无三方运行时依赖」 |
| 4. 测试 | 六小节：4.1 单元测试、4.2 覆盖率、4.3 重复度、4.4 静态检查、4.5 基准测试、4.6 契约 / 一致性测试；4.1 / 4.2 / 4.4 / 4.5 的表按语言留行 |
| 5. TODO | 表：待办项 / 缺什么 / 卡在哪 / 关联章节 / 关联 issue / 优先级 |

硬规则：

- **缺节视为未完成**；某节确实不适用时保留标题并写「本模块不涉及…」及原因，不整节删除。
- **指令与骨架分离**：模板里的 `>` 引用块是填写指令，成稿整块删除；正文中的占位段落、表头、图例属于骨架，
  保留并就地填实。成稿不得残留 `<...>` 字样。
- **状态只取三值**（判据见 §6.4），不写百分比、不写「计划中」。
- **可追溯**：§1 / §2 中任一非「已落地」行，必须在 §5 有对应对待办，并由 §5 的「关联章节」反向指回。
- **同一功能跨语言填同一行**，功能名取语义名（动词短语或 API 名），不按文件切行。
- **必实现语言是 `python` 与 `rust`**，`c++` / `go` / `zig` 可选：可选语言不落地不影响该行状态，但列与行照留、格内写 `—`。
- **文档必须是全的**：五门语言的列与行一律预留到位（功能表留列，路线图表与 §4 各表留行）。**未实现不等于不写** —— 删行删列视同缺节；可行性、口径与 TODO 也要按语言交代清楚，不能只写已落地的那门。
- **`zig` 必须显式占位**：`zig` 属可选语言，但**可选不等于可省略** —— §2 / §2.1 的表头要有 `zig` 列，§1 与 §4.1 / §4.2 / §4.4 / §4.5 的表要有 `zig` 行（该节的表存在时），无落地计划也照写（`—` /「未落地」）；缺 `zig` 列或行按缺节处理。

"为什么这么定"的决定与已否决的替代方案，只在必要时补一小段说明；逐次改动流水归 CHANGELOG，不写进
模块 `.md`。

存量 `mpr/base/types.md` 等旧结构（功能语义 / 实现 / 测试）的文档不做一次性批量改写，按模块逐个收敛到
本规范；收敛时顺手核对与代码现状是否一致 —— 陈旧的文档比没有文档更糟，它会让后来的实现照着错的口径写。

### 6.4 落地状态

只写三种，与模板 §2 的判据同一口径：

- `已落地` —— 两门必实现语言（`python` spec 与 `rust` 生产）**均有实现且均有对应用例**，语义完整；
- `部分落地` —— 至少 `python` 侧已落地，但**缺 `rust` / 缺语义 / 缺用例**之一，**必须注明缺什么**；
- `未落地` —— `python` 侧也没有。

`c++` / `go` / `zig` 为可选的对等实现（§2.2），有实现也不改变状态，但文档要为它们留位（§6.3）。不写
"计划中"这类无承诺的占位，待办放 §5 TODO 段。

### 6.5 源码目录放档案，`docs/` 放资料与计划

- 源码目录里的 `.md` 是**档案**：只描述本目录现有的文件（职责、语义、失败约定、依赖、测试、已知
  缺口），与代码同寿。
- **原始资料、口径依据、跨模块计划与盘点放 `docs/`**（现有 `docs/finance/` 即企业会计准则与科目
  表资料）。计划会随进度过期，与档案混在一处必然互相拖累。
- `docs/` 每个子目录同样有 `README.md` 作索引，新增或移动文件时同步更新。

### 6.6 文档文件名用串形

文档（`*.md`）文件名一律 **kebab-case（串形）**：全小写、单词间用半角连字符 `-`，**不用下划线**、不用空格、
不用驼峰。例：[`docs/git/commit-message.md`](docs/git/commit-message.md)、
[`docs/security/dengbao-nist-iso-mapping.md`](docs/security/dengbao-nist-iso-mapping.md)、
[`docs/MODULE-TEMPLATE.md`](docs/MODULE-TEMPLATE.md)。

两条例外都由「名字必须与它描述的对象对齐」推出，不是风格偏好：

- **模块档案随代码词干**（§6.2）：Python / Rust / Go / C++ 的源文件名是 `snake_case`，同词干的 `.md` 也就是
  `snake_case`（`mpr/flag/flag.py` ↔ `mpr/flag/flag.md`）。这类名字由代码决定，不另立一串。
- **仓库级规范与索引文件全大写**：`README.md` / `CONTRIBUTING.md` / `AGENTS.md` / `CHANGELOG.md` /
  `DESIGN.md` / `TRANSCRIBE.md` / `MODULE-TEMPLATE.md` 共用大写形态，单词间仍用连字符；大写是「规范 /
  索引」的标记，不表示可以用下划线。

改名必须**同批更新所有引用**（所在目录的 `README.md` 索引、正文相对链接、脚本里的路径），一次提交完成，
不留指向旧名的链接。

存量：`docs/finance/` 下仍有一批下划线命名的资料文档（如 `cas_01_2006.md`、`coa_plan.md`），该目录另有
`TRANSCRIBE.md` 的转录标准，改名单独一轮收敛，新写的文档不得再沿用旧形态。

## 7. 测试规范

### 7.1 入库用例：模块旁 `<模块>_test.py`

- 与模块同目录、同词干，`if __name__ == "__main__":` 为入口，用 `python -m <包>.<模块>_test` 运行
  （例：`panshi/data/calendar_test.py` → `python -m panshi.data.calendar_test`）。
- 用例要有**断言**，失败时以非零退出码结束；不依赖人工看输出判断成败。
- 不得依赖网络与外部数据源；必须依赖时用本地固定样本，并在模块 `.md` 的测试段说明来源。

### 7.2 垃圾站：`temp/`

一次性复现、探索性验证、生成中间数据的脚本与其输出，落 `temp/`（§3.5），层级复刻源码，**不入库**。
判据：这条脚本三个月后还有人对拍价值吗？有 → 收敛成 §7.1 的用例入库；没有 → 留在 `temp/` 自生自
灭。`temp/` 满到影响工作时手工清理，别指望别人替你分辨哪份还有用。

### 7.3 跨语言一致性以执行为准

同一语义在两侧落地时，**期望值只由 Python 生成**，Rust 侧比对，不允许反向从 Rust 生成期望值，也
不允许"看起来一样"就算通过。对拍样本按边界选取并写进模块 `.md` 的测试段。

### 7.4 边界优先

用例重点在数据边界，而不是快乐路径：节假日与补假顺延、跨时区与跨年、交易日 / 工作日 / 自然日的
口径切换、缺失输入与空集合、重复触发（§5.4）。每个边界至少一条用例，覆盖不到的在模块 `.md` 记
未覆盖原因。

### 7.5 存量说明

`labs/misc/waves_test.py`（绘图）、`labs/misc/option_test.py`（联网取数后打印）是**演示脚本**：无断
言、无退出码判据，不是契约用例，不作为验证依据；新用例不复制这种形态。

## 8. 变更流程

行为变更一律按 **Spec → 实现 → 验证** 顺序推进，任何一步都不得跳过验证。

**先建单，再动手**：每项功能或任务先在 Codeberg 建一张 Issue，把背景、目标与验收写进正文；
完成后把工单号写进提交信息正文。建单用本仓工具，不必开网页：

```bash
labs-git-issue create --title "feat: ..." --body-file temp/issue.md --label feature
labs-git-issue list --state open
```

用法与鉴权见 [panshi/tool/git/issue/README.md](panshi/tool/git/issue/README.md)。不建单直接改代码，事后
就只剩提交信息里的一句解释 —— 为什么做、做到哪一步都无从追溯。

1. **Spec 先行**：先在 Python 侧把语义写成确定结果（代码 + 用例），边界口径写进模块 `.md`。
2. **实现跟进**：Rust 按 spec 逐项落地，不自行发明分支。
3. **对拍验证**：用同一批边界样本跑两侧，逐值比对（§7.3）。
4. **文档同批**：模块 `.md` 的功能清单、状态、TODO 与本轮改动一致。
5. **一次提交**：两侧实现 + 用例 + 文档同一提交；只落一侧时状态如实标注。

**需要先立提案**（在 issue 里写清背景、候选方案、影响面，长篇论证落 `docs/` 下的独立文档）：

- 新增或变更跨语言契约（类型、字段、返回值、失败约定）；
- 破坏性变更（改公开 API、改落盘格式、改默认行为）；
- 引入外部依赖或新增第三门语言；
- 替换某个语义的权威实现。

**不需要提案**：单侧重构、缺陷修复、用例补全、纯文档与注释修正 —— 直接提交。

定案结论必须**回写仓库文档**：AI 协作者与后来人读的是仓库，不读 issue 评论。

## 9. 版本与发布

- 版本唯一由 git tag（`vMAJOR.MINOR.PATCH`）决定：Python 侧由 setuptools_scm 从 tag 生成各自的
  `_version.py`（**不入库**），Rust 侧由 autochangelog 写入根 `Cargo.toml` 的
  `[workspace.package] version`。
- **Rust 版本唯一源**是 `[workspace.package] version`：各成员一律 `version.workspace = true`，
  不得写成固定值；仓内 crate 之间的依赖约束用无上限宽松段（如
  `panshi-macros = { version = ">=0.1", path = "crates/macros" }`），不随版本号维护。
- **Rust 发布顺序**：先 `cargo publish -p panshi-macros`，再 `cargo publish -p panshi` —— 后者
  打包时会把 path 依赖换成 registry 依赖去解析，宏 crate 未上架时 `cargo package` 就会失败。
  `mpr`（`quant1x-mpr`）是 `publish = false` 的源码级基础库，不单独发布；`labs` 同样
  `publish = false`，不参与发布。
- **Python 发布**：只发布 `panshi` 一个发行包（`labs-tool-publish --root .`），`mpr` 随其
  wheel / sdist 一并分发。
- **普通提交不得触碰版本号**，不得手动打 tag，不得在提交信息里写版本号或发布信息（细则见
  [AGENTS.md](AGENTS.md) 的提交规范）。
- [CHANGELOG.md](CHANGELOG.md) 由 autochangelog 生成，**禁止手工编辑**。
- 发布走 `labs-tool-publish`（`panshi/tool/publish`，[说明](panshi/tool/publish/README.md)）：
  认项目名 → 按需装 `build` / `twine` → 构建 sdist + wheel → 版本查重 → `twine upload`。
  在仓库任意目录都能跑（向上找 `pyproject.toml`），`--root <dir>` 可指定别的项目；脚本形态的
  `scripts/publish.ps1` / `publish.sh` 保留给不装 panshi 的环境，逻辑与此一致。
