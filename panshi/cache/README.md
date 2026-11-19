# cache：按 cron 触发点过期的缓存

缓存失效条件不是容量，而是 cron 触发点：**写入时刻之后的下一个触发点失效，下一次读取重算**。
Python 是 spec、Rust 是生产实现；语义对照、依赖与状态见 [cache.md](cache.md)。

**收什么**：进程内按键缓存 + 按自然时间换批的通用能力。
**不收什么**：取数与行情落盘（`mpr.base.cache`）、持久化 / 分布式缓存、跨进程共享。

```python
from panshi.cache import cron_cache

@cron_cache("0 9 * * 1-5", tz="Asia/Shanghai")   # 工作日 09:00 换一批
def open_quotes() -> dict:
    ...
```

```rust
use panshi::cache::{cron::CronSchedule, store::CronCache};
use chrono_tz::Tz;

let schedule = CronSchedule::parse("0 9 * * 1-5", Tz::Asia__Shanghai)?;
let cache = CronCache::new(schedule, Some(128));
let quotes = cache.get_or_insert_with("SSE", || fetch_open_quotes("SSE"));
```

也可以直接用属性宏（只支持非泛型、同步函数）：

```rust
use panshi_macros::cron_cache;

#[cron_cache("0 9 * * 1-5", tz = "Asia/Shanghai", maxsize = 128)]
fn open_quotes() -> Vec<String> { ... }
```

过期条目**读时失效**，不做后台清扫；键会膨胀或返回值较大时，用 `purge_expired()` 手动退还内存
（Python 与 Rust 同名，返回删除条数）。

## 文件

| 文件 | 职责 |
| --- | --- |
| `__init__.py` | Python 门脸：只曝光 `cron_cache` |
| [cron.py](cron.py) | Python：5 段 cron 的解析、校验与下一次触发点 |
| [store.py](store.py) | Python：缓存装饰器、LRU 淘汰与统计 |
| [cron_test.py](cron_test.py) | 触发点与非法表达式用例，`python -m panshi.cache.cron_test` |
| [store_test.py](store_test.py) | 失效、淘汰与计数用例，`python -m panshi.cache.store_test` |
| [mod.rs](mod.rs) | Rust 模块声明，只挂 `cron` / `store` / `lru` |
| [cron.rs](cron.rs) | Rust：`CronSchedule` / `CronError` |
| [lru.rs](lru.rs) | Rust：`LeastRecentlyUsed` —— 容量与最近使用淘汰，供 `store` 消费 |
| [store.rs](store.rs) | Rust：`CronCache` / `CacheInfo` |
| [cache.md](cache.md) | 模块文档：路线图、跨语言功能清单、依赖、测试、TODO |

**公开路径**：Python 门脸只导出 `panshi.cache.cron_cache`；表达式对象在 `panshi.cache.cron.CronSchedule`，
统计类型在 `panshi.cache.store.CacheInfo`。Rust 侧不做再导出，公开路径即语义路径
（`panshi::cache::cron::CronSchedule`、`panshi::cache::store::CronCache`），见 CONTRIBUTING §4.3。

## 上下游

- **上游**：Rust 侧依赖 `jiff` 与 tzdb 引导的 `ureq` / `serde_json` / `zip` / `sha2`（理由见
  [cache.md](cache.md) 与 [../data/zone.md](../data/zone.md) 的依赖段）；属性宏在仓库根的
  `crates/macros/`（`panshi-macros`），只在编译期使用；Python 侧用标准库 `zoneinfo` 读同一份自建 tzdb。
- **下游**：取数侧按"整点 / 开盘前 / 每周"节奏换批的调用方。

## 约定

命名、目录布局、文档同批、编码与行尾见 [CONTRIBUTING.md](../../CONTRIBUTING.md)。改动语义时两侧
同批落地并更新 [cache.md](cache.md)；临时脚本放仓库根 `temp/`，层级复刻源码结构（§3.5）。
