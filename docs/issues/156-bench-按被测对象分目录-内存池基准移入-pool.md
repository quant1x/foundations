# #156 重构[labs]:bench 按被测对象分目录, 内存池基准移入 pool

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | kind/任务 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-01T00:25:22+01:00 |
| 关闭 | 2026-12-01T01:10:33+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/156 |

## 正文

## 一、背景

`labs/bench/` 下堆了三样东西：Zig 基准源码、mimalloc 的 CMake 工程、C11 版的 CMake 工程。以后再加别的被测对象（比如 WAL、序列化）就没处放了，读者也分不清哪份是入口、哪份是被测实现。

## 二、需求

1. 按被测对象分目录：`labs/bench/pool/` 收纳内存池相关的全部基准代码（Zig 基准、mimalloc 工程、C11 工程、说明文档）。
2. `labs/bench/README.md` 改成索引：只列有哪些被测对象、各自入口，约定写清。
3. 跟着改：`build.zig` 里基准源码路径、两个 CMake 工程的相对路径与命令注释、`labs/README.md`、`mpr/base/slab_mt.md` 的引用。
4. 构建产物目录随之改名：`build/labs-bench-pool-slab-c`、`build/labs-bench-pool-mimalloc`。

## 三、不在本次范围

- 不改基准负载、测量方法或任何结论数字。
- 不动 `labs/ext/`、`labs/atomic/`、`labs/sta/`、`labs/misc/`。

## 四、验收

- `zig build slab-mt-bench -Doptimize=ReleaseFast` 按新路径跑通。
- 两个 CMake 工程按新路径配置、构建、运行：C11 用例 1/1 通过，mimalloc 基准输出正常。
- 全仓（除 `CHANGELOG.md` 的历史记录）不再有 `labs/bench/slab_c`、`labs/bench/mimalloc`、`build/labs-bench-slab-c` 这类旧路径。
- `zig build test` 23/23 步通过。

## 评论（0）
