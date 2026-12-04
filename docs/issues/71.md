# #71 fix: 将 Cargo.toml 的行尾规范回 LF

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-12T13:04:03+01:00 |
| 关闭 | 2026-11-12T13:04:59+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/71 |

## 正文

## 背景

`git status` 长期显示 `M Cargo.toml`，但 `git diff` 的每行内容完全相同，`git diff --ignore-space-at-eol` 为空。核对后：

- 工作区与 HEAD blob 的 `Cargo.toml` 都是 CRLF（28 行），而 `.gitattributes` 规定 `*.toml text eol=lf`。
- 同工具链的 mopr / mpb / quant1x 均为 `i/lf w/lf`，只有本仓是 `i/crlf w/crlf`。

## 根因

1. `f1ca71f` 用 Python `Path.write_text` 修改 `Cargo.toml` 注释；Windows 下默认 `newline=None` 会把 `\n` 写成 `\r\n`，工作区变为 CRLF。
2. 随后的 `git add -A` 按 `eol=lf` 将索引规范化为 LF，因此 `git status` 当时干净，掩盖了工作区状态。
3. `v0.2.26` 起 auto-changelog 通过 go-git 从工作区读取原字节提交，`updateCargoVersion` 又保留原行尾，CRLF 被写入 blob 并沿用至今。

## 目标

- 将 `Cargo.toml` 转为 LF，重新暂存并提交。
- 提交后 `git ls-files --eol -- Cargo.toml` 显示 `i/lf w/lf`，`git status` 干净。

## 验收

- `git diff` 无内容差异（仅行尾变化）。
- `git ls-files --eol -- Cargo.toml` 为 `i/lf w/lf`。

## 评论（0）
