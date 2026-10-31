# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""按规则推导的交易日历: 把节假日清单摊成一份 `Calendar`。

与 `MarketCalendar` 相反, 这份日历不预存日期序列, 而是接到询问时按规则现场判定 ——
`Calendar` 契约允许这两种数据源, 区别只在于"日期从哪来"。

## 规则

节假日的**名字与日期取 `holidays` 库**: 它给某年某地区有哪些节假日、落在哪天、叫什么。
该库是纯计算结果, 单看不作准 —— 各地区的日期推算规则(哪年取消/恢复/顺延哪些节日)
一律不 copy, 休市口径由本模块的映射表定, 以 rili.pro / CFETS 校对, **最终以本模块为准**。

rili.pro(`holiday.py`)提供的是**状态**: 它的 `holiday_type` 标明"这天开不开市"。
本模块只沉淀"名字 -> 类型"这一层映射(见 `_HOLIDAY_TYPES`), 运行时不再访问 rili.pro ——
这样就不受 rili.pro 只有 2022 ~ 2026 年数据的限制, 任意年份都能由 holidays 库推出来。

## 主键

**规则表一律以 ISO 3166-1 alpha-2 码为键**, 不用 `mopr.base.Region` —— 后者成员集
固定、`EU` / `UEMOA` 之类没有国别码, 而澳门(`MO`)、台湾(`TW`)压根不在其中。以 ISO
码为键, 这两地也能挂规则表。ISO 码同时就是 holidays 库取清单用的地区码。

`Region` 只在 `TradingCalendar` 入口处经 `_REGION_ISO` 转一次(它还提供时区)。
地区码与 ISO 码不同的: `Region.UK` -> `GB`。

判定一条龙:

```
holidays 库出节假日清单(日期 + 名字)
  -> 名字查 _HOLIDAY_TYPES 得到休市掩码 HolidayMask
     内嵌日期的名字(如 CN 调休休息日)走 _HOLIDAY_NAME_PATTERNS 前缀匹配
  -> 掩码里的位即清零(WORK=上班, FX=汇市, EQUITY=股市)
  -> 补假怎么处理按地区分(见 _RECOMPUTE_OBSERVED)
  -> 最后统一剔每周休息日(只置 WEEKEND)
```

## 口径

1. **逐日按 `CalendarType` 置位**: 非周末高位为 0、已知位全 1, 等节假日来清零;
   周末最高位为 1、其余全 0, 等调休来复位。上班、休市、周末是三条彼此独立的线,
   谁也不由谁推导 —— 只关某个场所的节假日照常上班, 周末也可能上班。汇市基准是
   CFETS(中国外汇交易中心)公布的 USD 休市日, 经 2026 / 2027 两年逐日核对通过。
2. **汇市与股市是两个口径, 别混**。CFETS 记的是汇市休市日, 与纽交所(NYSE)的休市日
   并不一致 —— 股市的交易日不一定是汇市的交易日, 反过来也一样, 两个口径由 `EQUITY`
   与 `FX` 分别承载。举例: 哥伦布日、退伍军人日放假且清 `FX` 不清 `EQUITY`;
   耶稣受难日清 `EQUITY` 不清 `FX`, 照常上班。
3. **掩码按位清零**: `WORK`=不上班, `FX`=汇市休, `EQUITY`=股市休, 全部清零即 `ALL`。
   映射表里"放假且各场所都休"默认取 `ALL`, 只清其中几位的逐条显式写。
   `WORK` 来自地区公共假期表(公共假期之外即上班), `EQUITY` / `FX` 属于交易所的
   业务日历, 是另一条源 —— 本模块只有前者, 故场所位按"公共假期即各场所休市"级联;
   两源不一致的地区会偏多标(见 `holiday/mac.md`)。
4. **每周休息日按地区分**(见 `_REST_DAYS`)。当前全球只有两种双休: **周六日**(缺省)
   与 **周五六**(见 `_FRIDAY_SATURDAY_REGIONS`, 中东 / 北非 / 南亚 / 东非 18 个地区)。
   作息的历史变迁不追 —— 一律按现行规则, 自 1970-01-01 起适用。
