# #39 缺陷[panshi]:Codeberg issue列表误过滤导致同步数量为零

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | kind/缺陷 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-02T08:38:53+01:00 |
| 关闭 | 2026-11-04T01:51:28+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/39 |

## 正文

背景：同步运行时报告 Codeberg Issues 为 0 条，但仓库实际有 300 多张工单。当前 provider 过滤逻辑只要响应记录含 pull_request 字段就排除，可能把普通工单的 pull_request: null 也过滤。 ||  goto :error

## 评论（1）

### 1. 2026-11-04T01:52:06+01:00 · wangfeng

已由 f720e79 落地: pull_request 为空的对象不再被误过滤; issue_test.py 覆盖 pull_request: null 的情形。
