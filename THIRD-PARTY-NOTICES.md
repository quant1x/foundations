# 第三方组件声明（Third-Party Notices）

本文件列出来自第三方的组件及其许可证，按各许可证要求随产物分发并归档。
项目本体版权与许可见仓库根 `LICENSE`；许可证全文归档于
`third_party/licenses/<语言>/<组件>-<版本>/`。

## 文档结构与维护边界

带围栏注释（`<!--…_START-->` ~ `<!--…_END-->`）的区段由 `labs-license-audit` 按锁文件与
工具链元数据自动全量重建；围栏之外的内容一律人工维护。

**机器生成区段**（勿手抄、勿手改，重跑即全量重建）：下方各语言组件表与 Rust 依赖闭包，
对应命令为 `labs-license-audit <语言>`。

**人工维护内容**（工具原样保留）：围栏外的正文（本头部、各小节导语与表外注记、归档目录、
更新流程）；机器区段内的人工程 —— 组件表「版权 / 主页」列按组件名从旧文件继承、Rust 闭包
分组标题的履行注文按许可证表达式继承。新增组件或新表达式组若缺人工内容，该格留空并在根
`THIRD-PARTY-TODO.md` 记待办，绝不编造。

## Python

<!--PYTHON_COMPONENTS_START-->
| 组件 | 版本 | 许可证 | 版权 / 主页 |
|---|---|---|---|
| PyYAML | 6.0.2 | MIT | PyYAML 项目（Copyright (c) 2017-2021 Ingy döt Net；2006-2016 Kirill Simonov，MIT 版权见归档文本）· https://pyyaml.org/ |
| holidays | 0.108 | MIT | holidays 项目（Copyright (c) Vacanza Team and individual contributors；2017-2023 dr-prodigy；2014-2017 ryanss，MIT 版权见归档文本）· https://github.com/vacanza/holidays |
| loguru | 0.7.3 | MIT License | loguru 项目（Copyright (c) 2017，MIT 版权见归档文本）· https://github.com/Delgan/loguru |
| matplotlib | 3.11.2 | Python Software Foundation License | matplotlib 项目（matplotlib License，版权持有人与随附第三方组件声明见归档文本）· https://matplotlib.org |
| numpy | 2.3.5 | BSD License | numpy 项目（Copyright (c) 2005-2025 NumPy Developers，BSD-3-Clause 版权见归档文本）· https://numpy.org |
| pandas | 3.1.1 | BSD-3-Clause | pandas 项目（BSD 3-Clause 版权见归档文本）· https://pandas.pydata.org/ |
| pdfminer.six | 20260107 | MIT | pdfminer.six 项目（Copyright (c) 2004-2016 Yusuke Shinyama，MIT 版权见归档文本）· https://github.com/pdfminer/pdfminer.six |
| pyright | 1.1.414 | MIT | pyright 项目（Copyright (c) 2021 Robert Craigie，MIT 版权见归档文本）· https://github.com/RobertCraigie/pyright-python |
| python-dateutil | 2.9.0.post0 | Dual License | dateutil 项目（Copyright 2017- Paul Ganssle 与 dateutil contributors，Apache-2.0 / BSD-3-Clause 双许可版权见归档文本）· https://github.com/dateutil/dateutil |
| requests | 2.34.2 | Apache-2.0 | requests 项目（Apache-2.0 版权见归档文本）· https://requests.readthedocs.io |
| ruff | 0.17.5 | MIT | ruff 项目（Copyright (c) 2022 Charles Marsh，MIT 版权见归档文本）· https://github.com/astral-sh/ruff |
| tqdm | 4.70.1 | MPL-2.0 AND MIT | tqdm 项目（Copyright (c) 2013 noamraph 及贡献者，MPL-2.0 / MIT 版权见归档文本）· https://tqdm.github.io |
| GitPython | 3.2.1 | BSD-3-Clause | GitPython 项目（Copyright (C) 2008, 2009 Michael Trier and contributors，BSD-3-Clause 版权见归档文本）· https://github.com/gitpython-developers/GitPython |
| akshare | 1.20.64 | MIT | akshare 项目（Copyright (c) 2019-2026 AKFamily，MIT 版权见归档文本）· https://github.com/akfamily/akshare |
| icecream | 2.2.0 | MIT | icecream 项目（Copyright 2018 Ansgar Grunseid，MIT 版权见归档文本）· https://github.com/gruns/icecream |
| pandas-stubs | 3.1.0.261029 | BSD-3-Clause | pandas-stubs 项目（Copyright (c) 2022, pandas，BSD-3-Clause 版权见归档文本）· https://github.com/pandas-dev/pandas-stubs |
| TA-Lib | 0.8.3 | BSD 2-Clause | TA-Lib 项目（BSD 2-Clause 版权见归档文本，文本未单列版权持有人）· https://github.com/ta-lib/ta-lib-python |
<!--PYTHON_COMPONENTS_END-->

