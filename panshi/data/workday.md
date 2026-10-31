# 工作日规则与日内时间区间（workday）

## ① 功能语义

本模块回答"按作息规则这天是否上班"和"是否处在工作时段"，并提供不解释业务状态的泛型
日内 `TimeRange`。**工作日不是开市日**：不处理法定节假日、调休或交易所特殊安排，
不下载日历，不执行调度。

### 规则与失败约定

- 默认 `Region.GLB`：自 1970-01-01 起周六、周日休息；此前返回不确定。
- `Region.CN`：单休 → 大小周 → 双休，边界依次为 1994-03-01、1995-05-01；
  已登记规则之前的日期不推导。
- `Region.US`：历史规则渐进，部分年代是否休息取决于行业；
  `is_workday` 的结果是 `True` / `False` / `None`，不将未知冒充工作日。
- 显式传未支持地区报错，不拿 GLB 默认值冒充属地规则。
- `EU` / `HK` / `UEMOA` / `DJ` / `SL` 采用当地周六、周日休息的日历生成约定，
  `rest_basis="calendar_convention"`，**不是对属地制度或历史的认定**，也不设年份截断。
- 日期使用 `mopr.base.Timestamp`；按地区 IANA 时区提取当地日期，
  不用机器本地日期，也不在 DST 日期运算中硬加固定 24 小时。

### 公开 API

| API | 返回口径 |
| --- | --- |
| `classify_day(dt, region=Region.GLB)` | `DayRecord`：日期、地区、是否工作日、依据、确定性与备注 |
| `is_workday(dt, region=Region.GLB)` | `bool \| None` |
| `date_range(start, end, region=Region.GLB)` | 包含两端的逐日生成器 |
| `workdays(start, end, region=Region.GLB)` | 升序 `YYYY-MM-DD` 字符串列表；仅收明确工作日 |
| `work_hours(day, region=Region.GLB, begin=None, end=None)` | `WorkSpan \| None` |
| `is_work_time(moment, region=Region.GLB, begin=None, end=None)` | `bool \| None`；不上班的日期无工作时段 |
| `TimeRange(text, status, reg=Region.CN)` | 每日复用的纯钟点区间 |

`EPOCH`、`DEFAULT_WORK_BEGIN`、`DEFAULT_WORK_END` 分别是 GLB 起始日、默认 09:00、18:00；
后两者是日内毫秒偏移而非绝对日期。

`WorkSpan` 是某一天的绝对工作时间段，支持包含判断和文本输出；自定义钟点必须在
`[0, 86_400_000)`，结束须晚于开始，不支持跨夜班或自动午休。无工作时段返回 `None`，
非法入参明确报错。

`TimeRange` 接受 `HH:MM:SS ~ HH:MM:SS` 或 `-` 分隔，反向边界自动排序，不是跨午夜语义。
区间**左闭右开**；匹配时返回调用方赋予的 `status`，否则返回 `None`。
`is_session_pre` 为早于开始，`is_session_post` 为不早于结束；
`get_duration_minutes` 与 `get_elapsed_minutes` 的单位为分钟。
接受钟点字符串或 `Timestamp.parse_time()` 的纯偏移，拒绝绝对时刻；
空字符串按 `reg.timezone` 取当前钟点。`is_valid()` 沿用两端非零判据，
午夜为零的边界不会被判为有效。

### 与周末、节假日的分工

- **周末**（[weekend.py](weekend.py)）：某地区**当前**一周里哪几天休息，只有数据与枚举；
- **节假日**（[holiday_rules.py](holiday_rules.py) + [trading_calendar.py](trading_calendar.py)）：
  法定节假日与补假口径；
- **本模块**：按作息判"这天是否上班"，**含历史分段**（CN 的单休 / 大小周 / 双休）。

三者都不互相调用，交易日 = 工作日 − 法定节假日 − 周末，由调用方合成。

## ② 实现

- 单文件实现：[workday.py](workday.py)，模块路径 `panshi.data.workday`；
- 依赖：`mopr.base.Region` / `mopr.base.Timestamp`（地区与时区、全仓统一时间口径）；
- 无第三方依赖，不读文件、不联网、不取当前时间以外的环境状态。

## ③ 测试

当前仓库未附单元测试。mopr 侧的 `workday_test.py` 覆盖 GLB / CN / US 规则、历史边界、
未知地区、三态工作日、默认与自定义工作时间、纯偏移防御、区间边界和分钟计数，
迁移时可按需取用。

测试应隔离时钟与临时文件，不通过真实联网来证明纯规则正确性。

## ④ 边界与 TODO

- 核实 `EU` / `HK` / `UEMOA` / `DJ` / `SL` 属地制度来源及历史适用年代；
  当前双休约定不是制度史认定。
- `CN` 1994-03-01 ~ 1995-04-30 的大小周以 1994-03-05 为锚点按周交替，
  各省市实际执行有出入，锚点若与事实不符需按事实数据校正。
- `US` 1926 ~ 1940 段按"行业相关"给出 `None`，不替调用方猜；
  若下游需要确定值，应由业务方指定依据。
- Rust 侧 `panshi` 尚未实现对应模块，语义以本 Python 实现为准。
- 暂无覆盖率阈值与规则查询基准，不以用例数量等同覆盖率。
