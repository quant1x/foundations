# #206 文档[bench]:amd64 分册补 C++ csv-parser 对照与复测

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/文档 / kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-11T02:50:45+01:00 |
| 关闭 | 2026-12-11T02:51:56+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/206 |

## 正文

## 背景（为什么要有它）

`labs/bench/csv/amd64.md` 的 C++ 三行仍是 #200 之前的数字，且缺 csv-parser 2.3.0 的对照行
（该行只在 arm64 分册跑过）。#200 已把 C++ 的 `loads` / `loads_into` 改成 SWAR 与直接写输出，
旧数字已不能代表当前实现。

## 需求（要什么）

- 在 amd64 上复测 `mpr_csv_bench`：`loads`（本仓 / csv2 / csv-parser）、`dumps`（本仓 / csv2）、
  `loads_into`（本仓）。
- `amd64.md` 更新 C++ 三行、补 csv-parser 行与机器表里的对照说明；注明这三行的测量时 HEAD，
  其余语言仍记 `04ad2d9` 的数字。

## 不在本次范围

- 不重测 Python / Rust / Go / Zig（它们的数字与 HEAD 一致，已有说明）。
- 不改实现与语料。

## 验收（怎么算做完）

- `amd64.md` 的 C++ 行与本次实测一致，倍率按「对照 / 本仓」折算；说明段写清各行的测量时机。
- 编码 UTF-8 无 BOM、LF、末尾一个换行。

## 评论（1）

### 1. 2026-12-11T02:51:54+01:00 · wangfeng

已随 ee824c7 落地：amd64 复测 mpr_csv_bench，C++ loads 38.9 MiB/s（csv2 57.8，1.5×；csv-parser 2.3.0 37.1，0.95× 本仓略快），dumps 468.0（csv2 237.5，本仓快约 2 倍），loads_into 1029 ns/row；amd64.md 三行与说明已更新，csv.md §4.5 同步。
