# #19 特性[panshi]:按 cron 表达式过期的缓存装饰器

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-10-31T12:01:02+01:00 |
| 关闭 | 2026-10-31T12:18:03+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/19 |

## 正文

## 背景（为什么要有它）

取数与重计算的缓存目前只有 `functools.lru_cache` 一种口径：要么永不过期，要么靠手工 `cache_clear()`。
金融数据需要的是**按自然时间边界失效**——整点换一批、每日开盘前重取、每周一刷新一次，这类节奏用
TTL 秒数表达既别扭又容易错（跨天、跨周、跨月都算不准）。

## 需求（要什么）

1. 提供装饰器 `cron_cache(expr, *, maxsize=128, tz=None, debug_clock=None)`，API 形态与
   `functools.lru_cache` 对齐：`cache_clear()`、`cache_info()`、`cache_parameters()`、`__wrapped__`；
2. 过期口径：缓存在"缓存时刻之后的下一个 cron 触发点"失效，下一次读取即重新调用被装饰函数；
3. cron 使用标准 5 段（分 时 日 月 周），支持 `*`、`a`、`a-b`、`*/n`、`a-b/n`、`a/n` 与逗号列表；
   不给秒级字段，不支持 `@daily` 这类别名；
4. 日与周同时受限时按 Vixie cron 的 OR 语义；`0` 与 `7` 都表示周日；
5. 时区口径显式：`tz` 接受 `ZoneInfo` 名或 `tzinfo`，缺省 UTC；表达式按该时区的墙钟解释；
6. 线程安全：命中判断与写入加锁；同一键的并发首算允许重复计算；
7. 异常不缓存；`maxsize=None` 表示不限制，正整数按 LRU 淘汰；
8. 非法表达式在构造时抛 `ValueError`，消息指明哪一段、为什么。

## 不在本次范围

- Rust 侧实现（按 §2.2 先 Python spec，Rust 待后续逐项对齐）；
- 秒级 cron、`@daily` 等别名、`L` / `W` / `#` 这类扩展语法；
- 跨 DST 缺口/重叠的精细处理（按墙钟匹配，缺口顺延到下一条命中，文档写明）。

## 验收（怎么算做完）

- `python -m panshi.cache_test` 通过，覆盖：触发点计算（整点、每日、工作日、月末、闰日、跨年）、
  dom/dow 的 OR 语义、非法表达式；
- 缓存行为用例覆盖：命中、跨触发点重算、按键隔离、LRU 淘汰、异常不入缓存、`cache_clear` 与计数；
- `python -m ruff check panshi/cache.py panshi/cache_test.py` 通过；
- `panshi/README.md` 记录模块定位、用法与失效口径。

## 评论（1）

### 1. 2026-10-31T12:11:39+01:00 · wangfeng

Rust 侧已落地（5e38bc3）：panshi/cache/mod.rs 提供 CronSchedule 与 CronCache，引入 chrono/chrono-tz，cargo test --lib 8 项与 Python 用例共用同一批边界样本。模块文档见 panshi/cache/cache.md。
