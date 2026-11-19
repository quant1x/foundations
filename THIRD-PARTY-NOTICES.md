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
  - 各组件表格的「版权 / 主页」列：按组件名从旧文件继承；本次新增且旧文件没有的组件该格留空并写入根 `THIRD-PARTY-TODO.md` 待办，**绝不编造**——人工补录后重跑即消除；
  - Rust 闭包分组标题的「履行注文」（如「按 MIT 履行」；含 copyleft 选项时的「选择 X：当前分发方式不触发 copyleft 条件」）：按许可证表达式原文从旧文件继承；新出现的表达式组会进待办提示人工补注文。

### 维护规则

1. 新增 / 升级依赖只更新清单文件（`pyproject.toml` / `conanfile.py` / `Cargo.toml` / `go.mod` / `pom.xml`），不要直接在围栏区段手写组件行；
2. 仓库根执行 `labs-license-audit`（不带语言 = 全部，按 python → c++ → rust → go → java 顺序）刷新全部机器区段与 `third_party/licenses/<lang>/` 归档（每个库只保留最高版本的归档目录，旧版本目录同时清理）；对应语言扫描失败时其区段保持原样不刷新；
3. 机器无法自动确定的事项写入根 `THIRD-PARTY-TODO.md`（无待办自动删除）；**发布前必须清零（退出码 0）**，处理方式见「更新流程」。

## Python（运行时依赖）

<!--PYTHON_COMPONENTS_START-->
| 组件 | 版本 | 许可证 | 版权 / 主页 |
| --- | --- | --- | --- |
| PyYAML | 6.0.2 | MIT | PyYAML 项目（Copyright (c) 2017-2021 Ingy döt Net；2006-2016 Kirill Simonov，MIT 版权见归档文本）· <https://pyyaml.org/> |
| holidays | 0.108 | MIT | holidays 项目（Copyright (c) Vacanza Team and individual contributors；2017-2023 dr-prodigy；2014-2017 ryanss，MIT 版权见归档文本）· <https://github.com/vacanza/holidays> |
| loguru | 0.7.3 | MIT License | loguru 项目（Copyright (c) 2017，MIT 版权见归档文本）· <https://github.com/Delgan/loguru> |
| matplotlib | 3.11.2 | Python Software Foundation License | matplotlib 项目（matplotlib License，版权持有人与随附第三方组件声明见归档文本）· <https://matplotlib.org> |
| numpy | 2.3.5 | BSD License | numpy 项目（Copyright (c) 2005-2025 NumPy Developers，BSD-3-Clause 版权见归档文本）· <https://numpy.org> |
| pandas | 3.1.1 | BSD-3-Clause | pandas 项目（BSD 3-Clause 版权见归档文本）· <https://pandas.pydata.org/> |
| pdfminer.six | 20260107 | MIT | pdfminer.six 项目（Copyright (c) 2004-2016 Yusuke Shinyama，MIT 版权见归档文本）· <https://github.com/pdfminer/pdfminer.six> |
| pyright | 1.1.414 | MIT | pyright 项目（Copyright (c) 2021 Robert Craigie，MIT 版权见归档文本）· <https://github.com/RobertCraigie/pyright-python> |
| python-dateutil | 2.9.0.post0 | Dual License | dateutil 项目（Copyright 2017- Paul Ganssle 与 dateutil contributors，Apache-2.0 / BSD-3-Clause 双许可版权见归档文本）· <https://github.com/dateutil/dateutil> |
| requests | 2.34.2 | Apache-2.0 | requests 项目（Apache-2.0 版权见归档文本）· <https://requests.readthedocs.io> |
| ruff | 0.17.5 | MIT | ruff 项目（Copyright (c) 2022 Charles Marsh，MIT 版权见归档文本）· <https://github.com/astral-sh/ruff> |
| tqdm | 4.70.1 | MPL-2.0 AND MIT | tqdm 项目（Copyright (c) 2013 noamraph 及贡献者，MPL-2.0 / MIT 版权见归档文本）· <https://tqdm.github.io> |
| GitPython | 3.2.1 | BSD-3-Clause | GitPython 项目（Copyright (C) 2008, 2009 Michael Trier and contributors，BSD-3-Clause 版权见归档文本）· <https://github.com/gitpython-developers/GitPython> |
| akshare | 1.20.64 | MIT | akshare 项目（Copyright (c) 2019-2026 AKFamily，MIT 版权见归档文本）· <https://github.com/akfamily/akshare> |
| icecream | 2.2.0 | MIT | icecream 项目（Copyright 2018 Ansgar Grunseid，MIT 版权见归档文本）· <https://github.com/gruns/icecream> |
| pandas-stubs | 3.1.0.261029 | BSD-3-Clause | pandas-stubs 项目（Copyright (c) 2022, pandas，BSD-3-Clause 版权见归档文本）· <https://github.com/pandas-dev/pandas-stubs> |
| TA-Lib | 0.8.3 | BSD 2-Clause | TA-Lib 项目（BSD 2-Clause 版权见归档文本，文本未单列版权持有人）· <https://github.com/ta-lib/ta-lib-python> |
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
| chrono | 0.4.45 | MIT OR Apache-2.0 |
| chrono-tz | 0.10.4 | MIT OR Apache-2.0 |
| proc-macro2 | 1.0.107 | MIT OR Apache-2.0 |
| quote | 1.0.47 | MIT OR Apache-2.0 |
| syn | 3.0.10 | MIT OR Apache-2.0 |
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

