# `simd`：定长向量上的 batch 原语

一组与寄存器宽度无关的 batch 操作：逐元素算术、比较与选择、取整、类型转换、归约、
洗牌与对齐/非对齐读写。语义锚点是 C++ 的 xsimd 14.3.0；Zig / Go / Rust 三份对等实现
在 x86-64 AVX2 + FMA 下与锚点逐位一致，并共用一份参考值（§4.6）。Go 侧提供切片 API，
amd64 上汇编核随构建编入，首次调用按 `CPUID` + `XGETBV` 选路，缺 AVX2 + FMA 时走 Go 兜底。

## 1. 路线图

**语言角色（本模块的例外）**：按用户决定，本模块不走仓库默认的「Python spec → Rust 生产」
路线（[CONTRIBUTING.md](../../CONTRIBUTING.md) §2.2），而是以 **xsimd 14.3.0 的公开语义为锚点**，
Zig / Go / Rust 为对等实现。Python 列不参与本模块判定。锚点的版本与构建口径写在 §3；换版本或换
参考 ISA 必须同时重生成 §4.6 的参考值。

**当前位置**：Zig 的通用语义层已收口（含 8/16 位与洗牌），热点运算再分派到原生核：
`simd.zig` 是唯一入口，f32 / f64 在原生宽度上走 AVX2 / NEON，覆盖算术、FMA、开方、
`rsqrtApprox` / `reciprocalApprox`、绝对值、归约、读写与洗牌；其余运算与其余宽度
绑定 `simd_generic.zig`。
Go 侧已用 Plan 9 汇编覆盖 f32 / f64 核心、整数加减乘/最值、比较与选择、类型转换、截断与洗牌，
并补了点积/范数这类融合核；超越函数全部落地，其中 `exp` / `log` / `pow` 走 AVX2 主核，
`sin` / `cos` / `tan` 的归约（常规三支）与求值都走 AVX2 汇编核。arm64 的核心算术有 NEON 核，
超越函数仍是标量；两套指令集的结果都在 qemu 下与同一份参考值对拍。
Rust 侧语义层与 Go / Zig 对齐：`simd.rs` 是入口，`simd_generic.rs` 给可移植实现，
`simd_amd64.rs` 给 AVX2 核，与同一份参考值对拍；AVX2 核在运行期按 `avx2` + `fma` 选入，
缺一项走通用实现。
构建期探测已落地：能力表在 `mpr/simd/capability.py`，探测器是 `python -m mpr.simd.probe`（§5）。
运行时选核仍是待办。
剩余缺口与阻塞项见 §5。

| 阶段 | 语言（角色） | 载体 / 文件 | 状态 | 说明 |
| --- | --- | --- | --- | --- |
| spec 定语义 | Python（spec） | — | 未参与 | 本模块无 Python 语义，锚点是 xsimd，见上 |
| 对等实现 | Rust（技术储备） | `mpr/simd/simd.rs` + `simd_generic.rs` + `simd_amd64.rs` | 已落地 | f32 / f64 的算术与自增自减、FMA 家族、开方/hypot、取负/绝对值、最值/截断、取整、比较/选择、符号、余数、位运算、`exp` / `exp2` / `exp10` / `expm1` / `log` / `log2` / `log10` / `log1p`、`frexp` / `ldexp` / `cbrt` / `pow`、`sin` / `cos` / `sincos` / `tan`、反三角、双曲六则、`erf` / `erfc`、`tgamma` / `lgamma` 与谓词、整数批次的算术/最值/归约/移位/旋转/饱和与高低半乘。原生核 `simd_amd64.rs` 覆盖 f32 / f64 的加减乘除、FMA、开方、绝对值、min/max、`reduce_add`、洗牌、六个比较谓词与选择，运行期判 `avx2` + `fma` 后选中 |
| 规范锚点 | C++（xsimd 14.3.0） | 外部检出 `$XSIMD_ROOT/include` | 已落地 | 语义、常量与参考值的来源；本机锚定 commit `4ed4186e`；不随发行物分发 |
| 扩展 | Go（工具链 / 对等） | `mpr/simd/simd.go` + `simd_amd64.s` + `simd_arm64.s` | 已落地 | f32 / f64 核心、整数加减乘与最值、比较/选择/转换/截断/洗牌、指数与对数、幂与开方、三角、反三角、双曲、误差、伽马、归约与点积；amd64 运行期判 `avx2` + `fma` 后走汇编，arm64 的浮点算术、FMA、开方、绝对值、取负、最值、`reduce_add`、整数算术/最值/取负/绝对值/32 位截断、比较/选择/转换/截断/洗牌走 NEON，其余构建标量兜底 |
| 扩展 | Zig（技术储备） | `mpr/simd/simd.zig`（`mpr_simd`） | 已落地 | 106 个对拍运算名 + 洗牌组，10 种标量 |
| 加速 | Zig（AVX2 / NEON） | `mpr/simd/simd_amd64.zig` / `simd_arm64.zig`（入口与分派在 `simd.zig`） | 部分落地 | f32 / f64 原生宽度核；其余回落 `simd_generic.zig` |

## 2. 功能清单

**统一口径**：

- **元素类型**：`f32` / `f64` / `i8` / `i16` / `i32` / `i64` / `u8` / `u16` / `u32` / `u64`。
  8 / 16 位标量覆盖算术、比较、位运算、归约与转换；`to_float` 只对 32 / 64 位开放（xsimd 的
  `as_float` 没有窄类型）。`zip_hi/lo`、`slide_*`、`compress/expand` 与 8/16 位 `swizzle` 采用
  **本模块自定义的可移植语义**（xsimd 各 ISA 的实现不一致），不参与逐位对拍，只由单元用例约束。
- **批次长度**：2 的幂，上限 64。与 xsimd AVX2 对齐时，`f32` / `i32` / `u32` 取 8，
  `f64` / `i64` / `u64` 取 4；对拍只覆盖这组宽度。
- **整数溢出**：加、减、乘按二进制补码回绕；除法向零截断，除数为 0 不在契约内。
- **浮点比较**：IEEE 语义 —— NaN 与任何值比较为假，`neq` 为真。
- **`min` / `max`**：任一侧为 NaN、或两侧相等时返回**第一个参数**；`fmin` / `fmax` 是
  `min` / `max` 的别名（xsimd 如此），不是 C 的 `fmin` / `fmax`。
- **取整**：`ceil` / `floor` / `trunc` 保留 `-0.0` 的符号；`round` 半值远离零；
  `nearbyint` / `rint` 按最近偶数，NaN 会被静默化。
- **转换**：浮点转整数向零截断，NaN 与越界取该类型最小值（无符号取 0）；整数转浮点按
  最近偶数舍入。
- **归约**：`f32` 的 `reduce_add` 先并半、再把 4 个 lane 相邻两两相加（xsimd SSE3 的
  `hadd` 顺序）；其余类型按对半树。`reduce_min` / `reduce_max` 每层取 `min(高半, 低半)`。
  Go 的切片 API 先按整批 lane 取 min/max 再走这棵树，尾部顺序折叠，空切片返回 `+Inf` / `-Inf`。
