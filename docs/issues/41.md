# #41 任务[panshi]:将 mpr 存量代码迁入 panshi/mpr

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/任务 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-03T23:52:21+01:00 |
| 关闭 | 2026-11-04T00:01:26+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/41 |

## 正文

## 背景

`mpr/` 是仓库顶层最后一个「存量代码归集」包：Python 的 `base/` 与 `core/`、冻结的 Go 代码
`scoring/`，外加一个只有注释的 Rust 实验 crate。顶层同时存在 `mpr` / `panshi` / `labs` 三个包，
而 wheel 只分发 `panshi`，`mpr` 被 `pyproject.toml` 与 `MANIFEST.in` 双重排除。
`panshi/README.md` 还把 `mpr.base.cache` / `mpr.core` 写进「不收什么」。

## 需求

把 `mpr/` 整体迁到 `panshi/mpr/`，顶层不再有独立 `mpr` 包：

- 纯位置搬迁：只改目录位置与导入前缀，不碰 Python / Go / Rust 的任何逻辑；
  10 个文件的 `from mpr.*` 改为 `from panshi.mpr.*`，`go.mod` 的 module 名不动；
- **保持既有边界**：存量代码仍不随 wheel / sdist 分发（#14 / #15：sdist 曾因打进
  docs/labs/mpr 变 42MB）。迁入后要给 `panshi.mpr` 加显式排除与 `prune panshi/mpr`，
  不能因为 `include=["panshi","panshi.*"]` 就顺带发布；
- Rust 实验 crate 保留为工作区成员 `panshi/mpr`，不删零代码空壳；
- 新增 `panshi/mpr/README.md`，说明这是存量代码寄放处、不属于契约层、不随发行物分发；
  所有引用 `mpr` 的文档与配置同批改到新路径（CHANGELOG 是历史记录，不改）。

## 不在本次范围

- 不修既有断链：`types.py` 的 `from . import strings`（无 strings.py）、
  `waves_klines.ipynb` 的 `from q1x.base import cache`、`types.md` 指向不存在的 `base/types.py`；
- 不补 `base/` / `core/` / `scoring/` 的 README（既有违规，另记）；
- 不清理 `core/output/` 三个已入库产物。

## 验收

- `python -m compileall panshi/mpr` 通过；`import panshi.mpr.base` / `panshi.mpr.core.waves` /
  `panshi.mpr.base.exchange` 正常（不要 import `panshi.mpr.types`，既有断链会假失败）；
- `go build ./panshi/mpr/scoring` 与 `go test ./panshi/mpr/scoring` 通过；
- `cargo test --workspace` 通过，`cargo package --list -p panshi` 不含 mpr；
- `ruff check panshi/mpr` 通过；
- 构建 wheel / sdist 到 `temp/dist`，两者都不含 `panshi/mpr`；
- 全仓 grep 无旧 `mpr/...` 路径残留（CHANGELOG 除外）。

## 评论（0）
