# issues：工单的仓库内记录

本目录是工单的**本地台账**：每张单的正文、属性与评论先落在这里，再同步到托管方（Codeberg）。
本地是源，平台上的 issue 是它的镜像 —— 随代码一起提交，便于离线查阅与对历史做 diff。

## 文件

- `<编号>-<简要标题>.md`：一张工单一个文件。编号由建单接口返回、**原样做前缀**（不补零 —— 编号是对
  方给的不透明字符串，补零等于假设上限；排序看下面的索引）。简要标题取标题里冒号后的主体，保留汉字与
  字母数字、其余字符换成连字符；只看出这张单讲什么，不重复索引里的完整标题。
  文件结构：标题 → 属性表（状态 / 标签 / 里程碑 / 创建 / 关闭 / 链接）→ `## 正文` →
  `## 评论（N）`，评论按时间追加，每条带创建时间与作者。
- `draft-<slug>.md`：建单前的临时草稿，拿到编号后改名为正式文件名。
- `README.md`：本说明与下面的索引，一行一单。

## 流程

五步，多轮调整重复 3→4→5（细则见 [CONTRIBUTING.md](../../CONTRIBUTING.md) §8.1）：

1. 起草台账：正文四段写进 `docs/issues/draft-<slug>.md`；
2. 建单：`--body-file` 用它建 issue，拿返回值把草稿改名为 `<编号>-<简要标题>.md`，属性表补齐，索引补一行；
3. 实现；
4. 补台账：正文直接改文件，新评论追加到 `## 评论` 之下，与代码同一个提交；
5. 同步平台：正文 `edit --body-file`、评论 `comment --body`。

**不从平台导入**：`export` 不是常规步骤（它整份覆盖台账），只在补回从未手改的历史单时用。

## 索引

172、173 是测试 issue，已在平台删除，不留档。