- **洗牌**：`swizzle` 的索引按 lane 数取模；`rotate_left` / `rotate_right` 是整批移位的
  循环版本，`rotl` / `rotr` 是逐 lane 的位旋转。
- **超越函数**：`exp` / `exp2` / `log` / `log2` / `log10` 按 xsimd 的 common 实现逐式移植，
  包括它对次正规数的处理（f64 的指数位取缩放前的原始位模式），以保证与锚点逐位一致。
- **幂**：`pow` 由 `exp(y·log|x|)` 组合，按 xsimd 的规则先处理零底数与单位元 —— `x^±0`、
  `1^y`、`(-1)^±inf` 得 1；0 配正指数得 0；负底数只有整数指数才取实根（奇整数把结果取负），
  非整数指数返回全部位的 NaN；底数为 1 或指数为 0 时，另一侧即使是 NaN 也返回 1。
- **伽马函数的边界**：xsimd 的 `tgamma` 用「逐次减 1」的循环，x 很大时 `x - 1 == x` 会挂起；
  本模块在 `x > 36`（f32）/ `x > 173`（f64）直接返回 `inf`。xsimd 的 f64 `lgamma` 对
  `a < -34` 的混合批次会进入不收敛的循环；本模块对这些 lane 走反射式，不进入循环。
  对拍时这些输入被跳过（参考值生成器会挂起）。
- **不保证逐位一致的部分**：`rsqrt` / `reciprocal` 是精确实现；要 xsimd 那种 `rcpps` /
  `rsqrtps` 近似值用 `rsqrtApprox` / `reciprocalApprox`（只在原生宽度上走指令，其余回落精确）。
  NaN 的符号与载荷不属契约，对拍时只要求两侧同为 NaN。
- **点积的累加顺序**：`Dot*` 先用 FMA 按 lane 累加每个整批，再按 `reduce_add` 的归约树求和，
  不足一批的尾部按标量乘加顺序累加；`SumSquares*` 与 `Norm*` 复用同一顺序。xsimd 没有点积，
  这条是模块扩展，不与锚点对拍。
- **Go 的比较掩码**：`Cmp*` 用 `[]uint32`（f32）/ `[]uint64`（f64）承载每个 lane 的掩码，
  真为全 1、假为 0；`Select` 只看 lane 的最高位，与 `vblendvps` / `vblendvpd` 的语义一致。
- **Go 标量兜底的 1 ulp 差**：缺 AVX2 + FMA 的机器与 arm64 走标量路径，f32 的 fma 用 float64 模拟，
  极少数输入会与硬件 fma 差 1 ulp；`HypotF32` 的用例对这类路径放宽到 1 ulp，汇编路径仍逐位对拍。
- **Go 的整数覆盖**：8 位只有加减与最值（AVX2 没有字节乘法），16 / 32 位补齐乘法
  （`vpmullw` / `vpmulld`），64 位只有加减（64 位 `min` / `max` 需要 AVX-512 的
  `vpminsq` / `vpmaxsq`）。Go 的 f64 `rsqrt` / `reciprocal` 走精确的 `vsqrtpd` + `vdivpd`，
  没有 xsimd 那种「收窄到 f32 再近似」的分支。
- **Go 的 arm64 覆盖**：NEON 核做 f32 / f64 的加减乘除、FMA、开方、绝对值、取负、最值与
  `reduce_add`，整数的加减（8 位到 64 位）、16 / 32 位乘法、最值、取负、绝对值与 32 位截断，
  六个比较谓词、`Select`、`ToInt32` / `ToFloat32` / `WidenF32` / `NarrowF64`、浮点 `Clip`
  与 `Swizzle`（整批旋转复用同一入口）、`exp` / `exp2` / `log` / `log2` / `log10`、
  `sin` / `cos` / `tan` 的 f32 与 f64 求值与整批归约。`pow` 复用 log / exp 组合而成
  （`|base| → log → 乘指数 → exp`，再逐 lane 处理单位元与负底数），不是单支融合核；
  伽马、误差与双曲仍与 amd64 一样是标量。
  `min` / `max` 用 `FCMGT` / `VCMGT` /
  `VCMHI` + `VBIT` 拼出「NaN 或相等取第一个参数」，不用 `FMIN` / `FMAX`（后者返回非 NaN 的一侧），
  也不用 `VMIN` / `VMAX`（Go 的 arm64 汇编器没有有符号向量 min/max）。
  `ToInt32` 先用 `FCVTZS` 再修正越界：ARM 对正向溢出饱和到 `INT_MAX`，而 xsimd 一律给 `INT_MIN`。
  arm64 的 Go 编译器会把 `a + b*c` 融合成 FMA，标量算式里凡是「乘积再加减」都写成显式
  `math.FMA(x, y, 0)`，否则与 xsimd 的两步舍入差 1 ulp。

