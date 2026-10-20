# Changelog
All notable changes to this project will be documented in this file.

## [Unreleased]

## [0.1.8] - 2026-10-20
### Changed
- feat[python]:新增每股收益与股本登记
  - eps.py: 加权平均股数按天算, 股数变更登记"变更后的累计股数", 不写增量
  - 基本 EPS = 归母净利润 ÷ 加权股数; 稀释按契约 dilutive_shares, 未给则等于基本
  - data/report/shares.yaml 默认空: 演示主体都是有限责任公司, 附注直接写"不适用"
  - 附注新增第十一节; 登记日之前取股数、变更日倒序、重复登记一律拒绝
  - 新增 A117: 1000→1200 股加权 1100.82、基本 9.08、稀释 8.33; 无登记写不适用
  - 验证: python scripts/sta_check.py 通过(A0-A117 共 118 项)
- release version 0.1.8

## [0.1.7] - 2026-10-20
### Changed
- feat[python]:账面价值法偏差按折价/溢价分级
  - 折价超 10%: 发 BookValueDivergence 告警, 差额会抬进合并权益、污染合并价差
  - 溢价超 20%: 只记诊断, 不发告警, 差额进商誉、合并价差本身干净
  - worksheet 返回 diagnostics, 把每条边的方向与偏差留成结构化数据
  - A114 断言: 溢价场景零告警且诊断只有 premium; 折价场景必须报 S1->S2 -33.3%
  - DESIGN 改成两级阈值表, 并写明购买法已实现、告警建议可执行
  - 验证: python scripts/sta_check.py 通过(A0-A114 共 115 项)
- feat[python]:不再满足条件时退出持有待售
  - 新增 unclassify: 按"假定从未划分"计量, 重分类回 1601/1602 并冲销 1481
  - 持有期间未提的折旧一次性补提(折旧费用科目), 已计提减值随分类转回一并冲回
  - 三张凭证各管一件事, 不轧成一张轧差凭证; 按凭证号幂等, 已转回再转直接拒绝
  - 新增 A115: 净值等于"假定未划分"的金额, 6701 清零, 重复转回被拒
  - DESIGN 与模块说明同步, 待办里"不再满足条件转回"一项关闭
  - 验证: python scripts/sta_check.py 通过(A0-A115 共 116 项)
- feat[python]:未实现利润按期末结存比例拆分
  - eliminations 新增 ledgers 参数: 比例 = min(1, 买方期末存货 ÷ 本期内部购入净额)
  - 同一买方多笔内部采购按比例分摊; 全部售出时不冲回, 全部结存时全额冲回
  - 拿不到账套时退回旧口径(全额冲回), 不静默变成零
  - consolidated_summary / 合并利润表 / 年度比较 / A29 四处调用点补传账套
  - 新增 A116: 存一半冲 2500、全存冲 5000、全售不冲、无账套退回 5000
  - 验证: python scripts/sta_check.py 通过(A0-A116 共 117 项)
- release version 0.1.7

## [0.1.6] - 2026-10-20
### Changed
- fix[python]:合并报表不再跨主体抵消应交税费
  - consolidated 先按主体把应交税费轧差, 借方净额改记 TAX-ASSET 明细, 不与他人对冲
  - 报表层把该明细单列为「留抵税额」资产项, 应交税费按毛额列负债, 两侧同增
  - 报表 API 新增 extra_assets, 只用于外部送入的资产列项, 不参与科目映射
  - A107 收紧: 资产/负债抵销各等于内部往来 5300, 不再含税额轧差
  - 新增 A113: 上海留抵 1552.32 与北京应交 5892.56 各列一侧, 合并合计 331414.82/27192.56
  - 验证: python scripts/sta_check.py 通过(A0-A113 共 114 项)
- fix[python]:外币中间层投资按折算后金额抵销
  - worksheet 抵销改用 investment_at: 持有方为外币时, 长期投资按期末汇率折算,
    与资产负债表上那笔投资同口径; 此前用记账金额抵销, 资产与权益差一个折算差
  - translate_balances 增加 rate_day 参数, 供"取得日余额按当期汇率再折一次"使用
  - 外币多层持股的成分分列仍未放开: 增量口径把取得日净资产的折算差留在合并价差,
    注释写明, equity 侧继续显式拒绝
  - 验证: python scripts/sta_check.py 通过(A0-A113 共 114 项)
- feat[python]:成分归属改为按功能货币拆分后折算
  - 新增 attribute_components: 每个主体先取本币成分, 减取得日成分, 再按成分汇率折一次
  - 取得日净资产按取得日汇率固化, 其重折差归 OCI, 不再落进合并价差
  - 折算差额剔除被抵销内部投资自身的折算差, 避免同一笔汇率变动重复计量
  - worksheet 统一调用该函数, 删掉原"子节点成分差"递归与单币种分支
  - 单层/同币种自然退化: 折算率为 1、无可剔投资, 三层人民币用例与旧口径逐分相同
  - 新增 A114: 人民币基线逐分不变; 外币两层合并价差 = 商誉 280; 取得日留存只把汇率变动计入 OCI
  - 验证: python scripts/sta_check.py 通过(A0-A114 共 115 项)
- feat[python]:账面价值法投资偏差告警
  - 新增 check_book_value: 投资与"持股×取得日净资产"偏离超 10% 时发
    BookValueDivergence 告警, 不阻塞运行, 打出投资、应享净资产、持股与偏差百分比
  - 注释补上 OCI 的构成示例: 0.8×(50−35) + 0.56×50 = 12 + 28 = 40
  - A114 增加两条断言: 一致边只有商誉告警, 折价收购边必须报 -33.3%
  - DESIGN 写明告警阈值与"合并价差 -98"的拆解
  - 验证: python scripts/sta_check.py 通过(A0-A114 共 115 项)
- release version 0.1.6

## [0.1.5] - 2026-10-20
### Changed
- feat[python]:新增合并现金流量表附注
  - notes.consolidated_cashflow_note：折算政策、汇率来源、汇率影响行调节、
    内部收付抵消明细与 OCI 边界五项披露
  - 数字全部取自主表：流量/余额来自 statements.consolidated_cashflow，
    OCI-FX 余额来自 multi.consolidated，不另算一套口径
  - 政策随 rate_policy 变化（期间平均 / 交易发生日即期），期间标签与抵消
    范围随 period 走
  - 接口新增 /api/consolidations/<id>/cashflow-note，返回 JSON + markdown
  - A85 校验：政策与来源披露、五个金额与恒等式、抵消台账逐个列出、
    OCI 与合并试算一致、换政策/换期间后数字仍与主表一致
  - 文档验收编号同步到 A0–A85；验证 python scripts/sta_check.py，86 项全绿
- feat[python]:新增注销清算的结清检查与剩余财产分配
  - 新增 liquidation.py：outstanding 逐项列出未处置的非现金资产、未清偿负债、
    未结转的损益与成本（按试算平衡取数，旧制度科目码不会漏掉）
  - distribute_remainder 只在终止日执行：先要求上述事项全为零，再按各权益科目
    账面余额逐项冲销、现金按各现金科目转出；借贷必须自然相等，不做轧差
  - 分配凭证 LIQUIDATE-* 按筹资活动进入现金流量表；重复执行返回 None
  - 处置资产、清偿债务、清算费用仍是普通票据，系统不假设按账面价值变现，
    也不虚设处置损益；被合并主体走承接而不是注销分配
  - 新增 A86：干净账套分尽后现金与权益归零、四类拒绝路径（资产/成本/终止日前/
    被合并）、现金流量表列报为筹资活动、重复分配不重复出表
  - 文档验收编号同步到 A0–A86；验证 python scripts/sta_check.py，87 项全绿
- feat[python]:新增吸收合并的账面价值余额划转
  - 新增 merger.py：同一控制下把转出方的资产、负债、权益按账面价值逐科目搬到
    承接方，转出方归零，承接方等额承接，不确认损益、不产生新的计量基础
  - 与注销清算严格分开：注销是权益与现金对冲归零，合并是余额原样承继
  - 前置条件：合并日 = 生命周期终止日、承接方一致且可记账、双方本位币与会计
    制度一致、损益与成本已结转、内部往来已结清；任一项不满足直接拒绝
  - 权益按原科目承接，不在划转里重划注册资本；合并协议另有约定的单独出调整凭证
  - 转出/转入凭证 TRANSFER-OUT-* / TRANSFER-IN-* 成对生成；幂等，只有一侧入账
    视为数据缺陷
  - 新增 A87：转出方清零、承接方等额、辅助核算保留、凭证无损益科目、重复划转
    返回 None，以及承接方不符/内部往来/损益未结转三类拒绝
  - 文档验收编号同步到 A0–A87；验证 python scripts/sta_check.py，88 项全绿
- feat[python]:新增画像/生命周期/词表只读接口
  - GET /api/entities/<id>/profile：按 as_of 返回当日事实画像、推导出的准则口径、
    申报期限与全部版本段
  - GET /api/entities/<id>/lifecycle：返回状态区间、当日状态、能否记账、终止日与终期
  - GET /api/taxonomy?kind=&as_of=：分类词表按日过滤，不传 kind 返回四类全量
  - 三类资源只读，写方法返回 405；日期越界、未知词表种类返回 400；
    未知主体或没有画像/生命周期记录返回 404
  - 与契约解析同源：直接调用 profile / lifecycle / taxonomy，不另写判断
  - 新增 A88：画像口径与申报期限、活跃主体无终期、1990 年无增值税身份、
    2026 年两类齐全、越界与未知种类被拒、POST 被拒
  - 文档验收编号同步到 A0–A88；验证 python scripts/sta_check.py，89 项全绿
- feat[python]:新增持有待售非流动资产的重分类与减值
  - 科目表补 1481 持有待售资产 / 1482 持有待售资产减值准备，自 CAS 42
    施行日 2017-05-28 生效；编号取自财会〔2026〕11 号附录，标 verified: false
  - held_for_sale.classify：月末分类，先把账面价值从 1601/1602 转入 1481，
    再按「账面价值 vs 公允价值 − 出售费用」孰低确认 6701/1482 减值
  - 分类前必须已计提当月折旧，否则 1602 会被多冲一次，直接拒绝；
    决议/协议编号写入凭证来源
  - 折旧以账上 1481 分录的 sub=资产 id 为标记：分类当月照提，次月起跳过
  - 2019 a1/a2 与 2027 资产负债表增加「持有待售资产」行（1481 + 1482）
  - 新增 A89：重分类余额、减值金额、重复分类幂等、当月照提/次月停提、
    可收回净额高于账面不确认减值、非月末与未计提折旧被拒、1481 生效日、
    报表单列净额
  - 范围只做单项非流动资产；含负债的处置组、减值转回、转回固定资产、
    处置损益尚未接入
  - 文档验收编号同步到 A0–A89；验证 python scripts/sta_check.py，90 项全绿
