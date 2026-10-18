# Changelog
All notable changes to this project will be documented in this file.

## [Unreleased]

## [0.1.3] - 2026-10-18
### Changed
- docs[multi]:新增 docs/finance 并收录 CAS_IFRS 转换调整分录手册
  - 建立 docs/finance 目录, 按"跨品种财务口径"定位收纳财务资料
  - 收录 CAS_IFRS_转换调整分录手册.xlsx(CAS 与 IFRS 转换调整分录)
- docs[multi]:docs/finance 建文档索引并将资料改为 ASCII 文件名
  - 新增 README.md: 定位为跨品种财务口径资料, 只收原始资料与口径说明
  - 索引登记 cas_ifrs_adjusting_entries.xlsx 的主题与来源
  - 文件名由中文改为 ASCII 小写下划线, 避免脚本与跨平台工具处理麻烦
  - 改名为 git mv, 保留文件历史关系
- feat[python]:新增 casc 准则同步脚本
  - scripts/casc_sync.py 把抓取/转换/索引三件事收成单文件, 供不定期同步
  - 三个栏目(准则/解释/其他规定)配置化, 支持 --dry-run 与 --only
  - 内容未变不写盘, 末行统计新增/更新/未变/失败
  - README 索引段按 casc-index 标记重建, 标记外的手写内容不受影响
  - 附件 PDF/DOCX 转文本, 二进制只落 temp 不入库; .doc 仅登记链接
  - 站点导航与条目混排, 按导航块 URL 集合排除非条目(机构简介等)
- docs[multi]:收录企业会计准则、解释与其他规定原文及索引
  - docs/finance/cas 共 104 份 markdown: 准则 59、解释 20、其他规定 25
  - 正文取自 casc.org.cn 条目页, 章与附录提升为二级标题
  - 解释与其他规定多为印发通知, 准则正文取自附件并转成文本
  - 无法转换的 .doc 与失效附件在文末标注, 仅登记链接
  - README 新增解释与其他规定两个索引章节, 三章索引交由 casc-index 标记托管
- refactor[python,go]:把 base 与 q1x 的子目录并入 mpr
  变更概述:
  - 仓库根的 base/scoring 迁至 mpr/scoring, 根目录不再有 base/
  - q1x/base、q1x/core 迁至 mpr/base、mpr/core, q1x 包随之删除
  - python 侧绝对导入由 q1x.* 改为 mpr.*

  涉及语言与文件范围:
  - python: mpr/base 16 个文件、mpr/core 14 个文件, 其中 10 个文件的导入前缀改写
  - go: mpr/scoring 3 个源文件, 包名仍为 scoring, 无内部导入

  语义一致性:
  - 只改目录位置与导入前缀, 未触碰任何逻辑; go 侧包名、实现与测试均未改动

  验证方式:
  - python -m compileall mpr 通过
  - import mpr.base、mpr.core.waves、mpr.base.exchange 正常
  - go build ./mpr/scoring 与 go test ./mpr/scoring 通过
- chore[python]:重写 pyproject 的包清单与依赖, 清掉从 mopr 拷来的残留
  - 删除不存在的 foundations.* 包清单, packages 收敛为 mpr/mpr.base/mpr.core/panshi/panshi.data
  - 删除 package-dir 与 package-data 整段映射(包名与目录名一致, 无需映射)
  - 删除指向 mopr.tools.* 的三个入口点: mopr 是 PyPI 上的独立工具库, 入口由该包自己提供
  - 依赖按源码真实 import 重建, 补 mopr>=0.0.99(panshi.data 用其 io/config/base)
  - TA-Lib、akshare、matplotlib、tqdm 移入 optional extra full, pdfminer.six 移入 scripts
  - 验证: pip wheel 构建成功, METADATA 的 Requires-Dist 与 Provides-Extra 符合预期
- release version 0.1.3

## [0.1.2] - 2026-10-17
### Changed
- refactor[python]:日历位掩码枚举 CalendarProperty 更名 CalendarType
  - CalendarType 语义是"日历的类型"(自然日/工作日/交易日/结算日等), 原 Property 易与叠加属性混淆
  - calendar.py 内类定义、类型注解、docstring 与 MarketCalendar 全量改名
  - README 日历契约章节与示例同步为新名
  - 验证: 冒烟验证 import/select/test/latest 按位筛选与越界返回均符合预期
