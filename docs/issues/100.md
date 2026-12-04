# #100 缺陷[panshi]:license header 忽略清单改为锚定 globstar，匹配实现收敛到 mpr/base

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-19T01:02:26+01:00 |
| 关闭 | 2026-11-19T01:35:06+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/100 |

## 正文

## 背景（为什么要有它）

忽略清单最初用 `pathlib.PurePosixPath.match`，只对 `<dir>/**` 做前缀特判，结果是「一半锚定、一半右对齐」：
`libs/*.h` 会命中 `x/libs/a.h`，与「相对仓库根」的说法不符；`**` 只按单段处理（`a/**/c.h` 匹配不到
`a/x/y/c.h`）。而且这套匹配能力写在了 `panshi/tool` 里 —— 路径匹配属基础设施，应收敛到 `mpr/base`，
供其它工具复用，避免以后再各写一份。

## 需求（要什么）

1. 新增 `mpr/base/globmatch.py`（仅标准库）：`match(path, pattern)` / `match_any(path, patterns)`，
   规则为**整条锚定 + 逐段 glob，`**` 为 globstar（零到多段）**，其余段交 `fnmatch.fnmatchcase`
   （`*` / `?` / `[...]`，不跨段、大小写敏感、点开头照常匹配）；与 Python 3.13
   `PurePath.full_match()`、bash `globstar`、gitignore 的 `**` 同义；
2. `mpr/base/_api.py` 的 `SUBMODULES` 加 `globmatch`，使 `from mpr.base import globmatch` 与
   `dir(mpr.base)` 一并可用，且保持按需加载；
3. `panshi.tool.license.header.core.match_ignore` 改为委托 `globmatch.match_any`，不再自带匹配实现；
   去掉 `<dir>/**` 特判（由 globstar 自然覆盖）；
4. 用例分两层：`mpr/base/globmatch_test.py` 覆盖完整语义表（globstar 零/多段、锚定、单段通配符、
   点文件与大小写、空输入、match_any）；header 侧只留「忽略清单确实走该匹配器」的几条断言；
5. 文档写明规则名与实现位置：`mpr/base/README.md` 的文件表、header README 的忽略清单节（含示例表）。

## 不在本次范围

- 不支持 gitignore 的 `!` 反选与结尾 `/` 的目录写法（目录一律写 `<dir>/**`）；
- 不改忽略清单的两段用途、优先级与输出格式；
- 不对等实现 Rust / Go / C++ / Zig 侧的匹配器（本能力目前 Python 独占，`mpr/base` 内同类模块亦然）；
- 不改 `docs` / `temp` / `build` 等既有排除规则。

## 验收（怎么算做完）

- `python -m mpr.base.globmatch_test` 通过；`from mpr.base import globmatch` 可用；
- header 忽略清单行为与 README 示例表逐条一致：`**/*.h` 命中 `stb.h` 与任意深度、`a/**/c.h` 命中
  `a/x/y/c.h`、`libs/*.h` 不命中 `x/libs/a.h` 与 `libs/sub/a.h`、`mpr/3rd/**` 不含 `mpr/3rdish/`；
- `python -m panshi.tool.license.header.header_test`、`panshi.tool.license.audit.audit_test` 通过；
- `ruff check` / `pyright` 零报错，`labs-license-header --check` 对本仓 0 退出。

## 评论（2）

### 1. 2026-11-19T01:14:19+01:00 · wangfeng

对等实现已补齐：mpr/base/globmatch 现为五语言（Python spec / Rust / C++ / Go / Zig），同一批样本（含 __ 尾段、未闭合 [、[a-] 边界）逐条对齐；CMake 新增 mpr_globmatch 与 mpr_globmatch_test 目标，mpr/mod.rs 增加 pub mod base。验证：cargo test -p quant1x-mpr 95 项、go test ./mpr/base/ 7 项、zig test 7 项、ctest mpr_globmatch 1 组全过；fmt/clippy/gofmt/vet/zig fmt 与 ruff/pyright 均无告警。模块文档 mpr/base/globmatch.md 按 MODULE-TEMPLATE 五节成稿。

### 2. 2026-11-19T01:35:04+01:00 · wangfeng

已随 2e1491b 落地：忽略清单改为锚定 globstar（与 PurePath.full_match 12×11 对拍零分歧），匹配能力收敛到 mpr/base 并补齐 rust / c++ / go / zig 与模块文档。验证：Python 8 项、cargo 95 项、go 7 项、zig 7 项、ctest 1/1；fmt/clippy/gofmt/vet/zig fmt 与 ruff/pyright 无告警；labs-license-header --check 267 文件通过。
