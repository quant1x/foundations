# Changelog
All notable changes to this project will be documented in this file.

## [Unreleased]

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


[Unreleased]: https://codeberg.org/quant1x/foundations/compare/v0.1.0...HEAD
[0.1.0]: https://codeberg.org/quant1x/foundations/compare/v0.0.0...v0.1.0
[0.0.0]: https://codeberg.org/quant1x/foundations/releases/tag/v0.0.0
