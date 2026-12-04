# #132 特性[tools]:各语言许可证审计自动补齐文本与版权/主页，quant1x 实测零待办

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-27T10:10:19+01:00 |
| 关闭 | 2026-11-27T10:12:02+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/132 |

## 正文

## 背景（为什么要有它）

在 quant1x 项目实测各语言审计：python 26 条待办、rust 46 条、cpp 43 条、java 4 条。逐条看，绝大多数是机器能自动完成的（缺许可证文本、版权/主页列空、内部包被误判为未声明），不该推给人工。

## 需求（要什么）

- Python：dist-info 无许可证文本时按元数据 SPDX 类型取官方文本；版权行取正文、主页取 `Project-URL`；import 名经 `packages_distributions` 映射到发行名（`sklearn` → `scikit-learn`）；`build-system.requires` 视为已声明。
- Rust：本地缓存无 crate 时下载 `.crate` 并按 `Cargo.lock` sha256 校验，仍无文本取 SPDX 官方文本；闭包履行注文按表达式自动生成（AND 同时履行、宽松 OR 按优先表选一项、单一许可直接写明），只有 copyleft 选项的 OR 组留给人工。
- C++：缓存无许可证文本时按配方 `license` 取 SPDX 官方文本；版权行取正文、主页取配方 `homepage`。
- Java：jar 内无文本时按 POM `<licenses>` 取 SPDX 官方文本；版权行取正文、主页取 POM `<url>`；扫描目录按根目录实际含 `.java` 的目录推导、内部包按源码 `package` 声明推导（修掉 quant1x 内部包被当成第三方 import 的误报）。
- 只有以上都取不到、或需要法律判断的事项才进 `THIRD-PARTY-TODO.md`。

## 不在本次范围

- 不执行 `conan install` / `mvn dependency:resolve` 等安装动作。
- 不替人工做 copyleft 组合的履行选择。

## 验收（怎么算做完）

- quant1x 全语言审计退出码 0，`THIRD-PARTY-TODO.md` 删除，组件表无空列、无 `Copyright (c)` 占位。
- `audit_test` 覆盖：SPDX 文本补取、crate 下载与 sha256 校验、版权行提取、履行注文规则、Java 布局推导、import 名映射。
- 文档同步各语言的自动补取口径。

## 评论（1）

### 1. 2026-11-27T10:12:00+01:00 · wangfeng

已随 236a544 落地
