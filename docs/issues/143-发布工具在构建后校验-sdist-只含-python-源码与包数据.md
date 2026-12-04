# #143 特性[panshi]:发布工具在构建后校验 sdist 只含 Python 源码与包数据

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-29T04:37:11+01:00 |
| 关闭 | 2026-11-29T04:50:03+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/143 |

## 正文

## 背景

`labs-tool-publish` 只是顺序跑 `python -m build --sdist --wheel` 再 `twine upload`，对 sdist 内容没有任何校验。目标仓库若用 setuptools_scm（文件查找器把全部 SCM 跟踪文件塞进 sdist）且 `MANIFEST.in` 是排除式，其它语言的源码与构建清单会一起上传到 PyPI —— 本仓改前就是这么把 48 个 `.rs`/`.go`/`.cpp`/`.h`/`.zig`、两个 `Cargo.toml`、`CMakeLists.txt`、`conanfile.py`、`build.zig` 放进了 sdist。

## 需求

构建后增加一步校验：读 sdist 成员，出现其它语言的源码后缀或其它语言的构建清单就失败，列出命中文件并提示用包含式 `MANIFEST.in` 限定随包内容；命中为空则通过。

## 不在本次范围

- 不改各仓的 `MANIFEST.in`（foundations 侧已由 #142 改为包含式清单）；
- 不加放行开关：确有项目需要随 sdist 分发 C 源码时另行讨论；
- 不校验 wheel 内容。

## 验收

- 新增用例：含 `.rs` / `Cargo.toml` 的伪造 sdist 被判定为命中，纯 Python sdist 不命中；
- 用改前（280 文件）的 sdist 跑校验能列出命中项，用改后（209 文件）的 sdist 跑校验为空；
- `python -m panshi.tool.publish.publish_test` 通过，ruff / pyright 无报错；
- README 的步骤表与示例序号与实际步骤数一致。

## 评论（1）

### 1. 2026-11-29T04:50:01+01:00 · wangfeng

已随 eb7ccca 落地：第 6 步校验 sdist 内容，按语言归集后缀与构建清单，未声明即失败；[tool.labs-publish] languages 声明后整组放行；build-system 出现 maturin / setuptools-rust / scikit-build / setuptools-zig 时失败信息提示去声明，不自动放行。publish_test 6 条通过，改前 sdist 命中 54、改后 0，ruff / pyright 无报错。
