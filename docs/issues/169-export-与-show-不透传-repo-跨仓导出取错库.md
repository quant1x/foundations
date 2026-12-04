# #169 缺陷[tools]:export 与 show 不透传 --repo，跨仓导出取错库

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | kind/缺陷 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-04T07:30:33+01:00 |
| 关闭 | 2026-12-04T07:32:44+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/169 |

## 正文

## 背景

`export` 与 `show` 的取数路径没有把 `--repo` 传下去，一律回落到由 `origin` 推导的库：

- `__main__._cmd_export` 走 `export.export_one(API, args.index, out)`，其中 `API.get_issue(index)` 不带 repo；
  写文件时 `write_issue` → `comments_of(API, issue.number)` 同样不带。
- `comments_of` / `list_all` 两个函数根本没有 `repo` 形参，无从透传。
- 后果：在本仓目录下执行 `labs-git-issue --repo 别的库 export --index 154`，导出的是**本仓**的 #154，
  标题、正文、评论都是另一张单，命令却正常报「已导出」，不报错。
  `show --index N --repo 别的库` 一半对一半错：工单取对了，评论取的是本仓同号单的。

## 需求

一句话：导出的取数路径把 `--repo` 透传到 provider。

- `comments_of`、`write_issue`、`export_one`、`list_all`、`export_all` 增加 `repo` 形参（缺省 `None`，语义同各 provider：回落到 origin）。
- `_cmd_export`（单张、全量与索引刷新三条路径）与 `_cmd_show` 把 `args.repo` 传下去。
- 索引刷新用同一个 repo 取列表，避免文件与索引来自两个库。

## 不在本次范围

- 不改 provider 的 `get_issue` / `list_issues` / `list_comments` 签名：三者都已支持 `repo`。
- 不改导出文件格式、文件名与索引排版。
- 不重导历史工单文件。

## 验收

- `python -m panshi.tool.git.issue.export_test` 通过，新增用例：假接口记录收到的 `repo`，
  `comments_of`、`list_all`、`export_one` 传入的 repo 必须原样到达 provider。
- 跨仓实跑：在 foundations 目录下 `labs-git-issue --repo NextAccounting/source-traceable-accounting export --index 154 --out <临时目录>`
  导出的是该库 #154（评论 50 条），与本仓 #154 区分得开。

## 评论（1）

### 1. 2026-12-04T07:32:41+01:00 · wangfeng

已随 e323fc7 落地：comments_of、write_issue、export_one、list_all、export_all 增加 repo 形参并透传给 provider，export 的单张、全量与索引刷新三条路径与 show 都传 args.repo；用例新增三条透传断言，13 条全过，ruff 通过；在 foundations 目录下 --repo NextAccounting/source-traceable-accounting export --index 154 取到该库 #154 的 50 条评论，产物与目标库已提交记录字节一致。
