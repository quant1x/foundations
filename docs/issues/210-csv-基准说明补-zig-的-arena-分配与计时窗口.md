# #210 文档[bench]:csv 基准说明补 Zig 的 arena 分配与计时窗口

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/文档 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-11T03:35:44+01:00 |
| 关闭 | 2026-12-11T03:36:03+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/210 |

## 正文

## 背景（为什么要有它）

`labs/bench/csv/README.md` 的「读数的含义」写了 Zig 的字段是视图（不复制），但漏了两件影响读数的事：
`csv_bench.zig` 每轮用 `std.heap.ArenaAllocator` 分配「每行一组切片」（bump 分配），且
`round.deinit()` 在 `defer` 里、跑在计时窗口之后；C++ / Rust 的 `Rows` 走系统分配器，析构也在计时
区间内。结果是 Zig 的 `loads`（114 ns/row）与它自己的 `loads_into`（122 ns/row）几乎相等，读者容易把
这个「快」读成 Zig 的解析器实现更好，而不是分配与计时口径不同。

## 需求（要什么）

- 在「读数的含义」一节点明 arena 分配与「释放不计入」两件事，说明 Zig 那个数读的是解析本身。
- 说明这不影响对比的有效性：Zig 的入口本就显式收 `Allocator`，用 arena 是调用方的正常选择，只是跨
  语言对表时要把这一段扣掉。

## 不在本次范围

- 不改 `csv_bench.zig` 的分配策略与计时口径，不改任何数字。
- 不动其它语言的说明与两份分册。

## 验收（怎么算做完）

- `README.md` 的新增段落与 `labs/bench/csv/csv_bench.zig`、`mpr/csv/csv.zig` 的实现一致（arena 的
  创建位置、`defer` 与 `elapsed` 的先后、`makeRow` 是否复制）。
- 只动 `README.md` 与该单台账；台账落 `docs/issues/210-*.md` 并补索引。

## 评论（1）

### 1. 2026-12-11T03:36:02+01:00 · wangfeng

已补：`labs/bench/csv/README.md` 的「读数的含义」加一段，说明 `csv_bench.zig` 每轮用 arena 分配每行一组切片（bump），`round.deinit()` 在 `defer` 里跑在计时窗口之后；并注明 Zig 的入口本就显式收 `Allocator`，跨语言对表时要把这一段扣掉。数字未动，分册与 harness 未改。
