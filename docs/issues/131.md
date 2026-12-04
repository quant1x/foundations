# #131 特性[tools]:go 合规信息自动补齐版权/主页并修正 BSD-3 判定

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-27T09:44:50+01:00 |
| 关闭 | 2026-11-27T10:11:57+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/131 |

## 正文

## 背景（为什么要有它）

在相邻的 quant1x 项目执行 `labs-license-audit go`：48 个模块的许可证文本都已归档、类型也识别出来了，但 `THIRD-PARTY-TODO.md` 仍产生 48 条「版权/主页信息无法自动确定」，全部要求人工补表格第四列。这类信息机器能取：版权行就在已归档的许可证正文里，主页可用 pkg.go.dev 的模块页。

同时发现许可类型判定偏差：`github.com/pmezard/go-difflib` 的 BSD-3-Clause 正文第三条款写作「The names of its contributors may not be used to endorse or promote...」，现有判定只认「Neither the name of」，被误判成 BSD-2-Clause。

## 需求（要什么）

- Go 组件登记时自动从许可证正文提取 Copyright 行，主页取 `https://pkg.go.dev/<模块路径>`；
- `THIRD-PARTY-NOTICES.md` 表格「版权 / 主页」列在旧值缺失时使用自动值（`（Copyright ...）· <主页>`），不再产生待办；
- 只有正文缺失、类型无法识别等真正无法自动确定的情形才抛 TODO；
- BSD-3-Clause 判定同时认「Neither the name of」与「may not be used to endorse or promote」两种第三条款写法。

## 不在本次范围

- 不改变人工维护优先：旧表格已有值的行继续继承旧值；
- 不为其它语言补自动版权提取（Python/Rust/C++/Java 走各自元数据或人工）。

## 验收（怎么算做完）

- 在 quant1x 项目重跑 `labs-license-audit go`：`go-difflib` 为 BSD-3-Clause，Go 表格第四列自动填充，`THIRD-PARTY-TODO.md` 中不再有「版权/主页信息无法自动确定」；
- `audit_test` 覆盖版权行提取、第四列自动填充、difflib 式 BSD-3 正文、无正文时仍抛待办；
- 文档同步说明自动填充范围。

## 评论（2）

### 1. 2026-11-27T09:49:21+01:00 · wangfeng

在 quant1x 实测时发现归集范围也有偏差：go list -m all 得到 48 个模块，其中实际被包引用的只有 29 个（testify 等测试依赖已计入 -test）。已把归集改为 go list -mod=readonly -deps -test -json ./...，按包所属模块去重；重跑后 quant1x 为 29 个组件、0 待办。

### 2. 2026-11-27T10:11:55+01:00 · wangfeng

已随 236a544 落地
