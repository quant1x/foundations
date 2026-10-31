# cache：按 cron 触发点过期的缓存

`functools.lru_cache` 只认容量，满了淘汰、平时不过期，换一批数据只能手工 `cache_clear()`。本模块把
失效条件换成 cron 触发点：**缓存在写入时刻之后的下一个触发点失效，之后第一次读取即重新调用被装饰函数**。

```python
from panshi.cache import cron_cache

@cron_cache("0 9 * * 1-5", tz="Asia/Shanghai")   # 工作日 09:00 换一批
def open_quotes() -> dict:
    ...

open_quotes()   # 未命中, 调用一次
open_quotes()   # 下一个 09:00 之前命中
```

## 文件

| 文件 | 职责 |
| --- | --- |
| `__init__.py` | 门脸：只曝光 `cron_cache` / `CronSchedule` / `CacheInfo` |
| [_api.py](_api.py) | 实现：cron 解析与触发点计算、缓存条目、LRU 淘汰与统计 |
| [_api_test.py](_api_test.py) | 用例，`python -m panshi.cache._api_test` |

## 口径与边界

- **API 与 `lru_cache` 对齐**：`cache_clear()`、`cache_info()`（hits / misses / maxsize / currsize）、
  `cache_parameters()`、`__wrapped__`；差异只有两条 —— 失效条件是 cron 触发点、键不区分 `typed`。
- **语法**：标准 5 段（分 时 日 月 周），支持 `*`、`a`、`a-b`、`*/n`、`a-b/n`、`a/n` 与逗号列表；
  没有秒级字段，也不认 `@daily` 这类别名。
- **周字段**：`0` 与 `7` 都是周日；日与周**同时**受限时按 Vixie cron 的 OR 语义。
- **时区**：`tz` 接受 `ZoneInfo` 名或 `tzinfo`，缺省 UTC；表达式按该时区的墙钟解释，跨 DST 缺口不做
  特殊处理 —— 不存在的墙钟时刻照常构造，由调用方按业务口径取舍。
- **容量**：`maxsize` 缺省 128，按 LRU 淘汰；`None` 不限制；`0` 只透传、不缓存。
- **并发与异常**：命中判断与写入在同一把锁内，同一键的并发首算可能各算一次；被装饰函数抛异常时不入缓存。
- **可触发性**：段数、越界、区间反向、步长非法、永不成立（如 `0 0 30 2 *`）都在构造时抛 `ValueError`。

## 状态

Python 已落地，用例覆盖触发点计算、非法表达式、命中与重算、LRU 淘汰、异常不入缓存与计数。Rust 侧未
落地（按 [CONTRIBUTING.md](../../CONTRIBUTING.md) §2.2，先 Python spec 再对齐）。秒级 cron、`@alias`、
`L` / `W` / `#` 这类扩展语法均不支持。
