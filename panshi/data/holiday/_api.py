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
  HTTP 200 + 业务码 1003** —— 它们不在 `calendar_zone._REGIONS` 里, 上游没有这些区域码。
  遇见一律按"没有数据"返回空列表, 不抛(不是传输层错误)。
"""

import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Dict, List
from zoneinfo import ZoneInfo

from ..zone import timezone_of

# 节假日 数据源: RILI.PRO
# https://rili.pro/api/holiday/getDatesList?regionCode=ghana&year=
HOLIDAY_API_URL = "https://rili.pro/api/holiday/getDatesList"

_TIMEOUT_SECONDS = 30
_USER_AGENT = "panshi (+https://codeberg.org/quant1x/foundations)"



@dataclass
class Holiday:
    """一条节假日 —— 上游(`RILI.PRO`)给的是**区间**而非单日

    `begin` 到 `end` 之间每一天都不开 —— 元旦是 01-01 到 01-03 三天。字段名与接口响应
    一一对应, 便于对照原始报文。

    `holiday_type` 是**可选的**: 上游有 34 个地区(含吉布提)整片不标类型, 此时它是 `None`,
    与"类型 0"不是一回事 —— 故此处用 `int | None` 原样留着, 不用 0 顶替。

    至于哪些类型算"不工作、不交易", 见本模块头部文档的第二节: 简言之休市集合是
    `{1, 2, 6, 7, 8, 9}` 外加 `None` 兜底, 排除 `{3, 4, 5}`。此处不替上层判定, 只把原始
    类型交给日历侧按场所口径处理 —— 因为 `1` 与 `2` 同名(都叫"公众假期")却分属两批地区,
    只认其一会漏掉加纳(`2`)或英国(`7`)这类。

    :param holiday_id: 上游的节假日 id
    :param name: 中文名
    :param name_en: 英文名
    :param holiday_type: 上游的类型码; 未标类型为 `None`
    :param type_name: 类型的中文名(与 `holiday_type` 不唯一对应)
    :param type_color: 上游给的类型配色
    :param begin: 区间起日, `YYYY-MM-DD`
    :param end: 区间止日(含), `YYYY-MM-DD`; 缺省时退化为单日
    :param comment: 上游备注
    """
    holiday_id: int = 0
    name: str = ""
    name_en: str = ""
    holiday_type: int | None = None
    type_name: str = ""
    type_color: str = ""
    begin: str = ""
    end: str = ""
    comment: str = ""

    def dates(self) -> List[str]:
        """把区间摊平成每一天的 `YYYY-MM-DD`。

        `end` 缺失时退化为单日, `end` 早于 `begin`(脏数据)返回空列表而不抛。

        :return: 升序的逐日日期; 无 `begin` 或区间非法时为空列表
        """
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


# ISO 3166-1 alpha-2 -> rili.pro 的 `regionCode`
#
# 以 ISO 码为键, 与规则表保持同一口径。`EU` / `UEMOA` 没有国别码, 但它们是上游认的
# 区域码, 照原样登记 —— 上游对这类地区答业务码 1003, 拿不到清单。
_RILI_REGION_CODE_MAP: Dict[str, str] = {
    "CN": "china",
    "HK": "hong-kong",
    "US": "usa",
    "GB": "united-kingdom",
    "EU": "eu",
    "SG": "singapore",
    "JP": "japan",
    "GH": "ghana",
    "DJ": "djibouti",
    "UEMOA": "uemoa",
    "SL": "sierra-leone",
}

def get_holidays(iso_code: str, year: int = 0) -> List[Holiday]:
    """取某地区某年的节假日, 返回 `Holiday` 列表(按 `begin` 升序)。

    要的是"哪几天不开", 用 `Holiday.dates()` 把每条摊平成逐日日期, 或 `dates_of()`
    一次拿整个地区的日期清单。

    :param iso_code: ISO 3166-1 alpha-2 地区码
    :param year: 年份; 不给或 `<= 0` 时取该地区当地的当年
    :return: 按起日升序的节假日列表; 地区取不到数据时为空列表
    :raises RuntimeError: 传输层失败(非 200)
    """
    region_code = _RILI_REGION_CODE_MAP.get(iso_code)
    if not region_code:
        return []
    if year <= 0:
        year = datetime.now(ZoneInfo(timezone_of(iso_code))).year
    query = urllib.parse.urlencode({"regionCode": region_code, "year": year})
    request = urllib.request.Request(
        f"{HOLIDAY_API_URL}?{query}",
        headers={"Accept": "application/json", "User-Agent": _USER_AGENT},
    )
    try:
        with urllib.request.urlopen(request, timeout=_TIMEOUT_SECONDS) as response:
            status = response.status
            body = response.read()
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"获取 {iso_code} 节假日失败: HTTP {exc.code}") from exc
    if status != 200:
        raise RuntimeError(f"获取 {iso_code} 节假日失败: HTTP {status}")
    raw = json.loads(body)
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


def dates_of(iso_code: str, year: int = 0) -> List[str]:
    """某地区某年放假的**每一天**: 各节假日区间摊平后排序去重, `YYYY-MM-DD`。

    落在周六日的日期照样保留 —— 这一刀由日历侧按场所口径切。

    :param iso_code: ISO 3166-1 alpha-2 地区码
    :param year: 年份; 不给或 `<= 0` 时取该地区当地的当年
    :return: 升序去重的日期清单
    :raises RuntimeError: 传输层失败(非 200)
    """
    days = set()
    for holiday in get_holidays(iso_code, year):
        days.update(holiday.dates())
    return sorted(days)


if __name__ == "__main__":
    import pprint
    pprint.pprint(dates_of("CN"))
    