| 功能 | python（spec） | rust | c++ | go | zig | 状态 |
| --- | --- | --- | --- | --- | --- | --- |
| 类型构造与广播 | — | `splat` / `broadcast` | `batch` / `broadcast` | — | `Batch` / `BoolOf` / `splat` / `broadcast` | 已落地 |
| 对齐 / 非对齐读写 | — | `load` / `store`（等长数组） | `load` / `store` | — | `load` / `loadAligned` / `store` / `storeAligned` | 已落地 |
| 算术与自增自减 | — | `add` / `sub` / `mul` / `div` / `neg` / `incr` / `decr`（f32/f64 与 i8–u64） | `add` / `sub` / `mul` / `div` / `neg` | `Add/Sub/Mul/Div`（F32/F64）、`Neg`（F32/F64 与 I8–U64）、`Add/Sub`（I8/U8/I64/U64）、`Add/Sub/Mul`（I16/U16/I32/U32） | `add` / `sub` / `mul` / `div` / `neg` / `incr` / `decr` | 已落地 |
| 条件自增自减 | — | `incr_if` / `decr_if` | `incr_if` / `decr_if` | — | `incrIf` / `decrIf` | 已落地 |
| 饱和、平均、高低半乘 | — | `sadd` / `ssub` / `avg` / `avgr` / `mul_hi` / `mul_lo` | `sadd` / `ssub` / `avg` / `avgr` / `mul_hi` / `mul_lo` | — | `sadd` / `ssub` / `avg` / `avgr` / `mulHi` / `mulLo` | 已落地 |
| FMA 家族 | — | `fma` / `fms` / `fnma` / `fnms` / `fmas` | `fma` / `fms` / `fnma` / `fnms` / `fmas` | `FMAF32` / `FMAF64` | `fma` / `fms` / `fnma` / `fnms` / `fmas` | 已落地 |
| 绝对值、平方根、hypot、fdim、fmod | — | `abs`（浮点与整数）/ `sqrt` / `hypot` / `fdim` / `fmod` | `abs` / `sqrt` / `hypot` / `fdim` / `fmod` | `AbsF32` / `AbsF64`、`AbsI8` / `AbsI16` / `AbsI32` / `AbsI64`、`SqrtF32` / `SqrtF64`、`HypotF32` / `HypotF64` | `abs` / `sqrt` / `hypot` / `fdim` / `fmod` | 已落地 |
| 最小 / 最大 / 截断 | — | `min` / `max` / `clip`（f32/f64 与整数） | `min` / `max` / `clip` | `Min` / `Max`（F32/F64/I8–I32/U8–U32）、`MinI64` / `MaxI64`、`MinU64` / `MaxU64`、`Clip`（F32/F64/I32/U32） | `min` / `max` / `clip` | 已落地 |
| 取整 | — | `ceil` / `floor` / `trunc` / `round` / `nearbyint` / `rint` | `ceil` / `floor` / `trunc` / `round` / `nearbyint` / `rint` | `Floor` / `Ceil` / `Trunc` / `Round` / `Nearbyint`（F32/F64） | `ceil` / `floor` / `trunc` / `round` / `nearbyint` / `rint` | 已落地 |
| 指数与对数 | — | `exp` / `exp2` / `exp10` / `expm1` / `log` / `log2` / `log10` / `log1p` | `exp` / `exp2` / `exp10` / `expm1` / `log` / `log2` / `log10` / `log1p` | `ExpF32` / `ExpF64`、`Exp2F32` / `Exp2F64`、`Exp10F32` / `Exp10F64`、`Expm1F32` / `Expm1F64`、`LogF32` / `LogF64`、`Log2F32` / `Log2F64`、`Log10F32` / `Log10F64`、`Log1pF32` / `Log1pF64` | `exp` / `exp2` / `exp10` / `expm1` / `log` / `log2` / `log10` / `log1p` | 已落地 |
| 幂与开方 | — | `pow` / `cbrt` | `pow` / `cbrt` | `PowF32` / `PowF64`、`CbrtF32` / `CbrtF64` | `pow` / `cbrt` | 已落地 |
| 倒数与平方根倒数 | — | `reciprocal` / `rsqrt`（精确）、`rsqrt_approx` / `reciprocal_approx` | `reciprocal` / `rsqrt` | `ReciprocalF32` / `RsqrtF32`（`vrcpps` / `vrsqrtps`）、`ReciprocalF64` / `RsqrtF64`（`vdivpd` / `vsqrtpd`） | `reciprocal` / `rsqrt`（精确）、`reciprocalApprox` / `rsqrtApprox`（原生近似） | 已落地（Go / Zig 的 f32 走近似指令、f64 精确；Rust 精确与近似分开） |
| 三角（正弦 / 余弦 / 正切） | — | `sin` / `cos` / `sincos` / `tan` | `sin` / `cos` / `sincos` / `tan` | `SinF32` / `CosF32` / `SinF64` / `CosF64`、`TanF32` / `TanF64`、`SincosF32` / `SincosF64` | `sin` / `cos` / `sincos` / `tan` | 已落地 |
| 反三角 | — | `asin` / `acos` / `atan` / `atan2` | `asin` / `acos` / `atan` / `atan2` | `AsinF32` / `AsinF64`、`AcosF32` / `AcosF64`、`AtanF32` / `AtanF64`、`Atan2F32` / `Atan2F64` | `asin` / `acos` / `atan` / `atan2` | 已落地 |
| 双曲函数 | — | `sinh` / `cosh` / `tanh` / `asinh` / `acosh` / `atanh` | `sinh` / `cosh` / `tanh` / `asinh` / `acosh` / `atanh` | `SinhF32` / `SinhF64`、`CoshF32` / `CoshF64`、`TanhF32` / `TanhF64`、`AsinhF32` / `AsinhF64`、`AcoshF32` / `AcoshF64`、`AtanhF32` / `AtanhF64` | `sinh` / `cosh` / `tanh` / `asinh` / `acosh` / `atanh` | 已落地 |
| 误差函数 | — | `erf` / `erfc` | `erf` / `erfc` | `ErfF32` / `ErfcF32`、`ErfF64` / `ErfcF64` | `erf` / `erfc` | 已落地 |
| 伽马函数 | — | `tgamma` / `lgamma` | `tgamma` / `lgamma` | `TgammaF32` / `TgammaF64`、`LgammaF32` / `LgammaF64` | `tgamma` / `lgamma` | 已落地 |
| 浮点分解与余数 | — | `frexp` / `ldexp` / `nextafter` / `remainder` | `frexp` / `ldexp` / `nextafter` / `remainder` | — | `frexp` / `ldexp` / `nextafter` / `remainder` | 已落地 |
| 符号与符号位 | — | `sign` / `signnz` / `copysign` / `bitofsign` | `sign` / `signnz` / `copysign` / `bitofsign` | — | `sign` / `signnz` / `copysign` / `bitofsign` | 已落地 |
| 比较与选择 | — | `eq` / `neq` / `lt` / `le` / `gt` / `ge` / `select` | `eq` / `neq` / `lt` / `le` / `gt` / `ge` / `select` | `CmpEq/Ne/Lt/Le/Gt/Ge`（F32/F64）、`Select`（F32/F64） | `eq` / `neq` / `lt` / `le` / `gt` / `ge` / `select` | 已落地 |
| 逻辑归约 | — | `all` / `any` / `none` / `count` | `all` / `any` / `none` / `count` | — | `all` / `any` / `none` / `count` | 已落地 |
| 位运算 | — | `bitwise_and` / `bitwise_or` / `bitwise_xor` / `bitwise_not` / `bitwise_andnot` | `bitwise_*` | — | `bitwiseAnd` / `bitwiseOr` / `bitwiseXor` / `bitwiseNot` / `bitwiseAndNot` | 已落地 |
| 移位与位旋转 | — | `shl` / `shr` / `shl_var` / `shr_var` / `rotl` / `rotr`；`popcount` | `bitwise_lshift` / `bitwise_rshift` / `rotl` / `rotr` | — | `bitwiseLshift` / `bitwiseRshift` / `rotl` / `rotr` | 已落地 |
| 类型转换 | — | `batch_cast` / `to_int` / `to_float` / `bitwise_cast` | `batch_cast` / `to_int` / `to_float` / `bitwise_cast` | `ToInt32` / `ToFloat32` / `WidenF32` / `NarrowF64` | `batchCast` / `toInt` / `toFloat` / `bitwiseCast` | 已落地 |
| 谓词 | — | `isnan` / `isinf` / `isfinite` / `is_flint` | `isnan` / `isinf` / `isfinite` / `is_flint` | — | `isnan` / `isinf` / `isfinite` / `isFlint` | 已落地 |
| 归约 | — | `reduce_add` / `reduce_mul` / `reduce_min` / `reduce_max`（f32/f64 与 i8–u64） | `reduce_add` / `reduce_mul` / `reduce_min` / `reduce_max` | `ReduceAddF32` / `ReduceAddF64`、`ReduceMulF32` / `ReduceMulF64`、`ReduceMinF32` / `ReduceMinF64`、`ReduceMaxF32` / `ReduceMaxF64` | `reduceAdd` / `reduceMul` / `reduceMin` / `reduceMax` | 已落地 |
| 点积与范数（模块扩展） | — | `dot` / `sum_squares` / `norm` | — | `DotF32` / `DotF64`、`SumSquaresF32` / `SumSquaresF64`、`NormF32` / `NormF64` | — | 已落地（Go / Rust） |
| 洗牌与整批旋转 | — | `swizzle` / `rotate_left` / `rotate_right` | `swizzle` / `rotate_left` / `rotate_right` | `Swizzle`（F32/F64）、`RotateLeft` / `RotateRight`（F32/F64） | `swizzle` / `rotateLeft` / `rotateRight` | 已落地 |
| 矩阵转置 | — | `transpose` | `transpose` | — | `transpose` | 已落地 |
| 交错与滑动 | — | `zip_hi` / `zip_lo` / `slide_left` / `slide_right` | `zip_hi` / `zip_lo` / `slide_left` / `slide_right` | — | `zipHi` / `zipLo` / `slideLeft` / `slideRight` | 已落地（模块自定义语义，不参与对拍） |
| 掩码压缩与展开 | — | `compress` / `expand` | `compress` / `expand` | — | `compress` / `expand` | 已落地（模块自定义语义，不参与对拍） |
| 杂项 API | — | `rem` / `get` / `insert` / `is_even` / `is_odd` / `countl_zero` / `countl_one` / `countr_zero` / `countr_one` / `infinity` | `mod` / `get` / `insert` / `is_even` / `is_odd` / `countl_*` / `countr_*` / `infinity` | — | `mod` / `get` / `insert` / `isEven` / `isOdd` / `countlZero` / `countlOne` / `countrZero` / `countrOne` / `infinity` / `minusInfinity` | 已落地 |
| 8 / 16 位标量 | — | `i8` / `u8` / `i16` / `u16` | `int8_t` / `int16_t` 等 | `I8` / `U8` / `I16` / `U16` | `@Vector` 的 i8–u16 | 已落地 |