- feat[python]:导出接报告期间
  - export_entity / export_all 增加 period：资产负债表日取区间结束日，
    利润表、现金流量表、增值税申报表都按该区间取数
  - 未给 period 时保持按月/按年行为；多年度比较只取报告日及以前的年份
  - 申报表走 filing.span，季度导出标题显示 2026-04-01~2026-06-30
  - CLI 增加 --period / --as-of / --out，可直接导出季度或自定义区间
  - 新增 A90：季度利润表/现金流/申报与内存报表逐字一致、资产负债表日、
    期间标注、未给 period 的月度行为、自定义区间标题
  - 文档验收编号同步到 A0–A90；验证 python scripts/sta_check.py，91 项全绿
- feat[python]:新增集团股权图与归母/少数股东分配
  - 新增 ownership.py / data/ownership.yaml：持股比例、表决权、生效区间、取得方式
    全部配置化，不预设全资或同一控制；支持虚拟节点与实体母公司两种根节点
  - 有效持股按路径相乘、多路径相加；同一对 parent/child 区间重叠与环状持股直接拒绝
  - 购买法边必须给出对价、可辨认净资产公允价值与 NCI 计量基础，缺一项加载即失败
  - consolidation.allocate：全额并表后按有效持股拆损益与权益；
    合并权益 = Σ成员权益 − Σ母公司对合并范围内子公司的长期股权投资，
    少数股东权益 = Σ(成员权益 × 少数股东比例)，归母权益为差额
  - 虚拟根与实体母公司走同一公式：80% 造数下两侧归母/少数股东结果逐分一致
  - 购买法在计算层显式拒绝，商誉与 PPA 调整留待下一阶段，不静默按账面价值
  - 新增 A91：有效持股、虚拟/实体根一致性、投资扣除、购买法缺 PPA、环状持股、
    缺席成员
  - 合并报表上的归母/少数股东行尚未接入；计算层已给出 parent/nci 四项
  - 文档验收编号同步到 A0–A91；验证 python scripts/sta_check.py，92 项全绿
- feat[python]:合并报表增加归母与少数股东行
  - consolidated_balance_sheet 增加 spec/ownership/currency：按股权图追加
    「归属于母公司所有者权益合计」「少数股东权益」，并校验两者之和 = 权益合计
  - consolidated_income_statement 追加归母净利润与少数股东损益（本期/本年累计），
    以合并净利润减去少数股东损益倒推归母，内部抵销差额归母承担
  - allocate 支持 currency 覆盖与本期/累计两栏，列报币种与报表一致
  - API 合并资产负债表/利润表传入 spec，接口输出同步带上归母/少数股东
  - 实体母公司的投资与子公司权益抵销工作底稿尚未接入，报表层显式拒绝，
    不出不平的表；虚拟根（当前部署）可直接出表
  - 新增 A92：80% 造数下归母 1920 / 少数股东 480、归母净利润 320 / 少数股东 80、
    两者与合计勾稽、未给 spec 时不出现新行、实体母公司被拒
  - 文档验收编号同步到 A0–A92；验证 python scripts/sta_check.py，93 项全绿
- feat[python]:实体母公司合并接入投资抵销
  - consolidation.equity_breakdown：按科目拆归母/少数股东权益
    虚拟根取成员权益 × 有效持股；实体母公司保留自身权益科目、子公司权益整体抵销、
    少数股东只留 NCI 份额
  - 合并资产负债表从资产侧剔除长期股权投资，按拆分结果重建所有者权益段，
    并校验 归母 + 少数股东 = 资产 − 负债
  - 利润表归母/少数股东行保持与资产负债表同源
  - 扁平股权（子公司之间不再互相持股）已跑通；多层持股与商誉/负商誉显式拒绝
  - A92 扩展：实体母公司资产 2400（已剔除 1511 投资）、归母 1920、少数股东 480，
    与虚拟根逐项一致；权益段按母公司自身科目列示
  - 文档验收编号保持 A0–A92；验证 python scripts/sta_check.py，93 项全绿
- feat[python]:合并权益改用多层工作底稿
  - consolidation.worksheet：自下而上逐层抵销
    调整后权益 = 自身权益 + Σ(持股 × 子公司调整后权益 − 投资)
    少数股东 = Σ[(1−持股) × 子公司调整后权益 + 子公司下层的少数股东]
  - allocate 的权益合计改用工作底稿；利润仍按有效持股分配
  - 合并资产负债表按工作底稿列示：扁平股权保留逐科目，多层持股列归母合计与少数股东
  - 长期股权投资按全部层级汇总从资产侧剔除；校验 归母 + 少数股东 = 资产 − 负债
  - A92 增加 A→B 80%、B→C 70% 用例：资产 150、归母 100、少数股东 20+30=50
  - 购买法商誉、负商誉与年内股权变动仍显式拒绝
  - 验证 python scripts/sta_check.py，93 项全绿
- feat[python]:购买法合并接入商誉与两种 NCI 基础
  - ownership.Edge 增加 nci_fair_value；完整商誉缺该值加载即失败
  - worksheet 支持 method=acquisition：
    母公司商誉 = 对价 − 持股 × 购买日可辨认净资产
    按份额 NCI = 少数股东比例 × 调整后权益
    完整商誉 NCI = NCI 公允价值 + 少数股东比例 × 购买后权益变动
  - 合并资产负债表把商誉计入 1711；资产 = 子公司净资产 + 商誉，权益仍平衡
  - 负商誉、期中取得、非实体母公司购买法均显式拒绝，不静默按账面价值
  - A93 验证：按份额商誉 20/少数股东 20；完整商誉 30/少数股东 30；
    资产分别为 120/130 且平衡；负商誉、期中取得、缺 nci_fair_value 被拒
  - 文档验收编号同步到 A0–A93；验证 python scripts/sta_check.py，94 项全绿
- feat[python]:期中取得按取得日并入损益
  - 利润表增加 since：本期与本年累计的起点都可被取得日截断
    reports.income_statement / profit_by_class / 分类口径同步支持
  - consolidation.acquisition_since 取成员的购买法并表起点；
    allocate 与合并利润表按取得日后的损益计算
  - 合并内部交易只纳入取得日后的单据，取得日前的内部购销不再抵销
  - 合并资产负债表仍按期末净资产与取得日商誉计量，报表保持平衡
  - A94 验证：1 月 250、8 月 300，7 月 1 日取得 80%
    合并净利润 300、归母 240、少数股东 60；资产 1550、归母 1240、少数股东 310
  - 负商誉、年内处置与丧失控制权仍显式拒绝
  - 文档验收编号同步到 A0–A94；验证 python scripts/sta_check.py，95 项全绿
- feat[python]:购买法支持负商誉
  - worksheet 对价低于应享有可辨认净资产份额时不再拒绝
    母公司商誉调整取 max(0, 对价 − 持股 × 可辨认净资产)
    差额作为负商誉收益，计入取得当期损益，不分配给少数股东
  - allocate 在取得日落在本期/本年时，把负商誉收益计入合并净利润与归母净利润
  - 合并利润表增加「其中：负商誉收益」并在净利润中包含
  - A93 验证：对价 70、应享有 80、持股 80%
    资产 130、归母 110、少数股东 20；净利润 10、归母 10、少数股东 0
  - 完整商誉下的负商誉仍显式拒绝，避免把 NCI 公允价值差额混入损益
  - 文档验收编号保持 A0–A94；验证 python scripts/sta_check.py，95 项全绿
- feat[python]:全处置子公司接入合并范围变动
  - 所有权边截止日即处置日：处置日前损益并入，处置日后资产负债表出表
  - 利润表增加 until，本期与本年累计都在处置日截断；内部交易按成员处置日过滤
  - 全处置要求 disposal_proceeds，且母公司处置分录带 sub='处置:<子公司 id>'
    合并层用合并处置损益替换母公司已确认数：
    合并处置损益 = 价款 − 应享有处置日净资产 − 商誉
  - 资产负债表剔除已处置成员，母公司长期股权投资已随处置转出
  - A95 验证：子公司处置前利润 200、处置价款 1200、投资成本 1000
    合并净利润 200、归母 200、少数股东 0；资产 1200、权益 1200
    处置价款 1300 时合并净利润 300；缺少处置标记被拒
  - 当前只支持 100% 全处置；含少数股东权益的处置、保留股权重计量、
    外币 OCI 结转仍显式拒绝
  - 文档验收编号同步到 A0–A95；验证 python scripts/sta_check.py，96 项全绿
- feat[python]:全处置支持少数股东权益
  - 处置成员仍并入处置日前的损益，少数股东按持股比例分配；期末权益不再包含该成员
  - allocate 增加 profit_participants：已处置成员按处置日持股参与损益分配，
    权益工作底稿仍只取期末在范围内的成员
  - 处置损益按持股比例计算应享有净资产与商誉，不再限定 100%
  - A95 增加 80% 全处置用例：
    子公司处置前利润 200、价款 960、投资 800
    合并净利润 200、归母 160、少数股东 40
    资产 1160、少数股东权益 0
  - 保留股权重计量、外币子公司 OCI 结转仍显式拒绝
  - 验证 python scripts/sta_check.py，96 项全绿
- feat[python]:支持保留股权的丧失控制权处置
  - 所有权边增加 retained_stake / retained_fair_value
  - 处置后不再控制但保留股权时：
    合并处置损益 = 价款 + 剩余股权公允价值 − 应享有处置日净资产 − 商誉
    剩余股权按公允价值重计量，差额计入合并权益
    母公司处置损益只按已处置部分计算，再用合并口径替换
  - 合并资产负债表把剩余股权从账面成本调到公允价值，资产与权益同步调整
  - A96 验证：原持股 100%、处置 60%、保留 40%
    子公司处置前利润 200、价款 700、剩余股权公允价值 500
    合并净利润 200、归母 200；资产 1200、权益 1200
    剩余股权重计量 100；缺公允价值与非 100% 持股的保留股权均拒绝
  - 当前只支持原持股 100% 的保留股权；非 100% 保留、外币 OCI 结转仍拒绝
  - 文档验收编号同步到 A0–A96；验证 python scripts/sta_check.py，97 项全绿
- feat[python]:保留股权处置支持非全资持股
  - 取消保留股权处置必须原持股 100% 的限制
  - 剩余股权按 retained_stake / 原持股比例取账面成本，与 retained_fair_value 比较
  - 合并处置损益按原持股比例计算应享有净资产与商誉，母公司损益按已处置部分计算
  - 处置前少数股东损益照常分配，处置后少数股东权益归零
  - A96 增加 80% 持股、处置 60%、保留 20% 用例：
    子公司处置前利润 200、价款 720、剩余股权公允价值 240
    合并净利润 200、归母 160、少数股东 40
    资产 1160、剩余股权重计量 40
  - 外币子公司 OCI 结转、商誉减值仍显式拒绝
  - 验证 python scripts/sta_check.py，97 项全绿
