# #13 特性[tools]:工单工具的 CLI 命名与分发形态

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/特性 / status/已完成 |
| 指派 | wangfeng |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-10-29T10:45:02+01:00 |
| 关闭 | 2026-10-29T11:09:55+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/13 |

## 正文

## 背景

工单工具目前只能从仓库根以 `python -m tools.git.codeberg ...` 调用，依赖"人正好站在仓库里"；
它本身与仓库内容无关，应当 pip 安装后在任何目录可用。

命名要能容纳后续接入：现在的托管方是 Codeberg，将来可能还有 Gitee、GitHub。所以命令名不是
一次性的字符串，而是**分层坐标**：

| 段 | 取值 | 含义 |
| --- | --- | --- |
| domain | `labs` | 实验性质的工具域（命令行前缀） |
| module | `git` | 模块：版本控制与托管平台 |
| host | `codeberg` | 具体托管方 |
| feature | `issue` | 功能名 |

## 需求

命令必须满足：pip 安装后可用、与模块形态 `python -m ...` 参数一致、能容纳新托管方而不改已有
用法。两种候选待评估：

**方案 A：全展开** `labs-git-codeberg-issue`
- 优点：命令即定位，语义无歧义，无须额外参数；
- 缺点：每接一个托管方就多一个入口（`labs-git-github-issue`、`labs-git-gitee-issue` …），
  命令数量随托管方线性增长，记忆与补全成本上升。

**方案 B：托管方作参数** `labs-git-issue`
- 优点：命令稳定，托管方差异收进参数（`--host codeberg`，默认 codeberg，也可从仓库域名推断）；
- 缺点：需要一层 host adapter 抽象（Gitea 与 GitHub 的 issue API 字段不同：标签、里程碑、
  指派的表达方式都不一样），实现成本高于 A。

评估维度：命令稳定性、托管方扩展成本、实现复杂度、误用风险、与现有 `--repo` 的关系。

**工具目录归属**：工具不是库能力，目录仍在 `tools/git/codeberg/`，不迁入 `labs/`。由此带来的
分发问题是：`tools` 会作为顶层包进入 site-packages，可能与同名发行版冲突；需要一并决定是
接受该风险，还是改包名（如 `quant1x_tools`）并同步脚本入口。

## 不在本次范围

- 不实现 GitHub / Gitee 的具体 adapter，只留出结构位置；
- 不改工单字段模型与标签体系。

## 验收

- `pip install -e .` 后，在仓库之外的目录执行 `<命令> --help` 与 `<命令> list` 均可用；
- `python -m tools.git.codeberg --help` 输出与命令行形态一致；
- `pyproject.toml` 的 `packages` 与 `[project.scripts]` 同步登记；
- 命名与目录归属在正文里写死，不再靠口头约定。

## 评论（4）

### 1. 2026-10-29T11:03:38+01:00 · wangfeng

结构已定：工具从顶层 `tools/` 迁到 `panshi/tools/git/codeberg`，模块路径 `panshi.tools.git.codeberg`。因此本单讨论的"顶层 `tools` 撞名"问题不再存在，包名方案 1/2/3 作废。

命令名仍待定：

- A：`labs-git-codeberg-issue`
- B：`labs-git-issue --host codeberg`

### 2. 2026-10-29T11:04:53+01:00 · wangfeng

@wangfeng wrote in https://codeberg.org/quant1x/foundations/issues/13#issuecomment-26755541:

> 结构已定：工具从顶层 `tools/` 迁到 `panshi/tools/git/codeberg`，模块路径 `panshi.tools.git.codeberg`。因此本单讨论的"顶层 `tools` 撞名"问题不再存在，包名方案 1/2/3 作废。
> 
> 命令名仍待定：
> 
> * A：`labs-git-codeberg-issue`
> * B：`labs-git-issue --host codeberg`

确定执行方案B

### 3. 2026-10-29T11:09:53+01:00 · wangfeng

按方案 B 落地，见 77b7cfb。

**命令**：`labs-git-issue`（domain-module-feature），托管方作参数：

```bash
labs-git-issue list                       # 缺省 --host codeberg
labs-git-issue --host codeberg list
labs-git-issue --help                     # prog 显示 labs-git-issue
python -m panshi.tools.git.codeberg --help  # 模块形态, 参数一致
```

**实现要点**

- `pyproject` 增加 `[project.scripts] labs-git-issue = "panshi.tools.git.codeberg.__main__:main"`；
- `_api.py` 增加 `HOSTS` 映射与 `_host()` / `_api_base()`：**未实现的 host 直接报错并列出已支持项**，
  不静默回落到 codeberg 上跑错仓库；
- GitHub / Gitee 的字段差异已记进 README 的支持矩阵（GitHub 没有 `due_date`、milestone 只认
  number），接入前 `--host github` 会报 `暂不支持 host='github'; 目前支持: codeberg`；
- `--host` 通过 `LABS_GIT_HOST` 传给实现层，公共函数签名保持不带 host 参数。

**验证**：`pip install -e .` 后可在仓库外执行 `labs-git-issue --help` / `labs-git-issue list`；
`ruff check .` 通过。

**未做的**：GitHub / Gitee 的 adapter 与 `--host` 行为差异（例如 GitHub 上 `--due` 应当报错而不是
静默丢弃）留待真正接入时按本单结论实现。

### 4. 2026-10-29T11:27:01+01:00 · wangfeng

补充一条与 host 设计相关的结论：**结案状态在三个平台上的表达并不等价**。

| 平台 | 状态模型 | 结案语义怎么表达 |
| --- | --- | --- |
| Codeberg (Forgejo) | 只有 `state`：`open` / `closed` | **无** `state_reason`（实测 swagger 里搜不到该字段），界面只有一个 `Close issue` 按钮 |
| Gitee | `closed` 与 `rejected` 是**两个独立状态** | 状态本身即结论，界面用绿/红区分 |
| GitHub | `closed` + `state_reason`：`completed` / `not_planned` | 关闭时选原因 |

因此：

- 我们现在的 `status/已完成` / `status/已拒绝` / `status/已搁置` 是**Codeberg 的权宜表达**，不是跨平台契约；
- 接 GitHub 时，`已完成` / `已拒绝` 应映射到 `state_reason`；接 Gitee 时映射到其 `rejected` 状态，标签在那些平台上可退役；
- 推论：**结案语义属于 host adapter 的映射层**，不应进入通用数据模型。将来实现 `--host github|gitee` 时，`_check_labels` 里"关闭必须有结案标签"这条要下沉为 codeberg adapter 的规则，而不是全局规则。

（本条只记录结论，不改现有实现。）
