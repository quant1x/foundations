# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""节假日与作息规则表: 只有数据, 没有逻辑。

这张表沉淀的是"某个节假日名 -> 它要让哪些位清零", 以及取名单时需要的前置参数
(分类 / subdivision / 语言)、各地补假口径与每周休息日。判定与推导在
`trading_calendar`, 两者合起来才是完整的交易日历规则。

**表一律以 ISO 3166-1 alpha-2 码为键**, 不用 `mopr.base.Region` —— 后者成员集固定、
`EU` / `UEMOA` 之类没有国别码, 而澳门(`MO`)、台湾(`TW`)压根不在其中。以 ISO 码为键,
这两地也能挂规则表; ISO 码同时就是 holidays 库取清单用的地区码。

新增地区的流程见 `holiday/README.md` 第六节。
"""

from typing import Dict, FrozenSet, Tuple

from mopr.base import Region

from .calendar import HolidayMask

# 算闭市的节假日类型, 依据 holiday.py 头部文档第二节的实测结论
CLOSED_HOLIDAY_TYPES = frozenset({1, 2, 6, 7, 8, 9})

# 上游补假条目的后缀, 各上游叫法都不同:
#   US 半角带前导空格 ` (observed)`; CN 全角简体 `（补假）`; HK 全角繁体 `（補假）`;
#   澳门 `的補假`(无括号, 带"的"字)
# 这个集合驱动 is_observed(), 决定"要不要跳过上游条目自己重算"
_OBSERVED_SUFFIXES = (" (observed)", "（补假）", "（補假）", "的補假")

# 查表兜底时额外剥离的后缀。HK optional 分类用"翌日"表示补假(佛誕翌日),
# 但"中秋節翌日"本身就是节日名 —— 故只在精确匹配未中时才剥, 且基础名须在表里。
# SG 的伊斯兰历/佛历节日在官方还没公布年份里是推算值, 名字带 ` (estimated)`;
# DJ 的名字是法语, 伊斯兰历节日历年一律带 ` (estimé)`。
_FALLBACK_SUFFIXES = _OBSERVED_SUFFIXES + ("翌日", " (observed, estimated)", " (estimated)",
                                          " (estimé)")

# 两个节日重合时 holidays 库会用 "; " 拼成一个名字
_NAME_SEPARATOR = ";"

# date.weekday() 下 0=周一 …… 4=周五, 5=周六, 6=周日
_FRIDAY = 4
_SATURDAY = 5
_SUNDAY = 6

# 每周休息日, 按 ISO 码分地区。主流是周六日(缺省)与周五六, 另有文莱(周五 + 周日)、
# 伊朗(仅周五)两种少数形态 —— 休息日是**任意组合**, 不限于双休。
#
# **空集 `()` 表示"不设每周休息日"**: 作息没有可靠依据时(规则逐年批示、成不了规则,
# 或根本查不到), 不猜 —— 一周七天都不按周末剔除, 交给事实数据说话。
# 澳门是典型: 假期待遇逐年以行政长官批示公布, 周末与假期都推不动(见 `holiday/mac.md`)。
#
# 作息的历史变迁不追, 一律按现行规则, 自 1970-01-01 起适用。
_DEFAULT_REST_DAYS: Tuple[int, ...] = (_SATURDAY, _SUNDAY)

# 周五 + 周六双休的地区(中东 / 北非 / 南亚 / 东非), 与周六日并列的另一套主流作息。
_FRIDAY_SATURDAY_REGIONS: FrozenSet[str] = frozenset({
    "AF",   # 阿富汗
    "BD",   # 孟加拉国
    "BH",   # 巴林
    "DJ",   # 吉布提
    "DZ",   # 阿尔及利亚
    "EG",   # 埃及
    "IL",   # 以色列
    "IQ",   # 伊拉克
    "JO",   # 约旦
    "KW",   # 科威特
    "MR",   # 毛里塔尼亚
    "MV",   # 马尔代夫
    "OM",   # 阿曼
    "QA",   # 卡塔尔
    "SA",   # 沙特阿拉伯
    "SD",   # 苏丹
    "SY",   # 叙利亚
    "YE",   # 也门
})

_REST_DAYS: Dict[str, Tuple[int, ...]] = {
    # holidays 库给 HK 的 weekend 是 {6}, 那是它内部推补假用的, 不是本日历的休息日
    "HK": (_SATURDAY, _SUNDAY),
    # 文莱: 周五 + 周日双休, 周六照常上班 —— **不连续**的周末
    "BN": (_FRIDAY, _SUNDAY),
    # 伊朗: 只有周五
    "IR": (_FRIDAY,),
    # 澳门: 作息没有可靠依据, 不猜 —— 不设每周休息日(见上方注释)
    "MO": (),
    **{iso: (_FRIDAY, _SATURDAY) for iso in _FRIDAY_SATURDAY_REGIONS},
}

# Region -> ISO 3166-1 alpha-2
#
# 规则表一律**以 ISO 码为键**, Region 只在入口处转一次。这样 `mopr.base.Region`
# 不收录的地区(澳门 MO / 台湾 TW)也能挂规则表 —— 反过来若以 Region 为键, 它们
# 就永远无处挂载。ISO 码同时就是 holidays 库取清单用的地区码。
#
# 地区码与 ISO 码不同的在此对齐; 不在表里的(EU / UEMOA / GLB / UNKNOWN)没有
# ISO 国别码, 拿不到节假日清单。
_REGION_ISO: Dict[Region, str] = {
    Region.CN: "CN",
    Region.HK: "HK",
    Region.US: "US",
    Region.UK: "GB",    # Region 码 UK 不是 ISO 码, ISO 3166-1 alpha-2 是 GB
    Region.SG: "SG",
    Region.JP: "JP",
    Region.GH: "GH",
    Region.DJ: "DJ",
    Region.SL: "SL",
}

_DEFAULT_CATEGORIES = ("public",)

# ISO 码 -> holidays 库取哪些分类。默认只取 public(法定公共假期)。
_HOLIDAY_CATEGORIES: Dict[str, Tuple[str, ...]] = {
    # Good Friday 只收录在 unofficial, 而它是"股市休、汇市不休"的典型
    "US": ("public", "unofficial"),
    # 耶穌受難節等复活节假日 2025 ~ 2027 只在 optional 里, public 要到 2028 才有
    "HK": ("public", "optional"),
    # 澳门 public 只有 10 个名字, 缺佛誕節/端午節/追思節/聖誕節前日等 —— 全在 government
    "MO": ("public", "government", "optional"),
    # 银行停业日(12-31 与 01-02 / 01-03)只收录在 bank, 而 CFETS JPY 逐年都列
    "JP": ("public", "bank"),
}

# ISO 码 -> holidays 库的 subdivision。多数地区不需要, 缺省 None。
_HOLIDAY_SUBDIVISIONS: Dict[str, str] = {
    "GB": "England",
}

# ISO 码 -> 向 holidays 库取名字用的语言。
#
# `_HOLIDAY_TYPES` 的键是**该地区习惯的节日名**(CN/HK/MO/TW 中文、JP 日文、DJ 法文、
# SG 本地英文), 而 holidays 0.106 起默认语言是 en_US —— 不显式指定就拿不到同名条目,
# 整年节假日会被当成"未映射"跳过。故凡映射表语言不是美式英语的地区都必须钉住语言;
# 其余地区(US / GB / GH / 西非)的表就是美式英文, 走库缺省即可。
_HOLIDAY_LANGUAGES: Dict[str, str] = {
    "CN": "zh_CN",
    "HK": "zh_HK",
    "MO": "zh_MO",
    "TW": "zh_TW",
    "JP": "ja",
    "SG": "en_SG",    # 本地叫法: Deepavali / Hari Raya Puasa / Labour Day
    "DJ": "fr",
}

# 正日本身落休息日时补到哪一天: 键是 date.weekday(), 值是偏移天数。
# 不登记的地区按 `_closed_masks_of()` 里的硬编码口径推(周日 +1、周六 -1)。
_OBSERVED_SHIFT: Dict[str, Dict[int, int]] = {
    # 加纳: 周六、周日都顺延到下一个工作日 —— 2026-03-21(六) 的休市日是 03-23(一)
    "GH": {_SATURDAY: 2, _SUNDAY: 1},
}

# 上游补假条目的口径与汇市是否一致。
# 不一致的(US)跳过上游条目, 改按正日的星期自己推算 —— 上游按美国联邦规则补假,
# 周六正日补前一个周五, 而汇市周六本就不交易、不认这个补假。
# 一致的(CN)直接采信上游给的日期。缺省取 False(采信)。
_RECOMPUTE_OBSERVED: Dict[str, bool] = {
    "US": True,
    # 加纳: 上游把开斋节第二日放在周六(2026-03-21), 周一的顺延没人补 —— 事实那天休市
    "GH": True,
}

# 已被汇率历史腿证明"正日开市、休市日挪到同周另一天"的日子: 只收有事实依据的, 逐年增补。
_MOVED_HOLIDAYS: Dict[str, FrozenSet[str]] = {
    # 2026 宪法日: 01-07(三) 有牌价、01-09(五) 无牌价 —— 假挪到了周五
    "GH": frozenset({"2026-01-07"}),
}

# 某个名字只在指定年份区间内算休市: ISO 码 -> 名字 -> (起始年, 截止年), 两端都含。
# 用于"库照发这个名字、但某年起已不再休市"的规则 —— 区间边界以事实为准。
_HOLIDAY_YEAR_SPAN: Dict[str, Dict[str, Tuple[int, int]]] = {
    # 共和国日(07-01): 1996 ~ 2018 休市, 2019 起转为开市(公假挪到同周周五)
    # 非洲联盟日(05-25): 2002 ~ 2018 休市, 2019 起转为开市
    "GH": {
        "Republic Day": (1970, 2018),
        "African Union Day": (2002, 2018),
    },
}

# 上游用固定名字表示"顺延补出来的那一天"(加纳的 `Public Holiday`): 这类条目本身就是补假的
# 结果, 不能当成"已被正日占用"来避让, 否则补假会被自己顶到再后一天。
_MAKEUP_ENTRY_NAMES: FrozenSet[str] = frozenset({"Public Holiday"})

# ` (estimated)` 的日期校正: ISO 码 -> {库给的日期: 事实休市日}, 只收事实已证明落在别天的。
# 未列入的仍按库给, 属于待核(库自己标了"这是推算")。
_ESTIMATED_FIX: Dict[str, Dict[str, str]] = {
    "GH": {
        "2002-12-05": "2002-12-06",   # Eid-ul-Fitr
        "2005-01-21": "2005-01-20",   # Eid-ul-Adha
        "2007-12-20": "2007-12-19",   # Eid-ul-Adha
        "2008-10-01": "2008-09-30",   # Eid-ul-Fitr
        "2011-08-30": "2011-08-31",   # Eid-ul-Fitr
        "2015-07-17": "2015-07-20",   # Eid-ul-Fitr, 跨周末
        "2015-09-23": "2015-09-24",   # Eid-ul-Adha
    },
}

# 名字内嵌日期、静态表装不下的节假日, 按前缀匹配(先于映射表)。
_HOLIDAY_NAME_PATTERNS: Dict[str, Tuple[Tuple[str, HolidayMask], ...]] = {
    # CN 调休休息日: "休息日（由 2026-01-04 调休）", 2022 ~ 2032 有 30 条
    "CN": (("休息日（由", HolidayMask.ALL),),
    # TW 补班换来的放假日: "放假日（2023-01-07 補班）", 2022 ~ 2032 有 9 条
    "TW": (("放假日（", HolidayMask.ALL),),
}

# ISO 码 -> 事实数据(交易日序列)在 mopr 缓存里的文件名, 按顺序取第一个可用的。
#
# 序列是 `date,source` 两列: 有这一行的那天就是交易日, 直接说的是事实, 不必再推
# (见 `fact_trading_days`)。`cn` 是 mopr 的提供者名, `sse` 是同一份内容的旧名。
_FACT_SEQUENCES: Dict[str, Tuple[str, ...]] = {
    "CN": ("cn", "sse"),
}

# ISO 3166-1 alpha-2 -> (holidays 库的节假日名 -> 该节假日要清哪些位)
#
# 键是 ISO 码而非 Region —— Region 不收录的地区(MO / TW)也要能挂规则表。
# 名字以 holidays 库为准; 与 rili.pro 叫法不同的, 在注释里标出原名以便回溯。
# 掩码默认取 HolidayMask.ALL(放假且汇市与股市都休); 只休一边或照常上班的逐条显式写。
# 未命中的名字会记 warning, 由人工复核后补进本表。
_HOLIDAY_TYPES: Dict[str, Dict[str, HolidayMask]] = {
    "CN": {
        # rili 全部 type 1(休市); 名字已与库一致, 仅两处需 alias 回溯
        "元旦": HolidayMask.ALL,        # rili: 元旦节, type 1
        "农历除夕": HolidayMask.ALL,    # 2025 起新增, rili 无记录
        "春节": HolidayMask.ALL,        # rili type 1
        "清明节": HolidayMask.ALL,      # rili type 1
        "劳动节": HolidayMask.ALL,      # rili type 1
        "端午节": HolidayMask.ALL,      # rili type 1
        "中秋节": HolidayMask.ALL,      # rili type 1
        "国庆节": HolidayMask.ALL,      # rili: 中国国庆节, type 1
    },
    "HK": {
        # 全部汇市与股市都休; 两个分类叫法不同(public 用"（補假）", optional 用"翌日"),
        # 查表时先精确匹配, 未中再剥后缀 —— "中秋節翌日" 本身是节日名, 不能剥。
        "一月一日": HolidayMask.ALL,
        "農曆年初一": HolidayMask.ALL,
        "農曆年初二": HolidayMask.ALL,
        "農曆年初三": HolidayMask.ALL,
        "農曆年初四": HolidayMask.ALL,
        "清明節": HolidayMask.ALL,
        "耶穌受難節": HolidayMask.ALL,          # 2025 ~ 2027 仅 optional 收录
        "復活節星期一": HolidayMask.ALL,
        "勞動節": HolidayMask.ALL,
        "佛誕": HolidayMask.ALL,
        "端午節": HolidayMask.ALL,
        "香港特別行政區成立紀念日": HolidayMask.ALL,
        "國慶日": HolidayMask.ALL,
        "中秋節翌日": HolidayMask.ALL,          # 香港的假日是中秋"翌日"而非当日
        "中秋節後第二日": HolidayMask.ALL,
        "重陽節": HolidayMask.ALL,
        "聖誕節": HolidayMask.ALL,
        "聖誕節後第一個周日": HolidayMask.ALL,
        "聖誕節後第二個周日": HolidayMask.ALL,
    },
    # 澳门: Region 未收录, 靠 ISO 码挂载。数据源(CFETS MOP)可信, 但补假口径逐年不同,
    # 名字级规则无法逐日对齐 —— 故本表推定的掩码只作参考(占位), 见 holiday/mac.md §五。
    "MO": {
        # ---- 汇市与股市都休 ----
        "元旦": HolidayMask.ALL,
        "農曆正月初一": HolidayMask.ALL,
        "農曆正月初二": HolidayMask.ALL,
        "農曆正月初三": HolidayMask.ALL,
        "清明節": HolidayMask.ALL,
        "耶穌受難日": HolidayMask.ALL,              # 仅 optional 收录
        "復活節前日": HolidayMask.ALL,               # 圣周六, 恒落周六; 其的補假即复活节星期一
        "勞動節": HolidayMask.ALL,
        "佛誕節": HolidayMask.ALL,
        "端午節": HolidayMask.ALL,
        "中秋節翌日": HolidayMask.ALL,               # 同 HK: 假日是中秋次日
        "中華人民共和國國慶日": HolidayMask.ALL,
        "中華人民共和國國慶日翌日": HolidayMask.ALL,   # 官方 2025 列、2026 不列, 口径待核
        "重陽節": HolidayMask.ALL,
        "追思節": HolidayMask.ALL,                   # 11-02
        "澳門特別行政區成立紀念日": HolidayMask.ALL,   # 12-20
        "聖母無原罪瞻禮": HolidayMask.ALL,           # 12-08
        "聖誕節前日": HolidayMask.ALL,               # 12-24, 官方三年均列
        "聖誕節": HolidayMask.ALL,
        # ---- 放假, 但汇市照常开市 ----
        "冬至": HolidayMask.WORK,                    # 公众假期; CFETS MOP 三年均不列
        # ---- 照常上班 ----
        "農曆除夕（下午）": HolidayMask.NONE,        # 只放下午, 名字自带标记
        "除夕（下午）": HolidayMask.NONE,            # 只放下午
    },
    # 台湾: Region 未收录, rili 无、CFETS 无 TWD —— 掩码全是推定值, 未验证。
    "TW": {
        "中華民國開國紀念日": HolidayMask.ALL,
        "農曆除夕": HolidayMask.ALL,                 # 一年可能出现两天, 天数待确认
        "春節": HolidayMask.ALL,
        "和平紀念日": HolidayMask.ALL,
        "兒童節": HolidayMask.ALL,
        "民族掃墓節": HolidayMask.ALL,
        "勞動節": HolidayMask.ALL,
        "端午節": HolidayMask.ALL,
        "中秋節": HolidayMask.ALL,                   # 台湾是中秋当日, 与 HK/MO(翌日)相反
        "孔子誕辰紀念日": HolidayMask.ALL,
        "國慶日": HolidayMask.ALL,
        "臺灣光復暨金門古寧頭大捷紀念日": HolidayMask.ALL,
        "行憲紀念日": HolidayMask.ALL,
    },
    "US": {
        # ---- 放假, 汇市与股市都休 ----
        "New Year's Day": HolidayMask.ALL,                         # rili type 9
        "Martin Luther King Jr. Day": HolidayMask.ALL,             # rili type 9
        "Washington's Birthday": HolidayMask.ALL,                  # rili: President's Day, type 9
        "Memorial Day": HolidayMask.ALL,                           # rili type 9
        "Juneteenth National Independence Day": HolidayMask.ALL,   # rili: Juneteenth, type 9
        "Independence Day": HolidayMask.ALL,                       # rili type 9
        "Labor Day": HolidayMask.ALL,                              # rili type 9
        "Thanksgiving Day": HolidayMask.ALL,                       # rili: Thanksgiving, type 9
        "Christmas Day": HolidayMask.ALL,                          # rili type 9
        # ---- 放假, 汇市休而股市照常 ----
        "Columbus Day": HolidayMask.WORK | HolidayMask.FX,          # rili type 9, 纽交所不休
        "Veterans Day": HolidayMask.WORK | HolidayMask.FX,          # rili type 9, 纽交所不休
        # ---- 照常上班, 只有股市休 ----
        "Good Friday": HolidayMask.EQUITY,                         # 仅 unofficial 分类收录
        # ---- 两边都照常: 纪念日/节日, 不算休市日 ----
        "Easter Sunday": HolidayMask.NONE,
        "Mother's Day": HolidayMask.NONE,
        "Father's Day": HolidayMask.NONE,
        "Christmas Eve": HolidayMask.NONE,
        "New Year's Eve": HolidayMask.NONE,
        "Groundhog Day": HolidayMask.NONE,
        "Valentine's Day": HolidayMask.NONE,
        "Saint Patrick's Day": HolidayMask.NONE,
        "Halloween": HolidayMask.NONE,
        "Election Day": HolidayMask.NONE,
    },
    "GB": {
        # 全部汇市与股市都休; 需 subdiv="England"(见 _HOLIDAY_SUBDIVISIONS),
        # 否则拿不到 Easter Monday 与 Late Summer Bank Holiday。
        "New Year's Day": HolidayMask.ALL,
        "Good Friday": HolidayMask.ALL,
        "Easter Monday": HolidayMask.ALL,
        "May Day": HolidayMask.ALL,
        "Spring Bank Holiday": HolidayMask.ALL,
        "Late Summer Bank Holiday": HolidayMask.ALL,
        "Christmas Day": HolidayMask.ALL,
        "Boxing Day": HolidayMask.ALL,
        # 一次性假日: 仅特定年份出现
        "Coronation of Charles III": HolidayMask.ALL,           # 2023
        "Platinum Jubilee of Elizabeth II": HolidayMask.ALL,    # 2022
        "State Funeral of Queen Elizabeth II": HolidayMask.ALL,  # 2022
    },
    "SG": {
        # rili 全部 type 1(休市), 共 10 条; 名字与库一致, 注里标出 rili 原名
        "New Year's Day": HolidayMask.ALL,        # rili: 元旦节
        "Chinese New Year": HolidayMask.ALL,      # rili: 中国春节
        "Good Friday": HolidayMask.ALL,           # rili: 耶稣受难日
        "Labour Day": HolidayMask.ALL,            # rili: 劳动节
        "Vesak Day": HolidayMask.ALL,             # rili: Vesak Day
        "Hari Raya Puasa": HolidayMask.ALL,       # rili: 开斋节
        "Hari Raya Haji": HolidayMask.ALL,        # rili: 哈芝节
        "National Day": HolidayMask.ALL,          # rili: 国庆日
        "Deepavali": HolidayMask.ALL,             # rili: 屠妖节
        "Christmas Day": HolidayMask.ALL,         # rili: 圣诞节
        # 大选投票日, rili 无记录, 也无 CFETS 基准(两次都落周末被剔掉)
        "Polling Day": HolidayMask.ALL,
    },
    "JP": {
        # 16 条法定祝日, rili 全部 type 1(休市); 名字是日文, rili 却分行写字/英文/中文
        "元日": HolidayMask.ALL,                 # rili: 元旦节
        "成人の日": HolidayMask.ALL,              # rili: 成人日
        "建国記念の日": HolidayMask.ALL,          # rili: 建国纪念日
        "天皇誕生日": HolidayMask.ALL,            # rili: The Emperor's Birthday
        "春分の日": HolidayMask.ALL,              # rili: Vernal Equinox Day
        "昭和の日": HolidayMask.ALL,              # rili: Showa Day
        "憲法記念日": HolidayMask.ALL,            # rili: Constitution Memorial Day
        "みどりの日": HolidayMask.ALL,            # rili: Greenery Day
        "こどもの日": HolidayMask.ALL,            # rili: 儿童节
        "海の日": HolidayMask.ALL,                # rili: Marine Day
        "山の日": HolidayMask.ALL,                # rili: Mountain Day
        "敬老の日": HolidayMask.ALL,              # rili: Respect for the Aged Day
        "秋分の日": HolidayMask.ALL,              # rili: 秋分日
        "スポーツの日": HolidayMask.ALL,          # rili: Health-Sports Day
        "文化の日": HolidayMask.ALL,              # rili: Culture Day
        "勤労感謝の日": HolidayMask.ALL,          # rili: Labour Thanksgiving Day
        # 祝日落周日的次日补休 / 被两个祝日夹住的工作日; rili 把它们并入正日那条
        "振替休日": HolidayMask.ALL,
        "国民の休日": HolidayMask.ALL,
        # 银行停业日(12-31、01-02、01-03), 只在 bank 分类里; rili 没收, CFETS 逐年都列
        "銀行休業日": HolidayMask.ALL,
    },
    # 加纳: 无 CFETS GHS 可作基准, 掩码按 rili 类型推定 —— 14 条全是 type 2(休市);
    # 与汇率历史腿不符的逐条校正(见下方 Republic Day)。
    "GH": {
        "New Year's Day": HolidayMask.ALL,          # rili: 元旦节
        "Constitution Day": HolidayMask.ALL,        # rili: 宪法日
        "Independence Day": HolidayMask.ALL,        # rili: 独立日
        "Good Friday": HolidayMask.ALL,             # rili: 耶稣受难日
        "Easter Monday": HolidayMask.ALL,           # rili: 复活节次日/复活节星期一
        "Workers' Day": HolidayMask.ALL,            # rili: 劳动节, 2022 ~ 2025
        "Labour Day": HolidayMask.ALL,              # 2026 起换的这个名
        # 05-25, 2019 起转为开市(区间见 `_HOLIDAY_YEAR_SPAN`); rili 记为 type 3 未收
        "African Union Day": HolidayMask.ALL,
        "Founders' Day": HolidayMask.ALL,           # 08-04, 2022 ~ 2024
        "Kwame Nkrumah Memorial Day": HolidayMask.ALL,  # 09-21, 2022 ~ 2024
        "Founder's Day": HolidayMask.ALL,           # 09-21, 2025 起两个节日合并成这一个
        # 共和国日(07-01): 2019 年起不再休市, 区间收在 `_HOLIDAY_YEAR_SPAN` 里
        "Republic Day": HolidayMask.ALL,            # rili: 共和国日
        "Farmers' Day": HolidayMask.ALL,            # rili: Farmer's Day
        "Christmas Day": HolidayMask.ALL,           # rili: 圣诞节
        "Boxing Day": HolidayMask.ALL,              # rili: 节礼日
        "Eid-ul-Fitr": HolidayMask.ALL,             # rili: 开斋节
        "Eid-ul-Adha": HolidayMask.ALL,             # rili: Eidul-Adha
        # 开斋节次日; rili 把它写成第两条"开斋节", 没单独收录这一天的名字
        "Shaqq Day": HolidayMask.ALL,
        # 法定假日落周末时补的那天, 库一律叫这个名字(见 holiday/gha.md 第四节)
        "Public Holiday": HolidayMask.ALL,
    },
    # 吉布提: 无 CFETS DJF 可作基准, 掩码按 rili 类型推定 —— 9 条全是 type None(兜底算休市)。
    "DJ": {
        "Nouvel an": HolidayMask.ALL,                          # rili: 元旦节
        "Fête du travail": HolidayMask.ALL,                    # rili: 劳动节
        "Fête de l'indépendance": HolidayMask.ALL,             # rili: 独立日
        "Fête de l'indépendance deuxième jour": HolidayMask.ALL,  # 独立日次日
        "Noël": HolidayMask.ALL,                               # rili: 圣诞节
        "Al Isra et Al Mirague": HolidayMask.ALL,              # rili: 夜行登霄节
        "Eid al-Fitr": HolidayMask.ALL,                        # rili: 开斋节
        "Eid al-Fitr deuxième jour": HolidayMask.ALL,          # 开斋节次日
        "Arafat": HolidayMask.ALL,                             # rili 无此条
        "Eid al-Adha": HolidayMask.ALL,                        # rili: 宰牲节
        "Eid al-Adha deuxième jour": HolidayMask.ALL,          # 宰牲节次日
        "Nouvel an musulman": HolidayMask.ALL,                 # rili: 伊斯兰新年
        "Anniversaire du prophète Muhammad": HolidayMask.ALL,  # rili: 默哈默德生日
    },
    # 塞拉利昂: 无 CFETS SLE 可作基准, 掩码按 rili 类型推定 —— 12 条全是 type 1(休市)。
    "SL": {
        "New Year's Day": HolidayMask.ALL,              # rili: 元旦节
        "Armed Forces Day": HolidayMask.ALL,            # rili: 建军节
        "International Women's Day": HolidayMask.ALL,   # rili: 国际妇女节
        "Good Friday": HolidayMask.ALL,                 # rili: 耶稣受难日
        "Easter Monday": HolidayMask.ALL,               # rili: 复活节次日/复活节星期一
        "Independence Day": HolidayMask.ALL,            # rili: 独立日
        "International Worker's Day": HolidayMask.ALL,  # rili: 劳动节
        "Christmas Day": HolidayMask.ALL,               # rili: 圣诞节
        "Boxing Day": HolidayMask.ALL,                  # rili: 圣诞节次日/节礼日
        "Eid al-Fitr": HolidayMask.ALL,                 # rili: 开斋节
        "Eid al-Adha": HolidayMask.ALL,                 # rili: 宰牲节
        "Prophet's Birthday": HolidayMask.ALL,          # rili: Maulid-un-Nabi
    },
    # ---- UEMOA 八国(XOF 为其共用货币码, 键仍是 ISO 地区码) ----
    # 八国共用同一套法定框架(元旦 / 复活节星期一 / 劳动节 / 耶稣升天 / 圣灵降临 / 圣母升天 /
    # 万圣节 / 圣诞节 + 伊斯兰历三节), 差异集中在独立日、国庆日与少数国家级纪念日。
    # 无 CFETS XOF 基准, 也无 XOF 汇率历史腿 —— 掩码按 rili 类型推定, 未经官方核对;
    # 逐国差异与缺口见 holiday/uemoa.md。
    #
    # 贝宁: rili 13 条, 万圣节/圣诞节 type 1, 其余 type None(兜底算休市)
    "BJ": {
        "New Year's Day": HolidayMask.ALL,
        "Vodoun Festival": HolidayMask.ALL,             # rili: 传统日(01-10); 库给的日期逐年偏移, 见文档
        "Easter Monday": HolidayMask.ALL,
        "Labor Day": HolidayMask.ALL,                   # rili: 劳动节
        "Ascension Day": HolidayMask.ALL,               # rili: 耶稣升天节
        "Pentecost Monday": HolidayMask.ALL,            # rili: 圣灵降临节
        "National Day": HolidayMask.ALL,                # rili: 独立日(08-01)
        "Assumption Day": HolidayMask.ALL,              # rili: 圣母升天节
        "All Saints' Day": HolidayMask.ALL,             # rili: 万圣节
        "Christmas Day": HolidayMask.ALL,               # rili: 圣诞节
        "Eid al-Fitr": HolidayMask.ALL,                 # rili: 开斋节(Korité)
        "Eid al-Adha": HolidayMask.ALL,                 # rili: 宰牲节(Tabaski)
        "Prophet's Birthday": HolidayMask.ALL,          # rili: 圣纪节
    },
    # 布基纳法索: rili 15 条, 全部 type None(兜底算休市)
    "BF": {
        "New Year's Day": HolidayMask.ALL,
        "Revolution Day": HolidayMask.ALL,              # rili: 革命日(01-03)
        "International Women's Day": HolidayMask.ALL,   # rili: 国际劳动妇女节(03-08)
        "Easter Monday": HolidayMask.ALL,
        "Labor Day": HolidayMask.ALL,
        "Ascension Day": HolidayMask.ALL,
        "Independence Day": HolidayMask.ALL,            # 08-05
        "Assumption Day": HolidayMask.ALL,
        "All Saints' Day": HolidayMask.ALL,
        "Christmas Day": HolidayMask.ALL,
        "Martyrs' Day": HolidayMask.ALL,                # 10-31
        # rili 记作 Proclamation of the Republic(12-11), 库记 Proclamation of Independence Day
        "Proclamation of Independence Day": HolidayMask.ALL,
        "Eid al-Fitr": HolidayMask.ALL,                 # rili: 开斋节(Korité)
        "Eid al-Adha": HolidayMask.ALL,                 # rili: 宰牲节(Tabaski)
        "Prophet's Birthday": HolidayMask.ALL,          # rili: 圣纪节(Mouloud)
    },
    # 科特迪瓦: rili(ivory-coast) 14 条, 全部 type 1(休市)
    "CI": {
        "New Year's Day": HolidayMask.ALL,
        "Easter Monday": HolidayMask.ALL,
        "Labor Day": HolidayMask.ALL,
        "Ascension Day": HolidayMask.ALL,
        "Pentecost Monday": HolidayMask.ALL,
        "Independence Day": HolidayMask.ALL,            # 08-07
        "Assumption Day": HolidayMask.ALL,
        "National Peace Day": HolidayMask.ALL,          # 11-15, rili 有、官方清单待核
        "All Saints' Day": HolidayMask.ALL,
        "Christmas Day": HolidayMask.ALL,
        "Eid al-Fitr": HolidayMask.ALL,                 # rili: 开斋节(Korité)
        "Eid al-Adha": HolidayMask.ALL,                 # rili: 宰牲节(Tabaski)
        # 库把"夜行登霄次日""圣纪次日"等桥接日单列成名字, rili 记作 Revelation of the Qur'an 等
        "Day after Night of Power": HolidayMask.ALL,
        "Day after Prophet's Birthday": HolidayMask.ALL,
        "Day after the Eid al-Fitr": HolidayMask.ALL,
        "Day after the Eid al-Adha": HolidayMask.ALL,
        "Day after the Labor Day": HolidayMask.ALL,
        "Day after the Independence Day": HolidayMask.ALL,
        "Day after the Christmas Day": HolidayMask.ALL,
        "2024 African Cup of Nations Victory": HolidayMask.ALL,   # 一次性: 2024 夺冠次日
    },
    # 几内亚比绍: rili 10 条, 全部 type None(兜底算休市)
    "GW": {
        "New Year's Day": HolidayMask.ALL,
        "National Heroes' Day": HolidayMask.ALL,        # 01-20, rili: 国家英雄日
        "International Women's Day": HolidayMask.ALL,   # rili: 国际妇女节
        "Pidjiguiti Day": HolidayMask.ALL,              # 08-03
        "Worker's Day": HolidayMask.ALL,                # rili: 劳动节
        "Independence Day": HolidayMask.ALL,            # 09-24
        "Easter Sunday": HolidayMask.ALL,               # 复活节当日也在册(与多数地区不同)
        "Christmas Day": HolidayMask.ALL,
        "Eid al-Fitr": HolidayMask.ALL,                 # rili: 开斋节(Korité)
        "Eid al-Adha": HolidayMask.ALL,                 # rili: 宰牲节(Tabaski)
        # rili 记作 Readjustment Movement Day(11-14); 库另给了 01-23, 两边都未证实, 见文档
        "Day of the Beginning of the Armed Struggle": HolidayMask.ALL,
    },
    # 马里: rili 12 条, 全部 type None(兜底算休市)
    "ML": {
        "New Year's Day": HolidayMask.ALL,
        "Armed Forces Day": HolidayMask.ALL,            # 01-20, rili: 建军节
        "Martyrs' Day": HolidayMask.ALL,                # 03-26, rili: 烈士纪念日
        "Easter Monday": HolidayMask.ALL,
        "Labor Day": HolidayMask.ALL,                   # rili: 劳动节
        "Africa Day": HolidayMask.ALL,                  # 05-25, rili: 非洲日
        "National Day of the Republic of Mali": HolidayMask.ALL,   # 09-22, rili: 独立日
        "Christmas Day": HolidayMask.ALL,
        "Eid al-Fitr": HolidayMask.ALL,                 # rili: 开斋节(Korité)
        "Eid al-Adha": HolidayMask.ALL,                 # rili: 宰牲节(Tabaski)
        "Prophet's Birthday": HolidayMask.ALL,          # 08-25, rili: 默哈默德生日
        "Prophet's Baptism": HolidayMask.ALL,           # 09-01, rili 同名在册
    },
    # 尼日尔: rili 12 条(2026), 全部 type None(兜底算休市)
    "NE": {
        "New Year's Day": HolidayMask.ALL,
        "Laylat al-Qadr": HolidayMask.ALL,              # rili: Laylat al-Qadr(03-17)
        "Easter Monday": HolidayMask.ALL,
        "National Concord Day": HolidayMask.ALL,        # 04-24, rili: Concord Day
        "International Labor Day": HolidayMask.ALL,     # rili: 劳动节
        "Islamic New Year": HolidayMask.ALL,            # rili: 穆哈兰姆节
        "National Day": HolidayMask.ALL,                # 08-03, rili: 独立日
        "Anniversary of the Proclamation of Independence": HolidayMask.ALL,   # 12-18, rili: 共和国日
        "Christmas Day": HolidayMask.ALL,
        "Eid al-Fitr": HolidayMask.ALL,                 # rili: 开斋节(Korité)
        "Eid al-Adha": HolidayMask.ALL,                 # rili: 宰牲节(Tabaski, 2026 列两天)
        "Day after Eid al-Adha": HolidayMask.ALL,       # 宰牲节次日
        "Prophet's Birthday": HolidayMask.ALL,          # rili: 圣纪节(Mouloud)
        # 2023 政变后新设; rili 未列, 待官方清单确认
        "Anniversary of the CNSP Coup": HolidayMask.ALL,
    },
    # 塞内加尔: rili 14 条, 全部 type 1(休市)
    "SN": {
        "New Year's Day": HolidayMask.ALL,
        "Independence Day": HolidayMask.ALL,            # 04-04
        "Easter Monday": HolidayMask.ALL,
        "Labor Day": HolidayMask.ALL,
        "Ascension Day": HolidayMask.ALL,
        "Pentecost Monday": HolidayMask.ALL,
        "Assumption Day": HolidayMask.ALL,
        "All Saints' Day": HolidayMask.ALL,
        "Christmas Day": HolidayMask.ALL,
        "Eid al-Fitr": HolidayMask.ALL,                 # rili: 开斋节(Korité)
        "Eid al-Adha": HolidayMask.ALL,                 # rili: 宰牲节(Tabaski)
        "Prophet's Birthday": HolidayMask.ALL,          # rili: 默哈默德生日
        # 阿舒拉节, rili 记作 Tamkarit(06-26), 库给 Ashura 且早一天
        "Ashura": HolidayMask.ALL,
        "Grand Magal of Touba": HolidayMask.ALL,        # 图巴大朝圣, rili 同名在册
        # 上游用这个名字表示"顺延补出来的那一天", 同 GH 的 Public Holiday
        "Public Holiday": HolidayMask.ALL,
    },
    # 多哥: rili 12 条, 全部 type 1(休市)
    "TG": {
        "New Year's Day": HolidayMask.ALL,
        "Independence Day": HolidayMask.ALL,            # 04-27
        "Easter Monday": HolidayMask.ALL,
        "Labor Day": HolidayMask.ALL,
        "Ascension Day": HolidayMask.ALL,
        "Pentecost Monday": HolidayMask.ALL,
        "Assumption Day": HolidayMask.ALL,
        "All Saints' Day": HolidayMask.ALL,
        "Christmas Day": HolidayMask.ALL,
        "Eid al-Fitr": HolidayMask.ALL,                 # rili: 开斋节(Korité)
        "Eid al-Adha": HolidayMask.ALL,                 # rili: 宰牲节(Tabaski)
        "Martyrs' Day": HolidayMask.ALL,                # 06-21, rili: 殉道者纪念日
        # 库收录斋月首日, 但 rili 与多哥官方清单均无此日 —— 按"照常上班"处理
        "First Day of Ramadan": HolidayMask.NONE,
    },
}