5. **没有调休补班**: 调休是复位(把 `WORK` 置回 1), 本模块无此类数据源, "周末反而
   上班"的日子一律判为休息日, `WORK` 不置回。
6. **`WORK` 由规则表自己声明**: 掩码里给了 `WORK` 位才清, 不由场所休市推导。
   其它场所位(0x08 ~ 0x40)尚无数据源, 一律不置位。
7. **补假怎么处理按地区分**(见 `_RECOMPUTE_OBSERVED` / `_OBSERVED_SHIFT`):
   - **口径不一致的(US)**: 跳过上游 `(observed)` 条目, 按正日的星期自己推 ——
     正日落周日顺延周一; 正日落周六股市补前一个周五、汇市不补。上游按美国联邦
     规则补假, 而汇市周六本就不交易、不认这个补假。三个年度口径一致。
   - **口径不一致的(GH)**: 同样跳过上游条目, 但顺延到**下一个工作日** ——
     周六 +2、周日 +1, 与美国的"周六补前一个周五"相反。补出来的那天若已被别的正日
     或已排好的休市日占用, 继续往后推(见 `_next_free`)。
   - **库标 `(estimated)` 的**: 事实已证明落在别天的, 先按 `_ESTIMATED_FIX` 改日期,
     再判星期。
   - **正日被挪到同周另一天的**: 见 `_MOVED_HOLIDAYS`, 只收有汇率事实的日子
     (2026 宪法日 `01-07` 开市、休市日落在 `01-09`)。
   - **某年起不再休市的**: 见 `_HOLIDAY_YEAR_SPAN`, 库照发这个名字, 但区间外不算
     休市(加纳共和国日 `07-01` 只到 2018)。
   - **口径一致的(CN)**: 直接采信上游给的日期, 含 `（补假）` 条目。
   缺省取"采信"。
8. **可信度分级**: 汇市以 CFETS 官方休市日为准 —— 那份缓存由 mopr 每日检查更新,
   可信度持续维持; 没有 CFETS 数据时退回推定(非周末 且 非公共假期即交易日)。
   股市的同级官方源是证监会 / 证券协会, 尚未接入; 其**历史段**改由事实数据直接给
   交易日(见 `fact_trading_days`), 只覆盖 `EQUITY`、只覆盖已经发生过的日子, 区间外
   仍按规则推。目前只有 `CN` 接了, 其它地区的 `EQUITY` 仍停在推定。
9. **取名字的语言按地区钉死**(见 `_HOLIDAY_LANGUAGES`): `_HOLIDAY_TYPES` 的键是各地区
   习惯的节日名(CN / HK / MO / TW 中文、JP 日文、DJ 法文、SG 本地英文), 而 `holidays`
   0.106 起默认语言是 `en_US` —— 不显式指定就一整年一条名字都对不上, 节假日全部漏算
   (吉布提 2026 曾因此从 7 天闭市退化成 1 天)。

## 历史与未来

日历是两段拼起来的, 接缝在"现在":

- **历史**: 汇市由 CFETS 的即期汇率序列抽取, 股市由 `cn` 序列抽取 —— 有数据的那天
  就是交易日, 不再由规则复述。股市这一条已接(`fact_trading_days`), 汇市那条尚未接。
- **未来**: CFETS 的节假日补齐到次年末, 配"非周末 且 非节假日 = 上班日"; 上面的口径与
  映射表让这个窗口之外的年份也推得出来。
- **规则失效**: 逐年批示、不成规则的地方(如 `MO`) 不猜, 直接用
  "历史交易日 + (未来上班日 − CFETS 节假日)" 拼出。

> 当前: 规则推导已落地; 股市历史腿已接(`CN`), 汇市历史腿(即期汇率序列)尚未接;
> 还没有注册进 `registry` 的实例; 规则失效地区的两腿拼接同样没有入口。

## 边界