- fix[python]:补全投资收益在各期利润表的列报
  - zhunze_2019 / 2014 / 2017 / 2007 的利润表映射补 6111 投资收益
  - qiye_kuaiji_2001 补 5201 投资收益
  - 此前投资收益在利润表中整行缺失，非营业外收支的投资收益会直接漏出净利润
  - A97 验证：2026 年 6111、2006 年 5201 均进入利润表，
    投资收益 100、净利润 100
  - 文档验收编号同步到 A0–A97；验证 python scripts/sta_check.py，98 项全绿
- feat[python]:商誉减值接入合并报表
  - 所有权边增加 impairment / impairment_date / impairment_evidence
  - 工作底稿按累计减值同减商誉资产与归母权益，超额减值直接拒绝
  - 减值日期落在本期/本年时，损失计入合并净利润与归母净利润，并在利润表单列
    「其中：商誉减值损失」
  - A98 验证：对价 120、可辨认净资产 100、商誉 20、减值 5
    资产 115、归母权益 115、净利润 -5、减值损失单列 5
  - 完整商誉减值（nci_basis=fair_value）仍显式拒绝，避免 NCI 分摊错配
  - 文档验收编号同步到 A0–A98；验证 python scripts/sta_check.py，99 项全绿
- feat[python]:新增所有者权益变动表
  - 新增 equity.py：实收资本、资本公积、其他综合收益、盈余公积、未分配利润、合计
    六列；期初、净利润、OCI、投入/减少、提取盈余公积、对所有者的分配、其他、期末
  - 数字来自账簿权益余额与利润表；期末与权益合计逐分勾稽，未解释的变动单列「其他」
  - 损益未结转时拒绝出表，不做兜底
  - 导出增加 equity_statement.md，与内存报表同源；导出文件从 8 个变 9 个
  - A99 验证：期初 1000 + 净利润 200 − 分配 50 = 期末 1150；未结账被拒
  - 合并口径的归母/少数股东两列尚未接入
  - 文档验收编号同步到 A0–A99；验证 python scripts/sta_check.py，100 项全绿
- feat[python]:新增合并所有者权益变动表
  - equity.consolidated_statement：归母按成分、少数股东单列
    期初、本期净利润、其他、期末四段，期末与 allocate 的 parent/nci 逐分勾稽
  - 期初/期末权益取工作底稿，净利润取 allocate 的本期归母/少数股东损益
  - 扁平股权可逐成分列示；多层持股的逐成分分列尚未接入，显式拒绝
  - A100 验证 80% 持股：期初归母 1000 / 少数股东 200
    净利润 160 / 40，期末 1160 / 240，所有者权益合计 1400
  - 文档验收编号同步到 A0–A100；验证 python scripts/sta_check.py，101 项全绿
- feat[python]:新增现金流量表明细行
  - 新增 data/report/cashflow_lines.yaml：按对手科目把现金凭证归入标准行
    经营（销售/购买/职工/税费/其他）、投资（购建/处置/投资/收益/其他）、
    筹资（吸收投资/借款/偿还/分配/其他）
  - CashFlow 增加 lines，render 在三大类净额前列出明细
  - 明细行合计与经营/投资/筹资净额逐项勾稽
  - A101 验证：销售 1130、采购 -565、职工 -100、税费 -65、
    购建 -200、借款 300、分配 -50，三类明细合计与净额一致
  - 当前只做单主体；合并口径的内部收付逐行抵消尚未接入，合并表仍只列三类净额
  - 文档验收编号同步到 A0–A101；验证 python scripts/sta_check.py，102 项全绿
- feat[python]:合并现金流量表明细行逐笔抵消
  - 单体现金流明细随列报币种折算，合并口径的明细不再停留在原币
  - 合并明细先按成员汇总，再对每笔内部收付定位付款方/收款方的实际明细行
    付款方补回流出、收款方扣掉流入，两侧明细同步抵消
  - 内部收付抵消后，明细合计仍与经营/投资/筹资三类净额逐项勾稽
  - A102 验证 CN-GROUP：内部收付不再出现在「收到/支付其他与经营活动有关的现金」，
    明细合计 = 三类净额，三类明细分别落回各自净额
  - 文档验收编号同步到 A0–A102；验证 python scripts/sta_check.py，103 项全绿
- feat[python]:境外经营处置结转累计折算差额
  - translation 新增 translation_reserve, 取处置日累计折算差额的权益口径
  - 合并利润表按有效持股把该差额从其他综合收益转入合并处置损益, 只转归母份额
  - 合并工作底稿的权益分项补上子公司折算差额, 分项之和回到归母合计
  - 合并权益变动表把 OCI-FX 归入其他综合收益列, 不再落进未分配利润
  - 新增 A103 守护: 全资与 80% 处置、处置前 OCI 列示与权益勾稽
  - 验证: python scripts/sta_check.py 通过(A0-A103 共 104 项)
- feat[python]:新增关联方、或有事项与日后事项附注
  - 关联方关系从股权图推(母子/同受一方控制), 只列有账簿的实体, 虚拟节点不当母公司
  - 关联交易取合同主数据 counterparty_entity, 不解析凭证摘要; 未结算余额取内部往来科目
  - 或有事项契约: 概率三档决定确认或披露, 已确认金额勾稽预计负债余额
  - 日后事项契约: 事项日限制在(资产负债表日, 批准报出日], 调整事项须已在账上
  - 三节并入报表附注第八至十节, 与主表同源
  - 新增 A104-A106 守护, 验证: python scripts/sta_check.py 通过(A0-A106 共 107 项)
- feat[python]:新增分部报告附注与只读接口
  - 以会计主体为经营分部、注册地为地区分部, 对外收入与分部间收入分列
  - 抵销列 = 分部合计 − 合并数, 收入抵销须等于内部销售不含税额, 资产负债抵销对称
  - 接口新增 consolidations/<id>/segment-note, 返回表格数据与正文
  - multi 模块说明改回现状: 内部往来与内部交易已分别在试算层与报表层抵销
  - 新增 A107 守护; DESIGN 记录跨主体税额轧差的口径差异与待办
  - 验证: python scripts/sta_check.py 通过(A0-A107 共 108 项)
- feat[python]:完整商誉的减值分摊与负商誉
  - 完整商誉减值按持股比例在归母与少数股东之间分摊, 上限为完整商誉账面价值
  - 完整商誉下的负商誉按"对价 + NCI 公允价值 − 可辨认净资产"整体口径计量, 全部归归母
  - 工作底稿权益与损益同步调整, 少数股东权益随之减少, 报表仍平衡
  - 新增 A108 守护: 减值 10 时归母 -8、少数股东 -2; 负商誉 10 全归归母; 超额减值拒绝
  - 验证: python scripts/sta_check.py 通过(A0-A108 共 109 项)
- chore[python]:压测脚本接入落库与回读
  - sta_bench 改为 argparse, 新增 --store 与 --path
  - 落库/回读/增量落库分别计时, 回读张数与写入不符即报错
  - DESIGN 落地进度补压测一行, 待办去掉已完成的性能压测项
  - 验证: python scripts/sta_bench.py 20000 --store 全项输出正常
- docs[python]:修正过期说明并补齐能力清单
  - equity/statements/liquidation 的模块说明去掉"尚未接入"的旧表述, 指向现有实现
  - validate 里 A91 的注释改回它实际守护的规则: 购买法必须有实体母公司账套
  - README 能力清单补上境外经营处置结转、完整商誉减值、三节附注与分部报告
  - 验证: python scripts/sta_check.py 通过(A0-A108 共 109 项)
- test[python]:附注渲染接线与折算进位容差
  - A104 断言 notes.render 真的输出关联方/或有事项/日后事项三节, 不只是函数存在
  - A49 净利润折算改为 1 分钱容差, 与资产合计口径一致(逐行折算后相加 vs 合计÷汇率)
  - 验证: python scripts/sta_check.py 通过(A0-A108 共 109 项)
- feat[python]:合并口径导出四个报表与两节附注
  - export 新增 export_consolidation, 按合并口径落盘资产负债表/利润表/现金流量表/
    权益变动表/现金流附注/分部附注; CLI 逐口径导出, 成员缺席打印原因后跳过
  - 修正 consolidated 未按 day 取余额的问题: 全本币合并一直用"当前"余额,
    季末/期中合并报表的资产与权益对不上, 现按给定日期取试算
  - 新增 A109 守护: 文件清单、报表内容、2026Q3 期间导出、成员缺席拒绝
  - 验证: python scripts/sta_check.py 通过(A0-A109 共 110 项)
- feat[python]:多层持股的权益变动表按成分分列
  - 归母权益成分 = 母公司自身 + 子公司取得日之后增量 × 有效持股, 逐层递归累加
  - 取得日的成分直接从子公司账簿取, 不新增"可辨认净资产成分"契约
  - 负商誉按取得日应享有份额与对价之差计入未分配利润
  - 投资与应享有取得日净资产不等时单列"合并价差", 不平掉也不藏进未分配利润
  - 外币主体参与的多层持股仍显式拒绝: 增量里混着折算差额, 会把 OCI 记进未分配利润
  - 新增 A110: 三层持股 0.8×0.7, 归母 1056/少数 544 与合并报表勾稽; 合并价差场景 -100
  - 验证: python scripts/sta_check.py 通过(A0-A110 共 111 项)
- feat[python]:持有待售的减值转回与出售
  - 新增 holding: 按 sub 取 1481 原值与 1482 已计提减值, 不另存分类日快照
  - 新增 revalue: 公允价值回升转回减值, 上限为已计提额, 按凭证号幂等
  - 新增 sell: 冲平 1481/1482, 价款与净额差额进资产处置收益, 2007 前退回营业外收支
  - 已售出资产再出售直接拒绝, 同一天重放不重复入账
  - 新增 A111: 部分转回、转回上限、平价与亏损出售、幂等与拒绝
  - 验证: python scripts/sta_check.py 通过(A0-A111 共 112 项)
- docs[python]:更正外币多层持股的拒绝理由
  - 原文说"会把 OCI 记进未分配利润"不准确: 增量按两端各自期末汇率折算,
    取得日余额的折算差额既不在增量里也不在 OCI 里, 会整体落进合并价差
  - equity 注释与 DESIGN 同步改为该口径, 并写明接入前需先定的规则
  - 验证: python scripts/sta_check.py 通过(A0-A111 共 112 项)
- feat[python]:含负债的处置组按辅助核算归集
  - 科目表补 2245 持有待售负债(财会〔2026〕11号 附录 122 项, 2017-05-28 起)
  - 三套资产负债表映射补「持有待售负债」行, 与 1481/1482 并列流动项目
  - 处置组归属用 aux=('处置组:<id>',) 标记, sub 留给资产卡片号, 停折旧不受影响
  - group_balances 按标记归集资产与负债, 现金/损益/权益入组直接拒绝
  - classify_group: 资产转 1481、负债转 2245, 按整体净资产孰低计提组级减值
  - sell_group: 价款 + 承接负债 + 已提减值 − 组内资产 = 处置损益
  - 新增 A112: 组外存货不受影响, 报表分列, 减值与出售, 拒绝规则
  - 验证: python scripts/sta_check.py 通过(A0-A112 共 113 项)
