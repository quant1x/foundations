# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""THIRD-PARTY-NOTICES.md 机器区段刷新器.

仓库根 THIRD-PARTY-NOTICES.md 是人工维护的合规文档: 头部说明、C++/Go 表格的
「版权 / 主页」列、表外注记、归档目录与更新流程段均含人工信息, 一律原样保留。
工具只刷新带围栏注释 (``<!--..._START-->`` ~ ``<!--..._END-->``) 的机器区段:

  - ``CPP_COMPONENTS`` / ``GO_COMPONENTS`` / ``PYTHON_COMPONENTS`` /
    ``JAVA_COMPONENTS`` / ``RUST_DIRECT``: 组件表格 (表头原样保留, 数据行按
    本次扫描重建);
  - ``RUST_CLOSURE``: Rust 完整依赖闭包按许可证分组、每组件含 purl 与
    Cargo.lock sha256 的表格 (全量重建, 可对接 SBOM/Dependency-Track)。

刷新时的「人工列继承」规则 (保证不改动既有合规内容):
  - 表格「版权 / 主页」单元格: 按组件名从旧文件继承 (与版本无关, 升级/换版本
    自动延续); 本次扫描新增且旧文件没有的组件, 该格留空并产生待办, 绝不编造;
  - 闭包分组的「履行注文」(如「按 MIT 履行」, 或含 copyleft 选项时的
    「选择 X：不触发 copyleft 条件」): 按许可证表达式原文从旧文件继承;
    新出现的许可证表达式组待办提示人工补注文。

依赖已移除的组件行/组由本模块删除, 新增组件自动入表 — 均属机器可确定更新。

调用: ``refresh(root, report)`` 返回是否发生了刷新; 人工无法自动确定的事项
登记到 ``report.issues`` (由 cli 汇入根 THIRD-PARTY-TODO.md)。
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Tuple

from .report import Component, DEV, DIRECT, Report

# 机器区段定义: (START 注释行, END 注释行, 区段类型, 渲染用语言/表类型)
# 区段类型 table: 组件表格; closure: Rust 依赖闭包分组表格 (含 purl/sha256)
_SECTIONS = [
    ("<!--CPP_COMPONENTS_START-->", "<!--CPP_COMPONENTS_END-->", "table", "cpp"),
    ("<!--RUST_DIRECT_START-->", "<!--RUST_DIRECT_END-->", "table", "rust-direct"),
    ("<!--GO_COMPONENTS_START-->", "<!--GO_COMPONENTS_END-->", "table", "go"),
    ("<!--PYTHON_COMPONENTS_START-->", "<!--PYTHON_COMPONENTS_END-->", "table", "python"),
    ("<!--JAVA_COMPONENTS_START-->", "<!--JAVA_COMPONENTS_END-->", "table", "java"),
    ("<!--RUST_CLOSURE_START-->", "<!--RUST_CLOSURE_END-->", "closure", "rust"),
]

# 闭包区段使用的语言键 (依赖 closure 全量) 与直接依赖表语言键
_CLOSURE_LANG = "rust"
_DIRECT_TABLE_LANG = {"rust-direct": "rust", "cpp": "cpp", "go": "go",
                      "python": "python", "java": "java"}

# 组件名单元格的 dev 注 (按表格语言; 缺省沿用 rust 惯例)
_DEV_NOTES = {
    "rust-direct": "（dev 依赖，仅测试）",
    "java": "（dev 依赖：仅测试/基准使用，不随 jar 分发）",
}
_DEV_NOTE_DEFAULT = "（dev 依赖，仅测试）"

# 声明文件固定落在仓库根; 缺失时按 _TEMPLATE 生成骨架, 围栏与 _SECTIONS 一一对应
NOTICES_FILENAME = "THIRD-PARTY-NOTICES.md"

# 骨架生成后要提示人工补的待办 (cli 与 refresh 共用同一句, 由 Report 去重)
TEMPLATE_TODO = (
    "仓库根不存在第三方声明文件：已按模板生成骨架，请补充头部说明与各组件表"
    "「版权 / 主页」列后重跑"
)

