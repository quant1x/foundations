# #152 特性[data]:时区模块分阶段改造（参考 IANA localtime）

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-30T09:32:44+01:00 |
| 关闭 | 2026-11-30T13:22:30+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/152 |

## 正文

## 背景

时区模块 `panshi/data/zone.{py,rs,go,cpp,zig}` 的 TZif 语义分成两套：Python / Rust / Go 委托 `zoneinfo` / `jiff` / `time`，C++ / Zig 自解析（约 400 行）；公共 API 只给偏移，没有缩写与 DST 标志，也没有独立的 TZ 字符串。跨语言测试只有两个合成时区，没有全量 tzdb 对拍。

IANA tzcode 的 `localtime.c`（public domain）是 TZif 与 POSIX TZ 的参考实现，覆盖 v1–v4、缩写、DST 与闰秒，可作为语义与边界的参照。

## 需求

按三个阶段推进，每阶段独立验收：

| 阶段 | 目标 | 主要产出 | 验收 |
| --- | --- | --- | --- |
| A | 建立对拍基线 | `temp/` 下的 oracle 脚本与差异报告 | 全量时区按时间网格输出差异清单，按 zone / 年份 / 原因归类 |
| B | 统一 TZif 解析与查询 | Python spec 完整解析器、`offset_info`、五侧移植、扩展样本 | 阶段 A 差异清零或逐条豁免；五侧样本逐条一致 |
| C | 补齐 POSIX TZ 与可选能力 | `load_posix`、`transitions`，闰秒按需 | 新 API 有跨语言用例；现有 API 不破坏 |

阶段 A 细则：

1. 用本机数据库自带的 tzdata（2026f）对 598 个时区、1970–2100 每 30 天的时间网格求 offset。
2. 与 Python `zoneinfo` 逐条比对，输出差异。
3. 对差异按 zone、年份、方向归类；抽样复查是否为数据版本差异。

## 不在本次范围

- 不替换 tzdb 引导与 wheel 下载协议。
- 不引入 `zic` 作为运行时依赖。
- 阶段 A 不改仓库源码，脚本只落 `temp/`。

## 验收

阶段 A：报告能回答「哪些 zone、哪些年份、offset 相差多少，共多少条」，并给出是否进入阶段 B 的结论。

## 评论（0）