- release version 0.1.5

## [0.1.4] - 2026-10-19
### Changed
- feat[python]:新增 labs/sta 全栈财务系统与 40 项契约自检
  - 契约层按日期解析制度/科目/税率/地方政策/票种/报表格式, 代码不写年份分支
  - 票据驱动: 导入管线、五类业务分录、四流勾对、稽查断言、哈希链操作日志
  - 账务: 期间锁、月末结转、年结、制度切换重分类、红冲、反结账重放
  - 核算: 附加税费、增值税申报表栏次、固定资产折旧与处置、印花税、所得税、外币折算
  - 报告: 资产负债表、利润表、现金流量表、附注、多年度比较、多主体合并与内部抵消
  - 持久化: SQLite 存票据/凭证/期间/外币头寸; 期初余额导入
  - 验收: python -m labs.sta.validate 的 A0-A39 全部通过
- docs[multi]:README 目录布局补 labs 与 STA 项目说明
  - README 目录树加入 labs/ 与 labs/sta
  - 说明实验室收纳完整可运行项目, 与 panshi 契约层分离
- feat[python]:新增 STA HTTP 接口层与 A40 接口自检
  - api.py: stdlib HTTP, 读接口覆盖资产负债表/利润表/试算平衡/增值税申报/现金流量表, 数字直接取自 reports/filing/cashflow, 不另设口径
  - 写接口 POST /api/entities/<id>/documents 走同一导入管线, 期间锁/查重/权限/主体一致性逐层拦截; 票据与凭证经 store.save_import 一次提交
  - 单页控制台只调接口, 不内嵌数据
  - documents.document_from 抽出供 YAML 与 JSON 共用; importer.remember 登记历史票据; 权限矩阵补 import 动作
  - 自检 A40: 接口报表与内存报表逐项一致, 401/404/409/422 各路径生效
  - 验证: python -m labs.sta.validate A0-A40 全绿
- feat[python]:STA 增加递延所得税与 A41 自检
  - deferred.py: 资产负债表债务法, 暂时性差异 = 固定资产账面价值 - 计税基础, 按 25% 确认递延所得税资产
  - assets: 卡片增加 tax_years(税法最低年限) 与 tax_accumulated; 会计 5 年 / 税法 10 年形成可抵扣差异并逐年转回
  - 科目表补 1811 递延所得税资产、2901 递延所得税负债; 2006 年无此科目, 依科目表存在性判断而非年份分支
  - period: 年末结转前补提或冲回; 所得税累计预提剔除递延凭证
  - 附注增加第六节; A38 拆分当期与递延; A24 白名单补 DEFTAX-
  - 自检 A41: 2006 不适用, 2026 差异与科目余额、报表一致
  - 验证: python -m labs.sta.validate A0-A41 全绿
- feat[python]:STA 增加 token 鉴权与账套级权限
  - auth.py: Bearer token, 用户表只存 sha256; 角色与可访问主体取自用户表, 不再信任请求头自称的身份
  - api.py: 读写接口统一校验主体范围, 主体列表按范围过滤; 未配置用户表时退回本机无鉴权模式并提示
  - 命令行建用户: python -m labs.sta.auth --user ... --role ... --entities ...
  - 用户表 labs/sta/data/auth/users.yaml 加入 .gitignore, 明文 token 不落库
  - 自检 A42: 无 token 或伪造 token 401, 跨主体 403, 审核角色越权 403, 列表按范围过滤, 用户表仅存哈希
  - 验证: python -m labs.sta.validate A0-A42 全绿
- feat[python]:STA 持久化增加 WAL 与版本号乐观锁
  - store: 开启 WAL 与 busy_timeout, 新增 ledger_state 版本表; 写账套前校验版本, 过期抛 StoreConflict
  - ledger: 增加 version 字段, 由 Store 维护, 不参与 digest
  - api: 录票前预检版本, 落库冲突返回 409 并以库为准丢弃内存改动, 避免内存与库分叉
  - store 演示入口清理 -wal/-shm 残留
  - 自检 A43: 两连接各持旧版本, 后写者被拒且不落库, 版本号递增, WAL 生效
  - 验证: python -m labs.sta.validate A0-A43 全绿
- feat[python]:STA 账簿增加记账本位币维, 支持多币种票据
  - fx: 汇率表改为多币种(USD/HKD), 以 CNY 为报价基准, 任意两币种按 CNY 套算; rate/convert 显式带币种
  - Entity 增加 currency(默认 CNY), 库表随之迁移; 建账时写入 Ledger.currency
  - importer: 原币与本位币不同才折算, 外币头寸按原币登记; 本位币业务不产生头寸
  - revalue/close_all: 按账套本位币重估; close_all 新增 until, 可把期间推进到指定年份
  - multi: 发现不同本位币的合并直接报错, 不静默相加(报表折算列入待办)
  - 自检 A44: USD 本位币实体收 CNY 10000 与 HKD 50000, 验证折算、头寸、期末重估与报表平衡
  - 验证: python -m labs.sta.validate A0-A44 全绿
- feat[python]:STA 增加合并报表折算与 A45 自检
  - translation.py: 资产/负债按期末汇率、实收资本按历史汇率、损益按期间平均汇率折成列报币种
  - 折算差额列「外币报表折算差额」(其他综合收益), 只在合并工作底稿列示, 不回写账簿
  - multi.consolidated: 混币主体先折算再相加; 内部往来因汇率产生的差额转入折算储备, 同币种仍严格轧平
  - multi.consolidated_summary: 收入/成本/利润按平均汇率、存货按期末汇率, 输出 translation_reserve
  - 自检 A45: USD 子公司折 CNY, 资本用历史汇率 6.9、差额 10200, 合并试算归零, 汇总折算储备一致
  - 验证: python -m labs.sta.validate A0-A45 全绿
- fix[python]:STA 控制台补 token 输入, 适配鉴权模式
  - 页面顶部增加 token 输入, 存 localStorage, 所有请求带 Authorization 头
  - 401 时提示输入 token 而不是静默失败; 初始化失败落到错误区
  - README 补充启用鉴权后的使用说明
  - 验证: python -m labs.sta.validate A0-A45 全绿; 页面返回并含 token 逻辑
- docs[python]:更新 STA 定位为溯源式记账引擎
  - 标题与概述改为 Source-Traceable Accounting / 溯源式记账引擎, 无源不入账, 入账必可溯
  - 补充溯源链: Document.id -> Voucher.doc_id -> Line.account -> Report.Row
  - labs 索引与根 README 目录说明同步新定位
  - 修正 README 中验收清单范围的陈旧引用(A0-A12 -> A0-A45)
- docs[python]:补充 STA 的自适应原则: 历史凭证与报表用当时制度
  - DESIGN 新增「双约束: 溯源 + 自适应」: 溯源管来源, 自适应管版本
  - 明确自适应是会计事实的还原要求, 不是兼容多版本的技术开关
  - 落法: 凭证日期决定制度/科目/税率/票种/报表格式; 无"当前版本"入口与最新版兜底; 废止封口不删除
  - README 同步一句原则说明
- docs[python]:细化自适应的定义: 当时当地的财税法规与官方指导意见
  - 自适应从"按当时制度"扩为"当时当地": 会计制度、科目、报表格式、税种税率、地方优惠、票种、征管口径
  - 时间维度由凭证日期决定, 地域维度由主体属地决定, 两者都命中才取规则
  - 补两条硬约束: 无"按最新/按全国"兜底; 地方仅在 delegated 税目内调整
  - README 与根目录说明同步
- docs[python]:把「自适应」统一为「时点适用」, 贴合会计与审计语汇
  - README 第二条原则改写: 适用业务发生时点与主体所属地的有效制度, 不以现行准则重述历史
  - 能力条目 制度自适应 -> 制度时点适用; 目录注释 按日期解析 -> 按时点解析
  - DESIGN 双约束改名, 正文与核心命题统一为"业务发生时点", 去掉"套用/自适应"的技术感
  - 代码 docstring 与接口页标题同步: asof/contracts/reports/rules/__init__/api
  - 验证: python -m labs.sta.validate A0-A45 全绿; 页面无"自适应"残留
- fix[python]:STA 修复主体隔离缺口, 资产/合同/付款/票据归属不再跨账套
  - 固定资产卡片加 org, 折旧按主体计提; 附注只列本主体卡片
  - 合同与付款加 org, 印花税、四流一致、合同闸门均按主体取数
  - 票据 entity 改为必填, 导入时校验票据主体与账套一致
  - comparison 演示不再把两主体票据混进一本账, 也不再硬编码 310000
  - A20 增加反向断言: 北京合同的印花税不得计到上海主体
  - 验证: python -m labs.sta.validate A0-A45 全绿
- feat[python]:STA 增加注册地/本币与合并列报币种
  - jurisdiction.py + data/jurisdictions.yaml: 本币按财税口径取注册地法定货币(CNY/HKD/GHS/USD), 记账本位币必须一致
  - Entity 增加 jurisdiction 与 functional_currency, 库表迁移补列
  - 合同/付款/票据必带币种; 新增 fx_rate 录入汇率, 折算时优先于汇率表; 印花税按合同币种折算
  - consolidation.py + data/consolidations.yaml: 列报币种与第二币种属于合并口径, 不挂在会计主体上; 加纳虚拟汇总配置 GHS + CNY
  - 合同与发票币种不一致由四流一致检出
  - 自检 A46/A47: 注册地与本币约束、录入汇率生效、双币合并各自归零
  - 验证: python -m labs.sta.validate A0-A47 全绿
- feat[python]:STA 会计主体支持双币口径, 法定货币记账 + 管理货币报表
  - Entity 改为 jurisdiction(决定法定货币) + management_currency(内部报表), 去掉 functional_currency
  - 账簿本位币恒为注册地法定货币(财税合规); 管理货币只用于内部报表, 不写回账簿
  - 新增 management.py: 余额表与损益的只读折算, 折算差额单列
  - store/api 同步字段, 旧库迁移补 management_currency 列
  - A46 调整: 法定货币随注册地, 管理货币可另约但必须在汇率表/注册地表内
  - A48: 账簿余额不被改写, 管理口径余额表归零, 指定回法定货币可还原
  - 验证: python -m labs.sta.validate A0-A48 全绿
- feat[python]:STA 管理币种三张报表, 纯展示层折算
  - reports: balance_sheet 支持只读余额视图与折算差额行; income_statement 支持展示汇率
  - management: 资产负债表/利润表/现金流量表按管理货币输出, 资产按期末、损益按平均、现金按各自时点
  - 折算只发生在渲染阶段, 不生成凭证、不改账簿
  - A49: 管理口径资产 = 法定口径 / 期末汇率, 报表平衡, 账簿凭证与摘要不变
  - 文档同步 A0-A49
  - 验证: python -m labs.sta.validate A0-A49 全绿
