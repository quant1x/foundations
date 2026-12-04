# #16 特性[tools]:接入 Gitee 托管方(--host gitee)

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/特性 / status/已完成 |
| 指派 | wangfeng |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-10-29T11:58:36+01:00 |
| 关闭 | 2026-10-29T12:19:22+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/16 |

## 正文

## 背景

`--host` 目前只有 `codeberg`（Gitea API）。#13 定过结构：命令名不随托管方变，差异收进 adapter；
结案语义属于 adapter 的映射层。现在要接入 Gitee，是这条结构第一次被真正验证。

Gitee 的状态模型与 Codeberg 不同（见 #13 的补充结论）：

| 平台 | 状态 |
| --- | --- |
| Codeberg (Gitea) | `open` / `closed`，无 `state_reason` |
| Gitee | `open` / `progressing` / `closed` / `rejected` —— **"拒绝"是原生状态** |

这意味着 `status/已拒绝` 在 Gitee 上不该用标签表达，而应落到原生 `rejected`；同理 `status/已完成`
落到 `closed`。

## 需求

- `--host gitee` 可用；`CODEBERG_*` 之类的环境变量命名不再合适，需统一为与 host 无关的名字
  （如 `LABS_GIT_TOKEN` / `LABS_GIT_REPO`），旧名保留兼容；
- 覆盖现有动作：`list` / `show` / `create` / `edit` / `comment` / `label`；
- 字段映射按平台能力落地，**能力缺失要显式报错，不静默丢弃**（GitHub 没有 due_date 是同类问题）；
- 结案标签与原生状态的映射由 adapter 负责：Gitee 上 `status/已完成` → `closed`、
  `status/已拒绝` → `rejected`；`status/已搁置` 落到 Gitee 的什么状态需在实现时核实并写进 README；
- 令牌与仓库可分别配置（如 `LABS_GIT_TOKEN`、`GITEE_TOKEN`），不把 Codeberg 的令牌误用到 Gitee。

## 不在本次范围

- GitHub adapter；
- 跨平台的字段超集抽象（先按 adapter 各自实现，等第三个平台出现再抽象）。

## 验收

- `labs-git-issue --host gitee list --repo <owner/repo>` 能列出真实仓库的工单；
- 建单 → 编辑 → 评论 → 关闭（含拒绝）全链路在 Gitee 上跑通；
- `--host github` 仍明确报"暂不支持"；
- README 的支持矩阵从"未实现"改为"已实现"，并写明 Gitee 与 Codeberg 的字段/状态差异；
- `ruff` 与 `pyright` 通过。

## 评论（6）

### 1. 2026-10-29T12:02:32+01:00 · wangfeng

代码已落地（2c08326），**卡在真实环境验证**：本机没有 Gitee 令牌。

**已完成**

- 公共部件抽到 `panshi/tools/git/_base.py`（数据模型 / 异常 / 配置 / 请求），鉴权形态由 `auth` 区分 ——
  Gitea 走请求头、Gitee 走 `access_token` 参数；
- 新增 `panshi/tools/git/gitee/_api.py`，与 codeberg 同一套函数面；
- CLI 按 `--host` 分发，状态取值随平台校验（Gitee 多 `progressing` / `rejected`）；
- 结案映射：`status/已完成` ↔ `closed`、`status/已拒绝` ↔ `rejected`、`status/已搁置` ↔
  `progressing`（Gitee 没有"搁置"，借"进行中"表达，已在 README 注明）；
- 能力缺失显式报错：`--due` 在 Gitee 上直接拒绝，干跑也拦；`label edit`、`milestone create`
  在 Gitee 上同样报"暂不支持"。

**已验证（离线）**

```
$ labs-git-issue --host gitee list
失败: 缺少访问令牌: 设环境变量 LABS_GIT_TOKEN 或 GITEE_TOKEN, 或写进仓库根 .env

$ labs-git-issue --host gitee create --title t --body b --due 2026-11-01
失败: Gitee 的 issue 没有截止日期字段; 请去掉 --due, 或改用 --milestone 表达期限

$ labs-git-issue --host gitee create ... --dry-run   # 报文正确
$ labs-git-issue list                                # codeberg 回归正常
```

`ruff` 与 `pyright panshi/tools` 均通过。

**待办（需要令牌）**：`labs-git-issue --host gitee list --repo <owner/repo>`、建单 → 编辑 → 评论 →
关闭/拒绝 的真实往返。令牌放 `.env` 的 `GITEE_TOKEN` 即可（`LABS_GIT_TOKEN` 亦可），我先跑一条
`list` 验证鉴权，再动写操作。

### 2. 2026-10-29T12:06:21+01:00 · wangfeng

