# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""工作日规则引擎(不含法定节假日)。

**兜底(不传地区)**: 不认任何地区的特殊规则, 只按通用的"周六 + 周日休息"算:

```text
1970-01-01 ~ 现在   双休(周六 + 周日)
< 1970-01-01       不给判定(`None`, `out_of_range` —— 兜底规则自该日起)
```

**中国(`CN`)**: 单休 -> 大小周 -> 双休

```text
1949-12-23 ~ 1994-02-28   单休(仅周日)
1994-03-01 ~ 1995-04-30   大小周(大周周六 + 周日, 小周仅周日)
1995-05-01 ~ 现在         双休(周六 + 周日)
```

**美国(`US`)**: 渐进式, 不是一刀切

```text
1900 前          周日休息(宗教习俗), 周六通常上班或半天
1900 ~ 1925      部分行业周六半天, 周日休息
1926 ~ 1937      福特 / 工会行业五天制, 其余看雇主
1938 ~ 1939      FLSA 44 小时加班制, 五天制扩散但仍不统一
1940-10 起       受 FLSA 覆盖雇员默认双休(经济理性, 非联邦强制)
1940 ~ 现在      零售 / 医疗 / 农业 / 轮班: 雇主自定
```

**本模块不处理法定节假日与调休**: 节假日由日历那边剔除, 这里只答"按作息这天上班吗"。

**地区一律用 ISO 3166-1 alpha-2 大写码**(`CN` / `HK` / `US` / `MO` ……), 不引入任何
地区枚举 —— 主体裁定、一国多规则、一规则跨多地, 枚举都表达不了; ISO 码是国际通用的
最小公约数。空串表示"不指定地区", 走兜底双休。

已收录: `CN` / `US` 走历史规则; `HK` / `DJ` / `SL` / `MO` 走周六日双休约定
(仅用于日历生成, 不是属地制度的历史认定, 也不设年份截断)。其它码 -> **报错**:
没有这套规则就是没有, 不推导、不拿兜底冒充当地规则(要兜底就别传)。

**日期一律用 `datetime.date`**, 不做时区投影 —— 传进来的就是当地日期, 由调用方按
地区时区从绝对时刻取日期。工作时段与区间另用 `datetime.datetime` / `datetime.time`,
时区由 `_TIMEZONES` 表按 ISO 码取, 不在 DST 运算中硬加固定 24 小时。

**工作时间(work hours)**: 在"哪天上班"之上再答"几点到几点上班", **默认 09:00-18:00**
(`DEFAULT_WORK_BEGIN` / `DEFAULT_WORK_END`), 可由调用方按时段覆盖(见 `work_hours`)。
时段是**左闭右开** `[begin, end)`: 18:00:00 整已下班。工作时间**不按地区区分** —— 各地
各行业几点上下班是雇主口径, 本模块没有那套规则就不推导, 只有这一套默认值; `iso_code`
只用于先问"这天上班吗", 不上班的日子**没有**工作时段(`None`)。**午休不建模**:
12:00-13:00 算不算上班同样是雇主口径, 不推导。

