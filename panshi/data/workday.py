# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""工作日规则引擎(不含法定节假日)。

**兜底(默认, `Region.GLB`)**: 不认任何地区的特殊规则, 只按通用的"周六 + 周日休息"算:

```text
1970-01-01 ~ 现在   双休(周六 + 周日)
< 1970-01-01       不给判定(`None`, `out_of_range` —— 兜底规则自该日起)
```

**中国(`Region.CN`)**:

```text
1949-12-23 ~ 1994-02-28   单休(仅周日)
1994-03-01 ~ 1995-04-30   大小周(大周周六 + 周日, 小周仅周日)
1995-05-01 ~ 现在         双休(周六 + 周日)
```

**美国(`Region.US`)**: 渐进式, 不是一刀切:

```text
1900 前          周日休息(宗教习俗), 周六通常上班或半天
1900 ~ 1925      部分行业周六半天, 周日休息
1926 ~ 1937      福特 / 工会行业五天制, 其余看雇主
1938 ~ 1939      FLSA 44 小时加班制, 五天制扩散但仍不统一
1940-10 起       受 FLSA 覆盖雇员默认双休(经济理性, 非联邦强制)
1940 ~ 现在      零售 / 医疗 / 农业 / 轮班: 雇主自定
```

**本模块不处理法定节假日与调休**: 节假日由日历那边剔除, 这里只答"按作息这天上班吗"。

**地区一律用 `mopr.base.Region`**(不自建"国家"枚举 —— 中文语境里"国家"二字自带主权含义,
一落到 `HK` / `TW` 这类地区就是地缘问题; 且一地多规则、一规则跨多地都对不上,
`Region` 已是本仓库统一口径)。本模块认 `Region.GLB`(**兜底, 默认**) / `Region.CN` /
`Region.US`, 以及 `EU` / `HK` / `UEMOA` / `DJ` / `SL` 的双休约定(仅用于日历生成,
不是属地制度的历史认定, 也不设年份截断)。显式传入未收录的地区 -> **报错**:
没有这套规则就是没有, 不推导、不拿兜底冒充当地规则(要兜底就别传, 或传 `Region.GLB`)。

**日期一律用 `mopr.base.Timestamp`**(绝对 UTC epoch 毫秒; 规则边界与判定入参同一类型,
本模块不混用 `datetime.date`)。带时刻的时间戳按 `Region.timezone` 投影后取所在日期;
日期串须由调用方用对应地区时区解析, 例如
`Timestamp.parse("2026-09-25", Region.CN.timezone)`。

**工作时间(work hours)**: 在"哪天上班"之上再答"几点到几点上班", **默认 09:00-18:00**
(`DEFAULT_WORK_BEGIN` / `DEFAULT_WORK_END`), 可由调用方按时段覆盖(见 `work_hours`)。
时段是**左闭右开** `[begin, end)`: 18:00:00 整已下班。工作时间**不按地区区分** —— 各地
各行业几点上下班是雇主口径, 本模块没有那套规则就不推导, 只有这一套默认值; `region`
只用于先问"这天上班吗", 不上班的日子**没有**工作时段(`None`)。**午休不建模**:
12:00-13:00 算不算上班同样是雇主口径, 不推导。

