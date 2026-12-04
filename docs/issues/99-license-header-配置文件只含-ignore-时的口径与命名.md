# #99 缺陷[panshi]:license header 配置文件只含 [ignore] 时的口径与命名

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-19T00:52:44+01:00 |
| 关闭 | 2026-11-19T00:59:06+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/99 |

## 正文

## 背景（为什么要有它）

`license-header.toml` 现在有两段互不依赖的用途：`[copyright]` / `[license]` 是「三类标准配置全无」时的元数据兜底，
`[ignore]` 是始终生效的忽略清单。代码与文档仍按「兜底配置」这一个身份描述它：

- 常量叫 `FALLBACK_CONFIG`，提示文案写「license-header.toml 兜底配置示例」，README 第 4 条写「才需要仓库根
  license-header.toml 兜底配置」；
- 实际使用时（mopr / quant1x 这类有 `pyproject.toml` 的仓）这个文件**很可能只写 `[ignore]`**，按现有措辞会被理解成
  「配置不完整/用错了文件」；
- 只写 `[ignore]` 且三类标准配置都不存在时，报错只说「兜底配置缺少必要信息 (holder、spdx_id)」，没点明「只写
  [ignore] 是合法的，此时元数据须由标准配置提供」。

## 需求（要什么）

1. `project_meta.FALLBACK_CONFIG` 更名为 `CONFIG_FILENAME`，注释写明两段用途：`[ignore]` 始终生效，
   `[copyright]` / `[license]` 仅在标准配置缺失时兜底；同步 core / cli 的引用；
2. `CONFIG_HINTS` 里该文件的示例补一行说明「`[ignore].paths` 可单独使用」；
3. 缺元数据时的报错补一句：该文件允许只含 `[ignore]`，此时元数据须由 `pyproject.toml` / `Cargo.toml` / `pom.xml`
   提供，三者都不存在时才要求写入 `[copyright]` 与 `[license]`；
4. README 的「配置来源」第 4 条与 `license-header.toml` 示例段按「两段独立用途」重写，`info` 的忽略清单标题改用新常量名。

## 不在本次范围

- 不改 `[ignore]` 的匹配语义、优先级与输出；
- 不新增其它配置段（如把 ignore 挪进 pyproject）；
- 不改 `load_config` 的字段校验规则。

## 验收（怎么算做完）

- 只有 `[ignore]` 的 `license-header.toml`：`load_config` 返回空覆盖项且不报错；与 `pyproject.toml` 同时存在时
  `info` / 写头 / `--check` 全部正常；
- 该类文件在标准配置缺失时仍按「缺 holder/spdx」报错，且提示文案点明只写 `[ignore]` 是合法的；
- 全仓不再出现 `FALLBACK_CONFIG`；
- `header_test` 通过，`ruff check` / `pyright` 零报错，`labs-license-header --check` 对本仓仍为 0。

## 评论（1）

### 1. 2026-11-19T00:59:04+01:00 · wangfeng

已随 804960e 落地：FALLBACK_CONFIG 改名 CONFIG_FILENAME 并写明两段独立用途；缺元数据报错补「只写 [ignore] 合法」的口径；README / __init__ / --help 同步。验证：header_test 12 项、audit_test 54 项、version_test 4 项通过，ruff/pyright 零报错，全仓 --check 258 文件通过。