- feat[python]:STA 报表统一出口, 三张表可任意切换币种
  - statements.py: 资产负债表/利润表/现金流量表接受 currency 参数, 缺省用账簿本位币
  - 折算口径: 资产按期末、资本按历史、损益按平均、现金按各自时点
  - consolidated_balance_sheet: 合并资产负债表同样按列报币种出, 含折算差额
  - A50: 同一本账按 CNY/USD/GHS 出表, 三张表与合并报表均平衡, 账簿不变
  - 文档同步 A0-A50
  - 验证: python -m labs.sta.validate A0-A50 全绿
- feat[python]:STA 接口层统一三货币, 报表与合并接口接受 currency
  - /api/entities/<id>/{balance-sheet,income-statement,cashflow} 支持 currency, 走 statements 同一出口
  - 新增 /api/consolidations 与 /api/consolidations/<id>/balance-sheet?currency=, 按列报币种出合并表
  - 模块级 ContractError 映射为 400, 未知合并口径 404
  - A51: 接口 USD/GHS 报表与内存一致, 合并表两币种均平, 账簿不变
  - 文档同步 A0-A51
  - 验证: python -m labs.sta.validate A0-A51 全绿
- feat[python]:STA 补齐合并利润表与合并现金流量表
  - statements.consolidated_income_statement: 各主体按平均汇率折算后逐行相加, 扣内部收入成本与未实现利润
  - statements.consolidated_cashflow: 各主体按列报币种折算后相加
  - API 新增 /api/consolidations/<id>/income-statement 与 /cashflow, 支持 currency
  - A52: 合并净利润与汇总勾稽, GHS 口径折算一致, 合并现金=各主体合计, 接口可用
  - 文档同步 A0-A52
  - 验证: python -m labs.sta.validate A0-A52 全绿
- docs[multi]:登记 CAS 待补原文清单
  - 新增 docs/finance/cas/PENDING.md, 列出 2027-01-01 上市公司新列报规则及其应用指南
  - 明确现有 CAS 30 的 2006/2014 版本不能替代新规, 契约需标 verified: false
  - 补录要求: 命名、索引登记、契约状态同步
- feat[python]:STA 增加 A53 科目时点完整性检查
  - 同一制度内同一编码的生效区间不得重叠, 科目区间不得越出所属制度
  - 未来生效的科目版本合法, 不要求落在当前日期之前
  - 为 CAS 全量科目与 2027 列报新规的版本轴提供机器化护栏
  - 文档同步 A0-A53
  - 验证: python -m labs.sta.validate A0-A53 全绿
- docs[multi]:登记应用指南附录缺失, 全量科目暂不可落
  - PENDING 增加《企业会计准则——应用指南》附录(会计科目和主要账务处理)
  - 现有语料只有准则正文与解释, 无科目表附录, 按项目规则不得凭印象补录
- feat[python]:补齐企业会计制度资产类科目(批次 1)
  - 按 2006-01-01 生效的企业会计制度补资产类科目, 仅补缺失编码, 不覆盖既有记录
  - 新记录带 effective 区间与来源, 未逐字核对原文的标 verified: false
  - 科目总数增加, A0-A53 全绿
- feat[python]:补齐企业会计制度负债/权益/成本/损益科目(批次 2-5)
  - 按 2006-01-01 生效的企业会计制度补 2xxx/3xxx/4xxx/5xxx 科目, 仅补缺失编码
  - 每条带 effective 区间与来源, 未逐字核对原文的标 verified: false
  - 2211 在 2006 与 2007 含义不同(预计负债/应付职工薪酬), 本批暂不收录, 待按名称维度处理
  - 验证: python -m labs.sta.validate A0-A53 全绿
- fix[python]:A1 越界判定改为编码加名称, 恢复 2006 年 2211 预计负债
  - 编码可跨制度重名(2006 的 2211 是预计负债, 2007 的是应付职工薪酬), 仅按编码判越界会误报
  - 探针改为 (编码, 名称) 命中才判越界; 恢复 2211 收录
  - 验证: python -m labs.sta.validate A0-A53 全绿
- feat[python]:补齐 2007 准则资产类科目(批次 7)
  - 按应用指南附录补 1xxx 一般企业常用科目, 仅补缺失编码
  - effective 自 2007-01-01 起无终止日, 未逐字核对原文的标 verified: false
  - 金融/保险等特殊行业科目未纳入本批
  - 验证: python -m labs.sta.validate A0-A53 全绿
- feat[python]:补齐 2007 准则负债类科目(批次 8)
  - 补 2xxx 一般企业常用科目, 仅补缺失编码
  - 2702 未确认融资费用为负债类备抵, 方向记借
  - 未逐字核对原文的标 verified: false
  - 验证: python -m labs.sta.validate A0-A53 全绿
- feat[python]:补齐 2007 准则权益/成本/损益/共同类科目(批次 9-12)
  - 补 4xxx/5xxx/6xxx/3xxx 一般企业常用科目, 仅补缺失编码
  - 新增资本公积、盈余公积、库存股、研发支出、其他业务收支、公允价值变动、投资收益、资产减值损失等
  - 未逐字核对原文的标 verified: false; 金融保险专用科目仍不在本批
  - 验证: python -m labs.sta.validate A0-A53 全绿
- feat[python]:补充新收入准则的合同资产与合同负债(批次 13)
  - 1124 合同资产、2204 合同负债, effective 自 2021-01-01(非上市企业执行日)
  - 仅收录可确认的编码, 未逐字核对原文的标 verified: false
  - 验证: python -m labs.sta.validate A0-A53 全绿
- feat[python]:2019 报表格式补齐其他收益/信用减值损失/资产处置收益
  - 按 2019 一般企业财务报表格式增加三个行项目
  - 科目映射暂空, 编码待应用指南附录确认后回填; 不做猜测
  - A22 增加三行存在性校验
  - 验证: python -m labs.sta.validate A0-A53 全绿
- feat[python]:2014 修订报表格式, 增加其他综合收益行
  - formats 拆出 fmt_2014(2014-07-01 ~ 2018-12-31), 对应 CAS 30 2014 修订
  - 新增 zhunze_2014.yaml, 在 2007 格式基础上增加"其他综合收益的税后净额"
  - 科目映射暂空, 待应用指南确认后回填
  - A22 增加 2014/2006 格式边界断言
  - 验证: python -m labs.sta.validate A0-A53 全绿
- feat[python]:2017 修订报表格式, 增加其他收益/信用减值/资产处置收益
  - formats 增加 fmt_2017(2018 全年), 对应财会〔2017〕30 号一般企业报表格式
  - 新增 zhunze_2017.yaml, 在 2014 格式上增加三行
  - 科目映射暂空, 待应用指南确认
  - 验证: python -m labs.sta.validate A0-A53 全绿
- feat[python]:报表格式增加适用范围 scope, 按主体是否上市命中
  - Entity/Ledger 增加 listed; formats 支持 scope: listed|all
  - _format_of 按日期与适用范围筛选, 同区间优先命中 listed 专用版本
  - fmt_2017 标记 scope: listed, fmt_2014 覆盖到 2018-12-31 兜底
  - A54: 2018 年上市公司命中 2017 版, 非上市仍用 2014 版; 2019 统一
  - 验证: python -m labs.sta.validate A0-A54 全绿
- fix[python]:P0 修复 listed 未入库与合并两表接口越权
  - store.entities 增加 listed 列并做迁移, 保存/重载保留上市属性
  - 合并利润表/现金流量表接口补 Auth.scope 校验, 与合并资产负债表一致
  - 空行项目映射仍待科目编码, 不属本次修复
  - 验证: python -m labs.sta.validate A0-A54 全绿
- docs[multi]:收录应用指南附录会计科目原文(待结构化)
- feat[python]:按应用指南附录补齐 2007 全部 156 个会计科目
  - 从财会〔2006〕18 号附录 PDF 解析出 156 个科目(资产/负债/共同/权益/成本/损益)
  - 与现有科目表比对后补入 59 个缺失编码, 含金融、保险等专用科目
  - 方向按科目性质推断: 备抵记贷、未确认融资费用记借、库存股记借、收入收益记贷
  - 全部标 verified: false, 待逐条对照原文复核
  - 验证: python -m labs.sta.validate A0-A54 全绿
- docs[multi]:应用指南附录状态更新为已结构化
- feat[python]:补入新租赁准则科目, 编码采用系统自定并注明来源
  - 指南只规定科目名称与账务处理, 不规定编号; 按项目规则不冒充官方编码
  - 新增使用权资产/累计折旧/减值准备、租赁负债、融资租赁资产、应收融资租赁款等
  - effective 自 2021-01-01(非上市企业执行日), source 注明编码为本系统自定
  - 验证: python -m labs.sta.validate A0-A54 全绿
- fix[python]:修正 5402 工程结算方向为贷
  - 按应用指南“主要账务处理”核对 118 个科目的期末余额方向, 117 条一致
  - 5402 工程结算应为贷方余额, 原按成本类统一判为借, 现修正
  - 验证: python -m labs.sta.validate A0-A54 全绿
- docs[multi]:归档应用指南附录 PDF 并补充修订来源
- feat[python]:补 2014/2017 新增科目并回填报表映射
  - 其他综合收益 4003、其他收益 6117、资产处置收益 6115、信用减值损失 6702
  - 编码按项目规则由系统自定, source 注明指南未规定编号
  - 2014/2017/2019 报表中对应行项目的空映射回填为实际科目
  - 验证: python -m labs.sta.validate A0-A54 全绿
