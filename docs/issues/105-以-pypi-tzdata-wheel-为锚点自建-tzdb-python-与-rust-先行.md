# #105 特性[data.zone]:以 PyPI tzdata wheel 为锚点自建 tzdb，Python 与 Rust 先行

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-19T08:12:25+01:00 |
| 关闭 | 2026-11-19T08:54:38+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/105 |

## 正文

## 背景

时区数据目前有三个来源，跨语言对拍迟早分叉：

- Python 侧 `zoneinfo` 在 Windows 上 `TZPATH` 为空，实际用的是 PyPI `tzdata` 包；Linux 上用发行版的 `/usr/share/zoneinfo`；而 `tzdata` 并未写进 `pyproject.toml` 的运行时依赖（只有 pandas 这个可选依赖带入），最小安装下 `ZoneInfo(...)` 直接 `ZoneInfoNotFoundError`。
- Rust 侧 `chrono-tz 0.10.4` 编译期嵌入 `IANA_TZDB_VERSION = "2025b"`，与 Python 侧的 2026.6 已经不一致。
- chrono 已被 RUSTSEC-2026-0543 标记为 unmaintained，官方建议的替代是 jiff；chrono-tz 随之一并 soft-deprecated。

## 需求

**数据锚点**：PyPI `tzdata` wheel（内含 zic 编译好的 TZif，无需本机 zic）。所有语言独立实现引导，共用同一份磁盘缓存。**仓库不保存任何 TZif 字节**，测试样本在用例里现拼。

**契约（写进 `panshi/data/zone.md`，Python 为 spec）**

1. 缓存根：`$PANSHI_TZDB_DIR`，未设则 `<home>/.quant1x/meta/tzdb`。
2. 布局：`<root>/<wheel版本>/tzdata/zoneinfo/**`、`<root>/<wheel版本>/version`（哨兵，最后写）、`<root>/current`（一行版本号）、`<root>/checked`（一行日期）。
3. 探测：`GET https://pypi.org/pypi/tzdata/json`，取 `info.version`，跳过 yanked；不比 `current` 新则只写 `checked`。
4. 取包：同一响应 `urls` 中选 `py3-none-any` 的 wheel，取 `url` 与 `digests.sha256`。
5. 校验：先验 sha256 再解压，不符即丢弃。
6. 解压：只取 `tzdata/zoneinfo/` 前缀，拒绝 `..`、绝对路径与符号链接。
7. 落盘：解到 `<root>/<版本>.part`，写完 `version` 后整体 rename，再原子替换 `current`；旧版本留到下次成功更新。
8. 频次：`checked` 写着今天就跳过；失败也写。
9. 失败语义：刷新失败记日志并继续用旧数据；冷启动失败抛明确错误，不静默降级为 UTC。
10. 并发：`<root>/.lock` 以 O_CREAT|O_EXCL 抢锁，陈旧锁按 mtime 清理。

**Python**

- `zone.py` 增加 `load(name)` / `offset_at(name, ts)` / `classify_local(name, civil)` /
  `to_timestamp(name, civil)`；`timezone_of()` 语义不变，且不触发下载。
- `UTC` 与 `Etc/GMT±n` 由代码直接构造（`datetime.timezone.utc` / 固定偏移），不查库、不触发下载。
- 加载一律 `ZoneInfo.from_file`，不设 `TZPATH`，避免已安装 `tzdata` 包时缺键静默回退。
- `workday.py` / `trading_calendar.py` / `holiday/_api.py` / `cron.py` 的 `ZoneInfo(...)` 调用改为 `zone.load(...)`。

**Rust**

- 依赖：`chrono` + `chrono-tz` → `jiff`；新增 `ureq`(rustls)、`serde_json`、`zip`(deflate)、`sha2`。
- 引导逻辑与上述十条逐条一致；`jiff::tz::TimeZoneDatabase::from_dir` 指向缓存目录，`parse_tz` 从该数据库取 `TimeZone`，不用全局 db。
- 进程内初始化用过程宏（`#[cron_cache]` 默认 UTC 或 `OnceLock`）。
- 依赖理由写入 `panshi/cache/cache.md` 与 `panshi/data/zone.md` 的依赖段。

**文档**

- 新增 `panshi/data/zone.md`：五列对照 `python → rust → c++ → go → zig`，C++ / Go / Zig 标未落地；语义判据（键大小写、未知键、gap/fold、TZif footer、无闰秒）逐条写明。
- `THIRD-PARTY-NOTICES.md` 由 `labs-license-audit` 重建。

## 不在本次范围

- C++ / Go / Zig 的实现。C++ 的 JSON 解析定为 RapidJSON（Conan），HTTP 用 libcurl，ZIP 用 miniz，待开工时补 `conanfile.py` 与声明。
- tzdb 数据入库；离线镜像与代理配置。
- 闰秒支持（zic 产物不带 leapseconds，各语言不各自处理）。
- 超出 TZif transition 表时的自定义规则（一律按 footer 的 POSIX TZ 解释）。

## 验收

1. `python -m panshi.data.zone_test` 全绿，覆盖：无网、索引 5xx、sha256 不符、zip slip、并发首次初始化、`current` 半写、冷启动失败、版本未变不重复下载。
2. `cargo test --workspace` 全绿；对拍样本由 Python 生成后入库，Rust 只读样本断言，不自行推导期望值。
3. 断网且缓存已存在：两侧正常出结果；断网且无缓存：两侧均抛明确错误，不返回 UTC。
4. `cargo fmt --check`、`cargo clippy -- -D warnings` 通过。
5. `panshi/data/zone.md` 五列齐全，未落地语言标「未落地」；依赖段写明每个新依赖的必要性。

## 评论（0）
