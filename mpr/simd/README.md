# simd：定长向量原语

同一套 batch 语义，语义锚点是 C++ 的 xsimd 14.3.0。Zig 与 Rust 以入口文件分派、
通用实现兜底；Go 用 `simd_amd64.s` / `simd_arm64.s` 提供同一类核，缺 AVX2 + FMA 时按运行期检测退回 Go 兜底。
结果与 xsimd 在 x86-64 AVX2 + FMA 下逐位一致，NaN 只比较「是否为 NaN」。

## 文件

| 文件 | 职责 |
| --- | --- |
| `simd.zig` | 入口：对外 API 与架构分派；对外模块名 `mpr_simd` |
| `simd_generic.zig` | 通用 `@Vector` 实现（所有类型与宽度），作为 `simd.generic` 暴露 |
| `simd_amd64.zig` / `simd_arm64.zig` | AVX2 / NEON 的 f32 / f64 原生宽度核 |
| `simd_cpu.zig` | 运行期 `CPUID` + `XGETBV`：`hostBackend()` 取本机内核，`hostSupportsBackend()` 比对编入的内核 |
| `simd_abi.zig` | 双对象路径的函数表类型（f32 8 lane 的 `add` / `mul` / `fma` / `min` / `rsqrt` / `reduce_add`） |
| `simd_avx2_abi.zig` | AVX2 核的 C ABI 出口与函数表；按含 avx2 + fma 的 `-mcpu` 单独编成目标文件 |
| `simd_avx2.zig` | 双对象路径的调用侧：`extern` 声明与 `install()`（把函数表交给 `simd.setAbi`） |
| `simd_avx2_test.zig` | 双对象用例：目标文件与通用实现逐位对拍，本机不支持 AVX2 时跳过 |
| `simd.rs` | Rust 入口：`Batch<T, N>`、`Float` 与对外函数；对外模块名 `mpr::simd` |
| `simd_amd64.rs` | Rust 的 AVX2 核（加减乘除、FMA、开方、绝对值、min/max、`reduce_add`、洗牌、六个比较谓词、选择、f32 的 `rsqrt_approx` / `rcp_approx`）；核函数带 `#[target_feature(enable = "avx2,fma")]`，运行期由 `is_x86_feature_detected!` 选入 |
| `simd_generic.rs` | Rust 通用实现：f32 / f64 的算术与自增自减、FMA 家族、开方/hypot、取负/绝对值、最值/截断、取整、比较/选择、符号、余数、位运算、`exp` / `exp2` / `exp10` / `expm1` / `log` / `log2` / `log10` / `log1p`、`frexp` / `ldexp` / `cbrt` / `pow`、`sin` / `cos` / `sincos` / `tan`、反三角、双曲六则、`erf` / `erfc`、`tgamma` / `lgamma` 与谓词，以及整数的算术/最值/归约/移位/旋转/popcount/饱和/高低半乘 |
| `simd.go` | Go 的切片 API：f32 / f64 的算术、开方、近似倒数、最值/截断、取整、比较/选择、类型转换、洗牌、归约、点积，超越函数（指数、对数、幂与开方、三角、反三角、双曲、误差、伽马），整数加减乘与最值 |
| `simd_cpu_amd64.go` / `simd_cpu_amd64.s` | `CPUID` + `XGETBV` 检测 AVX2 + FMA，`sync.Once` 缓存 |
| `simd_impl_amd64.go` / `simd_impl_arm64.go` / `simd_impl_other.go` | 分派层：按 `avx2()` 选汇编核或 `*Go`；由 `dispatch_gen.py` 生成 |
| `dispatch_gen.py` | 按 `simd_amd64.go` 的 `*AVX2` 声明重生成分派层 |
| `simd_amd64.s` / `simd_amd64.go` | AVX2 核：`vaddps/pd`、`vfmadd231ps/pd`、`vrsqrtps`、`vcmpps/pd`、`vblendvps/pd`、`vpermps`、`vcvttps2dq`、`vroundps/pd` 等，整数 `vpadd*` / `vpmul*` / `vpmin*` |
| `simd_arm64.s` / `simd_arm64.go` | NEON 核：f32 / f64 的 `VADD` / `VFSUB` / `VFMUL` / `VFDIV`、`VFMLA`、`VFSQRT`、`VFABS` / `VFNEG`、`FCMGT` + `BSL` 的最值、`VFADDP` 归约；整数的 `VADD` / `VSUB` / `VMUL`、`VUMIN` / `VUMAX` 与 `VCMGT` / `VCMHI` + `VBIT` 的有符号最值、`VNEG` / `VABS`、32 位截断；`VFCMEQ` 等六个比较、`VSSHR` + `VBIT` 的选择、`FCVTZS` / `SCVTF` / `FCVTL` / `FCVTN` 的转换、`VFCMGT` + `VBIT` 的浮点 `Clip`、`VTBL` 的洗牌、`exp` / `exp2` / `log` / `log2` / `log10` 的 FMA 多项式、`sin` / `cos` / `tan`（f32 + f64）的求值与整批归约、f32 的 `mediumpi` 归约 |
| `simd_pow_arm64.go` | arm64 上把 `pow` 组合成 `|x| → log → 乘指数 → exp`，再逐 lane 修正特殊值 |
| `simd_scalar.go` | 标量兜底（`*Go`）：汇编核不可用时由分派层选中；arm64 不走这条路径 |
| `simd_trig.go` | Go 的三角与反三角: `rem_pio2` 归约、`Sin` / `Cos` / `Tan` / `Sincos`、`Asin` / `Acos` / `Atan` / `Atan2` |
| `simd_hyper.go` | Go 的双曲与反双曲（含 `log1p` 标量复现） |
| `simd_erf.go` | Go 的 `erf` / `erfc` |
| `simd_gamma.go` | Go 的 `tgamma` / `lgamma`（含 `sin_pi` 与 `stirling`） |
| `simd_generic.go` | Go 兜底（`*Go`）：原生核之外的那批运算，所有架构共用 |
| `simd_test.go` | Go 用例：逐元素对拍、NaN 与 ±0、整数回绕、比较掩码、转换边界、洗牌与循环移位、点积顺序、重叠写入、归约顺序 |
| `simd_dispatch_test.go` | 分派入口与 `*Go` 兜底的逐位对拍（仅 amd64） |
| `simd_math_test.go` | Go 的超越函数、`hypot` / `pow` 与归约与参考值对拍，以及同 libm 的抽样对照 |
| `testdata/simd_go_math.txt` | Go 用的超越函数、`hypot` / `pow` 与 `reduce_min` / `reduce_max` 参考值（逐标量位模式，3504 行） |
| `simd_bench_test.go` | Go 基准：汇编核与标量循环对照 |
| `simd_test.zig` | 用例：与参考值逐行比对、边界语义、分派入口与通用实现的逐 lane 对齐 |
| `testdata/simd_xsimd_avx2.txt` | xsimd 14.3.0 在 AVX2 + FMA 下的参考输出（5154 行） |
| `simd_xsimd.h` | C++ 薄封装：`mpr::simd` 的类型别名与转发，语义全在 xsimd；xsimd 由 Conan 提供（`xsimd/14.3.0`） |
| `simd_xsimd_test.cpp` | 薄封装的用例：转发后的结果与标量写法逐位一致 |
| `simd_xsimd_ref.cpp` | 参考值生成器；不进 CMake，按 §4.6 用外部 xsimd 检出与 clang++ 编 |
| `probe.py` | 本机能力探测：CPU 架构、SIMD 扩展、NUMA 节点数与可见加速器，按 `capability.py` 算出 `kernel` / `fallback`（`python -m mpr.simd.probe`） |
| `probe_test.py` | 探测器的用例：名称归一、cpuinfo 解析、清单形状与渲染稳定性 |
| `capability.py` | 能力表：能力名与各平台探测键、分派层与降级目标；`select_kernel` 按本机能力挑内核 |
| `capability_test.py` | 能力表的用例：表自身完整、未知按不支持处理、分层回退 |
| `simd.md` | 路线图、功能清单、依赖、测试与 TODO |

