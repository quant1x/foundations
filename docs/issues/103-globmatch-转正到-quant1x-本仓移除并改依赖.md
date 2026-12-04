# #103 重构[panshi]:globmatch 转正到 quant1x，本仓移除并改依赖

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已拒绝 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-19T03:34:01+01:00 |
| 关闭 | 2026-11-19T03:46:34+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/103 |

## 正文

## 背景（为什么要有它）

`globmatch` 已在 quant1x 0.8.18 中发布（`quant1x/base/globmatch.py`），语义与 API 与本仓当前版本一致
（锚定 globstar、尾段 `/**`、前导 `/` 项目根绝对形式、两侧可混写），`from quant1x.base.globmatch import
match, match_any` 已实测可用。功能既然转正到 quant1x，本仓 `mpr/base` 里的五语言实现、用例与模块文档
继续留着就是私有副本 —— 同一规则两处维护，迟早分叉。

## 需求（要什么）

1. 删除本仓 `mpr/base/globmatch.{py,rs,go,hpp,cpp,zig}`、四份对等用例、`globmatch.md` 与 `mpr/base/mod.rs`；
2. 清掉接线：`mpr/base/_api.py` 的 `SUBMODULES` 去掉 `globmatch`、`mpr/mod.rs` 去掉 `pub mod base;`、
   根 `CMakeLists.txt` 去掉 `mpr_globmatch` 库与目标、`mpr/README.md` 与 `mpr/base/README.md` 去掉
   globmatch 的目录行 / 分发边界 / 构建命令；
3. `panshi/tool/license/header/core.py` 的 `match_ignore` 改为委托 `quant1x.base.globmatch.match_any`；
   `pyproject.toml` 增加可选 extra `tool = ["quant1x>=0.8.18"]`（依赖面大，不进主依赖），
   `dev` extra 同步加入 quant1x 让忽略清单用例可跑；
4. 文档改成「依赖 quant1x 的实现」：header README 的忽略清单节、`core.match_ignore` 与 `cli` 模块文档
   不再写「实现在 mpr/base」；`globmatch.md` 随实现一起删除；
5. 按需加载：匹配器在首次需要时才导入（不配忽略清单的写头不付启动开销）；配了清单但没装
   `panshi[tool]` 时按配置错误退出（退出码 2）并提示安装命令，不写第二份本地实现。
5. 忽略清单语义不因迁移改变：header 侧 13 项用例（含忽略/锚定/写头不碰第三方版权）继续通过。

## 不在本次范围

- 不改 quant1x 包本身，也不把其它 `mpr/base` 模块迁到 quant1x；
- 不改忽略清单的配置结构、优先级与输出；
- 不新增 globmatch 的本地兜底实现 —— 依赖缺失就按依赖缺失处理，不写第二份。

## 验收（怎么算做完）

- 仓库内除「依赖 quant1x」的说明外不再出现 `globmatch` 的本地实现 / 用例 / 文档；
- `python -m panshi.tool.license.header.header_test` 13 项、`audit_test` 54 项、`version_test` 4 项通过；
- Rust `cargo test --workspace`、Go `go test ./...`、Zig 既有模块 `zig test`、C++ 既有目标 `ctest` 全绿
  （删掉的目标不再残留）；
- `ruff check` / `pyright` 零报错，`labs-license-header --check` 通过；
- `pyproject.toml` 的 `optional-dependencies.tool` 声明 `quant1x>=0.8.18`，主依赖仍是 holidays / requests；
- 不配忽略清单时 `import panshi.tool.license.header` 不导入 quant1x（启动不受影响），配了则由
  `quant1x.base.globmatch.match_any` 承担；模拟依赖缺失（`sys.modules["quant1x"] = None`）时
  `ensure_matcher` 报「安装 panshi[tool]」并以退出码 2 结束。

## 评论（1）

### 1. 2026-11-19T03:46:32+01:00 · wangfeng

撤销：quant1x 的依赖面过大（akshare / pandas / numba / xgboost 等），迁入会让 panshi 的安装成本显著上升；按决定取消迁移，两边各自发展，globmatch 继续留在 mpr/base。工作区已回退到 4f9d054，无残留改动。