> 状态按整行合计：C++（锚点）与 Zig 全量覆盖；Go / Rust 的缺口写在各自的格子里。`python`
> 列不参与本模块判定。

### 2.1 指令集与语言实现对照

**列口径**：`x86-64` 指 AMD64 / AVX2 + FMA（AMD 与 Intel 同一套指令）；`arm64` 指 AArch64 NEON。
C++ 列就是锚点 xsimd 14.3.0；Rust 列写入口 `simd.*`，标「原生核」的走 `simd_amd64.rs`，其余是
`simd.rs` 与 `simd_generic.rs` 的可移植路径。Zig 列写入口 `simd.*`，标「原生核」的走 AVX2 / NEON，
标「通用」的绑定 `simd_generic.zig`；Go 列写导出的函数名，amd64 上按运行期检测走 Plan 9 汇编，
其余构建是标量。没有单条指令的标「多项式 / 多条」。

| 功能 | x86-64（AMD64）指令 | ARM64（NEON）指令 | C++ | Rust | Zig | Go |
| --- | --- | --- | --- | --- | --- | --- |
| f32 加 / 减 / 乘 / 除 | `vaddps` / `vsubps` / `vmulps` / `vdivps` | `fadd` / `fsub` / `fmul` / `fdiv` | `xsimd::add` 等 | `add` / `sub` / `mul` / `div`（原生核） | `simd.add` 等（原生核） | `AddF32` / `SubF32` / `MulF32` / `DivF32` |
| f64 加 / 减 / 乘 / 除 | `vaddpd` / `vsubpd` / `vmulpd` / `vdivpd` | `fadd` / `fsub` / `fmul` / `fdiv`（`.2d`） | `xsimd::add` 等 | `add` / `sub` / `mul` / `div`（原生核） | `simd.add` 等（原生核） | `AddF64` / `SubF64` / `MulF64` / `DivF64` |
| FMA | `vfmadd132ps/pd`、`vfnmadd` | `fmla` / `fmls` | `xsimd::fma` 等 | `fma`（原生核） | `simd.fma`（原生核） | `FMAF32` / `FMAF64`（`vfmadd231ps/pd`） |
| 平方根 | `vsqrtps` / `vsqrtpd` | `fsqrt` | `xsimd::sqrt` | `sqrt`（原生核） | `simd.sqrt`（原生核） | `SqrtF32` / `SqrtF64`；`Hypot*` = `vmul` + `vfmadd` + `vsqrt` |
| 平方根倒数（近似） | `vrsqrtps`（f64 先 `vcvtpd2ps` → `vrsqrtps` → `vcvtps2pd`） | `frsqrte`（`.4s` / `.2d`） | `xsimd::rsqrt` | `rsqrt_approx`（f32 原生核） | `simd.rsqrtApprox`（原生核） | `RsqrtF32`（`vrsqrtps`）；f64 无近似指令，`RsqrtF64` 走 `vsqrtpd` + `vdivpd` |
| 倒数（近似） | `vrcpps`（f64 用精确除法） | `frecpe`（`.4s` / `.2d`） | `xsimd::reciprocal` | `reciprocal_approx`（f32 原生核） | `simd.reciprocalApprox`（原生核） | `ReciprocalF32`（`vrcpps`）；`ReciprocalF64` 走 `vdivpd` |
| 最小值 / 最大值 | `vminps` / `vmaxps`、`vminpd` / `vmaxpd` | `fmin` / `fmax`（`.4s` / `.2d`） | `xsimd::min` / `max` | `min` / `max`（原生核） | `simd.min` / `max`（通用 `select`） | `Min` / `Max`（F32/F64）；整数用 `vpmins*/vpmaxs*`，i64 用 `vpcmpgtq` + `vblendvpd`（u64 先 `vpxor` 翻符号位）；`AbsI64` 同法拼出；`Clip` = `vmaxps` + `vminps`（整数用 `vpmaxs*` + `vpmins*`） |
| 绝对值 | `vandps` / `vandpd`（清符号位） | `fabs` | `xsimd::abs` | `abs`（原生核） | `simd.abs`（原生核） | `AbsF32` / `AbsF64`（`vandps/pd` 清符号位）、`NegF32` / `NegF64`（`vxorps/pd`） |
| 比较 | `vcmpps` / `vcmppd` | `fcmeq` / `fcmgt` / `fcmge` | `xsimd::eq` 等 | `eq` 等（通用） | `simd.eq` 等（通用） | `CmpEq/Ne/Lt/Le/Gt/Ge`（`vcmpps/pd`） |
| 选择 | `vblendvps` / `vblendvpd` | `bsl` / `bit` | `xsimd::select` | `select`（通用） | `simd.select`（通用） | `SelectF32` / `SelectF64`（`vblendvps/pd`） |
| 整数加 / 乘 | `vpaddd/q` / `vpmulld` | `add` / `mul` | `xsimd::add` / `mul` | `add` / `mul`（通用） | `simd.add` / `mul`（通用） | `Add/Sub/Mul`（I16/U16/I32/U32）、`Add/Sub`（I64/U64）、`Neg`（`vpsub*`）、`Abs`（`vpabs*`） |
| 归约求和 | `vextractf128` + `vaddps` + `vhaddps` | `faddp` / `addv` | `xsimd::reduce_add` | `reduce_add`（原生核） | `simd.reduceAdd`（原生核） | `ReduceAddF32` / `ReduceAddF64`、`ReduceMulF32` / `ReduceMulF64`、`ReduceMinF32` / `ReduceMinF64`、`ReduceMaxF32` / `ReduceMaxF64` |
| 点积 / 范数 | `vfmadd231ps/pd` + `vextractf128` + 归约 | — | — | `dot` / `norm`（通用归约） | `dot` / `norm`（通用归约） | `DotF32` / `DotF64`（`vfmadd231ps/pd` 累加后归约） |
| 取整 | `vroundps` / `vroundpd`（imm 0/1/2/3） | `frintn` / `frintm` / `frintp` / `frintz` | `xsimd::floor` 等 | `ceil` / `floor` 等（通用） | `simd.floor` 等（通用） | `Floor` / `Ceil` / `Trunc` / `Nearbyint`（F32/F64）；`Round` 是 common 实现：abs + `ceil` + 「`ceil-0.5 > v` 时退一格」的 `vblendvps` + copysign |
| 指数 / 对数 | 多项式，多条 `vfmadd` / `vdivps` | 多项式，多条 `fmla` / `fdiv` | `xsimd` common | `exp` / `log` 等（通用, common 多项式） | `simd.exp` 等（通用, common 多项式） | `ExpF32` / `ExpF64`、`Exp2F32` / `Exp2F64`（`vroundps/pd` + `vfmadd` + `vpslld/q` 缩放）；`Exp10*`、`Expm1*`、`Log1p*` 走同一套归约的多项式；`LogF32` / `LogF64`、`Log2F32` / `Log2F64`、`Log10F32` / `Log10F64`（`vpsrld/q` 拆阶码 + 有理逼近，`1.5*2^52` 魔数把 int64 转 double） |
| 三角 / 反三角 / 双曲 / 误差 / 伽马 | 多项式 + `vroundps` + `vblendvps`；大参数按 fdlibm 归约 | 多项式 + `frintz` + `bsl` | `xsimd` common | `sin` 等（通用, common 多项式） | `simd.sin` 等（通用, common 多项式） | `SinF32` / `CosF32` / `TanF32` / `SincosF32` 与 f64 同：`trigReduceBlock*` 在汇编里完成 abs、整批分支与 ≤20π 的归约，`sinEvalBlock*` / `cosEvalBlock*` / `tanEvalBlock*` 完成多项式与象限选择；`mediumpi` 走 `trigMediumF64` 或 Go 循环。`Asin*` / `Acos*` / `Atan*` / `Atan2*`、`Sinh*` / `Cosh*` / `Tanh*` / `Asinh*` / `Acosh*` / `Atanh*`、`Erf*` / `Erfc*`、`Tgamma*` / `Lgamma*` 走 Go 的多项式 |
| 幂 | `vmulps` + `vroundps`（奇偶）+ `vblendvps`，log / exp 各一组 `vfmadd` | `fmul` + `frintz` + `bsl`，各一组 `fmla` | `xsimd::pow` | `pow`（复用通用 log / exp） | `simd.pow`（复用通用 log / exp） | `PowF32` / `PowF64`（log / exp 主核内联，`vroundps` 取整判奇偶，`vblendvps` 收尾）；`Cbrt*` 是 frexp 拆阶码 + 多项式 + 牛顿迭代 |
| 洗牌 | `vpermps` / `vpshufb` | `tbl` / `zip1` / `zip2` | `xsimd::swizzle` 等 | `swizzle`（原生核） | `simd.swizzle`（原生核）；`zip/slide/compress/expand` 仍为通用 | `SwizzleF32`（`vpermps`）；f64 没有 qword 变址 permute，`SwizzleF64` 用成对 32 位索引复用 `vpermps` |
| 浮点 / 整数转换 | `vcvttps2dq` / `vcvtdq2ps` | `fcvtzs` / `scvtf` | `xsimd::batch_cast` | `batch_cast` 等（通用） | `simd.batchCast`（通用） | `ToInt32` / `ToFloat32`（`vcvttps2dq` / `vcvtdq2ps`）、`WidenF32` / `NarrowF64`（`vcvtps2pd` / `vcvtpd2ps`） |
| 读写 | `vmovups` / `vmovaps` | `ldr` / `str`（`q`） | `xsimd::load` / `store` | `load` / `store`（等长数组） | `simd.load` / `store`（原生核） | — |
| 8 / 16 位算术 | `vpaddb/w`、`vpmullw` | `add` / `mul` | `xsimd::add` / `mul` | `add` / `mul`（通用） | `simd.add` / `mul`（通用） | `Add/Sub`（I8/U8）、`Add/Sub/Mul`（I16/U16）、`Min` / `Max` |
| popcount | AVX2 无单条；SWAR / 标量 | `cnt` | `xsimd::popcount` | `popcount`（通用） | `simd.popcount`（通用） | — |

