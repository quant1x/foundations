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
use quant1x_foundations::panshi::cache::{CronCache, CronSchedule};
use chrono_tz::Tz;

let schedule = CronSchedule::parse("0 9 * * 1-5", Tz::Asia__Shanghai)?;
let cache = CronCache::new(schedule, Some(128));
let quotes = cache.get_or_insert_with("SSE", || fetch_open_quotes("SSE"));
```

## 文件

| 文件 | 职责 |
| --- | --- |
| `__init__.py` | Python 门脸：只曝光 `cron_cache` / `CronSchedule` / `CacheInfo` |
| [_api.py](_api.py) | Python 实现：cron 解析、触发点、LRU 与统计 |
| [_api_test.py](_api_test.py) | Python 用例，`python -m panshi.cache._api_test` |
| [mod.rs](mod.rs) | Rust 实现：`CronSchedule` / `CronCache` / `CacheInfo` |
| [cache.md](cache.md) | 模块文档：路线图、跨语言功能清单、依赖、测试、TODO |

## 上下游

- **上游**：Rust 侧依赖 `chrono` 与 `chrono-tz`（理由见 [cache.md](cache.md) 的依赖段）；
  Python 侧只用标准库 `zoneinfo`。
- **下游**：取数侧按"整点 / 开盘前 / 每周"节奏换批的调用方。

## 约定

命名、目录布局、文档同批、编码与行尾见 [CONTRIBUTING.md](../../CONTRIBUTING.md)。改动语义时两侧
同批落地并更新 [cache.md](cache.md)；临时脚本放仓库根 `temp/`，层级复刻源码结构（§3.5）。
