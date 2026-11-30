# `zone`：全量 tzdb 的访问与墙钟换算

## 1. 路线图

**当前位置与下一步**：Python spec、Rust、Go、C++ 与 Zig 五侧均已落地 —— `load` / `offset_at` /
`offset_info` / `transitions` / `classify_local` / `to_timestamp`、不读盘的 `load_posix`、全量入口
`zones` / `contains` 与 tzdb 引导一致，共用同一份缓存目录；地区码映射移交业务（`region.py` /
`region.rs` / `region.go` / `region.h`）。Zig 侧已落地全部能力：计算层、只读缓存与下载引导。

| 阶段 | 语言（角色） | 载体 / 文件 | 状态 | 说明 |
| --- | --- | --- | --- | --- |
| spec 定语义 | Python（spec） | `panshi/data/zone.py` + `tzdb.py` | 已落地 | 语义、失败口径与缓存契约以它为准；地区映射在 `region.py` |
| 生产实现 | Rust（生产） | `panshi/data/zone.rs` + `tzdb.rs` | 已落地 | jiff + 同一份缓存；`zones` / `contains` 已同步，映射在 `region.rs` |
| 扩展 | Go（工具链 / 对等） | `panshi/data/zone.go` + `tzdb.go` | 已落地 | 只用标准库；`zones` / `contains` 已同步，映射在 `region.go` |
| 扩展 | C++（存量依赖） | `panshi/data/zone.{hpp,cpp}` + `tzdb` / `tzif` | 已落地 | 自写 TZif 解析；库依赖 libcurl / openssl / rapidjson / minizip |
| 扩展 | Zig（技术储备） | `panshi/data/zone.zig` + `tzif.zig` + `tzdb.zig` | 已落地 | 显式传缓存根 |

## 2. 功能清单

**统一口径（成稿必须保留本段）**：

- **返回值**：偏移与时间戳一律 `int` 秒，不用 `timedelta`；时间为 Unix 时间戳（UTC 基准）。
- **失败约定**：未知时区抛 `ZoneInfoNotFoundError`（`KeyError` 子类）；非法名字（绝对路径、反斜杠、
  冒号、`.` / `..` 段）抛 `ValueError`；tzdb 冷启动失败抛 `TzdbError`，**不回退**系统 tzdb、也不回退
  已安装的 `tzdata` 包。
- **歧义**：`classify_local` 只回答类型，取值由 `to_timestamp` 按 PEP 495 的 `fold=0` 办（缺口取跳前
  偏移，折叠取较早一次）；是否跳过缺口由调用方决定。
- **单位与精度**：秒；TZif 不含闰秒，超出 transition 表的部分按文件尾部的 POSIX TZ 解释。
- **缩写与 DST**：`offset_info` 一次给出偏移、缩写与 `isdst`；`isdst` 取 TZif 类型记录或尾部规则的
  DST 标记，不由“偏移是否等于标准时间”推断。固定偏移的缩写与 tzdata 一致：`UTC` 与 `-08` / `+08`。
- **规则变化**：`transitions` 返回区间 `[start, end)` 内偏移、缩写或 DST 标志有变化的时刻；
  转移表覆盖不到的部分按 TZif 尾部的 POSIX 规则推算，没有尾部时不再有转移。
- **POSIX 规则**：`load_posix` 只按调用方给的 TZ 字符串解释，不读盘；字符串必须完整 ——
  有夏令时名就必须带换季规则，不猜默认规则。
- **大小写**：时区名大小写敏感，与 `ZoneInfo` 一致。
- **进程内缓存**：`load` 按名字缓存解析结果；tzdb 更新后已在内存里的对象不会变，需要重新
  解析时调 `load.cache_clear()`。
- **历史深度**：默认构建保留各区的 1970 年前转换（如 `Asia/Shanghai` 1900 年的 LMT 与 1940 年的
  夏令时），但不含 `backzone` —— 被合并为链接的区，1970 年前的独立差异不在数据里。`offset_at`
  不设年份下限；首条转换之前按 TZif 的首条非 DST 记录解释。

