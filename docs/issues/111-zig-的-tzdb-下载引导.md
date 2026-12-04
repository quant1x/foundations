# #111 特性[data.zone]:Zig 的 tzdb 下载引导

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-19T09:49:07+01:00 |
| 关闭 | 2026-11-19T10:13:47+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/111 |

## 正文

## 背景

Zig 的计算层已落地（#110）：`tzif.zig` / `zone.zig` / `region.zig` 读已有缓存，语义与四侧一致。
但 Zig 还不能自举：本机 0.17.1 的 `std.Io` 把文件、网络与进程统一成一个接口，`std.http.Client.fetch`、
`std.zip.extract` 都要求 `Io` / `Dir` 句柄，与旧版写法差异大，暂未接入。

## 需求

- `panshi/data/tzdb.zig`：缓存根（`PANSHI_TZDB_DIR` 优先）、`current` / `version` / `checked` /
  `iana` / `zones` 落盘、托管模式、每日探测、sha256、只落 TZif、原子换目录、文件锁。
- 下载用 `std.http.Client`（含 TLS CA）；解包用 `std.zip`；哈希用 `std.crypto.hash.sha2.Sha256`。
- 与 Python / Rust / Go / C++ 共用同一份缓存布局；`zone.zig` 的 `Cache` 补齐从环境解析的入口。
- 用例：托管目录、清单位置、冷启动失败；真实下载用例默认跳过。

## 不在本次范围

- 改变已有四侧的缓存契约。
- Zig 的 `next_transition` 等未在四侧落地的能力。

## 验收

1. `zig test panshi/data/zone_test.zig` 与新增的 `tzdb` 用例全过。
2. 断网且缓存存在时可正常取值；无缓存且下载失败时返回明确错误。
3. `zone.md` 的 Zig 行从「部分落地」改为「已落地」，TODO 清空对应条目。

## 评论（0）
