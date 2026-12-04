# #66 chore: 取消 mpr 单独发行，随 panshi 捆绑

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-12T11:06:35+01:00 |
| 关闭 | 2026-11-12T11:11:01+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/66 |

## 正文

## 背景

`mpr` 是 panshi 的源码级基础模块，也供其它项目做研究；单独发布 `quant1x-mpr` 会让版本、依赖顺序与发布流水线分裂。上一轮拆分后需回退发行方式，保留 `mpr` 作为一级目录与 `import mpr` 路径。

## 目标

- 删除 `mpr/pyproject.toml` / `mpr/MANIFEST.in` / `mpr/LICENSE`，`mpr` 不再单独发行
- 根 `pyproject.toml` 把 `mpr` 与 `mpr.base` 纳入 `panshi` wheel/sdist，去掉 `quant1x-mpr` 依赖
- 根 `MANIFEST.in` 恢复 `graft mpr`，继续排除 `mpr/core`、`mpr/scoring`
- Rust 侧 `mpr/Cargo.toml` 标 `publish = false`，保留工作区成员与 `mpr::flag` 路径
- 文档同步：只发布 `panshi` 一个发行包；mpr 版本随 panshi

## 验收

- `panshi` wheel/sdist 同时包含 `panshi` 与 `mpr`（不含 `mpr/core`、`mpr/scoring`）
- `pip install panshi` 后 `import mpr` 可用；不再有 `quant1x-mpr` 依赖
- Python / Rust / Go / C++ / Zig 现有用例全部通过

## 评论（0）