## 构建与用例

```bash
zig test mpr/simd/simd_test.zig        # Zig 单独跑
zig build test                         # Zig 全量离线用例（含 mpr_simd）
cargo test -p quant1x-mpr simd         # Rust（AVX2 核按运行期检测选入，不需要 RUSTFLAGS）
go test ./mpr/simd                     # Go：amd64 上按运行期检测选汇编核或 *Go
debug_no_avx2=1 go test ./mpr/simd     # Go：强制走 *Go 兜底，跑同一套用例
go test ./mpr/simd -bench .            # Go：基准（汇编 vs Go 兜底）
GOOS=linux GOARCH=arm64 go test -c -o /tmp/simd.test ./mpr/simd   # Go：arm64 NEON
qemu-aarch64-static /tmp/simd.test     # 在 mpr/simd 目录里执行，用例按相对路径读 testdata/
python -m mpr.simd.probe_test          # 探测器用例
python -m mpr.simd.capability_test     # 能力表用例
python -m mpr.simd.probe               # 打印本机能力清单（--output 落文件）
conan create third_party/conan/xsimd          # 一次: 生成 pin 住 commit 的 xsimd 包
conan install . -s build_type=Release -s compiler.runtime=dynamic   # C++ 依赖（含 xsimd）
cmake --preset release-dynamic && cmake --build --preset release-dynamic
ctest --test-dir build/release-dynamic -C Release -R mpr_simd
```

参考值重生成（走同一个 Conan 包，目标默认不构建）：

```bash
cmake --build --preset release-dynamic --target mpr_simd_ref
./build/release-dynamic/Release/mpr_simd_ref.exe \
    mpr/simd/testdata/simd_xsimd_avx2.txt mpr/simd/testdata/simd_go_math.txt
```

口径与边界见 [simd.md](simd.md)。