- docs[multi]:收录会计科目修订征求意见稿及起草说明
- feat[python]:新增准则巡检脚本与 cas 资料入口索引
- docs[multi]:登记 CAS 30 2026 修订及分层施行时间
- feat[python]:主体范围扩为三档, 报表格式按上市地命中
- feat[python]:属地按 ISO 3166-2 建表并支持按日期解析
- feat[python]:票据按发生日期取主体属地, 支持属地沿革
- feat[python]:结转按月取主体属地, 附加税费随属地沿革切换
- feat[python]:税率增加税务机关与国库字段, 分录增加属地留痕
- docs[multi]:收录2019年度一般企业财务报表格式两份附件
- feat[python]:主体增加新准则执行状态维度, 供2019两版格式命中
- feat[python]:按2019年两份附件拆分 a1/a2 利润表格式
- feat[python]:分录增加辅助核算维度, 研发费用与利息收支按辅助核算取数
- feat[python]:新增利息支出与研发费用事件, 分录按辅助核算打标
- test[python]:补2019年利息与研发费用票据
- fix[python]:报表其中项标记 memo, 不参与合计避免重复计算
- test[python]:增加A56辅助核算断言
- feat[python]:损益科目增加类别维度并加A57覆盖率断言
- fix[python]:补齐剩余损益科目类别, A57转绿
- feat[python]:利润表按损益类别汇总, 加A58勾稽
- feat[python]:新增分类口径利润表并加A59, 与旧格式勾稽
- feat[python]:2027三档格式接入分类利润表, 修正格式优先级
- test[python]:A60 补齐非上市2030分层断言
- feat[python]:新增2027资产负债表项目映射与渲染
- fix[python]:2027映射承接重分类规则, A61恢复合计断言
- fix[python]:留抵税额列示其他流动资产, A61收紧零未映射断言
- docs[python]:同步2027列报与A0-A61进度
- chore[python]:新增STA自检门禁脚本
- feat[python]:2019资产负债表接入项目映射, 加A62勾稽
- feat[python]:2019附件2资产负债表项目名对齐
- test[python]:增加A63合并现金流量表勾稽
- chore[python]:新增凭证量级压测脚本
- fix[python]:压测脚本补齐仓库根路径
- feat[python]:合并现金流量表增加内部收付抵消与A64校验
  - 新增 internal_receipt / internal_payment 业务与规则表, 双边各记货币资金与内部往来, 不确认损益
  - 新增 data/flows/internal_settlements.yaml 台账, 逐笔绑定 payer_doc / payee_doc, 抵消必须落到双边凭证
  - statements.consolidated_cashflow 按两侧各自分类分别扣减, CashFlow 携带 offsets 抵消明细
  - A64 校验双边凭证溯源、分类合计与期末现金不受抵消影响; A49 折算比较放行 1 分钱进位差
  - 验证: python scripts/sta_check.py 65 项全绿
- refactor[python]:删除 internal_balances 重复定义并校正设计文档现状
  - multi.py 同名函数重复两遍, 删除后者, 行为不变
  - DESIGN.md 验收清单补齐 A54–A64, 与 validate.py 的 65 项一致
  - 多主体条目去掉"未做内部往来抵消", 改述内部往来/内部交易/内部收付三类抵消
  - TODO 去掉已完成的"单法人、本币起做", 改为尚未接入的合并深度与框架维度
  - 验证: python scripts/sta_check.py 65 项全绿
- refactor[python]:A64 补分类与完整性校验并清理死代码
  - A64 按台账年份逐年验证, 不再硬编码 2026
  - A64 核对凭证实际归类与台账两侧分类是否一致, 台账不能把经营收付写成投资
  - A64 反向检查: 带内部往来的现金凭证未登记台账即失败, 漏一笔就少抵消一笔
  - cashflow._classify 更名 classify, 供校验复用
  - 删除 multi.py 无引用的 _same_currency 与未使用的 Iterable
  - README/DESIGN 验收编号统一为 A0–A64
  - 验证: python scripts/sta_check.py 65 项全绿
- refactor[python]:内部收付抵消改按原币单次折算
  - 同一张原始票据两侧原币金额必然相同, 抵消按台账原币折一次, 两侧抵消同一个数
  - 删除按各主体本位币分别折算再折列报币种的路径, 跨币种时不再折出两个金额
  - CashOffset 由 outflow/inflow 收敛为单一 amount; 两侧分类仍分别扣减
  - A64 改按原币核对: 凭证本位币金额折回台账原币再比, 并校验收付方向
  - 验证: python scripts/sta_check.py 65 项全绿
- feat[python]:现金流量表补汇率变动影响行并新增A65
  - CashFlow 增加 fx_effect, 净增加额 = 三类净额 + 汇率影响
  - 折算口径: 流量按期间汇率、现金余额按报表日官方即期(经人民币套算), 差额单列
  - 合并按凭证原币汇总, 内部收付抵消单一原币金额, 出表时才折列报币种
  - A37/A63/A64 恒等式改为含汇率影响; 本位币报表与同币种合并断言其为零
  - A65 用年中变动的即期曲线验证: 期末按收盘价、期初按期初价、差额可勾稽
  - 接口返回 fx_effect / change / internal_offsets
  - 文档验收编号统一到 A0–A65, DESIGN 待办移除已完成的汇率影响行
  - 验证: python scripts/sta_check.py 66 项全绿
- feat[python]:落地合并现金流量表折算契约并新增A66
  - 流量折算政策显式化: rate_policy 取 period_average(默认) / txn_date_spot, 随报表披露
  - txn_date_spot 逐张凭证按发生日即期折算, 大额离散项目不被期间均值抹平
  - FxRate 增 jurisdiction/mechanism/fixing_time, quote() 返回完整报价与缓存键
  - CashFlow 增 rate_policy 与 change, 渲染补汇率影响行与政策脚注
  - A66 校验: 未知政策被拒、余额不随政策变、汇率影响 = 期末−期初−流量、与 OCI 分通道
  - 接口接受并回显 rate_policy
  - DESIGN 新增 §13: 三档职责、计算契约、报价服务键、四条不变量、净投资边界
  - 文档验收编号统一到 A0–A66
  - 验证: python scripts/sta_check.py 67 项全绿
- feat[python]:净投资标记落合同主数据并按IAS21.45分流折算差
  - 合同主数据增 type / net_investment / counterparty_entity / effective_from / evidence
  - 内部收付台账必填 contract_id 并校验合同引用; 内部合同对两边主体都可见
  - 内部往来分录按合同打 aux「净投资」标记, 台账不再自填性质
  - 合并折算差分流: 净投资进 OCI, 普通往来进损益(期末结转利润分配), 现金影响行只由现金桥接决定
  - 修正内部往来轧差补偿的方向错误(旧代码只在 offset=0 的样例下通过, 从未被触发)
  - 内部合同不是对外应税凭证, 印花税计提跳过
  - A67 用跨境内部借贷造数验证两支分流与现金行隔离
  - DESIGN §13.4/13.5 同步为合同层口径
  - 验证: python scripts/sta_check.py 68 项全绿
- docs[python]:补充普通往来汇兑差额在合并利润表的列示缺口
  - DESIGN §13.5 记录: 该差额当前按已结转损益列在利润分配, 利润表未单列
  - 验证: 仅文档, 不影响 python scripts/sta_check.py 的 68 项结果
- feat[python]:合并利润表单列内部往来汇兑差额并新增A68
  - 合并利润表本年累计增行「内部往来汇兑差额」, 取数与合并资产负债表同一口径
  - 只有普通往来的折算差入表, 净投资那一支仍进 OCI, 不在利润表出现
  - 净利润按费用口径扣减该行, 汇兑收益为负
  - A68 用同一组跨境造数跑 net_investment 两支: 一支有行并入净利润, 一支无行
  - DESIGN 验收清单与 §13.5 同步, 文档编号统一到 A0–A68
  - 验证: python scripts/sta_check.py 69 项全绿
- feat[python]:报告期间参数化并让汇兑差额按期间增量列示
  - asof 增 Period 与 parse_period: 年 / 季 / 半年 / 月 / 单日 / 起..止(生命周期末段)
  - 利润表(单体与合并)接受 period: 本期按期间取数, 累计按会计年度起点取数
  - 合并利润表的内部交易、未实现利润、汇兑差额都按各自期间抵消, 不再写死本年累计
  - 汇兑差额按期间增量计算: 期末累计 − 期初前一日累计; 本期与累计各用各自区间
  - 本期净利润改由调整后的收入合计与成本费用合计勾稽
  - 接口 income-statement 与合并利润表接受 period 参数, 非法期间返回 400
  - A67-A69 共用一套跨境造数; A69 验证 Q3 本期/累计、9 月本期为零、自定义区间
  - 验证: python scripts/sta_check.py 70 项全绿
- feat[python]:现金流量表接入报告期间并新增A70
  - cashflow.build 接受 period: 期初取期间起始日前一日余额, 期末取期间结束日
  - 折算口径按期初/期末即期, 期间平均改为任意区间的月末即期均值(period_average_rate)
  - 合并现金流量表: 内部收付只抵消落在本期间的部分, 期间外不重复扣减
  - 管理币种现金流量表同步支持 period
  - 接口 cashflow 与合并现金流接受 period 并回显
  - A70 校验: 期初期末边界、折算后勾稽、相邻期间首尾相接、Q3 不再抵消 Q2 收付
  - DESIGN 清单与 §13.5、README 同步, 编号 A0–A70
  - 验证: python scripts/sta_check.py 71 项全绿
- chore[multi]:补齐 Rust 侧 labs 与 mpr 模块声明
  - lib.rs 增加 pub mod labs / pub mod mpr, 与 Python 侧同名包对齐
  - 两个 mod.rs 先留空, 模块内容属下一阶段
  - 验证: cargo check 通过
- docs[multi]:提交规范语言枚举去掉 go 并补上 rust
  - language 取值改为 python / rust / multi, 对齐本仓 python 为 spec、rust 为生产实现的现状
  - 明确 go 代码只是寄存在 mpr/scoring, 日后迁出, 不参与本仓语言标注
  - 跨语言示例统一改为 python,rust
  - 验证: 文档变更, 不影响 python scripts/sta_check.py 的 71 项结果
- chore[python]:pyproject 按优先级分组重排版
  - 分组顺序: 构建 → 项目元数据(名称/许可/作者/依赖) → 项目链接 → 可选依赖 → 工具
  - 作者段并入元数据组, [project.urls] 前移到可选依赖之前
  - 仅调整段落顺序与空行, 注释与键值一字未改
  - 验证: tomllib 解析前后完全一致, 注释行 diff 为空
- chore[python]:requires-python 移出许可与作者段
  - 运行环境要求与运行时依赖归为一组, 不再紧贴 PEP 639 许可声明
  - 仅移动位置与空行, 注释与键值未改
  - 验证: tomllib 解析与上一版完全一致, 注释行 diff 为空
- chore[python]:为 requires-python 补一行运行环境注释
  - 说明最低支持 Python 3.12, 低版本不保证可用
  - 仅新增一行注释, 键值未改
  - 验证: tomllib 解析通过
- fix[python]:持久化补回分录辅助核算与属地，A35 覆盖
  - store 写凭证时只序列化 科目/金额/辅助, 丢掉 aux 与 jurisdiction, 读回后辅助核算全空
  - 补写 aux/jurisdiction, 读回时恢复; 旧库缺字段按空值兼容
  - ledger.digest 纳入 aux/jurisdiction, A35 的存盘往返比对不再漏项
  - 反向验证: 故意丢 aux 时 A35 报"凭证内容与存盘前不一致"
  - 验证: python scripts/sta_check.py 71 项全绿
- feat[python]:期间覆盖分类与管理口径，合并成员缺席显式报错
  - reports.income_statement 增 rate_ytd: 本期与累计各用各自区间的平均汇率
  - profit_by_class / _classified_income 接受 period, 2027 分类表不再只认年度累计
  - statements.income_statement、income_statement_by_class、management.income_statement 同步支持 period
  - consolidation.members_missing + 接口: 合并范围成员不在账套时返回 409, 不再静默出空表
  - A71 验证分类三季度 = 累计差、两栏汇率分离、管理币种累计按累计区间
  - A72 验证成员缺席识别与虚拟合并显式报错
  - 文档验收编号统一到 A0–A72
  - 验证: python scripts/sta_check.py 73 项全绿