_TEMPLATE = """# 第三方组件声明（Third-Party Notices）

本文件列出来自第三方的组件及其许可证，按各许可证要求随本项目归档声明。
panshi 本体版权与许可见根 `LICENSE`（Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>，MIT）。panshi 本体以 MIT 许可授权：在软件副本或实质部分中须保留版权声明与许可声明，完整条款见仓库根 `LICENSE`。
许可证全文归档位于 `third_party/licenses/` 目录（按语言拆分：`third_party/licenses/python/`、`third_party/licenses/rust/`）。

## 文档结构与维护边界

本文件为「人工合规正文 + 机器生成区段」的混合文档：**带围栏注释（`<!--…_START-->` ~ `<!--…_END-->`）的区段由 `panshi.tool.license_audit` 按锁文件 / 工具链元数据自动全量重建**；围栏之外的内容一律人工维护。改文前先分清两类，避免人工手写被工具重跑覆盖。

### 机器生成区段（勿手抄 / 勿手改，重跑即全量重建）

每次运行对应子命令时，下列区段的数据行全部按本次扫描重建（组件行随依赖增删自动进出，版本 / 许可证 / dev 注 / purl / sha256 均为机器确定，以工具输出为准）：

| 围栏区段 | 内容 | 刷新命令（仓库根执行） |
|---|---|---|
| `<!--PYTHON_COMPONENTS_START-->` ~ `_END` | Python 组件表 | `labs-license-audit python` |
| `<!--CPP_COMPONENTS_START-->` ~ `_END` | C++（Conan）组件表 | `labs-license-audit cpp` |
| `<!--RUST_DIRECT_START-->` ~ `_END` | Rust 直接依赖表 | `labs-license-audit rust` |
| `<!--GO_COMPONENTS_START-->` ~ `_END` | Go 组件表 | `labs-license-audit go` |
| `<!--JAVA_COMPONENTS_START-->` ~ `_END` | Java 组件表 | `labs-license-audit java` |
| `<!--RUST_CLOSURE_START-->` ~ `_END` | Rust 完整依赖闭包（按许可证分组，每行含 purl 与 sha256） | `labs-license-audit rust` |

### 人工维护内容（工具一律原样保留）

- **围栏外全部正文**：本头部声明、各语言小节的导语与表外注记、SPDX "OR" 履行原则、归档目录、更新流程与 SBOM 映射小节——工具绝不触碰（不删改格式、不增减信息）；
- **机器区段内的人工程**（刷新时按名从旧文件继承，升级换版本自动延续，不因重跑丢失）：
  - 各组件表格的「版权 / 主页」列：按组件名从旧文件继承；本次新增且旧文件没有的组件该格留空并写入根 `THIRD-PARTY-TODO.md` 待办，**绝不编造**——人工补录后重跑即消除；
  - Rust 闭包分组标题的「履行注文」（如「按 MIT 履行」；含 copyleft 选项时的「选择 X：当前分发方式不触发 copyleft 条件」）：按许可证表达式原文从旧文件继承；新出现的表达式组会进待办提示人工补注文。

### 维护规则

1. 新增 / 升级依赖只更新清单文件（`pyproject.toml` / `conanfile.py` / `Cargo.toml` / `go.mod` / `pom.xml`），不要直接在围栏区段手写组件行；
2. 仓库根执行 `labs-license-audit`（不带语言 = 全部，按 python → c++ → rust → go → java 顺序）刷新全部机器区段与 `third_party/licenses/<lang>/` 归档；对应语言扫描失败时其区段保持原样不刷新；
3. 机器无法自动确定的事项写入根 `THIRD-PARTY-TODO.md`（无待办自动删除）；**发布前必须清零（退出码 0）**，处理方式见「更新流程」。

## Python（运行时依赖）

<!--PYTHON_COMPONENTS_START-->
| 组件 | 版本 | 许可证 | 版权 / 主页 |
|---|---|---|---|
<!--PYTHON_COMPONENTS_END-->

许可证全文：见 `third_party/licenses/python/<发行名>-<版本>/` 下的归档文件（wheel 未随附许可证文件者已按上游官方 LICENSE 文本人工补录；依赖声明与源码 import 交叉核对由 `panshi.tool.license_audit` 的 `python` 子命令审计核验，见「归档目录」与「更新流程」）。

## C++（Conan 依赖）

<!--CPP_COMPONENTS_START-->
| 组件 | 版本 | 许可证 | 版权 / 主页 |
|---|---|---|---|
<!--CPP_COMPONENTS_END-->

本仓 `conanfile.py` 只生成 CMake 工具链、当前未声明第三方依赖，故 C++ 组件表为空；新增依赖后 `labs-license-audit cpp` 自动补齐本表并归档到 `third_party/licenses/cpp/<name>-<version>/`。

## Rust（直接依赖）

<!--RUST_DIRECT_START-->
| 组件 | 版本 | 许可证 |
|---|---|---|
<!--RUST_DIRECT_END-->

多许可组件按 SPDX "OR" 语义，可在合规前提下选择其一履行：
- 若选项均为宽松许可（MIT / Apache-2.0 / Unlicense / BSD 等），选择非 copyleft 选项履行，如 `Apache-2.0 OR MIT` 按 MIT 履行；
- 若选项含 LGPL / GPL / AGPL 等 copyleft 许可，则选择非 copyleft 选项的前提是不触发该 copyleft 的适用条件（如动态链接、独立进程、不合并源码等），相应履行选择已按组标注，并在 `panshi.tool.license_audit` 中固化判定规则；
- 本文件记录的选择均基于当前分发方式（二进制 / 源码 / 动态链接 / 独立进程）作出，如分发方式改变须复核。
本表组件的多许可选项均含宽松许可，按上述原则选择非 copyleft 选项履行。**完整依赖闭包（含传递依赖）见下文「Rust 完整依赖闭包」（每行含 purl 与 sha256，可对接 SBOM/Dependency-Track），由脚本基于 `Cargo.lock` 机器生成，勿手抄。**

## Go

<!--GO_COMPONENTS_START-->
| 组件 | 版本 | 许可证 | 版权 / 主页 |
|---|---|---|---|
<!--GO_COMPONENTS_END-->

本仓 `go.mod` 当前未声明第三方模块，Go 组件表为空；新增依赖后 `labs-license-audit go`（依赖 go-licenses，未安装时自动装到 GOBIN）自动补齐本表并归档到 `third_party/licenses/go/<模块路径>/`。

## Java（pom.xml 声明依赖）

本仓当前没有 Java 源码（无 `pom.xml`），`java` 子命令只输出空组件清单，Java 组件表因此为空。

<!--JAVA_COMPONENTS_START-->
| 组件 | 版本 | 许可证 | 版权 / 主页 |
|---|---|---|---|
<!--JAVA_COMPONENTS_END-->

许可证全文：`third_party/licenses/java/<artifactId>-<version>/`（从本机 m2 仓库 jar 内提取）；依赖声明、源码 import 与归档由 `panshi.tool.license_audit` 的 `java` 子命令审计核验，见「归档目录」与「更新流程」。

## Rust 完整依赖闭包（机器生成）

生成/刷新命令（仓库根执行，`panshi.tool.license_audit` 工具按语言子命令）：

```text
labs-license-audit rust
```

组件按许可证分组如下（每组件附 purl 与 Cargo.lock checksum sha256，可与 CycloneDX SBOM / Dependency-Track 逐条对应；多许可组件按 SPDX "OR" 选择其一履行，选择依据与 copyleft 触发条件见各组标题与上文原则）：

<!--RUST_CLOSURE_START-->
<!--RUST_CLOSURE_END-->

## 归档目录 `third_party/licenses/`（按语言拆分）

- `third_party/licenses/python/<name>-<version>/`：Python 组件许可证副本。生成/刷新：`labs-license-audit python`（pyproject 声明 + site-packages dist-info 导出；wheel 未随附许可证文件者已按上游官方 LICENSE 文本人工补录）；
- `third_party/licenses/rust/<crate>-<version>/`：Rust 组件许可证副本。生成/刷新：`labs-license-audit rust`（取自 cargo registry 缓存；上游 `.crate` 未随包分发许可证文件者已按 upstream 官方文本人工补录）；
- C++ / Go / Java 侧当前无第三方组件，`third_party/licenses/` 下相应目录不存在；新增依赖后由同一命令生成。

生成脚本输出的"缺失组件"清单表示本地无缓存、需人工补录的项目——**发布二进制产物前必须补齐**（当前归档：python 17 + rust 40 = 57 个组件目录，无缺失）。

## 更新流程

新增或升级第三方依赖后：

1. 更新对应清单文件（`Cargo.toml` / `go.mod` / `conanfile.py` / `pyproject.toml` / `pom.xml`）；
2. Python：新增 pip 依赖须同步声明于 `pyproject.toml [project].dependencies`，`labs-license-audit python` 核验声明与源码 import 并刷新 `third_party/licenses/python/`（如有）；
3. C++：待 conan2 完成新依赖解析/缓存后，`labs-license-audit cpp` 刷新 `third_party/licenses/cpp/`；
4. Rust：`labs-license-audit rust` 刷新闭包表格（含 purl/sha256）与 `third_party/licenses/rust/` 归档；
5. Go：`labs-license-audit go` 刷新 `third_party/licenses/go/`（依赖 go-licenses，未安装会自动装到 GOBIN）；
6. Java：新增 maven 依赖须同步声明于 `pom.xml <dependencies>`，`labs-license-audit java` 从本机 m2 仓库提取 jar 内许可证并刷新 `third_party/licenses/java/`（如有）；
7. 各语言脚本新报的"缺失/待人工补录"项补齐后再发版；
8. 版本发布时，各语言产物随附 `THIRD-PARTY-NOTICES.md` 与本语言归档 `third_party/licenses/<lang>/`；仓库根 `THIRD-PARTY-NOTICES.md` 与 `third_party/licenses/` 完整归档随源码发布。

## SBOM 与合规映射

本项目每次发布产物均生成机器可读 SBOM（CycloneDX JSON/XML，由发布流程的 SBOM 工具生成，随产物分发而非常驻仓库），与 `THIRD-PARTY-NOTICES.md` 共同构成软件供应链合规证据：

| 证据类型 | 文件 | 用途 |
|---|---|---|
| 法律声明 | `THIRD-PARTY-NOTICES.md` | 人类可读的许可证义务与履行选择说明 |
| 机器证据 | CycloneDX SBOM（JSON/XML） | 依赖闭包、版本、purl、哈希 |
| 原始数据 | `Cargo.lock` / `pyproject.toml` / `conanfile.py` / `go.mod` | 可复现构建（哈希与解析基线） |
| 审计工具 | `panshi.tool.license_audit` | 生成与校验本文件机器区段 |

对应关系：

- Rust 闭包区段已内嵌每条依赖的 `pkg:cargo/<crate>@<version>` 与 `sha256`（取自 `Cargo.lock` checksum），SBOM 中相同组件可通过同一 `purl` 与本文件条目一一对应，供 Dependency-Track 等工具精确匹配；
- 其它语言（Python / C++ / Go / Java）直接依赖表以「组件名 + 版本」为对应键，SBOM 的 `purl` 命名规则由各语言生态规范决定（如 `pkg:conan/...`、`pkg:golang/...`、`pkg:pypi/...`、`pkg:maven/...`）；
- 本文件是「法律义务台账」，SBOM 是「机器证据」，两者互补而非替代：许可选择依据（含 copyleft 触发条件判断）只在本文件记录，组件闭包与哈希以 SBOM / 锁文件为准。

## 审计工具

本文件的机器区段与 `third_party/licenses/` 归档由 `labs-license-audit` 生成与校验。该工具随 `panshi` 发行（PyPI 包名 `panshi`，MIT 许可），源码在 https://codeberg.org/quant1x/foundations 的 `panshi/tool/license_audit/`；它对任意项目通用——在目标仓库根目录执行，扫描的是该仓库自己的清单文件：

- 安装：`pip install panshi`，安装后即得 `labs-license-audit` 命令，也可用 `python -m panshi.tool.license_audit` 调用；在 panshi 源码树内作业时用 `pip install -e .`；
- 调用：`labs-license-audit <lang>...`，`<lang>` 取 `python` / `cpp` / `rust` / `go` / `java`；不带语言时按 python → c++ → rust → go → java 全跑；
- 数据来源：本机缓存（site-packages / conan 缓存 / cargo registry 源码缓存 / Go 模块缓存 / `~/.m2/repository`），全程离线，不访问网络；
- 产物：刷新本文件的围栏区段、把各组件许可证全文归档到 `third_party/licenses/<lang>/<name>-<version>/`、把机器无法确定的事项写入根 `THIRD-PARTY-TODO.md`（无待办自动删除）；
- 退出码：`0` 指定对象全部成功且无待办；`1` 存在缺失 / 待人工处理项或工具链错误（其余语言继续执行）；
- 补录：缺许可证全文时用 `python -m panshi.tool.license_audit.fetch <url> <落盘路径>` 从上游取回，GitHub 来源自动加代理前缀，落盘后按响应的 `Last-Modified` 对齐文件时间；
- 工具定位、边界与各语言扫描口径见源码仓库中的模块文档 `panshi/tool/license_audit/README.md`。
"""


