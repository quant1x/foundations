# #97 缺陷[panshi]:license audit 未声明组件的归档目录改为自动删除

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-19T00:28:55+01:00 |
| 关闭 | 2026-11-19T00:44:27+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/97 |

## 正文

## 背景（为什么要有它）

依赖被移除后，它在 `third_party/licenses/<lang>/` 下的归档目录没人清：`check_archives` 只报「同一库多版本」
与「未声明且多版本」两类，单版本又不在声明里的目录既不提示也不删。mopr 实测：`apscheduler` 已从
`pyproject.toml` 删除、`THIRD-PARTY-NOTICES.md` 的表行随刷新消失，但 `third_party/licenses/python/apscheduler-3.11.3/`
仍留在工作区；该仓 `license-files` 把 `third_party/licenses/python/**/*` 整棵打进发行物，等于给一个不随包分发的
组件附带许可证文本。`python-dotenv` 三个目录同理（从未声明）。

要安全地删，必须先分清两件事：**声明面**（清单里写了什么）与**本次扫到的组件**（元数据取到什么）。python 侧
「声明了但本机没装」不会登记组件，若只按组件名判定，就会把该发的归档误删 —— 所以判定要基于声明名集合，而不是
组件集合。

## 需求（要什么）

1. `Report` 增加按语言的**声明名集合**（如 `declare(lang, names)` / `declared_by(lang)`），与组件表分开；
   python 在 `declared_dependencies()` 之后登记全部声明名（含未安装的），rust 登记闭包 crate 名，cpp 登记
   conan 图节点名，java 登记 artifactId；go 归档不按版本落盘，不参与；
2. 新增 `archive.prune_undeclared(root, lang, declared)`：删除归档下**组件名不在声明面**的 `<name>-<version>/`
   目录，在 `prune_stale` 之前执行；名字比较按规范化键（小写 + `[-_.]` 折叠为 `-`），避免 `PyYAML` 与
   `pyyaml-6.0.2/` 这类大小写/分隔符差异误删；
3. 声明面为空（清单读不到、本语言无依赖）时**一个目录都不动**，避免清单解析失败导致清空归档；
4. 删除结果按目录名排序打印（与 `prune_stale` 同款式），退出码不变；目录删除只改工作区，**是否提交由用户判断**；
5. `THIRD-PARTY-NOTICES.md` 的组件行由机器区段刷新按组件重建，依赖移除后行本就消失，无需另行处理。

## 不在本次范围

- 不改 `check_archives` 的三项校验口径（它仍负责版本不符/多版本并存）；
- 不删解析不出 `<name>-<version>` 的目录（人工补录、来源不明）；
- 不动 mopr 仓库里的现有目录（另一个仓库，由用户按提示执行）；
- 不自动 `git add` / commit。

## 验收（怎么算做完）

- `archive.prune_undeclared` 用例：未声明的单版本目录被删；未声明的多版本目录全删；声明但本次未扫到（未安装）
  的目录保留；名字规范化（`PyYAML` vs `pyyaml`、`python-dotenv` vs `python_dotenv`）不误删；声明面为空时不动；
- 用法例跑 `prune_undeclared → prune_stale → check_archives` 的完整收尾顺序，残留目录删掉后不再出现在待办里；
- 在 `temp/` 下造样例仓（声明一个已安装依赖 + 一个未声明归档目录）跑 `python -m panshi.tool.license.audit python`，
  目录被删、行消失、无待办、退出码 0；
- 现有 audit 用例、`ruff check`、`pyright` 全绿。

## 评论（1）

### 1. 2026-11-19T00:44:15+01:00 · wangfeng

已随 ba02546 落地：Report 增加声明面，python/rust/cpp/java 登记声明名；archive.prune_undeclared 按归一化名删除未声明目录，声明面为空不动手。验证：audit_test 54 项通过，样例仓实测自动清理 apscheduler-3.11.3。
