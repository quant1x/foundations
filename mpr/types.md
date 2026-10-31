# types：跨语言标量类型对齐

## 1. 功能语义

`base/types*` 的目标是让跨语言实现在标量命名上与 Rust 保持逐词对齐，统一使用：

- 整型：`i8/u8/i16/u16/i32/u32/i64/u64`
- 浮点：`f32/f64`

语义约定：

1. **命名对齐优先**：跨语言源码对照时尽量使用同名标量，减少 `int64_t` ↔ `i64` 的心智转换；
2. **Python 采用显式强制转换语义**：`i8(1000)` 等构造会按固定位宽自动截断（two's complement wrap）；
3. **Python 赋值不隐式转换**：`x = 1000` 仍是内置 `int`，仅在显式构造时收窄；
4. **Go/C++ 侧为别名语义**：`type i8 = int8` / `using i8 = std::int8_t`，按各语言原生类型规则执行；
5. **浮点收窄与 C++/Rust/Java 一致**：`f32` 下溢归零、**上溢饱和为 ±inf**（不抛异常）；
   `f64` 即 Python `float`（binary64），不做额外截断；
6. **布尔有独立契约条目**：见 `SCALAR_SPECS["bool"]`，取值仅 0/1，协议 / 存储按 `u8`
   承载，语言内部可用各语言原生 bool；Python 侧无封装（原生 `bool` 即契约）。

## 2. 实现

| 语言（按 `python → c++ → rust → go`） | 文件 | 公开符号（节选） | 落地状态 |
| --- | --- | --- | --- |
| Python（spec） | `base/types.py` | `T` / `i8..u64` / `f32` / `f64` | 已落地（显式构造时自动截断） |
| C++（生产） | `base/types.h` | `mopr::i8..u64` / `mopr::f32` / `mopr::f64` | 已落地（`std::int*_t` 别名） |
| Rust（扩展） | 语言内置 | `i8..u64` / `f32` / `f64` | 已落地（由语言原生提供） |
| Go（扩展） | `base/types.go` | `type i8 = int8` ... `type f64 = float64` | 已落地 |

补充说明：

- Python 的 `i8/u8/...` 继承自 `int`，与常规算术兼容；但位宽收敛仅在 `i8(...)` 这类显式构造发生；
- Rust 无需额外 `types.rs`，因这些标量本身就是语言关键类型；
- `bool` 各语言均由原生类型提供，无需额外声明，但契约条目在 `SCALAR_SPECS["bool"]`；
- `PLATFORM_DEPENDENT_TYPES` 覆盖 `usize / isize / uint / ulong / uintptr`
  （C++ 的 `size_t` / `ssize_t` 分别并入 `usize` / `isize`），
  每个条目都有 `converge_to`，落边界统一收敛为 `u64` / `i64`。

## 3. 测试

当前测试覆盖（`base/types_test.py`）：

- 整型截断
  - `test_i8_wrap`
  - `test_u8_wrap`
  - `test_cross_type_conversion_wrap`
  - `test_wider_integer_types`
  - `test_arithmetic_degrades_to_builtin_int`
- 浮点精度与饱和
  - `test_f32_precision_truncation`
  - `test_f32_overflow_saturates`
  - `test_f64_is_binary64`
- 契约表与运行时的一致性
  - `test_scalar_specs_match_runtime`（`SCALAR_SPECS` ↔ 运行时类 ↔ `_BITS`）
  - `test_platform_dependent_types_converge_to_fixed_width`
  - `test_missing_bits_rejected`

运行命令（包化，见 [CONTRIBUTING.md](../CONTRIBUTING.md) §5.5「Python 包形态与导入」）：

```powershell
python -m mopr.base.types_test
```

> 旧写法 `python -m unittest base.types_test` 已废弃：一级目录没有 `base/__init__.py`，
> 按路径推导包名会让包内相对导入越界。

## 4. TODO

1. 评估是否需要为 Python 增加“越界报错”辅助函数（与自动截断类型并存）；
2. 评估是否在 C++/Go 侧补充最小回归用例，锁定与 Python 的溢出截断对照向量；
3. 在 `base/README.md` 的模块说明中补充 `types` 行为差异（别名 vs 显式构造收窄）示例。
