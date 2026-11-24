# vercmp：多版本体系的解析、规范化与排序

## 1. 路线图

**当前位置与下一步**：Python spec 已落地七种版本体系（SemVer / PEP 440 / Go 工具链 / Debian / RPM / Maven / 纯数字多段），并配套解析、比较、排序入口与表驱动用例；下一步是 Rust 对等实现，语义以本模块为准。

| 阶段 | 语言（角色） | 载体 / 文件 | 状态 | 说明 |
| --- | --- | --- | --- | --- |
| spec 定语义 | Python（spec） | `mpr/base/vercmp.py` | 已落地 | 确定语法、规范化、比较键与失败口径 |
| 生产实现 | Rust（生产） | — | 未落地 | 见 §5 TODO |
| 扩展 | C++（存量依赖） | — | 未落地 | 见 §5 TODO |
| 扩展 | Go（工具链 / 对等） | — | 未落地 | 见 §5 TODO |
| 扩展 | Zig（技术储备） | — | 未落地 | 见 §5 TODO |

## 2. 功能清单

**统一口径**：输入是字符串，只忽略首尾空白；体系必须显式指定（`1.2.3` 同时属于多个体系，不做自动识别）。同一体系内比较；跨体系 `==` 为假、`<` 抛 `TypeError`。非法输入抛 `VersionError`（`ValueError` 子类）。相等与哈希由规范化后的比较键决定，`str()` 返回规范形式且可再次解析。

| 功能 | python（spec） | rust | c++ | go | zig | 状态 |
| --- | --- | --- | --- | --- | --- | --- |
| 解析版本 | `Version.parse` / `parse_version` | — | — | — | — | 部分落地（缺 rust） |
| 比较版本 | `Version.compare` / `compare_versions` | — | — | — | — | 部分落地（缺 rust） |
| 排序版本 | `sort_versions` | — | — | — | — | 部分落地（缺 rust） |
| SemVer 2.0.0 | `_parse_semver` | — | — | — | — | 部分落地（缺 rust） |
| PEP 440 | `_parse_pep440` | — | — | — | — | 部分落地（缺 rust） |
| Go 工具链 | `_parse_go` | — | — | — | — | 部分落地（缺 rust） |
| Debian / dpkg | `_parse_debian` | — | — | — | — | 部分落地（缺 rust） |
| RPM | `_parse_rpm` | — | — | — | — | 部分落地（缺 rust） |
| Maven ComparableVersion | `_parse_maven` | — | — | — | — | 部分落地（缺 rust） |
| 纯数字多段 | `_parse_numeric` | — | — | — | — | 部分落地（缺 rust） |

### 2.1 两层 API 对照

两层是同一套实现的两个入口：对象层持有解析结果，函数层做一次性调用。

| 层 | 定位 | python（spec） | rust | c++ | go | zig |
| --- | --- | --- | --- | --- | --- | --- |
| 对象层 | 需要复用解析结果、比较或放入集合 | `Version` | — | — | — | — |
| 函数层 | 一次性解析 / 比较 / 排序 | `parse_version` / `compare_versions` / `sort_versions` | — | — | — | — |

## 3. 依赖

**出向依赖（本模块依赖的东西）**：

本模块无三方运行时依赖，只用标准库 `re`、`enum`、`functools`、`collections.abc`、`typing`。

**入向依赖（谁依赖本模块）**：

| 调用方 | 用途 | 备注 |
| --- | --- | --- |
| — | — | 新模块暂无仓内调用方；`panshi/tool/license/audit` 的旧比较器本轮不切换 |

## 4. 测试

### 4.1 单元测试

| 语言 | 测试文件 | 用例数 | 运行命令 |
| --- | --- | --- | --- |
| Python（spec） | `mpr/base/vercmp_test.py` | 55 | `python -m mpr.base.vercmp_test` |
| Rust | — | — | 未落地 |
| C++ | — | — | 未落地 |
| Go | — | — | 未落地 |
| Zig | — | — | 未落地 |

### 4.2 覆盖率

| 语言 | 工具 | 门槛 | 运行命令 |
| --- | --- | --- | --- |
| Python | `coverage` | 未设门槛 | `python -m coverage run --source=mpr.base.vercmp -m mpr.base.vercmp_test` |
| Rust | — | — | 未落地 |
| C++ | — | — | 未落地 |
| Go | — | — | 未落地 |
| Zig | — | — | 未落地 |

### 4.3 重复度

本模块不涉及（本仓未引入重复度门禁）。

### 4.4 静态检查

| 语言 | 工具 | 运行命令 | 备注 |
| --- | --- | --- | --- |
| Python | `ruff` ＋ `pyright` | `python -m ruff check mpr/base/vercmp*.py` ＋ `python -m pyright mpr/base/vercmp*.py` | 规则集见根 `pyproject.toml` |
| Rust | — | — | 未落地 |
| C++ | — | — | 未落地 |
| Go | — | — | 未落地 |
| Zig | — | — | 未落地 |

### 4.5 基准测试

本模块不涉及（无性能契约，Python 不设性能基线）。

### 4.6 契约 / 一致性测试

本模块不涉及（尚无跨语言实现）。各体系的排序阶梯已用表驱动用例锁定；Rust 落地后再按同一批样本建立跨语言对拍。

## 5. TODO

| 待办项 | 缺什么 | 卡在哪 | 关联章节 | 关联 issue | 优先级 |
| --- | --- | --- | --- | --- | --- |
| Rust 对等实现 | 七种体系的解析、比较与排序 | 无技术阻塞，待排期 | §1 / §2 / §4 | #122 | 高 |
| Maven 子列表边界 | 空段与深层嵌套尚未逐条对齐上游向量 | 无技术阻塞，需补上游用例 | §2 | #122 | 中 |
| C++ / Go / Zig 对等实现 | 全部功能 | 可选语言，未排期 | §1 | #122 | 低 |
