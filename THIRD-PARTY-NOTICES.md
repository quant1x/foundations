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
| bzip2 | 1.0.8 | bzip2-1.0.6 | Julian Seward · <https://sourceware.org/bzip2/> |
| libcurl | 8.21.0 | curl | Daniel Stenberg 与贡献者 · <https://curl.se/> |
| minizip | 1.2.12 | Zlib | Gilles Vollant 与 zlib 贡献者 · <https://www.winimage.com/zLibDll/minizip.html> |
| openssl | 3.6.4 | Apache-2.0 | OpenSSL Project Authors · <https://www.openssl.org/> |
| rapidjson | 1.1.0 | MIT | THL A29 Limited (Tencent) · <https://rapidjson.org/> |
| zlib | 1.4 | Zlib | Jean-loup Gailly 与 Mark Adler · <https://zlib.net/> |
| xsimd | 14.3.0.4ed4186e | BSD-3-Clause | <https://github.com/xtensor-stack/xsimd> |
| csv2 | 0.2 | MIT | （Copyright (c) 2019 Pranav；Copyright (c) 2018 https://github.com/mandreyel/） · <https://github.com/p-ranav/csv2> |
| vincentlaucsb-csv-parser | 2.3.0 | MIT | （Copyright (c) 2017-2019 Vincent La） · <https://github.com/vincentlaucsb/csv-parser> |
<!--CPP_COMPONENTS_END-->

本仓 `conanfile.py` 声明的 C++ 运行时依赖见上表；`labs-license-audit cpp` 按 conan 缓存刷新本表并归档到 `third_party/licenses/cpp/<name>-<version>/`。

## Rust（直接依赖）

<!--RUST_DIRECT_START-->
| 组件 | 版本 | 许可证 |
| --- | --- | --- |
| proc-macro2 | 1.0.107 | MIT OR Apache-2.0 |
| quote | 1.0.47 | MIT OR Apache-2.0 |
| syn | 3.0.10 | MIT OR Apache-2.0 |
| jiff | 1.0.3 | Unlicense OR MIT |
| serde_json | 1.0.154 | MIT OR Apache-2.0 |
| sha2 | 0.11.2 | MIT OR Apache-2.0 |
| ureq | 3.5.2 | MIT OR Apache-2.0 |
| zip | 9.9.0 | MIT |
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
### (MIT OR Apache-2.0) AND Unicode-3.0（代码按 MIT、Unicode 数据按 Unicode-3.0 履行）

| 组件 | 版本 | purl | sha256 |
| --- | --- | --- | --- |
| unicode-ident | 1.0.27 | pkg:cargo/unicode-ident@1.0.27 | a2c754d6c33795a1c324727428e5a7dedb5b06195f9890bdbcba760d3e246563 |

### Apache-2.0 OR MIT（按 MIT 履行）

| 组件 | 版本 | purl | sha256 |
| --- | --- | --- | --- |
| const-oid | 0.10.3 | pkg:cargo/const-oid@0.10.3 | be95d4a884358a21a199689323c29e9256b4a1b315e22f183d155422041d3a9a |
| equivalent | 1.0.3 | pkg:cargo/equivalent@1.0.3 | 00d174d5400e5e8fd687ad1049e2f578285fa914201b1af7e8b112a4546bd826 |
| indexmap | 2.14.2 | pkg:cargo/indexmap@2.14.2 | cc4e190f5d26ca7051642629da2c52fc03bde85a03197c99408dcd291734c855 |
| portable-atomic | 1.15.0 | pkg:cargo/portable-atomic@1.15.0 | 05c8b63e8d9609db387f0324918f81d68fe27748f084ef092fb35954d0539a85 |
| portable-atomic-util | 0.2.8 | pkg:cargo/portable-atomic-util@0.2.8 | 10ab3eb7f3becc3a1cbc4f2c6f20267996cfc1a6467a873763411b136a122715 |
| zeroize | 1.9.2 | pkg:cargo/zeroize@1.9.2 | 85ccff8a4805aba1eaa4cd4afcd49f7557dd2cf5fd79ffc37f8959466effc5aa |
| zeroize_derive | 1.5.0 | pkg:cargo/zeroize_derive@1.5.0 | 3c50655cbb0fe3fc43170059e702f1ce5e19b84cec58dc87b037a09935c2f328 |

### MIT（单一许可，按 MIT 履行）