# ---------------------------------------------------------------- md 基础解析

def _split_cells(line: str) -> List[str]:
    """拆分 markdown 表格行 (去掉首尾 | 后按 | 切分, 单元格去空白)。"""
    body = line.strip()
    body = body.removeprefix("|")
    body = body.removesuffix("|")
    return [c.strip() for c in body.split("|")]


def _is_sep_row(line: str) -> bool:
    """是否为表格分隔行 (| --- | :---: | 等)。"""
    cells = [c for c in _split_cells(line) if c]
    return bool(cells) and all(set(c) <= set("-: ") for c in cells)


def _strip_dev_note(name_cell: str) -> str:
    """组件名单元格去除行尾注 (如 ``criterion（dev 依赖，仅测试）``)。"""
    return name_cell.split("（", 1)[0].strip()


def _parse_table_rows(seg_lines: List[str]) -> Tuple[List[str], List[Tuple[str, List[str]]]]:
    """解析表格区段内容: 返回 (表头+分隔行, [(组件名, 单元格列表)] 保序)。

    仅处理 markdown 表格行; 组件名取首列并剥除 dev 注; 数据行保序。
    """
    rows = [ln for ln in seg_lines if ln.lstrip().startswith("|")]
    if len(rows) < 2:
        return list(seg_lines), []
    header = rows[:2]  # 表头 + 分隔行
    items: List[Tuple[str, List[str]]] = []
    for ln in rows[2:]:
        cells = _split_cells(ln)
        if not cells or not cells[0]:
            continue
        items.append((_strip_dev_note(cells[0]), cells))
    return header, items


