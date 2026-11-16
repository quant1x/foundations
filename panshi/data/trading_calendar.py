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
规则表只沉淀"名字 -> 类型"这一层映射(见 `holiday_rules._HOLIDAY_TYPES`), 运行时不再访问
rili.pro —— 这样就不受 rili.pro 只有 2022 ~ 2026 年数据的限制, 任意年份都能由 holidays
库推出来。

**模块分工**: 规则表(名字 / 分类 / 语言 / 补假口径)在 `holiday_rules`, 每周休息日在
`weekend`, 两个位掩码类型在 `calendar`, 本模块只放判定与推导。

## 主键

**规则表一律以 ISO 3166-1 alpha-2 码为键**(`CN` / `HK` / `MO` / `TW` ……), 不引入任何
地区枚举 —— 主体裁定、一地多规则、一规则跨多地, 枚举都表达不了。ISO 码同时就是
`holidays` 库取清单用的地区码。时区由 `zone.timezone_of(iso_code)` 提供。

判定一条龙:

```
holidays 库出节假日清单(日期 + 名字)
  -> 名字查 holiday_rules._HOLIDAY_TYPES 得到休市掩码 HolidayMask
     内嵌日期的名字(如 CN 调休休息日)走 _HOLIDAY_NAME_PATTERNS 前缀匹配
  -> 掩码里的位即清零(WORK=上班, FX=汇市, EQUITY=股市)
  -> 补假怎么处理按地区分(见 holiday_rules._RECOMPUTE_OBSERVED)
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
4. **每周休息日按地区分**(见 `holiday_rules._REST_DAYS`)。主流是 **周六日**(缺省)与 **周五六**
   (见 `holiday_rules._FRIDAY_SATURDAY_REGIONS`, 中东 / 北非 / 南亚 / 东非 18 个地区), 另有
   **文莱**(周五 + 周日, 周六上班)与 **伊朗**(仅周五)两种少数形态 —— 休息日是**任意组合**,
   不限于双休。**登记为空集的地区不设每周休息日**(`MO`): 作息没有可靠依据时不猜,
   一天也不按周末剔除, 交给事实数据说话。作息的历史变迁不追 —— 一律按现行规则,
   自 1970-01-01 起适用。
5. **没有调休补班**: 调休是复位(把 `WORK` 置回 1), 本模块无此类数据源, "周末反而
   上班"的日子一律判为休息日, `WORK` 不置回。
6. **`WORK` 由规则表自己声明**: 掩码里给了 `WORK` 位才清, 不由场所休市推导。
   其它场所位(0x08 ~ 0x40)尚无数据源, 一律不置位。
7. **补假怎么处理按地区分**(见 `holiday_rules` 的 `_RECOMPUTE_OBSERVED` / `_OBSERVED_SHIFT`):
   - **口径不一致的(US)**: 跳过上游 `(observed)` 条目, 按正日的星期自己推 ——
     正日落周日顺延周一; 正日落周六股市补前一个周五、汇市不补。上游按美国联邦
     规则补假, 而汇市周六本就不交易、不认这个补假。三个年度口径一致。
   - **口径不一致的(GH)**: 同样跳过上游条目, 但顺延到**下一个工作日** ——
     周六 +2、周日 +1, 与美国的"周六补前一个周五"相反。补出来的那天若已被别的正日
     或已排好的休市日占用, 继续往后推(见 `_next_free`)。
   - **库标 `(estimated)` 的**: 事实已证明落在别天的, 先按 `holiday_rules._ESTIMATED_FIX` 改日期,
     再判星期。
   - **正日被挪到同周另一天的**: 见 `holiday_rules._MOVED_HOLIDAYS`, 只收有汇率事实的日子
     (2026 宪法日 `01-07` 开市、休市日落在 `01-09`)。
   - **某年起不再休市的**: 见 `holiday_rules._HOLIDAY_YEAR_SPAN`, 库照发这个名字, 但区间外不算
     休市(加纳共和国日 `07-01` 只到 2018)。
   - **口径一致的(CN)**: 直接采信上游给的日期, 含 `（补假）` 条目。
   缺省取"采信"。
8. **可信度分级**: 汇市以 CFETS 官方休市日为准 —— 那份缓存由上游工具每日检查更新,
   可信度持续维持; 没有 CFETS 数据时退回推定(非周末 且 非公共假期即交易日)。
   股市的同级官方源是证监会 / 证券协会, 尚未接入; 其**历史段**改由事实数据直接给
   交易日(见 `fact_trading_days`), 只覆盖 `EQUITY`、只覆盖已经发生过的日子, 区间外
   仍按规则推。目前只有 `CN` 接了, 其它地区的 `EQUITY` 仍停在推定。
9. **取名字的语言按地区钉死**(见 `holiday_rules._HOLIDAY_LANGUAGES`): 映射表的键是各地区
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
- 清单里出现映射表没覆盖的节假日名时记 warning, 由人工复核后补进 `holiday_rules._HOLIDAY_TYPES`。
- 日期按该地区时区(`zone.timezone_of(iso_code)`)的当地零点转为 UTC 时间戳。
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
from typing import Dict, FrozenSet, Iterable, List, Tuple
from zoneinfo import ZoneInfo

import holidays as holidays_lib

from .calendar import Calendar, CalendarType, HolidayMask, UtcTimestamp
from .holiday_rules import (
    CLOSED_HOLIDAY_TYPES,
    _DEFAULT_CATEGORIES,
    _DEFAULT_REST_DAYS,
    _ESTIMATED_FIX,
    _FACT_SEQUENCES,
    _FALLBACK_SUFFIXES,
    _HOLIDAY_CATEGORIES,
    _HOLIDAY_LANGUAGES,
    _HOLIDAY_NAME_PATTERNS,
    _HOLIDAY_SUBDIVISIONS,
    _HOLIDAY_TYPES,
    _HOLIDAY_YEAR_SPAN,
    _MAKEUP_ENTRY_NAMES,
    _MOVED_HOLIDAYS,
    _NAME_SEPARATOR,
    _OBSERVED_SHIFT,
    _OBSERVED_SUFFIXES,
    _RECOMPUTE_OBSERVED,
    _REST_DAYS,
    _SATURDAY,
    _SUNDAY,
)
from .zone import timezone_of

logger = logging.getLogger(__name__)

_ONE_DAY = timedelta(days=1)

_CALENDAR_DIR = os.path.join(
    os.environ.get("PANSHI_META_PATH") or os.path.expanduser("~/.mopr/meta"), "calendar")
"""事实数据(交易日序列)所在目录; 环境变量 `PANSHI_META_PATH` 可改根目录。"""


def mask_from_holiday_type(holiday_type: int | None) -> HolidayMask:
    """把 rili.pro 的 `holiday_type` 折算成休市掩码。

    折算口径依据 `holiday/_api.py` 头部文档第二节: 类型落在 `CLOSED_HOLIDAY_TYPES` 内、
    或上游没标类型(`None` 兜底)的算休市, 其余(非公众假期/政府假日/区域假期)不休。

    这一步只认得出"是不是休市节假日", 分不清是哪个场所, 故默认置满 `ALL`。
    场所差异在 `holiday_rules._HOLIDAY_TYPES` 里逐条改。

    :param holiday_type: 上游的类型码; `None` 表示上游未标
    :return: 该类型要清零的位; 不休市时为 `NONE`
    """
    if holiday_type is None or holiday_type in CLOSED_HOLIDAY_TYPES:
        return HolidayMask.ALL
    return HolidayMask.NONE


def rest_days_of(iso_code: str | None) -> Tuple[int, ...]:
    """某地区每周的休息日, 取值同 `date.weekday()`(0=周一 …… 6=周日)。

    没有专属规则的地区(以及没有 ISO 码的地区)用缺省值 —— 周六日双休。
    **返回空元组表示该地区不设每周休息日**: 作息没有可靠依据, 不猜, 一天也不剔。

    :param iso_code: ISO 3166-1 alpha-2 地区码; `None` 取缺省
    :return: 升序的星期号元组; 空元组表示不剔每周休息日
    """
    if iso_code is None:
        return _DEFAULT_REST_DAYS
    return _REST_DAYS.get(iso_code, _DEFAULT_REST_DAYS)


def holiday_mask_of(iso_code: str, name: str) -> Tuple[HolidayMask, bool]:
    """查某地区某个节假日名的休市掩码。

    `iso_code` 是 ISO 3166-1 alpha-2 码(见 `holiday_rules._REGION_ISO`)。

    `name` 可以是单个节日名, 也可以是被 "; " 拼起来的多个节日名(两个节日落在同一天),
    后者取各节日掩码的并集。补假后缀(` (observed)` / `（补假）` / `的補假`)先剥掉
    再查基础名。

    名字内嵌日期的(如 CN 的 `休息日（由 2026-01-04 调休）`)走 `holiday_rules._HOLIDAY_NAME_PATTERNS`
    前缀匹配, 不进静态表 —— 每条名字都不同, 装不下。

    :param iso_code: ISO 3166-1 alpha-2 地区码
    :param name: 节日名, 可用 `; ` 拼接多个
    :return: `(掩码, 是否全部命中)`; 有未命中的第二个值为假, 由调用方决定是否记 warning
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
    """这个名字是不是上游给的补假条目(而非正日)。

    :param name: 上游给的节日名
    :return: 名字带补假后缀时为真
    """
    return any(suffix in name for suffix in _OBSERVED_SUFFIXES)


def fact_trading_days(iso_code: str, until: date | None = None,
                      ) -> Tuple[date, date, FrozenSet[date]] | None:
    """某地区**事实数据**给出的交易日: `(首日, 末日, 交易日集合)`。

    序列落在事实数据目录(`_CALENDAR_DIR`, 缺省 `~/.mopr/meta/calendar`)下的文件,
    `date,source` 两列: **有这一行的那天就是交易日**, 不必再推。文件里同时带着未来预排
    日期, 故只取 `until`(缺省当天)及以前的那一段 —— 未来段不作数。

    返回的区间是**序列覆盖到、且已经发生过**的跨度: 区间内不在集合里的日期即"不开市"。
    区间外(序列没覆盖, 或还没发生)没有事实可依, 由调用方退回规则。

    :param iso_code: ISO 3166-1 alpha-2 地区码
    :param until: 取数截止日(含); 缺省取当天
    :return: `(首日, 末日, 交易日集合)`; 没有对应序列、读不到文件或区间为空时返回 `None`
    """
    names = _FACT_SEQUENCES.get(iso_code)
    if not names:
        return None
    cutoff = until if until is not None else date.today()
    for name in names:
        path = os.path.join(_CALENDAR_DIR, name)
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

    :param day: 拟用的补假日
    :param taken: 已排好的闭市日(`YYYY-MM-DD` -> 掩码)
    :param rest_days: 该地区的每周休息日
    :param holiday_days: 该年各正日的日期文本集合, 补假须避开
    :return: 第一个可用的补假日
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

    :param iso_code: ISO 3166-1 alpha-2 地区码
    :param year: 年份; `<= 0` 时由 `holidays` 库取当年
    :return: 升序的 `日期 -> 掩码` 表; 取不到清单时为空表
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

    `iso_code` 是 ISO 3166-1 alpha-2 码, 同时就是 holidays 库取清单用的地区码 ——
    因此不依赖任何地区枚举, ISO 码直接就能算。

    清单取自 holidays 库, 是否休市取自 `holiday_rules._HOLIDAY_TYPES` 里的掩码: 掩码置了该场所
    的位才算休市。

    补假怎么处理**按地区分**(见 `holiday_rules._RECOMPUTE_OBSERVED`): 口径不一致的(US / GH)跳过
    上游条目、按正日的星期自己推; 一致的(CN)直接采信上游给的日期。落在每周休息日的
    正日本身不算休市日 —— 休息日统一剔掉。

    :param iso_code: ISO 3166-1 alpha-2 地区码
    :param year: 年份; `<= 0` 时由 `holidays` 库取当年
    :param market: 场所位(`FX` / `EQUITY` / `WORK`), 缺省汇市
    :return: 升序的休市日期文本列表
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

    __slots__ = ("_closed", "_fact", "_first", "_iso_code", "_last", "_missing",
                 "_rest", "_tz")

    def __init__(self, iso_code: str, years: Iterable[int]):
        """**装载**: 按 `years` 逐整年取闭市掩码, 并取该地区的事实交易日序列

        某年取不到节假日数据时记入 `missing_years`, 该年只按每周休息日剔除。

        :param iso_code: ISO 3166-1 alpha-2 地区码
        :param years: 要装载的年份; 空集合表示不装任何日期(`mask_of` 一律返回 `None`)
        """
        self._iso_code = iso_code
        self._tz = ZoneInfo(timezone_of(iso_code))
        self._closed: Dict[str, HolidayMask] = {}
        self._missing: List[int] = []
        span = sorted({int(year) for year in years})
        self._rest = rest_days_of(iso_code)
        self._fact = fact_trading_days(iso_code, datetime.now(self._tz).date())
        for year in span:
            masks = _closed_masks_of(iso_code, year)
            if not masks:
                self._missing.append(year)
                logger.warning(
                    "地区 %s %d 年没有节假日数据, 该年只按每周休息日剔除, 交易日偏多",
                    iso_code, year,
                )
                continue
            for day, mask in masks.items():
                self._closed[day] = self._closed.get(day, HolidayMask.NONE) | mask
        self._first: date | None = date(span[0], 1, 1) if span else None
        self._last: date | None = date(span[-1], 12, 31) if span else None

    @property
    def iso_code(self) -> str:
        """这份日历属于哪个地区(ISO 3166-1 alpha-2)。

        :return: 地区码
        """
        return self._iso_code

    @property
    def closed_dates(self) -> Tuple[str, ...]:
        """已装载的节假日(升序, `YYYY-MM-DD`): 放假或任一场所休市的日子。

        :return: 升序的日期文本元组
        """
        return tuple(sorted(self._closed))

    @property
    def missing_years(self) -> Tuple[int, ...]:
        """没有节假日数据的年份; 这些年的日历只剔了每周休息日, 不完整。

        :return: 升序的年份元组
        """
        return tuple(self._missing)

    def mask_of(self, utc_ts: UtcTimestamp) -> CalendarType | None:
        """某一天成立的类型; 不在装载范围内时返回 `None`

        :param utc_ts: UTC 时间戳(秒)
        :return: 该日成立的类型组合; 范围外返回 `None`
        """
        day = self._local_date(utc_ts)
        return self._mask_of_day(day) if day is not None else None

    def select(self, roles: CalendarType = CalendarType.NONE) -> Tuple[UtcTimestamp, ...]:
        """承担指定全部角色的日期(升序)

        :param roles: 要求同时成立的类型组合, 缺省 `NONE` 表示不筛选
        :return: 升序的 UTC 时间戳元组; 未装载任何年份时为空元组
        """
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

        :param day: 当地日期
        :return: 该日成立的类型组合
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

        :param day: 当地日期
        :param mask: 按规则推出来的类型组合
        :return: 校正 `EQUITY` 之后的类型组合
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
        """把 UTC 时间戳还原成当地的在册日期

        :param utc_ts: UTC 时间戳(秒)
        :return: 当地日期; 落在装载范围外或从未装载时返回 `None`
        """
        first, last = self._first, self._last
        if first is None or last is None:
            return None
        day = datetime.fromtimestamp(utc_ts, self._tz).date()
        return day if first <= day <= last else None

    def _utc_ts(self, day: date) -> UtcTimestamp:
        """当地零点对应的 UTC 时间戳

        :param day: 当地日期
        :return: 该日当地零点的时间戳(秒)
        """
        return datetime.combine(day, time.min, tzinfo=self._tz).timestamp()
