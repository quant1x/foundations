# Git 工单工具

把**需求**写进 Codeberg、Gitee 或 GitHub 的 Issue，并把标签、指派、截止日期、里程碑这些属性一并设好，让每张单
自解释：为什么做、要什么、做到哪、谁负责、什么时候要。各平台使用原生 REST API，不引第三方 SDK。

## 〇、目录与分工

```
panshi/tool/git/issue/
├── __init__.py      # 功能说明(本层是功能: issue)
├── __main__.py      # 命令行: 参数解析、按 --host 分发、打印
├── _base.py         # 与平台无关的部件: 数据模型 / 异常 / 配置 / 请求
├── labels.py        # 标签本体 + 各托管方的映射表(英文槽位 -> 平台标签名)
├── codeberg.py      # provider: Gitea API
├── gitee.py         # provider: Gitee Open API v5
├── github.py        # provider: GitHub REST API
├── sync.py          # 来源 -> 目标 幂等同步
└── README.md        # 本文档
```

**provider 用单文件模块，不再套子包**：一家的差异就在路径、鉴权头、字段名与状态枚举，几百行以内，
再开一层目录只会让"改一家要翻三层"。等某家复杂到需要拆分（多资源、需缓存、需重试策略）再考虑成包。

新增托管方时在同一层增加 provider 模块，实现与 `codeberg.py` 同名的核心函数
（`create_issue` / `list_issues` / `get_issue` / `update_issue` / `add_comment` / `list_labels`），
在 `labels.py` 的 `HOST_LABELS` / `STATUS_STATE` / `STATE_LABEL` 各加一张对应的表，
然后在 `__main__.py` 的 `HOSTS` 与 `STATES` 各加一行。

## 一、安装与调用

```bash
pip install quant1x-foundations        # 发布版
pip install -e .                       # 本仓开发
```

命令名 `labs-git-issue`（kebab，`labs` 前缀），分层是 **domain(labs) - module(git) - feature(issue)**；
托管方是参数不是命令名的一部分：

```bash
labs-git-issue list                      # 缺省 --host / --repo 都取 origin 远端地址
labs-git-issue --host codeberg list      # 显式指定
labs-git-issue --host github --repo owner/name list
labs-git-issue sync --source-repo NextAccounting/su-zhen-erp
```

不开新环境时也可用模块形态，参数完全一致：`python -m panshi.tool.git.issue --help`。

## 〇、默认值一览

`--host`、`--repo`、令牌**都有默认解析链**，在仓库根执行 `labs-git-issue list` 即可，通常三个都不用传
（GitHub 的仓库必须能从 `GITHUB_REPO` 或 origin 取到，没有内置库名）。
`--host` / `--repo` 是**全局参数，必须写在子命令之前**；令牌不经过命令行。

| 配置 | 缺省值 | 覆盖方式 |
| --- | --- | --- |
| `--host` | `origin` 远端域名第一段：`codeberg.org` → `codeberg`，`gitee.com` → `gitee`，`github.com` → `github`；无 origin 时用 `codeberg`，域名不认识时报错 | `--host codeberg|gitee|github`（写在子命令前） |
| `--repo` | `<HOST>_REPO` → `origin` 的 `owner/name` → Codeberg/Gitee 的 `quant1x/foundations`；GitHub 无内置默认，必须给 `--repo` 或 `GITHUB_REPO` | `--repo owner/name`，或设 `CODEBERG_REPO` / `GITEE_REPO` / `GITHUB_REPO` |
| 令牌 | 项目根 `.env` 或 `~/.env` 的 `<HOST>_TOKEN`（`CODEBERG_TOKEN` / `GITEE_TOKEN` / `GITHUB_TOKEN`）；两处都读，项目根覆盖同名键；都没有时读同名环境变量 | 写进 `.env`；或临时用同名环境变量；没有 `--token` 参数 |

`labs-git-issue --help` 末尾会重复这几条默认值链。跨仓库、跨平台才需要显式给 `--host` / `--repo`：

```bash
labs-git-issue list                                      # 当前 origin + 默认令牌
labs-git-issue --host github --repo owner/name list       # 跨平台/跨仓库
```

**托管方支持矩阵**（`--host`）：

