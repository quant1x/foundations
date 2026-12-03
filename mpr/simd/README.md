# simd：定长向量原语

同一套 batch 语义，语义锚点是 C++ 的 xsimd 14.3.0，先落地 Zig 实现（`simd.zig`）。
逐元素运算、比较、取整、转换、归约与内存搬运都在里面；结果与 xsimd 在 x86-64
AVX2 + FMA 下逐位一致，NaN 只比较「是否为 NaN」。

## 文件

| 文件 | 职责 |
| --- | --- |
| `simd.zig` | 通用 `@Vector` 实现（兜底）；对外模块名 `mpr_simd` |
| `native.zig` | 原生宽度加速层，按目标架构选 AVX2 / NEON |
| `native_x86.zig` / `native_arm.zig` | AVX2 / NEON 的 f32 / f64 核心核 |
| `native_test.zig` | 加速层与通用实现的逐 lane 对齐 |
| `simd.go` | Go 的 float32 切片 API；`GOAMD64=v3` 下走 AVX2 汇编 |
| `simd_amd64.s` / `simd_amd64.go` | AVX2 核：add/sub/mul/div/fma/sqrt/rsqrt/rcp |
| `simd_generic.go` | 非 AVX2 构建的标量兜底 |
| `simd_test.go` | Go 用例 |
| `simd_test.zig` | 用例：与参考值逐行比对 + 边界语义 |
| `testdata/simd_xsimd_avx2.txt` | xsimd 14.3.0 在 AVX2 + FMA 下的参考输出（5154 行） |
| `simd_xsimd_ref.cpp` | 参考值生成器；需要外部 xsimd 头文件，不进 CMake / Conan |
| `simd.md` | 路线图、功能清单、依赖、测试与 TODO |

## 构建与用例

```bash
zig test mpr/simd/simd_test.zig        # Zig 单独跑
zig build test                         # Zig 全量离线用例（含 mpr_simd）
GOAMD64=v3 go test ./mpr/simd          # Go：AVX2 汇编路径
GOAMD64=v1 go test ./mpr/simd          # Go：标量兜底
```

参考值重生成（需要 xsimd 检出与 clang）：

```bash
mkdir -p zig-out/bin
clang++ -std=c++20 -O2 -mavx2 -mfma -ffp-contract=off -DSIMD_XSIMD_REF_BUILD \
    -I $XSIMD_ROOT/include mpr/simd/simd_xsimd_ref.cpp -o zig-out/bin/simd_xsimd_ref
zig-out/bin/simd_xsimd_ref mpr/simd/testdata/simd_xsimd_avx2.txt
```

口径与边界见 [simd.md](simd.md)。