目录结构按评审意见调整完（23eca0c），#16 仍**未完成**——真实环境验证还缺 Gitee 令牌。

**调整前**

```
panshi/tools/git/
├── _base.py
├── codeberg/{__init__,_api,__main__,README}
└── gitee/{__init__,_api}
```

问题：`_base.py` 与 provider 平铺，`__main__.py` 塞在 codeberg 里（命令行其实与托管方无关），
两个 provider 却各占一个子包。

**调整后**

```
panshi/tools/git/issue/
├── __init__.py      # 功能说明
├── __main__.py      # 命令行: 解析、按 --host 分发、打印
├── _base.py         # 平台无关: 模型 / 异常 / 配置 / 请求
├── codeberg.py      # provider: Gitea
├── gitee.py         # provider: Gitee v5
└── README.md
```

- provider 由子包降为**单文件模块**：差异只在路径、鉴权头、字段名、状态枚举，几百行以内，再套子包
  只会让"改一家要翻三层"；等某家复杂到需要多资源/缓存/重试策略时再考虑成包；
- 命令行从 codeberg 目录提到功能层——它本来就与托管方无关；
- 入口改为 `panshi.tools.git.issue.__main__:main`，命令名 `labs-git-issue` 不变；
- README 补了目录分工与"新增 provider 怎么落地"（加 `github.py` + `HOSTS`/`STATES` 各一行）。

**验证**：`pip install -e .` 后 `labs-git-issue --help` / `list` 正常；`--host gitee` 仍按缺令牌报错；
`ruff` 全通过；`pyright panshi/tools` 0 errors。

**待办**：Gitee 令牌（`GITEE_TOKEN` 或 `LABS_GIT_TOKEN`）。拿到后我先 `list` 验鉴权，再走建单 → 编辑 →
评论 → 关闭/拒绝 的真实往返，然后关单。

### 3. 2026-10-29T12:12:06+01:00 · wangfeng

Gitee 真实环境已验证（47f2092），过程中修了三个只有跑起来才会暴露的问题：

**1. 更新接口的路径不是文档里那个**

`PATCH /repos/{owner}/{repo}/issues/{number}` 返回 404 `{"message":"project or enterprise"}` ——
与建单同一约定，repo 必须放在表单里：

```
PATCH /repos/{owner}/issues/{number}   +   repo=<name>
```

**2. 工单编号是字符串**

Gitee 用 `IKRKC9` 这类编号，`Issue.number` 原来是 `int`，`--index` 也是 `type=int`，直接传不进去。
已放宽为 `int | str`（Gitea 仍是整数，两平台共用）。

**3. `rejected` 不能通过更新接口写**

```
PATCH ... --state rejected  → HTTP 400 {"messages":["state does not have a valid value"]}
PATCH ... --state progressing → 成功
```

`rejected` 只有**列表筛选**认，写入不认。所以 `status/已拒绝` 退化为 `closed` + 保留标签，
`--state rejected` 显式报错并提示替代做法（不静默改成 closed）。

**验证记录**（私有仓库 `quant1x/source-traceable-accounting`）

```
create  → #IKRKC9 open, 标签 feature 生效
show    → 字段完整(编号/状态/标签/创建时间)
comment → 追加成功
edit    → open → progressing → closed 均通过
          rejected 报 400, 工具提示改用法
```

测试单 https://gitee.com/quant1x/source-traceable-accounting/issues/IKRKC9 已置 `closed` 留作证据。

**结论**：#16 的功能面已达成，唯一偏差是 `拒绝` 无法用原生状态表达（平台限制，同 Codeberg 早期情况，
用标签兜底）。要不要按此口径关闭本单，或另开一单跟平台差异，由你定。

### 4. 2026-10-29T12:16:09+01:00 · wangfeng

你说得对，**接口是接受状态更新的**，是我上一轮的结论下早了。重新查完 swagger 并做实验，真相更细：

**Gitee 的状态是「工作项状态」，不是单值的 `state`**

```json
"issue_state": "已完成",
"issue_state_detail": {"id": 3, "title": "已完成", "color": "#4baf50", ...},
"issue_type_detail": {"id": 1, "title": "任务", "ident": "task", "is_system": true}
```

`state` 只是这个模型的粗粒度投影：

| issue_state_id | issue_state | state |
| --- | --- | --- |
| 1 | 待办的 | `open` |
| 2 | 进行中 | `progressing` |
| 3 | 已完成 | `closed` |
| 4 | 已拒绝 | **无对应 state 值** |

所以 `state=rejected` 必然 400（枚举里就没有），但 **`issue_state_id=4` 是可以写的** —— 这是未文档化的
参数，实测能过。