| 组件 | 版本 | purl | sha256 |
| --- | --- | --- | --- |
| bytes | 1.12.2 | pkg:cargo/bytes@1.12.2 | 776dfebd015e2d8732c684a2c71003674ccb49457b539b9e82151ba38e96dd7c |
| cfg_aliases | 0.2.2 | pkg:cargo/cfg_aliases@0.2.2 | f079e83a288787bcd14a6aea84cee5c87a67c5a3e660c30f557a3d24761b3527 |
| nix | 0.32.0 | pkg:cargo/nix@0.32.0 | 77730ed34f01f4990cb2ea67fec715ecebc6fab9a6396cf83c5529b13f581bdc |
| zmij | 1.0.23 | pkg:cargo/zmij@1.0.23 | 29666d0abbfad1e3dc4dcf6144730dd3a3ab225bbbdac83319345b1b44ccfc1b |
| zip | 9.9.0 | pkg:cargo/zip@9.9.0 | 07db37dec4a7c468df4723fba4cadb4822d1d0f10dbea367100b6a6881b2a9c9 |

### MIT OR Apache-2.0（按 MIT 履行）

| 组件 | 版本 | purl | sha256 |
| --- | --- | --- | --- |
| cfg-if | 1.0.5 | pkg:cargo/cfg-if@1.0.5 | 4e7648175b45a9a48536d676f68d918270699102aa8dab5496df06904c914600 |
| js-sys | 0.3.107 | pkg:cargo/js-sys@0.3.107 | 8dc09d2154098bbf4ef54eab6b117a3c24cbbffe94046b16ee6d6d4510584d3a |
| libc | 0.2.191 | pkg:cargo/libc@0.2.191 | 65cd87c9a6d60536580b316ad985726104730a5151c99845f2490428ef91240a |
| log | 0.4.35 | pkg:cargo/log@0.4.35 | 5d15f86d12da44cd8d4ec3c73984537eb7f4cadcb9776a575a0a8a05ca11005c |
| proc-macro2 | 1.0.107 | pkg:cargo/proc-macro2@1.0.107 | 985e7ec9bb745e6ce6535b544d84d6cd6f7ad8bd711c398938ae983b91a766d9 |
| quote | 1.0.47 | pkg:cargo/quote@1.0.47 | 1fbf4db142a473a8d80c26bbf18454ed458bf8d26c8219c331daecfdbd079001 |
| rustversion | 1.0.23 | pkg:cargo/rustversion@1.0.23 | cf54715a573b99ac80df0bc206da022bcd442c974952c7b9720069370852e21f |
| shlex | 2.0.1 | pkg:cargo/shlex@2.0.1 | f8fadd59c855ef2080decdef8ff161eb6661b86933c9d82e5ba29dc602a55aba |
| wasm-bindgen | 0.2.130 | pkg:cargo/wasm-bindgen@0.2.130 | a0181c14ddd6c7b8b0b0132a5f1ea2f32be0d893cd3ea97b6e3b28886b8a3d1c |
| wasm-bindgen-macro | 0.2.130 | pkg:cargo/wasm-bindgen-macro@0.2.130 | 6e931a02a39abdbf66966fc35902b5ed58344750a70885bed4ebb3d8eaf28ed9 |
| wasm-bindgen-macro-support | 0.2.130 | pkg:cargo/wasm-bindgen-macro-support@0.2.130 | 2ca4b54280e455bd831e33a6b8e734baf432fe63fbc35c42ac14ce67a043a53a |
| wasm-bindgen-shared | 0.2.130 | pkg:cargo/wasm-bindgen-shared@0.2.130 | 3b1f9c3798725016c6ee5f2f57869ec0831e8bbc0ab0310a86e787e97f41389e |
| windows-link | 0.2.1 | pkg:cargo/windows-link@0.2.1 | f0805222e57f7521d6a62e36fa9163bc891acd422f971defe97d64e70d0a4fe5 |
| base64 | 0.23.1 | pkg:cargo/base64@0.23.1 | ac07cdecf99051d9a5238b80f35af32cdeba5b336e55d957b318b50137e18da5 |
| bitflags | 2.13.2 | pkg:cargo/bitflags@2.13.2 | 3ded4057c258ba199e2d26386d3af3780957ecaee6c4ef4041c6b4b8b97c0b06 |
| block-buffer | 0.12.1 | pkg:cargo/block-buffer@0.12.1 | d2f6c7dbe95a6ed67ad9f18e57daf93a2f034c524b99fd2b76d18fdfeb6660aa |
| cpufeatures | 0.3.1 | pkg:cargo/cpufeatures@0.3.1 | 5ca28b0ae3115b884660db4118d803791fd6756b6e88f39c0f3f7859060d7566 |
| crypto-common | 0.2.2 | pkg:cargo/crypto-common@0.2.2 | ce6e4c961d6cd6c9a86db418387425e8bdeaf05b3c8bc1411e6dca4c252f1453 |
| digest | 0.11.3 | pkg:cargo/digest@0.11.3 | f1dd6dbb5841937940781866fa1281a1ff7bd3bf827091440879f9994983d5c2 |
| flate2 | 1.1.11 | pkg:cargo/flate2@1.1.11 | 626d4928326b646e70f65ed36fc7cf9f206bdb68a0019ee7c6b4709da4e084c4 |
| getrandom | 0.4.3 | pkg:cargo/getrandom@0.4.3 | 300e883d756b2e4ec94e02791f39b04b522276138852cfc41d9fb7e904106099 |
| http | 1.5.0 | pkg:cargo/http@1.5.0 | 918d3568bebf352712bc2ef3d46a8bcf1a75b373be6539de198e9105cbbf9ce0 |
| httparse | 1.10.1 | pkg:cargo/httparse@1.10.1 | 6dbf3de79e51f3d586ab4cb9d5c3e2c14aa28ed23d180cf89b4df0454a69cc87 |
| hybrid-array | 0.4.15 | pkg:cargo/hybrid-array@0.4.15 | 27f864f10dfb56725ce5ce5472bc52252c8f93a4ab86327122cebf62c5f59a17 |
| itoa | 1.0.19 | pkg:cargo/itoa@1.0.19 | 3bd1574e617a9a6c1f8f8181bd7e841e1f20e4277607ef28945765188d6284d4 |
| once_cell | 1.21.4 | pkg:cargo/once_cell@1.21.4 | 9f7c3e4beb33f85d45ae3e3a1792185706c8e16d043238c593331cc7cd313b50 |
| percent-encoding | 2.3.2 | pkg:cargo/percent-encoding@2.3.2 | 9b4f627cb1b25917193a259e49bdad08f671f8d9708acfd5fe0a8c1455d87220 |
| rustls-pki-types | 1.16.0 | pkg:cargo/rustls-pki-types@1.16.0 | 102f35f7de7b06d8c61f1cff6592f5253e0dea431c74867aad5dfd70f44663fb |
| serde | 1.0.229 | pkg:cargo/serde@1.0.229 | 4148590afebada386688f18773da617792bf2ef03ffc1e4cbd2b1d45b023e0ba |
| serde_core | 1.0.229 | pkg:cargo/serde_core@1.0.229 | 67dca2c9c51e58a4791a4b1ed58308b39c64224d349a935ab5039aa360942a48 |
| serde_derive | 1.0.229 | pkg:cargo/serde_derive@1.0.229 | e7a5d71263a5a7d47b41f6b3f06ba276f10cc18b0931f1799f710578e2309348 |
| serde_json | 1.0.154 | pkg:cargo/serde_json@1.0.154 | e7e9cc8b1b85264074fbcc02a88680c4096b1e47df8f739dceb03bf482f04bd6 |
| typed-path | 0.13.0 | pkg:cargo/typed-path@0.13.0 | 9ce898823d8cd0f028662d2f349694b1af0a5cc9be83f1d213a00d3147445e1e |
| typenum | 1.20.1 | pkg:cargo/typenum@1.20.1 | b6f5e870be6c3b371b77fe0ee0bafb859fa4964b4404c27de1d380043c4dda20 |
| ureq | 3.5.2 | pkg:cargo/ureq@3.5.2 | 3ac5cecf619ca81f66a96482db09687c9f7465af65f4300a8c30cca05bd5a59d |
| ureq-proto | 0.7.1 | pkg:cargo/ureq-proto@0.7.1 | 622dce33c252115466d83f63e9744a18f12b4406aae51a01c15ad8fcf1185eb3 |
| utf8-zero | 0.8.1 | pkg:cargo/utf8-zero@0.8.1 | b8c0a043c9540bae7c578c88f91dda8bd82e59ae27c21baca69c8b191aaf5a6e |
| windows-sys | 0.61.2 | pkg:cargo/windows-sys@0.61.2 | ae137229bcbd6cdf0f7b80a31df61766145077ddf49416a728b02cb3921ff3fc |
| windows-targets | 0.52.6 | pkg:cargo/windows-targets@0.52.6 | 9b724f72796e036ab90c1021d4780d4d3d648aca59e491e6b98e725b84e99973 |
| windows_aarch64_gnullvm | 0.52.6 | pkg:cargo/windows_aarch64_gnullvm@0.52.6 | 32a4622180e7a0ec044bb555404c800bc9fd9ec262ec147edd5989ccd0c02cd3 |
| windows_aarch64_msvc | 0.52.6 | pkg:cargo/windows_aarch64_msvc@0.52.6 | 09ec2a7bb152e2252b53fa7803150007879548bc709c039df7627cabbd05d469 |
| windows_i686_gnu | 0.52.6 | pkg:cargo/windows_i686_gnu@0.52.6 | 8e9b5ad5ab802e97eb8e295ac6720e509ee4c243f69d781394014ebfe8bbfa0b |
| windows_i686_gnullvm | 0.52.6 | pkg:cargo/windows_i686_gnullvm@0.52.6 | 0eee52d38c090b3caa76c563b86c3a4bd71ef1a819287c19d586d7334ae8ed66 |
| windows_i686_msvc | 0.52.6 | pkg:cargo/windows_i686_msvc@0.52.6 | 240948bc05c5e7c6dabba28bf89d89ffce3e303022809e73deaefe4f6ec56c66 |
| windows_x86_64_gnu | 0.52.6 | pkg:cargo/windows_x86_64_gnu@0.52.6 | 147a5c80aabfbf0c7d901cb5895d1de30ef2907eb21fbbab29ca94c5b08b1a78 |
| windows_x86_64_gnullvm | 0.52.6 | pkg:cargo/windows_x86_64_gnullvm@0.52.6 | 24d5b23dc417412679681396f2b49f3de8c1473deb516bd34410872eff51ed0d |
| windows_x86_64_msvc | 0.52.6 | pkg:cargo/windows_x86_64_msvc@0.52.6 | 589f6da84c646204747d1270a2a5661ea66ed1cced2631d546fdfb155959f9ec |
| bumpalo | 3.20.4 | pkg:cargo/bumpalo@3.20.4 | 87a0cf66fd1eb2fb7b822cb78370d82303750809bc6ba855f3f58e517d3238db |
| cc | 1.12.0 | pkg:cargo/cc@1.12.0 | 95e45cf2980b2d467be49a9ed942c9179b701063a7ca3d037de7ee9bd67f8d66 |
| crc32fast | 1.5.6 | pkg:cargo/crc32fast@1.5.6 | fd9ae8fcb3ea71b0b26338b4ffb13006bb175de8fd07921089a906ce7e5e6945 |
| find-msvc-tools | 0.1.16 | pkg:cargo/find-msvc-tools@0.1.16 | 3e44f110d1777dc6559a51e7d45083945ded4f1bf3305494350f693b6d20b9c8 |
| hashbrown | 0.17.2 | pkg:cargo/hashbrown@0.17.2 | 735eaa21a6a5ffb2e84362faaeb90c05ba8e19797ca30428478cb6ea3a4921bc |
| sha2 | 0.11.2 | pkg:cargo/sha2@0.11.2 | 5b0e5c7d67bc53f435386b2130fdc900488c5703770f6d8a4633060e34288a27 |
| syn | 3.0.10 | pkg:cargo/syn@3.0.10 | 4ae9ccbea3a7b0b09443036490c8f34a8b1b760fd345e5c0dae0aac718faea79 |

