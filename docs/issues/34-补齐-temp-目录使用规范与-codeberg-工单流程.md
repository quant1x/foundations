# #34 文档[docs]:补齐 temp 目录使用规范与 Codeberg 工单流程

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | kind/文档 / status/已拒绝 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-02T03:30:56+01:00 |
| 关闭 | 2026-11-02T03:31:25+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/34 |

## 正文

## 背景（为什么要有它）

本仓此前只规定了数据文件与源码的落点，没有规定临时产物往哪放，也没有规定任务开工前要留需求单：

- 一次性验证脚本、抓取数据、中间产物散落在仓库各处的可能性存在，而源码目录随包分发，误放会被后来人当成契约；
- 上一轮改动（`00bf8a1`）的来由只写在提交信息正文里，为什么做、做到哪一步无从追溯。

上级仓库 `quant1x/foundations` 的协作契约已把这两条钉死（`CONTRIBUTING.md` §3.5「`temp/`：仓库的垃圾站」、
§8「先建单，再动手」，工单工具见其 `panshi/tool/git/issue/README.md`），本仓需要对齐。

## 需求（要什么）

1. `AGENTS.md` 新增「临时文件与 `temp/` 使用规范（硬性）」一节：区分 `temp/data/` 运行数据（位置由
   `sta.config.yaml` 的 `data` 决定，代码经 `sta.paths.data_file()` 取）与一次性产物；一次性产物层级复刻源码结构、
   禁止扁平堆在 `temp/` 根，配套产物与生产它的脚本同目录，跨目录脚本放 `temp/<最近的相关目录>/`；
   只在项目目录内写文件；不入库、不进提交；文档、代码与提交信息不引用其具体路径；有长期价值的收敛成入库用例。
2. `AGENTS.md` 新增「工单流程（先建单，再动手）」一节：仓库 `NextAccounting/source-traceable-accounting`，
   统一用 `labs-git-issue`；标题 `type[scope]:一句话`（`type` 取 特性/缺陷/任务/文档，`scope` 取本仓目录）；
   正文四段；属性（标签、指派、截止、里程碑）用字段表达不进正文；标签须先在仓库存在；状态互斥；
   Codeberg 只有 open/closed 故 `deferred` 关单挂起；时间不可回填；令牌不进命令行。
3. 提交核对清单补「正文是否写明对应工单号」一项。
4. `CONTRIBUTING.md` 在「目录结构约定」与「提交信息」两处加索引条目，指向 `AGENTS.md`，不复制细则。

## 不在本次范围

- 不改 `sta.config.yaml` 的 `data` 配置，不动现有 `temp/data/` 内容；
- 不新增 `.gitea/ISSUE_TEMPLATE`（正文四段先以文档约定，模板另议）；
- 不整理仓库现有标签的 `area/*` 描述（仍沿用上游文案）。

## 验收（怎么算做完）

- `AGENTS.md` 含上述两节，`CONTRIBUTING.md` 两处索引可读且指向正确；
- `git diff --check` 无空白与换行告警，两文件仍为 UTF-8 无 BOM + LF；
- 提交信息正文带本工单号，提交后本单关为已完成并附落地提交号。

## 评论（1）

### 1. 2026-11-02T03:31:14+01:00 · wangfeng

建错仓库: 本单属于 NextAccounting/source-traceable-accounting, 已在正确仓库重开, 此单关闭。