| 功能 | python（spec） | rust | c++ | go | zig | 状态 |
| --- | --- | --- | --- | --- | --- | --- |
| 全量时区清单 | `zones` | `zones` | `zones` | `Zones` | `zones` | 已落地 |
| 时区是否存在 | `contains` | `contains` | `contains` | `Contains` | `contains` | 已落地 |
| 按时区名取 `tzinfo` | `load` | `load` | `load` | `Load` | `load` | 已落地 |
| 某时刻的 UTC 偏移 | `offset_at` | `offset_at` | `offset_at` | `OffsetAt` | `offsetAt` | 已落地 |
| 某时刻的缩写与 DST 标志 | `offset_info` | `offset_info` | `offset_info` | `OffsetInfoOf` | `offsetInfo` | 已落地 |
| 区间内的规则变化时刻 | `transitions` | `transitions` | `transitions` | `Transitions` | `transitions` | 已落地 |
| 按 POSIX TZ 字符串取时区 | `load_posix` | `load_posix` | `load_posix` | `LoadPosix` | `loadPosix` | 已落地 |
| 墙钟类型（缺口 / 折叠） | `classify_local` | `classify_local` | `classify` | `ClassifyLocal` | `classify` | 已落地 |
| 墙钟转时间戳 | `to_timestamp` | `to_timestamp` | `to_timestamp` | `ToTimestamp` | `toTimestamp` | 已落地 |
| tzdb 引导（探测 / 下载 / 校验 / 换目录） | `tzdb.ensure` | `tzdb::ensure` | `detail::ensure` | `ensureTZDB` | `tzdb.ensure` | 已落地 |

### 2.1 两层 API 对照

引导层只负责"让数据就绪"，换算层只读已经就绪的数据；`load` 是两者之间唯一的门。

| 层 | 定位 | python（spec） | rust | c++ | go | zig |
| --- | --- | --- | --- | --- | --- | --- |
| 引导层 | 进程首次用到时准备数据 | `tzdb.ensure` / `zoneinfo_dir` | `tzdb::ensure` / `zoneinfo_dir` | `detail::ensure` / `zoneinfo_dir` | `ensureTZDB` / `zoneinfoDir` | `tzdb.ensure` |
| 清单层 | 全量时区的枚举与判断 | `zones` / `contains` | `zones` / `contains` | `zones` / `contains` | `Zones` / `Contains` | `zones` / `contains` |
| 换算层 | 调用方日常使用的纯函数 | `load` / `offset_at` / `classify_local` / `to_timestamp` | `load` / `offset_at` / `classify_local` / `to_timestamp` | `load` / `offset_at` / `classify` / `to_timestamp` | `Load` / `OffsetAt` / `ClassifyLocal` / `ToTimestamp` | `load` / `offsetAt` / `classify` / `toTimestamp` |

### 2.2 缓存契约

所有语言共用一份磁盘缓存，路径与顺序固定：

1. **根**：`.env` / 环境变量 `PANSHI_TZDB_DIR`，未设则 `<homedir>/.quant1x/meta/tzdb`。
   **显式设置 `PANSHI_TZDB_DIR` 即为托管模式**：目录由运维提供，只读，不探测、不下载、不建目录；
   缺数据直接报错。
2. **布局**：`<根>/<版本>/tzdata/zoneinfo/**`、`<根>/<版本>/version`（哨兵，最后写）、
   `<根>/<版本>/iana`（一行 IANA 版本，如 `2026f`）、`<根>/<版本>/zones`（一行一个时区名，
   来自 wheel 的 `tzdata/zones`）、`<根>/current`（一行版本号）、`<根>/checked`（一行日期）。
3. **探测**：`GET https://pypi.org/pypi/tzdata/json`，比 `info.version` 与 `current`；每天最多一次。
   **冷启动不受此限**：本机没有数据时每次调用都尝试下载；托管模式一律不探测。