> 表里的 Zig 列统一写入口 `simd.*`：标「原生核」的运算只在 f32 / f64 的原生宽度上走
> AVX2 / NEON，其余类型、其余宽度与标「通用」的运算绑定 `simd_generic.zig`。通用实现同样是
> `@Vector` 代码，LLVM 会按目标 CPU 生成 AVX2 / NEON 指令，只是没有本表的显式 ISA 分支。
> 多项式类运算（`exp` / `log` / 三角 / 误差 / 伽马）因此留在通用实现里：它们已经是同一批
> FMA 指令，再包一层原生核实测没有收益（§4.5 与 `labs/bench/simd`）；只有语义上必须用特定
> 指令的 `rsqrtApprox` / `reciprocalApprox` 才单列原生核。
> Rust 列不同：`simd_amd64.rs` 编进默认构建，核函数带 `#[target_feature(enable = "avx2,fma")]`，
> 调用点由 `use_avx2()`（`is_x86_feature_detected!` 判 `avx2` + `fma`，首次调用做 CPUID 与
> `XGETBV`，之后读缓存）在运行期选核，缺一项就走 `simd_generic.rs`，单个产物在缺扩展的
> x86-64 上不会执行到未支持指令。Go 同口径：汇编核随 amd64 构建编入，首次调用按 `CPUID` 与
> `XGETBV` 判 `avx2` + `fma`，缺一项走 Go 兜底。Zig 按目标 CPU 在编译期选核，运行期只提供
> `hostBackend()` 供核对；要在一份产物里同时含两套核，走 §5 的双对象路径。arm64 只用到基线 NEON，属 ARMv8-A 强制项，两种做法
> 都没有这个问题。
> Rust / Go 列只列已落地的核。Go 在 arm64 上另有 NEON 核：加减乘除、FMA、开方、绝对值、
> 取负、最值与 `reduce_add`，其余仍是标量；两套核的语义与同一份参考值对拍。

## 3. 依赖

**出向依赖（本模块依赖的东西）**：

| 依赖项 | 版本 / 来源 | 用途 | 适用语言 | 约束与备注 |
| --- | --- | --- | --- | --- |
| xsimd | 14.3.0（commit `4ed4186e`），BSD-3-Clause，外部检出 | 语义锚点与参考值生成 | C++（仅测试工具） | 不进入 CMake / Conan，不随发行物分发；`simd_xsimd_ref.cpp` 通过 `-I $XSIMD_ROOT/include` 取头文件 |

Zig / Go / Rust 运行时不依赖三方库，只用标准库。