**时间区间(`TimeRange`)**: 把一天切成若干段(`"09:30:00 ~ 11:30:00"`)并各挂一个状态。
它与 `WorkSpan` 是两层: `WorkSpan` 是**某一天**的工作时段(begin / end 是完整时间戳,
带日期); `TimeRange` 是**钟点**区间(begin / end 是当天毫秒偏移, 不含日期, 每天复用)。
状态(`status`)由使用方赋予, 本模块不解释 —— "这段是集合竞价还是连续竞价"是交易域的事。
"""

import re
from datetime import datetime, timedelta
from dataclasses import dataclass
from typing import Generic, Iterator, List

from mopr.base import Region, Timestamp
from mopr.base.timestamp import MILLISECONDS_PER_DAY, MILLISECONDS_PER_MINUTE
from mopr.base.types import T

EPOCH = Timestamp.parse("1970-01-01", Region.GLB.timezone)
"""兜底规则的起始日: 此前**不给判定**(规则自报的适用范围之外, 不是"没查到")"""

_REGIONAL_DOUBLE_REST = frozenset((Region.EU, Region.HK, Region.UEMOA, Region.DJ, Region.SL))


@dataclass(frozen=True)
class DayRecord:
    date: Timestamp
    region: Region
    is_workday: bool | None      # None = uncertain (sector_dependent / out_of_range)
    rest_basis: str              # custom / employer / union / flsa_economic / religious
    certainty: str               # certain / sector_dependent / out_of_range
    note: str


# ---------- Common Utilities ----------

def _weekday(dt: Timestamp, region: Region) -> int:
    """星期几(0=周一 … 6=周日)

    `base.Timestamp` 保存绝对时刻；星期必须投影到规则地区的业务时区。
    """
    return dt.to_datetime(region.timezone).weekday()


def _year(dt: Timestamp, region: Region) -> int:
    """返回规则地区钟面上的年份。"""
    return dt.yyyymmdd(region.timezone) // 10000


def _plus_days(dt: Timestamp, days: int, region: Region) -> Timestamp:
    """按规则地区的民用日历加减整天。

    不能在绝对 epoch 上加固定 24 小时，否则会在夏令时切换日偏离当地零点。
    """
    local = dt.to_datetime(region.timezone) + timedelta(days=days)
    return Timestamp.from_datetime(local, region.timezone)


def date_range(start: Timestamp, end: Timestamp,
               region: Region = Region.GLB) -> Iterator[Timestamp]:
    """按地区民用日历逐日迭代 `[start, end]` 闭区间。"""
    current = start.start_of_day(region.timezone)
    last = end.start_of_day(region.timezone)
    while current <= last:
        yield current
        current = _plus_days(current, 1, region)


# ---------- CN Rules (unchanged, precise) ----------

_CN_DOUBLE_REST_FROM = Timestamp.parse("1995-05-01", Region.CN.timezone)
"""双休起始日"""
_CN_ALT_FROM = Timestamp.parse("1994-03-01", Region.CN.timezone)
"""大小周起始日"""
_CN_ALT_TO = Timestamp.parse("1995-04-30", Region.CN.timezone)
"""大小周结束日"""
_CN_ALT_ANCHOR = Timestamp.parse("1994-03-05", Region.CN.timezone)
"""大小周锚点(第一个大周的周六), 大小/小周以它为基准交替"""
_CN_SINGLE_REST_TO = Timestamp.parse("1994-02-28", Region.CN.timezone)
"""单休结束日"""


def _cn_classify(dt: Timestamp) -> DayRecord:
    wd = _weekday(dt, Region.CN)

    # Double rest
    if dt >= _CN_DOUBLE_REST_FROM:
        if wd == 5:
            return DayRecord(dt, Region.CN, False, "statutory", "certain", "双休-周六")
        if wd == 6:
            return DayRecord(dt, Region.CN, False, "statutory", "certain", "双休-周日")
        return DayRecord(dt, Region.CN, True, "statutory", "certain", "")

    # Alternating weeks
    if _CN_ALT_FROM <= dt <= _CN_ALT_TO:
        # 各自所在周的周一: 往回退"距周一的天数"个整天
        monday_of_anchor = _plus_days(
            _CN_ALT_ANCHOR, -_weekday(_CN_ALT_ANCHOR, Region.CN), Region.CN)
        monday_of_dt = _plus_days(dt, -_weekday(dt, Region.CN), Region.CN)
        weeks_diff = (
            monday_of_dt.to_datetime(Region.CN.timezone).date()
            - monday_of_anchor.to_datetime(Region.CN.timezone).date()
        ).days // 7
        is_big_week = (weeks_diff % 2 == 0)

        if is_big_week:
            if wd == 5:
                return DayRecord(dt, Region.CN, False, "statutory", "certain", "大小周-大周周六")
            if wd == 6:
                return DayRecord(dt, Region.CN, False, "statutory", "certain", "大小周-大周周日")
        else:
            if wd == 6:
                return DayRecord(dt, Region.CN, False, "statutory", "certain", "大小周-小周周日")
        return DayRecord(dt, Region.CN, True, "statutory", "certain", "")

    # Single rest
    if dt <= _CN_SINGLE_REST_TO:
        if wd == 6:
            return DayRecord(dt, Region.CN, False, "statutory", "certain", "单休-周日")
        return DayRecord(dt, Region.CN, True, "statutory", "certain", "")

    return DayRecord(dt, Region.CN, True, "statutory", "certain", "")


# ---------- US Rules (gradual, non-binary) ----------

_US_FLSA_FROM = Timestamp.parse("1940-10-24", Region.US.timezone)
"""受 FLSA 覆盖雇员默认双休的起始日(经济理性, 非联邦强制)"""


def _us_classify(dt: Timestamp) -> DayRecord:
    wd = _weekday(dt, Region.US)
    year = _year(dt, Region.US)

    # Pre-1900: Sunday rest by custom
    if year < 1900:
        if wd == 6:
            return DayRecord(dt, Region.US, False, "religious", "certain", "周日休息（宗教习俗）")
        return DayRecord(dt, Region.US, True, "custom", "certain", "周六通常上班")

    # 1900-1925: Saturday half-day in some trades
    if year < 1926:
        if wd == 6:
            return DayRecord(dt, Region.US, False, "religious", "certain", "周日休息（宗教习俗）")
        # Saturday: ambiguous, mark as sector_dependent
        if wd == 5:
            return DayRecord(dt, Region.US, None, "custom", "sector_dependent",
                             "周六部分行业半休，非全国统一")
        return DayRecord(dt, Region.US, True, "custom", "certain", "")

    # 1926-1937: Ford/union 5-day; others employer-dependent
    if year < 1938:
        if wd == 6:
            return DayRecord(dt, Region.US, False, "religious", "certain", "周日休息（宗教习俗）")
        if wd == 5:
            return DayRecord(dt, Region.US, None, "employer", "sector_dependent",
                             "1926起福特/工会行业双休，其他行业不统一")
        return DayRecord(dt, Region.US, True, "employer", "sector_dependent", "行业相关")

    # 1938-1939: FLSA 44h OT
    if year < 1940 or (year == 1940 and dt < _US_FLSA_FROM):
        if wd == 6:
            return DayRecord(dt, Region.US, False, "religious", "certain", "周日休息（宗教习俗）")
        if wd == 5:
            return DayRecord(dt, Region.US, None, "flsa_economic", "sector_dependent",
                             "FLSA 44h OT，5天制扩散，周六是否休息行业相关")
        return DayRecord(dt, Region.US, True, "flsa_economic", "sector_dependent", "行业相关")

    # 1940-10+: Covered employment default weekend
    # Sat+Sun rest for standard corporate (certain), but note sector_dependence
    if wd == 5:
        return DayRecord(dt, Region.US, False, "flsa_economic", "certain",
                         "受FLSA覆盖雇员：周六默认休息（经济理性，非联邦强制）")
    if wd == 6:
        return DayRecord(dt, Region.US, False, "flsa_economic", "certain",
                         "受FLSA覆盖雇员：周日默认休息")
    return DayRecord(dt, Region.US, True, "flsa_economic", "certain", "")


# ---------- GLB Rules (兜底, 默认) ----------

def _glb_classify(dt: Timestamp) -> DayRecord:
    """兜底规则: **只认通用双休**(周六 + 周日), 不认任何地区的特殊规则

    `EPOCH`(1970-01-01)之前**不给判定**: 那是规则自报的适用范围之外, 不是"没查到" ——
    不给判定 != 判定为工作日。
    """
    if dt < EPOCH:
        return DayRecord(dt, Region.GLB, None, "custom", "out_of_range",
                         f"早于 {EPOCH.only_date(Region.GLB.timezone)}: 兜底规则自该日起")
    wd = _weekday(dt, Region.GLB)
    if wd == 5:
        return DayRecord(dt, Region.GLB, False, "custom", "certain", "兜底-周六")
    if wd == 6:
        return DayRecord(dt, Region.GLB, False, "custom", "certain", "兜底-周日")
    return DayRecord(dt, Region.GLB, True, "custom", "certain", "")


# ---------- Public API ----------

def classify_day(dt: Timestamp, region: Region = Region.GLB) -> DayRecord:
    """某天在某个地区的"上不上班"判定(双休规则, 不含法定节假日)

    默认 `Region.GLB`(兜底): 不带地区问就是问通用双休, 不替调用方猜地区。

    带时刻的时间戳先按地区时区归到当日零点: 判的是"这一天", 与时刻无关。
    """
    dt = dt.start_of_day(region.timezone)
    if region is Region.GLB:
        return _glb_classify(dt)
    if region is Region.CN:
        return _cn_classify(dt)
    if region is Region.US:
        return _us_classify(dt)
    if region in _REGIONAL_DOUBLE_REST:
        return DayRecord(dt, region, _weekday(dt, region) < 5,
                         "calendar_convention", "certain",
                         "日历生成双休约定，非属地制度历史认定")
    raise ValueError(f"未收录的地区 {region.name}: 没有已登记的作息规则, "
                     f"没有这套规则就是没有, 不推导、不拿别地的顶替")


def is_workday(dt: Timestamp, region: Region = Region.GLB) -> bool | None:
    """Returns True/False for certain cases, None for sector_dependent / out_of_range."""
    return classify_day(dt, region).is_workday


def workdays(start: Timestamp, end: Timestamp, region: Region = Region.GLB) -> List[str]:
    """`[start, end]` 闭区间里的**工作日**: `yyyy-mm-dd` 升序

    **不确定的日子不算工作日**: 美国早期那种"周六是否休息看行业"(`is_workday is None`)
    一律不列 —— "不确定"不是"是工作日"。确定的休息日(双休 / 单休周日)也不列。

    **不含法定节假日**: 本模块只按双休规则答(见文件头), 法定节假日归日历那边剔除 ——
    故这里叫"工作日", 不是"开市日"。
    """
    zone = region.timezone
    first = start.start_of_day(zone)
    last = end.start_of_day(zone)
    if first > last:
        raise ValueError(
            f"开始日期不得晚于结束日期: {first.only_date(zone)} > {last.only_date(zone)}")
    return [dt.only_date(zone) for dt in date_range(first, last, region)
            if is_workday(dt, region) is True]


# ---------- Work Hours (工作时间, 默认 09:00-18:00) ----------

DEFAULT_WORK_BEGIN = Timestamp.parse_time("09:00:00")
"""默认上班时刻 09:00:00

