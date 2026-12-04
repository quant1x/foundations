# #102 特性[panshi]:globmatch 支持项目根绝对写法（前导 /）

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-19T01:40:54+01:00 |
| 关闭 | 2026-11-19T01:41:32+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/102 |

## 正文

## 背景（为什么要有它）

路径匹配规则的锚点就是项目根：所有模式都从第一个段起整条比对，天然没有「相对当前目录」这回事。但文档与
用例只写了相对写法（`mpr/3rd/a.h`），没有把「项目根绝对形式」（前导 `/`，如 `/mpr/3rd/a.h`、
`/mpr/3rd/**`）写成契约 —— 现在的等价关系是靠「切段时丢弃空段」顺带成立的，既没有用例钉住，使用者也不知道
可以这么写。

## 需求（要什么）

1. 明确规则：`path` 与 `pattern` 都可带前导 `/`，表示「从项目根算起」，与相对写法等价
   （`/mpr/3rd/a.h` ≡ `mpr/3rd/a.h`），两侧可混写；匹配本身始终以项目根为锚，前导 `/` 只是显式标记；
2. 五种语言各加一组用例 `root_absolute_form`：路径带 `/`、模式带 `/`、两侧都带、以及
   `/x/mpr/3rd/a.h` 对 `/mpr/3rd/**` 不命中（锚定不被前导 `/` 破坏）；
3. 文档写清边界：文件系统绝对路径（`D:/repo/...`、`/home/...`）**不是**本模块输入，调用方须先用
   项目根相对化（`panshi/tool/license/header` 的 `rel_posix` 就是这一步）；
4. 更新 `mpr/base/globmatch.md` 的「统一口径」、五语言模块文档与 header README 的忽略清单节。

## 不在本次范围

- 不改匹配语义（锚定、globstar、段内通配的判据一律不动）；
- 不让匹配器接受文件系统绝对路径或自带项目根参数 —— 那要求把根传进来，属于调用方职责；
- 不改忽略清单的配置结构与优先级；
- 不改 `load_ignore` 对前导 `./` 与前导 `/` 的归一化（已有）。

## 验收（怎么算做完）

- 五种语言用例新增 `root_absolute_form` 且全部通过：Python 9 项、Rust 8 项、C++ 8 项、Go 8 项、Zig 8 项；
- `mpr/base/globmatch.md` §2 有「项目根绝对形式」条目与「文件系统绝对路径不是输入」的边界说明，
  §4.1 的用例数与实际一致；
- header README 的忽略清单节写明前导 `/` 与相对写法等价；
- `cargo fmt --check` / `cargo test`、`gofmt` / `go test`、`zig fmt --check` / `zig test`、
  `ctest -R mpr_globmatch`、`ruff` / `pyright` 均通过。

## 评论（1）

### 1. 2026-11-19T01:41:31+01:00 · wangfeng

已随 4f9d054 落地：path / pattern 前导 / 与相对写法等价（两侧可混写、不放松锚定），五语言新增 root_absolute_form 用例（Python 9 / Rust 8 / C++ 8 / Go 8 / Zig 8），文档写明「项目根绝对形式」与「文件系统绝对路径不是输入」的边界。验证：cargo fmt/test、gofmt/go test、zig fmt/test、ctest、ruff/pyright 全绿。
