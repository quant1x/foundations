# simd：通用 `@Vector` 与原生加速层的吞吐对比

比较 `mpr/simd/simd.zig`（通用 `@Vector`）与 `mpr/simd/native.zig`（x86-64 AVX2 核）在
同一批 f32 数据上的逐元素开销。两边都在同一进程里跑，数据 1M 个 f32，按 8 lane 处理，
每个场景重复 5 次取中位数。

## 机器与工具链

| 项 | 值 |
| --- | --- |
| CPU | 12th Gen Intel(R) Core(TM) i7-12700T，20 逻辑核 |
| 系统 | Windows 11 x86_64 |
| Zig | 0.17.1，`-O ReleaseFast` |

## 运行

```bash
zig build simd-bench -Doptimize=ReleaseFast
```

## 结果

单位：`ns / 元素`，越低越好。

| 操作 | 通用 `@Vector` | 原生 AVX2 | 结论 |
| --- | --- | --- | --- |
| add | 0.2439 | 0.2657 | 无收益；LLVM 已生成 `vaddps` |
| mul | 0.2337 | 0.2391 | 无收益 |
| fma | 0.2342 | 0.2466 | 无收益；两边都是 `vfmadd` |
| min | 0.2325 | 0.2808 | 原生内联汇编反而慢（asm 屏障） |
| rsqrt | 0.3614 | 0.2435 | **原生约 1.48×**；近似 `vrsqrtps` 对精确 `1/sqrt` |
| swizzle | 0.2698 | 0.2707 | 动态索引下持平；LLVM 已把通用循环优化成向量指令 |
| reduce_add | 0.1200 | 0.1193 | 持平 |
| exp | 0.8796 | 0.8642 | 持平；同一套 common 多项式 |

数字随机器与频率状态浮动约 ±0.03 ns。

## 结论

- 逐元素算术、FMA、min/max、归约、超越函数：`@Vector` 已经让 LLVM 生成 AVX2 指令，
  再包一层「原生核」没有吞吐收益。
- 真正的收益只在**语义上必须用特定指令**的地方：`rsqrt` / `reciprocal` 的近似指令
  （`vrsqrtps` / `vrcpps`）比精确除法/开方快约 1.5×。
- `min` / `max` 用内联汇编反而略慢，asm 屏障吃掉了收益；这类操作应优先用 `@min` /
  `@max` 或 `select`，只在需要严格 NaN 语义时用汇编。
- 洗牌在动态索引下持平；`vpermps` 的收益需要更长的批次或与其他操作融合才明显。

后续加速应集中在：

1. 近似数学（`rsqrt` / `reciprocal` / 快速 `exp` 变体）与 fused 组合；
2. 真实业务 kernel（收益、波动率、归一化）而不是孤立指令；
3. 需要时再考虑运行时 CPUID 派发与手写 AVX-512 / SVE 核。
