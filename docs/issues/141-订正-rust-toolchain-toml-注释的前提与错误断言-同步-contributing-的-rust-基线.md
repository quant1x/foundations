# #141 文档[ci]:订正 rust-toolchain.toml 注释的前提与错误断言,同步 CONTRIBUTING 的 Rust 基线

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-29T04:21:31+01:00 |
| 关闭 | 2026-11-29T04:23:59+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/141 |

## 正文

## 背景

`rust-toolchain.toml` 的注释有几处说法不成立：

- 「固定版本以保证开发、CI 与生产构建的一致性」：本文件只对 rustup 的代理生效，容器、发行版 cargo 或直接调 toolchain 目录里的二进制都不读它；且本仓没有 CI 配置（`.gitea/` 下只有 `ISSUE_TEMPLATE`），CI 一致性在仓库内没有对应实现；
- 「（1.100.0 起完整支持 edition 2024）」：edition 2024 在 Rust 1.85.0 已稳定，这个括号不能解释为什么把下限定在 1.100.0；
- rust-analyzer 那段把报错名写成 `invalid metadata version`：那是 rustc 读到别的编译器产出的 `.rmeta` 时的报错；rust-analyzer 侧的真实约束是自带 proc-macro-srv 与该工具链的 proc-macro ABI 必须匹配。

另：`CONTRIBUTING.md:62` 的 Rust 最低版本仍写 `1.98.1`，与 `channel = "1.100.1"` 不符。

## 需求

1. 把「固定版本」「自动下载」两句补上 rustup 代理这一前提，去掉无法兑现的 CI / 生产保证；
2. 删掉 edition 2024 的版本断言（没有真实下限理由就不写）；
3. rust-analyzer 段改为 proc-macro ABI 的准确表述；
4. `CONTRIBUTING.md` 的 Rust 最低版本改为 1.100.1。

## 不在本次范围

- 不改 `channel` / `components` / `profile` 的取值；
- 不动 CHANGELOG 里的历史记录。

## 验收

- `rust-toolchain.toml` 仍可被 `tomllib` 解析，注释不含上述错误陈述；
- `CONTRIBUTING.md` 最低版本表与 `channel` 一致；
- 改动文件 LF、UTF-8 无 BOM，无其它内容变动。

## 评论（1）

### 1. 2026-11-29T04:23:52+01:00 · wangfeng

已随 8d24959 落地：rust-toolchain.toml 注释补 rustup 代理前提、删除 edition 2024 版本断言、rust-analyzer 段改为 proc-macro ABI 表述；CONTRIBUTING.md 最低版本表改为 1.100.1。tomllib 解析通过，行尾 LF。