**为什么这里仍然拿不到「已拒绝」**

```
PATCH ... {"issue_state_id": 4}
→ 403 {"messages":["状态不属于该任务的工作项类型"]}
```

可用状态按「工作项类型」限定。本仓的工单都是 **任务**（`issue_type_detail.id=1`），该类型的状态只有
1/2/3；`已拒绝` 属于其它类型。而建单时 `issue_type` 参数**被服务端忽略**（试过 `3` / `bug` / `缺陷`，
建出来一律是任务），所以 API 建的单一律进不了「已拒绝」这一格。

**要打通只有两条路**

1. 在 Gitee 仓库设置里，给「任务」工作项类型增加「已拒绝」状态（仓库管理 → 工作项类型 → 任务），
   之后 `--state rejected` 就能写；
2. 或者把结案原因继续交给标签（`status/已拒绝` + `closed`）。

**已改的实现**（cefc3b1）

- `--state rejected` 改走 `issue_state_id=4`，服务端拒绝时原样抛出，不悄悄改成 closed；
- `Issue` 增加 `state_detail`，`show`/`list` 显示真实状态：`closed(已完成)`；
- README 记了 id 对照表与「状态受工作项类型限定」这条实测结论。

**验证**：`open → progressing → closed` 往返通过；`rejected` 返回 403 且消息完整可读；codeberg 回归正常。

要不要我把「任务类型补已拒绝状态」记成一条前置条件，然后关掉本单？

### 5. 2026-10-29T12:18:40+01:00 · wangfeng

补测了 Gitee 的标签（7324aaf），结论如下：

**名字可以沿用 Codeberg 这套**

`status/已完成`、`kind/特性` 带斜杠的名字 Gitee 直接接受（限制是 2–20 字，允许汉字/字母/数字/
`.` `_` `-` `/` `\` 与全角），所以两平台用同一套标签命名，不需要按平台改名。

**三个差异**

| 项 | Codeberg | Gitee |
| --- | --- | --- |
| 建标签 | 名字 + 颜色 + 描述，可设互斥 | 名字 + 颜色**都必填**，**没有描述与互斥** |
| 打标签 | `PUT .../issues/{n}/labels` 传 ID 数组 | 建单/改单传**逗号分隔的名字**，整组替换 |
| 删标签 | 按 ID | 按名字，含 `/` 时要 URL 编码 |

**实测细节**

- 改单 `labels` 是**整组替换**：`feature` → `kind/特性` 之后只剩 `kind/特性`，与 Codeberg 的
  `set_labels` 语义一致；
- `PUT /repos/{owner}/{repo}/issues/{n}/labels` 要求 **JSON body**，表单会返回
  `400 Problems parsing JSON` —— 我们统一走改单接口，少一条路径；
- `DELETE .../labels/{name}` 遇 `status/已完成` 会因 `/` 被当成路径分隔符而 404，
  `quote(name, safe="")` 后可删（探针标签就是这么清掉的）。

**端到端**：`create --label kind/特性 --label status/已完成` 建出来的单直接是
`closed(已完成)`，标签 → 工作项状态的联动成立。

仓库已清理：探针工单全部 closed，探针标签（`已完成` / `status-已完成` / `探针/临时`）已删；
`kind/特性` 与 `status/已完成` 保留（IKRKC9、IKRKCZ 两张单在用）。

### 6. 2026-10-29T12:19:21+01:00 · wangfeng

收尾：#16 功能面完成，关闭。

**代码**：`47f2092`（路径与编号修正）、`cefc3b1`（工作项状态）、`7324aaf`（标签差异文档）。

**验证范围**（Gitee 私有仓 `quant1x/source-traceable-accounting`）

- `list` / `show` / `create` / `edit` / `comment` / `label list` / `label create` 全部跑通；
- `open → progressing → closed` 往返通过，`show` 显示 `closed(已完成)`；
- 建单带 `status/已完成` 直接落 `closed`，标签 → 状态联动成立；
- `--due` 与 `--state rejected` 在能力受限时会明确报错，不静默降级。

**如实留下的偏差**

1. `已拒绝`（`issue_state_id=4`）在本仓的**任务**工作项类型下不可用，API 返回
   403「状态不属于该任务的工作项类型」；`issue_type` 参数被服务端忽略，API 建的单一律是任务。
   要打通需在仓库设置里给任务类型加上该状态——这是仓库配置问题，不是代码问题；
2. Gitee 标签没有描述与互斥概念，`label create` 传这两项会报错；
3. 删除含 `/` 的标签必须 URL 编码。

以上三条都写进了 README 与代码注释，后续接 GitHub 时按同样原则（能力缺失显式报错）处理。