**当天毫秒偏移**(`Timestamp.parse_time` 直接返回 `[00:00, 24:00)` 内的毫秒数)，
不代表 1970 年的某个绝对时刻。
"""

DEFAULT_WORK_END = Timestamp.parse_time("18:00:00")
"""默认下班时刻 18:00:00(同上, 当天毫秒偏移)"""


@dataclass(frozen=True)
class WorkSpan:
    """某天的**工作时段**: 左闭右开 `[begin, end)` —— `end` 那一刻(18:00:00)已下班

    `moment in span` 直答"这个点在不在时段内"。
    """
    begin: Timestamp
    end: Timestamp
    timezone: str

    def __contains__(self, moment) -> bool:
        if not isinstance(moment, Timestamp):
            return False
        return self.begin <= moment < self.end

    def to_text(self) -> str:
        """`HH:MM:SS-HH:MM:SS`"""
        return f"{self.begin.only_time(self.timezone)}-{self.end.only_time(self.timezone)}"


def _moment_of_day(name: str, moment: Timestamp) -> Timestamp:
    """校验"当天毫秒偏移": 只认 `[00:00:00, 24:00:00)`

    传整串日期时间戳(如 `Timestamp.parse("2026-09-25 09:00:00")`)的毫秒是"1970 年起的
    绝对值", 加在当日零点上会把时段推到几万年外 —— 不报错就无从发现, 故在此挡住。
    """
    if not 0 <= moment.value() < MILLISECONDS_PER_DAY:
        raise ValueError(
            f"{name} 须是当天毫秒偏移(Timestamp.parse_time('09:00:00')): "
            f"收到 {moment.value()} ms")
    return moment


def _offset_text(moment: Timestamp) -> str:
    """借 UTC 零偏移格式化纯日内 offset，不赋予它业务时区。"""
    return moment.only_time("UTC")


def _at(day: Timestamp, moment_of_day: Timestamp, timezone: str) -> Timestamp:
    """按业务时区把民用日期与纯日内 offset 组合成绝对时刻。"""
    milliseconds = moment_of_day.value()
    hours, milliseconds = divmod(milliseconds, 60 * 60 * 1000)
    minutes, milliseconds = divmod(milliseconds, 60 * 1000)
    seconds, milliseconds = divmod(milliseconds, 1000)
    local_date = day.to_datetime(timezone).date()
    wall = datetime(local_date.year, local_date.month, local_date.day,
                    hours, minutes, seconds, milliseconds * 1000)
    return Timestamp.from_datetime(wall, timezone)


def work_hours(day: Timestamp, region: Region = Region.GLB,
               begin: Timestamp | None = None,
               end: Timestamp | None = None) -> WorkSpan | None:
    """某天的**工作时段**(`WorkSpan`); 不上班的日子 -> `None`(没有工作时段)

    - 休息日 / 不确定(`sector_dependent`) / 不在范围(`out_of_range`): 一律 `None`;
    - 默认 09:00-18:00, `begin` / `end` 传"当天毫秒偏移"(`Timestamp.parse_time`)可覆盖;
    - 时段**不建模午休**, 也不支持跨夜班(`end` 须晚于 `begin`)。
    """
    if is_workday(day, region) is not True:
        return None                            # 不上班的日子没有"几点上班"这回事
    work_begin = _moment_of_day("begin", DEFAULT_WORK_BEGIN if begin is None else begin)
    work_end = _moment_of_day("end", DEFAULT_WORK_END if end is None else end)
    if work_end <= work_begin:
        raise ValueError(f"下班时刻须晚于上班时刻: "
                         f"{_offset_text(work_begin)} -> {_offset_text(work_end)}"
                         f"(跨夜班不在本模块口径内)")
    zone = region.timezone
    return WorkSpan(_at(day, work_begin, zone), _at(day, work_end, zone), zone)


def is_work_time(moment: Timestamp, region: Region = Region.GLB,
                 begin: Timestamp | None = None,
                 end: Timestamp | None = None) -> bool | None:
    """某时刻**在不在工作时间内**: `True` / `False`; 当天不上班 -> `None`

    与 `is_workday` 是两个问题: 那边答"这天上班吗", 这边答"这个点上班吗"。不上班的日子
    (休息日 / 不确定 / 不在范围)**没有**"在不在工作时间"这回事, 一律 `None` —— `False`
    只留给"这天上班, 但这个点不在时段内"。
    """
    span = work_hours(moment, region, begin=begin, end=end)
    if span is None:
        return None
    return moment in span


# ---------- Time Range (当天时间区间) ----------

_MINUTES_PER_DAY = MILLISECONDS_PER_DAY // MILLISECONDS_PER_MINUTE
"""一天的分钟数(1440)"""


@dataclass
class TimeRange(Generic[T]):
    """当天的一个**时间区间** + 该区间的状态: `"09:30:00 ~ 11:30:00"`(`~` 或 `-` 分隔)

    与 `WorkSpan` 是两层(见文件头): 本类的 `begin` / `end` 是**当天毫秒偏移**(不含日期,
    每天复用), 用来把一天切成若干段并各自挂一个状态; `WorkSpan` 才是**某一天**的时段。

    区间**左闭右开** `[begin, end)`: `end` 那一刻不属于本区间。

    `status` 是泛型 `T`(`base.types` 的全仓唯一 TypeVar): 使用方赋什么它就是什么
    (交易域挂 `TimeStatus`, 别的域挂别的), 本模块只做"落在区间内就把它交还给你",
    **不解释**含义。

    钟面: `begin` / `end` 始终是 `reg` 地区墙钟的纯日内 offset，不依赖运行机器时区。
    """
    begin: Timestamp
    end: Timestamp
    status: T

    def __init__(self, time_range: str, status: T, reg: Region = Region.CN):
        """
        构造
        :param time_range: "HH:MM:SS ~ HH:MM:SS"(~ 或 - 分隔)
        :param status: 该区间的状态(本模块不解释)
        :param reg: 区间钟点所属的地区(默认 CN, 沿用既有默认)
        """
        self.begin = Timestamp.zero()
        self.end = Timestamp.zero()
        self.status = status
        self.reg = reg
        list_ = re.split(r"[~-]\s*", time_range.strip())
        if len(list_) != 2:
            raise RuntimeError(f"非法的时间格式: {time_range}")

        self.begin = Timestamp.parse_time(list_[0].strip())
        self.end = Timestamp.parse_time(list_[1].strip())
        if self.begin > self.end:                  # 时间排序
            self.begin, self.end = self.end, self.begin

    def _moment(self, timestamp: Timestamp | str = "") -> Timestamp:
        """入参归一为**当天毫秒偏移**(与 begin / end 同钟面, 否则无从比较)

        空串(缺省)与非 `Timestamp` 一律取"当前钟点": 走 `Timestamp` 的钟面读数, 不落
        `time.strftime`, 与 `begin` / `end` 同一口径。
        """
        if isinstance(timestamp, Timestamp):
            return _moment_of_day("timestamp", timestamp)
        if isinstance(timestamp, str) and timestamp.strip():
            return Timestamp.parse_time(timestamp.strip())
        return Timestamp.parse_time(Timestamp.now().only_time(self.reg.timezone))

    def in_range(self, timestamp: Timestamp | str = "") -> T | None:
        """是否在本区间: 在 -> 该区间的 `status`; 不在 -> `None`

        :param timestamp: %H:%M:%S 或 Timestamp(当天毫秒偏移)
        """
        moment = self._moment(timestamp)
        if self.begin <= moment < self.end:        # 左闭右开
            return self.status
        return None

    def is_valid(self) -> bool:
        """时段是否有效"""
        return not self.begin.is_empty() and not self.end.is_empty()

    def is_session_pre(self, timestamp: Timestamp | str = "") -> bool:
        """是否早于本区间(沿用会话用语的"盘前")"""
        return self._moment(timestamp) < self.begin

    def is_session_post(self, timestamp: Timestamp | str = "") -> bool:
        """是否不早于 `end`(右开区间, 故 `>= end` 即"盘后")"""
        return self._moment(timestamp) >= self.end

    def get_duration_minutes(self) -> int:
        """区间总时长 (分钟); 跨零点按跨天算(22:00~02:00 -> 240)"""
        start_minutes = self.begin.value() // MILLISECONDS_PER_MINUTE
        end_minutes = self.end.value() // MILLISECONDS_PER_MINUTE
        if end_minutes > start_minutes:
            return end_minutes - start_minutes
        return (_MINUTES_PER_DAY - start_minutes) + end_minutes

    def get_elapsed_minutes(self, current_time: Timestamp) -> int:
        """区间已经开始多少分钟(未开始 -> 0; 过 `end` 按 `end` 计)"""
        current = min(current_time, self.end)      # 不超过结束时间
        start = min(self.begin, current)           # 不早于开始时间
        current_minutes = current.value() // MILLISECONDS_PER_MINUTE
        start_minutes = start.value() // MILLISECONDS_PER_MINUTE
        if current_minutes >= start_minutes:
            return int(current_minutes - start_minutes)
        return 0