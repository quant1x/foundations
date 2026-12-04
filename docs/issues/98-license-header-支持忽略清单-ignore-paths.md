# #98 特性[panshi]:license header 支持忽略清单 [ignore].paths

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-19T00:28:57+01:00 |
| 关闭 | 2026-11-19T00:44:31+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/98 |

## 正文

## 背景（为什么要有它）

`labs-license-header` 是统一全仓版权头的工具，但工程上有一类文件不能碰：vendor 进来的第三方 header-only 单文件库
（如 `stb_image.h`）在 mopr / quant1x 里可能有本地调整，上游版权行必须原样保留。现有排除只覆盖三类 —— 目录名
（`docs` / `temp` / `build*` / `vendor` 等）与生成物（`_version.py`），单文件落在正常源码目录时只能靠人工记住，
写头和 `--check` 都会去改它。

## 需求（要什么）

1. 仓库根 `license-header.toml` 增加忽略清单：

   ```toml
   [ignore]
   paths = [
     "mpr/3rd/**",              # 目录连同其下所有文件
     "mpr/data/stb_image.h",    # 单文件
   ]
   ```

   - 相对仓库根，一律用 `/` 分隔，`**` 表示该目录连同其下全部；
   - 该段**始终读取**：与 `[copyright]` / `[license]` 仅在「三类标准配置全无」时兜底的角色不同，配置来源说明要写清；
2. 忽略命中即整文件不碰：写头不改、`--check` 不判缺失，两者共用同一份判定（先过滤再分别处理），不允许写模式跳过、
   检查模式却报缺失；
3. 忽略**优先于点名**：即使命令行显式传了命中忽略清单的文件或目录，也不处理（第三方版权比"顺手补一下"更重要）；
4. 可见性：每个被忽略的文件输出一行 `[ignore] <相对路径>`，汇总里计「N 个文件按忽略清单跳过」，`--check` 同样打印；
   `info` 子命令列出当前生效的忽略条目；
5. 没有该段时行为与现状完全一致（不改变既有排除与幂等口径）。

## 不在本次范围

- 不做文件内联忽略标记（如 `# labs-license-header: ignore`）；
- 不改 `docs` / `temp` / `build` / vendor 目录与生成物的既有排除规则；
- 不做「保留上游版权、另加一行 SPDX」这类半改；
- 忽略不改变退出码（跳过不算失败）。

## 验收（怎么算做完）

- 用例：单文件命中不改写且出现在 `[ignore]` 输出里；`dir/**` 命中目录下所有文件；`--check` 对命中的文件不判缺失、
  退出码 0；显式点名忽略文件仍被跳过；无 `[ignore]` 段时既有用例不变；
- 在 `temp/` 样例仓实测：带上游版权的 `.h` 放进清单后写头不动它，移出清单后正常加头；
- `panshi/tool/license/header/README.md` 的配置参考补 `[ignore]`、用法与「始终读取」的说明；
- `ruff check` / `pyright` 零报错，`python -m panshi.tool.license.header.header_test` 通过，
  `labs-license-header --check` 对本仓仍为 0。

## 评论（1）

### 1. 2026-11-19T00:44:17+01:00 · wangfeng

已随 07c5cdf 落地：license-header.toml 的 [ignore].paths 始终生效，写头与 --check 共用一个判定，命中逐条打印且优先于点名，info 列出条目；顺带修相对路径单文件时 relative_to 抛 ValueError。验证：header_test 11 项通过，ruff/pyright 零报错。