**入向依赖（谁依赖本模块）**：

| 调用方 | 用途 | 备注 |
| --- | --- | --- |
| — | 尚无调用方 | 新增调用方时在这里补一行 |

## 4. 测试

### 4.1 单元测试

| 语言 | 测试文件 | 用例数 | 运行命令 |
| --- | --- | --- | --- |
| Python（spec） | — | — | 未参与 |
| Python（探测器） | `mpr/simd/probe_test.py` | 38 | `python -m mpr.simd.probe_test` |
| Python（能力表） | `mpr/simd/capability_test.py` | 21 | `python -m mpr.simd.capability_test` |
| Rust | `mpr/simd/simd.rs`（内联 `#[cfg(test)]`） | 54 | `cargo test -p quant1x-mpr simd` |
| C++ | `mpr/simd/simd_xsimd_ref.cpp` | 0（参考值生成器，不是用例） | 见 §4.6 |
| Go | `mpr/simd/simd_test.go` + `simd_math_test.go` + `simd_dispatch_test.go` | 40 | `go test ./mpr/simd`（运行期选核）；`debug_no_avx2=1 go test ./mpr/simd` 让整套用例走 Go 兜底 |
| Go（arm64） | 同一批用例 | 39 | `GOOS=linux GOARCH=arm64 go test -c -o /tmp/simd.test ./mpr/simd`，再在 arm64 或 `qemu-aarch64-static` 下执行 `simd.test`（需在 `mpr/simd` 目录里跑，用例按相对路径读 `testdata/`） |
| Zig | `mpr/simd/simd_test.zig` | 17 | `zig test mpr/simd/simd_test.zig` |
| Zig（双对象） | `mpr/simd/simd_avx2_test.zig` | 1 | `zig build test`（用例链接按 AVX2 编译的目标文件；本机不支持 AVX2 时跳过） |

十六个 Zig 用例：与参考值逐行对拍、负零与 NaN 的取负/取最值、零值取整、指数与对数、幂与开方、三角、反三角与双曲、误差函数、伽马函数、倒数/平方根倒数/转置、8/16 位标量、其余洗牌、补充 API、整数除法截断、读写与洗牌、分派入口与通用实现的逐 lane 对齐。

三十九个 Go 用例：f32 / f64 的逐元素算术（覆盖整批、尾部与非对齐起点）、开方与近似倒数（容差 1.5e-3）、FMA 单次舍入、`min` / `max` 的 NaN 与 ±0 取值、各宽度整数的回绕、取负与绝对值（含最小值回绕）、最值（i64 / u64 各单独一组）、浮点绝对值与按位取负、六个比较谓词（含 NaN 与 ±0）、选择只看掩码最高位、浮点/整数转换（截断、越界取 `MinInt32`、收窄溢出为 ±inf）、`Clip` 的边界与 NaN（浮点与 i32/u32）、按 lane 循环移位（含索引取模与负位移）、洗牌索引不足时 panic、点积/平方和/范数的累加顺序、乘积累积顺序、`exp` / `log` / `exp2` / `log2` / `log10` / `exp10` / `expm1` / `log1p` / `cbrt` / `round` / 取整四则与参考值逐位对拍（含尾部）、`hypot` 的 1 ulp 放宽、`pow` 在 0 底数 / 负底数 / 奇偶整数指数 / NaN 上的全部位对拍（含标量兜底逐条复核）、重叠写入、归约与乘积累积顺序（与 xsimd 的归约树逐位相同）、`reduce_min` / `reduce_max` 按整批对拍与空切片 / 跨批 / 尾部的边界、空切片、f32/f64 的正弦/余弦/正切/sincos、反三角四则、双曲六则、`erf` / `erfc`、`tgamma` / `lgamma` 与 xsimd 的整批对拍、以及同 libm 的抽样对照。

### 4.2 覆盖率

| 语言 | 工具 | 门槛 | 运行命令 |
| --- | --- | --- | --- |
| Python | `ruff` ＋ `pyright` | `python -m ruff check mpr/simd/probe*.py` ＋ `python -m pyright mpr/simd/probe*.py` | 只查探测器工具，语义不参与 |
| Rust | — | 未设门槛 | `cargo test -p quant1x-mpr` |
| C++ | — | — | 未参与 |
| Go | `go test -cover` | 未设门槛 | `go test ./mpr/simd -cover`（约 76.6%，汇编核执行）；`debug_no_avx2=1 go test ./mpr/simd -cover`（约 85.8%，Go 兜底执行）；两种口径合起来才覆盖两条路径 |
| Zig | 待定 | 未设门槛 | 本仓未接入 |

### 4.3 重复度

本模块不涉及（本仓未引入重复度门禁）。C++ 参考生成器与 Zig 实现各自维护同一批样本，
属于对拍的两侧，不是可合并的重复代码。

### 4.4 静态检查

| 语言 | 工具 | 运行命令 | 备注 |
| --- | --- | --- | --- |
| Python | — | — | 未参与 |
| Rust | `cargo fmt --check` ＋ `cargo clippy` | `cargo fmt --check -p quant1x-mpr` ＋ `cargo clippy -p quant1x-mpr --all-targets -- -D warnings`；`RUSTFLAGS="-C target-feature=+avx2,+fma"` 的整包构建也须通过 | |
| C++ | clang-format | `clang-format --dry-run -Werror mpr/simd/simd_xsimd_ref.cpp` | 本仓未把该文件纳入 CMake；现有文件尚未按 `.clang-format` 重排，`-Werror` 会报格式差异 |
| Go | `gofmt -l` ＋ `go vet` | `gofmt -l mpr/simd/` ＋ `go vet ./mpr/simd`；arm64 再加 `GOARCH=arm64 go vet ./mpr/simd` | |
| Zig | `zig fmt --check` | `zig fmt --check mpr/simd/` | |

### 4.5 基准测试

| 语言 | 基准路径 | 指标 | 基线（含环境与 commit） | 运行命令 |
| --- | --- | --- | --- | --- |
| Zig | `labs/bench/simd/simd_bench.zig` | `ns / 元素`：add / mul / fma / min / rsqrtApprox / swizzle / reduce / exp | i7-12700T / Windows 11，Zig 0.17.1 `-O ReleaseFast`；结论见 [README](../../labs/bench/simd/README.md) | `zig build simd-bench -Doptimize=ReleaseFast` |
| Go | `mpr/simd/simd_bench_test.go` | `ns/op` 与 `MB/s`：add / mul / fma / sqrt / reduce / cmp / select / clip / swizzle / 点积 / exp / log / exp2 / log2 / log10 / hypot / pow / sin，均与同规模的标量循环对照 | i7-12700T / Windows 11，Go 1.27.3，1024 元素（L1 常驻） | `GOAMD64=v3 go test ./mpr/simd -bench . -benchtime 400ms -count 3` |

结论：相对标量循环，SIMD 在算术上约 2×、归约约 4.6×、`exp` 约 7×、整段归一化
`series_zscore` 约 3.1×、`exp_log` 约 3.6×，`rolling_vol(window=20)` 约 1.4×；
相对 `simd.generic`，原生核只在 `rsqrtApprox` 的近似指令上再快约 1.5×，其余持平。
详见 `labs/bench/simd/README.md`。