<!--ISSUES_START-->
| 工单 | 标题 | 状态 | 标签 |
| --- | --- | --- | --- |
| [#1](1-codeberg-工单工具-tools-git-codeberg.md) | 任务[tools]:Codeberg 工单工具(tools/git/codeberg) | closed | area/工具 / kind/任务 / status/已完成 |
| [#2](2-统一日历语义契约-一个日期承担哪些角色.md) | 特性[panshi]:统一日历语义契约(一个日期承担哪些角色) | closed | area/数据 / kind/特性 / status/已完成 |
| [#3](3-按规则推导未来交易日历-规则腿.md) | 特性[panshi]:按规则推导未来交易日历(规则腿) | closed | area/数据 / kind/特性 / status/已完成 |
| [#4](4-各地区节假日规则接入-cn-hk-mo-tw-us-gb-sg-jp-gh-dj-sl.md) | 特性[panshi]:各地区节假日规则接入(CN/HK/MO/TW/US/GB/SG/JP/GH/DJ/SL) | closed | area/数据 / kind/特性 / status/已完成 |
| [#5](5-无官方基准地区的验证路径-以加纳为样本.md) | 特性[panshi]:无官方基准地区的验证路径(以加纳为样本) | closed | area/数据 / kind/特性 / status/已完成 |
| [#6](6-接入-bceao-uemoa-八国节假日.md) | 特性[panshi]:接入 BCEAO/UEMOA 八国节假日 | closed | area/数据 / kind/特性 / status/已完成 |
| [#7](7-节假日数据源分层与第三方对账方法.md) | 特性[panshi]:节假日数据源分层与第三方对账方法 | closed | area/数据 / kind/特性 / status/已完成 |
| [#8](8-溯源式记账引擎-无源不入账.md) | 特性[labs/sta]:溯源式记账引擎(无源不入账) | closed | area/会计 / kind/特性 / status/已完成 |
| [#9](9-会计制度与科目按生效区间建模.md) | 特性[labs/sta]:会计制度与科目按生效区间建模 | closed | area/会计 / kind/特性 / status/已完成 |
| [#10](10-合并报表与附注体系.md) | 特性[labs/sta]:合并报表与附注体系 | closed | area/会计 / kind/特性 / status/已完成 |
| [#11](11-民航企业专表-19-张.md) | 特性[labs/sta]:民航企业专表(19 张) | closed | area/会计 / kind/特性 / status/已完成 |
| [#12](12-银行名录与汇率页清单-banks.md) | 特性[panshi]:银行名录与汇率页清单(banks/) | closed | area/数据 / kind/特性 / status/已完成 |
| [#13](13-工单工具的-cli-命名与分发形态.md) | 特性[tools]:工单工具的 CLI 命名与分发形态 | closed | area/工具 / kind/特性 / status/已完成 |
| [#14](14-panshi-作为唯一安装目录-labs-与-mpr-不再随包分发.md) | 任务[ci]:panshi 作为唯一安装目录, labs 与 mpr 不再随包分发 | closed | area/工具 / kind/任务 / status/已完成 |
| [#15](15-sdist-把-docs-labs-mpr-也打进去了-42mb.md) | 缺陷[ci]:sdist 把 docs/labs/mpr 也打进去了(42MB) | closed | area/工具 / kind/缺陷 / status/已完成 |
| [#16](16-接入-gitee-托管方-host-gitee.md) | 特性[tools]:接入 Gitee 托管方(--host gitee) | closed | area/工具 / kind/特性 / status/已完成 |
| [#17](17-把-pypi-发布脚本收进-scripts-并去掉单仓库假设.md) | 任务[scripts]:把 PyPI 发布脚本收进 scripts/ 并去掉单仓库假设 | closed | area/工具 / kind/任务 / status/已完成 |
| [#18](18-panshi-下-tools-目录改名为-tool.md) | 任务[tool]:panshi 下 tools 目录改名为 tool | closed | area/工具 / kind/任务 / status/已完成 |
| [#19](19-按-cron-表达式过期的缓存装饰器.md) | 特性[panshi]:按 cron 表达式过期的缓存装饰器 | closed | kind/特性 / status/已完成 |
| [#20](20-改造为-cargo-工作区并新增-cron-cache-过程宏.md) | 特性[rust]:改造为 Cargo 工作区并新增 cron_cache 过程宏 | closed | area/工具 / kind/特性 / status/已完成 |
| [#21](21-修复-holidays-0-106-默认英文名导致的节假日漏算.md) | 修复 holidays 0.106 默认英文名导致的节假日漏算 | closed | area/数据 / kind/缺陷 / status/已完成 |
| [#22](22-补充周五六双休的地区清单.md) | 补充周五六双休的地区清单 | closed | area/数据 / kind/特性 / status/已完成 |
| [#23](23-为每周休息日抽象-weekend-类.md) | 为每周休息日抽象 Weekend 类 | closed | area/数据 / kind/特性 / status/已完成 |
| [#24](24-按契约-数据-功能拆分-calendar-相关模块.md) | 按契约/数据/功能拆分 calendar 相关模块 | closed | area/数据 / kind/任务 / status/已完成 |
| [#25](25-补上文莱与伊朗两种周末形态.md) | 补上文莱与伊朗两种周末形态 | closed | area/数据 / kind/缺陷 / status/已完成 |
| [#26](26-支持不设每周休息日的地区-澳门.md) | 支持不设每周休息日的地区（澳门） | closed | area/数据 / kind/特性 / status/已完成 |
| [#27](27-收回-weekend-对-calendar-体系的依赖.md) | 收回 weekend 对 calendar 体系的依赖 | closed | area/数据 / kind/任务 / status/已完成 |
| [#28](28-把-weekend-拆成独立模块-不与-calendar-整合.md) | 把 weekend 拆成独立模块，不与 calendar 整合 | closed | area/数据 / kind/任务 / status/已完成 |
| [#29](29-清掉-weekend-模块里残留的-calendar-提法.md) | 清掉 weekend 模块里残留的 calendar 提法 | closed | area/数据 / kind/任务 / status/已完成 |
| [#30](30-引入-workday-工作日规则模块.md) | 引入 workday 工作日规则模块 | closed | area/数据 / kind/特性 / status/已完成 |
| [#31](31-workday-改用-iso-码作键并移除-mopr-依赖.md) | workday 改用 ISO 码作键并移除 mopr 依赖 | closed | area/数据 / kind/任务 / status/已完成 |
| [#32](32-去掉-holiday-rules-与-trading-calendar-对-mopr-的依赖.md) | 去掉 holiday_rules 与 trading_calendar 对 mopr 的依赖 | closed | area/数据 / kind/任务 / status/已完成 |
| [#33](33-去掉-panshi-对-mopr-的全部运行时依赖.md) | 去掉 panshi 对 mopr 的全部运行时依赖 | closed | area/数据 / kind/任务 / status/已完成 |
| [#34](34-补齐-temp-目录使用规范与-codeberg-工单流程.md) | 文档[docs]:补齐 temp 目录使用规范与 Codeberg 工单流程 | closed | kind/文档 / status/已拒绝 |
| [#35](35-edit-单给-label-status-done-无法关单.md) | 缺陷[panshi]:edit 单给 --label status/done 无法关单 | closed | area/工具 / kind/缺陷 / status/已完成 |
| [#36](36-为工单工具增加-github-支持.md) | 特性[panshi]:为工单工具增加 GitHub 支持 | closed | kind/特性 / status/已完成 |
| [#37](37-幂等同步-codeberg-与-github-工单.md) | 特性[panshi]:幂等同步 Codeberg 与 GitHub 工单 | closed | kind/特性 / status/已完成 |
| [#38](38-按源工单顺序同步并输出进度.md) | 特性[panshi]:按源工单顺序同步并输出进度 | closed | kind/特性 / status/已完成 |
| [#39](39-codeberg-issue列表误过滤导致同步数量为零.md) | 缺陷[panshi]:Codeberg issue列表误过滤导致同步数量为零 | closed | kind/缺陷 / status/已完成 |
| [#40](40-工单同步支持以-gitee-为来源-目标可选-github-与-codeberg.md) | 特性[panshi]:工单同步支持以 Gitee 为来源、目标可选 GitHub 与 Codeberg | closed | area/工具 / kind/特性 / status/已完成 |
| [#41](41-将-mpr-存量代码迁入-panshi-mpr.md) | 任务[panshi]:将 mpr 存量代码迁入 panshi/mpr | closed | area/工具 / kind/任务 / status/已完成 |
| [#42](42-清理-panshi-mpr-的-ide-文件头注释.md) | 任务[panshi]:清理 panshi/mpr 的 IDE 文件头注释 | closed | area/工具 / kind/任务 / status/已完成 |
| [#43](43-在-panshi-tool-下补充四个工程工具.md) | 任务[panshi]:在 panshi/tool 下补充四个工程工具 | closed | area/工具 / kind/任务 / status/已完成 |
| [#44](44-补齐目录-readme-与-license-audit-用例.md) | 任务[panshi]:补齐目录 README 与 license_audit 用例 | closed | area/工具 / kind/任务 / status/已完成 |
| [#45](45-新增等保三级与-nist-sp-800-53-iso-27001-三框架映射文档.md) | docs: 新增等保三级与 NIST SP 800-53 / ISO 27001 三框架映射文档 | closed | kind/文档 / status/已完成 |
| [#46](46-版权头与许可证审计跳过-vendor-引入的第三方源码.md) | fix[python]:版权头与许可证审计跳过 vendor 引入的第三方源码 | closed | kind/缺陷 / status/已完成 |
| [#47](47-修正-license-audit-的两处类型检查错误.md) | fix[python]:修正 license_audit 的两处类型检查错误 | closed | kind/缺陷 / status/已完成 |
| [#48](48-清理-panshi-tool-剩余的类型检查错误.md) | fix[python]:清理 panshi/tool 剩余的类型检查错误 | closed | kind/缺陷 / status/已完成 |
| [#49](49-清理-panshi-下-mpr-的类型检查错误.md) | fix[python]:清理 panshi 下 mpr 的类型检查错误 | closed | kind/缺陷 / status/已完成 |
| [#50](50-labs-与-scripts-的类型与校验修正.md) | fix[python]:labs 与 scripts 的类型与校验修正 | closed | kind/缺陷 / status/已完成 |
| [#51](51-工单令牌按仓库域名推导并默认读项目-env.md) | feat[python]:工单令牌按仓库域名推导并默认读项目 .env | closed | kind/特性 / status/已完成 |
| [#52](52-env-优先于系统环境变量并统一读取口.md) | fix[python]:.env 优先于系统环境变量并统一读取口 | closed | kind/缺陷 / status/已完成 |
| [#53](53-repo-缺省时从当前仓库-origin-推导.md) | feat[python]:--repo 缺省时从当前仓库 origin 推导 | closed | kind/特性 / status/已完成 |
| [#54](54-新增-git-pr-功能-先落-codeberg-建-pr.md) | feat[python]:新增 git pr 功能, 先落 Codeberg 建 PR | closed | kind/特性 / status/已完成 |
| [#55](55-为-git-pr-适配-github-建-pr.md) | feat[python]:为 git pr 适配 GitHub 建 PR | closed | kind/特性 / status/已完成 |
| [#56](56-为-git-pr-适配-gitee-建-pr.md) | feat[python]:为 git pr 适配 Gitee 建 PR | closed | kind/特性 / status/已完成 |
| [#57](57-移除-panshi-mpr-的独立-crate-登记.md) | fix[rust]:移除 panshi/mpr 的独立 crate 登记 | closed | kind/缺陷 / status/已完成 |
| [#58](58-把-mpr-收敛为-panshi-的模块.md) | refactor[rust]:把 mpr 收敛为 panshi 的模块 | closed | kind/特性 / status/已完成 |
| [#59](59-商品流通企业会计制度全文缺科目使用说明与报表表体-待补原件后重建.md) | 商品流通企业会计制度全文缺科目使用说明与报表表体，待补原件后重建 | closed | area/数据 / kind/特性 / status/已完成 |
| [#60](60-1998-保险-证券制度-地方教育附加与-2018-银行-保险报表.md) | 原文缺失明细：1998 保险/证券制度、地方教育附加与 2018 银行/保险报表 | open | area/数据 / kind/特性 |
| [#61](61-金融企业会计制度会金报表与财政部原件核对入库.md) | 文档[docs]:金融企业会计制度会金报表与财政部原件核对入库 | closed | area/会计 / kind/文档 / status/已完成 |
| [#62](62-实现-go-flag-风格命令行解析库-python-spec.md) | feat: 实现 Go flag 风格命令行解析库（Python spec） | closed | status/已完成 |
| [#63](63-命令解析库-rust-落地.md) | feat: 命令解析库 Rust 落地 | closed | status/已完成 |
| [#64](64-扩展语言轴线并落地-c-命令解析库.md) | feat: 扩展语言轴线并落地 C++ 命令解析库 | closed | status/已完成 |
| [#65](65-拆分-mpr-为独立模块并重组-crates.md) | refactor: 拆分 mpr 为独立模块并重组 crates | closed | status/已完成 |
| [#66](66-取消-mpr-单独发行-随-panshi-捆绑.md) | chore: 取消 mpr 单独发行，随 panshi 捆绑 | closed | status/已完成 |
| [#67](67-将-flag-收拢到-mpr-flag-目录.md) | refactor: 将 flag 收拢到 mpr/flag 目录 | closed | status/已完成 |
| [#68](68-将-types-迁入-mpr-base.md) | refactor: 将 types 迁入 mpr/base | closed | status/已完成 |
| [#69](69-将-core-从-mpr-迁入-labs.md) | refactor: 将 core 从 mpr 迁入 labs | closed | status/已完成 |
| [#70](70-labs-core-改名为-labs-misc.md) | refactor: labs/core 改名为 labs/misc | closed | status/已完成 |
| [#71](71-将-cargo-toml-的行尾规范回-lf.md) | fix: 将 Cargo.toml 的行尾规范回 LF | closed | status/已完成 |
| [#72](72-将-panshi-macros-调整为-dev-dependency.md) | fix[rust]:将 panshi-macros 调整为 dev-dependency | closed | status/已完成 |
| [#73](73-将工具链升级到-1-100-0.md) | build[rust]:将工具链升级到 1.100.0 | closed | status/已完成 |
| [#74](74-同步财政制度原文缺口的过时表述.md) | docs[multi]:同步财政制度原文缺口的过时表述 | closed | status/已完成 |
| [#75](75-补齐-1993-金融企业会计制度的报表编制说明.md) | docs[multi]:补齐 1993 金融企业会计制度的报表编制说明 | closed | status/已完成 |
| [#76](76-归档-1984-年征收超标准排污费财务管理和会计核算办法.md) | docs[multi]:归档 1984 年征收超标准排污费财务管理和会计核算办法 | closed | status/已完成 |
| [#77](77-同步原文缺口登记的剩余过时表述.md) | docs[multi]:同步原文缺口登记的剩余过时表述 | closed | status/已完成 |
| [#78](78-精简-source-gaps-只保留当前缺口.md) | docs[multi]:精简 source_gaps 只保留当前缺口 | closed | status/已完成 |
| [#79](79-归档财会-2003-17-号证券公司执行金融企业会计制度衔接规定.md) | docs[multi]:归档财会〔2003〕17 号证券公司执行金融企业会计制度衔接规定 | closed | status/已完成 |
| [#80](80-为-49-号补维基文库底稿.md) | docs[multi]:为 49 号补维基文库底稿 | closed | status/已完成 |
| [#81](81-归档财政部官网-49-号原文.md) | docs[multi]:归档财政部官网 49 号原文 | closed | status/已完成 |
| [#82](82-澄清-49-号报表格式由企业会计制度兜底.md) | docs[multi]:澄清 49 号报表格式由企业会计制度兜底 | closed | status/已完成 |
| [#83](83-归档-1993-金融保险企业财务制度.md) | docs[multi]:归档 1993 金融保险企业财务制度 | closed | status/已完成 |
| [#84](84-归档-2024-应用指南汇编-41-章.md) | docs[multi]:归档 2024 应用指南汇编 41 章 | closed | status/已完成 |
| [#85](85-附件去重并核对两份-2026-征求意见稿附件.md) | fix[python]:附件去重并核对两份 2026 征求意见稿附件 | closed | status/已完成 |
| [#86](86-去掉-cas-目录的跨分类重复条目.md) | refactor: 去掉 cas 目录的跨分类重复条目 | closed | status/已完成 |
| [#87](87-同步-source-gaps-与-60-的剩余缺口.md) | docs[multi]:同步 source_gaps 与 #60 的剩余缺口 | closed | status/已完成 |
| [#88](88-将-rust-analyzer-纳入工具链组件.md) | build[rust]:将 rust-analyzer 纳入工具链组件 | closed | status/已完成 |
| [#89](89-对齐-panshi-与-mopr-的-license-工具.md) | fix[python]:对齐 panshi 与 mopr 的 license 工具 | closed | status/已完成 |
| [#90](90-合并-argparse-与-clap-能力的命令行解析器.md) | 特性[labs/argparser]:合并 argparse 与 clap 能力的命令行解析器 | closed | status/已完成 |
| [#91](91-模块文档模板入协作规范并按新规范重写-argparser-文档.md) | 文档[docs]:模块文档模板入协作规范并按新规范重写 argparser 文档 | closed | status/已完成 |
| [#92](92-文档文件名统一用串形并写入协作规范.md) | 文档[docs]:文档文件名统一用串形并写入协作规范 | closed | status/已完成 |
| [#93](93-license-audit-与-license-header-合并为-panshi-tool-license-按库只留最新版本并校验归档一致.md) | 特性[tool]:license_audit 与 license_header 合并为 panshi.tool.license，按库只留最新版本并校验归档一致 | closed | status/已完成 |
| [#94](94-license-audit-待办未区分-扫描环境较旧-与-库已移除-删目录指引会误删已发布归档.md) | 缺陷[panshi]:license audit 待办未区分「扫描环境较旧」与「库已移除」，删目录指引会误删已发布归档 | closed | status/已完成 |
| [#95](95-panshi-tool-各命令行统一支持-v-version.md) | 特性[panshi]:panshi/tool 各命令行统一支持 -V/--version | closed | status/已完成 |
| [#96](96-license-header-空文件不写头-全仓-check-永久报缺失.md) | 缺陷[panshi]:license header 空文件不写头，全仓 --check 永久报缺失 | closed | status/已完成 |
| [#97](97-license-audit-未声明组件的归档目录改为自动删除.md) | 缺陷[panshi]:license audit 未声明组件的归档目录改为自动删除 | closed | status/已完成 |
| [#98](98-license-header-支持忽略清单-ignore-paths.md) | 特性[panshi]:license header 支持忽略清单 [ignore].paths | closed | status/已完成 |
| [#99](99-license-header-配置文件只含-ignore-时的口径与命名.md) | 缺陷[panshi]:license header 配置文件只含 [ignore] 时的口径与命名 | closed | status/已完成 |
| [#100](100-license-header-忽略清单改为锚定-globstar-匹配实现收敛到-mpr-base.md) | 缺陷[panshi]:license header 忽略清单改为锚定 globstar，匹配实现收敛到 mpr/base | closed | status/已完成 |
| [#101](101-globmatch-与忽略清单文档去掉-gitignore-参照.md) | 文档[panshi]:globmatch 与忽略清单文档去掉 gitignore 参照 | closed | status/已完成 |
| [#102](102-globmatch-支持项目根绝对写法-前导.md) | 特性[panshi]:globmatch 支持项目根绝对写法（前导 /） | closed | status/已完成 |
| [#103](103-globmatch-转正到-quant1x-本仓移除并改依赖.md) | 重构[panshi]:globmatch 转正到 quant1x，本仓移除并改依赖 | closed | status/已拒绝 |
| [#104](104-明确本仓是-quant1x-组织的并行研究项目.md) | 文档[panshi]:明确本仓是 quant1x 组织的并行研究项目 | closed | status/已完成 |
| [#105](105-以-pypi-tzdata-wheel-为锚点自建-tzdb-python-与-rust-先行.md) | 特性[data.zone]:以 PyPI tzdata wheel 为锚点自建 tzdb，Python 与 Rust 先行 | closed | status/已完成 |
| [#106](106-tzdb-的-go-对等实现.md) | 特性[data.zone]:tzdb 的 Go 对等实现 | closed | status/已完成 |
| [#107](107-zone-暴露全量时区清单-地区映射移交业务.md) | 特性[data.zone]:zone 暴露全量时区清单，地区映射移交业务 | closed | status/已完成 |
| [#108](108-rust-同步全量时区入口与-region-拆分.md) | 特性[data.zone]:Rust 同步全量时区入口与 region 拆分 | closed | status/已完成 |
| [#109](109-c-对等实现-date-自建-tzdb.md) | 特性[data.zone]:C++ 对等实现（date + 自建 tzdb） | closed | status/已完成 |
| [#110](110-zig-对等实现-只读缓存.md) | 特性[data.zone]:Zig 对等实现（只读缓存） | closed | status/已完成 |
| [#111](111-zig-的-tzdb-下载引导.md) | 特性[data.zone]:Zig 的 tzdb 下载引导 | closed | status/已完成 |
| [#112](112-计算层跨语言对拍样本.md) | 特性[data.zone]:计算层跨语言对拍样本 | closed | status/已完成 |
| [#113](113-rust-go-c-接入跨语言对拍样本.md) | 特性[data.zone]:Rust/Go/C++ 接入跨语言对拍样本 | closed | status/已完成 |
| [#114](114-zig-清理陈旧的-tzdb-锁.md) | 修复[data.zone]:Zig 清理陈旧的 tzdb 锁 | closed | status/已完成 |
| [#115](115-补齐-python-rust-go-的-tzif-读取模块.md) | 特性[data.zone]:补齐 Python/Rust/Go 的 tzif 读取模块 | closed | status/已完成 |
| [#116](116-头文件扩展名统一为-h.md) | 重构[cpp]:头文件扩展名统一为 .h | closed | status/已完成 |
| [#117](117-补-build-zig-zon-骨架.md) | 构建[zig]:补 build.zig.zon 骨架 | closed | status/已完成 |
| [#118](118-补-build-zig.md) | 构建[zig]:补 build.zig | closed | status/已完成 |
| [#119](119-标准流固定-utf-8-不受控制台代码页影响.md) | 缺陷[tool]:标准流固定 UTF-8, 不受控制台代码页影响 | closed | status/已完成 |
| [#120](120-labs-git-issue-show-打印工单正文.md) | 特性[git]:labs-git-issue show 打印工单正文 | closed | status/已完成 |
| [#121](121-license-header-支持-zig-源码.md) | 特性[panshi]:license-header 支持 Zig 源码 | closed | status/已完成 |
| [#122](122-新增版本号比较模块-vercmp.md) | 特性[mpr]:新增版本号比较模块 vercmp | closed | status/已完成 |
| [#123](123-消除-conanfile-py-的-pyright-类型误报.md) | 修复[cpp]:消除 conanfile.py 的 pyright 类型误报 | closed | status/已完成 |
| [#124](124-将-file-py-并入-filesystem-py.md) | 重构[mpr]:将 file.py 并入 filesystem.py | closed | status/已完成 |
| [#125](125-发布工具按步骤提示进度与成功失败.md) | 缺陷[panshi/tool]:发布工具按步骤提示进度与成功失败 | closed | status/已完成 |
| [#126](126-发布工具在-vs-code-与-zed-终端输出被截断.md) | 缺陷[panshi/tool]:发布工具在 VS Code 与 Zed 终端输出被截断 | closed | status/已完成 |
| [#127](127-修正指标函数的类型检查与单行语句告警.md) | 缺陷[labs/formula]:修正指标函数的类型检查与单行语句告警 | closed | status/已完成 |
| [#128](128-twine-上传找不到-dist-下的发行物.md) | 缺陷[panshi/tool/publish]:twine 上传找不到 dist 下的发行物 | closed | status/已完成 |
| [#129](129-go-许可证审计改为只读扫描模块缓存-不再写-go-mod-go-sum.md) | 缺陷[tools]:go 许可证审计改为只读扫描模块缓存, 不再写 go.mod/go.sum | closed | status/已完成 |
| [#130](130-go-许可证审计在本地缓存缺源码时从-pkg-go-dev-补取.md) | 特性[tools]:go 许可证审计在本地缓存缺源码时从 pkg.go.dev 补取 | closed | status/已完成 |
| [#131](131-go-合规信息自动补齐版权-主页并修正-bsd-3-判定.md) | 特性[tools]:go 合规信息自动补齐版权/主页并修正 BSD-3 判定 | closed | status/已完成 |
| [#132](132-各语言许可证审计自动补齐文本与版权-主页-quant1x-实测零待办.md) | 特性[tools]:各语言许可证审计自动补齐文本与版权/主页，quant1x 实测零待办 | closed | status/已完成 |
| [#133](133-rust-闭包组标题改用真标题消除-md036.md) | 修复[python]:Rust 闭包组标题改用真标题消除 MD036 | closed | status/已完成 |
| [#134](134-清理-audit-test-的-pyright-类型告警.md) | 修复[python]:清理 audit_test 的 pyright 类型告警 | closed | status/已完成 |
| [#135](135-归档清理只删除本工具声明过的组件-保留-vendored-目录.md) | 修复[tools]:归档清理只删除本工具声明过的组件，保留 vendored 目录 | closed | status/已完成 |
| [#136](136-量化-c-rust-zig-的原子操作陷阱.md) | 任务[labs/atomic]:量化 C++/Rust/Zig 的原子操作陷阱 | closed | status/已完成 |
| [#137](137-合规骨架按目标项目填充项目信息-并订正本仓-license-版权人.md) | 缺陷[panshi/license]:合规骨架按目标项目填充项目信息,并订正本仓 LICENSE 版权人 | closed | status/已完成 |
| [#138](138-骨架待办改为条件登记-头部元数据齐备时不再写-third-party-todo-md.md) | 缺陷[panshi/license]:骨架待办改为条件登记,头部元数据齐备时不再写 THIRD-PARTY-TODO.md | closed | status/已完成 |
| [#139](139-cargo-metadata-固定-locked-工具链失败改抛-runtimeerror-以便继续其余语言.md) | 缺陷[panshi/license]:cargo metadata 固定 --locked,工具链失败改抛 RuntimeError 以便继续其余语言 | closed | status/已完成 |
| [#140](140-rust-闭包解析固定按已提交-cargo-lock-locked.md) | 任务[license]：Rust 闭包解析固定按已提交 Cargo.lock（--locked） | closed | status/已完成 |
| [#141](141-订正-rust-toolchain-toml-注释的前提与错误断言-同步-contributing-的-rust-基线.md) | 文档[ci]:订正 rust-toolchain.toml 注释的前提与错误断言,同步 CONTRIBUTING 的 Rust 基线 | closed | status/已完成 |
| [#142](142-sdist-不再打包-third-party-下其它语言的许可证归档.md) | 缺陷[python]:sdist 不再打包 third_party 下其它语言的许可证归档 | closed | status/已完成 |
| [#143](143-发布工具在构建后校验-sdist-只含-python-源码与包数据.md) | 特性[panshi]:发布工具在构建后校验 sdist 只含 Python 源码与包数据 | closed | status/已完成 |
| [#144](144-手动更新依赖要求-zip-抬到-9-9-并把过程宏迁到-syn-3.md) | 任务[rust]:手动更新依赖要求,zip 抬到 9.9 并把过程宏迁到 syn 3 | closed | status/已完成 |
| [#145](145-新增以-wal-为核心的崩溃安全页存储.md) | 特性[panshi]:新增以 WAL 为核心的崩溃安全页存储 | closed | kind/特性 / status/已完成 |
| [#146](146-device-提供五语言操作系统页大小.md) | 特性[mpr]:device 提供五语言操作系统页大小 | closed | kind/特性 / status/已完成 |
| [#147](147-wal-补齐-c-go-zig-实现-以-python-为-spec.md) | 特性[multi]:WAL 补齐 C++/Go/Zig 实现（以 Python 为 spec） | closed | kind/特性 / status/已完成 |
| [#148](148-wal-二期-增量页记录-页级-crc-后台刷脏与多进程读.md) | 特性[panshi]:WAL 二期：增量页记录、页级 CRC、后台刷脏与多进程读 | closed | status/已完成 |
| [#149](149-wal-后台刷脏与多进程访问的并发改造.md) | 特性[panshi]:WAL 后台刷脏与多进程访问的并发改造 | closed | status/已完成 |
| [#150](150-补齐组提交-读者跟随-基准与崩溃注入-五语言对齐.md) | 特性[wal]:补齐组提交、读者跟随、基准与崩溃注入，五语言对齐 | closed | status/已完成 |
| [#151](151-清理全仓-pyright-报错.md) | 修复[python]:清理全仓 pyright 报错 | closed | kind/缺陷 / status/已完成 |
| [#152](152-时区模块分阶段改造-参考-iana-localtime.md) | 特性[data]:时区模块分阶段改造（参考 IANA localtime） | closed | status/已完成 |
| [#153](153-新增-slab-内存池.md) | 特性[mpr/base]:新增 slab 内存池 | closed | kind/特性 / status/已完成 |
| [#154](154-zig-无锁-slab-内存池并扩展-python.md) | 特性[mpr/base]:Zig 无锁 slab 内存池并扩展 Python | closed | kind/特性 / status/已完成 |
| [#155](155-slab-mt-的-cpython-扩展绑定.md) | 特性[mpr/base]:slab_mt 的 CPython 扩展绑定 | closed | kind/特性 / status/已完成 |
| [#156](156-bench-按被测对象分目录-内存池基准移入-pool.md) | 重构[labs]:bench 按被测对象分目录, 内存池基准移入 pool | closed | kind/任务 / status/已完成 |
| [#157](157-slab-源码命名收敛-删单线程池-去-mt-扩展用-slab-前缀.md) | 重构[mpr/base]:slab 源码命名收敛, 删单线程池、去 _mt、扩展用 slab_ 前缀 | closed | kind/任务 / status/已完成 |
| [#158](158-slab-分配热路径拆慢路径-把大栈帧从每次调用里摘掉.md) | 优化[mpr/base]:slab 分配热路径拆慢路径, 把大栈帧从每次调用里摘掉 | closed | kind/任务 / status/已完成 |
| [#159](159-建立-wal-基准目录.md) | 任务[labs/bench]:建立 WAL 基准目录 | closed | status/已完成 |
| [#160](160-多语言-cpu-火焰图与-pgo-采集.md) | 特性[tools]:多语言 CPU 火焰图与 PGO 采集 | closed | status/已完成 |
| [#161](161-完善-labs-git-issue-帮助中的默认值说明.md) | 任务[tools]:完善 labs-git-issue 帮助中的默认值说明 | closed | status/已完成 |
| [#162](162-c-选-wheel-的后缀比较恒不成立.md) | 缺陷[panshi/data]:C++ 选 wheel 的后缀比较恒不成立 | closed | kind/缺陷 / status/已完成 |
| [#163](163-新增-simd-batch-原语-以-xsimd-14-3-0-为锚点先落地-zig-实现.md) | 特性[mpr/simd]:新增 SIMD batch 原语, 以 xsimd 14.3.0 为锚点先落地 Zig 实现 | closed | kind/特性 / status/已完成 |
| [#164](164-flag-补齐自定义-value-与-visit-visitall.md) | 特性[zig]:flag 补齐自定义 Value 与 visit/visitAll | closed | kind/特性 / status/已完成 |
| [#165](165-vercmp-补-zig-对等实现.md) | 特性[zig]:vercmp 补 Zig 对等实现 | closed | kind/特性 / status/已完成 |
| [#166](166-工单记录落-docs-issues-并新增-export-子命令.md) | 文档[repo]:工单记录落 docs/issues 并新增 export 子命令 | closed | status/已完成 |
| [#167](167-show-不打印工单评论.md) | 缺陷[tools]:show 不打印工单评论 | closed | status/已完成 |
| [#168](168-工单评论分页在正好-50-条时死循环.md) | 缺陷[tools]:工单评论分页在正好 50 条时死循环 | closed | kind/缺陷 / status/已完成 |
| [#169](169-export-与-show-不透传-repo-跨仓导出取错库.md) | 缺陷[tools]:export 与 show 不透传 --repo，跨仓导出取错库 | closed | kind/缺陷 / status/已完成 |
| [#170](170-show-与-export-共用一套渲染-属性表补指派与截止.md) | 任务[tools]:show 与 export 共用一套渲染，属性表补指派与截止 | closed | kind/任务 / status/已完成 |
| [#171](171-评论超过-50-条只归档前-50-条-缺-since-续取与总数校验.md) | 缺陷[tools]:评论超过 50 条只归档前 50 条，缺 since 续取与总数校验 | closed | kind/缺陷 / status/已完成 |
| [#174](174-sdist-校验认不出-setuptools-c-扩展且误指-manifest.md) | 缺陷[tools]:sdist 校验认不出 setuptools C 扩展且误指 MANIFEST | closed | area/工具 / kind/缺陷 / status/已完成 |
| [#175](175-工单归档文件名带简要标题.md) | 文档[tools]:工单归档文件名带简要标题 | closed | area/工具 / kind/文档 / status/已完成 |
| [#176](176-导出按台账命名规则落盘并修异常出口.md) | 缺陷[tools]:导出按台账命名规则落盘并修异常出口 | closed | area/工具 / kind/缺陷 / status/已完成 |
| [#177](177-发行物取消-slab-的-c-扩展模块.md) | 任务[python]:发行物取消 slab 的 C 扩展模块 | closed | area/工具 / kind/任务 / status/已完成 |
| [#178](178-约束最低-rust-版本并收紧依赖到-patch-级.md) | 任务[rust]:约束最低 Rust 版本并收紧依赖到 patch 级 | closed | area/工具 / kind/任务 / status/已完成 |
| [#179](179-发布清理步骤跟随悬空符号链接崩溃.md) | 缺陷[tools]:发布清理步骤跟随悬空符号链接崩溃 | closed | area/工具 / kind/缺陷 / status/已完成 |
| [#180](180-独立实现-yaml-读取与保注释格式化.md) | 特性[mpr]:独立实现 YAML 读取与保注释格式化 | closed | area/工具 / kind/特性 / status/已完成 |
| [#181](181-补-mpr-yaml-的-rust-对等实现.md) | 特性[mpr]:补 mpr.yaml 的 Rust 对等实现 | closed | area/工具 / kind/特性 / status/已完成 |
| [#182](182-补-mpr-yaml-的-c-go-zig-对等实现.md) | 特性[mpr]:补 mpr.yaml 的 C++ / Go / Zig 对等实现 | closed | area/工具 / kind/特性 / status/已完成 |
| [#183](183-补齐-mpr-yaml-的-rust-区域覆盖与-c-覆盖率.md) | 特性[mpr]:补齐 mpr.yaml 的 Rust 区域覆盖与 C++ 覆盖率 | closed | area/工具 / kind/特性 / status/已完成 |
| [#184](184-补齐-mpr-yaml-的-c-分支覆盖.md) | 特性[mpr]:补齐 mpr.yaml 的 C++ 分支覆盖 | closed | area/工具 / kind/特性 / status/已完成 |
| [#185](185-补齐-mpr-yaml-的-zig-行覆盖.md) | 特性[mpr]:补齐 mpr.yaml 的 Zig 行覆盖 | closed | area/工具 / kind/特性 / status/已完成 |
| [#186](186-支持锚点-别名-core-标签与多文档流.md) | 特性[mpr/yaml]:支持锚点、别名、core 标签与多文档流 | closed | area/工具 / kind/特性 / status/已完成 |
| [#187](187-支持合并键.md) | 特性[mpr/yaml]:支持合并键 << | closed | area/工具 / kind/特性 / status/已完成 |
| [#188](188-支持复杂键.md) | 特性[mpr/yaml]:支持复杂键 ? | closed | area/工具 / kind/特性 / status/已完成 |
| [#189](189-日期标量按-pyyaml-口径解析成-date.md) | 特性[mpr/yaml]:日期标量按 PyYAML 口径解析成 date | closed | area/工具 / kind/特性 / status/已完成 |
| [#190](190-调用方从-pyyaml-切换到-mpr-yaml.md) | 特性[mpr/yaml]:调用方从 PyYAML 切换到 mpr.yaml | closed | area/工具 / kind/特性 / status/已完成 |
| [#191](191-config-从-base-迁出-与-base-同级.md) | 重构[mpr]:config 从 base 迁出，与 base 同级 | closed | area/工具 / kind/任务 / status/已完成 |
| [#192](192-功能表补配置项样本-todo-收口.md) | 文档[mpr/yaml]:功能表补配置项样本，TODO 收口 | closed | area/工具 / kind/文档 / status/已完成 |
| [#193](193-标准库-csv-读写.md) | 特性[mpr/csv]:标准库 CSV 读写 | closed | area/工具 / kind/特性 / status/已完成 |
| [#194](194-零拷贝读取与泛型行类型.md) | 特性[mpr/csv]:零拷贝读取与泛型行类型 | closed | area/工具 / kind/特性 / status/已完成 |
| [#195](195-c-对等实现.md) | 特性[mpr/csv]:C++ 对等实现 | closed | area/工具 / kind/特性 / status/已完成 |
| [#196](196-rust-对等实现.md) | 特性[mpr/csv]:Rust 对等实现 | closed | area/工具 / kind/特性 / status/已完成 |
| [#197](197-go-zig-对等实现.md) | 特性[mpr/csv]:Go / Zig 对等实现 | closed | area/工具 / kind/特性 / status/已完成 |
| [#198](198-mpr-csv-五语言基准.md) | 特性[bench]:mpr/csv 五语言基准 | closed | area/工具 / kind/特性 / status/已完成 |
| [#199](199-mpr-csv-rust-c-吞吐优化.md) | 优化[multi]:mpr/csv Rust 与 C++ 的解析 / 格式化吞吐 | closed | area/工具 / kind/特性 / status/已完成 |
| [#200](200-mpr-csv-python-c-go-zig-的格式化与零拷贝吞吐.md) | 优化[multi]:mpr/csv Python / C++ / Go / Zig 的格式化与零拷贝吞吐 | closed | area/工具 / kind/特性 / status/已完成 |
| [#201](201-mpr-simd-支持非-x86-64-构建.md) | 修复[rust]:mpr/simd 支持非 x86_64 构建（走通用实现） | closed | area/工具 / kind/缺陷 / status/已完成 |
| [#202](202-simd-补-c-rust-go-基准与-arm64-数据.md) | 特性[bench]:simd 补 C++ / Rust / Go 基准与 arm64 数据 | closed | area/工具 / kind/特性 / status/已完成 |
| [#203](203-wal-补-arm64-构建与用例-补四语言-arm64-基准.md) | 修复[multi]:WAL 补 arm64 构建与用例，补四语言 arm64 基准 | closed | area/数据 / kind/缺陷 / status/已完成 |
| [#206](206-amd64-补-c-csv-parser-对照与复测.md) | 文档[bench]:amd64 分册补 C++ csv-parser 对照与复测 | closed | area/工具 / kind/文档 / kind/特性 / status/已完成 |
| [#207](207-补-ben-strasser-fast-cpp-csv-parser-对照.md) | 特性[bench]:csv C++ 对照补 Ben Strasser 的 fast-cpp-csv-parser | closed | area/工具 / kind/特性 / status/已完成 |
| [#208](208-mpr-csv-c-loads-去掉按剩余输入预留的转义字段缓冲.md) | 优化[cpp]:mpr/csv C++ loads 去掉按剩余输入预留的转义字段缓冲 | closed | area/工具 / kind/特性 / status/已完成 |
| [#209](209-mpr-csv-rust-loads-去掉按剩余输入预留的缓冲.md) | 优化[rust]:mpr/csv Rust loads 去掉按剩余输入预留的缓冲 | closed | area/工具 / kind/特性 / status/已完成 |
| [#210](210-csv-基准说明补-zig-的-arena-分配与计时窗口.md) | 文档[bench]:csv 基准说明补 Zig 的 arena 分配与计时窗口 | closed | area/工具 / kind/文档 / status/已完成 |
| [#211](211-把-md2pdf-整理为-labs-md2pdf-工具.md) | 特性[panshi/tool]:把 md2pdf 整理为 labs-md2pdf 工具 | closed | kind/特性 / status/已完成 |
| [#212](212-labs-run-module-显式优先运行仓库内代码.md) | 特性[panshi]:labs-run-module 显式优先运行仓库内代码 | closed | status/已完成 |
| [#213](213-cargo-lock-升-serde-系三件套到-1-0-230.md) | 任务[rust]:Cargo.lock 升 serde 系三件套到 1.0.230 | closed | status/已完成 |
| [#214](214-工单台账与代码同批提交.md) | 文档[docs]:工单台账与代码同批提交 | closed | area/工具 / kind/文档 / status/已完成 |
| [#215](215-在-panshi-tool-下新增-archify-架构图渲染工具.md) | 特性[panshi]:在 panshi/tool 下新增 archify 架构图渲染工具 | closed | kind/特性 / status/已完成 |
| [#216](216-为-archify-工具增加上游裁剪构建-产出独立架构图-cli.md) | 特性[panshi]:为 archify 工具增加上游裁剪构建，产出独立架构图 CLI | closed | kind/特性 / status/已完成 |
<!--ISSUES_END-->
