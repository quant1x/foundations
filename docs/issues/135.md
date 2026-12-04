# #135 修复[tools]:归档清理只删除本工具声明过的组件，保留 vendored 目录

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-27T22:28:04+01:00 |
| 关闭 | 2026-11-27T22:43:57+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/135 |

## 正文

## 背景（为什么要有它）

在下游项目跑 `labs-license-audit cpp` 时，`archive.prune_undeclared` 把 `third_party/licenses/cpp/` 下两个 vendored 组件（`moodycamel-concurrentqueue-36c5755`、`rigtorp-mpmcqueue-62f249d`）当成「依赖已移除」删除。它们本来就不在 conan 依赖图里，也不在机器生成的组件表中，但被人工作表引用；每次审计都会误删并造成断链。

根因：清理白名单只有本次 conan 依赖图的组件名，名单外目录一律 `rmtree`，无法区分「本工具声明过、现在移除了」与「本工具从未声明的 vendored/人工归档」。

## 需求（要什么）

- `prune_undeclared` 只清理「旧声明文件机器区段里出现过、本次声明面已不存在」的目录；
- 机器区段之外（人工表、vendored 组件）的归档目录一律保留；
- 旧文件不存在或没有对应机器区段时，本次不删除任何目录（安全默认）；
- 删除行为、打印与幂等性保持不变。

## 不在本次范围

- 不改 `prune_stale`（只处理本次扫描到的组件版本，天然不碰 vendored）；
- 不为 vendored 组件生成声明行或归档。

## 验收（怎么算做完）

- `audit_test` 覆盖：已移除依赖被删、vendored 目录保留、managed 为空时不删、名称归一化仍生效；
- 下游项目（quant1x）重跑 cpp 审计不再删除 vendored 归档，`git status` 只剩预期改动。

## 评论（1）

### 1. 2026-11-27T22:43:56+01:00 · wangfeng

已随 4ed9079 落地