def _parse_closure(seg_lines: List[str]):
    """解析闭包区段内容: 返回 [{'expr','note','items':[(name,ver)]}] 保序。

    兼容两种组件条目形态:
      - 表格行 ``| name | version | purl | sha256 |`` (现行渲染);
      - 旧式列表行 ``- name version`` (历史版本, 兼容解析以保序继承)。
    """
    groups: List[dict] = []
    cur: dict | None = None
    for ln in seg_lines:
        s = ln.strip()
        if s.startswith("**") and s.endswith("**"):
            title = s[2:-2]
            expr, _, note = title.partition("（")
            cur = {"expr": expr.strip(), "note": note[:-1] if note else "", "items": []}
            groups.append(cur)
        elif cur is None:
            continue
        elif s.startswith("- "):
            parts = s[2:].strip().split(None, 1)
            if parts:
                cur["items"].append((parts[0], parts[1] if len(parts) > 1 else ""))
        elif s.startswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            # 跳过表头行 (首列为「组件」) 与分隔行 (首列为 ---)
            if (
                len(cells) >= 2
                and cells[0]
                and cells[0] != "组件"
                and not set(cells[0]) <= set("-")
                and cells[1]
            ):
                cur["items"].append((cells[0], cells[1]))
    return groups


# ---------------------------------------------------------------- 区段渲染

