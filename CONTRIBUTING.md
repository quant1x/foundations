# FOUNDATIONS — 协作规范

> **本文件是本仓库唯一的规范源**：架构与语义、目录布局、命名与注释、文档、测试、变更流程、
> git 提交与工作准则全部在这里。根目录的 [AGENTS.md](AGENTS.md) 只是面向 AI 的入口索引
> （读什么、哪些线不能踩、改完怎么验）；与本文件冲突时**以本文件为准**。
> 构建、依赖与发布的具体命令见 [README.md](README.md)「快速开始」与各工具目录的 `README.md`。

foundations 是**单仓多语言库（monolibrary）**：同一份语义，Python 写 spec，Rust 写生产实现，
两侧同名落地、跑同一批用例。

## 目录

| 节 | 主题 | 你大概想找 |
| --- | --- | --- |
| [1](#1-项目定位与核心概念) | 项目定位与核心概念 | Spec / 生产实现 / 用例 / 契约 |
| [2](#2-语言与版本基线) | 语言与版本基线 | 最低版本、语言角色、术语口径 |
| [3](#3-目录与多语言布局) | 目录与多语言布局 | 根即实现根、同名不同后缀、`mod.rs` ↔ `__init__.py` |
| [4](#4-命名与数据契约) | 命名与数据契约 | snake_case、C++ 命名空间、Rust 可见性、标量宽度、字段口径 |
| [5](#5-代码规范) | 代码规范 | 注释格式、base 优先、调试开关、幂等、导入、编码、卡点与抽象接口 |
| [6](#6-文档规范) | 文档规范 | 目录 README、模块 `.md` 五节、落地状态、文件名串形 |
| [7](#7-测试规范) | 测试规范 | `temp/` 临时脚本、入库用例、跨语言对拍、边界优先、覆盖率 |
| [8](#8-变更流程) | 变更流程 | 先建单、RFC 提案、Spec → 实现 → 验证 |
| [9](#9-版本与发布) | 版本与发布 | tag、setuptools_scm、autochangelog、发布工具 |
| [10](#10-git-提交规范) | git 提交规范 | 主题模板、正文、Windows 传参、禁止事项 |
| [11](#11-工作准则) | 工作准则 | 编码前思考、简洁优先、精准修改、目标驱动执行 |

---

## 1. 项目定位与核心概念

金融数据的难点不在算得快，而在算得**一样**。foundations 把跨服务必须对齐的语义（交易日历、
证券代码、时区与时间粒度、数值精度与缺失值）从业务代码里抽出来，钉成一层可共享的基础设施。

本仓同时是 **Quant1X（鲲腾）组织的并行研究项目**：为组织内其它项目做功能研究与试错，语义与多语言
对等实现在这里做稳，稳定后由需要它的项目按需迁入。因此本仓不依赖组织内其它项目的实现，也不承担跨仓双向
同步；同一能力阶段性在两处各有一份是允许的。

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
| Rust | 1.100.1（edition 2024） | `rust-toolchain.toml` 的 `channel`；`Cargo.toml` 的 `rust-version` 同值 |
| Go | 1.27+ | `go.mod` 的 `go` 指令 |
| C++ | C++20，MSVC v143（19.4x） | 根 `CMakeLists.txt` 与 `conanfile.py` |
| Zig | 0.17+ | 各模块的 `build.zig`（按需） |

- 不得使用高于基线要求的语言特性与 API（含第三方依赖的最低版本要求）；确实需要时，同批提升基线
  并更新 `pyproject.toml` / `rust-toolchain.toml` / `Cargo.toml` 的 `rust-version`。
- 版本基线变更时同批更新本表与 [README.md](README.md)。注意 `pyproject.toml` 的
  `[tool.pyright] pythonVersion` 是**类型检查目标**，不是运行基线，两者不要混用。
- C++ 只以 **MSVC v143 + CMake ≥ 3.25 + Conan 2** 为验证环境；GCC / Clang 未纳入本仓验证矩阵，
  新增 C++ 实现不要假设它们能直接编过。

### 2.2 语言角色与演进顺序

| 顺序 | 语言（角色） | 职责 | 载体 |
| --- | --- | --- | --- |
| 1 | **Python（spec / 研究）** | 先行实现，确定语义、API、默认行为与失败约定；以用例固化边界 | `panshi/`、`mpr/` 与 `labs/` 下的 `.py` |
| 2 | **Rust（生产）** | spec 确定后逐项落地，面向服务的性能与内存 / 类型安全 | Cargo 工作区的 `panshi`、`mpr`（`publish = false`，lib 名 `mpr`）与 `crates/macros` |
| — | **Go（工具链 / 对等实现）** | 工具链与对等实现 | `mpr/**/*.go` |
| — | **C++（存量依赖）** | 早期项目依赖的兼容实现，MSVC + CMake + Conan | `mpr/**/*.cpp` / `*.h` |
| — | **Zig（技术储备）** | 技术验证，不承诺生产 | `mpr/**/*.zig`（按需） |

- **主线是 Python → Rust**：语义先由 Python 定，Rust 为生产实现；Go / C++ / Zig 按需对等落地，
  不自行发明分支。
- **必做与可选**：`python` 与 `rust` **必须实现**；`c++` / `go` / `zig` 为**可选对等实现**，
  按需落地，未实现时对照表留 `—`，不改变该行的落地状态。
- **对照表列序固定** `python → rust → c++ → go → zig`：本仓无 Java 存量，将来引入再在末尾增列；
  列序与表头不因角色调整而改。
- **新增语言或调整角色**：同批更新本节与 README，再投入使用；各语言公共 API 以 Python spec 为准。
- **Go 不再"只冻不扩"**：新语义需要 Go 版本时，按 spec 对等实现。
- **不得把某门语言当成全部语言的语义源头**（反例：文档写"以 Rust 为基准"）。语义判断以 Python
  为准。
- **跨语言差异先由 Python 定案**：再推广到生产实现，最后到可选语言；某能力只在非 Python 侧存在时，
  先补 Python spec，再谈落地，不允许"某语言有、Python 没有"长期并存。

### 2.3 术语：语义与实现

跨语言的文档、注释与提交信息按同一条分界用词：

- **语义只谈"是否相同"**：行为、契约、默认值、失败约定只有**相同 / 不同**（可写"一致 / 等价 /
  有差异"）。**不存在"语义同构"** —— 含义是抽象的，没有可供映射的结构。
- **"同构 / 异构"只用于实现**：它描述代码的结构与形式（类型系统、内存布局、控制流、运行时）。
  本仓 Rust / Go / C++ / Zig 的实现都是各语言原生代码，**结构不同 = 实现异构**；它们对外的行为
  必须与 Python spec **语义相同**。
- **标准表述**："实现异构、语义相同"。判断依据永远是 Python spec（§2.2），不写"以某语言为基准 /
  参考实现"。
- **例**：同一个 `value` / `label` 枚举，Python 用 `Enum`、Go 用 `iota` + `map`、C++ 用
  `enum class` —— 实现各异，含义必须完全相同。

## 3. 目录与多语言布局

### 3.1 仓库根即实现根

模块目录直接平铺在仓库根（`panshi/`、`mpr/`、`labs/`），**不设 `src/` 层**。清单落在根
（`pyproject.toml` / `Cargo.toml` / `go.mod`）；`mpr` 的 Python 包由根 `pyproject.toml` 一并打包，
Rust 侧用 `mpr/Cargo.toml`。其中根 `Cargo.toml` 是**工作区清单**，成员目录各自还有一份
`Cargo.toml`。模块在两种语言里的路径取自同一目录相对路径，因此语义位置一致：
`panshi/data/calendar.py` ↔ `panshi/data/calendar.rs` ↔ `panshi::data::calendar`。

**导入 / 包含路径本身属于语义**：同一功能在各语言的模块路径必须同构，路径不同即视为语义不一致，
与函数名、默认值同级对待。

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

同一功能需要 Go / C++ / Zig 版本时，在同目录再放同词干的 `*.go` / `*.cpp` + `*.h` / `*.zig`，
仍只换后缀、不按语言拆目录。

**不得**按语言拆目录（`python/`、`rust/`）把同一功能物理隔开 —— 同目录并列才能形成"看到
`calendar.py` 顺手去看 `calendar.rs` 和 `holiday/README.md`"的对照。工具链要求目录即成包时（Python 的
`__init__.py`、Rust 的 `mod.rs`），在**该功能目录内**加同名入口文件对齐，层级不因此改道。

**语义拆成几个模块，各语言就拆成几个文件**：不得把 Python 的多个职责合并进一个 `.rs` / `.go`；
文件按本节同目录同名不同后缀对位。

**跨语言词干一字不差**：同一语义的文件名不得给某一门语言加 `_` 前缀或其它语言特有记号 ——
`tzdb.py` ↔ `tzdb.rs`，不是 `_tzdb.py` ↔ `tzdb.rs`。原因不只是风格：Go 的构建会忽略 `_`
开头的目录，C++ 保留全局作用域的 `_` 前缀，加了前缀就没有可移植的统一写法；路径本身是语义。
只有**没有跨语言对等物**的单语言实现模块才可以带 `_`（如 `holiday/_api.py`、Rust 的 `lru.rs`）。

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

扩展名同样收口：**本仓自有的 C++ 源码：头文件一律 `.h`，禁止 `.hpp`；源文件用 `.cpp`** —— 这是
硬规定，新增与改名一律照此办理；许可证工具对外支持的扩展名不在本条范围内。**本仓自有的 YAML 一律 `.yaml`，禁止 `.yml`** —— 源码、配置与数据同等适用，
不因工具默认或外部样例而破例；`docs/` 下的外部资料不受此约束，保持原样。

### 3.5 `temp/`：仓库的垃圾站

- 临时验证、一次性复现、抓取或导出的数据、中间产物、半成品草稿，一律落在仓库根 `temp/` 下，
  **层级必须复刻源码结构，禁止扁平堆在 `temp/` 根目录**：
  - 单文件探针 / 用例按被验证对象的相对路径复刻：`panshi/data/holiday.py` →
    `temp/panshi/data/holiday_check.py`；`.githooks/text_check.py` → `temp/.githooks/text_check_test.py`。
  - 配套产物（截图、日志、导出数据）与产生它的脚本**同目录**，不单独摆在根上。
  - 跨目录的全仓审计 / 迁移脚本放 `temp/<最近的相关目录>/`（如 `temp/scripts/`），同样不得落在根。
  - 自检：`temp/` 根目录出现散落文件，就是放错了。
- **工单记录不进 `temp/`**：issue 正文与评论导出到 `docs/issues/`（§8.1），属于工程记录；`temp/`
  只放测试脚本、一次性复现与非工程产出物。
- **落点边界：只在项目目录内写**。智能体与脚本产生的临时文件、一次性导出物、调试脚本都落 `temp/`（工单导出见 §8.1），
  **不得写到项目目录之外** —— 家目录、桌面、系统临时目录（`%TEMP%` / `/tmp`）、外部仓库一律不写，
  避免到处留垃圾。工具自身的缓存（`__pycache__/`、`target/`）例外，由工具管理。确需写到项目外
  （如修改编辑器配置）时，必须先得到用户明确要求，并在回复里点名具体路径。
- `temp/` 在 `.gitignore` 中，**不入库、不进提交**，也不属于交付物：里面允许乱，但只允许在 `temp/`
  里乱 —— 不要把这些文件塞进 `panshi/`、`mpr/`、`labs/` 等源码目录，会被下一个人当成契约。
- 文档、代码与提交信息**不得引用 `temp/` 里的路径**（那条路径在别人机器上不存在）。需要长期存在的
  用例见 §7.1，需要长期存在的资料见 §6.5。
- 与 `Cargo.lock`、`_version.py`、`target/`、`__pycache__/` 这类工具链产物区分：后者由 `.gitignore`
  与工具自己管理，不手工挪进 `temp/`。

## 4. 命名与数据契约

### 4.1 总纲：snake_case 优先

只要目标语言允许小写蛇形，公开函数名**一律 snake_case**，不得用驼峰（lowerCamel / PascalCase）。

跨语言"命名一致"指**语义名一致**，不是字形一致：

| 语言 | 公开函数 | 说明 |
| --- | --- | --- |
| Python / Rust / C++ / Zig | `get_quarter_by_date` | 必须蛇形 |
| Go | `GetQuarterByDate` | 导出标识符须大写开头，仅字形不同，逐词对应 |

**禁止**反过来说"要与 Go 同名"而让 Python / Rust / C++ 保留驼峰。反例：在 Python 侧写
`getQuarterByDate`，再声称"Rust 那边就是这么叫的" —— 正确写法是 Python / Rust 都叫
`get_quarter_by_date`，Go 叫 `GetQuarterByDate`，谁都不能用自己的字形推翻语义名。

语义名以 Python（spec）为准：新语义先在 Python 定名，其余语言沿用；若某能力只在非 spec 语言存在，
先补 Python spec 再推广。跨语言对应关系登记在模块 `.md` 的功能清单。

### 4.2 代码内书写惯例

| 语言 | 类型 / 类 | 函数 / 方法 | 变量 / 字段 | 常量 / 枚举成员 |
| --- | --- | --- | --- | --- |
| Python | PascalCase | snake_case | snake_case | UPPER_SNAKE（`IntFlag` 成员） |
| Rust | PascalCase | snake_case | snake_case | 变体 PascalCase、`const` SCREAMING_SNAKE |
| Go | PascalCase | PascalCase（导出）/ camelCase（私有） | camelCase（严禁蛇形） | PascalCase |
| C++ | PascalCase | snake_case | snake_case | UPPER_SNAKE |
| Zig | PascalCase | snake_case | snake_case | UPPER_SNAKE |

未列语言遵循其社区规范；正式纳入前须先进入 §2.1 的版本表。

### 4.3 C++ 命名空间与头文件

- **命名空间以 `mpr` 为根**，仓库根下的子目录为第二级：`mpr/flag/flag.h` → `mpr::flag`。
- 存量 `mpr/argparser/` 仍是裸命名空间 `argparser`（未挂根），按模块逐个收敛，**不做一次性大范围
  改名**；新写的 C++ 代码不再沿用该形态。
- **头文件引用**：一律引号形式、以 `mpr/` 打头 —— `#include "mpr/argparser/spec.h"`。构建的
  include 根是仓库根，源码树与安装布局都命中这一形态；**禁止**逐级回溯的 `"../base/cron.h"` 与
  少了 `mpr/` 前缀的写法。同目录引用写文件名，第三方与标准库仍用尖括号
  （`#include <string>` / `#include <spdlog/spdlog.h>`）。
- **头文件守卫**：统一 `#pragma once`（本仓不写宏式守卫）。
- C++ 是**存量依赖**、非必实现语言（§2.2）：新增 C++ 实现按需，不改变行的落地状态。

### 4.4 Rust 模块树与可见性

- `panshi/mod.rs` ↔ `panshi/__init__.py`，`panshi/data/calendar.rs` ↔ `panshi/data/calendar.py`：
  同目录、同词干，只换后缀。
- **公开面最小化**：`pub` 只给 crate 外真正需要的项；模块间共享用 `pub(crate)`；其余私有。新增
  `pub` 条目等于新增契约，同批写进模块 `.md` 的功能清单。
- 公开路径即语义路径（`panshi::data::calendar::Calendar`），不得用 `pub use` 把符号
  搬到别的层级后当成新契约。

### 4.5 公开符号命名

- 类型名不受蛇形约束：类 / 枚举 / 结构体沿用 PascalCase，且**跨语言同名**（`Calendar`、
  `CalendarType`、`MarketCalendar`）。
- 枚举成员按语言惯例书写、按语义对应，并在模块 `.md` 的功能清单里给出对照（Python
  `CalendarType.TRADING` ↔ Rust `CalendarType::Trading`）。**不得以某一侧的字形推翻另一侧**。
- 函数名已含模块前缀时**不套同名命名空间**（`mmap_open` 直接位于 `mpr::base`，而非
  `mpr::base::mmap::mmap_open`）。
- 语义名以 Python（spec）为准：新语义先在 Python 定名，Rust 沿用；只有 Rust 侧存在的名字一律视为
  待补的 spec 缺口。

### 4.6 标量类型

- **Python 不做名义类型**：整数就是 `int`、浮点就是 `float`，不引入 `i8` / `u8` 一类的注解层，也不
  靠它们做越界校验。
- **Rust 显式宽度**：整型写 `i32` / `i64` / `u32` / `u64`，浮点写 `f64`；**禁止** `usize` / `isize`
  穿过契约边界（长度与下标可在循环内部使用，但不进类型字段与序列化）。
- **平台相关或非标量类型不进协议**：`size_t` / `char` / Zig 的平台宽度类型同样只在实现内部使用，
  跨语言边界收敛到定宽标量（字符统一 `u32`，平台宽度收敛到 `u64` / `i64`）。
- **不得自造别名**（`rust_i8` / `i8_t` 等）。
- 宽度与单位（秒 / 毫秒 / 微秒、交易日序号 / Unix 时间戳）属契约，写进模块 `.md`，不靠读实现猜。

### 4.7 数据契约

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

#### 5.1.1 三类注释的格式（唯一写法）

样板参考 [panshi/tool/vscode_sync/layers.py](panshi/tool/vscode_sync/layers.py) 的模块 docstring 与
[panshi/data/calendar.py](panshi/data/calendar.py) 的类 docstring。

**① 源代码（模块）** —— 每个 `.py` 必须有模块 docstring：

```python
"""<领域> —— <一句话，关键词用 **加粗**>

<做什么 / 不做什么（边界）/ 为什么这样，2-4 段>
<需要展开时用 `## 小节` 分段>
"""
```

- 首行固定 `<定位> —— <一句话>`，破折号前后各一空格，关键词加粗。
- 必须交代边界：这个模块**不**负责什么，比负责什么更重要。
- 规则口径（判据、单位、失败约定）写进模块 `.md`，模块 docstring 只留一句指向。

**② 类** —— 每个类必须有 docstring，构造参数逐条登记：

```python
class X:
    """<定位> —— <一句话，关键词用 **加粗**>

    <不变量、构造约束、失败口径>

    :param field_a: 说明
    :param field_b: 说明
    """
```

- **dataclass / 构造参数**：字段说明一律写成类 docstring 里的 `:param <字段名>:`。
  **禁止**在字段行尾写 `# 注释`，**禁止**在字段下方挂裸字符串（后者在枚举成员上会变成死语句）。
- **非构造属性**：用 `:ivar <名>:`。
- **枚举成员**：不是构造参数，无法写 `:param:`，一律行尾 `#: 说明`。
- 模块级常量：docstring 紧跟常量定义之后。

**③ 函数 / 方法** —— **必须写，无一例外**（含私有函数）：

```python
def f(a: T, b: U = 1) -> R:
    """**动词短语**: 一句话说明做什么

    <边界、副作用、为什么这么写；可省略>

    :param a: 说明（不重复类型，签名已有；标识符用反引号）
    :param b: 说明
    :return: 说明
    :raises ValueError: 触发条件
    """
```

- 段落顺序固定：首行 → 空行 → 说明 → 空行 → `:param` → `:return` → `:raises`。
- `:return:` 是单数，不是 `:returns:`；无返回值则整行省略。
- **类型不重复**：签名已经给出类型，`:` 后只写语义。
- 只有一句也要按 `**短语**: 一句话` 起头；`@property`、一行 getter 同样适用（此时可省略 `:return:`）。

**禁止的写法**（存量分批整改，新增代码不再出现）：

| 禁止 | 替代 |
| --- | --- |
| `Args:` / `Returns:` / `Raises:`（Google 风） | `:param:` / `:return:` / `:raises:` |
| `参数:` / `返回:` / `异常:`（中文标记） | 同上 |
| `:returns:` | `:return:` |
| 字段行尾 `# 说明`、字段下方裸字符串 | 类 docstring 的 `:param:` |
| 枚举成员后跟 `"""..."""` | 行尾 `#:` |
| docstring 里写"本轮 / 上一版 / 原来" | 写进提交信息 |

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
- **回扫既有实现**：base 统一某项能力后，把散落在调用方的私有实现收敛过来并确认已成死代码；
  收敛方向是**调用方改成 base 的口径**，不是把 base 改成迁就调用方。
- **边界**：base 只收与业务域无关的通用能力；地区口径、会计科目、报表格式这类业务语义留在本模块
  （`panshi/`、`labs/sta/`）。

### 5.3 调试开关

**行为决策归模块自己，不由调用方干预**。凡属模块内部策略的事（要不要补假、补哪一段、何时刷新），
公开 API 不暴露"做不做"的开关 —— 调用方一干预，同一份语义就有两个判据。

仅为调试 / 测试保留的开关**一律 `debug_` 前缀**：

- 命名 `debug_auto_refresh`，不是 `auto_refresh` / `no_refresh` / `offline`；配套环境变量同样带前缀。
- 默认值即生产行为（不传 = 交给模块自己判），调试值只能显式给出。
- docstring 与模块 `.md` 写明「调试 / 自检用，生产路径不传、不设」。
- 不得把它当功能开关写进业务调用方（含跨仓库调用方）。

### 5.4 重复触发与幂等

定时任务会被重复触发（进程重启补跑、调度窗口重叠、时钟回拨）。项目要求**模块自己幂等**：同一批
输入重复执行，结果与只执行一次相同。

- **落盘按业务主键覆盖，不追加**：先读全量、按主键覆盖、再整表回写。往文件尾部追加是典型反例 ——
  重复触发就多出一份重复行，且不会有任何报错。
- **聚合 / 计数不得"先读再改"**：用覆盖写或带唯一键的 upsert；`+= 1`、`append` 要么放进幂等事务，
  要么本身按事件唯一键去重。
- **marker / 判陈时间戳变化不算破坏幂等**：它是元数据，不是业务数据。
- **确实做不到幂等的路径必须登记**：在模块 `.md` 的 TODO 段写明"重复触发会怎样、为什么暂时接受"。
  幂等是模块自己的责任，不能靠调用方传 `dedupe=true` 之类的开关兜底（同 §5.3）。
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
- **跑用例同样只能包化**：`python -m panshi.data.calendar_test`、`python -m mpr.flag.flag_test`。
  **禁止** `pytest <目录>` 这类目录形态 —— 目录没有 `__init__.py` 时，pytest 按文件路径推导包名会
  把 `data/calendar` 推成顶层包，包内相对导入即越界；`--pyargs` 与 `--import-mode=importlib` 都
  绕不开。
- **可执行验证走 `-m`**：`python -m labs.misc.option`、`python -m panshi.data.holiday._api`（后者是
  实现模块，门脸 `__init__.py` 没有 `__main__`）。禁止用 `python panshi/data/xxx.py` 这类路径
  形态 —— 模块会被当成脚本，包内相对导入失效。
- 第三方与本仓同名时看清楚：PyPI 上的 `mopr` 是**外部已发布库**（本仓用的是它的 `io` / `config` /
  `base.Region`），与本仓的 `mpr` 不是一回事。

### 5.6 Rust 侧约定

- 日常三件事：`cargo fmt`、`cargo clippy -- -D warnings`、`cargo check`，提交前跑一遍。
- **错误用 `Result`**：可恢复失败返回 `Result<T, E>`，不 `panic`、不 `unwrap` 上生产路径；错误类型
  与 Python 侧的异常语义一一对应，对应关系写进模块 `.md`。
- **未实现的语义用 `unimplemented!("<缺什么>")` 显式抛出**，不返回零值 / 空集合（见 §5.8）。
- **依赖控制在必要范围**：当前运行时依赖为 `jiff` 与 tzdb 引导的 `ureq` / `serde_json` / `zip` / `sha2`
  （理由见 [panshi/data/zone.md](panshi/data/zone.md) 的依赖段），过程宏 crate 的 `syn` / `quote` 只在编译期。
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
  字符一字未变 —— 症状是 `git status` 报整个文件被改动、`git diff` 为空。按仓库口径重新检出
  （`git checkout -- <文件>`），不要手工另存。
- **命令行标准流固定 UTF-8**：`labs-*` 等 CLI 入口在 `main()` 起始处调用
  `mpr.base.console.utf8_stdio()`，把标准输入 / 输出 / 错误切到 UTF-8。标准流不接控制台时按 ANSI
  代码页编码（简体中文 cp936、中欧 cp1250），中文一旦经管道或文件重定向就成了上游按 UTF-8 解不开的
  字节；代码页还会被第三方 shim（如 pyenv-win 生成的 `chcp 1250`）改动。**不要**在入口里改控制台
  代码页（会动到与父进程共享的状态），也不要指望调用方先手工 `chcp`。
- 新增**源码 / 配置 / 文档**类型时，把 `text eol=lf` 同批写进 `.gitattributes`，否则该类型不受行尾归一化保护；
  资料类不要加。

**提交前自查**（PowerShell，一次看 BOM 与 CRLF，无输出即合规）：

```powershell
Get-ChildItem -Recurse -Include *.py,*.rs,*.go,*.cpp,*.h,*.zig,*.md -File | ForEach-Object {
    $b = [IO.File]::ReadAllBytes($_.FullName)
    # BOM 要全文找, 不能只看头三字节: 更隐蔽的是某次拼接把它混进了行中间
    $bom = 0; $i = 0
    while (($i = [Array]::IndexOf($b, [byte]0xEF, $i)) -ge 0) {
        if ($i + 2 -lt $b.Length -and $b[$i+1] -eq 0xBB -and $b[$i+2] -eq 0xBF) { $bom++ }
        $i++
    }
    $cr = 0; $j = 0
    while (($j = [Array]::IndexOf($b, [byte]0x0D, $j)) -ge 0) { $cr++; $j++ }
    if ($bom -gt 0 -or $cr -gt 0) { "$($_.FullName)  BOM=$bom  CR=$cr" }
}
```

两个已踩过的失效点：只查 `$b[0..2]`（文件头三字节）会漏掉**行中间**混入的 BOM；`$cr` 若未赋值，
`-or $cr -gt 0` 恒为假、CRLF 那半边形同虚设。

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

配套：**不能因为"暂时不实现"就把契约裁掉** —— 条目留在 TODO 里（可压后），契约本身是业务需求。

### 5.9 抽象接口留给子类实现的方法必须抛异常

凡以抽象基类（`ABC` + `@abstractmethod`）或协议（`Protocol`）表达、**需要子类 / 实现方落地**的方法，
方法体一律 `raise NotImplementedError(...)`，消息用中文写明「哪个能力没提供、须实现哪个方法」。
**禁止**用 `...`、`pass`、`return None`、`return []` / `set()` 之类的空值占位。

消息带上类型名，调用点一眼看到是谁没接：

```python
class Calendar(ABC):
    @abstractmethod
    def mask_of(self, utc_ts: float) -> CalendarType | None:
        raise NotImplementedError(f"{type(self).__name__} 未提供日历: 须实现 mask_of()")
```

反例（不许出现）：

```python
@abstractmethod
def mask_of(self, utc_ts: float) -> CalendarType | None:
    """某一天成立的类型。"""
```

**为什么**：`...` 的方法体在漏实现时返回 `None`，上层拿到的是"空"而不是"错" —— 空集合会被读成
「这天不在册 / 没有数据」，于是"没接"变成"少一天数据"，既没有异常也没有日志，接入方测不出来。
抛异常则在第一次调用就炸，且消息直接指着要补哪个方法。

**与 §5.8 的分工**：§5.8 管"某项能力整体没实现"（对外调用报不支持）；本节管"接口方法没被子类实现"
（漏接）。两条都不许用空值代替异常。

**合法的空与未实现必须分开**：某个参数 / 集合本来就允许为空时，空值表达"确实没有"；实现方压根没接
这个能力时抛异常。

**其它语言**：Rust trait 的必需方法与 C++ 纯虚函数由编译器强制，等价于本节；不要为了"先跑起来"给
它们补空默认实现。确需默认实现时，方法体写明尚未提供什么（Rust 用 `unimplemented!("…须实现 xxx()")`），
不许 `Default::default()` / 空容器糊过去。

**存量**：本仓已按本节全量收敛，`panshi/`、`mpr/`、`labs/` 下不再有 docstring-only 的抽象方法体。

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
- **文档必须是全的**：五门语言的列与行一律预留到位（功能表留列，路线图表与 §4 各表留行）。**未实现不等于不写** ——
  删行删列视同缺节；可行性、口径与 TODO 也要按语言交代清楚，不能只写已落地的那门。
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
- 跨语言差异、失败约定、平台差异等**语义判据**写进模块 `.md`，不要只留在代码注释里；本文件只放
  跨模块通用的约定，不放某个功能的具体语义。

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
  （例：`panshi/cache/cron_test.py` → `python -m panshi.cache.cron_test`）。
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

### 7.6 覆盖率

覆盖率是验证的一部分，不是可选统计。顺序固定：**Python spec 先到 100% 行 / 分支**，再对齐下一门
语言；每门语言的命令、门槛、当前结果与不可达原因写进模块 `.md` 的 §4.2。覆盖产物（`*.profraw`、
`*.profdata`、`coverage.xml`、`kcov/`、`build/cov-*`）落 `temp/` 或构建目录，不入库。

| 语言 | 工具 | 门槛 | 记录口径 |
| --- | --- | --- | --- |
| Python | `coverage` | 100% 行 / 分支 | `coverage report` |
| Rust | `cargo-llvm-cov` | 100% 行 / 函数 / 区域 | `llvm-cov report` |
| C++ | `llvm-cov` | 100% 行 / 区域 / 函数 / 分支 | `llvm-cov report` / `show` |
| C++（Windows 复核） | `OpenCppCoverage` | 100% 行 | Cobertura / HTML |
| Java（8–21） | `JaCoCo` | 100% 行 / 分支 | `jacoco.xml` / HTML |
| Go | `go test -cover` | 100% 语句 | `-coverprofile` + `go tool cover` |
| Zig | `kcov` | 100% 行（Linux / WSL） | `codecov.json` |

以下命令以 `mpr/yaml` 为例；换模块时替换包名、文件名与 crate 名。

#### Python

```bash
python -m coverage run --branch --source=mpr.yaml.yaml -m mpr.yaml.yaml_test
python -m coverage report
```

- 门槛是行与分支都 100%。不可达的防御点按覆盖工具约定排除：`# pragma: no cover` / `# pragma: no branch`，并在模块 `.md` §4.2 写明原因与命令。
- `--source` 指到被测模块，不把测试文件算进分母。

#### Rust

```bash
cargo llvm-cov --lib -p quant1x-mpr -- yaml
```

- 门槛是行 / 函数 / 区域都 100%；`-- yaml` 只跑模块名匹配的用例，整包用 `cargo llvm-cov --workspace`。
- 不加排除标注。确实不可达的区域优先删死分支；无法删除的必须在模块 `.md` §4.2 记录原因。

#### C++：llvm-cov

```bash
clang++ -std=c++20 -O0 -g -fprofile-instr-generate -fcoverage-mapping \
  -I. mpr/yaml/yaml.cpp mpr/yaml/yaml_test.cpp -o temp/mpr/yaml/yaml_test
LLVM_PROFILE_FILE=temp/mpr/yaml/yaml.profraw temp/mpr/yaml/yaml_test
llvm-profdata merge -sparse temp/mpr/yaml/yaml.profraw -o temp/mpr/yaml/yaml.profdata
llvm-cov report temp/mpr/yaml/yaml_test \
  -instr-profile=temp/mpr/yaml/yaml.profdata mpr/yaml/yaml.cpp
llvm-cov show temp/mpr/yaml/yaml_test \
  -instr-profile=temp/mpr/yaml/yaml.profdata mpr/yaml/yaml.cpp \
  --show-branches=count --show-line-counts-or-regions
```

- 用 `clang++` / `llvm-cov`（不是 MSVC），`-O0` 保证行号准确；门槛是行 / 区域 / 函数 / 分支都 100%，不加排除标注。
- `show --show-branches=count` 用来找 `?`、`&&` / `||` 单边路径；补最小失败输入，不靠猜。

#### C++：OpenCppCoverage（Windows 复核）

普通 Release 没有 PDB，先构建一份带调试信息的测试（先按 [README](README.md) 的 conan 步骤生成
`build/release-dynamic/generators/conan_toolchain.cmake`；已有 release-dynamic 构建目录时可直接复用）：

```bat
cmake -S . -B build/cov-dynamic -G "Visual Studio 17 2022" -A x64 -T v143 ^
  -DCMAKE_TOOLCHAIN_FILE=build/release-dynamic/generators/conan_toolchain.cmake ^
  -DCMAKE_CONFIGURATION_TYPES=Release ^
  -DCMAKE_CXX_FLAGS_RELEASE="/Od /Zi" -DCMAKE_EXE_LINKER_FLAGS_RELEASE="/DEBUG"
cmake --build build/cov-dynamic --target mpr_yaml_test --config Release
OpenCppCoverage.exe --sources "%CD%\mpr\yaml" ^
  --excluded_sources "%CD%\mpr\yaml\yaml_test.cpp" ^
  --excluded_line_regex "^[[:space:]]*[}].*$" ^
  --export_type=cobertura:temp\occ.xml -- build\cov-dynamic\Release\mpr_yaml_test.exe
```

- OpenCppCoverage 只给行覆盖；分支仍以 llvm-cov 为准，不能拿它的行数冒充分支覆盖。
- `OpenCppCoverage.exe` 不在 PATH 时写完整路径。
- MSVC 会把 `}` / `} else {` / `catch` 单独映射成序列点；这些不是可执行语句，用 `--excluded_line_regex` 排除。未排除时 yaml.cpp 是 1143 / 1150（99.39%），排除后 973 / 973（100%）。
- `%CD%` 是 cmd 写法；PowerShell 用 `$PWD`，或直接写绝对路径。

#### Java（JDK 8–21）

JDK 8 / 11 / 17 / 21 统一用 **JaCoCo**。按目标 class 文件版本选最低版本：Java 8 → 0.7.0+，
Java 11 → 0.8.3+，Java 17 → 0.8.8+，Java 21 → **0.8.11+**。当前用 0.8.16；JaCoCo 自身运行在
Java 8+，所以同一份 0.8.16 可以覆盖 JDK 8–21 的测试。

Java 示例用 `com.example` / `demo` 占位，坐标按目标项目替换。

Maven（`pom.xml`）：

```xml
<plugin>
  <groupId>org.jacoco</groupId>
  <artifactId>jacoco-maven-plugin</artifactId>
  <version>0.8.16</version>
  <executions>
    <execution>
      <id>prepare-agent</id>
      <goals><goal>prepare-agent</goal></goals>
    </execution>
    <execution>
      <id>report</id>
      <phase>test</phase>
      <goals><goal>report</goal></goals>
    </execution>
    <execution>
      <id>check</id>
      <goals><goal>check</goal></goals>
      <configuration>
        <rules>
          <rule>
            <element>BUNDLE</element>
            <limits>
              <limit><counter>LINE</counter><value>COVEREDRATIO</value><minimum>1.0</minimum></limit>
              <limit><counter>BRANCH</counter><value>COVEREDRATIO</value><minimum>1.0</minimum></limit>
            </limits>
          </rule>
        </rules>
      </configuration>
    </execution>
  </executions>
</plugin>
```

```bash
mvn test
# 报告：target/site/jacoco/index.html、target/site/jacoco/jacoco.xml
```

`check` 默认绑定到 `verify`，要跑门禁用 `mvn verify`；只跑 `mvn test` 只出报告。

Gradle（`build.gradle`）：

```groovy
plugins { id 'java'; id 'jacoco' }

jacoco { toolVersion = "0.8.16" }

tasks.test {
    useJUnitPlatform()
    finalizedBy tasks.jacocoTestReport
}

tasks.jacocoTestReport {
    reports {
        xml.required = true
        html.required = true
    }
}

tasks.jacocoTestCoverageVerification {
    violationRules {
        rule {
            element = 'BUNDLE'
            limit { counter = 'LINE'; minimum = 1.0 }
            limit { counter = 'BRANCH'; minimum = 1.0 }
        }
    }
}
check.dependsOn tasks.jacocoTestCoverageVerification
```

```bash
./gradlew test jacocoTestReport
# 报告：build/reports/jacoco/test/html/index.html、build/reports/jacoco/test/jacocoTestReport.xml
```

Ant（`jacocoant.jar`）：

```xml
<jacoco:coverage destfile="jacoco.exec">
  <junit fork="true" forkmode="once">
    <test name="com.example.AllTests"/>
  </junit>
</jacoco:coverage>
<jacoco:report>
  <executiondata><file file="jacoco.exec"/></executiondata>
  <structure name="demo">
    <classfiles><fileset dir="build/classes"/></classfiles>
    <sourcefiles encoding="UTF-8"><fileset dir="src"/></sourcefiles>
  </structure>
  <html destdir="report"/>
  <xml destfile="report/jacoco.xml"/>
</jacoco:report>
```

JDK 8–21 注意事项：

- 用 `maven.compiler.release` / Gradle `options.release` 固定目标版本（8 / 11 / 17 / 21）；JaCoCo 版本按**目标 class 文件**选，不按运行 JDK 选。
- Maven 的 surefire/failsafe 不能设 `forkCount=0` 或 `forkMode=never`，否则 agent 不挂载、覆盖率全 0；Ant 的 `coverage` 内层任务必须 `fork="true"`。
- 多模块项目用 `report-aggregate`（Maven）或自定义 `JacocoReport`（Gradle）合并，不要只看单模块数字。
- 看到 `Unsupported class file major version 65` 就是 JaCoCo 太老（Java 21 = 65），不是 JDK 装错。
- JDK 17+ 强封装由 JaCoCo 0.8.8+ 处理；只有覆盖 JDK 内部类时才需要额外 `--add-opens`。
- 报告口径是行 / 分支；`jacoco.xml` 给 SonarQube / CI，HTML 给本地看。IDE 侧 IntelliJ 默认 JaCoCo（JDK 21 需 ≥0.8.11），Eclipse 用 EclEmma 3.1.8+。
- 不推荐 Cobertura（JDK 11+ 基本不可用）与 OpenClover（5.0 只在 JDK 21 上运行、插桩仍限 Java 17 语法；5.1 才支持 Java 18+ 语法）。

#### Go

```bash
go test -cover ./mpr/yaml/
go test -coverprofile=temp/cover.out ./mpr/yaml/
go tool cover -func=temp/cover.out
```

- 门槛是语句 100%；`-coverprofile` 的产物放 `temp/`，不入库。需要 HTML 时用 `go tool cover -html=temp/cover.out -o temp/cover.html`。

#### Zig

Zig 没有官方 `zig test --coverage`（上游 #352 未实现），`-ffuzz` 的 sancov 插桩在 PE/COFF 上也编不过。用 kcov 走 DWARF，在 Linux / WSL 里测 Linux 目标：

```bash
zig test mpr/yaml/yaml_test.zig -O Debug -fllvm \
  -femit-bin=temp/mpr/yaml/yaml_test_linux --test-no-exec
kcov --include-pattern=mpr/yaml/yaml.zig temp/mpr/yaml/kcov temp/mpr/yaml/yaml_test_linux
```

- `-fllvm` 必须保留：Zig 0.15 起 x86_64 Debug 默认走自研后端，kcov 会静默得到 0/0。
- 只记行覆盖；`codecov.json` 的 `taken/total` 是行内基本块（含 `try` 的错误返回与分配失败），不是分支覆盖。Windows 原生没有 kcov，覆盖率在 WSL / Linux 容器里跑。
- `zig-cov` 也是 Linux / macOS 方案，PE/COFF 尚未支持；不要把它当成 Windows 原生工具。

## 8. 变更流程

行为变更一律按 **Spec → 实现 → 验证** 顺序推进，任何一步都不得跳过验证。

### 8.1 先建单，再动手

**每项功能或任务先在 Codeberg（`quant1x/foundations`）建一张 Issue**，把背景、需求、不在本次范围与
验收写进正文（模板见 [.gitea/ISSUE_TEMPLATE/proposal.md](.gitea/ISSUE_TEMPLATE/proposal.md)）；完成后
把工单号写进提交信息正文（§10.1）。建单用本仓工具，不必开网页：

```bash
# 正文先进本地台账 docs/issues/draft-<slug>.md（长期记录，见 docs/issues/README.md），再交给命令读
labs-git-issue create --title "特性[panshi/data]:统一日历语义契约" \
    --body-file docs/issues/draft-calendar-contract.md --label type/feature
# 拿到建单返回值后把草稿改名为 docs/issues/<编号>-<简要标题>.md，首行与属性表按返回值补齐

labs-git-issue list --state open
labs-git-issue show --index <工单号>
labs-git-issue edit --index <工单号> --body-file docs/issues/<编号>-<简要标题>.md
labs-git-issue comment --index <工单号> --body "已随 <sha> 落地"
labs-git-issue edit --index <工单号> --state closed --label status/done
```

- `--host` / `--repo` 缺省都取 `origin` 远端地址，本仓不必显式写；它们是**全局参数**，写在子命令之前。
- **标题模板** `<type>[<scope>]:<一句话>`：`type` 取 `特性` / `缺陷` / `任务` / `文档`（与本体
  `type/feature|bug|task|docs` 对应），`scope` 取仓库目录（`panshi` / `labs/sta` / `tools` / `docs` /
  `ci`），一句话说清**要什么**，不写"优化一下"、不用版本号代替。
- **正文四段**：背景 / 需求 / 不在本次范围 / 验收 —— 缺一段就等于没定义做完。**属性不进正文**：标签、
  指派、截止、里程碑用命令参数表达。
- **工单号**：**建单接口返回的那个 id 就是工单号**，原样写进提交信息正文。托管方给的是整数还是字母
  数字串不由我们约定，也不要在脚本或文档模板里假设它的位数与格式 —— 对使用者它只是一个字符串。
- **令牌与仓库**走环境变量或仓库根 `.env`（已在 `.gitignore`）：`CODEBERG_TOKEN=...`。**不进命令行
  参数**（会进 shell 历史）。
- **收尾即关单**：任务完成、验证通过并经确认后，同一轮内就补落地说明并关单 —— `comment` 写
  `已随 <sha> 落地：<验证结论>`，再 `edit --state closed --label status/done`。**已完成的工单不许留
  在 open**，`list --state open` 里只该剩没开工的提案。
- **无单不开工**：不建单直接改代码，事后就只剩提交信息里的一句解释 —— 为什么做、做到哪一步都无从
  追溯。
- **工单文件进 `docs/issues/`**：`docs/issues/<编号>-<简要标题>.md` 是每张单的**本地台账** —— 编号原样做
  前缀、不补零（编号由建单接口返回，本地不预分配、不猜、不递推）；简要标题取标题里冒号后的主体，保留
  汉字与字母数字，其余字符换成连字符。本地是源，托管方上的 issue 是它的镜像。
- **五步，多轮调整重复 3→4→5**：（1）建本地台账：正文四段起草成 `docs/issues/draft-<slug>.md`；
  （2）建单：`create --title … --body-file`，拿返回值把草稿改名为 `<编号>-<简要标题>.md`，属性表按
  返回值补齐；（3）实现；（4）补台账：正文直接改文件、新评论追加到 `## 评论` 之下，与代码同一个提交；
  （5）同步平台：
  正文 `edit --body-file`、评论 `comment --body`。
- **台账与代码同批提交**：评论、状态行与落地记录只能作为对应代码提交的一部分 —— 先写台账、再提交
  代码，提交即认可台账内容；禁止「代码一个提交、之后单独补评论 / 台账」的独立提交。平台侧
  `comment` / `edit` / 关单不产生提交，不受此限。
- **不从平台导入**：台账在仓库里写，`export` 不是常规步骤（它整份覆盖台账），只在补回从未手改的历史单
  时用。索引区在 [docs/issues/README.md](docs/issues/README.md)。

### 8.2 提案（RFC）：变更受理与裁决

**需要先立提案**（在 issue 里写清背景、候选方案、影响面，长篇论证落 `docs/` 下的独立文档，新建子目录
须同批补 `README.md` 索引）：

- 新增或变更跨语言契约（类型、字段、返回值、失败约定）；
- 破坏性变更（改公开 API、改落盘格式、改默认行为）；
- 引入外部依赖或新增第三门语言；
- 替换某个语义的权威实现。

**不需要提案**：单侧重构、缺陷修复、用例补全、纯文档与注释修正 —— 直接提交。

轻量约定：编号复用 Issue 号；公示无实质异议方可定案，但**无异议不等于采纳**；采纳后回写 spec 与模块
`.md`，原 Issue 转实现跟踪。**定案结论必须回写仓库文档**：协作者与 AI 读的是仓库，不读 issue 评论。

### 8.3 Spec → 实现 → 验证

1. **Spec 先行**：先在 Python 侧把语义写成确定结果（代码 + 用例），边界口径写进模块 `.md`。
2. **实现跟进**：Rust 按 spec 逐项落地，不自行发明分支。
3. **对拍验证**：用同一批边界样本跑两侧，逐值比对（§7.3）。
4. **文档同批**：模块 `.md` 的功能清单、状态、TODO 与本轮改动一致。
5. **一次提交**：两侧实现 + 用例 + 文档同一提交；只落一侧时状态如实标注。

## 9. 版本与发布

- 版本唯一由 git tag（`vMAJOR.MINOR.PATCH`）决定：Python 侧由 setuptools_scm 从 tag 生成各自的
  `_version.py`（**不入库**），Rust 侧由 autochangelog 写入根 `Cargo.toml` 的
  `[workspace.package] version`。
- **Rust 版本唯一源**是 `[workspace.package] version`：各成员一律 `version.workspace = true`，
  不得写成固定值；仓内 crate 之间的依赖约束用无上限宽松段（如
  `panshi-macros = { version = ">=0.1", path = "crates/macros" }`），不随版本号维护。
- **第三方依赖写到 patch 级**：`[workspace.dependencies]` 里的 crate 写全 `major.minor.patch`
  （如 `1.0.3`），不写 `1` / `1.0`。`Cargo.lock` 不入库，靠这个下限保证新解析至少取到已知可用的
  patch，也避免锁文件里出现被撤回的版本。
- **Rust 发布顺序**：先 `cargo publish -p panshi-macros`，再 `cargo publish -p panshi` —— 后者
  打包时会把 path 依赖换成 registry 依赖去解析，宏 crate 未上架时 `cargo package` 就会失败。
  `mpr`（`quant1x-mpr`）是 `publish = false` 的源码级基础库，不单独发布；`labs` 同样
  `publish = false`，不参与发布。
- **Python 发布**：只发布 `panshi` 一个发行包（`labs-tool-publish --root .`），`mpr` 随其
  wheel / sdist 一并分发。
- **发行物只带纯 Python**：sdist / wheel 不声明 `ext_modules`，Wheel 标签是 `py3-none-any`；
  C 扩展只在源码树里用 `labs/ext/slab` 本地构建，用于基准与开发，不进发行物。发布步骤与
  验收方式见 [mpr/base/slab.md](mpr/base/slab.md) §4.7。
- **普通提交不得触碰版本号**，不得手动打 tag，不得在提交信息里写版本号或发布信息（细则见 §10.1）。
- **CHANGELOG.md 由 autochangelog 生成，禁止手工编辑**；需手动维护版本号的技术栈配置文件（如
  `Cargo.toml`）同样交给发布工具，不手动干预。
- 发布走 `labs-tool-publish`（`panshi/tool/publish`，[说明](panshi/tool/publish/README.md)）：
  认项目名 → 按需装 `build` / `twine` → 构建 sdist + wheel → 版本查重 → `twine upload`。
  在仓库任意目录都能跑（向上找 `pyproject.toml`），`--root <dir>` 可指定别的项目；脚本形态的
  `scripts/publish.ps1` / `publish.sh` 保留给不装 panshi 的环境，逻辑与此一致。

## 10. git 提交规范

### 10.1 提交信息规范

- **提交标题与正文必须使用中文**，准确说明本次变更内容；必要时可保留英文术语（如 `fmt`、`IntFlag`、`setuptools_scm`）作为对象标识。
- **主题统一模板**：`<type>[<language>]:<summary>`。`<type>[<language>]` 是**给机器读的类型判别前缀**，
  紧跟其后的**那一个冒号属于前缀的一部分**（与 conventional commits 同口径），故一律用**半角 `:`**；
  冒号之后的 `<summary>` 是中文正文，其内的标点按中文书写习惯来写，**不受本条约束** ——
  这条规则只管前缀后面这一个冒号。
  - `<type>` 取值：`feat`（新特性）、`fix`（修复）、`refactor`（重构）、`perf`（性能）、`docs`（文档）、`test`（测试）、`chore`（例行维护）、`build`（构建与打包）。
  - `<language>` 取值：`python`、`rust`、`go`、`cpp`、`zig`、`multi`。foundations 是单仓多语言库（monolibrary），同一语义可能有多种语言实现，必须如实标注；本仓库以 `python` 为 spec、`rust` 为生产主线，`go` / `cpp` / `zig` 为按需对等实现。跨语言组合用半角逗号 `,` 分隔并按语义顺序书写（如 `python,rust`）；变更仅涉及构建/工具/文档等不含代码语言的杂项时，标注其影响的实现语言，或使用 `multi`。
  - **主题禁止仅写空泛描述**（如 `update` / `optimize` / `fix` 这类无对象的词），必须指明对象与语言，例如：
    - `fix[python]:修正 last_trade_date 在盘前返回当日的问题`
    - `feat[python]:为 CalendarType 增加 SETTLEMENT 结算日位`
    - `docs[multi]:补充 AGENTS.md 智能体作业规范`
- **正文**在标题后空一行，以 `- ` 分条列出要点，**首条写工单号**（建单返回的 id，原样照抄，形如
  `- 工单：<工单号>`）；**跨语言同步改动**（如 `python,rust`）正文必须补充：
  1. 变更概述；
  2. 涉及语言与文件范围；
  3. 语义一致性说明；
  4. 验证方式/测试命令。

  ```
  refactor[python]:合并日历的类型与属性为单一 CalendarType 位掩码枚举

  - 工单：<工单号>
  - 单一 CalendarType 同时表达自然日/工作日/交易日与结算/报告/财务日
  - 验证：python -m panshi.cache.cron_test 通过
  ```

- **提交信息不得包含版本号、Git Tag、发布相关信息，或 Copilot / 其他协作代理的名称、署名、`Co-authored-by` trailer**；tag 与版本号管理由专门工具负责（如 [autochangelog](https://gitee.com/quant1x/autochangelog)），不得手动干预。发布工具自动生成的 `release version <版本号>` 提交是打 tag 的副产品，不受本条约束；手工提交不得模仿这种形态。
- **提交相关优先级（补充）**：若外层工具/平台存在“自动追加提交尾注”的默认行为（例如自动添加 `Co-authored-by`、Copilot/AI 署名等），一律以本仓库规则为准：**必须禁用自动追加或在提交前移除**。若已提交，必须立即 `git commit --amend` 清理后再继续后续操作（如 push）。
- 提交前必须逐项核对清单（Checklist）：
  - [ ] 主题是否符合 `type[language]:summary` 模板？
  - [ ] `type` 是否真实反映本次变更类型？
  - [ ] `language` 是否准确标注本次涉及的开发语言，未标注或误标注视为不合规？
  - [ ] 标题是否避免空泛描述、明确对象和影响？
  - [ ] 正文首条是否写了工单号，其余要点是否齐全（跨语言时含变更概述、文件范围、语义一致性、验证方式）？
  - [ ] 是否未包含版本号 / Git Tag / 发布相关字符串，也未混入 Copilot / 协作代理名称、`Co-authored-by` 或其他尾注（含外层工具自动注入）？
  - [ ] `-F` 传递的临时文件是否已回读核对：首行为本次主题、无上一次提交的内容残留（见 §10.2 流程第 2 步）？

  任一项未满足，必须在提交前修正，不能直接提交。

### 10.2 Windows 下提交信息的传递约定

**规则：涉及中文的提交信息一律写文件、用 `git commit -F` 传，不碰 `-m` 与命令行内联引号。**

PowerShell 双引号串内只认 `` `" ``（反引号）或 `""` 转义；写成 bash 习惯的 `\"` 时引号就地闭合，消息里的
`>` `|` `&` `<` `;` `$` 掉出字符串后被当成重定向、管道或变量前缀，报错形如 `` error: unknown switch `>' ``。
不要在命令行里跟解析规则搏斗 —— 机理、事故复盘与收场流程见
[docs/git/commit-message.md](docs/git/commit-message.md)。

流程：

1. 用写文件工具把提交信息写入 UTF-8 临时文件，放 `.git/` 内（不污染工作树），**文件名带本次主题**，如 `.git/msg-calendar.tmp`。
2. **提交前回读核对**（不可跳过）：首行是本次主题、字节数与写入内容相符、无上一次残留。

  ```
  Get-Content .git/msg-calendar.tmp -Encoding utf8 -TotalCount 3
  (Get-Item .git/msg-calendar.tmp).Length
  ```

3. 暂存后提交：`git add "<文件>"`，再 `git commit -F .git/msg-calendar.tmp`。
4. 提交成功后删除临时文件：`Remove-Item .git/msg-calendar.tmp`。

三条判据：

- **不复用文件名**：固定文件名即便每次删了重建，也可能混入上一次的内容。
- **覆写已有源码先删再写**：不删就写时回读全文（或 `git diff`）；看到重复标识符、拼在一起的标识符、缺引号缺括号，**删掉重敲**，不要在脏文件上局部修补 —— 修补会漏掉没被语法错误暴露的残留。
- **失败只补提交**：解析阶段失败时 git 一个字都没收到，但 `;` / `&&` 的前序命令可能已执行；重写临时文件后只重跑 `git commit -F`，不必重新 `git add` 或 `git reset`，先用 `git diff --cached --stat` 确认暂存内容。

编码与行尾口径见 §5.7。

### 10.3 禁止事项

- 除非用户明确要求，不得执行 `git commit`、`git push`、`git rebase` 等写操作。
- 不做破坏性 git 操作（`push --force`、`reset --hard` 等）。
- tag 与版本号管理由 autochangelog 负责（§9），不得手动干预。

## 11. 工作准则

### 11.1 编码前思考

- 先写明假设；不确定就问，不猜。
- 有歧义时列出几种解释，不默默选定一种。
- 任务有明显更简单的做法，直接说出来。
- 发现代码矛盾或逻辑不一致，先暂停并请求澄清。

### 11.2 简洁优先

- 用最少的代码解决问题，不做冗余实现。
- 一次性需求不建抽象层、不搭复杂架构。
- 不预置扩展点与配置项去应付"以后可能用到"。
- 能显著精简的代码就直接重写，不层层叠加。
- 判据：以资深工程师的视角读一遍，过于复杂就立即简化。

### 11.3 精准修改

- 只改与当前任务直接相关的代码。
- 不顺手优化相邻代码、注释与排版。
- 不重构本来能正常运行的模块。
- 严格沿用项目现有风格与编码习惯。
- 本次改动留下的无效导入与废弃变量可以直接删。
- 既有的死代码与冗余只做文字提醒，不擅自删除。

### 11.4 目标驱动执行

- 动手前先定清楚、可验收的成功标准。
- 修 Bug：先写用例复现，再改到用例通过。
- 新增校验：针对异常输入写用例，保证全部通过。
- 重构：完成后原有测试全部照常通过。
- 多步骤任务先给一段简短执行计划，每一步标明验证方式。