### Apache-2.0 AND ISC（两者同时适用，同时履行）

| 组件 | 版本 | purl | sha256 |
| --- | --- | --- | --- |
| ring | 0.17.14 | pkg:cargo/ring@0.17.14 | a4689e6c2294d81e88dc6261c768b63bc4fcdb852be6d1352498b114f61383b7 |

### Apache-2.0 OR ISC OR MIT（按 MIT 履行）

| 组件 | 版本 | purl | sha256 |
| --- | --- | --- | --- |
| rustls | 0.23.46 | pkg:cargo/rustls@0.23.46 | 48e13bd8c0e9365c43cfa5c9e8f9ad49d3c8444926c9aac819e0e4dc503c8fdf |

### Apache-2.0 WITH LLVM-exception OR Apache-2.0 OR MIT（按 MIT 履行）

| 组件 | 版本 | purl | sha256 |
| --- | --- | --- | --- |
| wasi | 0.11.1+wasi-snapshot-preview1 | pkg:cargo/wasi@0.11.1+wasi-snapshot-preview1 | ccf3ec651a847eb01de73ccad15eb7d99f80485de043efb2f370cd654f4ea44b |

### BSD-3-Clause（单一许可，保留版权与免责声明）

| 组件 | 版本 | purl | sha256 |
| --- | --- | --- | --- |
| subtle | 2.6.1 | pkg:cargo/subtle@2.6.1 | 13c2bddecc57b384dee18652358fb23172facb8a2c51ccc10d74c157bdea3292 |