4. **下载**：同一响应的 `urls` 里选 `none-any` 的 wheel，按 `digests.sha256` 校验。
5. **解压**：只取 `tzdata/zoneinfo/` 前缀下以 `TZif` 开头的条目（同目录还有 `__init__.py`、
   `*.tab`、`leapseconds` 等辅助文件，不落盘），拒绝绝对路径、`..`、反斜杠与冒号。
6. **落盘**：解到 `<版本>.part`，写完 `version` 后整体改名，再原子替换 `current`；旧版本保留。
7. **失败**：已有版本时记日志继续用旧数据（并把今天标记成已探测）；冷启动失败抛错且**不写**
   `checked`，下次调用继续尝试。
8. **并发**：`<根>/.lock` 以 `O_CREAT|O_EXCL` 抢，超过 30 秒报错，超过 10 分钟的锁视为陈旧。

**版本号是 wheel 版本**（如 `2026.6`），不是 IANA 的 `2026a`；两者的映射不由本模块承担。

**语言差异**（环境导致，不改变语义）：Zig 不解析环境变量，调用方用 `Cache{io, allocator, base,
managed}` 显式给出缓存根；Rust / Go / C++ 只读进程环境变量，不解析 `.env`；刷新
失败时静默沿用旧数据（无日志依赖）；Windows 上 Rust 与 C++ 的 `current` 替换不是原子的，读侧
会重试 3 次（Go 的 `os.Rename` 在 Windows 上直接覆盖）。

**TZif 解析**：Python 的 `tzif.py` 按 RFC 8536 自己解析 v1–v4 —— 两份头、32/64 位块、类型记录、
缩写表与 POSIX 尾部，解析结果同时充当 `datetime` 的 `tzinfo`；Rust 与 Go 分别交给 jiff 与
`time.LoadLocationFromTZData`，C++ 与 Zig 自解析，因为它们的标准库没有该能力。五侧用同一个
`offset_info` 暴露偏移、缩写与 DST 标志，样本逐条对拍。`std::chrono::tzdb` 无法指向自建目录，
MSVC 走注册表；`date` 的 manual 模式读的是 IANA **源码**，接不上 zic 产物，故都不采用。

**已知差异**：`America/Nuuk`（`America/Godthab` 同数据）在 2023-10-29 01:00–02:00 UTC 的 `fold`
有分歧。该区 2023 年没有夏令时，文件末条转移正好落在尾部规则的名义换季时刻；`zoneinfo` 按尾部
规则判成重复小时，本模块以文件转移为准判为不重复。偏移、缩写与 DST 标志两侧一致。

## 3. 依赖

**出向依赖（本模块依赖的东西）**：

| 依赖项 | 版本 / 来源 | 用途 | 适用语言 | 约束与备注 |
| --- | --- | --- | --- | --- |
| PyPI `tzdata` wheel | 运行时下载，版本见 `current` | zic 编译好的 TZif | 全语言 | 不能用 IANA 的源码包：本机（尤其 Windows）没有 `zic`；wheel 是不可变产物，可校验 |
| 标准库 `urllib` / `zipfile` / `hashlib` | Python 3.12+ | 取索引与 wheel、解压、摘要 | Python | 不做私有 HTTP / 解压实现 |
| `mpr.base.dotenv.env` | 本仓 | 读 `PANSHI_TZDB_DIR`（`.env` 优先） | Python | 与全仓配置读取同一优先级 |
| `mpr.base.filesystem` | 本仓 | `homedir()`、原子写文本 | Python | 不另写一份路径推导与原子写 |
| `jiff` | 1.0 | 日期运算、UTC 时钟、TZif 解析 | Rust | 标准库没有日历与时区；关掉内置数据源，只读自建缓存 |
| `ureq` | 3.5 | 取索引与 wheel | Rust | 标准库没有 HTTP / TLS |
| `serde_json` | 1 | 解析 PyPI 索引 | Rust | 只需读几个字段，但手写 JSON 解析不划算 |
| `zip` | 9.7 | 解 wheel | Rust | wheel 是 zip，标准库没有 |
| `sha2` | 0.11 | 校验 wheel 摘要 | Rust | 其余依赖都不提供通用摘要入口 |
| Go 标准库 | Go 1.27 | HTTP / JSON / zip / sha256 / `time.LoadLocationFromTZData` | Go | 这条路径不引第三方依赖 |
| `libcurl` | 8.21 | 取 PyPI 索引与 wheel | C++ | 标准库没有 HTTP / TLS |
| `openssl` | 3.6 | 校验 wheel 摘要 | C++ | 与 libcurl 共用同一套加密库，不另引摘要实现 |
| `rapidjson` | 1.1 | 解析 PyPI 索引 | C++ | header-only，无额外构建成本 |
| `minizip` | 1.2 | 解 wheel(zip) | C++ | 标准库没有 zip |
| Zig 标准库 | 0.17 | 文件、HTTP、TLS、zip、sha256 | Zig | 全部走 `std.Io`，不引第三方依赖 |

