# #130 特性[tools]:go 许可证审计在本地缓存缺源码时从 pkg.go.dev 补取

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-27T09:30:49+01:00 |
| 关闭 | 2026-11-27T10:11:50+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/130 |

## 正文

## 背景（为什么要有它）

Go 侧审计改为读本机模块缓存后，构建列表里只有 `go.mod`、没有下载源码的模块（如 `github.com/davecgh/go-spew`、`github.com/pmezard/go-difflib`）会在 `THIRD-PARTY-TODO.md` 里要求人工先 `go mod download`，等于把机器能做的事推给人。pkg.go.dev 的 licenses 页已经给出模块许可证类型与全文，可直接补取。

## 需求（要什么）

- 本地模块缓存有源码时仍按现有逻辑读模块根许可证文件，不访问网络。
- 缓存缺源码或缺许可证文件时，改为请求 `https://pkg.go.dev/<module>@<version>?tab=licenses`：
  - 解析页面上的许可类型（如 `Apache-2.0, MIT`）与许可证全文；
  - 全文按页面 `Source:` 行的文件名归档到 `third_party/licenses/go/<模块路径>/`；
  - 类型直接采用页面给出的结果，不再自行猜。
- 请求失败（网络不可用 / 页面无许可证）时保留待办，文案说明本地缓存与 pkg.go.dev 均未取到，并给出人工补录路径；不得静默通过。
- 网络访问只发生在本地缓存缺口，且不写目标项目的 `go.mod` / `go.sum`。

## 不在本次范围

- 不自动执行 `go mod download`，不改动模块缓存以外的项目文件。
- 不引入 HTML 解析第三方库，只用标准库正则与 `html.unescape`。
- 不扩展到其它语言的远程补取。

## 验收（怎么算做完）

- `audit_test` 覆盖：页面解析（单文件、多类型、无许可证页）、本地优先不联网、缓存缺源码时远程补取并归档。
- 在模块缓存缺源码的探针上运行 `labs-license-audit go`，待办消失、归档出现 `LICENSE`，`go.mod` / `go.sum` 字节不变。
- 断网或页面无许可证时仍登记待办并退出非零。
- 文档同步说明「本地缓存优先，缺口时从 pkg.go.dev 补取」。

## 评论（1）

### 1. 2026-11-27T10:11:49+01:00 · wangfeng

已随 236a544 落地