- feat[python]:新增 panshi 交易日历模块(规则推导 + CN 事实数据接入)
  - CalendarType 收为 WORK / EQUITY / FX 位加 WEEKEND 高位, "不在册"改用 None 表示
  - TradingCalendar 按 holidays 库清单与"名字 -> 掩码"表逐日推导, 补假按地区分
  - 新增 fact_trading_days: 读 ~/.mopr/meta/calendar 的 cn / sse 交易日序列, 历史段 EQUITY 以序列为准, 未来段仍按规则推, WORK / FX 不受影响
  - 汇市仍由规则表加 CFETS 官方休市日; 美股未接事实数据
  - 文档: holidays.md 总纲与各地区明细, holidays-chn.md 补股市口径对齐表
  - 验证: 2015 ~ 2025 年 EQUITY 与 cn 序列逐日全中(规则原本多标 2015-09-03 / 2020-01-31 / 2024-02-09 三天), 汇市逐日结果与接入前一致
- chore[python]:补充 pyright 静态检查配置
  - pyproject.toml 新增 [tool.pyright] 一节, 固定 pythonVersion 与 typeCheckingMode
  - 编辑器与本地检查按同一口径做类型分析
- release version 0.1.2

## [0.1.1] - 2026-10-16
### Changed
- feat[rust]:初始化 rust crate 于仓库根, 当前只收录 panshi
  - Cargo.toml 声明 foundations crate, [lib] path 指向仓库根的 lib.rs
  - lib.rs 只声明 pub mod panshi, 模块按同名目录展开到 panshi/mod.rs
  - .gitignore 补 Cargo.lock: 库按惯例不入库锁文件
  - 验证: cargo check 通过
- refactor[python]:日历本体改为抽象基类 Calendar, 位掩码更名 CalendarProperty
  - 新增 Calendar(ABC): mask_of/select 为抽象方法, test/latest 由其派生
  - MarketCalendar 改为 Calendar 的预计算实现, 注册表现面向 Calendar 存取
  - 原模块级 get_latest_date 删除, 查询改由日历对象自身的 latest 承担
  - 验证: py_compile 通过, 冒烟覆盖按位筛选/越界 NONE/无结果 None/ABC 不可实例化
- docs[multi]:同步 rust 布局与日历契约说明, 补写文件回读 SOP
  - README 补 Cargo.toml/lib.rs/panshi/mod.rs 布局与 cargo check 快速开始
  - README 的日历章节改写为 CalendarProperty 位掩码与 Calendar 抽象基类两层
  - AGENTS.md 增补覆写已存在文件要先删再写或回读全文的 SOP(源码被串改实例)
- docs[multi]:修正写文件 SOP 中反复复用同一路径的处理方式
  - 实测同一路径(如 .git/commit-msg.tmp)即便先删再写仍会混入上一次内容
  - 改为要求每次换新文件名, 源码覆写才用先删再写
- chore[rust]:锁定 rust 工具链版本为 1.98.1
  - rust-toolchain.toml 固定 channel 与 rustfmt/clippy 组件, profile 取 minimal
  - rustup 首次执行 cargo 命令时自动安装该版本, 保证开发/CI/生产构建一致
- feat[python]:收录跨语言标量类型契约 mpr/types
  - types.py 声明 i8/u8/../f32/f64 与 SCALAR_SPECS, 作为其它语言等价实现的唯一权威
  - 显式构造按固定位宽截断, 平台相关类型落边界统一收敛为 u64/i64
  - types.md 记录命名对齐规则、浮点饱和语义、测试清单与后续 TODO
- chore[python,rust]:统一源码版权头部为 MIT
  变更概述:
  - 三个 python 文件的 SPDX 标识由 AGPL-3.0-only 改为 MIT, 与仓库根 LICENSE 对齐
  - 两个 rust 文件补上版权与 SPDX 头部

  涉及语言与文件范围:
  - python: .githooks/commit_msg_check.py, .githooks/text_check.py, mpr/types.py
  - rust: lib.rs, panshi/mod.rs

  语义一致性:
  - 仅改动文件头部注释, 不涉及任何代码逻辑, 各语言行为不变

  验证方式:
  - python -m py_compile 三个 python 文件通过
  - cargo check 通过