| host | 状态 | 令牌键 | 差异 |
| --- | --- | --- | --- |
| `codeberg` | 已实现 | `CODEBERG_TOKEN` | Gitea API；状态只有 `open` / `closed`，结案原因靠 `status/` 标签 |
| `gitee` | 已实现 | `GITEE_TOKEN` | v5 API；状态原生含 `progressing` / `rejected`；建单路径把 repo 放在表单里；标签传逗号分隔名字；**无截止日期字段** |
| `github` | 已实现 | `GITHUB_TOKEN` | REST API；状态为 `open` / `closed`；无截止日期，milestone 使用 number |

**令牌命名约定**：令牌默认取**项目根 `.env` 与 `~/.env` 的合并结果**（两处都读，项目根覆盖同名键；
之后才读同名环境变量），键名由仓库地址域名的第一段推出 —— `x.y`、`x.y.z` 只取 `x`，`x` 大写后拼 `_TOKEN`：

| 仓库地址域名 | host | 令牌键 |
| --- | --- | --- |
| `codeberg.org` | `codeberg` | `CODEBERG_TOKEN` |
| `github.com` | `github` | `GITHUB_TOKEN` |
| `gitee.com` | `gitee` | `GITEE_TOKEN` |

解析在 `_base.host_of()` / `_base.token_env()`，三个 provider 各自从自己的站点域名取键名，
不再各写一份清单。不指定 `--host` 时，取 `git remote get-url origin` 域名的第一段；没有 origin
才退回 `codeberg`，域名不认识时直接报错，用 `--host` 显式指定。令牌键名只认这一种写法，不读
`GH_TOKEN` / `LABS_GIT_TOKEN` 这类别名。

Gitee 的结案映射（实测口径）：

Gitee 的真实状态是**工作项状态**（`issue_state` / `issue_state_detail.id`），比 `state` 更细：

| id | issue_state | state |
| --- | --- | --- |
| 1 | 待办的 | `open` |
| 2 | 进行中 | `progressing` |
| 3 | 已完成 | `closed` |
| 4 | 已拒绝 | **无对应 state 值**，只能写 `issue_state_id`（接口未文档化，实测可用） |

状态映射（本体 -> Gitee 原生状态，标签名见 §五）：

| 本体状态 | 落到 Gitee | 说明 |
| --- | --- | --- |
| `status/done` | `state=closed`（id=3） | 原生状态 |
| `status/obsolete` | `issue_state_id=4` | 无 `state` 值可用，只能走工作项状态 id |
| `status/deferred` | `state=progressing`（id=2） | Gitee 无"搁置"原生态，借"进行中"表达 |
| `status/todo` / `status/reserved` | `state=open`（id=1） | 靠标签 `待办` / `预留` 区分 |
| `status/in_progress` | `state=progressing`（id=2） | |

**注意**：可用状态由仓库的「工作项类型」决定。默认的 *任务* 类型只有 1/2/3，写 4 会得到
403 `状态不属于该任务的工作项类型` —— 工具原样抛出，不把拒绝悄悄改成关闭。
`show` 会同时显示 state 与 issue_state，例如 `closed(已完成)`。

`--due` 在 Gitee 和 GitHub 上直接报错，不静默丢弃。

### 跨平台对齐（sync）

`sync` 把**来源**托管方的全部 Issue（不限 open/closed，不含 Pull Request）与评论，幂等镜像到**目标**
托管方。来源由 `--host` 决定（`codeberg` 或 `gitee`），目标由 `--target-host` 决定（`github` 或
`codeberg`）。处理顺序按来源 API 的**内部 Issue ID** 升序（不是页面显示的编号 —— Gitee 的
`#IKRKC9` 是字符串，拿来排序没有意义）：按正文里的隐藏标记识别已有镜像，重复运行只更新变更字段、
只追加未同步评论，不重复建单或评论。运行时会输出读取数量、镜像识别、缺失标签/里程碑创建、
每张 Issue 的处理动作与评论数，以及最终汇总。

```bash
labs-git-issue --host gitee sync --source-repo quant1x/su-zhen-erp \
    --target-host codeberg --target-repo NextAccounting/su-zhen-erp
labs-git-issue --host codeberg sync --target-host github --target-repo owner/name
labs-git-issue --host gitee sync --target-host github --limit 3   # 试跑前 3 条
```