### CC0-1.0 OR MIT-0 OR Apache-2.0（按 MIT-0 履行）

| 组件 | 版本 | purl | sha256 |
| --- | --- | --- | --- |
| constant_time_eq | 0.6.2 | pkg:cargo/constant_time_eq@0.6.2 | 144e7f1de087984240b7816d47f698b414979faa6f40839c5b86d6bd47db57b7 |

### CDLA-Permissive-2.0（单一许可，按原条款履行）

| 组件 | 版本 | purl | sha256 |
| --- | --- | --- | --- |
| webpki-roots | 1.0.12 | pkg:cargo/webpki-roots@1.0.12 | 7265c9301c16a8711c992c2d8da90ee77ef54b1ed51482d6dfeb00dc756b1297 |

### ISC（单一许可，按 ISC 履行）

| 组件 | 版本 | purl | sha256 |
| --- | --- | --- | --- |
| rustls-webpki | 0.103.17 | pkg:cargo/rustls-webpki@0.103.17 | e3a0760a887c14823fca5a1c970b01d47c328c696c0c64829d1df50e8f853fd5 |
| untrusted | 0.9.0 | pkg:cargo/untrusted@0.9.0 | 8ecb6da28b8a351d773b68d5825ac39017e680750f980f3a1a85cd8dd28a47c1 |

