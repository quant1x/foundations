# data：数据域基础设施

把跨服务必须对齐的数据口径做成**契约**：日历类型、交易日、节假日、地区码与时区。凡是"同一份数据
在不同语言、不同服务里必须算出同一个结果"的部分，都落在这一层。

**收什么**：与业务无关的数据口径（一个日期承担哪些角色、哪天不开市、某地区对应哪个 ISO 码与时区）。
**不收什么**：取数与行情缓存（`mpr.base.cache`）、策略与因子（`labs.misc`）、会计与账套（`labs.sta`）。

## 文件

| 文件 | 职责 |
| --- | --- |
| [calendar.py](calendar.py) | 日历契约：`CalendarType` / `HolidayMask` 两个位掩码、`Calendar` 抽象基类、`MarketCalendar` 预计算实现与 `registry` |
| [weekend.py](weekend.py) | 每周休息日：`Weekend(iso)` 给出该地区的作息, `dates(start, end)` 枚举区间内的周末日 |
| [workday.py](workday.py) | 工作日规则：按 ISO 码与历史分段判“这天上班吗”, 另含工作时段 `WorkSpan` 与日内区间 `TimeRange`；口径见 [workday.md](workday.md) |
| [holiday_rules.py](holiday_rules.py) | 节假日与作息规则表：**只有数据**, 各地区“名字 → 休市掩码”映射、取名单的分类 / 语言 / subdivision、补假口径、每周休息日 |
| [trading_calendar.py](trading_calendar.py) | 按规则推导的日历：**只有功能**, `holidays` 库出清单 → 查 `holiday_rules` 得掩码 → 剔休息日 → `TradingCalendar` |
| [calendar_zone.py](calendar_zone.py) | 地区码表：rili.pro 的 `regionCode` ↔ ISO 3166-1 alpha-2 ↔ 中英文名，只是码表，不含判定逻辑 |
| [zone.py](zone.py) | 时区契约：全量 tzdb 的访问（按名加载、偏移与缩写、规则变化时刻、墙钟类型与换算、`zones` / `contains`），以及不读盘的 `load_posix`；口径见 [zone.md](zone.md) |
| [region.py](region.py) | 地区码 → 时区：**业务默认映射**，表外返回 `UTC`；基础设施不参与这个对应 |
| [tzdb.py](tzdb.py) | tzdb 引导（实现模块，不作为公开 API）：缓存目录、每日探测、下载 wheel、摘要校验与原子换目录；与 `tzdb.rs` 同名同职 |
| [tzif.py](tzif.py) | TZif 读取（实现模块）：字节 → `Tzif`（同时是 `datetime.tzinfo`），按 RFC 8536 解析 v1–v4 与 POSIX 尾部；与 `tzif.h` / `tzif.zig` 同名同职 |
| `__init__.py` | 包标记（空文件） |

## 子目录

| 目录 | 内容 | 入口 |
| --- | --- | --- |
| `holiday/` | 节假日模块：取数实现（`_api.py`）、门脸（`__init__.py`）与各地区口径明细 | [holiday/README.md](holiday/README.md) |
| `banks/` | 各地区的商业银行名录与汇率页清单 | [banks/README.md](banks/README.md) |

## 上下游

- **上游**：`mopr.base.Region`（地区与时区）、`holidays` 库（节假日清单）、rili.pro / CFETS（离线核对）、
  PyPI `tzdata` wheel（时区规则，首次使用时下载到 `~/.quant1x/meta/tzdb`）。
- **下游**：调用方经 `closed_dates_of()` 取闭市日、经 `MarketCalendar` / `TradingCalendar` 取逐日角色；
  `panshi.cache.cron` 经 `zone.load()` 解析 cron 的时区名。
- **Rust / Go / C++ / Zig 侧**：`zone` / `tzdb` / `region` 均已落地（`zone.{rs,go,hpp,zig}`、
  `tzdb.{rs,go,hpp,zig}`、`tzif.{rs,go,hpp,zig}`、`region.{rs,go,hpp,zig}`），其中 Python / Rust / Go 的
  `tzif` 只做 parse（委托运行时），C++ 与 Zig 自解析；Zig 需调用方显式传缓存根。其余模块（工作日、交易日历）尚未迁入，语义一律以
  Python 为准（见 [CONTRIBUTING.md](../../CONTRIBUTING.md) §2.2）。

## 约定

- **一把钥匙**：规则表、`closed_dates_of()`、地图文档**一律以 ISO 3166-1 alpha-2 为键**，
  `Region` 只在入口转一次；货币码（如 `XOF`）不是地区码，不进键。
- **文档与代码同批**：改语义就同批改 `holiday/<地区>.md`；新增目录必带 `README.md`。
- **临时验证脚本放 `temp/`**，不入库（见 [CONTRIBUTING.md](../../CONTRIBUTING.md) §3.5）。
