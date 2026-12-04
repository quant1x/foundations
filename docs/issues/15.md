# #15 缺陷[ci]:sdist 把 docs/labs/mpr 也打进去了(42MB)

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/缺陷 / status/已完成 |
| 指派 | wangfeng |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-10-29T11:13:36+01:00 |
| 关闭 | 2026-10-29T11:17:15+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/15 |

## 正文

## 背景

发布前构建 `dist/`：wheel 干净（只有 `panshi`，51 KB），但 **sdist 有 42 MB / 896 个文件**，里面
塞进了 `docs/`（477 项，含 91 个 PDF 与制度原文 `.doc`）、`labs/`（272 项）、`mpr/`（53 项）、
`scripts/`（11 项）。

这些都不是发布物：`#14` 已定「只分发 panshi」，而 sdist 是源码包，用户 `pip download` 或从 sdist
构建时仍会把它们拉下来，等于把结论绕过去了。42 MB 的源码包上传慢、占 PyPI 配额，也让"这个包是干
什么的"变得不清楚。

## 需求

- 增加 `MANIFEST.in` 明确 sdist 内容：只放构建 wheel 所必需的（`pyproject.toml`、`README.md`、
  `LICENSE`、`CHANGELOG.md`、`panshi/`），其余 `prune` 掉；
- 排除构建垃圾：`build/`、`dist/`、`*.egg-info`、`__pycache__`、`*.pyc`；
- sdist 与 wheel 的 `panshi` 内容必须一致（sdist 解包后能构建出同样的 wheel）。

## 不在本次范围

- 不删仓库里的 `docs/`、`labs/`、`mpr/`、`scripts/`；
- 不改 `packages` 与依赖（见 #14）。

## 验收

- `python -m build` 后 sdist 体积降到 1 MB 量级，解包只有 `panshi/` 与根级说明文件；
- `twine check dist/*` 通过；
- 从 sdist 重建出的 wheel 与直接构建的 wheel 文件清单一致。

## 评论（1）

### 1. 2026-10-29T11:17:13+01:00 · wangfeng

已随 7d79374 修复，并随 0.1.20 一起发布（https://pypi.org/project/quant1x-foundations/0.1.20/）。

**做法**：新增 `MANIFEST.in`，用白名单收口 ——

```
include pyproject.toml / README.md / LICENSE / CHANGELOG.md
graft panshi
prune docs labs mpr scripts temp build dist .gitea .githooks .vscode
exclude AGENTS.md CONTRIBUTING.md Cargo.toml Cargo.lock go.mod lib.rs rust-toolchain.toml …
```

**结果**：sdist 从 **42 MB / 896 条目**降到 **193 KB / 60 条目**，只剩 `panshi/` 与根级说明文件；
wheel 不变（`panshi` 51 KB）。

**验证**

- `twine check dist/*` 两个产物均 PASSED；
- 干净虚拟环境（`python -m venv`）里 `pip install quant1x-foundations==0.1.20` 后：
  - `panshi` 来自 `site-packages`；
  - `mpr` / `labs` / `tools` 均 `ModuleNotFoundError`；
  - `labs-git-issue --help` 正常。