**入向依赖（谁依赖本模块）**：

| 调用方 | 用途 | 备注 |
| --- | --- | --- |
| `panshi/data/workday.py` | `load` 取时区 | 时区名由 `region.timezone_of` 给；工作时段与 `TimeRange` |
| `panshi/data/trading_calendar.py` | `load` 取时区 | 日历的当地零点 |
| `panshi/data/holiday/_api.py` | `load` 取时区 | 缺省年份按地区时区取 |
| `panshi/cache/cron.py` | `load` 解析 cron 的时区名 | 字符串走本模块；`None` 直接给 `timezone.utc`，不触盘 |
| `panshi/cache/cron.rs` | `load` 解析 cron 的时区名 | 同一口径；`parse_tz` 返回 `jiff::tz::TimeZone` |

## 4. 测试

### 4.1 单元测试

| 语言 | 测试文件 | 用例数 | 运行命令 |
| --- | --- | --- | --- |
| Python（spec） | `panshi/data/zone_test.py` | 87 | `python -m panshi.data.zone_test` |
| Rust | `panshi/data/zone.rs` 内联 `mod tests` | 8 ＋ 1（真实下载，默认忽略） | `cargo test -p panshi data::zone`；网络用例加 `-- --ignored` |
| C++ | `panshi/data/zone_test.cpp` | 37 | `ctest --test-dir build/release-dynamic -C Release -R panshi_data` |
| Go | `panshi/data/zone_test.go` | 8 ＋ 1（真实下载，默认跳过） | `go test ./panshi/data/`；网络用例加 `PANSHI_LIVE_TZDB=1 -run TestLiveDownload` |
| Zig | `panshi/data/zone_test.zig` | 8 ＋ 1（真实下载，手动） | `zig test panshi/data/zone_test.zig`；网络用例跑 `zig test panshi/data/tzdb_live_test.zig` |

**样本**：五侧都在用例里现拼三个时区（一个固定 +8，一个带春季前拨与秋季回拨，一个只有
`EST5EDT,M3.2.0,M11.1.0` 尾部规则、没有转移表），覆盖缺口、折叠与 POSIX 尾部；另有
`load_posix` 的四条规格与三个区间的 `transitions` 用例。Rust 与 Go 另有托管目录用例，读一份
临时写出的 TZif 与 `iana`；两门语言各有一条默认不跑的真实下载用例，验证探测 / 下载 / 解压 /
换目录整条路径。
**仓库不保存任何 TZif 字节**：二进制一旦入库，就会与下载到的版本互为第二事实。常规用例不出网。

**跨语言对拍**：`zone_samples.json` 由 Python 生成（`python -m panshi.data.zone_test --write-samples`），
内含三个合成 TZif 的 SHA-256、清单、偏移、墙钟、缩写、POSIX 规格与转移区间；Rust / Go /
C++ / Zig 的用例都读同一份 JSON，先比对字节摘要、再逐条断言。

**地区映射**的用例在 `panshi/data/region_test.py`（3 项）、`region.rs` 的 `mod tests`（3 项）与
`region_test.go`（1 项），不属于本模块。