`--source-repo` / `--target-repo` 缺省取各自托管方的仓库配置（`CODEBERG_REPO` / `GITHUB_REPO` /
`GITEE_REPO`），没配则从当前仓库 `origin` 推导；`--limit N` 只处理内部 ID 最小的 N 条，用来试跑。

同步标题、正文、状态、标签、指派与里程碑关联；目标端缺的里程碑与标签会按来源的配色与描述建出来。
标签走「来源表 → 本体 → 目标表」，平台私有标签（Gitee 的 `2027-07`、`U9适配`）原样透传。
状态按各自口径换算：Gitee 的 `已拒绝`（rejected）落到 GitHub / Codeberg 是 `closed` 加结案标签；
Gitee 靠工作项状态关单、常常没有结案标签，这时工具会把推导出的 `status/*` 补上 ——
否则目标端不允许"关单不说原因"。

目标端独有或源端已删除的 Issue 不删除、不关闭，只在结果里列出（`--limit` 试跑时镜像识别仍按全量来源，
不会把还没跑到的那部分误报成独有）。正文与镜像评论里的 HTML 注释是幂等键，前缀带来源托管方
（`<!-- codeberg-issue:… -->` / `<!-- gitee-issue:… -->`）：老镜像升级后仍会被识别，同一个目标仓库
也能同时镜像两家来源。评论正文会复制，但目标端记录的是执行同步的账号与时间；源端删除的评论
不会从目标端移除。正文里的图片与附件只搬链接，不下载。

跨平台迁移时指派用户名一般不通用，用 `--skip-assignees` 跳过；GitHub 与 Gitee 都没有截止日期字段，
该字段不镜像。

选 `labs-git-issue` 而不是 `labs-git-codeberg-issue`，是因为**命令名是长期接口、托管方是运行时属性**：
增加托管方只需加 adapter 与 host 映射，命令本身不动。

## 二、一张工单有哪些东西

字段分三类，**只有第一类写进正文**，其余是平台属性：

| 类别 | 字段 | 取值 | 谁管 |
| --- | --- | --- | --- |
| **内容** | `title` | 一句话说清要做什么 | 建单时给 |
| | `body` | 背景 / 需求 / 不在范围 / 验收，见 `.gitea/ISSUE_TEMPLATE/proposal.md` | 建单时给 |
| **属性** | 标签 `labels` | 名字（工具内部换 ID），三维见 §五 | `--label` |
| | 指派 `assignees` | 平台用户名，可多人；传空串清空 | `--assignee` |
| | 截止 `due_date` | `YYYY-MM-DD`（GitHub / Gitee 不支持） | `--due` |
| | 里程碑 `milestone` | 标题或 ID（GitHub 只接受 number；Codeberg 传空串清除） | `--milestone` |
| | 状态 `state` | `open` / `closed` | `--state` / `--close` |
| **时间** | 创建 / 关闭 | 平台记录，**不可回填** | 不由工具设置 |

三条规矩：

- **时间不进正文**。起止时间是 Issue 自带字段；接口不允许回填，补录历史时平台时间恒为补录时刻，
  这是平台限制，别用"时间线"小节去伪造。
- **属性不进正文**。标签、指派、截止、里程碑用字段表达，正文只写需求本身。
- **标签必须先在仓库里存在**。工具不会隐式建标签（那是治理动作），缺了就报错并列出已有标签，
  用 `label create` 显式建。

## 三、建单

**标题模板**：`<type>[<scope>]:<一句话>`

| 段 | 取值 | 说明 |
| --- | --- | --- |
| `type` | `特性` / `缺陷` / `任务` / `文档` | 与本体 `type/feature` `type/bug` `type/task` `type/docs` 一一对应 |
| `scope` | 模块或目录 | `panshi` / `labs/sta` / `tools` / `docs` / `ci` —— 与仓库目录一致 |
| `<一句话>` | 中文, 说清**要什么** | 不写"优化一下"; 不用版本号代替 |

例：`特性[panshi]:统一日历语义契约`、`缺陷[labs/sta]:合并报表跨主体抵消应交税费`。

type 写两处是故意的：标题里一眼可见、可搜；`type/` 标签可筛（Gitee 的标题没有前缀，只能靠标签）。