Go 侧（1024 元素，取三次中位数）：`AddF32` 约 62 ns 对 145 ns（2.3×）、`AddI32` 约 81 ns 对 133 ns（1.6×）、
`AddF64` 约 135 ns 对 158 ns（1.2×）、`CmpGtF32` 约 70 ns 对 137 ns（2.0×）、
`SelectF32` 约 93 ns 对 137 ns（1.5×）、`ClipF32` 约 78 ns 对 140 ns（1.8×）、
`SwizzleF32` 约 64 ns 对 518 ns（8.1×，标量按下标取值无法掩盖访存延迟）、`ReduceAddF32` 约 68 ns 对 483 ns（7.1×）、
`DotF32` 约 84 ns 对 455 ns（5.4×）、`ExpF32` 约 334 ns 对 4710 ns（14.1×）、`LogF32` 约 671 ns 对 5651 ns（8.4×）、
`LogF64` 约 1508 ns 对 5257 ns（3.5×）、`Exp2F32` 约 346 ns 对 27904 ns（80×，对标 `math.Exp2`）、`Log2F32` 约 1307 ns 对 53657 ns（41×，对标 `math.Log2`）、`Log10F32` 约 1421 ns 对 9646 ns（6.8×）、`PowF32` 约 2486 ns 对 49932 ns（20×，对标 `math.Pow`）、`PowF64` 约 6259 ns 对 22589 ns（3.6×，对标 `math.Pow`）。`HypotF32` 没有收益：约 321 ns 对 164 ns，瓶颈是 `vsqrtps` 的吞吐，8 lane 一次开方并不比标量开方划算。三角的 f32 求值已走 AVX2 汇编核（`sinEvalBlockF32` / `cosEvalBlockF32`）；归约的常规三支（≤π/4、≤π/2、≤20π）也搬进了汇编（`trigReduceBlockF32` / `trigReduceBlockF64`），一批一次调用完成取绝对值、整批分支判定与象限/主值计算，超出 20π 才回落 Go 的 `mediumpi` / fdlibm 分支。实测 `SinF32` 约 4.5 µs 对 23.6 µs（约 5.2×），`SinF64` 约 8.5 µs（此前 14–15 µs）；f64 仍略慢于 `math.Sin` 的 6.0 µs，剩下的开销是 4 lane 批次一次调用的固定成本与主值/象限的访存往返。`tan` 的求值核也已补齐（f32 / f64）。
把工作集放大到 16K 元素（L2 常驻）后，add 两端都受加载/存储带宽限制，差距收敛到 1.0–1.2×；
reduce 仍是 7× 左右（1.2 µs 对 9.0 µs）。

### 4.6 契约 / 一致性测试

| 场景 | 测试位置 | 断言内容 | 运行命令 |
| --- | --- | --- | --- |
| Zig 与 xsimd 对同一批输入求值 | `mpr/simd/simd_test.zig` | 5154 行原始位模式逐位一致（洗牌组为模块自定义语义，另有用例）；两侧同为 NaN 时视为相等 | `zig test mpr/simd/simd_test.zig` |
| Go 的 `SinF32` / `CosF32` 与 xsimd 对同一批输入求值 | `mpr/simd/simd_math_test.go` | `testdata/simd_xsimd_avx2.txt` 的 `sin` / `cos`（f32 8 行、f64 16 行）、`tan`、`sincos_sin` / `sincos_cos` 逐位一致（同一 SplitMix64 语料） | `GOAMD64=v3 go test ./mpr/simd -run 'TestTrig|TestTanSincos'` |
| Rust 与 xsimd 对同一批输入求值 | `mpr/simd/simd.rs` 内联用例 | 与生成器同一算法重建 64 个标量语料, 比对 neg / abs / add / sub / mul / div / min / max / fma 家族 / sqrt / hypot / fdim / fmod / remainder / nextafter / clip / incr(_if) / decr(_if) / 取整六则 / 符号四则 / 类型构造与广播 / 读写 / 逻辑归约 / 转换四则 / 转置 / 交错与滑动 / 压缩与展开 / 杂项 API / 位运算五则 / `exp` / `exp2` / `exp10` / `expm1` / `log` / `log2` / `log10` / `log1p` / `frexp` / `ldexp` / `cbrt` / `pow` / `sin` / `cos` / `sincos` / `tan` / 反三角四则 / 双曲六则 / `erf` / `erfc` / `tgamma` / `lgamma` / 四个归约 / i8–u64 全宽度的算术、最值、自增自减、归约、移位/旋转、popcount、饱和加减、平均与高低半乘 / 四个谓词与六个比较谓词、select 的位模式 | `cargo test -p quant1x-mpr simd` |
| Go 的超越函数、`hypot` / `pow` 与归约与 xsimd 对同一批输入求值 | `mpr/simd/simd_math_test.go` | `testdata/simd_go_math.txt` 的 3504 行逐位一致：14 种一元运算 × f32 / f64 各 64（含 `exp10` / `expm1` / `log1p` / `cbrt` / `round`），128 行 hypot、1536 行 pow，以及 48 行 `reduce_min` / `reduce_max`（f32 每 8 lane、f64 每 4 lane 一行） | `GOAMD64=v3 go test ./mpr/simd -run 'Test(Math|Hypot|Pow|ReduceMinMax)Golden'` |

对拍样本：每种类型 64 个标量，前 20–32 个是边界值（±0、次正规、最小正规、±1、半值、
2^23 / 2^24 / 2^31 / 2^53 / 2^63、最大有限值、±inf、qNaN / sNaN），其余由 SplitMix64
确定性补足并限制在有限区间。`pow` 的每个底数与 12 个固定指数配对（±0、±1、2、3、0.5、
-0.5、123、±inf、qNaN），覆盖零底数、负底数、奇偶整数指数与非数指数。两侧用同一个生成
算法，参考值文件由 C++ 侧产出：

```bash
mkdir -p zig-out/bin
clang++ -std=c++20 -O2 -mavx2 -mfma -ffp-contract=off -DSIMD_XSIMD_REF_BUILD \
    -I $XSIMD_ROOT/include mpr/simd/simd_xsimd_ref.cpp -o zig-out/bin/simd_xsimd_ref
zig-out/bin/simd_xsimd_ref mpr/simd/testdata/simd_xsimd_avx2.txt mpr/simd/testdata/simd_go_math.txt
```

`-ffp-contract=off` 是口径的一部分：它阻止编译器把普通的 `a*b+c` 融合成 FMA，融合只出现在
xsimd 显式调用 `fma` / `fnma` 的地方。换 xsimd 版本、换 ISA 或改编译选项，都要重生成参考值。

`zig test -O ReleaseFast` 下连 NaN 的符号与载荷都与参考值一致；默认 Debug 构建用 LLVM 的软件
fma，`fnma` / `fnms` 在 NaN 输入上的符号可能与硬件的 `vfnmadd` / `vfnmsub` 不同，所以用例对
NaN 只断言「两侧同为 NaN」。

## 5. TODO