- perf[python]:内部往来差额只折算往来科目，凭证按doc_id增量写入
  - 合并利润表算期间汇兑差额时不再整本账折算三次, 改为只取内部往来余额 × 期末即期
  - multi 增 internal_fx_split 与带 as_of 的净投资余额, consolidated 与报表共用同一口径
  - store._write_ledger 改为按 doc_id 增量同步: 内容未变不重写, 只处理新增/变更/删除
  - 逐票录入时每存一次从"全表删除重插"降为"读一次 doc_id + 写一张凭证"
  - 验证: python scripts/sta_check.py 73 项全绿
- fix[python]:内部收付台账校验收付双方与合同对方一致
  - load_settlements 传入合同主数据时, 除存在性外还比对 counterparty_entity 与收付双方
  - A67 增加错配合同的反向用例: 对方主体对不上必须拒绝
  - 明确 contract_id 的职责: 溯源与对方校验; 净投资性质仍由余额侧单据所挂合同决定
  - 验证: python scripts/sta_check.py 73 项全绿
- feat[python]:新增主体画像与准则适用路径规则（A73）
  - profile.py: 法律形式/行业/规模/增值税身份按生效区间版本化, 准则口径由规则推导
  - 划型按《中小企业划型标准规定》(工信部联企业〔2011〕300号), 大型为中型上限之上
  - 准则适用路径: 中途达标次年 1 月 1 日转 CAS, 已转不回退, 金融/公开交易/集团内直接 CAS
  - 收购主体按被收购时形态作为首段画像, 不补算从小做起的历次升级
  - 个体工商户不参与划型, 走个体工商户会计制度; 小规模纳税人原则上按季申报
  - data/entity_profiles.yaml 收录 SH-01/BJ-01 当前画像
  - A73 覆盖个体户/小微/升级次年生效/不回退/收购大型银行/公开交易/非法取值
  - DESIGN 新增 §14, 文档编号统一到 A0–A73
  - 验证: python scripts/sta_check.py 74 项全绿
- feat[python]:增值税支持季度申报期与小规模优惠时点判定（A74）
  - filing 增 span/quarter: 任意申报区间按期初前一日留抵 + 区间合计计算
  - of() 改走 span, 单月与季度共用同一套聚合, 申报表销售额按区间取数
  - 新增 data/tax/vat_small.yaml: 月10万/季30万免征、3%减按1%, 2023-01-01 至 2027-12-31
  - small_scale_policy 按 as-of 解析, 优惠期外不豁免也不报错; 免征按季度销售额整体判定
  - A74 校验季度与三个月聚合一致、期初留抵衔接、应纳额恒等式、免征边界 30 万/30 万零 1 分
  - DESIGN §14 与验收清单同步, 编号 A0–A74
  - 验证: python scripts/sta_check.py 75 项全绿
- feat[python]:增值税申报接口支持季度期间（A75）
  - vat-return 接受 period: 季度/半年/自定义区间走 filing.span, 不传时仍按 year+month
  - 响应回显期间标签(2026Q2 / 2026-03), 早于账套首票的区间返回 404
  - 申报表渲染标题按区间显示, 不再固定写成月份
  - A75 校验接口与 filing.quarter 同源、按月路径保持兼容、早期区间 404
  - DESIGN 清单与 README 同步, 编号 A0–A75
  - 验证: python scripts/sta_check.py 76 项全绿
- feat[python]:新增主体生命周期状态机（A76）
  - lifecycle.py: active/migrated/deregistered/revoked/merged 按生效区间版本化
  - 迁移只换属地、账簿延续; 注销/吊销/被合并后不得记账
  - 终期取终止当年 1 月 1 日至终止日; merged 必须写承接主体, migrated 必须写新属地
  - 状态按 as-of 解析, 区间重叠或未封口直接拒绝
  - data/lifecycles.yaml 收录 SH-01/BJ-01 在营状态
  - A76 覆盖注销前后、终期边界、迁移延续与属地切换、合并终止、重叠与缺字段
  - DESIGN 新增 §15, 文档编号统一到 A0–A76
  - 验证: python scripts/sta_check.py 77 项全绿
- feat[python]:分类词表按时点版本化（A77）
  - taxonomy.py + data/taxonomy.yaml: 法律形式/增值税身份/划型标准/会计制度各自带生效区间
  - 词表只回答某日存在哪些取值; 归属判断仍由 profile 负责
  - 画像加载时校验取值在区间内存在: 1990 年的小规模纳税人、1987 年前的个体工商户直接拒绝
  - 准则口径落到当日施行的制度: 2006 小型→小企业会计制度, 2013 起→小企业会计准则;
    2006 中型→企业会计制度, 2007 起→企业会计准则
  - 个体工商户 1987-09-01 起才有法定形态, 词条注明 2011 年条例更替
  - A77 覆盖 1994/1987/1994-07/2003/2011-06 各边界与超时代码拒绝
  - DESIGN §14 增分类词表区间表, 编号 A0–A77
  - 验证: python scripts/sta_check.py 78 项全绿
- feat[python]:记账闸门接入生命周期并按准则选择科目表（A78）
  - Importer 增 lifecycle: 注销/吊销/被合并之后的新票直接拒绝, 迁移期间照常入账
  - build_ledgers 与录票接口按主体传入生命周期, 不再绕过闸门
  - Book.coa 增 accounting_regime: 准则决定取哪套科目表, 与制度时间轴正交
  - 已收录: 企业会计准则(含 2006 企业会计制度); 小企业/个体户/金融未收录时显式报错, 不回退 CAS
  - A78 校验: 2006 可取企业会计制度、2007 起禁止、未收录准则报错、注销前后与迁移当日
  - DESIGN §14/§15 与 README 同步, 编号 A0–A78
  - 验证: python scripts/sta_check.py 79 项全绿
- chore[python]:演示账套画像暂标 medium 对齐 CAS 科目表
  - SH-01 / BJ-01 的 scale 由 small 改为 medium, 与当前只收录 CAS 科目表的现实对齐
  - ProfileEra 增 note 字段, 两条画像写明"演示账套, 待小企业科目表到位后改回 small"
  - A73 改为断言演示账套走 CAS、规模为 medium 且必须带原因注解, 防止画像与账套假一致
  - DESIGN §14 记录临时口径与回退条件
  - 验证: python scripts/sta_check.py 79 项全绿
- feat[python]:收录小企业会计准则科目表并接入准则选表
  - 从财政部附录 PDF 提取 66 个科目, 编号/名称照录, 标注类别/余额方向/损益分类
  - data/coa/accounting.yaml 登记准则到科目表; Book.coa(day, small_enterprise) 2013 起可取
  - 未收录准则(个体工商户/金融)仍显式报错; 2013 年前取小企业科目表报未施行
  - A78 校验 66 个科目、关键科目名称与生效边界
  - 演示账套仍按 medium/CAS: 业务规则与报表行项目未按 5xxx 科目映射, 直接切换会产出科目表里不存在的账
  - 画像注解与 DESIGN §14 同步为"科目表已收录, 待规则与报表映射"
  - 验证: python scripts/sta_check.py 79 项全绿
- fix[python]:小企业 5403 按 2016-05-01 补更名区间（A78）
  - 5403 拆成两段: 2013-01-01~2016-04-30 营业税金及附加; 2016-05-01 起税金及附加
  - 依据财会〔2016〕22号: 科目名称调整, 房产税/土地使用税/车船税/印花税改列本科目
  - A78 增加更名前后的名称边界断言, 防止只写新名或只写旧名
  - DESIGN §2 明确原则: 规则本身必须带生效区间, 不论大小、不论是否只是更名
  - 验证: python scripts/sta_check.py 79 项全绿
- docs[multi]:重构 docs 索引并按四个来源同步准则附件
  - docs 每级目录补 README 索引: docs/、finance/、cas/、cas/attachments/
  - CAS ↔ IFRS 转换调整分录移入 cas/，索引同步
  - CAS 文档索引从 finance/README 下沉到 cas/README，同步脚本改写该处标记位
  - casc_sync 增「工作通知」栏目: 关键词筛选、征求意见稿标效力、末页 404 容错
  - 小企业准则按工作通知来源收录，附件改用财政部官方 PDF（正文 + 科目表）
  - 附件改为下载归档到 cas/attachments/，多附件逐个登记，已归档不重复下载
  - casc_watch 关键词补小企业、个体工商户、金融企业、财务报表格式
  - 已归档 106 个附件（约 27MB），正文/索引/附件链接校验 0 缺失
  - 验证: casc_sync --dry-run 156 项未变，casc_watch 正常输出
- docs[multi]:更新时间按文件时间记录，同步默认复用附件并限速
  - 更新时间优先取 HTTP Last-Modified，缺失时用本次抓取时刻，统一为 YYYY-MM-DD HH:MM:SS
  - html 页面的时间落在索引表「更新时间」列，附件落在条目的附件行
  - 同步默认复用已归档附件，只有新增或 --refresh 才重新下载
  - 条目间隔默认 0.6 秒；遇 403/429 立即停止本次抓取，避免被封 IP
  - 抓取失败不抹掉已有索引行，该行时间标「抓取失败」
  - 全量校验 156 条未变、105 个附件链接 0 缺失
- docs[multi]:为 attachments 生成文件索引并对上准则条目
  - docs/finance/cas/attachments/README.md 由脚本按各条目附件段生成: 文件 → 所属条目 → 原文 → 更新时间
  - 未归档（源站 404）单列，附所属条目与失败原因
  - 索引正则兼容附件名内含方括号的情况（如“财会[2016]22号”）
  - 105 个已归档附件全部入索引，0 个链接缺失
  - 索引随 casc_sync 每次同步重建，不手写
- feat[python]:接入小企业会计准则业务规则并守护科目映射（A79）
  - data/rules/small_enterprise 覆盖 21 类业务的 5xxx 科目映射，政策沿用基础规则
  - RuleBook 支持准则上下文：小企业账套取 5xxx 规则，其余仍走 CAS
  - Importer 按 ledger.accounting_regime(doc.issued) 选择规则；build_ledgers 挂主体画像
  - A79 校验：小企业票产出 5001、分录科目 ⊆ 小企业科目表、CAS 上下文不被污染、规则全覆盖
  - 演示账套仍为 medium/CAS：报表行项目映射尚未按 5xxx 接入
  - DESIGN/README 同步，编号 A0–A79
  - 验证：python scripts/sta_check.py 80 项全绿
