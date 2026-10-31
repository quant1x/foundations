# panshi（磐石）

数据域基础设施：把"同一份数据在不同语言、不同服务里必须算出同一个结果"的口径钉成契约。
Python 是 spec，Rust 是生产实现，两侧同名模块、跑同一批用例（[CONTRIBUTING.md](../CONTRIBUTING.md) §2.2）。

**收什么**：与业务无关的数据口径（日历、交易日、节假日、地区码、时区），以及支撑这些契约的通用小工具。
**不收什么**：取数与行情落盘（`mpr.base.cache`）、策略与因子（`mpr.core`）、会计与账套（`labs.sta`）。

## 文件

| 文件 | 职责 |
| --- | --- |
| [cache.py](cache.py) | 按 cron 表达式过期的缓存装饰器：`cron_cache` / `CronSchedule` |
| `data/` | 数据域契约：日历、交易日历、节假日、地区码与银行名录，见 [data/README.md](data/README.md) |
| `tool/` | 命令行工具：工单（`tool/git/issue`）与发布（`tool/publish`），各自有 README |
| `mod.rs` | Rust 侧模块骨架，语义以 Python 实现为准 |

## cache：按 cron 触发点过期

`functools.lru_cache` 只认容量，换一批数据只能手工 `cache_clear()`。`cron_cache` 把失效条件换成 cron
触发点：**缓存在写入时刻之后的下一个触发点失效，之后第一次读取即重新调用被装饰函数**。

```python
from panshi.cache import cron_cache

@cron_cache("0 9 * * 1-5", tz="Asia/Shanghai")   # 工作日 09:00 换一批
def open_quotes() -> dict:
    ...

open_quotes()   # 未命中, 调用一次
open_quotes()   # 下一个 09:00 之前命中
```

口径与边界：

- **API 与 `lru_cache` 对齐**：`cache_clear()`、`cache_info()`（hits / misses / maxsize / currsize）、
  `cache_parameters()`、`__wrapped__`；差异只有两条 —— 失效条件是 cron 触发点、键不区分 `typed`。
- **语法**：标准 5 段（分 时 日 月 周），支持 `*`、`a`、`a-b`、`*/n`、`a-b/n`、`a/n` 与逗号列表；
  没有秒级字段，也不认 `@daily` 这类别名。
- **周字段**：`0` 与 `7` 都是周日；日与周**同时**受限时按 Vixie cron 的 OR 语义。
- **时区**：`tz` 接受 `ZoneInfo` 名或 `tzinfo`，缺省 UTC；表达式按该时区的墙钟解释，跨 DST 缺口不做特殊处理。
- **容量**：`maxsize` 缺省 128，按 LRU 淘汰；`None` 不限制；`0` 只透传、不缓存。
- **并发与异常**：命中判断与写入在同一把锁内，同键并发首算可能各算一次；被装饰函数抛异常时不入缓存。
- **可触发性**：段数、越界、区间反向、步长非法、永不成立（如 `0 0 30 2 *`）都在构造时抛 `ValueError`。

**状态**：Python 已落地（[cache_test.py](cache_test.py) 覆盖触发点计算、非法表达式、命中与重算、LRU
淘汰、异常不入缓存）。Rust 侧未落地；秒级 cron、`@alias` 与 `L` / `W` / `#` 扩展语法均不支持。

## 约定

命名、目录布局、文档同批、编码与行尾见 [CONTRIBUTING.md](../CONTRIBUTING.md)；临时脚本与探针放仓库根
`temp/`，层级复刻源码结构，不入库（§3.5）。
