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

单位：`ns / 元素`，越低越好。`scalar` 是逐元素的标量循环，`generic` 是 `simd.zig` 的
`@Vector` 实现，`native` 是 `native.zig` 的 AVX2 核。

| 操作 | scalar | generic | native | 结论 |
| --- | --- | --- | --- | --- |
| add | 0.4563 | 0.2460 | 0.2460 | SIMD 约 1.85×；generic/native 持平 |
| mul | 0.4678 | 0.2332 | 0.2187 | SIMD 约 2.1× |
| fma | 0.4796 | 0.2324 | 0.2243 | SIMD 约 2.1× |
| min | 0.5292 | 0.2223 | 0.2286 | SIMD 约 2.4× |
| rsqrt | 0.9008 | 0.3404 | 0.2225 | SIMD 约 2.6×；native 再快 1.53×（近似 `vrsqrtps`） |
| swizzle | 0.4878 | 0.2554 | 0.2491 | SIMD 约 1.9×；动态索引下 native 持平 |
| reduce_add | 0.4706 | 0.1046 | 0.1067 | SIMD 约 4.5× |
| exp | 6.2514 | 0.8530 | 0.8292 | SIMD 约 7.3× |
| zscore（融合） | 0.8192 | 0.7317 | 0.6908 | native 约 1.19× scalar、1.06× generic |

数字随机器与频率状态浮动约 ±0.03 ns。

## 结论

- 相对标量，SIMD 的收益是实打实的：算术约 2×，归约约 4.5×，`exp` 约 7×。
- 但相对通用 `@Vector`，再包一层「原生核」几乎没有收益：二者都落到同一批 AVX2 指令。
- 真正的收益只在**语义上必须用特定指令**的地方：`rsqrt` / `reciprocal` 的近似指令
  （`vrsqrtps` / `vrcpps`）比精确除法/开方快约 1.5×。
- `min` / `max` 的内联汇编已被移除：asm 屏障吃掉收益，改回 `select` 实现后与通用版持平。
- 融合 kernel（`zscore`）只快约 8%：归约与读写占主导，近似 `rsqrt` 只占一小段。
- 洗牌在动态索引下持平；`vpermps` 的收益需要更长的批次或与其他操作融合才明显。

后续加速应集中在：

1. 近似数学（`rsqrt` / `reciprocal` / 快速 `exp` 变体）与 fused 组合；
2. 真实业务 kernel（收益、波动率、归一化）而不是孤立指令；
3. 需要时再考虑运行时 CPUID 派发与手写 AVX-512 / SVE 核。

结论很直接：在 `@Vector` 已经能生成 AVX2 的前提下，**逐指令搬运不是加速**；真正的空间在
算法层（减少访存、融合、近似）。