本仓 `go.mod` 当前未声明第三方模块，Go 组件表为空；新增依赖后 `labs-license-audit go`（依赖 go-licenses，未安装时自动装到 GOBIN）自动补齐本表并归档到 `third_party/licenses/go/<模块路径>/`。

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
**(MIT OR Apache-2.0) AND Unicode-3.0（代码按 MIT、Unicode 数据按 Unicode-3.0 履行）**

| 组件 | 版本 | purl | sha256 |
| --- | --- | --- | --- |
| unicode-ident | 1.0.27 | pkg:cargo/unicode-ident@1.0.27 | a2c754d6c33795a1c324727428e5a7dedb5b06195f9890bdbcba760d3e246563 |

**Apache-2.0 OR MIT（按 MIT 履行）**

| 组件 | 版本 | purl | sha256 |
| --- | --- | --- | --- |
| autocfg | 1.5.1 | pkg:cargo/autocfg@1.5.1 | f2032f911046de80f0a198e0901378627c33f59ea0ac00e363d481118bd70a53 |
| pin-project-lite | 0.2.17 | pkg:cargo/pin-project-lite@0.2.17 | a89322df9ebe1c1578d689c92318e070967d1042b512afbe49518723f4e6d5cd |

**MIT（单一许可，按 MIT 履行）**

| 组件 | 版本 | purl | sha256 |
| --- | --- | --- | --- |
| phf | 0.12.1 | pkg:cargo/phf@0.12.1 | 913273894cec178f401a31ec4b656318d95473527be05c0752cc41cdc32be8b7 |
| phf_shared | 0.12.1 | pkg:cargo/phf_shared@0.12.1 | 06005508882fb681fd97892ecff4b7fd0fee13ef1aa569f8695dae7ab9099981 |
| slab | 0.4.12 | pkg:cargo/slab@0.4.12 | 0c790de23124f9ab44544d7ac05d60440adc586479ce501c1d6d7da3cd8c9cf5 |

**MIT OR Apache-2.0（按 MIT 履行）**

