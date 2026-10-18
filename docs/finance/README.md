# finance

财务口径资料。**跨品种**：不绑定证券、外汇等任一资产大类，放的是准则、科目、口径这类通用材料。

- 这里只收**原始资料与口径说明**；要落成数据契约与代码的，去 `panshi/data/`（Rust 侧同构）。
- 文件一律用 ASCII 小写下划线命名（中文文件名会让脚本、跨平台工具与 git 索引显示都变麻烦）。
- 新增资料请同步登记到下表的索引，并写明主题与来源。
- 准则类资料由 `python scripts/casc_sync.py` 抓取（索引段落按 `casc-index` 标记位重建，不要手改标记之间的内容）。

## 索引

| 文件 | 主题 | 说明 |
| --- | --- | --- |
| [cas_ifrs_adjusting_entries.xlsx](cas_ifrs_adjusting_entries.xlsx) | CAS ↔ IFRS 转换调整分录 | 中国企业会计准则与国际财务报告准则之间的转换调整分录手册 |

<!-- casc-index: begin -->

## 企业会计准则（CAS）

来源：财政部会计准则委员会 <https://www.casc.org.cn/qykjzz/>，按站点列表顺序收录（共 59 条）。

| # | 文件 | 原文 | 本地 |
| --- | --- | --- | --- |
| 1 | 企业会计准则——基本准则（2014） | [链接](https://www.casc.org.cn/2018/0815/202818.shtml) | [cas_basic_2014](cas/cas_basic_2014.md) |
| 2 | 企业会计准则——基本准则（2006） | [链接](https://www.casc.org.cn/2018/0815/202817.shtml) | [cas_basic_2006](cas/cas_basic_2006.md) |
| 3 | 企业会计准则第1号——存货（2006） | [链接](https://www.casc.org.cn/2018/0815/202816.shtml) | [cas_01_2006](cas/cas_01_2006.md) |
| 4 | 企业会计准则第2号——长期股权投资（2014） | [链接](https://www.casc.org.cn/2018/0815/202815.shtml) | [cas_02_2014](cas/cas_02_2014.md) |
| 5 | 企业会计准则第2号——长期股权投资（2006） | [链接](https://www.casc.org.cn/2018/0815/202814.shtml) | [cas_02_2006](cas/cas_02_2006.md) |
| 6 | 企业会计准则第3号——投资性房地产（2006） | [链接](https://www.casc.org.cn/2018/0815/202813.shtml) | [cas_03_2006](cas/cas_03_2006.md) |
| 7 | 企业会计准则第4号——固定资产（2006） | [链接](https://www.casc.org.cn/2018/0815/202812.shtml) | [cas_04_2006](cas/cas_04_2006.md) |
| 8 | 企业会计准则第5号——生物资产（2006） | [链接](https://www.casc.org.cn/2018/0815/202811.shtml) | [cas_05_2006](cas/cas_05_2006.md) |
| 9 | 企业会计准则第6号——无形资产（2006） | [链接](https://www.casc.org.cn/2018/0815/202810.shtml) | [cas_06_2006](cas/cas_06_2006.md) |
| 10 | 企业会计准则第7号——非货币性资产交换（2019） | [链接](https://www.casc.org.cn/2018/0815/202809.shtml) | [cas_07_2019](cas/cas_07_2019.md) |
| 11 | 企业会计准则第7号——非货币性资产交换（2006） | [链接](https://www.casc.org.cn/2018/0815/202808.shtml) | [cas_07_2006](cas/cas_07_2006.md) |
| 12 | 企业会计准则第8号——资产减值（2006） | [链接](https://www.casc.org.cn/2018/0815/202807.shtml) | [cas_08_2006](cas/cas_08_2006.md) |
| 13 | 企业会计准则第9号——职工薪酬（2014） | [链接](https://www.casc.org.cn/2018/0815/202806.shtml) | [cas_09_2014](cas/cas_09_2014.md) |
| 14 | 企业会计准则第9号——职工薪酬（2006） | [链接](https://www.casc.org.cn/2018/0815/202805.shtml) | [cas_09_2006](cas/cas_09_2006.md) |
| 15 | 企业会计准则第10号——企业年金基金（2006） | [链接](https://www.casc.org.cn/2018/0815/202804.shtml) | [cas_10_2006](cas/cas_10_2006.md) |
| 16 | 企业会计准则第11号——股份支付（2006） | [链接](https://www.casc.org.cn/2018/0815/202803.shtml) | [cas_11_2006](cas/cas_11_2006.md) |
| 17 | 企业会计准则第12号——债务重组（2019） | [链接](https://www.casc.org.cn/2018/0815/202802.shtml) | [cas_12_2019](cas/cas_12_2019.md) |
| 18 | 企业会计准则第12号——债务重组（2006） | [链接](https://www.casc.org.cn/2018/0815/202801.shtml) | [cas_12_2006](cas/cas_12_2006.md) |
| 19 | 企业会计准则第13号——或有事项（2006） | [链接](https://www.casc.org.cn/2018/0815/202800.shtml) | [cas_13_2006](cas/cas_13_2006.md) |
| 20 | 企业会计准则第14号——收入（2017） | [链接](https://www.casc.org.cn/2018/0815/202799.shtml) | [cas_14_2017](cas/cas_14_2017.md) |
| 21 | 企业会计准则第14号——收入（2006） | [链接](https://www.casc.org.cn/2018/0815/202798.shtml) | [cas_14_2006](cas/cas_14_2006.md) |
| 22 | 企业会计准则第15号——建造合同（2006） | [链接](https://www.casc.org.cn/2018/0815/202797.shtml) | [cas_15_2006](cas/cas_15_2006.md) |
| 23 | 企业会计准则第16号——政府补助（2017） | [链接](https://www.casc.org.cn/2018/0815/202796.shtml) | [cas_16_2017](cas/cas_16_2017.md) |
| 24 | 企业会计准则第16号——政府补助（2006） | [链接](https://www.casc.org.cn/2018/0815/202795.shtml) | [cas_16_2006](cas/cas_16_2006.md) |
| 25 | 企业会计准则第17号——借款费用（2006） | [链接](https://www.casc.org.cn/2018/0815/202794.shtml) | [cas_17_2006](cas/cas_17_2006.md) |
| 26 | 企业会计准则第18号——所得税（2006） | [链接](https://www.casc.org.cn/2018/0815/202793.shtml) | [cas_18_2006](cas/cas_18_2006.md) |
| 27 | 企业会计准则第19号——外币折算（2006） | [链接](https://www.casc.org.cn/2018/0815/202792.shtml) | [cas_19_2006](cas/cas_19_2006.md) |
| 28 | 企业会计准则第20号——企业合并（2006） | [链接](https://www.casc.org.cn/2018/0815/202791.shtml) | [cas_20_2006](cas/cas_20_2006.md) |
| 29 | 企业会计准则第21号——租赁（2018） | [链接](https://www.casc.org.cn/2018/0815/202790.shtml) | [cas_21_2018](cas/cas_21_2018.md) |
| 30 | 企业会计准则第21号——租赁（2006） | [链接](https://www.casc.org.cn/2018/0815/202789.shtml) | [cas_21_2006](cas/cas_21_2006.md) |
| 31 | 企业会计准则第22号——金融工具确认和计量（2017） | [链接](https://www.casc.org.cn/2018/0815/202788.shtml) | [cas_22_2017](cas/cas_22_2017.md) |
| 32 | 企业会计准则第22号——金融工具确认和计量（2006） | [链接](https://www.casc.org.cn/2018/0815/202787.shtml) | [cas_22_2006](cas/cas_22_2006.md) |
| 33 | 企业会计准则第23号——金融资产转移（2017） | [链接](https://www.casc.org.cn/2018/0815/202786.shtml) | [cas_23_2017](cas/cas_23_2017.md) |
| 34 | 企业会计准则第23号——金融资产转移（2006） | [链接](https://www.casc.org.cn/2018/0815/202785.shtml) | [cas_23_2006](cas/cas_23_2006.md) |
| 35 | 企业会计准则第24号——套期会计（2017） | [链接](https://www.casc.org.cn/2018/0815/202784.shtml) | [cas_24_2017](cas/cas_24_2017.md) |
| 36 | 企业会计准则第24号——套期保值（2006） | [链接](https://www.casc.org.cn/2018/0815/202783.shtml) | [cas_24_2006](cas/cas_24_2006.md) |
| 37 | 企业会计准则第25号——保险合同（2020） | [链接](https://www.casc.org.cn/2018/0815/213104.shtml) | [cas_25_2020](cas/cas_25_2020.md) |
| 38 | 企业会计准则第25号——原保险合同（2006） | [链接](https://www.casc.org.cn/2018/0815/202782.shtml) | [cas_25_2006](cas/cas_25_2006.md) |
| 39 | 企业会计准则第26号——再保险合同（2006） | [链接](https://www.casc.org.cn/2018/0815/202781.shtml) | [cas_26_2006](cas/cas_26_2006.md) |
| 40 | 企业会计准则第27号——石油天然气开采（2006） | [链接](https://www.casc.org.cn/2018/0815/202780.shtml) | [cas_27_2006](cas/cas_27_2006.md) |
| 41 | 企业会计准则第28号——会计政策、会计估计变更和差错更正（2006） | [链接](https://www.casc.org.cn/2018/0815/202779.shtml) | [cas_28_2006](cas/cas_28_2006.md) |
| 42 | 企业会计准则第29号——资产负债表日后事项（2006） | [链接](https://www.casc.org.cn/2018/0815/202778.shtml) | [cas_29_2006](cas/cas_29_2006.md) |
| 43 | 企业会计准则第30号——财务报表列报（2014） | [链接](https://www.casc.org.cn/2018/0815/202777.shtml) | [cas_30_2014](cas/cas_30_2014.md) |
| 44 | 企业会计准则第30号——财务报表列报（2006） | [链接](https://www.casc.org.cn/2018/0815/202776.shtml) | [cas_30_2006](cas/cas_30_2006.md) |
| 45 | 企业会计准则第31号——现金流量表（2006） | [链接](https://www.casc.org.cn/2018/0814/202775.shtml) | [cas_31_2006](cas/cas_31_2006.md) |
| 46 | 企业会计准则第32号——中期财务报告（2006） | [链接](https://www.casc.org.cn/2018/0814/202774.shtml) | [cas_32_2006](cas/cas_32_2006.md) |
| 47 | 企业会计准则第33号——合并财务报表（2014） | [链接](https://www.casc.org.cn/2018/0814/202773.shtml) | [cas_33_2014](cas/cas_33_2014.md) |
| 48 | 企业会计准则第33号——合并财务报表（2006） | [链接](https://www.casc.org.cn/2018/0814/202772.shtml) | [cas_33_2006](cas/cas_33_2006.md) |
| 49 | 企业会计准则第34号——每股收益（2006） | [链接](https://www.casc.org.cn/2018/0814/202771.shtml) | [cas_34_2006](cas/cas_34_2006.md) |
| 50 | 企业会计准则第35号——分部报告（2006） | [链接](https://www.casc.org.cn/2018/0814/202770.shtml) | [cas_35_2006](cas/cas_35_2006.md) |
| 51 | 企业会计准则第36号——关联方披露（2006） | [链接](https://www.casc.org.cn/2018/0814/202769.shtml) | [cas_36_2006](cas/cas_36_2006.md) |
| 52 | 企业会计准则第37号——金融工具列报（2017） | [链接](https://www.casc.org.cn/2018/0814/202768.shtml) | [cas_37_2017](cas/cas_37_2017.md) |
| 53 | 企业会计准则第37号——金融工具列报（2014） | [链接](https://www.casc.org.cn/2018/0814/202767.shtml) | [cas_37_2014](cas/cas_37_2014.md) |
| 54 | 企业会计准则第37号——金融工具列报（2006） | [链接](https://www.casc.org.cn/2018/0814/202766.shtml) | [cas_37_2006](cas/cas_37_2006.md) |
| 55 | 企业会计准则第38号——首次执行企业会计准则（2006） | [链接](https://www.casc.org.cn/2018/0814/202765.shtml) | [cas_38_2006](cas/cas_38_2006.md) |
| 56 | 企业会计准则第39号——公允价值计量（2014） | [链接](https://www.casc.org.cn/2018/0814/202764.shtml) | [cas_39_2014](cas/cas_39_2014.md) |
| 57 | 企业会计准则第40号——合营安排（2014） | [链接](https://www.casc.org.cn/2018/0814/202763.shtml) | [cas_40_2014](cas/cas_40_2014.md) |
| 58 | 企业会计准则第41号——在其他主体中权益的披露（2014） | [链接](https://www.casc.org.cn/2018/0814/202762.shtml) | [cas_41_2014](cas/cas_41_2014.md) |
| 59 | 企业会计准则第42号——持有待售的非流动资产、处置组和终止经营（2017） | [链接](https://www.casc.org.cn/2018/0814/202761.shtml) | [cas_42_2017](cas/cas_42_2017.md) |

## 企业会计准则解释

来源：财政部会计准则委员会 <https://www.casc.org.cn/qykjzzjs/>，按站点列表顺序收录。正文多半是印发通知，准则正文在附件里：能转的（PDF/DOCX）已转成文本附在文末，旧版 .doc 无可用转换工具，仅登记附件链接（共 20 条）。

| # | 文件 | 原文 | 本地 |
| --- | --- | --- | --- |
| 1 | 关于印发《企业会计准则解释第20号》的通知 | [链接](https://www.casc.org.cn/2026/0617/283026.shtml) | [cas_interpretation_20](cas/cas_interpretation_20.md) |
| 2 | 关于印发《企业会计准则解释第19号》的通知 | [链接](https://www.casc.org.cn/2025/1219/278496.shtml) | [cas_interpretation_19](cas/cas_interpretation_19.md) |
| 3 | 关于印发《企业会计准则解释第18号》的通知 | [链接](https://www.casc.org.cn/2024/1231/266612.shtml) | [cas_interpretation_18](cas/cas_interpretation_18.md) |
| 4 | 关于印发《企业会计准则解释第17号》的通知 | [链接](https://www.casc.org.cn/2023/1109/248252.shtml) | [cas_interpretation_17](cas/cas_interpretation_17.md) |
| 5 | 关于印发《企业会计准则解释第16号》的通知 | [链接](https://www.casc.org.cn/2022/1213/236476.shtml) | [cas_interpretation_16](cas/cas_interpretation_16.md) |
| 6 | 关于印发《企业会计准则解释第15号》的通知 | [链接](https://www.casc.org.cn/2021/1231/225110.shtml) | [cas_interpretation_15](cas/cas_interpretation_15.md) |
| 7 | 关于印发《企业会计准则解释第14号》的通知 | [链接](https://www.casc.org.cn/2021/0203/213780.shtml) | [cas_interpretation_14](cas/cas_interpretation_14.md) |
| 8 | 关于印发《企业会计准则解释第13号》的通知 | [链接](https://www.casc.org.cn/2020/0106/203859.shtml) | [cas_interpretation_13](cas/cas_interpretation_13.md) |
| 9 | 关于印发《企业会计准则解释第12号——关于关键管理人员服务的提供方与接受方是否为关联方》的通知 | [链接](https://www.casc.org.cn/2017/0621/203860.shtml) | [cas_interpretation_12](cas/cas_interpretation_12.md) |
| 10 | 关于印发《企业会计准则解释第11号——关于以使用无形资产产生的收入为基础的摊销方法》的通知 | [链接](https://www.casc.org.cn/2017/0621/203861.shtml) | [cas_interpretation_11](cas/cas_interpretation_11.md) |
| 11 | 关于印发《企业会计准则解释第10号——关于以使用固定资产产生的收入为基础的折旧方法》的通知 | [链接](https://www.casc.org.cn/2017/0621/203862.shtml) | [cas_interpretation_10](cas/cas_interpretation_10.md) |
| 12 | 关于印发《企业会计准则解释第9号——关于权益法下投资净损失的会计处理》的通知 | [链接](https://www.casc.org.cn/2017/0621/203863.shtml) | [cas_interpretation_09](cas/cas_interpretation_09.md) |
| 13 | 关于印发《企业会计准则解释第8号》的通知 | [链接](https://www.casc.org.cn/2016/0104/203864.shtml) | [cas_interpretation_08](cas/cas_interpretation_08.md) |
| 14 | 关于印发《企业会计准则解释第7号》的通知 | [链接](https://www.casc.org.cn/2015/1113/203865.shtml) | [cas_interpretation_07](cas/cas_interpretation_07.md) |
| 15 | 关于印发《企业会计准则解释第6号》的通知 | [链接](https://www.casc.org.cn/2014/0124/203866.shtml) | [cas_interpretation_06](cas/cas_interpretation_06.md) |
| 16 | 关于印发企业会计准则解释第5号的通知 | [链接](https://www.casc.org.cn/2012/1130/203867.shtml) | [cas_interpretation_05](cas/cas_interpretation_05.md) |
| 17 | 财政部关于印发企业会计准则解释第4号的通知 | [链接](https://www.casc.org.cn/2010/0809/203868.shtml) | [cas_interpretation_04](cas/cas_interpretation_04.md) |
| 18 | 财政部关于印发企业会计准则解释第3号的通知 | [链接](https://www.casc.org.cn/2009/0611/203869.shtml) | [cas_interpretation_03](cas/cas_interpretation_03.md) |
| 19 | 财政部关于印发企业会计准则解释第2号的通知 | [链接](https://www.casc.org.cn/2008/0807/203870.shtml) | [cas_interpretation_02](cas/cas_interpretation_02.md) |
| 20 | 财政部关于印发《企业会计准则解释第1号》的通知 | [链接](https://www.casc.org.cn/2007/1116/203871.shtml) | [cas_interpretation_01](cas/cas_interpretation_01.md) |

## 其他规定

来源：财政部会计准则委员会 <https://www.casc.org.cn/qtgd/>，按站点列表顺序收录。文件名按发布年月日，形如 `cas_misc_YYYYMMDD.md`（共 25 条）。

| # | 文件 | 原文 | 本地 |
| --- | --- | --- | --- |
| 1 | 关于严格执行企业会计准则 切实做好企业2025年年报工作的通知 | [链接](https://www.casc.org.cn/2025/1224/278644.shtml) | [cas_misc_20251224](cas/cas_misc_20251224.md) |
| 2 | 关于进一步贯彻落实新保险合同会计准则的通知 | [链接](https://www.casc.org.cn/2025/0612/272356.shtml) | [cas_misc_20250612](cas/cas_misc_20250612.md) |
| 3 | 关于严格执行企业会计准则 切实做好企业2024年年报工作的通知 | [链接](https://www.casc.org.cn/2025/0106/266797.shtml) | [cas_misc_20250106](cas/cas_misc_20250106.md) |
| 4 | 关于严格执行企业会计准则 切实做好企业2023年年报工作的通知 | [链接](https://www.casc.org.cn/2023/1219/249889.shtml) | [cas_misc_20231219](cas/cas_misc_20231219.md) |
| 5 | 关于印发《企业数据资源相关会计处理暂行规定》的通知 | [链接](https://www.casc.org.cn/2023/0821/245367.shtml) | [cas_misc_20230821](cas/cas_misc_20230821.md) |
| 6 | 关于修订印发2023年度保险公司财务报表格式的通知 | [链接](https://www.casc.org.cn/2022/1230/237153.shtml) | [cas_misc_20221230](cas/cas_misc_20221230.md) |
| 7 | 关于严格执行企业会计准则 切实做好企业2022年年报工作的通知 | [链接](https://www.casc.org.cn/2022/1226/236933.shtml) | [cas_misc_20221226](cas/cas_misc_20221226.md) |
| 8 | 财政部关于印发《资产管理产品相关会计处理规定》的通知 | [链接](https://www.casc.org.cn/2022/0601/229860.shtml) | [cas_misc_20220601](cas/cas_misc_20220601.md) |
| 9 | 关于适用《新冠肺炎疫情相关租金减让会计处理规定》相关问题的通知 | [链接](https://www.casc.org.cn/2022/0527/229684.shtml) | [cas_misc_20220527](cas/cas_misc_20220527.md) |
| 10 | 关于严格执行企业会计准则 切实做好企业2021年年报工作的通知 | [链接](https://www.casc.org.cn/2021/1230/225021.shtml) | [cas_misc_20211230](cas/cas_misc_20211230.md) |
| 11 | 关于印发《律师事务所相关业务会计处理规定》的通知 | [链接](https://www.casc.org.cn/2021/1008/221998.shtml) | [cas_misc_20211008](cas/cas_misc_20211008.md) |
| 12 | 财政部关于调整《新冠肺炎疫情相关租金减让会计处理规定》适用范围的通知 | [链接](https://www.casc.org.cn/2021/0603/217838.shtml) | [cas_misc_20210603](cas/cas_misc_20210603.md) |
| 13 | 关于严格执行企业会计准则 切实加强企业2020年年报工作的通知 | [链接](https://www.casc.org.cn/2021/0205/213980.shtml) | [cas_misc_20210205](cas/cas_misc_20210205.md) |
| 14 | 关于进一步贯彻落实新金融工具相关会计准则的通知 | [链接](https://www.casc.org.cn/2021/0104/212645.shtml) | [cas_misc_20210104](cas/cas_misc_20210104.md) |
| 15 | 财政部关于印发《新冠肺炎疫情相关租金减让会计处理规定》的通知 | [链接](https://www.casc.org.cn/2020/0624/205397.shtml) | [cas_misc_20200624](cas/cas_misc_20200624.md) |
| 16 | 关于印发《永续债相关会计处理的规定》的通知 | [链接](https://www.casc.org.cn/2019/1230/203783.shtml) | [cas_misc_20191230](cas/cas_misc_20191230.md) |
| 17 | 关于印发《碳排放权交易有关会计处理暂行规定》的通知 | [链接](https://www.casc.org.cn/2019/1225/203784.shtml) | [cas_misc_20191225](cas/cas_misc_20191225.md) |
| 18 | 关于修订印发合并财务报表格式（2019版）的通知 | [链接](https://www.casc.org.cn/2019/0927/203785.shtml) | [cas_misc_20190927](cas/cas_misc_20190927.md) |
| 19 | 关于修订印发2019年度一般企业财务报表格式的通知 | [链接](https://www.casc.org.cn/2019/0517/203786.shtml) | [cas_misc_20190517](cas/cas_misc_20190517.md) |
| 20 | 关于修订印发2018年度合并财务报表格式的通知 | [链接](https://www.casc.org.cn/2019/0215/204309.shtml) | [cas_misc_20190215](cas/cas_misc_20190215.md) |
| 21 | 关于保险公司执行新金融工具相关会计准则有关过渡办法的通知 | [链接](https://www.casc.org.cn/2017/0706/203650.shtml) | [cas_misc_20170706](cas/cas_misc_20170706.md) |
| 22 | 关于印发《企业破产清算有关会计处理规定》的通知 | [链接](https://www.casc.org.cn/2016/1227/203789.shtml) | [cas_misc_20161227](cas/cas_misc_20161227.md) |
| 23 | 关于印发《增值税会计处理规定》的通知 | [链接](https://www.casc.org.cn/2016/1214/203790.shtml) | [cas_misc_20161214](cas/cas_misc_20161214.md) |
| 24 | 关于印发《规范“三去一降一补”有关业务的会计处理规定》的通知 | [链接](https://www.casc.org.cn/2016/0928/203792.shtml) | [cas_misc_20160928](cas/cas_misc_20160928.md) |
| 25 | 关于印发《可再生能源电价附加有关会计处理规定》的通知 | [链接](https://www.casc.org.cn/2013/0109/203796.shtml) | [cas_misc_20130109](cas/cas_misc_20130109.md) |

<!-- casc-index: end -->
