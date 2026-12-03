# simd：通用 `@Vector` 与原生核的吞吐对比

比较 `mpr/simd/simd.zig` 的原生核（x86-64 AVX2）与 `simd.generic`（纯 `@Vector` 通用实现）在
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
`@Vector` 实现（`simd.generic`），`native` 是入口 `simd.*` 的 AVX2 核。

| 操作 | scalar | generic | native | 结论 |
| --- | --- | --- | --- | --- |
| rolling_corr（4 链，window=20） | 13.5608 | 1.7043 | 1.3826 | native 比 generic 再快约 1.23×；相对标量约 9.8× |
| series_zscore（整段归一化） | 0.7162 | 0.2341 | 0.2357 | SIMD 约 3.1×；native 持平 |
| exp_log（`exp(log(x)*0.5+0.1)`） | 7.4935 | 2.1046 | 1.9200 | SIMD 约 3.6×；native 略快 |
| rolling_vol（单链，window=20） | 1.7244 | 1.4421 | 1.3457 | SIMD 约 1.3×；native 再快 1.07× |
| rolling_vol_chunks(4)（window=20） | 9.2980 | **0.7324** | — | 最优；4 条链最贴合缓存与 XMM |
| rolling_vol_chunks(8)（window=20） | 10.0351 | 1.2110 | 1.1662 | 比 4 链慢；YMM 的 gather/scatter 开销上来 |
| rolling_vol_chunks(16)（window=20） | 13.5977 | 5.3016 | — | 明显退化 |
| rolling_vol_chunks(32)（window=20） | 11.7992 | 4.4588 | — | 明显退化 |
| rolling_vol_prefix（前缀和） | 7.1586 | 6.3564 | 6.6305 | 比递推版慢 4–5×；前缀数组访存代价更高 |
| add | 0.7635 | 0.4616 | 0.4498 | SIMD 约 1.7× |
| mul | 0.8057 | 0.4018 | 0.4062 | SIMD 约 2.0× |
| fma | 0.8040 | 0.4009 | 0.3831 | SIMD 约 2.1× |
| min | 0.8334 | 0.3957 | 0.3717 | SIMD 约 2.2× |
| rsqrtApprox | 1.3360 | 0.5016 | 0.3329 | SIMD 约 2.7×；native 再快 1.5× |
| swizzle | 0.7716 | 0.4382 | 0.4281 | SIMD 约 1.8× |
| reduce_add | 0.7137 | 0.1551 | 0.1535 | SIMD 约 4.6× |
| exp | 8.1259 | 1.0956 | 1.0690 | SIMD 约 7.4× |
| zscore（融合） | 1.2681 | 1.1077 | 1.0560 | native 约 1.2× scalar |

数字绝对值和运行顺序、频率状态相关，波动可达 ±0.3 ns；比较时看同一次运行内的比例。

## 结论

- 相对标量，SIMD 的收益是实打实的：算术约 2×，归约约 4.6×，`exp` 约 7.4×，
  整段归一化 `series_zscore` 约 3.1×，compute-bound 的 `exp_log` 约 3.6×；
  真实一点的 `rolling_vol(window=20)` 约 1.4×——窗口递推与访存占了主导，向量化空间有限。
- 但相对通用 `@Vector`，再包一层「原生核」几乎没有收益：二者都落到同一批 AVX2 指令。
- 真正的收益只在**语义上必须用特定指令**的地方：`rsqrt` / `reciprocal` 的近似指令
  （`vrsqrtps` / `vrcpps`）比精确除法/开方快约 1.5×。
- `min` / `max` 的内联汇编已被移除：asm 屏障吃掉收益，改回 `select` 实现后与通用版持平。
- 融合 kernel（`zscore`）只快约 8%：归约与读写占主导，近似 `rsqrt` 只占一小段。
- 洗牌在动态索引下持平；`vpermps` 的收益需要更长的批次或与其他操作融合才明显。

`rolling_vol` 的前缀和改写被实测否决：前缀数组多两遍读写，比滑动递推慢 4–5×。
但把序列切成独立链、用向量跨链并行后收益很大：**4 条链最优（0.73 ns）**，约为单链
（1.44 ns）的 2 倍；8 条链因为 YMM 的 gather/scatter 开销降到 1.21 ns，16/32 条链继续退化。
最优链数由缓存局部性与寄存器宽度共同决定，不是越多越好。

后续加速应集中在：

1. 近似数学（`rsqrt` / `reciprocal` / 快速 `exp` 变体）与 fused 组合；
2. 真实业务 kernel（收益、波动率、归一化）而不是孤立指令；
3. 需要时再考虑运行时 CPUID 派发与手写 AVX-512 / SVE 核。

结论很直接：在 `@Vector` 已经能生成 AVX2 的前提下，**逐指令搬运不是加速**；真正的空间在
算法层（减少访存、融合、近似）。
