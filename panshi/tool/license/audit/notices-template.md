# 第三方组件声明（Third-Party Notices）

本文件列出来自第三方的组件及其许可证，按各许可证要求随本项目归档声明。
panshi 本体版权与许可见根 `LICENSE`（Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>，MIT）。panshi 本体以 MIT 许可授权：在软件副本或实质部分中须保留版权声明与许可声明，完整条款见仓库根 `LICENSE`。
许可证全文归档位于 `third_party/licenses/` 目录（按语言拆分：`third_party/licenses/python/`、`third_party/licenses/rust/`）。

## 文档结构与维护边界

本文件为「人工合规正文 + 机器生成区段」的混合文档：**带围栏注释（`<!--…_START-->` ~ `<!--…_END-->`）的区段由 `panshi.tool.license.audit` 按锁文件 / 工具链元数据自动全量重建**；围栏之外的内容一律人工维护。改文前先分清两类，避免人工手写被工具重跑覆盖。

### 机器生成区段（勿手抄 / 勿手改，重跑即全量重建）

每次运行对应子命令时，下列区段的数据行全部按本次扫描重建（组件行随依赖增删自动进出，版本 / 许可证 / dev 注 / purl / sha256 均为机器确定，以工具输出为准）；**同一组件库存在多个版本时只列最高版本**，被淘汰版本的行随之消失：

| 围栏区段 | 内容 | 刷新命令（仓库根执行） |
| --- | --- | --- |
| `<!--PYTHON_COMPONENTS_START-->` ~ `_END` | Python 组件表 | `labs-license-audit python` |
| `<!--CPP_COMPONENTS_START-->` ~ `_END` | C++（Conan）组件表 | `labs-license-audit cpp` |
| `<!--RUST_DIRECT_START-->` ~ `_END` | Rust 直接依赖表 | `labs-license-audit rust` |
| `<!--GO_COMPONENTS_START-->` ~ `_END` | Go 组件表 | `labs-license-audit go` |
| `<!--JAVA_COMPONENTS_START-->` ~ `_END` | Java 组件表 | `labs-license-audit java` |
| `<!--RUST_CLOSURE_START-->` ~ `_END` | Rust 完整依赖闭包（按许可证分组，每行含 purl 与 sha256） | `labs-license-audit rust` |

### 人工维护内容（工具一律原样保留）

- **围栏外全部正文**：本头部声明、各语言小节的导语与表外注记、SPDX "OR" 履行原则、归档目录、更新流程与 SBOM 映射小节——工具绝不触碰（不删改格式、不增减信息）；
- **机器区段内的人工程**（刷新时按名从旧文件继承，升级换版本自动延续，不因重跑丢失）：
  - 各组件表格的「版权 / 主页」列：按组件名从旧文件继承；旧文件没有时用扫描能确定的值（Go 取许可证正文的版权行与 pkg.go.dev 模块页），仍无法确定的才留空并写入根 `THIRD-PARTY-TODO.md` 待办，**绝不编造**——人工补录后重跑即消除；
  - Rust 闭包分组标题的「履行注文」（如「按 MIT 履行」；含 copyleft 选项时的「选择 X：当前分发方式不触发 copyleft 条件」）：按许可证表达式原文从旧文件继承；新出现的组按表达式自动生成（AND 同时履行、宽松 OR 按优先表选一项、单一许可直接写明），只有 copyleft 选项的 OR 组才进待办。

### 维护规则

1. 新增 / 升级依赖只更新清单文件（`pyproject.toml` / `conanfile.py` / `Cargo.toml` / `go.mod` / `pom.xml`），不要直接在围栏区段手写组件行；
2. 仓库根执行 `labs-license-audit`（不带语言 = 全部，按 python → c++ → rust → go → java 顺序）刷新全部机器区段与 `third_party/licenses/<lang>/` 归档（每个库只保留最高版本的归档目录，旧版本目录同时清理）；对应语言扫描失败时其区段保持原样不刷新；
3. 机器无法自动确定的事项写入根 `THIRD-PARTY-TODO.md`（无待办自动删除）；**发布前必须清零（退出码 0）**，处理方式见「更新流程」。

## Python（运行时依赖）

<!--PYTHON_COMPONENTS_START-->
| 组件 | 版本 | 许可证 | 版权 / 主页 |
| --- | --- | --- | --- |
<!--PYTHON_COMPONENTS_END-->

许可证全文：见 `third_party/licenses/python/<发行名>-<版本>/` 下的归档文件（wheel 未随附许可证文件者已按上游官方 LICENSE 文本人工补录；依赖声明与源码 import 交叉核对由 `panshi.tool.license.audit` 的 `python` 子命令审计核验，见「归档目录」与「更新流程」）。

## C++（Conan 依赖）

<!--CPP_COMPONENTS_START-->
| 组件 | 版本 | 许可证 | 版权 / 主页 |
| --- | --- | --- | --- |
<!--CPP_COMPONENTS_END-->