| 待办项 | 缺什么 | 卡在哪 | 关联章节 | 关联 issue | 优先级 |
| --- | --- | --- | --- | --- | --- |
| Zig 公开 API 走双对象 | 让 `simd.add` 这类入口自动用 AVX2 目标文件 | 双对象路径已落地（`simd_avx2_abi.zig` 按 AVX2 编成目标文件，`simd_avx2.zig` 是调用侧，`build.zig` 的 `mpr_simd_avx2` 由用例链接）；但公开 API 不能自动用：模块由消费方编译，无法假定它链接了目标文件，未链接时是未定义符号。要用就在消费方显式调 `simd_avx2.*`，或给模块加构建选项把 ABI 变成可选依赖 | §2.1 | #163 | 低 |

**路线**：分三层（Rust / Go 三层都已落地；Zig 的启动核对已落地，换核仍靠编译期）。构建期
探测只决定「编进哪些核」，启动时仍按本机重新核对 —— 产物可能是在另一台机器上打出来的。

1. **能力表**（已落地 `mpr/simd/capability.py`）：`FEATURES` 是各架构的能力名与输出顺序，
   `DETECTION` 是每项能力在 Linux / macOS / Windows 的探测键，`TIERS` 是分派层 —— 每一层写
   「依赖哪几项能力 → 命中哪个内核 → 否则退到哪」，`select_kernel` 按层序挑第一个依赖全为真的
   项，`null`（未知）按不支持处理。例如 `avx2` 层要求 `avx2` + `fma`，缺一就退到 `generic`。
   能力名对齐 Linux 的 HWCAP 与 Go 的 `internal/cpu`（公开实现里 x86 清单最全的一套，新增指令前
   先核对它，避免漏项）：x86 取 `sse2` / `ssse3` / `sse41` / `sse42` / `avx` / `fma` / `avx2` /
   `f16c` / `avx512f` / `avx512bw` / `avx512dq` / `avx512vl` / `bmi2` / `popcnt`，arm64 取
   `asimd` / `asimdhp` / `asimddp` / `asimdfhm` / `asimdrdm` / `jscvt` / `fcma` / `sve` / `sve2` /
   `i8mm` / `bf16`。密码学类（`aes` / `sha` / `gfni` / `pclmulqdq`）不入表 —— 本模块没有对应核，
   等有核再加。表里没有的能力就是「尚未映射到内核」，将来加核只加一行 `TIERS`。探测方式必须含
   操作系统一侧的状态：`/proc/cpuinfo` 的标记已被内核按 OSXSAVE 过滤，`IsProcessorFeaturePresent`
   本身含 OS 支持；自己写 CPUID 时另需 `XGETBV` 的 YMM 位，否则会在「CPU 支持但内核没开 XSAVE」
   的机器上照样崩。Rust / Zig 的分派链只有两三行，直接照着表写；Go 的 133 个入口由 `dispatch_gen.py`
   生成，生成物只做转发、不含判定口径。CPU 架构、NUMA 拓扑与 GPU / TPU 可见性一并登记，
   本模块当前只消费 CPU 的 ISA 项。
2. **Python 探测器**（已落地）：`python -m mpr.simd.probe` 输出 JSON 清单 —— `schema` / `os` /
   `arch` / `features` / `feature_source` / `kernel` / `fallback` / `numa_nodes` /
   `accelerators`。`kernel` / `fallback` 是 `select_kernel` 按本机能力挑出来的结果，构建期
   照它选目标特性。标记名与能力名不一致的地方（`/proc/cpuinfo` 的 `sse4_1`、macOS 的 `avx1.0`）
   由表里的探测键兜住。取不到的能力记 `null`，与「确定不支持」的 `false` 分开：Windows 只有
   `IsProcessorFeaturePresent` 暴露的 7 项，`fma`、`f16c`、`avx512bw` 一族、`bmi2`、`popcnt`
   都落在 `null` —— 也正因为 `fma` 未知，Windows 上清单的 `kernel` 稳定退到 `generic`，完整
   判定留给运行期的 CPUID。用途是两个：configure 阶段决定把哪些核编进产物（与 PGO 的 profile
   输入并列，都属于构建期特化），以及装机 / 排障时核对产物与主机是否匹配。运行期判定不经过它
   —— Rust / Go / Zig 的进程里没有解释器，脚本只负责表与诊断。当前覆盖 x86_64 的 Windows /
   Linux / macOS 与 aarch64 的 Linux / macOS；arm64 的 Windows 没有稳定接口，按不支持报错；
   TPU 没有可移植的发现方式，`accelerators` 只列 CUDA 与 ROCm。
3. **启动初始化**：首次调用时按表核对本机实际支持的能力，取内核链里最靠前（能力最高）的一项，
   核对不通过的内核不进映射。Rust 已落地：`use_avx2()` 查 `avx2` + `fma`，`is_x86_feature_detected!`
   内部用原子量缓存检测结果，不需要另加 `OnceLock`。Go 已落地：`simd_cpu_amd64.go` 用 `sync.Once`
   缓存 `CPUID` + `XGETBV` 的结果，`simd_impl_amd64.go` 的 133 个入口按它选汇编核或 `*Go`。
   Zig 已落地探测：`simd_cpu.zig` 用 `CPUID` + `XGETBV` 判 `avx2`，`hostBackend()` 返回本机内核、
   `hostSupportsBackend()` 比对编入的内核与本机是否相符；换核仍是编译期的事（见 §5 的 Zig 待办）。
   降级路径已经在：`simd_generic.rs`、Go 的 `*Go` 实现、`simd_generic.zig`。

**各语言的阻塞**：

- Go（已落地）：手写汇编不受 `GOAMD64` 约束，汇编核随 amd64 构建编入；`simd_cpu_amd64.go`
  用 `CPUID` + `XGETBV` + `sync.Once` 判定，分派层 `simd_impl_amd64.go` 由
  `python -m mpr.simd.dispatch_gen` 按 `simd_amd64.go` 的声明生成。
- Rust（已落地）：核函数标 `#[target_feature(enable = "avx2,fma")]`，调用点用 `use_avx2()` 判定，
  默认构建不再需要 `RUSTFLAGS`；`is_x86_feature_detected!` 自带缓存，没有另加 `OnceLock`。
- Zig（探测与双对象已落地）：没有函数级 target feature，公开 API 仍按 `comptime` 选核
  （`builtin.cpu.features` 上判特性）；`simd_cpu.zig` 提供 `hostBackend()` / `hostSupportsBackend()`
  做运行期核对。单份产物同时含两套核的路径也验证过：`simd_avx2_abi.zig` 用 `-mcpu` 带 AVX2
  单独编成目标文件，`build.zig` 把它链进用例，结果与通用实现逐位一致。公开 API 不自动走这条路，
  原因见待办行。
- arm64：只用基线 NEON（ARMv8-A 强制），当前不需要检测。

下面一项评估后明确不做，理由留档：

- **Go 三角的超大参数分支**（`|x| > mediumpi`）：该支走 fdlibm 的 `rem_pio2`，逐 lane 是整数位运算与
  多次条件分支，无法向量化；输入域在行情、财务数据里不出现。实现已经正确（标量），没有功能缺口。