- 覆盖范围按自然年整年切, `years` 给 2026 即 2026-01-01 ~ 2026-12-31; 范围外的
  日期不在册, `mask_of` 返回 `None`。不早于 1970-01-01。
- `holidays` 库没有对应 ISO 3166-1 alpha-2 码的地区(如 EU、UEMOA)拿不到清单,
  闭市集合为空,
  产出的日历只剔休息日 —— 不抛, 记 warning。
- 清单里出现映射表没覆盖的节假日名时记 warning, 由人工复核后补进 `_HOLIDAY_TYPES`。
- 日期按该地区时区(`Region.timezone`)的当地零点转为 UTC 时间戳。
- 映射表的来源与核对: rili.pro usa 2022 ~ 2026 逐年实测, 并以 CFETS 的
  USD 官方休市日(`~/.mopr/meta/calendar/`)对 2026、2027 两年做过核对。
- 加纳(`GH`)的规则只对 2002 起负责: `holidays` 库 1994 ~ 2001 对该地区返回 0 条,
  那几年的一次性休市(选举日等)无处登记, 不作归因 —— 规则对事实的核对窗口由
  `~/.mopr/data/forex/bog/ghs` 的覆盖范围决定。
"""

import csv
import logging
import os
from datetime import date, datetime, time, timedelta
from enum import IntFlag
from typing import Dict, FrozenSet, Iterable, List, Tuple
from zoneinfo import ZoneInfo

import holidays as holidays_lib
from mopr import config as mopr_config
from mopr.base import Region

from .calendar import Calendar, CalendarType, UtcTimestamp

logger = logging.getLogger(__name__)

# 算闭市的节假日类型, 依据 holiday.py 头部文档第二节的实测结论
CLOSED_HOLIDAY_TYPES = frozenset({1, 2, 6, 7, 8, 9})


class HolidayMask(IntFlag):
    """一个节假日要让**哪些位清零**(与 `CalendarType` 同名同位)。

    上班与休市是两条独立的线: 只关某个场所的节假日照常上班(如美股 `Good Friday`),
    故 `WORK` 位单独给, 不由场所位推导。按位或即可表达"多个位一起清"。
    `ALL` 是上班与已知场所的全集, 用作映射表里"放假且各场所都休"的默认值;
    只清其中几位的, 在 `_HOLIDAY_TYPES` 里逐条显式写出来。

    **位名与位值都与 `CalendarType` 对齐**, 故逐日构建时直接取反即可:

    ```text
    day &= ~holiday_mask
    ```
    """

    NONE = 0x00                 # 不是节假日, 或该节假日照常上班、各场所照常开市
    WORK = 0x01                 # 不上班
    EQUITY = 0x02               # 证券市场休市
    FX = 0x04                   # 外汇市场休市
    ALL = WORK | FX | EQUITY    # 上班与已知场所全集, 映射表默认值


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
_ONE_DAY = timedelta(days=1)

# 每周休息日, 按 ISO 码分地区。当前全球只有两种双休: 周六日(缺省)与周五六。
# 作息的历史变迁不追, 一律按现行规则, 自 1970-01-01 起适用。
_DEFAULT_REST_DAYS: Tuple[int, ...] = (_SATURDAY, _SUNDAY)

# 周五 + 周六双休的地区(中东 / 北非 / 南亚 / 东非), 与周六日并列的另一套主流作息。
# 只休周五的伊朗、周五 + 周日的文莱不在此列, 遇到时单独登记。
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


def mask_from_holiday_type(holiday_type: int | None) -> HolidayMask:
    """把 rili.pro 的 `holiday_type` 折算成休市掩码。

    折算口径依据 holiday.py 头部文档第二节: 类型落在 `CLOSED_HOLIDAY_TYPES` 内、
    或上游没标类型(`None` 兜底)的算休市, 其余(非公众假期/政府假日/区域假期)不休。

    这一步只认得出"是不是休市节假日", 分不清是哪个场所, 故默认置满 `ALL`。
    场所差异在 `_HOLIDAY_TYPES` 里逐条改。
    """
    if holiday_type is None or holiday_type in CLOSED_HOLIDAY_TYPES:
        return HolidayMask.ALL
    return HolidayMask.NONE


def iso_of(region: Region) -> str | None:
    """`Region` -> ISO 3166-1 alpha-2; 没有国别码的(EU / UEMOA 等)返回 `None`。"""
    return _REGION_ISO.get(region)


def rest_days_of(iso_code: str | None) -> Tuple[int, ...]:
    """某地区每周的休息日, 取值同 `date.weekday()`(0=周一 …… 6=周日)。

    没有专属规则的地区(以及没有 ISO 码的地区)用缺省值 —— 周六日双休。
    """
    if iso_code is None:
        return _DEFAULT_REST_DAYS
    return _REST_DAYS.get(iso_code, _DEFAULT_REST_DAYS)


def holiday_mask_of(iso_code: str, name: str) -> Tuple[HolidayMask, bool]:
    """查某地区某个节假日名的休市掩码。

    `iso_code` 是 ISO 3166-1 alpha-2 码(见 `_REGION_ISO`)。

    `name` 可以是单个节日名, 也可以是被 "; " 拼起来的多个节日名(两个节日落在同一天),
    后者取各节日掩码的并集。补假后缀(` (observed)` / `（补假）` / `的補假`)先剥掉
    再查基础名。

    名字内嵌日期的(如 CN 的 `休息日（由 2026-01-04 调休）`)走 `_HOLIDAY_NAME_PATTERNS`
    前缀匹配, 不进静态表 —— 每条名字都不同, 装不下。

    返回 `(掩码, 是否全部命中)`; 有未命中的第二个值为 `False`, 由调用方决定是否记
    warning —— 那是需要人工复核后补进规则表的部分。
    """
    table = _HOLIDAY_TYPES.get(iso_code)
    patterns = _HOLIDAY_NAME_PATTERNS.get(iso_code, ())
    mask = HolidayMask.NONE
    complete = True
    for part in name.split(_NAME_SEPARATOR):
        key = part.strip()
        found = None
        for prefix, prefix_mask in patterns:
            if key.startswith(prefix):
                found = prefix_mask
                break
        if found is None and table is not None:
            found = table.get(key)
            if found is None:
                # 精确未中才剥后缀: "中秋節翌日" 是节日名, 不能当成"中秋節"的补假
                for suffix in _FALLBACK_SUFFIXES:
                    if key.endswith(suffix):
                        found = table.get(key[: -len(suffix)])
                        if found is not None:
                            break
        if found is None:
            complete = False
            continue
        mask |= found
    return mask, complete


def is_observed(name: str) -> bool:
    """这个名字是不是上游给的补假条目(而非正日)。"""
    return any(suffix in name for suffix in _OBSERVED_SUFFIXES)


def fact_trading_days(iso_code: str, until: date | None = None,
                      ) -> Tuple[date, date, FrozenSet[date]] | None:
    """某地区**事实数据**给出的交易日: `(首日, 末日, 交易日集合)`。

    序列落在 mopr 的缓存目录(`mopr.config.META_PATH/calendar/<名>`), `date,source`
    两列: **有这一行的那天就是交易日**, 不必再推。文件里同时带着未来预排日期, 故只取
    `until`(缺省当天)及以前的那一段 —— 未来段不作数。

    返回的区间是**序列覆盖到、且已经发生过**的跨度: 区间内不在集合里的日期即"不开市"。
    区间外(序列没覆盖, 或还没发生)没有事实可依, 由调用方退回规则。

    没有对应序列的(该地区没有事实数据)、文件都读不到、或区间为空时返回 `None`。
    """
    names = _FACT_SEQUENCES.get(iso_code)
    if not names:
        return None
    cutoff = until if until is not None else date.today()
    directory = os.path.join(mopr_config.META_PATH, "calendar")
    for name in names:
        path = os.path.join(directory, name)
        try:
            with open(path, "r", encoding="utf-8-sig", newline="") as stream:
                rows = list(csv.reader(stream))
        except OSError as exc:
            logger.warning("事实数据 %s 读不到, 该地区退回规则推导: %s", path, exc)
            continue
        # 首行是表头(`date` / `date,source`), 各提供者写法不一, 一律按"解析不出日期即跳过"
        days = set()
        for row in rows:
            if not row or not row[0]:
                continue
            try:
                days.add(date.fromisoformat(row[0].strip()))
            except ValueError:
                continue
        if not days:
            logger.warning("事实数据 %s 没有可用的日期, 该地区退回规则推导", path)
            continue
        first, last = min(days), max(days)
        span_end = min(cutoff, last)
        if span_end < first:
            logger.warning("事实数据 %s 只有 %s 之后的日期, 该地区退回规则推导", path, cutoff)
            continue
        return first, span_end, frozenset(day for day in days if day <= span_end)
    return None


def _next_free(day: date, taken: Dict[str, HolidayMask], rest_days: Tuple[int, ...],
               holiday_days: set[str]) -> date:
    """补假日期落在休息日、别的正日、或已排好的休市日上时, 再往后推。

    撞车会真实发生: 加纳 2010 年圣诞(六)与节礼日(日)同时落周末, 两天补假都指向
    `12-27`, 第二天必须再推一天才落到 `12-28`; 2011 年圣诞(日)的补假指向 `12-26`,
    而那天本就是节礼日, 补假得落到 `12-27`。
    """
    while (day.weekday() in rest_days or day.isoformat() in taken
           or day.isoformat() in holiday_days):
        day += _ONE_DAY
    return day


def _closed_masks_of(iso_code: str, year: int = 0) -> Dict[str, HolidayMask]:
    """某地区某年每个节假日该清零的位(`YYYY-MM-DD` -> 掩码, 升序)。

    一天可能只关一边(同一天多个节日名时掩码取并集, 如美股耶稣受难日只清 `EQUITY`),
    故掩码按日合并到一份表里, 再按场所筛 —— `closed_dates_of()` 拿它筛,
    `TradingCalendar` 拿它一趟把两个场所的闭市日都装走。
    """
    categories = _HOLIDAY_CATEGORIES.get(iso_code, _DEFAULT_CATEGORIES)
    subdiv = _HOLIDAY_SUBDIVISIONS.get(iso_code)
    language = _HOLIDAY_LANGUAGES.get(iso_code)
    try:
        entries = holidays_lib.country_holidays(iso_code, subdiv=subdiv, years=year,
                                                categories=categories, language=language)
    except (NotImplementedError, ValueError) as exc:
        logger.warning("ISO 码 %s 在 holidays 库中取不到节假日清单: %s", iso_code, exc)
        return {}
    recompute = _RECOMPUTE_OBSERVED.get(iso_code, False)
    rest_days = rest_days_of(iso_code)
    moved = _MOVED_HOLIDAYS.get(iso_code, frozenset())
    shift_of = _OBSERVED_SHIFT.get(iso_code, {})
    fixes = _ESTIMATED_FIX.get(iso_code, {})
    # 名字 -> 正日; 需重算的地区跳过上游补假条目, 重合的节日名拆开各算各的
    actual: Dict[str, List[date]] = {}
    for day, name in entries.items():
        if recompute and is_observed(name):
            continue
        for part in name.split(_NAME_SEPARATOR):
            actual.setdefault(part.strip(), []).append(day)
    # 名字 -> 掩码先查一遍: 后面既要用它, 也要用"正日集合"给补假避让
    name_masks: Dict[str, HolidayMask] = {}
    for name in actual:
        mask, complete = holiday_mask_of(iso_code, name)
        if not complete:
            logger.warning("ISO 码 %s %d 年节假日名 %r 未在映射表中, 需人工复核后补规则",
                             iso_code, year, name)
        name_masks[name] = mask
    holiday_days = {day.isoformat() for name, days in actual.items()
                    if name_masks[name] and name not in _MAKEUP_ENTRY_NAMES
                    for day in days}
    masks: Dict[str, HolidayMask] = {}
    for name, dates in actual.items():
        mask = name_masks[name]
        if mask == HolidayMask.NONE:
            continue
        span = _HOLIDAY_YEAR_SPAN.get(iso_code, {}).get(name)
        if span is not None:
            dates = [day for day in dates if span[0] <= day.year <= span[1]]
            if not dates:
                continue
        for day in dates:
            fix = fixes.get(day.isoformat())
            if fix is not None:
                # 库标 `(estimated)` 且事实已证明差一天: 先挪到事实那天, 再判星期
                day = date.fromisoformat(fix)
            if day.isoformat() in moved:
                # 正日开市: 休市日由挪过去的那一天给, 本日什么都不清
                continue
            weekday = day.weekday()
            shift = shift_of.get(weekday)
            if weekday not in rest_days:
                target, part = day, mask
            elif not recompute:
                # 采信上游: 补假日期上游已给好, 休息日的直接剔掉
                continue
            elif shift is not None:
                # 本地区的顺延口径(如加纳: 周六 +2、周日 +1), 先于下面的硬编码
                target = _next_free(day + timedelta(days=shift), masks, rest_days, holiday_days)
                part = mask
            elif weekday == _SUNDAY:
                # 正日落周日: 两边都顺延到周一; 撞上正日或已有休市日再往后推
                target = _next_free(day + _ONE_DAY, masks, rest_days, holiday_days)
                part = mask
            elif weekday == _SATURDAY:
                # 正日落周六: 股市补前一个周五, 汇市不休
                target, part = day - _ONE_DAY, mask & (HolidayMask.WORK | HolidayMask.EQUITY)
            else:
                # 正日落其它休息日(如 DJ 的周五): 不补
                continue
            key = target.isoformat()
            masks[key] = masks.get(key, HolidayMask.NONE) | part
    return dict(sorted(masks.items()))


def closed_dates_of(iso_code: str, year: int = 0,
                    market: HolidayMask = HolidayMask.FX) -> List[str]:
    """某地区某年**某场所休市的每一天**(升序, `YYYY-MM-DD`)。

    `iso_code` 是 ISO 3166-1 alpha-2 码, 同时就是 holidays 库取清单用的地区码 —— 因此
    `Region` 不收录的地区(MO / TW)直接传 ISO 码也能算, 不必经由 `Region`。
    注意这类地区没有 `Region` 就没有时区, 拿不到完整的 `TradingCalendar`。

    清单取自 holidays 库, 是否休市取自 `_HOLIDAY_TYPES` 里的掩码: 掩码置了该场所
    的位才算休市。

    补假怎么处理**按地区分**(见 `_RECOMPUTE_OBSERVED`): 口径不一致的(US / GH)跳过
    上游条目、按正日的星期自己推; 一致的(CN)直接采信上游给的日期。落在每周休息日的
    正日本身不算休市日 —— 休息日统一剔掉。
    """
    return sorted(day for day, mask in _closed_masks_of(iso_code, year).items()
                  if mask & market)


class TradingCalendar(Calendar):
    """一份按规则推导的交易日历: 类型位初始化置满, 再剔每周休息日与闭市节假日。

    构造时按 `years` 逐整年装载闭市日(汇市与股市各记各的掩码), 之后
    `mask_of`/`select` 都在这段范围内判定, 范围外不在册, 一律 `None`。

    有事实数据(交易日序列)的地区, 其历史段的 `EQUITY` 以序列为准, 不再由规则复述
    (见 `fact_trading_days`); 未来段仍按规则推。

    调入的 `years` 跟随 CFETS 的窗口取 **Y-1 / Y / Y+1** 三年 —— 只装当年的话,
    翻年后的第一天就落进"不在册"。
    """

    __slots__ = ("_closed", "_fact", "_first", "_last", "_missing", "_region", "_rest", "_tz")

    def __init__(self, region: Region, years: Iterable[int]):
        self._region = region
        self._tz = ZoneInfo(region.timezone)
        self._closed: Dict[str, HolidayMask] = {}
        self._missing: List[int] = []
        span = sorted({int(year) for year in years})
        iso_code = iso_of(region)
        self._rest = rest_days_of(iso_code)
        self._fact = (fact_trading_days(iso_code, datetime.now(self._tz).date())
                      if iso_code else None)
        if iso_code is None:
            logger.warning("地区 %s 没有 ISO 3166-1 alpha-2 码, 拿不到节假日清单", region.name)
        for year in span:
            masks = _closed_masks_of(iso_code, year) if iso_code else {}
            if not masks:
                self._missing.append(year)
                logger.warning(
                    "地区 %s %d 年没有节假日数据, 该年只按每周休息日剔除, 交易日偏多",
                    region.name, year,
                )
                continue
            for day, mask in masks.items():
                self._closed[day] = self._closed.get(day, HolidayMask.NONE) | mask
        self._first: date | None = date(span[0], 1, 1) if span else None
        self._last: date | None = date(span[-1], 12, 31) if span else None

    @property
    def region(self) -> Region:
        """这份日历属于哪个地区。"""
        return self._region

    @property
    def closed_dates(self) -> Tuple[str, ...]:
        """已装载的节假日(升序, `YYYY-MM-DD`): 放假或任一场所休市的日子。"""
        return tuple(sorted(self._closed))

    @property
    def missing_years(self) -> Tuple[int, ...]:
        """没有节假日数据的年份; 这些年的日历只剔了每周休息日, 不完整。"""
        return tuple(self._missing)

    def mask_of(self, utc_ts: UtcTimestamp) -> CalendarType | None:
        day = self._local_date(utc_ts)
        return self._mask_of_day(day) if day is not None else None

    def select(self, roles: CalendarType = CalendarType.NONE) -> Tuple[UtcTimestamp, ...]:
        first, last = self._first, self._last
        if first is None or last is None:
            return ()
        bits = int(roles)
        result: List[UtcTimestamp] = []
        day = first
        while day <= last:
            if (int(self._mask_of_day(day)) & bits) == bits:
                result.append(self._utc_ts(day))
            day += _ONE_DAY
        return tuple(result)

    def _mask_of_day(self, day: date) -> CalendarType:
        """某一天成立的类型: 每周休息日只置 `WEEKEND`, 其余按节假日掩码逐位清零。

        掩码与 `CalendarType` 同名同位, 故直接取反即可清位; 清哪几位由规则表逐条
        声明 —— 上班与休市互不推导, 只关某个场所的节假日照常上班。最后一步的
        `EQUITY` 由事实数据定(见 `_apply_fact`)。
        """
        if day.weekday() in self._rest:
            return CalendarType.WEEKEND
        mask = CalendarType.WORK | CalendarType.EQUITY | CalendarType.FX
        closed = self._closed.get(day.isoformat(), HolidayMask.NONE)
        if closed != HolidayMask.NONE:
            mask &= ~CalendarType(closed)
        return self._apply_fact(day, mask)

    def _apply_fact(self, day: date, mask: CalendarType) -> CalendarType:
        """用事实数据定 `EQUITY`: 序列里有这一天就是开市, 没有就是休市。

        只覆盖 `EQUITY` —— 序列说的是证券交易所开不开, 不管上班与汇市; 也只覆盖
        事实数据覆盖到的那一段, 段外原样返回按规则推出来的位。
        """
        fact = self._fact
        if fact is None:
            return mask
        first, last, days = fact
        if not first <= day <= last:
            return mask
        if day in days:
            return mask | CalendarType.EQUITY
        return mask & ~CalendarType.EQUITY

    def _local_date(self, utc_ts: UtcTimestamp) -> date | None:
        first, last = self._first, self._last
        if first is None or last is None:
            return None
        day = datetime.fromtimestamp(utc_ts, self._tz).date()
        return day if first <= day <= last else None

    def _utc_ts(self, day: date) -> UtcTimestamp:
        return datetime.combine(day, time.min, tzinfo=self._tz).timestamp()