- feat[python]:打通小企业准则的科目取用、报表映射与全链路（A80）
  - book.coa 的调用点改按 ledger.accounting_regime(day) 取表：报表、结转、税金、资产、折算
  - 新增小企业资产负债表/利润表行项目映射（small_balance.yaml / small_income.yaml）
  - close_all 按年度设置准则上下文，小企业不确认递延所得税
  - A80 用独立主体跑通建账→入账→结转→出表：5xxx 科目、报表平衡、净利润 7500
  - 演示主体 SH-01/BJ-01 保持 medium/CAS：已执行 CAS 按财会〔2011〕17号不得转回小企业
  - 修正 opening.validate 的签名，期初校验按账套准则取科目表
  - DESIGN/README/画像注解同步，编号 A0–A80
  - 验证：python scripts/sta_check.py 81 项全绿
- feat[python]:终止经营业务线按生效日标记并单列损益（A81）
  - Document 增 business 字段；data/discontinued.yaml 登记主体+业务线+生效日
  - posting 给该业务线的损益行打 aux「终止经营」，资产负债行不动
  - 分类利润表把带标记的损益归入「终止经营」，不重复计入经营
  - 利润表增加「其中：终止经营损益」备忘行，本期与累计各按区间汇总
  - A81 校验：生效日前不标、生效日后标、其他业务线不误标、分类与利润表金额
  - DESIGN 新增 §16，README/清单同步，编号 A0–A81
  - 验证：python scripts/sta_check.py 82 项全绿
- feat[python]:2027 附注补管理层业绩指标与调节表（A82）
  - data/report/mpm.yaml: 指标定义、来源、准则口径基础与逐项调节(科目+方向)
  - notes.management_measures 按科目区间算调节项, 输出「基础→调节→指标值」可回算表
  - 附注新增「七、管理层业绩指标」; 指标不回写报表, 只是补充口径
  - A82 校验: 基础=利润总额、调节表可回算、定义/来源非空、附注确实披露
  - DESIGN 新增 §17, README/清单同步, 编号 A0–A82
  - 验证: python scripts/sta_check.py 83 项全绿
- feat[python]:汇率报价补齐辖区/机制/定盘时点并强制法定折算（A83）
  - data/fx/rates.yaml 每条报价增加 jurisdiction / mechanism / fixing_time
  - FxBook.official_rate: only official 可用于法定折算, market_proxy 直接拒绝
  - translation.close_rate 改走 official_rate, 期间平均与期末折算一并受约束
  - GHS 定盘时点未核实, 字段留空并标注待核; 其余人民币报价记 09:15
  - A83 校验: 辖区/机制/出处齐备、rate 与 quote 一致、market_proxy 被拒
  - DESIGN §13.2 与 README 同步, 编号 A0–A83
  - 验证: python scripts/sta_check.py 84 项全绿
- feat[python]:即期汇率接入 mopr 报价并生成年度快照（A84）
  - sta.fx.quote_from_mopr: USD/HKD 走人行 PBOC, GHS 走加纳银行 BOG 并取倒数
  - 返回 rate + publish_date(定盘日) + 发布场所 + 辖区, 价与日绑定
  - FxRate 增 publish_date 字段并支持 YAML 解析
  - scripts/fx_sync.py: 按年生成汇率快照, 默认只预览, --write 才覆写; 未来日期取最新可得价
  - A84 校验: 三币种汇率/辖区/场所/机制/定盘日, 周末查询自然前溯
  - 当前 rates.yaml 仍为示例快照; 换真实快照会改变 FX 断言基线, 需单独一轮
  - DESIGN §13.2 与 README 同步, 编号 A0–A84
  - 验证: python scripts/sta_check.py 85 项全绿
- refactor[python]:明确 mopr 报价方向与直接/间接标价法口径（A84）
  - quote_from_mopr 注释写明 base 是报价币、汇率取自 base 国官方、mopr 已归一到 1 foreign = ? base
  - 返回增加 symbol 与 inverted, 记录原生报价方向(USDCNY 直接 / CNYGHS 取倒数)
  - GHS 仍以 base=GHS 单源取价后取倒数, 不跨源拼价
  - A84 增加报价符号与换算方向断言
  - DESIGN §13.2 补充直接标价法/间接标价法说明
  - 验证: python scripts/sta_check.py 85 项全绿
- refactor[python]:汇率报价按记账主体本位币选源（A84）
  - quote_from_mopr 增加 base 参数: base 就是记账主体本位币, 返回 1 外币 = ? base
  - source 按 base 自动绑定: CNY→PBOC/GHS→BOG/USD→FED/HKD→HKMA/EUR→ECB
  - 保留 BOG 以 GHS 为本币的单源回退(CNY 直连 GHS 时取倒数), 不跨源拼价
  - symbol / inverted 记录原生报价方向; 辖区随 base 走
  - A84 增加 GHS 本位币看美元(USDGHS/BOG)的用例
  - DESIGN §13.2 同步本位币与 source 映射
  - 验证: python scripts/sta_check.py 85 项全绿
- refactor[python]:A84 兼容 GHS 直连与修复前的单源回退
  - mopr 的 BOG/GHS 方向问题已确认是库 bug、正在修; 回退只作临时兼容
  - A84 改为校验语义不变量: GHS 价来自 BOG、辖区 GH、符号与换算方向一致、汇率合理
  - 直连(GHSCNY)与回退(CNYGHS 取倒数)两种路径都通过, 修复后无需改测试
  - fx.py 注释标明回退会随 mopr 修复自动失效
  - 验证: python scripts/sta_check.py 85 项全绿
- fix[python]:适配 mopr 新版汇率接口
  - mopr 0.0.102 起 exchange_rate(base, quote) 口径为 1 base = ? quote，
    as_of/source 改为关键字参数；旧调用（1 外币 = ? 本币 + 位置时间戳）已失效
  - quote_from_mopr 改按「1 外币 = ? 本位币」调用 exchange_rate(currency, base)，
    不再手工取倒数；同币种直接返回恒等报价
  - 源按币对自动路由，未挂牌时依次退到外币、本位币所属官方源，只换源不拼价；
    DataGapError 原样抛出，不退到别的源或陈旧数据
  - 带出 formation（DIRECT/INVERSE/CROSS_LOCAL/CROSS_USD）与 value_date、
    发布方；辖区跟发布方走（GHS 折 CNY 由 BOG 挂牌，辖区 GH）
  - FxRate 增加 formation 字段，fx_sync 生成快照时写入
  - A84 重写：校验币对方向、形成方式、换算方向、报价源、辖区、定盘日与同币种恒等
  - 验证：python scripts/sta_check.py，85 项全绿
- fix[python]:按 mopr 签名显式传 base/quote
  - mopr 签名为 exchange_rate(base, quote) = 1 base = ? quote，base 是表达式中
    等于 1 的一侧，quote 是折算结果
  - 本函数要「1 外币 = ? 本位币」，对应 mopr.base=外币、mopr.quote=本位币；
    两套命名里的 base 不是同一个东西，改为关键字传参并注明映射
  - A84 增加本位币 USD 的方向用例：1 CNY = ? USD 由美联储挂牌，
    与 CNY 本位币下 1 USD = ? CNY 由人行挂牌互为反向，参数写反即失败
  - 验证：python scripts/sta_check.py，85 项全绿
- feat[python]:汇率源由注册地确定并支持交叉套算
  - jurisdictions.yaml 增加 fx_source（CN→pboc、HK→hkma、GH→bog、US→fed），
    注册地成为汇率源的唯一事实源，不再让 mopr 按币对自动猜源
  - quote_from_mopr 增加 jurisdiction 参数；显式按该源取价，交叉盘由该源
    本币锚套算（CROSS_LOCAL），本币锚缺格才降美元锚（CROSS_USD）
  - 该源无腿可套时才退到币种所属官方源，以 cross_jurisdiction 留痕；
    同时返回 book_jurisdiction / source_jurisdiction / pivot / source_legs
  - 同一 EUR/USD：CN 主体经人行 CNY 锚得 1.134741（CROSS_LOCAL），
    US 主体经美联储直盘得 1.133600（DIRECT），差异可解释、可追溯
  - fx_sync 显式以 CN 主体生成快照；GHS 的辖区按发布方为 GH 而非本位币所在 CN
  - A84 重写：注册地定源、交叉盘锚点、跨辖区回退、未登记注册地直接拒绝
  - 验证：python scripts/sta_check.py，85 项全绿
- docs[python]:修正人行 GHS 与定盘路径的表述
  - 人行经 CFETS 实际公布 CNY/GHS 的中间价、参考汇率与即期价，
    此前「PBOC 无 GHS」的说法不成立；退到 BOG 是 mopr 的 PBOC 源未接该列，
    补齐后会自动回到 PBOC
  - 记录三条公布路径：中间价 / 参考汇率 09:15、即期 11:30，
    数值相同但口径与公布路径不同
  - 法定收盘价取中间价；fixing_time 不写死，mopr 的 publish_timestamp
    目前是抓取时刻而非官方定盘时刻
  - 仅改注释与设计文档，行为不变；验证 python scripts/sta_check.py，85 项全绿
- docs[python]:记录人民币参考汇率的公布路径与 GHS 样本
  - 人行经 CFETS 三条路径：中间价 09:15（主要挂牌货币）、参考汇率 11:00
    （含 GHS 等未进中间价表的货币）、即期 11:30（CFETS 口径，与中间价同值）
  - 法定收盘价取中间价；中间价未覆盖的币种取参考汇率
  - 记录样本：2026-09-30 CNY/GHS = 1.7312（参考汇率），折 1 GHS = 0.577634 CNY；
    当日 BOG 为 0.573625，相差约 0.7%，用来说明退源必须带 cross_jurisdiction
  - fixing_time 仍不写死：mopr 的 publish_timestamp 是抓取时刻，不是官方定盘时刻
  - 仅改注释与设计文档，行为不变；验证 python scripts/sta_check.py，85 项全绿
- release version 0.1.4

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


[Unreleased]: https://codeberg.org/quant1x/foundations/compare/v0.1.8...HEAD
[0.1.8]: https://codeberg.org/quant1x/foundations/compare/v0.1.7...v0.1.8
[0.1.7]: https://codeberg.org/quant1x/foundations/compare/v0.1.6...v0.1.7
[0.1.6]: https://codeberg.org/quant1x/foundations/compare/v0.1.5...v0.1.6
[0.1.5]: https://codeberg.org/quant1x/foundations/compare/v0.1.4...v0.1.5
[0.1.4]: https://codeberg.org/quant1x/foundations/compare/v0.1.3...v0.1.4
[0.1.3]: https://codeberg.org/quant1x/foundations/compare/v0.1.2...v0.1.3
[0.1.2]: https://codeberg.org/quant1x/foundations/compare/v0.1.1...v0.1.2
[0.1.1]: https://codeberg.org/quant1x/foundations/compare/v0.1.0...v0.1.1

[0.1.0]: https://codeberg.org/quant1x/foundations/releases/tag/v0.1.0
