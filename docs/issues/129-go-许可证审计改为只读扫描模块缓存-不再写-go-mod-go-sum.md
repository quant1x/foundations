# #129 缺陷[tools]:go 许可证审计改为只读扫描模块缓存, 不再写 go.mod/go.sum

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-27T09:17:42+01:00 |
| 关闭 | 2026-11-27T09:22:27+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/129 |

## 正文

## 背景（为什么要有它）

在其它 Go 项目里运行 `labs-license-audit go` 后，目标项目的 `go.mod` 被补入项目并不依赖的模块，`go.sum` 也被追加条目。原因是审计在目标仓库根目录执行 `go list -m all` 与 go-licenses（内部走 `go list -deps`），且没有锁定 `-mod=readonly`；目标项目处于 `-mod=mod`（GOFLAGS 或 `go env -w`）时，Go 会把解析完整模块图与第三方包所需的模块写回 `go.mod`，等于由审计制造垃圾依赖。

## 需求（要什么）

按 pkg.go.dev 的 licenses 页口径重写 Go 侧扫描，审计对目标仓库只读：

- 不再使用 go-licenses；只执行 `go list -mod=readonly -m -json all` 取构建列表（含 replace 解析结果），不执行任何会改写 `go.mod` / `go.sum` 的命令。
- 按模块缓存目录读取模块根目录的 LICENSE / LICENCE / COPYING / UNLICENSE 文件，识别 SPDX 类型，类型按字母序逗号拼接（同一文件含多份许可时全部识别，如 `Apache-2.0, MIT`），全文归档到 `third_party/licenses/go/<模块路径>/`。
- 依赖信息不全（缺 go.sum 条目、需要更新 go.mod）时报错退出并提示先自行 `go mod tidy`，不得代写。
- 模块缓存没有源码或许可证文件时登记 `THIRD-PARTY-TODO.md` 待办，不静默通过；许可证类型识别不出时许可证列留空并进待办，由人工补录。
- 依赖移除后，`third_party/licenses/go/` 下对应模块目录随刷新删除，重复运行产物一致。

## 不在本次范围

- 不审计模块内子目录的额外许可证（pkg.go.dev 的 licenses 页只列模块根文件）。
- 不引入网络抓取，不引入第三方许可证分类器。
- 不调整 Go 归档目录命名规则（仍为 `third_party/licenses/go/<模块路径>/`）。

## 验收（怎么算做完）

- `python -m panshi.tool.license.audit.audit_test` 覆盖：类型识别（MIT / Apache-2.0 / BSD-2 / BSD-3 / 一文件多许可）、`go list -m -json` 输出解析、归档复制与陈旧目录清理。
- 在 `-mod=mod` 的测试模块上运行 Go 侧扫描，前后 `go.mod` / `go.sum` 字节不变。
- 本仓执行 `labs-license-audit go` 仍输出空组件表且退出码 0。
- 文档（audit README、handlers README、`__init__` / cli docstring、THIRD-PARTY-NOTICES.md）不再出现 go-licenses 相关说明。

## 评论（1）

### 1. 2026-11-27T09:22:26+01:00 · wangfeng

已随 4543ba5 落地
