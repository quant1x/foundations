# #114 修复[data.zone]:Zig 清理陈旧的 tzdb 锁

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-19T10:16:30+01:00 |
| 关闭 | 2026-11-19T10:18:43+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/114 |

## 正文

## 背景

Zig 的 `tzdb.zig` 锁只做“独占创建 + 等待 30 秒”，不清理陈旧锁；其余四侧在锁文件超过 10 分钟
时会删掉重试。进程崩溃后留下的锁会让 Zig 端一直等到超时，与契约不一致。

## 需求

- 锁创建遇到 `PathAlreadyExists` 时读 `mtime`：超过 10 分钟就删除并重试，否则继续等待。
- 其它行为不变；`zone.md` 里 Zig 的“锁无陈旧清理”差异删掉。

## 验收

1. `zig test panshi/data/zone_test.zig` 与 `tzdb_live_test.zig` 通过。
2. `zig fmt --check` 通过。
3. `zone.md` 不再把“锁不清理陈旧”列为 Zig 差异。

## 评论（0）