**时间区间(`TimeRange`)**: 把一天切成若干段(`"09:30:00 ~ 11:30:00"`)并各挂一个状态。
它与 `WorkSpan` 是两层: `WorkSpan` 是**某一天**的工作时段(begin / end 是带时区的完整
时刻, 带日期); `TimeRange` 是**钟点**区间(begin / end 是 `datetime.time`, 不含日期,
每天复用)。状态(`status`)由使用方赋予, 本模块不解释 —— "这段是集合竞价还是连续竞价"
是交易域的事。
"""

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Generic, Iterator, List, TypeVar
from zoneinfo import ZoneInfo

from .zone import timezone_of

T = TypeVar("T")

_DEFAULT_TIMEZONE = "UTC"

EPOCH = date(1970, 1, 1)
"""兜底规则的起始日: 此前**不给判定**(规则自报的适用范围之外, 不是"没查到")"""

# 走"周六日双休约定"的地区: 只用于日历生成, 不是属地制度的历史认定
_ISO_DOUBLE_REST = frozenset({"HK", "DJ", "SL", "MO"})

_ONE_DAY = timedelta(days=1)


@dataclass(frozen=True)
class DayRecord:
    """某一天的作息判定结果 —— 判定、依据与确定性三件事分开记

    `is_workday` 为 `None` 表示"规则答不了"(行业相关或超出适用范围), 与 `False`(确定不上班)
    不是一回事。

    :param day: 被判定的日期(当地日期)
    :param iso_code: 地区码; 兜底规则下为空串
    :param is_workday: 是否上班; `None` 表示不确定
    :param rest_basis: 休息安排的法律/惯例依据(statutory / custom / religious / flsa_economic 等)
    :param certainty: 确定性(certain / sector_dependent / out_of_range)
    :param note: 判定说明, 直接给人看
    """
    day: date
    iso_code: str
    is_workday: bool | None      # None = uncertain (sector_dependent / out_of_range)
    rest_basis: str              # statutory / custom / employer / union / flsa_economic / religious
    certainty: str               # certain / sector_dependent / out_of_range
    note: str


# ---------- Public API: 哪天上班 ----------

def classify_day(day: date, iso_code: str = "") -> DayRecord:
    """某天在某地区的"上不上班"判定(作息规则, 不含法定节假日)。

    不传 `iso_code` 走兜底双休; 传了未收录的码 -> 报错, 不拿兜底冒充当地规则。

    :param day: 当地日期
    :param iso_code: ISO 3166-1 alpha-2 大写地区码; 空串走兜底双休
    :return: 该日的作息判定
    :raises ValueError: 地区码未收录
    """
    if not iso_code:
        return _glb_classify(day)
    if iso_code == "CN":
        return _cn_classify(day)
    if iso_code == "US":
        return _us_classify(day)
    if iso_code in _ISO_DOUBLE_REST:
        return DayRecord(day, iso_code, day.weekday() < 5, "calendar_convention", "certain",
                         "日历生成双休约定，非属地制度历史认定")
    raise ValueError(f"未收录的地区 {iso_code!r}: 没有已登记的作息规则, "
                     f"没有这套规则就是没有, 不推导、不拿别地的顶替")


def is_workday(day: date, iso_code: str = "") -> bool | None:
    """这天上不上班: `True` / `False`; 不确定时 `None`。

    :param day: 当地日期
    :param iso_code: 地区码; 空串走兜底双休
    :return: 上班为真、不上班为假、规则答不了为 `None`
    :raises ValueError: 地区码未收录
    """
    return classify_day(day, iso_code).is_workday


def date_range(start: date, end: date) -> Iterator[date]:
    """逐日迭代 `[start, end]` 闭区间。

    :param start: 区间起日(含)
    :param end: 区间止日(含); 早于 `start` 时迭代不出任何日期
    :return: 日期的惰性迭代器
    """
    current = start
    while current <= end:
        yield current
        current += _ONE_DAY


def workdays(start: date, end: date, iso_code: str = "") -> List[str]:
    """`[start, end]` 闭区间里的**工作日**: `YYYY-MM-DD` 升序。

    **不确定的日子不算工作日**: 美国早期那种"周六是否休息看行业"(`is_workday is None`)
    一律不列 —— "不确定"不是"是工作日"。确定的休息日(双休 / 单休周日)也不列。

    **不含法定节假日**: 本模块只按作息答, 法定节假日归日历那边剔除 ——
    故这里叫"工作日", 不是"开市日"。

    :param start: 区间起日(含)
    :param end: 区间止日(含)
    :param iso_code: 地区码; 空串走兜底双休
    :return: 升序的工作日文本列表
    :raises ValueError: `start` 晚于 `end`, 或地区码未收录
    """
    if start > end:
        raise ValueError(f"开始日期不得晚于结束日期: {start} > {end}")
    return [day.isoformat() for day in date_range(start, end)
            if is_workday(day, iso_code) is True]


# ---------- 中国: 单休 -> 大小周 -> 双休 ----------

_CN_DOUBLE_REST_FROM = date(1995, 5, 1)
"""双休起始日"""

_CN_ALT_FROM = date(1994, 3, 1)
"""大小周起始日"""

_CN_ALT_TO = date(1995, 4, 30)
"""大小周结束日"""

_CN_ALT_ANCHOR = date(1994, 3, 5)
"""大小周锚点(第一个大周的周六), 大小/小周以它为基准交替"""

_CN_SINGLE_REST_TO = date(1994, 2, 28)
"""单休结束日"""


def _cn_classify(day: date) -> DayRecord:
    """中国作息的三段判定: 单休 -> 大小周 -> 双休

    大小周以 `_CN_ALT_ANCHOR` 做大周锚点, 按周交替; 锚点之后每两周轮一次。

    :param day: 当地日期
    :return: 该日的作息判定
    """
    wd = day.weekday()

    # 双休
    if day >= _CN_DOUBLE_REST_FROM:
        if wd == 5:
            return DayRecord(day, "CN", False, "statutory", "certain", "双休-周六")
        if wd == 6:
            return DayRecord(day, "CN", False, "statutory", "certain", "双休-周日")
        return DayRecord(day, "CN", True, "statutory", "certain", "")

    # 大小周
    if _CN_ALT_FROM <= day <= _CN_ALT_TO:
        monday_of_anchor = _CN_ALT_ANCHOR - timedelta(days=_CN_ALT_ANCHOR.weekday())
        monday_of_day = day - timedelta(days=wd)
        is_big_week = ((monday_of_day - monday_of_anchor).days // 7) % 2 == 0
        if is_big_week:
            if wd == 5:
                return DayRecord(day, "CN", False, "statutory", "certain", "大小周-大周周六")
            if wd == 6:
                return DayRecord(day, "CN", False, "statutory", "certain", "大小周-大周周日")
        else:
            if wd == 6:
                return DayRecord(day, "CN", False, "statutory", "certain", "大小周-小周周日")
        return DayRecord(day, "CN", True, "statutory", "certain", "")

    # 单休
    if day <= _CN_SINGLE_REST_TO:
        if wd == 6:
            return DayRecord(day, "CN", False, "statutory", "certain", "单休-周日")
        return DayRecord(day, "CN", True, "statutory", "certain", "")

    return DayRecord(day, "CN", True, "statutory", "certain", "")


# ---------- 美国: 渐进式, 非二元 ----------

_US_FLSA_FROM = date(1940, 10, 24)
"""受 FLSA 覆盖雇员默认双休的起始日(经济理性, 非联邦强制)"""


def _us_classify(day: date) -> DayRecord:
    """美国作息的渐进式判定: 1900 前周日休息 -> 周六半天 -> 五天制扩散 -> FLSA 后默认双休

    分界点都是惯例或法律节点, 不是一刀切的制度变更, 故中间的年份如实标 `sector_dependent`。

    :param day: 当地日期
    :return: 该日的作息判定
    """
    wd = day.weekday()
    year = day.year

    # 1900 前: 周日休息(习俗)
    if year < 1900:
        if wd == 6:
            return DayRecord(day, "US", False, "religious", "certain", "周日休息（宗教习俗）")
        return DayRecord(day, "US", True, "custom", "certain", "周六通常上班")

    # 1900 ~ 1925: 部分行业周六半天
    if year < 1926:
        if wd == 6:
            return DayRecord(day, "US", False, "religious", "certain", "周日休息（宗教习俗）")
        if wd == 5:
            return DayRecord(day, "US", None, "custom", "sector_dependent",
                             "周六部分行业半休，非全国统一")
        return DayRecord(day, "US", True, "custom", "certain", "")

    # 1926 ~ 1937: 福特 / 工会行业五天制; 其余看雇主
    if year < 1938:
        if wd == 6:
            return DayRecord(day, "US", False, "religious", "certain", "周日休息（宗教习俗）")
        if wd == 5:
            return DayRecord(day, "US", None, "employer", "sector_dependent",
                             "1926起福特/工会行业双休，其他行业不统一")
        return DayRecord(day, "US", True, "employer", "sector_dependent", "行业相关")

    # 1938 ~ 1939: FLSA 44 小时加班制
    if year < 1940 or (year == 1940 and day < _US_FLSA_FROM):
        if wd == 6:
            return DayRecord(day, "US", False, "religious", "certain", "周日休息（宗教习俗）")
        if wd == 5:
            return DayRecord(day, "US", None, "flsa_economic", "sector_dependent",
                             "FLSA 44h OT，5天制扩散，周六是否休息行业相关")
        return DayRecord(day, "US", True, "flsa_economic", "sector_dependent", "行业相关")

    # 1940-10 起: 受 FLSA 覆盖雇员默认双休
    if wd == 5:
        return DayRecord(day, "US", False, "flsa_economic", "certain",
                         "受FLSA覆盖雇员：周六默认休息（经济理性，非联邦强制）")
    if wd == 6:
        return DayRecord(day, "US", False, "flsa_economic", "certain",
                         "受FLSA覆盖雇员：周日默认休息")
    return DayRecord(day, "US", True, "flsa_economic", "certain", "")


# ---------- 兜底: 通用双休 ----------

def _glb_classify(day: date) -> DayRecord:
    """兜底规则: **只认通用双休**(周六 + 周日), 不认任何地区的特殊规则。

    `EPOCH` 之前**不给判定**: 那是规则自报的适用范围之外, 不是"没查到" ——
    不给判定 != 判定为工作日。

    :param day: 当地日期
    :return: 该日的作息判定
    """
    if day < EPOCH:
        return DayRecord(day, "", None, "custom", "out_of_range",
                         f"早于 {EPOCH}: 兜底规则自该日起")
    wd = day.weekday()
    if wd == 5:
        return DayRecord(day, "", False, "custom", "certain", "兜底-周六")
    if wd == 6:
        return DayRecord(day, "", False, "custom", "certain", "兜底-周日")
    return DayRecord(day, "", True, "custom", "certain", "")


# ---------- Work Hours (工作时间, 默认 09:00-18:00) ----------

DEFAULT_WORK_BEGIN = time(9, 0)
"""默认上班时刻 09:00:00"""

DEFAULT_WORK_END = time(18, 0)
"""默认下班时刻 18:00:00"""


@dataclass(frozen=True)
class WorkSpan:
    """某天的**工作时段**: 左闭右开 `[begin, end)` —— `end` 那一刻(18:00:00)已下班。

    `moment in span` 直答"这个点在不在时段内"。

    :param begin: 上班时刻(带时区的完整时刻)
    :param end: 下班时刻(带时区的完整时刻), 不含在时段内
    """
    begin: datetime
    end: datetime

    def __contains__(self, moment) -> bool:
        """某时刻是否落在本时段内(左闭右开)

        裸时刻(无时区)按本时段的时区解释。

        :param moment: 待判定的时刻; 非 `datetime` 一律为假
        :return: 在时段内为真
        """
        if not isinstance(moment, datetime):
            return False
        if moment.tzinfo is None:                  # 裸时刻按本时段的时区解释
            moment = moment.replace(tzinfo=self.begin.tzinfo)
        return self.begin <= moment < self.end

    def to_text(self) -> str:
        """时段的钟点文本

        :return: `HH:MM:SS-HH:MM:SS`
        """
        return f"{self.begin.time():%H:%M:%S}-{self.end.time():%H:%M:%S}"


def work_hours(day: date, iso_code: str = "",
               begin: time | None = None,
               end: time | None = None) -> WorkSpan | None:
    """某天的**工作时段**(`WorkSpan`); 不上班的日子 -> `None`(没有工作时段)。

    - 休息日 / 不确定(`sector_dependent`) / 不在范围(`out_of_range`): 一律 `None`;
    - 默认 09:00-18:00, `begin` / `end` 传 `datetime.time` 可覆盖;
    - 时段**不建模午休**, 也不支持跨夜班(`end` 须晚于 `begin`)。

    :param day: 当地日期
    :param iso_code: 地区码; 空串走兜底双休, 时区取 `UTC`
    :param begin: 上班钟点; 缺省取 `DEFAULT_WORK_BEGIN`
    :param end: 下班钟点; 缺省取 `DEFAULT_WORK_END`
    :return: 工作时段; 当天不上班时为 `None`
    :raises ValueError: `end` 不晚于 `begin`, 或地区码未收录
    """
    if is_workday(day, iso_code) is not True:
        return None                            # 不上班的日子没有"几点上班"这回事
    work_begin = DEFAULT_WORK_BEGIN if begin is None else begin
    work_end = DEFAULT_WORK_END if end is None else end
    if work_end <= work_begin:
        raise ValueError(f"下班时刻须晚于上班时刻: "
                         f"{work_begin:%H:%M:%S} -> {work_end:%H:%M:%S}(跨夜班不在本模块口径内)")
    zone = ZoneInfo(timezone_of(iso_code))
    return WorkSpan(datetime.combine(day, work_begin, tzinfo=zone),
                    datetime.combine(day, work_end, tzinfo=zone))


def is_work_time(moment: datetime, iso_code: str = "",
                 begin: time | None = None,
                 end: time | None = None) -> bool | None:
    """某时刻**在不在工作时间内**: `True` / `False`; 当天不上班 -> `None`。

    与 `is_workday` 是两个问题: 那边答"这天上班吗", 这边答"这个点上班吗"。不上班的日子
    (休息日 / 不确定 / 不在范围)**没有**"在不在工作时间"这回事, 一律 `None` —— `False`
    只留给"这天上班, 但这个点不在时段内"。

    :param moment: 待判定的时刻; 裸时刻按该地区时区解释
    :param iso_code: 地区码; 空串走兜底双休
    :param begin: 上班钟点; 缺省取 `DEFAULT_WORK_BEGIN`
    :param end: 下班钟点; 缺省取 `DEFAULT_WORK_END`
    :return: 在时段内为真、上班但不在时段内为假、当天不上班为 `None`
    :raises ValueError: `end` 不晚于 `begin`, 或地区码未收录
    """
    zone = ZoneInfo(timezone_of(iso_code))
    if moment.tzinfo is None:                      # 裸时刻按该地区时区解释
        moment = moment.replace(tzinfo=zone)
    day = moment.astimezone(zone).date()
    span = work_hours(day, iso_code, begin=begin, end=end)
    if span is None:
        return None
    return moment in span


# ---------- Time Range (当天时间区间) ----------

_MINUTES_PER_DAY = 24 * 60
"""一天的分钟数(1440)"""


def _parse_time(text: str) -> time:
    """`HH:MM[:SS]` -> `datetime.time`

    :param text: 钟点文本
    :return: 解析出的钟点
    :raises ValueError: 文本不是合法钟点
    """
    try:
        return time.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"非法的时间: {text!r}") from exc


@dataclass
class TimeRange(Generic[T]):
    """当天的一个**时间区间** + 该区间的状态: `"09:30:00 ~ 11:30:00"`(`~` 或 `-` 分隔)。

    与 `WorkSpan` 是两层(见文件头): 本类的 `begin` / `end` 是**钟点**(不含日期,
    每天复用), 用来把一天切成若干段并各自挂一个状态; `WorkSpan` 才是**某一天**的时段。

    区间**左闭右开** `[begin, end)`: `end` 那一刻不属于本区间。

    `status` 是泛型: 使用方赋什么它就是什么(交易域挂 `TimeStatus`, 别的域挂别的),
    本模块只做"落在区间内就把它交还给你", **不解释**含义。

    钟面: `begin` / `end` 是该地区墙钟的钟点, 不依赖运行机器时区。
    """
    begin: time
    end: time
    status: T
    iso_code: str

    def __init__(self, time_range: str, status: T, iso_code: str = ""):
        """**建区间**: 解析 `begin ~ end` 文本, 两端顺序颠倒时自动对调

        :param time_range: `HH:MM:SS ~ HH:MM:SS`(`~` 或 `-` 分隔)
        :param status: 该区间的状态(本模块不解释)
        :param iso_code: 区间钟点所属的地区(只用于取当前钟点时的时区)
        :raises ValueError: 文本不是两个钟点
        """
        self.status = status
        self.iso_code = iso_code
        parts = re.split(r"[~-]\s*", time_range.strip())
        if len(parts) != 2:
            raise ValueError(f"非法的时间格式: {time_range}")
        self.begin = _parse_time(parts[0].strip())
        self.end = _parse_time(parts[1].strip())
        if self.begin > self.end:                  # 时间排序
            self.begin, self.end = self.end, self.begin

    def _moment(self, moment: time | datetime | str = "") -> time:
        """入参归一为**钟点**(与 begin / end 同钟面, 否则无从比较)。

        空串(缺省)取"当前钟点": 按 `iso_code` 的时区读数。

        :param moment: `HH:MM:SS` / `datetime.time` / `datetime.datetime`; 缺省取当前钟点
        :return: 归一后的钟点
        """
        if isinstance(moment, datetime):
            if moment.tzinfo is None:              # 裸时刻按该地区时区解释
                moment = moment.replace(tzinfo=ZoneInfo(timezone_of(self.iso_code)))
            return moment.astimezone(ZoneInfo(timezone_of(self.iso_code))).time()
        if isinstance(moment, time):
            return moment
        if isinstance(moment, str) and moment.strip():
            return _parse_time(moment.strip())
        return datetime.now(ZoneInfo(timezone_of(self.iso_code))).time()

    def in_range(self, moment: time | datetime | str = "") -> T | None:
        """是否在本区间: 在 -> 该区间的 `status`; 不在 -> `None`

        :param moment: `HH:MM:SS` / `datetime.time` / `datetime.datetime`; 缺省取当前钟点
        :return: 落在本区间时返回 `status`, 否则 `None`
        """
        if self.begin <= self._moment(moment) < self.end:   # 左闭右开
            return self.status
        return None

    def is_valid(self) -> bool:
        """时段是否有效: 两端都非午夜(零点边界不算有效)

        :return: 两端都不为零点时为真
        """
        return self.begin != time(0) and self.end != time(0)

    def is_session_pre(self, moment: time | datetime | str = "") -> bool:
        """是否早于本区间(沿用会话用语的"盘前")

        :param moment: `HH:MM:SS` / `datetime.time` / `datetime.datetime`; 缺省取当前钟点
        :return: 早于 `begin` 为真
        """
        return self._moment(moment) < self.begin

    def is_session_post(self, moment: time | datetime | str = "") -> bool:
        """是否不早于 `end`(右开区间, 故 `>= end` 即"盘后")

        :param moment: `HH:MM:SS` / `datetime.time` / `datetime.datetime`; 缺省取当前钟点
        :return: 不早于 `end` 为真
        """
        return self._moment(moment) >= self.end

    def get_duration_minutes(self) -> int:
        """区间总时长(分钟); 反向边界已排序, 跨零点按跨天算(22:00~02:00 -> 240)

        :return: 时长(分钟)
        """
        start = self.begin.hour * 60 + self.begin.minute
        end = self.end.hour * 60 + self.end.minute
        if end > start:
            return end - start
        return (_MINUTES_PER_DAY - start) + end

    def get_elapsed_minutes(self, current: time | datetime | str = "") -> int:
        """区间已经开始多少分钟(未开始 -> 0; 过 `end` 按 `end` 计)

        :param current: `HH:MM:SS` / `datetime.time` / `datetime.datetime`; 缺省取当前钟点
        :return: 已走过的分钟数
        """
        moment = self._moment(current)
        end = min(self.end, moment)
        start = min(self.begin, end)
        start_minutes = start.hour * 60 + start.minute
        end_minutes = end.hour * 60 + end.minute
        return max(end_minutes - start_minutes, 0)
