# header — 仓库源码版权/许可证头部统一写头工具

> **panshi.tool 的子工具**（模块目录 `panshi/tool/license/header/`，随 panshi 一并分发）。
>
> 对仓库内 Python / C++ / Rust / Go / Zig / Java / JavaScript / TypeScript / HTML / CSS /
> Vue 源码文件在顶部**统一写入**版权行与 SPDX 许可证行头部，**幂等**：已含目标头部的
> 文件自动跳过，旧版权头部自动识别替换。适用于以 `MIT`（或任意 SPDX
> 表达式）授权的仓库整仓铺头。

行注释语言（Python / C++ / Rust / Go / Zig / Java / JavaScript / TypeScript）：

```
# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT
```

成对闭合块注释语言（HTML / CSS / Vue，开符、两行要素、闭符共四行，块内不重复注释符）：

```
<!--
  Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
  SPDX-License-Identifier: MIT
-->
```

```
/*
  Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
  SPDX-License-Identifier: MIT
*/
```

## 设计要点：必要信息真实可溯，无内置默认

目标头部两行中，**版权持有人**与 **SPDX 表达式**为必要信息（copyright 模板
`<prefix> <year> <holder>` 的必填变量）。工具**不内置任何默认许可证/持有人**——
不再由组织猜测默认值，缺什么就报错并引导在哪个文件补什么：

1. **持有人与 SPDX 必须来自仓库根标准项目配置**，按序检索 `pyproject.toml` →
   `Cargo.toml` → `pom.xml`，取**第一处能提供 SPDX 表达式**的文件；持有人取该
   文件作者/开发者字段。多语言单仓命中其一即可；
2. 存在标准配置但均未提供 SPDX（如 `pyproject.toml` 仍是老式
   `license = { file = "LICENSE" }`）→ 报错并**逐文件列出缺失原因**与补全示例；
3. 提供了 SPDX 但缺作者/开发者字段 → 报错引导补作者；
4. 三类标准配置**都不存在**（纯 C++ / 纯 Go 等无元数据项目）→ 元数据才必须由仓库根
   `license-header.toml` 的 `[copyright]` / `[license]` 段提供。

