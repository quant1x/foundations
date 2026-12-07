# AGENTS.md — AI 助手入口

> **本仓库的规范源是 [CONTRIBUTING.md](CONTRIBUTING.md)**：规则、约定与判据全部在那里。
> 本文件只做三件事 —— 告诉 AI 该读什么、哪些线不能踩、改完怎么验。**与 CONTRIBUTING.md 冲突时
> 以后者为准**；本文件不复制细则，只给指针。

## 1. 开工前必读

按顺序读，读完再动手：

| 顺序 | 读什么 | 为什么 |
| --- | --- | --- |
| 1 | [CONTRIBUTING.md](CONTRIBUTING.md) | 规范全集：语言角色、命名、注释、文档、测试、变更流程、提交 |
| 2 | 目标目录的 `README.md` 与同名模块 `.md` | 该模块的口径、跨语言对照、已知缺口（§5 TODO） |
| 3 | **该语义的 Python 实现（spec）与 Python 用例** | 语义以此为准；不要拿其它语言的既有实现反推 spec |
| 4 | 碰到 `docs/finance` 下的 Markdown | 先读 [docs/finance/TRANSCRIBE.md](docs/finance/TRANSCRIBE.md) 的转录标准 |

## 2. 硬约束

| # | 约束 | 细则 |
| --- | --- | --- |
| 1 | **Python 是 spec**，语义、API、默认行为、失败约定一律以它为准；生产实现为 **Rust**，Go / C++ / Zig 为可选对等实现 | [§2.2](CONTRIBUTING.md#22-语言角色与演进顺序) |
| 2 | **不自己造东西**：不造 Python 里没有的结构 / 函数名 / 逻辑；需要新能力先补 Python spec，再推广 | [§4.1](CONTRIBUTING.md#41-总纲snake_case-优先) |
| 3 | **读 spec 代码，不读注释猜**；怀疑 spec 有错时先跑 Python 验证，再与用户商定是否改 spec | [§2.2](CONTRIBUTING.md#22-语言角色与演进顺序) |
| 4 | **注释只说"是什么 / 怎么做 / 为什么这样"**，不写"本轮改了啥、上一版是什么"；docstring 按 `:param:` / `:return:` / `:raises:` 三段 | [§5.1](CONTRIBUTING.md#51-注释只说是什么怎么做)、[§5.1.1](CONTRIBUTING.md#511-三类注释的格式唯一写法) |
| 5 | **通用能力先查 `mpr/base`**，不写私有副本；缺就补 base | [§5.2](CONTRIBUTING.md#52-通用能力优先落-mprbase) |
| 6 | **不擅自加开关**；调试开关一律 `debug_` 前缀 | [§5.3](CONTRIBUTING.md#53-调试开关) |
| 7 | **写盘必须幂等**：同一批输入跑多遍，产物一致 | [§5.4](CONTRIBUTING.md#54-重复触发与幂等) |
| 8 | **文档同批**：新目录带 `README.md`，跨语言模块带同名 `.md`，骨架取 [docs/MODULE-TEMPLATE.md](docs/MODULE-TEMPLATE.md) | [§6](CONTRIBUTING.md#6-文档规范) |
| 9 | **对照表列序固定** `python → rust → c++ → go → zig`，**必实现的是 python 与 rust**；其余（含 `zig`）未实现写 `—` /「未落地」，不许删行删列 | [§6.3](CONTRIBUTING.md#63-模块-md-的五节结构) |
| 10 | **编码与行尾**：UTF-8 无 BOM、LF、末尾一个换行；`.py` 的编码声明写 `UTF-8`；`.bat` / `.cmd` 例外 | [§5.7](CONTRIBUTING.md#57-文件编码与行尾) |
| 11 | **运行用 `python -m`**：`python -m <包>.<模块>`；`python panshi/data/xxx.py` 会让包内相对导入失效 | [§5.5](CONTRIBUTING.md#55-python-包形态与导入) |
| 12 | **卡点先抛"不支持"**：不支持的路径抛明确异常并登记 TODO，不许用空表 / 零值 / 静默降级糊过去；抽象方法体不许写 `...` | [§5.8](CONTRIBUTING.md#58-卡点先抛不支持)、[§5.9](CONTRIBUTING.md#59-抽象接口留给子类实现的方法必须抛异常) |
| 13 | **`temp/` 才是垃圾站**：一次性脚本、中间产物、草稿落 `temp/`，层级复刻源码结构（禁止扁平堆在根），不入库、不进提交，文档与提交信息也不引用其路径 | [§3.5](CONTRIBUTING.md#35-temp仓库的垃圾站)、[§7.2](CONTRIBUTING.md#72-垃圾站temp) |
| 14 | **只在项目目录内写文件**：脚本、临时文件、一次性导出物、缓存一律落 `temp/`（工单导出是工程记录，进 `docs/issues/`，见 §8.1）；**不得在项目目录之外创建或修改任何文件**（家目录、桌面、系统临时目录、外部仓库都不行）。只有用户明确要求时才可写到项目外（如改编辑器配置），并在回复里点名路径 | [§3.5](CONTRIBUTING.md#35-temp仓库的垃圾站) |
| 15 | **文件名**：文档用**串形**（`kebab-case`，半角连字符分隔，不用下划线）；唯一例外是模块档案随代码词干（代码是 snake_case 就跟着） | [§6.6](CONTRIBUTING.md#66-文档文件名用串形) |
| 16 | **先建单**：每项任务先在 Codeberg（`quant1x/foundations`）建 Issue，正文四段（背景 / 需求 / 不在本次范围 / 验收），工单号写进提交信息正文；收尾用 `export` 把它（含评论）落到 `docs/issues/`，与代码同批提交 | [§8.1](CONTRIBUTING.md#81-先建单再动手) |
| 17 | **不擅自 `git commit` / `push` / `rebase`**；提交信息按模板，正文首条写工单号，Windows 下用 `-F` 传文件 | [§10](CONTRIBUTING.md#10-git-提交规范) |
| 18 | **法规转录**：`docs/finance` 下的 Markdown 按 `TRANSCRIBE.md` 执行（全角字母数字转半角、章 `##` / 节 `###`、表格内嵌 HTML），改完 `python scripts/finance_md_check.py` 必须零报错 | [TRANSCRIBE.md](docs/finance/TRANSCRIBE.md) |

## 3. 主题索引

| 我要… | 去哪 |
| --- | --- |
| 查语言最低版本 / 验证环境 | [§2.1](CONTRIBUTING.md#21-最低版本) |
| 判断"同构 / 异构"这类术语怎么用（语义 vs 实现） | [§2.3](CONTRIBUTING.md#23-术语语义与实现) |
| 决定文件放哪、叫什么、包怎么登记 | [§3](CONTRIBUTING.md#3-目录与多语言布局) |
| 临时脚本 / 一次性复现 / 中间产物放哪 | [§3.5](CONTRIBUTING.md#35-temp仓库的垃圾站) |
| 定函数名 / 命名空间 / 标量宽度 | [§4](CONTRIBUTING.md#4-命名与数据契约) |
| 写注释、写 docstring | [§5.1](CONTRIBUTING.md#51-注释只说是什么怎么做)、[§5.1.1](CONTRIBUTING.md#511-三类注释的格式唯一写法) |
| 找某个通用能力该不该落 `mpr/base` | [§5.2](CONTRIBUTING.md#52-通用能力优先落-mprbase) |
| 处理重复触发 / 幂等 | [§5.4](CONTRIBUTING.md#54-重复触发与幂等) |
| 跑 Python、写 import | [§5.5](CONTRIBUTING.md#55-python-包形态与导入) |
| 写模块文档 / 判"算不算完成" | [§6](CONTRIBUTING.md#6-文档规范) |
| 写测试 / 跑覆盖率 | [§7](CONTRIBUTING.md#7-测试规范) |
| 建单 / 立提案 / 变更顺序 | [§8](CONTRIBUTING.md#8-变更流程) |
| 版本、tag、发布 | [§9](CONTRIBUTING.md#9-版本与发布) |
| 写提交信息、处理 Windows 传参 | [§10](CONTRIBUTING.md#10-git-提交规范) |
| 定工作方式（假设 / 简洁 / 精准 / 目标驱动） | [§11](CONTRIBUTING.md#11-工作准则) |

## 4. 常用命令

| 目的 | 命令 |
| --- | --- |
| Python 包化跑用例 | `python -m panshi.cache.cron_test`、`python -m mpr.flag.flag_test`（禁止 `pytest <目录>`） |
| Rust 静态检查 | `cargo fmt --check`、`cargo clippy -- -D warnings` |
| Rust 跑用例 | `cargo test --workspace` |
| Go 跑用例 | `go test ./mpr/flag/... ./mpr/argparser` |
| Zig 跑用例 | `zig build test`（真实下载：`zig build test-live`；单文件仍可 `zig test ...`） |
| C++ 构建与用例 | `conan install . -s build_type=Release -s compiler.runtime=dynamic`，再 `cmake --preset release-dynamic`、`cmake --build --preset release-dynamic` |
| 法规转录自查 | `python scripts/finance_md_check.py` |
| 编码自查（BOM / CRLF） | [§5.7](CONTRIBUTING.md#57-文件编码与行尾) 的 PowerShell 片段 |
| 提交（Windows） | 写入 `.git/msg-<主题>.tmp` 并回读核对后 `git commit -F .git/msg-<主题>.tmp` |
| 建工单 | `labs-git-issue create --title "特性[<scope>]:<一句话>" --body-file docs/issues/draft-<slug>.md --label type/feature` |
| 导出工单 | `labs-git-issue export --index <工单号> --out docs/issues`（全量：`--out docs/issues`，并刷新索引） |
| 查 / 关工单 | `labs-git-issue list --state open`、`... show --index <工单号>`、`... edit --index <工单号> --state closed --label status/done` |
| 发布 | `labs-tool-publish --root .` |

## 5. 交付前自检

1. **语义**：与 Python spec 逐值对拍过（不是"看起来一样"）；有差异先改实现，或与用户商定改 spec。
2. **构建与用例**：相关用例通过（Python 包化、Rust `cargo test`）；跳过项要能说明原因。
3. **注释**：没有"本轮 / 上一版 / 原来 / 曾经"这类变更叙事，docstring 按 [§5.1.1](CONTRIBUTING.md#511-三类注释的格式唯一写法) 的三段写。
4. **文档**：目录 `README.md`、模块 `.md` 的路线图 / 功能表 / 测试 / TODO 与实际一致，无陈旧条目；五门语言的列与行齐全。
5. **编码**：UTF-8 无 BOM、LF、末尾换行（[§5.7](CONTRIBUTING.md#57-文件编码与行尾)）。
6. **提交信息**：符合 `type[language]:summary`，正文分条且首条是工单号，无版本号 / 代理署名（[§10.1](CONTRIBUTING.md#101-提交信息规范)）。
7. **工单**：这轮任务在 Codeberg 有对应 Issue，状态与正文和实际落地一致，且已导出到 `docs/issues/`（[§8.1](CONTRIBUTING.md#81-先建单再动手)）。
