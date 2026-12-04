# #157 重构[mpr/base]:slab 源码命名收敛, 删单线程池、去 _mt、扩展用 slab_ 前缀

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | kind/任务 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-01T01:07:14+01:00 |
| 关闭 | 2026-12-01T01:10:37+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/157 |

## 正文

## 一、背景

`mpr/base` 下同时存在两套 slab：单线程的 `slab.py` / `slab.rs`，和每线程堆的 `slab_mt.*`。
后者完全覆盖前者的能力，两套并存只会让读者分不清该用哪个；`_mt` 后缀也失去意义，而 Python 扩展
`_slab_mt.c` 既不是 `_mt` 命名族、又用了下划线开头，与仓里「统一前缀」的习惯不一致。

## 二、需求

1. 删掉单线程池：`slab.py`、`slab.rs`、`slab.md`、`slab_test.py`，以及 `mpr/base/mod.rs` 里的
   `pub mod slab;` 与 `_api.py` 的 `SlabPool` 导出。
2. `slab_mt*.*` 去掉 `_mt`：`slab.zig` / `slab.c` / `slab.h` / `slab.py` / `slab.md` /
   `slab_test.zig` / `slab_test.c` / `slab_test.py`。
3. Python 扩展按「前缀 `slab_` + 后置关键字」命名：`_slab_mt.c` → `slab_python.c`，模块名
   `mpr.base.slab_python`，产物 `slab_python.pyd`。
4. C ABI 与宏同步去 `_mt`：`slab_mt_*` → `slab_*`、`SLAB_MT_*` → `SLAB_*`、
   `slab_mt_pool/heap/stats_t` → `slab_pool/heap/stats_t`；环境变量 `SLAB_MT_LIB` → `SLAB_LIB`。
5. 构建入口同步：`zig build slab-lib` / `slab-bench`、模块名 `mpr_slab`、`labs/ext/slab/`、
   `labs/bench/pool/slab_bench.zig`、CMake 目标与产物名。

## 三、不在本次范围

- 不改语义、不改测量方法、不改任何数字。
- 不改 Python 公开类名 `SharedSlabPool`。

## 四、验收

- `zig build test` 23/23；C 用例 1/1；Python 两条绑定各 17 / 16+1 项通过。
- `zig build slab-bench` 正常输出；`labs/ext/slab` 与 `labs/bench/pool/slab_c` 两个 CMake 工程可配置、可构建。
- `python -m build` 产出的 wheel 里只有 `slab.py` / `slab_test.py` / `slab_python.cp313-win_amd64.pyd`，
  没有旧名字的残留。
- 全仓（除 `CHANGELOG.md` 历史记录）不再出现 `slab_mt` / `slab-mt` / `SLAB_MT` / `_slab_mt`。

## 评论（0）
