# #155 特性[mpr/base]:slab_mt 的 CPython 扩展绑定

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-30T23:43:28+01:00 |
| 关闭 | 2026-12-01T01:10:26+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/155 |

## 正文

## 一、背景

`slab_mt` 目前只有 ctypes 绑定：每次 `alloc` / `free` 都要走 libffi 的参数编组，单次释放约 480 ns、
分配+释放约 1300 ns，而引擎本身只要几纳秒到几十纳秒。Python 侧的瓶颈完全在绑定层，不在池。

## 二、需求

1. `mpr/base/_slab_mt.c`：CPython 扩展，导出与 `SharedSlabPool` 同名的类型，方法集与 ctypes 绑定一致
   （`alloc` / `alloc_zeroed` / `free` / `reset` / `write` / `read` / `stats` / `close` 与四个只读属性）。
2. 引擎不换：扩展在 `configure(path)` 时加载同一份 `slab_mt` 动态库并缓存函数指针，调用是直接 C 调用；
   路径由 Python 侧按现有规则（`SLAB_MT_LIB` → `zig-out/`）解析后传入，C 侧不重复实现发现逻辑。
3. 每线程堆用 `Py_tss_t`，不再经过 `threading.local()` 的属性查找。
4. 错误码映射与 ctypes 绑定一致（`ValueError` / `MemoryError` / `RuntimeError`），`stats()` 返回
   `mpr.base.slab_mt` 里的 `PoolStats` / `SlotStats`。
5. `mpr/base/slab_mt.py`：扩展可用时 `SharedSlabPool` 指向扩展类型，否则退回 ctypes 实现，
   两种绑定的公开接口与语义一致。
6. `labs/ext/slab_mt/`：原生 CMake 工程，产物落进 `mpr/base/`，`.pyd` 不入版本控制。

## 三、不在本次范围

- 把扩展编进 wheel（`pip install` 仍不要求编译器）。
- 逐值对拍两套绑定的内部实现细节；只要求公开接口与用例一致。
- 通过扩展暴露批量接口（一次分配多块）。

## 四、验收

- 扩展构建后 `python -m mpr.base.slab_mt_test` 13 项全绿；把 `.pyd` 移走后同一套用例仍全绿（ctypes 路径）。
- 单次调用开销：`free` 从约 480 ns 降到 60 ns 量级，分配+释放一对从约 1300 ns 降到 70 ns 量级。
- `ruff`、`pyright` 干净；C 侧 MSVC `/W4` 无告警；新文件 UTF-8 无 BOM、LF。
- `slab_mt.md` 写明扩展的角色、构建命令、退回规则，§5 去掉「CPython C 扩展」TODO。

## 评论（0）