def _dev_suffix(kind: str, comp: Component) -> str:
    if comp.role != DEV:
        return ""
    return _DEV_NOTES.get(kind, _DEV_NOTE_DEFAULT)


def _render_table_section(
    kind: str, comps: List[Component], seg_lines: List[str], report: Report
) -> List[str]:
    """重建组件表格数据行 (表头原样保留)."""
    header, old_items = _parse_table_rows(seg_lines)
    if len(header) < 2:
        return list(seg_lines)  # 表格结构异常: 不动, 交人工
    ncols = len(_split_cells(header[0]))
    copy_idx = 3 if ncols >= 4 else None  # 版权/主页列 (第 4 列)

    lang = _DIRECT_TABLE_LANG[kind]
    # 只取本次扫描应入表的组件 (rust 直接依赖表 / java: direct/dev; cpp/go: 全部)
    if kind in ("rust-direct", "java"):
        comps = [c for c in comps if c.role in (DIRECT, DEV)]
    comp_map: Dict[str, Component] = {}
    for c in comps:
        comp_map.setdefault(c.name, c)

    seen: set = set()
    out_lines: List[str] = []
    issues: List[str] = []

    def emit_row(comp: Component, old_cells: List[str] | None) -> None:
        # 版本与许可证取本次扫描; 许可证元数据缺失时继承旧行既有值
        lic = comp.license
        old_lic = old_cells[2] if old_cells is not None and len(old_cells) > 2 else ""
        if not lic:
            if old_lic:
                lic = old_lic  # 元数据缺失但旧声明存在: 维持既有值
            else:
                issues.append(
                    f"{lang} 组件 {comp.name} {comp.version}：许可证类型未能从工具链"
                    f"元数据确定且旧声明缺失，请人工确认后在归档文本基础上补录许可证列"
                )
                return  # 不确定: 不入表 (待办中显式列出)
        cells = [
            comp.name + _dev_suffix(kind, comp),
            comp.version,
            lic,
        ]
        if copy_idx is not None:
            copyright_cell = ""
            if old_cells is not None and len(old_cells) > copy_idx:
                copyright_cell = old_cells[copy_idx]
            if not copyright_cell:
                issues.append(
                    f"{lang} 组件 {comp.name} {comp.version}：版权/主页信息无法自动确定，"
                    f"请在 THIRD-PARTY-NOTICES.md 表格该行「版权 / 主页」列补录后重跑"
                )
            cells.append(copyright_cell)
        out_lines.append("| " + " | ".join(cells) + " |")

    # 1) 旧行保序: 组件仍存在则按新扫描刷新; 已移除依赖的行自然删除
    for name, old_cells in old_items:
        comp = comp_map.get(name)
        if comp is None:
            continue
        seen.add(name)
        emit_row(comp, old_cells)
    # 2) 本次扫描新增组件: 追加到表尾
    for name in sorted(n for n in comp_map if n not in seen):
        emit_row(comp_map[name], None)

    for issue in issues:
        report.add_issue(issue)
    return list(header) + out_lines