### 4.2 覆盖率

| 语言 | 工具 | 门槛 | 运行命令 |
| --- | --- | --- | --- |
| Python | `coverage` | 未设门槛 | `python -m coverage run --source=panshi.data.zone -m panshi.data.zone_test && python -m coverage report` |
| Rust | `cargo-llvm-cov` | 未设门槛 | `cargo llvm-cov -p panshi --lib` |
| C++ | `lcov` 或 `gcovr` | 未设门槛 | `ctest` 跑完后用 `gcovr` 汇总（未接入） |
| Go | `go test -cover` | 未设门槛 | `go test -cover ./panshi/data/` |
| Zig | 未接入 | 未设门槛 | `zig test panshi/data/zone_test.zig` |

### 4.3 重复度

本模块不涉及（本仓未引入重复度门禁）。

### 4.4 静态检查

| 语言 | 工具 | 运行命令 | 备注 |
| --- | --- | --- | --- |
| Python | `ruff` ＋ `pyright` | `python -m ruff check panshi/data/zone*.py panshi/data/tzdb.py panshi/data/region*.py` ＋ `python -m pyright panshi/data/zone*.py panshi/data/tzdb.py panshi/data/region*.py` | 两者都要 |
| Rust | `cargo fmt --check` ＋ `cargo clippy -- -D warnings` | `cargo fmt --all --check` ＋ `cargo clippy -p panshi --all-targets -- -D warnings` | 两者都跑 |
| C++ | `clang-format --dry-run -Werror` | `clang-format --dry-run -Werror panshi/data/{tzdb,tzif,zone,region}.* panshi/data/zone_test.cpp` | `clang-tidy` 本轮未接入 |
| Go | `gofmt -l` ＋ `go vet` | `gofmt -l panshi/data` ＋ `go vet ./panshi/data/` | 两者都跑 |
| Zig | `zig fmt --check` ＋ `zig test` | `zig fmt --check panshi/data/{tzif,zone,region,zone_test}.zig` ＋ `zig test panshi/data/zone_test.zig` | 两者都跑 |

### 4.5 基准测试

本模块不涉及：没有性能契约，`load` 的结果在进程内缓存，首次引导的耗时由网络决定，不宜作基线。

### 4.6 契约 / 一致性测试

三侧使用同一组边界样本，期望值以 Python 为准：

| 场景 | 测试位置 | 断言内容 | 运行命令 |
| --- | --- | --- | --- |
| 偏移 / 缺口 / 折叠 | `zone_samples.json`（Python 生成）；Rust / Go / C++ / Zig 均接入 | TZif 字节摘要一致；同一组时刻的偏移与分类一致 | 五个模块的用例命令见 §4.1 |
| 缩写 / DST / 尾部规则 | 同上（`infos` 段，含只有 POSIX 尾部的合成时区） | 同一组时刻的偏移、缩写与 `isdst` 一致 | 五个模块的用例命令见 §4.1 |
| POSIX 规格 / 区间转移 | 同上（`posix` 与 `transitions` 段） | 同一规格的偏移与缩写一致；同一区间的变化时刻一致 | 五个模块的用例命令见 §4.1 |

## 5. TODO

| 待办项 | 缺什么 | 卡在哪 | 关联章节 | 关联 issue | 优先级 |
| --- | --- | --- | --- | --- | --- |
| 单点 `next_transition` | 只问"下一次换季在何时" | `transitions` 已能按区间查询，单点快捷方式尚无调用方 | §2 | — | 低 |
| 闰秒 | `leapcnt` 记录的补偿 | wheel 里 598 个文件的 `leapcnt` 全为 0；TZif 的偏移本身不含闰秒，解析时按长度跳过 | §2.2 | — | 低 |
| wheel 版本 → IANA 版本映射 | `2026.6` ↔ `2026f` 的对照 | 上游不提供稳定映射；已把 IANA 版本落盘，不做推断 | §2.2 | — | 低 |
