# panshi-macros

`panshi` 的过程宏 crate，只提供 `#[cron_cache]`。

```rust
use panshi_macros::cron_cache;

#[cron_cache("0 9 * * 1-5", tz = "Asia/Shanghai", maxsize = 128)]
fn open_quotes() -> Vec<String> {
    ...
}
```

## 参数

| 参数 | 必填 | 说明 |
| --- | --- | --- |
| 表达式（位置参数） | 是 | 5 段 cron（分 时 日 月 周），规则见 `panshi/cache/cron.rs` |
| `tz = "Asia/Shanghai"` | 否 | 表达式所在时区，缺省 `"UTC"` |
| `maxsize = 128` | 否 | 条目上限，`0` 只透传；缺省 128，超出按 LRU 淘汰 |
| `debug_clock = path` | 否 | 调试 / 用例注入的时钟，签名 `fn() -> chrono::DateTime<chrono::Utc>` |

## 展开结果

原函数改名为 `__cron_cache_<name>`，同名包装函数持有一个
`OnceLock<CronCache<(参数类型...,), 返回类型>>`；失效口径与函数形态的 `panshi::cache::cron_cache`
完全一致 —— 写入时刻之后的下一个触发点失效。

## 编译期约束

- 只支持**非泛型、同步的自由函数**；`async fn`、泛型、带接收者的方法直接报错；
- 参数必须是简单标识符，类型需 owned 且实现 `Hash + Eq + Clone`（引用无法放进静态缓存）；
- 返回值需 `Clone` 且为具名类型（`impl Trait` 不能作为静态缓存的取值类型）。

语义与边界见 [`panshi/cache/cache.md`](../../panshi/cache/cache.md)。

## 维护接口

属性宏只暴露调用本身；`stats()` / `clear()` / `purge_expired()` 这些维护接口在显式
`CronCache` 形态上，宏不生成访问器。需要统计或主动清过期时，用 `CronCache` 对象自己持有缓存。