本仓 `conanfile.py` 只生成 CMake 工具链、当前未声明第三方依赖，故 C++ 组件表为空；新增依赖后 `labs-license-audit cpp` 自动补齐本表并归档到 `third_party/licenses/cpp/<name>-<version>/`。

## Rust（直接依赖）

<!--RUST_DIRECT_START-->
| 组件 | 版本 | 许可证 |
| --- | --- | --- |
<!--RUST_DIRECT_END-->

多许可组件按 SPDX "OR" 语义，可在合规前提下选择其一履行：

- 若选项均为宽松许可（MIT / Apache-2.0 / Unlicense / BSD 等），选择非 copyleft 选项履行，如 `Apache-2.0 OR MIT` 按 MIT 履行；
- 若选项含 LGPL / GPL / AGPL 等 copyleft 许可，则选择非 copyleft 选项的前提是不触发该 copyleft 的适用条件（如动态链接、独立进程、不合并源码等），相应履行选择已按组标注，并在 `panshi.tool.license.audit` 中固化判定规则；
- 本文件记录的选择均基于当前分发方式（二进制 / 源码 / 动态链接 / 独立进程）作出，如分发方式改变须复核。

本表组件的多许可选项均含宽松许可，按上述原则选择非 copyleft 选项履行。**完整依赖闭包（含传递依赖）见下文「Rust 完整依赖闭包」（每行含 purl 与 sha256，可对接 SBOM/Dependency-Track），由脚本基于 `Cargo.lock` 机器生成，勿手抄。**

## Go

<!--GO_COMPONENTS_START-->
| 组件 | 版本 | 许可证 | 版权 / 主页 |
| --- | --- | --- | --- |
<!--GO_COMPONENTS_END-->

本仓 `go.mod` 当前未声明第三方模块，Go 组件表为空；新增依赖后 `labs-license-audit go`（读包依赖与本机模块缓存，缺源码时从 pkg.go.dev 补取，不改写 `go.mod` / `go.sum`）自动补齐本表并归档到 `third_party/licenses/go/<模块路径>/`。

## Java（pom.xml 声明依赖）

本仓当前没有 Java 源码（无 `pom.xml`），`java` 子命令只输出空组件清单，Java 组件表因此为空。

<!--JAVA_COMPONENTS_START-->
| 组件 | 版本 | 许可证 | 版权 / 主页 |
| --- | --- | --- | --- |
<!--JAVA_COMPONENTS_END-->

许可证全文：`third_party/licenses/java/<artifactId>-<version>/`（从本机 m2 仓库 jar 内提取）；依赖声明、源码 import 与归档由 `panshi.tool.license.audit` 的 `java` 子命令审计核验，见「归档目录」与「更新流程」。

## Rust 完整依赖闭包（机器生成）

生成/刷新命令（仓库根执行，`panshi.tool.license.audit` 工具按语言子命令）：

```text
labs-license-audit rust
```

组件按许可证分组如下（每组件附 purl 与 Cargo.lock checksum sha256，可与 CycloneDX SBOM / Dependency-Track 逐条对应；多许可组件按 SPDX "OR" 选择其一履行，选择依据与 copyleft 触发条件见各组标题与上文原则）：

<!--RUST_CLOSURE_START-->
<!--RUST_CLOSURE_END-->

## 归档目录 `third_party/licenses/`（按语言拆分）

- `third_party/licenses/python/<name>-<version>/`：Python 组件许可证副本。生成/刷新：`labs-license-audit python`（pyproject 声明 + site-packages dist-info 导出；wheel 未随附许可证文件者已按上游官方 LICENSE 文本人工补录）；
- `third_party/licenses/rust/<crate>-<version>/`：Rust 组件许可证副本。生成/刷新：`labs-license-audit rust`（取自 cargo registry 缓存；上游 `.crate` 未随包分发许可证文件者已按 upstream 官方文本人工补录）；
- 同一组件库存在多个版本时只保留与声明一致的最高版本目录：`labs-license-audit <lang>` 刷新时删除被淘汰版本的 `<name>-<version>/`（人工补录的文本在升级前请自行确认）；目录缺失 / 同库多版本并存 / 版本与声明不符的三类情形会写入根 `THIRD-PARTY-TODO.md` 待办，人工清理后重跑即消失；依赖移除或改名后，其归档目录与表行一并消失（按声明面自动清理）；待办文案按成因给动作——归档版本高于声明说明本次扫描所用环境比归档时旧，先在发布所用环境重跑；库已不在声明里则确认后删除全部目录；
- C++ / Go / Java 侧当前无第三方组件，`third_party/licenses/` 下相应目录不存在；新增依赖后由同一命令生成。

生成脚本输出的"缺失组件"清单表示本地无缓存、需人工补录的项目——**发布二进制产物前必须补齐**（当前归档：python 17 + rust 39 = 56 个组件目录，无缺失）。

## 更新流程

新增或升级第三方依赖后：