```bash
# 最简
labs-git-issue create --title "特性[panshi]:接入 BCEAO 八国交易日历" \
    --body-file docs/issues/draft-<slug>.md --label type/feature

# 带齐属性(补录已完成的历史需求: 状态标签会带出 closed, 不必再加 --close)
labs-git-issue create \
    --title "特性[panshi]:银行名录与汇率页清单(banks/)" \
    --body-file docs/issues/draft-<slug>.md \
    --label type/feature --label area/data --label status/done \
    --assignee wangfeng \
    --due 2026-11-15 \
    --milestone 0.2.0

# 先看报文(不需要令牌, 也不联网): 会同时给出平台标签与丢掉的格子
labs-git-issue create --title "..." --body "..." --due 2026-11-15 --dry-run
```

正文模板（`.gitea/ISSUE_TEMPLATE/proposal.md`）：**背景**（为什么要有它）/ **需求**（要什么，
含交付期限与依赖）/ **不在本次范围** / **验收**（怎么算做完）。网页建单也会看到这份模板。

## 四、维护

```bash
labs-git-issue show --index 12          # 单张的全部字段、正文与评论
labs-git-issue list --state open        # 摘要列表
labs-git-issue edit --index 12 --due 2026-11-15
labs-git-issue edit --index 12 --assignee wangfeng --label type/feature --label area/data
labs-git-issue edit --index 12 --label status/done   # 关单: 状态标签自己带出 closed
labs-git-issue edit --index 12 --state closed
labs-git-issue edit --index 12 --due ""   # 清除截止日
labs-git-issue edit --index 12 --assignee ""   # 清空指派
labs-git-issue edit --index 12 --milestone ""  # 清除里程碑(Codeberg)
labs-git-issue comment --index 12 --body "已随 2f482e9 落地"
labs-git-issue export --index 12 --out docs/issues   # 导出成文件（含评论）
```

`edit` 只改传入的字段，没传的保持原样；`--label` / `--assignee` 传的是**整组替换**，且
**一次给全、重复传参**（`--label type/bug --label status/done`），逗号与空格都不是分隔符。

关单不必两个参数同给：`--label status/done` 会由状态标签推出 `closed`，`--state` 可省；
只有"不动标签、只改状态"时才单给 `--state`。两者一起给且互相矛盾（如 `--state open` 配
`status/done`）由工具拦下报错，不替调用方猜。

## 五、标签：本体 + 平台映射

标签先落在**本体**（`labels.py`）里，再换成本平台**已有**的标签名。本体用英文槽位，与平台无关；
平台侧的名字是各平台的现状，改名不动本体，改本体不动平台。

| 维度 | 本体 | 张数 | 取值 |
| --- | --- | --- | --- |
| **类别** | `type/*` | 一个（建单时必填） | `type/feature` `type/bug` `type/task` `type/docs` |
| **状态** | `status/*` | 一个 | `status/todo` `status/in_progress` `status/done` `status/reserved` `status/deferred` `status/obsolete` |
| **领域** | `area/*` | 可多个 | `area/data` `area/accounting` `area/tooling` |

`--label type/feature` 就是本体名；平台名（`kind/特性`）也认，会自动归一，老脚本不必改。

**Codeberg（本仓现状）**：

| 本体 | 平台标签 |
| --- | --- |
| `type/feature` / `type/bug` / `type/task` / `type/docs` | `kind/特性` / `kind/缺陷` / `kind/任务` / `kind/文档` |
| `status/done` / `status/deferred` / `status/obsolete` | `status/已完成` / `status/已搁置` / `status/已拒绝` |
| `status/todo` / `status/in_progress` / `status/reserved` | —（开着的单没有结案标签） |
| `area/data` / `area/accounting` / `area/tooling` | `area/数据` / `area/会计` / `area/工具` |

**Gitee（`quant1x/su-zhen-erp` 现有标签）**：

| 本体 | 平台标签 |
| --- | --- |
| `type/feature` / `type/bug` | `feature` / `bug` |
| `type/task` / `type/docs` | —（Gitee 没有对应，建单时提示"已忽略"） |
| `status/todo` / `status/in_progress` / `status/done` / `status/reserved` / `status/deferred` | `待办` / `进行中` / `已完成` / `预留` / `搁置` |
| `status/obsolete` | —（无标签，落原生状态 `rejected`） |
| `area/*` | —（Gitee 的领域是项目模块，本体不收录） |