def _purl_cargo(name: str, version: str) -> str:
    """cargo crate 的 package-url: pkg:cargo/<name>@<version>。"""
    return f"pkg:cargo/{name}@{version}"


def _render_closure_section(comps: List[Component], seg_lines: List[str], report: Report) -> List[str]:
    """全量重建 Rust 依赖闭包分组 (组标题履行注按表达式继承旧文).

    组件以表格行输出: ``| name | version | purl | sha256 |``, 其中 sha256
    取自 Cargo.lock checksum (crates.io 发布哈希), 保证与 SBOM/Dependency-Track
    可逐条溯源匹配。
    """
    old_groups = _parse_closure(seg_lines)
    old_note: Dict[str, str] = {}
    old_item_order: Dict[str, List[Tuple[str, str]]] = {}
    for g in old_groups:
        old_note[g["expr"]] = g["note"]
        old_item_order[g["expr"]] = g["items"]

    # 与 rust.py 一致的分组 (按许可证表达式原文分组, 组内按 name/version 排序)
    groups: Dict[str, List[Component]] = {}
    for c in comps:
        key = c.license or "见该组件许可文件"
        groups.setdefault(key, []).append(c)
    for key in groups:
        groups[key].sort(key=lambda c: (c.name.lower(), c.version))

    order = [e for e in old_note if e in groups] + sorted(
        (e for e in groups if e not in old_note), key=lambda s: s.lower()
    )

    out_lines: List[str] = []
    for idx, expr in enumerate(order):
        pkgs = groups[expr]
        note = old_note.get(expr)
        # 空注文与缺注文同等对待: 组标题已存在但注文未填时仍要报待办,
        # 否则首次生成后待办消失, 空注文会一直留在文件里。
        if not note:
            report.add_issue(
                f"rust 新增许可证表达式「{expr}」：请在 THIRD-PARTY-NOTICES.md 闭包区段"
                f"补充该组的履行注文（如「按 MIT 履行」，或含 copyleft 选项时注明"
                f"「选择 X（当前分发方式不触发 copyleft 条件）」）后重跑"
            )
        title = f"**{expr}（{note}）**" if note else f"**{expr}**"
        out_lines.append(title)
        out_lines.append("")
        # 表格头: 供 Dependency-Track / 审计按 purl+sha256 精确匹配
        out_lines.append("| 组件 | 版本 | purl | sha256 |")
        out_lines.append("|---|---|---|---|")
        # 行序: 旧行继承 (已移除的依赖自然消失) + 新 crate 追加
        old_items = old_item_order.get(expr, [])
        old_present = {(n, v): True for n, v in old_items}
        seen = set()
        for n, v in old_items:
            for c in pkgs:
                if c.name == n and c.version == v:
                    seen.add((n, v))
                    out_lines.append(
                        f"| {c.name} | {c.version} | {_purl_cargo(c.name, c.version)}"
                        f" | {c.checksum or ''} |"
                    )
                    break
        for c in pkgs:
            if (c.name, c.version) not in old_present or (c.name, c.version) not in seen:
                if not c.checksum:
                    report.add_issue(
                        f"rust 组件 {c.name} {c.version}：Cargo.lock 未记录 checksum，"
                        f"闭包表格 sha256 列为空，无法与 SBOM 精确匹配，请人工核实"
                    )
                out_lines.append(
                    f"| {c.name} | {c.version} | {_purl_cargo(c.name, c.version)}"
                    f" | {c.checksum or ''} |"
                )
        if idx < len(order) - 1:
            out_lines.append("")
    return out_lines