### MIT OR Apache-2.0 OR LGPL-2.1-or-later（按 MIT 履行，不触发 LGPL 条件）

| 组件 | 版本 | purl | sha256 |
| --- | --- | --- | --- |
| r-efi | 6.0.0 | pkg:cargo/r-efi@6.0.0 | f8dcc9c7d52a811697d2151c701e0d08956f92b0e24136cf4cf27b57a6a0d9bf |

### Unlicense OR MIT（按 MIT 履行）

| 组件 | 版本 | purl | sha256 |
| --- | --- | --- | --- |
| memchr | 2.8.3 | pkg:cargo/memchr@2.8.3 | cf8baf1c55e62ffcace7a9f06f4bd9cd3f0c4beb022d3b367256b91b87513d98 |
| jiff | 1.0.3 | pkg:cargo/jiff@1.0.3 | 107f2e89536b6818514025f6787b0d94d819e54fe3b40365275fc753de485b3f |
| jiff-core | 1.0.2 | pkg:cargo/jiff-core@1.0.2 | d44c923edf2bf456a982253f1a9ee1f6e89e421dffd0065d9b9a581da0def58f |
| jiff-static | 1.0.3 | pkg:cargo/jiff-static@1.0.3 | 4996f71e569e3a3e32b925c28ef8f0027dc30bb1d594b33eeda409eea185f5c8 |

### Zlib（单一许可，按 Zlib 履行）

| 组件 | 版本 | purl | sha256 |
| --- | --- | --- | --- |
| zlib-rs | 0.6.9 | pkg:cargo/zlib-rs@0.6.9 | aa76918995d776d9dd34d371030be228d021137449771493d56e29f77e4148ac |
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

## 运行时获取的组件（非声明依赖）

`tzdata` 由 `panshi.data.tzdb` 在运行时从 PyPI 下载，不出现在构建期清单，因此上面的机器区段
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
- 数据来源：本机缓存（site-packages / conan 缓存 / cargo registry 源码缓存 / Go 模块缓存 / `~/.m2/repository`），Go 缺源码时从 pkg.go.dev，Python/C++/Java 缺许可证文本时、Rust 缺缓存时（下载 `.crate` 经 sha256 校验后仍无文本）取 SPDX 官方文本，其余全程离线；
- 产物：刷新本文件的围栏区段、把各组件许可证全文归档到 `third_party/licenses/<lang>/<name>-<version>/`（同一库只留最高版本，旧版本目录随刷新清理）、把机器无法确定的事项写入根 `THIRD-PARTY-TODO.md`（无待办自动删除）；
- 退出码：`0` 指定对象全部成功且无待办；`1` 存在缺失 / 待人工处理项或工具链错误（其余语言继续执行）；
- 补录：缺许可证全文时用 `python -m panshi.tool.license.audit.fetch <url> <落盘路径>` 从上游取回，GitHub 来源自动加代理前缀，落盘后按响应的 `Last-Modified` 对齐文件时间；
- 工具定位、边界与各语言扫描口径见源码仓库中的模块文档 `panshi/tool/license/audit/README.md`。