**GitHub**：标签名与本体英文名相同，例如 `type/feature`、`status/done`、`area/data`。
目标仓库须先有这些标签；可以通过 `label create` 建立。

`labs-git-issue label map [--host gitee]` 直接打印当前这张表（带 `--repo` 时按仓库级覆盖）。

**仓库级覆盖**：新仓库直接用本体英文名（`labels.py` 的 `REPO_LABELS`），老仓库继续走上面的
中文表。目前两处例外：

| 仓库 | 落地标签 |
| --- | --- |
| `quant1x/foundations`（codeberg） | 默认表：`kind/特性` `status/已完成` … |
| `NextAccounting/su-zhen-erp`（codeberg） | 本体英文名：`type/feature` `status/done` … |
| 任意 GitHub 仓库 | 本体英文名：`type/feature` `status/done` … |

**同一本体态，各平台的原生态不同**（平台能力差异，不是语义分叉）：

| 本体状态 | Codeberg | Gitee | GitHub |
| --- | --- | --- | --- |
| `status/todo` | open | open（标签 `待办`） | open |
| `status/in_progress` | open | progressing（标签 `进行中`） | open |
| `status/done` | closed | closed（标签 `已完成`） | closed |
| `status/reserved` | open（无标签） | open（标签 `预留`） | open |
| `status/deferred` | **closed**（平台没有第三态，只能关单挂起） | progressing（标签 `搁置`，单子还开着） | open（标签 `status/deferred`） |
| `status/obsolete` | closed（标签 `已拒绝`） | rejected（工作项状态 id=4） | closed（标签 `status/obsolete`） |

三条规矩：

- **`—` 不自动建标签**：平台缺这一格就提示"已忽略"，由人决定要不要建（见 §八）；
- **表外的名字原样透传**：Gitee 的月份 `2026-09`、模块 `U9适配`、`月度拆分` 不属本体，
  但既有 300 多张单靠它们筛，读回不能丢；
- **状态互斥由工具自己校验**：`exclusive` 只在界面生效（见下），`labels.check` 拦住"两个状态标签"、
  "关单没写状态"、"开着却带结案标签"。

**名字必须带 `scope/` 前缀**：互斥是 Forgejo 的「作用域标签」——只在同一 scope 内生效，而 scope
取名字里最后一个 `/` 之前的部分；不带 `/` 的标签即使标了 `exclusive` 也不成作用域。所以只有结案类
设互斥（`status/`），类别与领域放宽。

实测两条，都写进注释了：

- `exclusive` **只在界面生效**：直接用 API 仍可给同一张单打两个 `status/` 标签（试过，没被拦）；
- 因此"状态只能一个"必须由工具自己校验（`labels.check`）。

```bash
labs-git-issue label map                 # 打印映射表
labs-git-issue label list
labs-git-issue label create --name status/deferred --color "#fbca04" --description "暂缓"

labs-git-issue milestone list
labs-git-issue milestone create --title 0.2.0 --due 2026-12-31
```

## 六、标签在各平台上的差异