## C++（Conan）

<!--CPP_COMPONENTS_START-->
| 组件 | 版本 | 许可证 | 版权 / 主页 |
|---|---|---|---|
<!--CPP_COMPONENTS_END-->

## Rust 直接依赖

<!--RUST_DIRECT_START-->
| 组件 | 版本 | 许可证 |
|---|---|---|
| chrono | 0.4.45 | MIT OR Apache-2.0 |
| chrono-tz | 0.10.4 | MIT OR Apache-2.0 |
| proc-macro2 | 1.0.107 | MIT OR Apache-2.0 |
| quote | 1.0.47 | MIT OR Apache-2.0 |
| syn | 2.0.119 | MIT OR Apache-2.0 |
<!--RUST_DIRECT_END-->

## Rust 依赖闭包（Cargo.lock）

按许可证表达式分组，每行含 purl 与 sha256，可对接 SBOM / Dependency-Track。

<!--RUST_CLOSURE_START-->
**(MIT OR Apache-2.0) AND Unicode-3.0（代码按 MIT、Unicode 数据按 Unicode-3.0 履行）**

| 组件 | 版本 | purl | sha256 |
|---|---|---|---|
| unicode-ident | 1.0.27 | pkg:cargo/unicode-ident@1.0.27 | a2c754d6c33795a1c324727428e5a7dedb5b06195f9890bdbcba760d3e246563 |

**Apache-2.0 OR MIT（按 MIT 履行）**

| 组件 | 版本 | purl | sha256 |
|---|---|---|---|
| autocfg | 1.5.1 | pkg:cargo/autocfg@1.5.1 | f2032f911046de80f0a198e0901378627c33f59ea0ac00e363d481118bd70a53 |
| pin-project-lite | 0.2.17 | pkg:cargo/pin-project-lite@0.2.17 | a89322df9ebe1c1578d689c92318e070967d1042b512afbe49518723f4e6d5cd |

**MIT（单一许可，按 MIT 履行）**

| 组件 | 版本 | purl | sha256 |
|---|---|---|---|
| phf | 0.12.1 | pkg:cargo/phf@0.12.1 | 913273894cec178f401a31ec4b656318d95473527be05c0752cc41cdc32be8b7 |
| phf_shared | 0.12.1 | pkg:cargo/phf_shared@0.12.1 | 06005508882fb681fd97892ecff4b7fd0fee13ef1aa569f8695dae7ab9099981 |
| slab | 0.4.12 | pkg:cargo/slab@0.4.12 | 0c790de23124f9ab44544d7ac05d60440adc586479ce501c1d6d7da3cd8c9cf5 |

**MIT OR Apache-2.0（按 MIT 履行）**

| 组件 | 版本 | purl | sha256 |
|---|---|---|---|
| android_system_properties | 0.1.6 | pkg:cargo/android_system_properties@0.1.6 | ae221649c9976a6f6c56ae1facf410f3ddb33cc661c4b7b61020a912d4237fbc |
| bumpalo | 3.20.3 | pkg:cargo/bumpalo@3.20.3 | 72f5acc6cb2ba439de613abc23857ec3d78374d8ed5ac84e9d11336e87da8649 |
| cc | 1.10.0 | pkg:cargo/cc@1.10.0 | 86e055fa6e3e40ad6187ba25b6855eeb635d5271f8e0f0e1e9a5826b8d75bea0 |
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
| syn | 2.0.119 | pkg:cargo/syn@2.0.119 | 872831b642d1a07999a962a351ed35b955ea2cfc8f3862091e2a240a84f17297 |
| syn | 3.0.9 | pkg:cargo/syn@3.0.9 | d78c8dee4c7bf0e14673097256fed6142ce9d3b85a408189d07482442145823b |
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
<!--RUST_CLOSURE_END-->

## Go

<!--GO_COMPONENTS_START-->
| 组件 | 版本 | 许可证 | 版权 / 主页 |
|---|---|---|---|
<!--GO_COMPONENTS_END-->

## Java

<!--JAVA_COMPONENTS_START-->
| 组件 | 版本 | 许可证 | 版权 / 主页 |
|---|---|---|---|
<!--JAVA_COMPONENTS_END-->

## 归档与更新

- 许可证全文：`third_party/licenses/<语言>/<组件>-<版本>/`；
- 刷新（仓库根执行）：`labs-license-audit`（不带语言 = 全部语言）；某语言扫描失败时其区段保持原样；
- 待办：根 `THIRD-PARTY-TODO.md`（无待办自动删除），发布前必须清零。