| 组件 | 版本 | purl | sha256 |
| --- | --- | --- | --- |
| android_system_properties | 0.1.6 | pkg:cargo/android_system_properties@0.1.6 | ae221649c9976a6f6c56ae1facf410f3ddb33cc661c4b7b61020a912d4237fbc |
| cfg-if | 1.0.5 | pkg:cargo/cfg-if@1.0.5 | 4e7648175b45a9a48536d676f68d918270699102aa8dab5496df06904c914600 |
| chrono | 0.4.45 | pkg:cargo/chrono@0.4.45 | 1aa79e62e7697b8e29b513a68abacf485adcd1fe8284a4316c5ae868e6633327 |
| chrono-tz | 0.10.4 | pkg:cargo/chrono-tz@0.10.4 | a6139a8597ed92cf816dfb33f5dd6cf0bb93a6adc938f11039f371bc5bcd26c3 |
| core-foundation-sys | 0.8.7 | pkg:cargo/core-foundation-sys@0.8.7 | 773648b94d0e5d620f64f280777445740e61fe701025087ec8b57f45c791888b |
| find-msvc-tools | 0.1.15 | pkg:cargo/find-msvc-tools@0.1.15 | 1c66915cc5391097de7a2b0b972e8505aa33c0df401fd3a6811dbdb32881ba48 |
| futures-core | 0.3.34 | pkg:cargo/futures-core@0.3.34 | 92d699e522242e69e3003b94ecc1f960f3a5e015aa7c5d7486e65ad01dd94f5e |
| futures-task | 0.3.34 | pkg:cargo/futures-task@0.3.34 | cd417de3d1d015fc3bfd2b1ea46dfc7bab72ef86f1cc7cc9c78e728b34a6d1fd |
| futures-util | 0.3.34 | pkg:cargo/futures-util@0.3.34 | 0d50a92467f8ba5dd6e3ee5d4bd04d73ab2e4e1c44474a0674821dfce14b79bc |
| iana-time-zone | 0.1.65 | pkg:cargo/iana-time-zone@0.1.65 | e31bc9ad994ba00e440a8aa5c9ef0ec67d5cb5e5cb0cc7f8b744a35b389cc470 |
| iana-time-zone-haiku | 0.1.2 | pkg:cargo/iana-time-zone-haiku@0.1.2 | f31827a206f56af32e590ba56d5d2d085f558508192593743f16b2306495269f |
| js-sys | 0.3.107 | pkg:cargo/js-sys@0.3.107 | 8dc09d2154098bbf4ef54eab6b117a3c24cbbffe94046b16ee6d6d4510584d3a |
| libc | 0.2.191 | pkg:cargo/libc@0.2.191 | 65cd87c9a6d60536580b316ad985726104730a5151c99845f2490428ef91240a |
| log | 0.4.35 | pkg:cargo/log@0.4.35 | 5d15f86d12da44cd8d4ec3c73984537eb7f4cadcb9776a575a0a8a05ca11005c |
| num-traits | 0.2.19 | pkg:cargo/num-traits@0.2.19 | 071dfc062690e90b734c0b2273ce72ad0ffa95f0c74596bc250dcfd960262841 |
| proc-macro2 | 1.0.107 | pkg:cargo/proc-macro2@1.0.107 | 985e7ec9bb745e6ce6535b544d84d6cd6f7ad8bd711c398938ae983b91a766d9 |
| quote | 1.0.47 | pkg:cargo/quote@1.0.47 | 1fbf4db142a473a8d80c26bbf18454ed458bf8d26c8219c331daecfdbd079001 |
| rustversion | 1.0.23 | pkg:cargo/rustversion@1.0.23 | cf54715a573b99ac80df0bc206da022bcd442c974952c7b9720069370852e21f |
| shlex | 2.0.1 | pkg:cargo/shlex@2.0.1 | f8fadd59c855ef2080decdef8ff161eb6661b86933c9d82e5ba29dc602a55aba |
| siphasher | 1.0.4 | pkg:cargo/siphasher@1.0.4 | 33f4fe9184a62d842c9ef383018f3306d8ba224fd9d836f56d7288308847c256 |
| wasm-bindgen | 0.2.130 | pkg:cargo/wasm-bindgen@0.2.130 | a0181c14ddd6c7b8b0b0132a5f1ea2f32be0d893cd3ea97b6e3b28886b8a3d1c |
| wasm-bindgen-macro | 0.2.130 | pkg:cargo/wasm-bindgen-macro@0.2.130 | 6e931a02a39abdbf66966fc35902b5ed58344750a70885bed4ebb3d8eaf28ed9 |
| wasm-bindgen-macro-support | 0.2.130 | pkg:cargo/wasm-bindgen-macro-support@0.2.130 | 2ca4b54280e455bd831e33a6b8e734baf432fe63fbc35c42ac14ce67a043a53a |
| wasm-bindgen-shared | 0.2.130 | pkg:cargo/wasm-bindgen-shared@0.2.130 | 3b1f9c3798725016c6ee5f2f57869ec0831e8bbc0ab0310a86e787e97f41389e |
| windows-core | 0.62.2 | pkg:cargo/windows-core@0.62.2 | b8e83a14d34d0623b51dce9581199302a221863196a1dde71a7663a4c2be9deb |
| windows-implement | 0.60.2 | pkg:cargo/windows-implement@0.60.2 | 053e2e040ab57b9dc951b72c264860db7eb3b0200ba345b4e4c3b14f67855ddf |
| windows-interface | 0.59.3 | pkg:cargo/windows-interface@0.59.3 | 3f316c4a2570ba26bbec722032c4099d8c8bc095efccdc15688708623367e358 |
| windows-link | 0.2.1 | pkg:cargo/windows-link@0.2.1 | f0805222e57f7521d6a62e36fa9163bc891acd422f971defe97d64e70d0a4fe5 |
| windows-result | 0.4.1 | pkg:cargo/windows-result@0.4.1 | 7781fa89eaf60850ac3d2da7af8e5242a5ea78d1a11c49bf2910bb5a73853eb5 |
| windows-strings | 0.5.1 | pkg:cargo/windows-strings@0.5.1 | 7837d08f69c77cf6b07689544538e017c1bfcf57e34b4c0ff58e6c2cd3b37091 |
| bumpalo | 3.20.4 | pkg:cargo/bumpalo@3.20.4 | 87a0cf66fd1eb2fb7b822cb78370d82303750809bc6ba855f3f58e517d3238db |
| cc | 1.11.2 | pkg:cargo/cc@1.11.2 | 33ef9e3e8154a45c7a95cff4c1299702106ad94062d7bb85fdc5d3a5afd91d45 |
| syn | 3.0.10 | pkg:cargo/syn@3.0.10 | 4ae9ccbea3a7b0b09443036490c8f34a8b1b760fd345e5c0dae0aac718faea79 |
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
5. Go：`labs-license-audit go` 刷新 `third_party/licenses/go/`（依赖 go-licenses，未安装会自动装到 GOBIN）；
6. Java：新增 maven 依赖须同步声明于 `pom.xml <dependencies>`，`labs-license-audit java` 从本机 m2 仓库提取 jar 内许可证并刷新 `third_party/licenses/java/`（如有）；
7. 各语言脚本新报的"缺失/待人工补录"项补齐后再发版；
8. 版本发布时，各语言产物随附 `THIRD-PARTY-NOTICES.md` 与本语言归档 `third_party/licenses/<lang>/`；仓库根 `THIRD-PARTY-NOTICES.md` 与 `third_party/licenses/` 完整归档随源码发布。