| 项 | Codeberg (Gitea) | Gitee | GitHub |
| --- | --- | --- | --- |
| 建标签 | 名字 + 颜色 + 描述, 可设互斥 | 名字 + 颜色**必填**, **没有描述与互斥** | 名字 + 颜色 + 描述, **没有互斥** |
| 名字限制 | 无特殊限制 | 2–20 字, 允许汉字/字母/数字/`.` `_` `-` `/` `\` 与全角 | 标签名由 GitHub 校验 |
| 给工单打标签 | `PUT .../issues/{n}/labels`, 传 ID 数组 | 建单/改单时传**逗号分隔名字**, 整组替换 | Issue create/patch 的 `labels` 名称数组, 整组替换 |
| 标签修改 | 按 ID | 不支持 | 按名称 |

实测结论：

- 带斜杠的名字（`status/已完成`、`kind/特性`）Gitee **接受**：这一步是当年验证"能不能同构"，
  现在的做法反过来 —— 保持 Gitee 既有标签不动，靠 §五 的映射表对上号；
- 改单时 `labels` 是**整组替换**（把 `feature` 换成 `kind/特性` 后只剩后者），不是追加；
- 另有 `PUT /repos/{owner}/{repo}/issues/{n}/labels`，但它要求 **JSON body**，用表单会返回
  `400 Problems parsing JSON` —— 我们统一走改单接口，少一条路径。

## 七、鉴权

工单增删改查的令牌默认取**项目根 `.env` 与 `~/.env` 的合并结果**（项目根覆盖同名键，之后才读
同名环境变量），键名按 §一的域名约定推出：`CODEBERG_TOKEN` / `GITHUB_TOKEN` / `GITEE_TOKEN`。
GitHub 公开仓库的只读请求可匿名执行，写操作与私有仓库必须给令牌；GitHub 令牌至少需要目标仓库
的 Issues 读写权限。仓库标识由 `--repo owner/name` 指定，不指定时先读 `<HOST>_REPO`，再从当前
git 仓库的 `origin` 地址推出；Codeberg/Gitee 最后回退内置的 `quant1x/foundations`，GitHub 没有
内置默认，必须给 `--repo` 或 `GITHUB_REPO`。

**为什么 `.env` 优先**：环境变量会被子进程继承，并出现在崩溃报告、`ps e` 与 CI 日志里，令牌
放进去等于扩散；`.env` 只在当前项目内可读、已入 `.gitignore`，环境变量只作临时覆盖的兜底。

1. Codeberg 网页右上头像 → **Settings** → **Applications** → `Manage Access Tokens` → **Generate New Token**，
   填一个能认出用途的名字；
2. **令牌只显示一次**，当场复制。Codeberg 的网页令牌是**全权令牌**，等同账号权限，没有 scope
   细分 —— 妥善保管，用完在同一个页面 `Delete` 吊销；
3. 写进当前项目根 `.env`（已在 `.gitignore` 中, 不会入库），**不要进命令行参数**（会进 shell 历史）：

   ```bash
   # .env
   CODEBERG_TOKEN=...
   GITHUB_TOKEN=...
   GITEE_TOKEN=...
   # 可选覆盖: CODEBERG_REPO=owner/name
   ```

取值顺序：显式 `token` 参数 > 规范键名（`.env` 优先于环境变量的同名项）> 报错。
`.env` 按**路径最短优先**查找：从**当前工作目录**向上逐级找，取最近的一份；这份里没有该键就
退到环境变量，不去翻远处的旧配置。工作目录链上都没有 `.env` 时，再依次看入口脚本目录、本库
所在目录与用户主目录的 `~/.env`。装成 wheel 后从别的项目目录执行也能读到该项目的 `.env`。
仓库标识的优先级：`--repo` > 对应平台的仓库键（`<HOST>_REPO`，同样先 `.env` 后环境变量）>
当前仓库 `origin` 地址里的 `owner/name`（https / `ssh://` / `git@host:` 三种写法都认，剥掉
`.git` 后缀）> 内置默认值（`quant1x/foundations`）。在 git 仓库里执行时 `<HOST>_REPO` 可以不填。

`.env` 的写法：`KEY=VALUE`，`#` 起注释（整行，或空白之后的行内注释），值可用成对引号
（`"  x  "` 取 `x`），`export KEY=VALUE` 也认。**值不做变量展开**：`${NAME}` / `$NAME` 原样
按字面量使用，需要拼接就把值写全。

## 八、边界

- **不自动建标签 / 里程碑**：缺就报错并提示命令，由人决定名字与配色。
- **不重试、不批量**：一次一个请求，失败把状态码与响应片段原样抛出（`CodebergError`）。
- **不回填时间**：见 §二；历史补录一律 `--close`，时间线交给平台的创建/关闭字段。
- **评论翻页按托管方能力**：认 `since` 的（Codeberg 的实例连 `limit` / `page` 都不认，一次最多 50 条）
  用时间游标续取，其余按 `page`；满页取完后对 `X-Total-Count` 校验，条数少了直接报错，不写半份记录。
- **令牌不进日志**：只在请求头里拼，异常只回状态码与响应正文。

## 九、相关

- 协作规范：[CONTRIBUTING.md](../../../../CONTRIBUTING.md) §8「变更流程」（先建单，再动手）
- 提交规范：[CONTRIBUTING.md](../../../../CONTRIBUTING.md) §10「git 提交规范」