> `license-header.toml` 有两段互不依赖的用途：`[ignore].paths` 是**忽略清单，始终生效**
> （见[忽略清单](#忽略清单ignorepaths)）；`[copyright]` / `[license]` 只在上面第 4 条成立
> 时才必需 —— 该文件常常只写 `[ignore]`，元数据仍来自 `pyproject.toml` 等标准配置。

> 本仓：`pyproject.toml`（PEP 639 表达式）与 `Cargo.toml` 均已声明 `MIT` 与
> `Quant1X <wangfengxy@sina.cn>`，实际采集 **第一位的 `pyproject.toml`**；
> 其余语言配置的元数据供单语言场景解析与一致性校验。

各标准配置的键位见下文[配置参考](#配置参考)。

## 安装与运行

随 panshi 安装（`pip install -e .` / `pip install .`），获得两种等价入口：

| 入口 | 说明 |
| --- | --- |
| `python -m panshi.tool.license.header` | 模块入口（安装后；源码树内从仓库根同样可用） |
| `labs-license-header` | console script 命令入口 |

**默认根 = 当前工作目录**，请在**仓库根**执行；仅处理支持扩展名的源码文件
（见[支持的源码语言](#支持的源码语言)）。

## 用法

```text
labs-license-header                           # 写头: 仓库根全部支持的源码
labs-license-header <path>...                 # 只处理指定文件或目录
labs-license-header --dry-run                 # 只预览将发生的改动, 不落盘 (-n)
labs-license-header --check                   # 检查模式: 缺头文件列名, 有缺则退出码 1
labs-license-header --year 2026               # 覆盖版权行年份 (默认 2026)
labs-license-header info                      # 输出版权头必要信息 (纯文本, 无警告)
```

### 子命令 `info`

展示当前采集到的必要信息与最终将写入的两行，便于先确认再铺头：

```text
[采集] 项目配置解析出的必要信息 (来源: <仓库根>/pyproject.toml)
  版权持有人 : Quant1X <wangfengxy@sina.cn>
  SPDX 标识  : MIT

[实施] 写入文件头部时将生成的行 (示例年份 2026)
  版权行  : Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
  SPDX 行 : SPDX-License-Identifier: MIT
```

`[采集]` 列出**来自项目配置**的素材与来源文件；`[实施]` 是把模板代入实际年份/持有人后
将真实写入的两行，与版权模板同构、一眼对应。信息缺失/非法时以 `[config]` 前缀报错
并退出码 2（文本示例见[报错与退出码](#退出码)）。

## 支持的源码语言

| 语言 | 扩展名 | 注释符 | 头部语义要点 |
| --- | --- | --- | --- |
| python | `.py` | `#` | 头部含 PEP 263 编码声明行并置于最前（已有编码声明则保持其原位，仅补其后的版权/SPDX 行）；shebang 仅允许位于第 1 行 |
| c++ | `.c` `.cc` `.cpp` `.h` `.hpp` | `//` | 头部直接位于文件最前 |
| rust | `.rs` | `//` | `//!` 模块文档、`#![...]` 内部属性允许被头部行注释前置 |
| go | `.go` | `//` | 平台分文件的 `//go:build` 构建约束允许被头部行注释与空行前置 |
| zig | `.zig` | `//` | `//!` 容器级文档注释允许被头部行注释前置；构建缓存与产物目录（`.zig-cache`、`zig-out`）不遍历 |
| java | `.java` | `//` | 头部直接位于文件最前 |
| javascript | `.js` `.mjs` `.cjs` `.jsx` | `//` | 头部直接位于文件最前（ESM/CommonJS/JSX 同为行注释） |
| typescript | `.ts` `.mts` `.cts` `.tsx` | `//` | 头部直接位于文件最前（含 `.d.ts` 声明文件） |
| html | `.html` `.htm` | `<!--` / `-->` | 头部为成对闭合的**四行块注释**（开符 / 缩进两行要素 / 闭符），块内两行不重复注释符；有 `<!DOCTYPE ...>` 时头部置于其下（`split_prefix`）；旧头部兼容逐行闭合的 `<!-- ... -->` |
| css | `.css` | `/*` / `*/` | 与 html 同构的四行块注释（继承 `HtmlHandler` 复用同一流程，仅换注释符与扩展名）；有 `@charset ...;` 时头部置于其下（`split_prefix`，CSS 规范要求该规则前不得有任何字符，含注释） |
| vue | `.vue` | `<!--` / `-->` | 顶层三段式（`<template>`/`<script>`/`<style>`）之外 `#`、`//` 等行注释符不是合法注释，头部语法与 html 完全相同（继承 `HtmlHandler`），仅扩展名不同 |

语言差异经五个契约点表达：注释符与扩展名（`comment` / `extensions`）、须置顶行
（`split_prefix`）、旧头部注释段边界（`comment_block_end`）、幂等判定
（`has_target_header`）、头部行构建（`header_lines`），便于后续平铺为各语言的
独立实现（见 `handlers/`）。

## 幂等、旧头部替换与文本保真

- **幂等**：文本已含「当前年份版权行 + SPDX 行」（python 还需头部含编码声明）
  即跳过，不会重复叠加；
- **旧头部识别**：文件最前**紧邻的连续注释段**中任一行命中
  `Copyright` / `SPDX-License-Identifier` / `Licensed under` 即整段删除并吞掉段后
  空行。**空行即段界**——`//go:build`、`//!` 模块文档等非版权注释在旧头部之后以
  空行分隔，不会被误删；
- **空文件**：0 字节（或只有 UTF-8 BOM）的源码文件按「无头部」处理，写入头部并以
  该文件自身的行结束符收尾；写模式与 `--check` 同一口径，不会出现「跳过却报缺失」——
  统一版权头不留空文件缺口；
- **文本保真**：文件原有 EOL（`\r\n` / `\n`）与结尾换行保留；UTF-8 BOM 处理时
  剥离、写回时原样保留；非 UTF-8 文本跳过并计 `error`。

## 遍历范围

- 只处理上表支持扩展名且非排除的文件；参数可指定文件或目录，缺省为仓库根全部；
- 目录剪枝：构建产物 / 虚拟环境 / 第三方等（`.git`、`.venv`、`venv`、
  `.cargo`、`node_modules`、`__pycache__`、`target`、`dist`、`build*`、
  `cmake-build*`、`.zig-cache`、`zig-out`、`*.egg-info` 等）；
- 非源码目录：`docs` 与 `temp`，**不论在哪一级**都不写头、不参与 `--check` ——
  `docs/` 里的文件常是外部原文或资料，`temp/` 是仓库垃圾站（见
  [CONTRIBUTING.md](../../../../CONTRIBUTING.md) §3.5、§6.5）；
- vendor 引入的源码整枝跳过（判定见 [`vendored.py`](../../vendored.py)）：目录名为
  `third_party` / `3rdparty` / `vendor` / `vendored` / `external` / `extern`
  （连字符、下划线、大小写变体都算），或目录内含 `.git`（submodule、整仓 clone）。
  这类源码的版权头归上游，写头与 `--check` 都不碰它；
- **忽略清单**：`license-header.toml` 的 `[ignore].paths` 命中的文件跳过（覆盖目录写
  `<dir>/**`），见[忽略清单](#忽略清单ignorepaths)；忽略优先于下方的点名强制；
- **强制**：显式点名的文件与目录一律照常处理（`labs-license-header docs/api/x.py`、
  `labs-license-header temp/`），上述排除只作用于自动遍历；
- 生成文件例外：`_version.py`（setuptools-scm 每次构建重写，不纳入写头与 `--check`）。

## 配置参考

各配置文件声明 SPDX 与持有人的字段：

| 配置文件 | SPDX 字段 | 持有人字段 |
| --- | --- | --- |
| `pyproject.toml` | `[project].license = "<SPDX>"`（字符串即表达式，PEP 639）；`license-files = ["LICENSE"]` 收录许可证文本 | `[project].authors[0]`（`name`/`email`） |
| `Cargo.toml` | `[package].license = "<SPDX>"`；整仓共用可写 `[workspace.package]` + `license.workspace = true` | `[package].authors[0]` |
| `pom.xml` | `<licenses><license><name>`——常见许可证全名自动映射 SPDX id，形似 SPDX id 的字符串直用 | `<developers><developer>`：`<name>` 必填，`<email>` 可选（无 email 回退仅姓名） |
| `license-header.toml` | `[license].spdx = "<SPDX>"` | `[copyright].holder = "Name <email>"`；另可选 `[copyright].prefix`；`[ignore].paths` 始终读取 |

`license-header.toml` 的 `[copyright]` / `[license]` 段仅在仓库根三类标准配置全不存在时兜底，
此时 `holder` 与 `spdx` 均不可缺省；有标准配置时这两项可以省略，文件只留 `[ignore]` 即可：

```toml
[copyright]                 # 可选: 三类标准配置全无时才必需
holder = "Quant1X <wangfengxy@sina.cn>"

[license]
spdx = "MIT"

[ignore]                    # 可选: 与上面两段无关, 始终生效
paths = ["mpr/3rd/**"]
```

## 忽略清单（`[ignore].paths`）

vendor 进来的第三方源码（header-only 单文件库、被本地调整过的上游文件）不能改版权，
用**忽略清单**排除。与上面两个段不同，`[ignore]` **始终读取** —— 只要仓库根有
`license-header.toml` 就生效，与头部要素取自哪个配置文件无关：

```toml
[ignore]
paths = [
  "mpr/3rd/**",              # 目录连同其下所有文件
  "mpr/data/stb_image.h",    # 单个文件
  "**/*.inc",                # 任意层级的同扩展名文件
]
```

- **匹配规则：锚定仓库根的 glob，`**` 为 globstar（匹配零到多段）** —— 与 Python 3.13
  `PurePath.full_match()`、bash 的 `globstar` 同义（实现：
  `mpr/base/globmatch.py`，本工具只负责读取清单与过滤）；`*` / `?` / `[...]`
  按段解释（`*` 不跨 `/`、大小写敏感、点开头的名字照常匹配），以 `/**` 结尾的模式表示
  该目录下**至少一个**条目（等价 `/**/*`）。路径与模式都可带前导 `/`（项目根绝对形式，
  `/mpr/3rd/**` 与 `mpr/3rd/**` 等价）。模式只匹配**文件**，覆盖一个目录请写 `<dir>/**`：

  | 模式 | 命中 | 不命中 |
  | --- | --- | --- |
  | `mpr/3rd/**` | `mpr/3rd/stb.h`、`mpr/3rd/a/b.h` | `mpr/3rdish/x.h`、`x/mpr/3rd/a.h` |
  | `libs/*.h` | `libs/stb.h` | `libs/sub/stb.h`、`x/libs/stb.h` |
  | `**/*.h` | `stb.h`、`a/b/stb.h` | `stb.c` |
  | `a/**/c.h` | `a/c.h`、`a/x/y/c.h` | `b/a/c.h` |

  这张清单是本工具自己的配置：只匹配文件（目录写 `<dir>/**`），路径里的 `./` 前缀与
  前导 `/` 会被去掉（锚定本来就是仓库根）；
- 目录名本身命中 vendor 通则（`third_party` / `vendor` 等）的仍按原规则整枝跳过，不必写进忽略清单；
  忽略清单管的是躺在普通源码目录里的第三方文件；
- 命中即**整文件不碰**：写头不改、`--check` 不判缺失，两者共用同一份判定；
- **优先于点名**：即使命令行显式传了命中的文件或目录，也不处理；
- 可见性：每个被忽略的文件打印一行 `[ignore] <相对路径>`，汇总里计「N 按忽略清单跳过」，
  `info` 列出当前生效的条目 —— 不做静默跳过；忽略不计入失败，退出码不变。

## 退出码

| 退出码 | 含义 |
| --- | --- |
| `0` | 处理完成无错误；`--check` 全部通过；`info` 正常输出 |
| `1` | `--check` 发现缺失/待替换头部文件；写头遇错误（如非 UTF-8 文本） |
| `2` | 必要信息来源缺失或内容非法——标准配置均无 SPDX（逐文件列因）、提供了 SPDX 但缺作者字段、三类标准配置全无且无兜底、兜底配置缺必要字段或解析失败 |

报错示例（缺 SPDX 时逐文件列因并给补全示例）：

```text
[config] <仓库根>: 存在标准项目配置但均未提供 SPDX license:
  - pyproject.toml: license 为 {file=...}/{text=...} 形式, 不含 SPDX 表达式
      pyproject.toml 补全示例 ([project] 内):
          license = "MIT"    # SPDX 表达式 (PEP 639)
          ...
  请按上述示例补全 SPDX 表达式, 而不是以 license-header.toml 兜底
```

## 目录结构

```
panshi/tool/license/header/
├── __init__.py        # 包级文档与对外入口 (main)
├── __main__.py        # python -m panshi.tool.license.header 入口
├── cli.py             # 总入口: 参数解析、info/check/写头调度、结果汇总与退出码
├── core.py            # 语言无关框架: 配置解析生效、文件收集与排除、EOL/BOM、
│                      #   旧头部识别删除、文本变换与落盘
├── project_meta.py    # 标准项目配置解析 (pyproject/Cargo/pom) 与兜底配置示例
└── handlers/          # 各语言写头策略 (注册表 + 语言实现)
    ├── __init__.py    # 扩展名 -> 处理器 注册与统一调度
    ├── base.py        # 抽象基类: comment/comment_end/extensions/split_prefix/幂等/头部行
    ├── python.py      # python: 编码声明、shebang 规则
    ├── cpp.py         # c++ (.c/.cc/.cpp/.h/.hpp)
    ├── rust.py        # rust
    ├── go.py          # go
    ├── zig.py         # zig
    ├── java.py        # java
    ├── javascript.py  # javascript (.js/.mjs/.cjs/.jsx)
    ├── typescript.py  # typescript (.ts/.mts/.cts/.tsx)
    ├── html.py        # html: 四行块注释 + DOCTYPE 前置 + 块旧头部识别
    ├── css.py         # css: 四行块注释同 html (继承) + @charset 前置
    └── vue.py         # vue: 顶层注释语法同 html (继承 HtmlHandler)
```

## License

本工具随 panshi 以 **MIT** 协议授权（[LICENSE](../../../../LICENSE)）。
