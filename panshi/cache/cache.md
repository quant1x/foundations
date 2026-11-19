# cache：按 cron 表达式过期的缓存

一句话定位：**按自然时间边界失效的按键缓存**。Python 是 spec，Rust 是生产实现，两侧同名同语义。
边界：只做进程内缓存与 cron 触发点计算，不管取数、落盘与跨进程共享。

## 1. 路线图

| 语言 | 角色 | 载体 | 状态 |
| --- | --- | --- | --- |
| Python | spec | `panshi/cache/cron.py` + `store.py`（门脸 `__init__.py`） | 已落地 |
| Rust | 生产 | `panshi/cache/cron.rs` + `store.rs` + `lru.rs`（`mod.rs` 只声明模块） | 已落地 |
| Rust 宏 | 生产 | `crates/macros/`（`panshi-macros`，过程宏） | 已落地 |

下一个里程碑：泛型函数与 `async fn` 的宏支持（目前编译期直接报错）。

## 2. 功能清单

**两侧必须一致的口径**（先写死，再逐行对照）：

- 失效 = **写入时刻之后的下一个触发点**，严格晚于写入时刻；同一分钟内重复读取命中；
- cron 5 段（分 时 日 月 周），`0` 与 `7` 都是周日，日与周同时受限时取"或"；
- 非法与永不成立的表达式在构造时失败，不静默降级；
- `maxsize`：`None` 不限、`0` 只透传、正整数按 LRU 淘汰；
- 过期条目**读时失效**，不做后台清扫；`purge_expired()` 供"返回值大或键会膨胀"的调用方手动退还内存；
- 计算失败不写缓存；同一键的并发首算可能各算一次。

| 功能 | python | rust | 状态 |
| --- | --- | --- | --- |
| 表达式解析与校验 | `CronSchedule(expr, tz=)` | `CronSchedule::parse(expr, tz)` | 已落地 |
| 下一次触发点 | `next_after(moment)` | `next_after` / `next_after_utc` | 已落地 |
| 命中判断 | `matches(moment)` | `matches(moment)` | 已落地 |
| 按键缓存（函数形态） | `cron_cache(expr, maxsize=, tz=, debug_clock=)` | `CronCache::new` / `with_clock` + `get_or_insert_with` | 已落地 |
| 按键缓存（装饰形态） | `@cron_cache(...)` | `#[cron_cache("...", tz = "...", maxsize = N)]` | 已落地（非泛型、同步） |
| 统计 | `cache_info()` | `stats()` | 已落地 |
| 清空 | `cache_clear()` | `clear()` | 已落地 |
| 清理过期条目 | `purge_expired()` | `purge_expired()` | 已落地 |
| 参数快照 | `cache_parameters()` | `schedule()` / `maxsize()` | 部分落地（返回形态不同） |

**公开路径**：Python 门脸只导出 `panshi.cache.cron_cache`；`CronSchedule` 在 `panshi.cache.cron`，
`CacheInfo` 在 `panshi.cache.store`。Rust 不做再导出，路径即 `panshi::cache::cron::CronSchedule`
与 `panshi::cache::store::CronCache`；属性宏在 `panshi_macros::cron_cache`。

语言特性导致的差异（已接受，不算语义分叉）：

- **返回值**：Rust 的 `Mutex` 内不能借出，`V` 需 `Clone`（或调用方自行包 `Arc`）；Python 直接返回对象。
- **键**：Rust 需 `Hash + Eq + Clone`；Python 接受任意可哈希的参数元组。
- **失败语义**：Python 抛异常；Rust 没有异常，计算失败由调用方编码进 `V`（如 `Result`），panic 时只保证不写缓存。
- **LRU 的载体**：Python 用 `OrderedDict`（`move_to_end` / `popitem(last=False)` 直接表达）；
  Rust 标准库没有有序哈希表，单独成 `lru.rs` 的 `LeastRecentlyUsed`（`get_mut` / `insert` /
  `retain` / `clear` / `len`），`store` 只消费它，不自己维护顺序。
- **宏的适用范围**：`#[cron_cache]` 只支持非泛型、同步的自由函数；参数需 owned 且 `Hash + Eq + Clone`，
  返回值需 `Clone`。泛型、`async fn`、方法、引用参数都在编译期报错。
- **DST**：Rust 用 `LocalResult`，缺口里的墙钟时刻直接跳过；Python 按墙钟构造，由调用方取舍。
- **时钟注入**：Python 的 `debug_clock` 可返回任意时区；Rust 的 `with_clock` 只收 UTC。

## 3. 依赖

- **出向**：Rust 侧 `chrono`（日期运算与 UTC 时钟）与 `chrono-tz`（IANA 时区库）。
  理由：标准库没有日历类型，也没有时区数据库；cron 的"下一天 / 下月 / 闰日"和命名时区
  （如 `Asia/Shanghai`）无法在不引入第三方库的前提下可靠实现。Python 侧用标准库 `zoneinfo`
  读自建 tzdb（见 [data/zone.md](../data/zone.md)）；Rust 侧仍是 chrono-tz 自带的 2025b，
  两侧版本尚未对齐，见 TODO。
- **过程宏**：`panshi-macros` 依赖 `syn` / `quote` / `proc-macro2`，只在编译期使用，不进运行时。
- **入向**：暂无其它模块依赖本模块。

## 4. 测试

- Python：`python -m panshi.cache.cron_test`（21 项）+ `python -m panshi.cache.store_test`（17 项）；
- Rust：`cargo test --workspace`（16 项：`cron` 5 项、`lru` 3 项、`store` 5 项、宏 3 项）；
- 两侧使用**同一批边界样本**，期望值由 Python 侧给出（§7.3）：整点、每日、工作日、月末、闰日、
  跨年；日与周的 OR；周日 `0` / `7`；6 类非法输入；命中与跨点重算；LRU 淘汰；`maxsize=0`；计数；清空；
  过期清扫不影响未过期条目。
- 未覆盖：DST 缺口的跨语言逐值对比、并发压力测试。

## 5. TODO

- Rust 侧换掉 `chrono` / `chrono-tz`（chrono 已被 RUSTSEC-2026-0543 标为 unmaintained），
  改用 jiff 并接同一份 tzdb 缓存，#105。
- Rust 的 LRU 淘汰是线性找最久未使用（`maxsize` 缺省 128，足够）；上限放大后再换 O(1) 结构。
- 宏不支持泛型函数与 `async fn`：泛型的每个单态化都需要独立静态缓存，`async` 需要额外生成 wrapper；
  两者目前都在编译期直接报错。
- 两侧 `maxsize` 之外的淘汰策略（如按权重）暂不需要。