1. 更新对应清单文件（`Cargo.toml` / `go.mod` / `conanfile.py` / `pyproject.toml` / `pom.xml`）；
2. Python：新增 pip 依赖须同步声明于 `pyproject.toml [project].dependencies`，`labs-license-audit python` 核验声明与源码 import 并刷新 `third_party/licenses/python/`（如有）；
3. C++：待 conan2 完成新依赖解析/缓存后，`labs-license-audit cpp` 刷新 `third_party/licenses/cpp/`；
4. Rust：`labs-license-audit rust` 刷新闭包表格（含 purl/sha256）与 `third_party/licenses/rust/` 归档；
5. Go：`labs-license-audit go` 刷新 `third_party/licenses/go/`（读包依赖与本机模块缓存，缺源码时从 pkg.go.dev 补取，不改写 `go.mod` / `go.sum`）；
6. Java：新增 maven 依赖须同步声明于 `pom.xml <dependencies>`，`labs-license-audit java` 从本机 m2 仓库提取 jar 内许可证并刷新 `third_party/licenses/java/`（如有）；
7. 各语言脚本新报的"缺失/待人工补录"项补齐后再发版；
8. 版本发布时，各语言产物随附 `THIRD-PARTY-NOTICES.md` 与本语言归档 `third_party/licenses/<lang>/`；仓库根 `THIRD-PARTY-NOTICES.md` 与 `third_party/licenses/` 完整归档随源码发布。

## SBOM 与合规映射

本项目每次发布产物均生成机器可读 SBOM（CycloneDX JSON/XML，由发布流程的 SBOM 工具生成，随产物分发而非常驻仓库），与 `THIRD-PARTY-NOTICES.md` 共同构成软件供应链合规证据：

| 证据类型 | 文件 | 用途 |
| --- | --- | --- |
| 法律声明 | `THIRD-PARTY-NOTICES.md` | 人类可读的许可证义务与履行选择说明 |
| 机器证据 | CycloneDX SBOM（JSON/XML） | 依赖闭包、版本、purl、哈希 |
| 原始数据 | `Cargo.lock` / `pyproject.toml` / `conanfile.py` / `go.mod` | 可复现构建（哈希与解析基线） |
| 审计工具 | `panshi.tool.license.audit` | 生成与校验本文件机器区段 |

对应关系：

- Rust 闭包区段已内嵌每条依赖的 `pkg:cargo/<crate>@<version>` 与 `sha256`（取自 `Cargo.lock` checksum），SBOM 中相同组件可通过同一 `purl` 与本文件条目一一对应，供 Dependency-Track 等工具精确匹配；
- 其它语言（Python / C++ / Go / Java）直接依赖表以「组件名 + 版本」为对应键，SBOM 的 `purl` 命名规则由各语言生态规范决定（如 `pkg:conan/...`、`pkg:golang/...`、`pkg:pypi/...`、`pkg:maven/...`）；
- 本文件是「法律义务台账」，SBOM 是「机器证据」，两者互补而非替代：许可选择依据（含 copyleft 触发条件判断）只在本文件记录，组件闭包与哈希以 SBOM / 锁文件为准。

## 审计工具

本文件的机器区段与 `third_party/licenses/` 归档由 `labs-license-audit` 生成与校验。该工具随 `panshi` 发行（PyPI 包名 `panshi`，MIT 许可），源码在 <https://codeberg.org/quant1x/foundations> 的 `panshi/tool/license/audit/`；它对任意项目通用——在目标仓库根目录执行，扫描的是该仓库自己的清单文件：

- 安装：`pip install panshi`，安装后即得 `labs-license-audit` 命令，也可用 `python -m panshi.tool.license.audit` 调用；在 panshi 源码树内作业时用 `pip install -e .`；
- 调用：`labs-license-audit <lang>...`，`<lang>` 取 `python` / `cpp` / `rust` / `go` / `java`；不带语言时按 python → c++ → rust → go → java 全跑；
- 数据来源：本机缓存（site-packages / conan 缓存 / cargo registry 源码缓存 / Go 模块缓存 / `~/.m2/repository`），Go 缺源码时从 pkg.go.dev，Python/C++/Java 缺许可证文本时、Rust 缺缓存时（下载 `.crate` 经 sha256 校验后仍无文本）取 SPDX 官方文本，其余全程离线；
- 产物：刷新本文件的围栏区段、把各组件许可证全文归档到 `third_party/licenses/<lang>/<name>-<version>/`（同一库只留最高版本，旧版本目录随刷新清理）、把机器无法确定的事项写入根 `THIRD-PARTY-TODO.md`（无待办自动删除）；
- 退出码：`0` 指定对象全部成功且无待办；`1` 存在缺失 / 待人工处理项或工具链错误（其余语言继续执行）；
- 补录：缺许可证全文时用 `python -m panshi.tool.license.audit.fetch <url> <落盘路径>` 从上游取回，GitHub 来源自动加代理前缀，落盘后按响应的 `Last-Modified` 对齐文件时间；
- 工具定位、边界与各语言扫描口径见源码仓库中的模块文档 `panshi/tool/license/audit/README.md`。