- release version 0.1.1

## [0.1.0] - 2026-10-16
### Changed
- Initial commit
- feat[multi]: 暂存部分代码
- chore[multi]:新增 commit-msg 与 pre-commit 编码校验钩子
  - commit-msg 以 round-trip 反推识别 GBK/CP1252 等乱码链, 并拒绝 NUL/U+FFFD/私有区字符
  - commit-msg 追加禁止 Co-authored-by 与 Copilot/AI 署名的尾部约束
  - pre-commit 在暂存内容中拦截新混入的 BOM
  - 钩子经 core.hooksPath=.githooks 启用, Windows 下回退到 py -3 调用
- refactor[python]:重写 panshi 日历契约为基准类型加叠加属性的双枚举结构
  - CalendarKind 收窄为自然日/工作日/交易日三级互斥基准, 取值有序可比较收窄程度
  - CalendarProperty 改用 IntFlag 位掩码叠加结算日/报告日/财务日, 与基准类型正交
  - MarketCalendar 按日期升序保存与日期对齐的属性掩码, 提供 mask_of/test/select
  - 注册表键改为 (交易所代码, CalendarKind), 查询入口 get_latest_date 支持属性过滤
  - 修正原文缺失 bisect 导入、模块级调用未定义函数导致文件无法 import 的问题
  - 验证: 冒烟验证 select/test 按位筛选、越界返回 None、三级基准可比较均符合预期
- docs[multi]:新增 AGENTS.md 作业规范与 README.md 项目说明
  - AGENTS.md 约定编码前思考/简洁优先/精准修改/目标驱动执行四节作业准则
  - AGENTS.md 追加 git 提交规范: type[language]:中文摘要 主题模板与 Windows 下以 -F 传文件的约定
  - README.md 明确 python 为 spec、rust 为生产实现的双语言分工与四条一致性规则
  - README.md 声明当前仅收录 panshi(磐石), q1x/mpr/base 等为存量代码
  - README.md 记录 Rust crate 位置待定, 倾向 panshi-rs/ 与 packages 顶层并列
- refactor[python]:合并日历的类型与属性为单一 Calendar 位掩码枚举
  - CalendarKind 与 CalendarProperty 合并为 Calendar(IntFlag), 一位代表一个角色
  - 位序维持收窄关系: 自然日 < 工作日 < 交易日, 其后依次为结算日/报告日/财务日
  - 注册表维度由 (交易所, 日历类型) 收敛为按交易所单份日历, 每个日期携带角色掩码
  - get_latest_date 改以 roles 位组合过滤, select/test 同步按包含语义筛选
  - README.md 的日历章节同步为单枚举写法
  - 验证: 冒烟覆盖按位筛选/test/越界返回 NONE/无结果返回 None/位序比较, 均符合预期
- chore[python]:收录此前未跟踪的 mpr 包占位
  - mpr/__init__.py 为空占位文件, 一直未被版本管理, 补纳入仓库
  - 未在 pyproject.toml 的 packages 中登记, 暂不作为分发包
- docs[multi]:补充提交前回读临时消息文件的 SOP 与踩坑记录
  - Windows 传递约定新增第 2 步: -F 之前先 head/wc -c 回读临时文件再提交
  - 新增"临时文件必须先回读, 为什么"小节, 记录两条报文交错污染同一提交对象的实例
  - 给出污染已入库的收场三步: 重写并回读 --amend -F 后 git log 复核(仅限未 push)
  - 提交前 Checklist 追加临时文件回读核对一项
- release version 0.1.0


[Unreleased]: https://codeberg.org/quant1x/foundations/compare/v0.1.3...HEAD
[0.1.3]: https://codeberg.org/quant1x/foundations/compare/v0.1.2...v0.1.3
[0.1.2]: https://codeberg.org/quant1x/foundations/compare/v0.1.1...v0.1.2
[0.1.1]: https://codeberg.org/quant1x/foundations/compare/v0.1.0...v0.1.1

[0.1.0]: https://codeberg.org/quant1x/foundations/releases/tag/v0.1.0