## 运行时获取的组件（非声明依赖）

`tzdata` 由 `panshi.data._tzdb` 在运行时从 PyPI 下载，不出现在构建期清单，因此上面的机器区段
不会收录它；记账在此，供安全问卷与 SBOM 补充。

| 项 | 内容 |
| --- | --- |
| 组件 | PyPI `tzdata` wheel（内含 IANA 时区库的 zic 产物） |
| 获取方式 | 运行时 `GET https://pypi.org/pypi/tzdata/json` 取版本与 sha256，再下载对应 wheel；仅在未设置 `PANSHI_TZDB_DIR` 的机器上发生 |
| 版本 | 缓存目录的 `current` 记 wheel 版本（如 `2026.6`），`iana` 记数据集版本（如 `2026f`） |
| 许可证 | wheel 的打包代码 Apache-2.0（Copyright (c) 2020 Paul Ganssle，2026 Stan Ulbrych）；tzdb 数据为 public domain |
| 本仓的分发行为 | 不分发该 wheel；只从其中取出 TZif 数据落到本机缓存，Apache-2.0 的分发义务（随附 LICENSE / NOTICE）不由本仓触发 |
| 托管部署 | 设置 `PANSHI_TZDB_DIR` 时全程不访问网络，数据由运维提供；本条目仍适用 |
| SBOM 对应 | 发布 SBOM 时需补一条 `pkg:pypi/tzdata@<current>`；版本以各部署机器的 `current` 为准，非固定值 |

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
- 数据来源：本机缓存（site-packages / conan 缓存 / cargo registry 源码缓存 / Go 模块缓存 / `~/.m2/repository`），全程离线，不访问网络；
- 产物：刷新本文件的围栏区段、把各组件许可证全文归档到 `third_party/licenses/<lang>/<name>-<version>/`（同一库只留最高版本，旧版本目录随刷新清理）、把机器无法确定的事项写入根 `THIRD-PARTY-TODO.md`（无待办自动删除）；
- 退出码：`0` 指定对象全部成功且无待办；`1` 存在缺失 / 待人工处理项或工具链错误（其余语言继续执行）；
- 补录：缺许可证全文时用 `python -m panshi.tool.license.audit.fetch <url> <落盘路径>` 从上游取回，GitHub 来源自动加代理前缀，落盘后按响应的 `Last-Modified` 对齐文件时间；
- 工具定位、边界与各语言扫描口径见源码仓库中的模块文档 `panshi/tool/license/audit/README.md`。
