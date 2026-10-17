# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""节假日 数据源: RILI.PRO(`https://rili.pro/api/holiday/getDatesList`)。

下面记的是**实测**结论(2026 年, 210 个地区), 不是接口文档给的 —— 上游没有对本仓关心的口径
做任何说明, 故在此备查。当时全部地区的原始报文曾落在 `temp/holidays/`(该目录已被 gitignore)。

## 一、日期范围: 三层

1. **请求粒度是「年」**: 接口只认 `year` 一个时间参数, 一次问一年, 没有起止日期。要一段
   跨度得调用方自己按年循环。`year` 传 0(缺省)表示按该地区时区取当年。
2. **单条记录是「区间」**: `holidayBegin` ~ `holidayEnd` 闭区间, 含首尾。元旦是 01-01 到
   01-03 三天, 不是一条记录一天。`Holiday.dates()` 负责摊平; `end` 缺则退化为单日;
   `end < begin`(脏数据)返回空而不抛。
3. **合并去重、不剔周末**: `dates_of()` 把各条摊平后 `sorted(set(...))`, 两条记录盖到同一
   天只算一次。**落在周六日的日期照样在结果里** —— "周末"是按周历算的, 而部分地区的休息
   日并非周六日, 这一刀留给日历侧按场所口径切。

   参考量(2026 全量): 3391 条记录摊平成 3709 天, 其中 2801 天(75%)落工作日、908 天(24%)
   落周末。中国最极端 —— 9 条 -> 35 天, 19 天落工作日、16 天落周末(连休把双休日整个吞进
   去了), 所以"哪天不开"必须按摊平后的日期算, 不能按节假日的条数算。

## 二、`holiday_type`: 哪些算"不工作、不交易"

`holiday_type` 是整数, `type_name` 是它的中文名, 但**两者都不唯一**, 且各站点口径不一。
实测判定如下(2026 年, 210 个地区, 3391 条记录):