# ---------------------------------------------------------------- 主入口

def write_template(root: Path) -> Path | None:
    """声明文件缺失时按模板生成骨架; 返回写入路径, 已存在或写入失败返回 None."""
    md = root / NOTICES_FILENAME
    if md.is_file():
        return None
    try:
        md.write_text(_TEMPLATE, encoding="utf-8", newline="\n")
    except OSError:
        return None
    return md


def refresh(root: Path, report: Report) -> bool:
    """刷新 md 机器区段; 返回是否发生写回. 区段对应语言本次失败则保持原样。"""
    md = root / NOTICES_FILENAME
    if not md.is_file():
        if write_template(root) is None:
            report.add_issue(
                f"仓库根 {NOTICES_FILENAME} 不存在且无法生成：机器区段无法刷新, 请先建立该声明文件"
            )
            return False
        report.add_issue(TEMPLATE_TODO)
    lines = md.read_text(encoding="utf-8", errors="replace").splitlines()

    changed = False
    for start_mark, end_mark, stype, table_lang in _SECTIONS:
        # 区段对应的语言本次是否成功: 闭包与直接依赖表随 rust 扫描刷新
        if stype == "closure" or table_lang == "rust-direct":
            if not report.ok.get("rust"):
                continue
        else:
            if not report.ok.get(table_lang):
                continue

        s, e = _find_section(lines, start_mark, end_mark)
        if s is None or e is None:
            continue  # 围栏缺失: 区段为人工维护, 不动
        seg_lines = lines[s + 1 : e]
        if stype == "closure":
            new_seg = _render_closure_section(
                report.components_by(_CLOSURE_LANG), seg_lines, report
            )
        else:
            new_seg = _render_table_section(
                table_lang,
                report.components_by(_DIRECT_TABLE_LANG[table_lang]),
                seg_lines,
                report,
            )
        if new_seg != seg_lines:
            lines[s + 1 : e] = new_seg
            changed = True
            report.rendered_sections.add(table_lang)

    if changed:
        # newline="\n" 固定 LF：默认换行写盘会把 \n 转成 os.linesep，
        # Windows 上产出 CRLF，与仓库「UTF-8 无 BOM、LF」约定冲突。
        md.write_text("\n".join(lines).rstrip("\n") + "\n", encoding="utf-8", newline="\n")
    return changed


def _find_section(lines: List[str], start_mark: str, end_mark: str):
    s = e = None
    for i, ln in enumerate(lines):
        if ln.strip() == start_mark:
            s = i
        elif ln.strip() == end_mark:
            e = i
            break
    return s, e


__all__ = ["NOTICES_FILENAME", "TEMPLATE_TODO", "refresh", "write_template"]