| type   | typeName   | 覆盖地区   | 是否休市 | 依据                                          |
| ------ | ---------- | ---------- | -------- | --------------------------------------------- |
| `1`    | 公众假期   | 152        | **休市** | 主流口径: 阿富汗解放日、开斋节               |
| `2`    | 公众假期   | 20         | **休市** | 与 1 **同名不同码**, 换了一批地区(含加纳)    |
| `7`    | 银行假日   | 3          | **休市** | 银行休业即不开市(英国靠这个)                 |
| `8`    | 法定假日   | 2          | **休市** | 加拿大: 元旦 / 加拿大日 / 劳动节 / 圣诞节    |
| `9`    | 联邦假日   | 1          | **休市** | 美国: 元旦 / MLK / 总统日 / 阵亡将士纪念日   |
| `6`    | 公休日     | 1(卢旺达)  | 休市*    | 含元旦、英雄日                               |
| `None` | (无标记)   | **34**     | 休市*    | 内容都是元旦/解放日/狂欢节, 上游只是没标      |
| `3`    | 非公众假期 | 71         | **不休** | 阿根廷: 父亲节/母亲节/濯足节, 纪念日照常开   |
| `4`    | 政府假日   | 18         | **不休** | 政府机关休, 市场未必(巴西 St. George's Day)  |
| `5`    | 区域假期   | 30         | **不休** | 州/省级: 澳洲堪培拉日、加拿大 28 条省级      |

\\* 存疑: 只有名称可依, 没有类型标记背书。

**故休市集合 = `{1, 2, 6, 7, 8, 9}`, 外加 `None` 兜底; 排除 `{3, 4, 5}`。**

### 两个必须记住的坑

1. **只按 `type == 1` 取, 会把一半关注地区整片漏掉**: 加纳全走 `2`; 英国一条 `1` 都没有
   (靠 `7` 银行假日); 美国走 `9`; 加拿大全国法定只有 `8` 那 4 条(另有 28 条是 `5` 省级,
   不该算); 吉布提 9 条全是 `None`。

   关注地区的实测分布:

   ```
   china           type1 x7  + type3 x2            (妇女节/重阳节在 type3, 本就不该休)
   hong-kong       type1 x15
   singapore       type1 x10
   japan           type1 x16 + type3 x1
   sierra-leone    type1 x12
   ghana           type2 x14 + type3 x1            <- 全走 type2
   united-kingdom  type5 x7  + type7 x6 + type3 x6 <- 无 type1, 靠 type7
   usa             type9 x13 + type3 x3 + type5 x2
   canada          type5 x28 + type8 x4 + type4 x4 <- 全国法定只有 type8 那 4 条
   djibouti        None  x9                        <- 连类型都没有
   ```

2. **`None` 那 34 个地区不能丢**: 若只认 `{1,2,7,8,9}`, 会有 **32 个地区整片消失** ——
   吉布提、安哥拉、波兰、希腊、克罗地亚、芬兰、马耳他、伊朗、约旦、贝宁、布基纳法索、
   乍得、古巴、朝鲜、马其顿、巴新…… 这些地区的条目内容都是常规公共假日, 缺的只是上游
   那一列标记。

## 三、这个源**没有**的东西: 调休补班

中国"节假日调休、周末反而上班"那类条目, 上游**一条都没有**。全量 3391 条记录按
上班/补班/调休/补休/工作日/workday/make-up/in lieu/bridge/observ 全扫, 只命中 2 条:
美属萨摩亚的 "Manu'a Cession Day (in lieu)" 与 "六月节假期"(英文"改日补假"的措辞)。
即: 本源只能回答"哪天休", 回答不了"周末哪天反而开" —— 要补这一层得另找源。

## 四、上游答不出的情况

- 传输层: HTTP 200 正常; 非 200 抛 `RuntimeError`。
- 业务层: 报文里的 `code` 非 0 表示"查不到", 常见 `1003`。注意 **`eu` / `uemoa` 这类是
  HTTP 200 + 业务码 1003** —— 它们不在 `_REGIONS` 里, 上游没有这些区域码。遇见一律按
  "没有数据"返回空列表, 不抛(不是传输层错误)。
"""

import json
from dataclasses import dataclass
from datetime import date, timedelta
from typing import List, Optional
from mopr import io
from mopr.base import Region, Timestamp
# 节假日 数据源: RILI.PRO
# https://rili.pro/api/holiday/getDatesList?regionCode=ghana&year=
HOLIDAY_API_URL = "https://rili.pro/api/holiday/getDatesList"



@dataclass
class RiliRegion:
    area: str
    regionNameZh: str
    regionName: str
    code: str
    ISO_3166_1_alpha_2: str
    
@dataclass
class Holiday:
    """一条节假日。

    上游(`RILI.PRO`)给的是**区间**而非单日: `begin` 到 `end` 之间每一天都不开 ——
    元旦是 01-01 到 01-03 三天。字段名与接口响应一一对应, 便于对照原始报文。

    `holiday_type` 是**可选的**: 上游有 34 个地区(含吉布提)整片不标类型, 此时它是 `None`,
    与"类型 0"不是一回事 —— 故此处用 `Optional[int]` 原样留着, 不用 0 顶替。

    至于哪些类型算"不工作、不交易", 见本模块头部文档的第二节: 简言之休市集合是
    `{1, 2, 6, 7, 8, 9}` 外加 `None` 兜底, 排除 `{3, 4, 5}`。此处不替上层判定, 只把原始
    类型交给日历侧按场所口径处理 —— 因为 `1` 与 `2` 同名(都叫"公众假期")却分属两批地区,
    只认其一会漏掉加纳(`2`)或英国(`7`)这类。
    """
    holiday_id: int = 0
    name: str = ""
    name_en: str = ""
    holiday_type: Optional[int] = None
    type_name: str = ""
    type_color: str = ""
    begin: str = ""
    end: str = ""
    comment: str = ""

    def dates(self) -> List[str]:
        """把区间摊平成每一天的 `YYYY-MM-DD`。"""
        if not self.begin:
            return []
        one_day = timedelta(days=1)
        day = date.fromisoformat(self.begin)
        last = date.fromisoformat(self.end or self.begin)
        result = []
        while day <= last:
            result.append(day.isoformat())
            day += one_day
        return result


_REGIONS = [
    # area,regionNameZh,regionName,regionCode,ISO_3166_1_alpha_2
    # 亚洲
    RiliRegion(area="亚洲", regionNameZh="阿富汗", regionName="Afghanistan", code="afghanistan", ISO_3166_1_alpha_2="AF"),
    RiliRegion(area="亚洲", regionNameZh="亚美尼亚", regionName="Armenia", code="armenia", ISO_3166_1_alpha_2="AM"),
    RiliRegion(area="亚洲", regionNameZh="孟加拉国", regionName="Bangladesh", code="bangladesh", ISO_3166_1_alpha_2="BD"),
    RiliRegion(area="亚洲", regionNameZh="不丹", regionName="Bhutan", code="bhutan", ISO_3166_1_alpha_2="BT"),
    RiliRegion(area="亚洲", regionNameZh="文莱", regionName="Brunei", code="brunei", ISO_3166_1_alpha_2="BN"),
    RiliRegion(area="亚洲", regionNameZh="柬埔寨", regionName="Cambodia", code="cambodia", ISO_3166_1_alpha_2="KH"),
    RiliRegion(area="亚洲", regionNameZh="中国", regionName="China", code="china", ISO_3166_1_alpha_2="CN"),
    RiliRegion(area="亚洲", regionNameZh="东帝汶", regionName="East Timor", code="east-timor", ISO_3166_1_alpha_2="TL"),
    RiliRegion(area="亚洲", regionNameZh="香港特别行政区(中国)", regionName="Hong Kong", code="hong-kong", ISO_3166_1_alpha_2="HK"),
    RiliRegion(area="亚洲", regionNameZh="印度", regionName="India", code="india", ISO_3166_1_alpha_2="IN"),
    RiliRegion(area="亚洲", regionNameZh="印度尼西亚", regionName="Indonesia", code="indonesia", ISO_3166_1_alpha_2="ID"),
    RiliRegion(area="亚洲", regionNameZh="日本", regionName="Japan", code="japan", ISO_3166_1_alpha_2="JP"),
    RiliRegion(area="亚洲", regionNameZh="哈萨克斯坦", regionName="Kazakhstan", code="kazakhstan", ISO_3166_1_alpha_2="KZ"),
    RiliRegion(area="亚洲", regionNameZh="吉尔吉斯斯坦", regionName="Kyrgyzstan", code="kyrgyzstan", ISO_3166_1_alpha_2="KG"),
    RiliRegion(area="亚洲", regionNameZh="老挝", regionName="Lao", code="lao", ISO_3166_1_alpha_2="LA"),
    RiliRegion(area="亚洲", regionNameZh="澳门特别行政区(中国)", regionName="Macau(China)", code="macau", ISO_3166_1_alpha_2="MO"),
    RiliRegion(area="亚洲", regionNameZh="马来西亚", regionName="Malaysia", code="malaysia", ISO_3166_1_alpha_2="MY"),
    RiliRegion(area="亚洲", regionNameZh="马尔代夫", regionName="Maldives", code="maldives", ISO_3166_1_alpha_2="MV"),
    RiliRegion(area="亚洲", regionNameZh="蒙古", regionName="Mongolia", code="mongolia", ISO_3166_1_alpha_2="MN"),
    RiliRegion(area="亚洲", regionNameZh="缅甸", regionName="Myanmar", code="myanmar", ISO_3166_1_alpha_2="MM"),
    RiliRegion(area="亚洲", regionNameZh="尼泊尔", regionName="Nepal", code="nepal", ISO_3166_1_alpha_2="NP"),
    RiliRegion(area="亚洲", regionNameZh="朝鲜", regionName="North Korea", code="north-korea", ISO_3166_1_alpha_2="KP"),
    RiliRegion(area="亚洲", regionNameZh="巴基斯坦", regionName="Pakistan", code="pakistan", ISO_3166_1_alpha_2="PK"),
    RiliRegion(area="亚洲", regionNameZh="菲律宾", regionName="Philippines", code="philippines", ISO_3166_1_alpha_2="PH"),
    RiliRegion(area="亚洲", regionNameZh="新加坡", regionName="Singapore", code="singapore", ISO_3166_1_alpha_2="SG"),
    RiliRegion(area="亚洲", regionNameZh="韩国", regionName="South Korea", code="south-korea", ISO_3166_1_alpha_2="KR"),
    RiliRegion(area="亚洲", regionNameZh="斯里兰卡", regionName="Sri Lanka", code="sri-lanka", ISO_3166_1_alpha_2="LK"),
    RiliRegion(area="亚洲", regionNameZh="叙利亚", regionName="Syria", code="syria", ISO_3166_1_alpha_2="SY"),
    RiliRegion(area="亚洲", regionNameZh="塔吉克斯坦", regionName="Tajikistan", code="tajikistan", ISO_3166_1_alpha_2="TJ"),
    RiliRegion(area="亚洲", regionNameZh="泰国", regionName="Thailand", code="thailand", ISO_3166_1_alpha_2="TH"),
    RiliRegion(area="亚洲", regionNameZh="土耳其", regionName="Turkey", code="turkey", ISO_3166_1_alpha_2="TR"),
    RiliRegion(area="亚洲", regionNameZh="土库曼斯坦", regionName="Turkmenistan", code="turkmenistan", ISO_3166_1_alpha_2="TM"),
    RiliRegion(area="亚洲", regionNameZh="乌兹别克斯坦", regionName="Uzbekistan", code="uzbekistan", ISO_3166_1_alpha_2="UZ"),
    RiliRegion(area="亚洲", regionNameZh="越南", regionName="Vietnam", code="vietnam", ISO_3166_1_alpha_2="VN"),
    
    # 欧洲
    RiliRegion(area="欧洲", regionNameZh="阿尔巴尼亚", regionName="Albania", code="albania", ISO_3166_1_alpha_2="AL"),
    RiliRegion(area="欧洲", regionNameZh="安道尔", regionName="Andorra", code="andorra", ISO_3166_1_alpha_2="AD"),
    RiliRegion(area="欧洲", regionNameZh="奥地利", regionName="Austria", code="austria", ISO_3166_1_alpha_2="AT"),
    RiliRegion(area="欧洲", regionNameZh="阿塞拜疆", regionName="Azerbaijan", code="azerbaijan", ISO_3166_1_alpha_2="AZ"),
    RiliRegion(area="欧洲", regionNameZh="白俄罗斯", regionName="Belarus", code="belarus", ISO_3166_1_alpha_2="BY"),
    RiliRegion(area="欧洲", regionNameZh="比利时", regionName="Belgium", code="belgium", ISO_3166_1_alpha_2="BE"),
    RiliRegion(area="欧洲", regionNameZh="波黑", regionName="Bosnia And Herzegovina", code="bosnia-and-herzegovina", ISO_3166_1_alpha_2="BA"),
    RiliRegion(area="欧洲", regionNameZh="保加利亚", regionName="Bulgaria", code="bulgaria", ISO_3166_1_alpha_2="BG"),
    RiliRegion(area="欧洲", regionNameZh="克罗地亚", regionName="Croatia", code="croatia", ISO_3166_1_alpha_2="HR"),
    RiliRegion(area="欧洲", regionNameZh="塞浦路斯", regionName="Cyprus", code="cyprus", ISO_3166_1_alpha_2="CY"),
    RiliRegion(area="欧洲", regionNameZh="捷克", regionName="Czech Republic", code="czech-republic", ISO_3166_1_alpha_2="CZ"),
    RiliRegion(area="欧洲", regionNameZh="丹麦", regionName="Denmark", code="denmark", ISO_3166_1_alpha_2="DK"),
    RiliRegion(area="欧洲", regionNameZh="爱沙尼亚", regionName="Estonia", code="estonia", ISO_3166_1_alpha_2="EE"),
    RiliRegion(area="欧洲", regionNameZh="法罗群岛", regionName="Faroe Islands", code="faroe-islands", ISO_3166_1_alpha_2="FO"),
    RiliRegion(area="欧洲", regionNameZh="芬兰", regionName="Finland", code="finland", ISO_3166_1_alpha_2="FI"),
    RiliRegion(area="欧洲", regionNameZh="法国", regionName="France", code="france", ISO_3166_1_alpha_2="FR"),
    RiliRegion(area="欧洲", regionNameZh="格鲁吉亚", regionName="Georgia", code="georgia", ISO_3166_1_alpha_2="GE"),
    RiliRegion(area="欧洲", regionNameZh="德国", regionName="Germany", code="germany", ISO_3166_1_alpha_2="DE"),
    RiliRegion(area="欧洲", regionNameZh="直布罗陀", regionName="Gibraltar", code="gibraltar", ISO_3166_1_alpha_2="GI"),
    RiliRegion(area="欧洲", regionNameZh="希腊", regionName="Greece", code="greece", ISO_3166_1_alpha_2="GR"),
    RiliRegion(area="欧洲", regionNameZh="根西", regionName="Guernsey", code="guernsey", ISO_3166_1_alpha_2="GG"),
    RiliRegion(area="欧洲", regionNameZh="匈牙利", regionName="Hungary", code="hungary", ISO_3166_1_alpha_2="HU"),
    RiliRegion(area="欧洲", regionNameZh="冰岛", regionName="Iceland", code="iceland", ISO_3166_1_alpha_2="IS"),
    RiliRegion(area="欧洲", regionNameZh="爱尔兰", regionName="Ireland", code="ireland", ISO_3166_1_alpha_2="IE"),
    RiliRegion(area="欧洲", regionNameZh="曼岛", regionName="Isle Of Man", code="isle-of-man", ISO_3166_1_alpha_2="IM"),
    RiliRegion(area="欧洲", regionNameZh="意大利", regionName="Italy", code="italy", ISO_3166_1_alpha_2="IT"),
    RiliRegion(area="欧洲", regionNameZh="泽西", regionName="Jersey", code="jersey", ISO_3166_1_alpha_2="JE"),
    RiliRegion(area="欧洲", regionNameZh="科索沃", regionName="Kosovo", code="kosovo", ISO_3166_1_alpha_2="XK"),
    RiliRegion(area="欧洲", regionNameZh="拉脱维亚", regionName="Latvia", code="latvia", ISO_3166_1_alpha_2="LV"),
    RiliRegion(area="欧洲", regionNameZh="列支敦士登", regionName="Liechtenstein", code="liechtenstein", ISO_3166_1_alpha_2="LI"),
    RiliRegion(area="欧洲", regionNameZh="立陶宛", regionName="Lithuania", code="lithuania", ISO_3166_1_alpha_2="LT"),
    RiliRegion(area="欧洲", regionNameZh="卢森堡", regionName="Luxembourg", code="luxembourg", ISO_3166_1_alpha_2="LU"),
    RiliRegion(area="欧洲", regionNameZh="马耳他", regionName="Malta", code="malta", ISO_3166_1_alpha_2="MT"),
    RiliRegion(area="欧洲", regionNameZh="摩尔多瓦", regionName="Moldova", code="moldova", ISO_3166_1_alpha_2="MD"),
    RiliRegion(area="欧洲", regionNameZh="摩纳哥", regionName="Monaco", code="monaco", ISO_3166_1_alpha_2="MC"),
    RiliRegion(area="欧洲", regionNameZh="黑山", regionName="Montenegro", code="montenegro", ISO_3166_1_alpha_2="ME"),
    RiliRegion(area="欧洲", regionNameZh="荷兰", regionName="Netherlands", code="netherlands", ISO_3166_1_alpha_2="NL"),
    RiliRegion(area="欧洲", regionNameZh="北马其顿", regionName="North Macedonia", code="north-macedonia", ISO_3166_1_alpha_2="MK"),
    RiliRegion(area="欧洲", regionNameZh="挪威", regionName="Norway", code="norway", ISO_3166_1_alpha_2="NO"),
    RiliRegion(area="欧洲", regionNameZh="波兰", regionName="Poland", code="poland", ISO_3166_1_alpha_2="PL"),
    RiliRegion(area="欧洲", regionNameZh="葡萄牙", regionName="Portugal", code="portugal", ISO_3166_1_alpha_2="PT"),
    RiliRegion(area="欧洲", regionNameZh="俄罗斯", regionName="Russia", code="russia", ISO_3166_1_alpha_2="RU"),
    RiliRegion(area="欧洲", regionNameZh="圣马力诺", regionName="San Marino", code="san-marino", ISO_3166_1_alpha_2="SM"),
    RiliRegion(area="欧洲", regionNameZh="塞尔维亚", regionName="Serbia", code="serbia", ISO_3166_1_alpha_2="RS"),
    RiliRegion(area="欧洲", regionNameZh="斯洛文尼亚", regionName="Slovenia", code="slovenia", ISO_3166_1_alpha_2="SI"),
    RiliRegion(area="欧洲", regionNameZh="西班牙", regionName="Spain", code="spain", ISO_3166_1_alpha_2="ES"),
    RiliRegion(area="欧洲", regionNameZh="瑞典", regionName="Sweden", code="sweden", ISO_3166_1_alpha_2="SE"),
    RiliRegion(area="欧洲", regionNameZh="瑞士", regionName="Switzerland", code="switzerland", ISO_3166_1_alpha_2="CH"),
    RiliRegion(area="欧洲", regionNameZh="乌克兰", regionName="Ukraine", code="ukraine", ISO_3166_1_alpha_2="UA"),
    RiliRegion(area="欧洲", regionNameZh="英国", regionName="United Kingdom", code="united-kingdom", ISO_3166_1_alpha_2="GB"),
    RiliRegion(area="欧洲", regionNameZh="梵蒂冈", regionName="Vatican City", code="vatican-city", ISO_3166_1_alpha_2="VA"),
    
    # 北美洲
    RiliRegion(area="北美洲", regionNameZh="安圭拉", regionName="Anguilla", code="anguilla", ISO_3166_1_alpha_2="AI"),
    RiliRegion(area="北美洲", regionNameZh="安提瓜和巴布达", regionName="Antigua And Barbuda", code="antigua-and-barbuda", ISO_3166_1_alpha_2="AG"),
    RiliRegion(area="北美洲", regionNameZh="巴哈马", regionName="Bahamas", code="bahamas", ISO_3166_1_alpha_2="BS"),
    RiliRegion(area="北美洲", regionNameZh="巴巴多斯", regionName="Barbados", code="barbados", ISO_3166_1_alpha_2="BB"),
    RiliRegion(area="北美洲", regionNameZh="百慕大", regionName="Bermuda", code="bermuda", ISO_3166_1_alpha_2="BM"),
    RiliRegion(area="北美洲", regionNameZh="加拿大", regionName="Canada", code="canada", ISO_3166_1_alpha_2="CA"),
    RiliRegion(area="北美洲", regionNameZh="开曼群岛", regionName="Cayman Islands", code="cayman-islands", ISO_3166_1_alpha_2="KY"),
    RiliRegion(area="北美洲", regionNameZh="古巴", regionName="Cuba", code="cuba", ISO_3166_1_alpha_2="CU"),
    RiliRegion(area="北美洲", regionNameZh="多米尼克", regionName="Dominica", code="dominica", ISO_3166_1_alpha_2="DM"),
    RiliRegion(area="北美洲", regionNameZh="多米尼加", regionName="Dominican Republic", code="dominican-republic", ISO_3166_1_alpha_2="DO"),
    RiliRegion(area="北美洲", regionNameZh="格陵兰岛", regionName="Greenland", code="greenland", ISO_3166_1_alpha_2="GL"),
    RiliRegion(area="北美洲", regionNameZh="格林纳达", regionName="Grenada", code="grenada", ISO_3166_1_alpha_2="GD"),
    RiliRegion(area="北美洲", regionNameZh="海地", regionName="Haiti", code="haiti", ISO_3166_1_alpha_2="HT"),
    RiliRegion(area="北美洲", regionNameZh="牙买加", regionName="Jamaica", code="jamaica", ISO_3166_1_alpha_2="JM"),
    RiliRegion(area="北美洲", regionNameZh="墨西哥", regionName="Mexico", code="mexico", ISO_3166_1_alpha_2="MX"),
    RiliRegion(area="北美洲", regionNameZh="蒙特塞拉特", regionName="Montserrat", code="montserrat", ISO_3166_1_alpha_2="MS"),
    RiliRegion(area="北美洲", regionNameZh="波多黎各", regionName="Puerto Rico", code="puerto-rico", ISO_3166_1_alpha_2="PR"),
    RiliRegion(area="北美洲", regionNameZh="圣巴泰勒米岛", regionName="Saint Barthelemy", code="saint-barthelemy", ISO_3166_1_alpha_2="BL"),
    RiliRegion(area="北美洲", regionNameZh="圣基茨和尼维斯", regionName="Saint Kitts And Nevis", code="saint-kitts-and-nevis", ISO_3166_1_alpha_2="KN"),
    RiliRegion(area="北美洲", regionNameZh="圣卢西亚", regionName="Saint Lucia", code="saint-lucia", ISO_3166_1_alpha_2="LC"),
    RiliRegion(area="北美洲", regionNameZh="圣文森特和格林纳丁斯", regionName="Saint Vincent And The Grenadines", code="saint-vincent-and-the-grenadines", ISO_3166_1_alpha_2="VC"),
    RiliRegion(area="北美洲", regionNameZh="特立尼达和多巴哥", regionName="Trinidad And Tobago", code="trinidad-and-tobago", ISO_3166_1_alpha_2="TT"),
    RiliRegion(area="北美洲", regionNameZh="特克斯和凯科斯群岛", regionName="Turks And Caicos Islands", code="turks-and-caicos-islands", ISO_3166_1_alpha_2="TC"),
    RiliRegion(area="北美洲", regionNameZh="维尔京群岛", regionName="Us Virgin Islands", code="us-virgin-islands", ISO_3166_1_alpha_2="VI"),
    RiliRegion(area="北美洲", regionNameZh="美国", regionName="USA", code="usa", ISO_3166_1_alpha_2="US"),
    
    # 中东
    RiliRegion(area="中东", regionNameZh="巴林", regionName="Bahrain", code="bahrain", ISO_3166_1_alpha_2="BH"),
    RiliRegion(area="中东", regionNameZh="埃及", regionName="Egypt", code="egypt", ISO_3166_1_alpha_2="EG"),
    RiliRegion(area="中东", regionNameZh="伊朗", regionName="Iran", code="iran", ISO_3166_1_alpha_2="IR"),
    RiliRegion(area="中东", regionNameZh="以色列", regionName="Israel", code="israel", ISO_3166_1_alpha_2="IL"),
    RiliRegion(area="中东", regionNameZh="约旦", regionName="Jordan", code="jordan", ISO_3166_1_alpha_2="JO"),
    RiliRegion(area="中东", regionNameZh="科威特", regionName="Kuwait", code="kuwait", ISO_3166_1_alpha_2="KW"),
    RiliRegion(area="中东", regionNameZh="黎巴嫩", regionName="Lebanon", code="lebanon", ISO_3166_1_alpha_2="LB"),
    RiliRegion(area="中东", regionNameZh="阿曼", regionName="Oman", code="oman", ISO_3166_1_alpha_2="OM"),
    RiliRegion(area="中东", regionNameZh="巴勒斯坦", regionName="Palestine", code="palestine", ISO_3166_1_alpha_2="PS"),
    RiliRegion(area="中东", regionNameZh="卡塔尔", regionName="Qatar", code="qatar", ISO_3166_1_alpha_2="QA"),
    RiliRegion(area="中东", regionNameZh="沙特阿拉伯", regionName="Saudi Arabia", code="saudi-arabia", ISO_3166_1_alpha_2="SA"),
    RiliRegion(area="中东", regionNameZh="阿联酋", regionName="United Arab Emirates", code="united-arab-emirates", ISO_3166_1_alpha_2="AE"),
    RiliRegion(area="中东", regionNameZh="也门", regionName="Yemen", code="yemen", ISO_3166_1_alpha_2="YE"),
    
    # 大洋洲
    RiliRegion(area="大洋洲", regionNameZh="东萨摩亚", regionName="American Samoa", code="american-samoa", ISO_3166_1_alpha_2="AS"),
    RiliRegion(area="大洋洲", regionNameZh="澳大利亚", regionName="Australia", code="australia", ISO_3166_1_alpha_2="AU"),
    RiliRegion(area="大洋洲", regionNameZh="斐济", regionName="Fiji", code="fiji", ISO_3166_1_alpha_2="FJ"),
    RiliRegion(area="大洋洲", regionNameZh="法属波利尼西亚", regionName="French Polynesia", code="french-polynesia", ISO_3166_1_alpha_2="PF"),
    RiliRegion(area="大洋洲", regionNameZh="关岛", regionName="Guam", code="guam", ISO_3166_1_alpha_2="GU"),
    RiliRegion(area="大洋洲", regionNameZh="基里巴斯", regionName="Kiribati", code="kiribati", ISO_3166_1_alpha_2="KI"),
    RiliRegion(area="大洋洲", regionNameZh="新西兰", regionName="New Zealand", code="new-zealand", ISO_3166_1_alpha_2="NZ"),
    RiliRegion(area="大洋洲", regionNameZh="巴布亚新几内亚", regionName="Papua New Guinea", code="papua-new-guinea", ISO_3166_1_alpha_2="PG"),
    RiliRegion(area="大洋洲", regionNameZh="萨摩亚", regionName="Samoa", code="samoa", ISO_3166_1_alpha_2="WS"),
    RiliRegion(area="大洋洲", regionNameZh="所罗门群岛", regionName="Solomon Islands", code="solomon-islands", ISO_3166_1_alpha_2="SB"),
    RiliRegion(area="大洋洲", regionNameZh="汤加", regionName="Tonga", code="tonga", ISO_3166_1_alpha_2="TO"),
    RiliRegion(area="大洋洲", regionNameZh="瓦努阿图", regionName="Vanuatu", code="vanuatu", ISO_3166_1_alpha_2="VU"),
    
    # 南美洲
    RiliRegion(area="南美洲", regionNameZh="阿根廷", regionName="Argentina", code="argentina", ISO_3166_1_alpha_2="AR"),
    RiliRegion(area="南美洲", regionNameZh="阿鲁巴", regionName="Aruba", code="aruba", ISO_3166_1_alpha_2="AW"),
    RiliRegion(area="南美洲", regionNameZh="玻利维亚", regionName="Bolivia", code="bolivia", ISO_3166_1_alpha_2="BO"),
    RiliRegion(area="南美洲", regionNameZh="巴西", regionName="Brazil", code="brazil", ISO_3166_1_alpha_2="BR"),
    RiliRegion(area="南美洲", regionNameZh="智利", regionName="Chile", code="chile", ISO_3166_1_alpha_2="CL"),
    RiliRegion(area="南美洲", regionNameZh="哥伦比亚", regionName="Colombia", code="colombia", ISO_3166_1_alpha_2="CO"),
    RiliRegion(area="南美洲", regionNameZh="厄瓜多尔", regionName="Ecuador", code="ecuador", ISO_3166_1_alpha_2="EC"),
    RiliRegion(area="南美洲", regionNameZh="法属圭亚那", regionName="French Guiana", code="french-guiana", ISO_3166_1_alpha_2="GF"),
    RiliRegion(area="南美洲", regionNameZh="圭亚那", regionName="Guyana", code="guyana", ISO_3166_1_alpha_2="GY"),
    RiliRegion(area="南美洲", regionNameZh="巴拉圭", regionName="Paraguay", code="paraguay", ISO_3166_1_alpha_2="PY"),
    RiliRegion(area="南美洲", regionNameZh="秘鲁", regionName="Peru", code="peru", ISO_3166_1_alpha_2="PE"),
    RiliRegion(area="南美洲", regionNameZh="苏里南", regionName="Suriname", code="suriname", ISO_3166_1_alpha_2="SR"),
    RiliRegion(area="南美洲", regionNameZh="乌拉圭", regionName="Uruguay", code="uruguay", ISO_3166_1_alpha_2="UY"),
    RiliRegion(area="南美洲", regionNameZh="委内瑞拉", regionName="Venezuela", code="venezuela", ISO_3166_1_alpha_2="VE"),
    
    # 非洲
    RiliRegion(area="非洲", regionNameZh="阿尔及利亚", regionName="Algeria", code="algeria", ISO_3166_1_alpha_2="DZ"),
    RiliRegion(area="非洲", regionNameZh="安哥拉", regionName="Angola", code="angola", ISO_3166_1_alpha_2="AO"),
    RiliRegion(area="非洲", regionNameZh="贝宁", regionName="Benin", code="benin", ISO_3166_1_alpha_2="BJ"),
    RiliRegion(area="非洲", regionNameZh="博茨瓦纳", regionName="Botswana", code="botswana", ISO_3166_1_alpha_2="BW"),
    RiliRegion(area="非洲", regionNameZh="布基纳法索", regionName="Burkina Faso", code="burkina-faso", ISO_3166_1_alpha_2="BF"),
    # 非洲,布隆迪,Burundi,burundi,BI
    RiliRegion(area="非洲", regionNameZh="布隆迪", regionName="Burundi", code="burundi", ISO_3166_1_alpha_2="BI"),
    RiliRegion(area="非洲", regionNameZh="喀麦隆", regionName="Cameroon", code="cameroon", ISO_3166_1_alpha_2="CM"),
    RiliRegion(area="非洲", regionNameZh="佛得角", regionName="Cape Verde", code="cape-verde", ISO_3166_1_alpha_2="CV"),
    RiliRegion(area="非洲", regionNameZh="中非", regionName="Central African Republic", code="central-african-republic", ISO_3166_1_alpha_2="CF"),
    RiliRegion(area="非洲", regionNameZh="乍得", regionName="Chad", code="chad", ISO_3166_1_alpha_2="TD"),
    RiliRegion(area="非洲", regionNameZh="科摩罗", regionName="Comoros", code="comoros", ISO_3166_1_alpha_2="KM"),
    RiliRegion(area="非洲", regionNameZh="刚果（布）", regionName="Congo", code="congo", ISO_3166_1_alpha_2="CG"),
    RiliRegion(area="非洲", regionNameZh="吉布提", regionName="Djibouti", code="djibouti", ISO_3166_1_alpha_2="DJ"),
    RiliRegion(area="非洲", regionNameZh="刚果（金）", regionName="Dr Congo", code="dr-congo", ISO_3166_1_alpha_2="CD"),
    RiliRegion(area="非洲", regionNameZh="赤道几内亚", regionName="Equatorial Guinea", code="equatorial-guinea", ISO_3166_1_alpha_2="GQ"),
    RiliRegion(area="非洲", regionNameZh="厄立特里亚", regionName="Eritrea", code="eritrea", ISO_3166_1_alpha_2="ER"),
    RiliRegion(area="非洲", regionNameZh="斯威士兰", regionName="Eswatini", code="eswatini", ISO_3166_1_alpha_2="SZ"),
    RiliRegion(area="非洲", regionNameZh="埃塞俄比亚", regionName="Ethiopia", code="ethiopia", ISO_3166_1_alpha_2="ET"),
    RiliRegion(area="非洲", regionNameZh="加蓬", regionName="Gabon", code="gabon", ISO_3166_1_alpha_2="GA"),
    RiliRegion(area="非洲", regionNameZh="冈比亚", regionName="Gambia", code="gambia", ISO_3166_1_alpha_2="GM"),
    RiliRegion(area="非洲", regionNameZh="加纳", regionName="Ghana", code="ghana", ISO_3166_1_alpha_2="GH"),
    RiliRegion(area="非洲", regionNameZh="几内亚比绍", regionName="Guinea Bissau", code="guinea-bissau", ISO_3166_1_alpha_2="GW"),
    RiliRegion(area="非洲", regionNameZh="几内亚", regionName="Guinea", code="guinea", ISO_3166_1_alpha_2="GN"),
    RiliRegion(area="非洲", regionNameZh="科特迪瓦", regionName="Ivory Coast", code="ivory-coast", ISO_3166_1_alpha_2="CI"),
    RiliRegion(area="非洲", regionNameZh="肯尼亚", regionName="Kenya", code="kenya", ISO_3166_1_alpha_2="KE"),
    RiliRegion(area="非洲", regionNameZh="莱索托", regionName="Lesotho", code="lesotho", ISO_3166_1_alpha_2="LS"),
    RiliRegion(area="非洲", regionNameZh="利比里亚", regionName="Liberia", code="liberia", ISO_3166_1_alpha_2="LR"),
    RiliRegion(area="非洲", regionNameZh="利比亚", regionName="Libya", code="libya", ISO_3166_1_alpha_2="LY"),
    RiliRegion(area="非洲", regionNameZh="马达加斯加", regionName="Madagascar", code="madagascar", ISO_3166_1_alpha_2="MG"),
    RiliRegion(area="非洲", regionNameZh="马拉维", regionName="Malawi", code="malawi", ISO_3166_1_alpha_2="MW"),
    RiliRegion(area="非洲", regionNameZh="马里", regionName="Mali", code="mali", ISO_3166_1_alpha_2="ML"),
    RiliRegion(area="非洲", regionNameZh="毛里塔尼亚", regionName="Mauritania", code="mauritania", ISO_3166_1_alpha_2="MR"),
    RiliRegion(area="非洲", regionNameZh="毛里求斯", regionName="Mauritius", code="mauritius", ISO_3166_1_alpha_2="MU"),
    RiliRegion(area="非洲", regionNameZh="摩洛哥", regionName="Morocco", code="morocco", ISO_3166_1_alpha_2="MA"),
    RiliRegion(area="非洲", regionNameZh="莫桑比克", regionName="Mozambique", code="mozambique", ISO_3166_1_alpha_2="MZ"),
    RiliRegion(area="非洲", regionNameZh="纳米比亚", regionName="Namibia", code="namibia", ISO_3166_1_alpha_2="NA"),
    RiliRegion(area="非洲", regionNameZh="尼日尔", regionName="Niger", code="niger", ISO_3166_1_alpha_2="NE"),
    RiliRegion(area="非洲", regionNameZh="尼日利亚", regionName="Nigeria", code="nigeria", ISO_3166_1_alpha_2="NG"),
    RiliRegion(area="非洲", regionNameZh="卢旺达", regionName="Rwanda", code="rwanda", ISO_3166_1_alpha_2="RW"),
    RiliRegion(area="非洲", regionNameZh="圣多美和普林西比", regionName="Sao Tome and Principe", code="sao-tome-and-principe", ISO_3166_1_alpha_2="ST"),
    RiliRegion(area="非洲", regionNameZh="塞内加尔", regionName="Senegal", code="senegal", ISO_3166_1_alpha_2="SN"),
    RiliRegion(area="非洲", regionNameZh="塞舌尔", regionName="Seychelles", code="seychelles", ISO_3166_1_alpha_2="SC"),
    RiliRegion(area="非洲", regionNameZh="塞拉利昂", regionName="Sierra Leone", code="sierra-leone", ISO_3166_1_alpha_2="SL"),
    RiliRegion(area="非洲", regionNameZh="索马里", regionName="Somalia", code="somalia", ISO_3166_1_alpha_2="SO"),
    RiliRegion(area="非洲", regionNameZh="南非", regionName="South Africa", code="south-africa", ISO_3166_1_alpha_2="ZA"),
    RiliRegion(area="非洲", regionNameZh="南苏丹", regionName="South Sudan", code="south-sudan", ISO_3166_1_alpha_2="SS"),
    RiliRegion(area="非洲", regionNameZh="苏丹", regionName="Sudan", code="sudan", ISO_3166_1_alpha_2="SD"),
    RiliRegion(area="非洲", regionNameZh="坦桑尼亚", regionName="Tanzania", code="tanzania", ISO_3166_1_alpha_2="TZ"),
    RiliRegion(area="非洲", regionNameZh="多哥", regionName="Togo", code="togo", ISO_3166_1_alpha_2="TG"),
    RiliRegion(area="非洲", regionNameZh="突尼斯", regionName="Tunisia", code="tunisia", ISO_3166_1_alpha_2="TN"),
    RiliRegion(area="非洲", regionNameZh="乌干达", regionName="Uganda", code="uganda", ISO_3166_1_alpha_2="UG"),
    RiliRegion(area="非洲", regionNameZh="赞比亚", regionName="Zambia", code="zambia", ISO_3166_1_alpha_2="ZM"),
    RiliRegion(area="非洲", regionNameZh="津巴布韦", regionName="Zimbabwe", code="zimbabwe", ISO_3166_1_alpha_2="ZW"),
    RiliRegion(area="中美", regionNameZh="伯利兹", regionName="Belize", code="belize", ISO_3166_1_alpha_2="BZ"),
    RiliRegion(area="中美", regionNameZh="哥斯达黎加", regionName="Costa Rica", code="costa-rica", ISO_3166_1_alpha_2="CR"),
    RiliRegion(area="中美", regionNameZh="萨尔瓦多", regionName="El Salvador", code="el-salvador", ISO_3166_1_alpha_2="SV"),
    RiliRegion(area="中美", regionNameZh="危地马拉", regionName="Guatemala", code="guatemala", ISO_3166_1_alpha_2="GT"),
    RiliRegion(area="中美", regionNameZh="洪都拉斯", regionName="Honduras", code="honduras", ISO_3166_1_alpha_2="HN"),
    RiliRegion(area="中美", regionNameZh="尼加拉瓜", regionName="Nicaragua", code="nicaragua", ISO_3166_1_alpha_2="NI"),
    RiliRegion(area="中美", regionNameZh="巴拿马", regionName="Panama", code="panama", ISO_3166_1_alpha_2="PA"),
    RiliRegion(area="中美", regionNameZh="圣马丁", regionName="Saint Martin", code="saint-martin", ISO_3166_1_alpha_2="MF"),
]

_RILI_REGION_CODE_MAP = {
    Region.CN: "china",
    Region.HK: "hong-kong",
    Region.US: "usa",
    Region.UK: "united-kingdom",
    Region.EU: "eu",
    Region.SG: "singapore",
    Region.JP: "japan",
    Region.GH: "ghana",
    Region.DJ: "djibouti",
    Region.UEMOA: "uemoa",
    Region.SL: "sierra-leone",
}

def get_holidays(region: Region, year: int = 0) -> List[Holiday]:
    """取某地区某年的节假日, 返回 `Holiday` 列表(按 `begin` 升序)。

    要的是"哪几天不开", 用 `Holiday.dates()` 把每条摊平成逐日日期, 或 `dates_of()`
    一次拿整个地区的日期清单。

    `year` 不给就取当年(按该地区时区算)。地区不在 `_RILI_REGION_CODE_MAP` 里的一概
    返回空列表: 上游拿 `eu` / `uemoa` 这类答不出的地区给的是 HTTP 200 + 业务码 1003,
    不是传输层错误 —— 统统算"没有数据", 不抛。
    """
    region_code = _RILI_REGION_CODE_MAP.get(region)
    if not region_code:
        return []
    if year <= 0:
        year = Timestamp.now().yyyymmdd(region.timezone) // 10000
    params = {
        "regionCode": region_code,
        "year": year
    }
    headers = {
        "Accept": "application/json"
    }
    response = io.http_get(HOLIDAY_API_URL, params=params, headers=headers)
    if response.status_code != 200:
        raise RuntimeError(f"获取 {region.name} 节假日失败: HTTP {response.status_code}")
    raw = json.loads(response.body)
    if not isinstance(raw, dict) or raw.get("code") != 0:
        return []
    records = (raw.get("data") or {}).get("holidayList") or []
    return sorted(
        (
            Holiday(
                holiday_id=record.get("holidayId") or 0,
                name=record.get("holidayName") or "",
                name_en=record.get("holidayNameEn") or "",
                holiday_type=record.get("holidayType"),
                type_name=record.get("typeName") or "",
                type_color=record.get("typeColor") or "",
                begin=record.get("holidayBegin") or "",
                end=record.get("holidayEnd") or record.get("holidayBegin") or "",
                comment=record.get("comment") or "",
            )
            for record in records
            if record.get("holidayBegin")
        ),
        key=lambda holiday: holiday.begin,
    )


def dates_of(region: Region, year: int = 0) -> List[str]:
    """某地区某年放回家的**每一天**: 各节假日区间摊平后排序去重, `YYYY-MM-DD`。"""
    days = set()
    for holiday in get_holidays(region, year):
        days.update(holiday.dates())
    return sorted(days)

if __name__ == "__main__":
    import pprint
    pprint.pprint(dates_of(Region.CN, 2027))
    from datetime import date
    import holidays

    us_holidays = holidays.GH()
    print(date(2025, 1, 1) in us_holidays)      # True
    print(us_holidays.get('2025-09-21'))        # "New Year's Day"
    