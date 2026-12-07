# csv：CSV 行级读写

只依赖标准库的 CSV 读写：读入文本得到 `list[list[str]]`，每个字段都是原样的字符串；写出时按最小
必要加引号，字段内的分隔符 / 引号 / 换行都能往返。另提供字节级零拷贝入口：字段以视图交给调用方
传入的行工厂或类，直接构造行对象，不经过中间字符串与二维表。与 `yaml/` 平级独立成包，不依赖
`mpr.base` 或 `panshi`。Python 为 spec，C++ 为对等实现。

**收什么**：RFC 4180 核心语法、可替换的分隔符 / 引号字符 / 行尾、引号内换行、BOM 处理、空行与
空字段、解析失败的行号；字节输入上的零拷贝行构造。
**不收什么**：表头语义、字段类型推断、dataclass 字段名 / 类型注解的自动映射、`QUOTE_ALL` /
`QUOTE_NONNUMERIC` 等扩展引用模式、流式迭代、业务字段校验。

## 文件

| 文件 | 职责 |
| --- | --- |
| `__init__.py` | Python 包门脸，只曝光公开 API |
| `csv.py` | Python spec：解析器、格式化器、文件读写、零拷贝行构造 |
| `csv_test.py` | Python 离线用例（56 条，行 / 分支覆盖 100%） |
| `csv.h` / `csv.cpp` | C++ 实现，CMake 目标 `mpr_csv` |
| `csv_test.cpp` | C++ 离线用例（75 条断言，行覆盖 100%） |
| `csv.rs` | Rust 实现，`mpr::csv`，零三方依赖；内联 29 条用例 |
| `csv.go` / `csv_test.go` | Go 实现与用例（28 条，语句覆盖 100%），包 `csv` |
| `csv.zig` / `csv_test.zig` | Zig 实现与 12 组用例，`zig build test` |
| `README.md` | 本说明 |
| `csv.md` | 功能清单、语义口径、测试与 TODO |

## 用法

```python
from mpr.csv import dump, dumps, load, loads

rows = loads('code,name\nsh600000,"浦发,银行"\n')
# [['code', 'name'], ['sh600000', '浦发,银行']]

text = dumps(rows)
# 'code,name\nsh600000,"浦发,银行"\n'

dump(rows, 'securities.csv')
load('securities.csv')
```

字段全是字符串，类型转换由调用方完成；首行不特殊对待，需要表头时自己取 `rows[0]`。

零拷贝入口只接受字节流，字段是 `memoryview`，行工厂按列顺序接收：

```python
from mpr.csv import loads_into

class Bar:
    def __init__(self, code: memoryview, close: memoryview) -> None:
        self.code = str(code, 'utf-8')
        self.close = float(close)

rows = loads_into(b'code,close\nsh600000,10.5\n', Bar, header=True)
# [Bar(code='sh600000', close=10.5)]
```

无转义字段是输入 buffer 上的连续区间，不复制；含 `""` 的字段只在该字段上复制一次。字段视图
引用输入 buffer，行对象存活期间输入不能释放；输入是 `bytearray` 时也不能修改。

```cpp
#include "mpr/csv/csv.h"

struct Bar {
    std::string_view code;
    double           close;
};

const std::string data = "code,close\nsh600000,10.5\n";
const auto table = mpr::csv::loads_into<Bar>(
    data,
    [](std::span<const std::string_view> fields) {
        return Bar{fields[0], std::stod(std::string(fields[1]))};
    },
    mpr::csv::IntoOptions{',', '"', true});
// table.rows()[0].code 指向 data; table 存活期间有效
```

C++ 的 `Table<T>` 持有含转义字段的副本，`load_into` 还持有文件字节；`loads_into` 的输入由调用方
负责存活。

Rust 的零拷贝入口把字段以 `Cow<'a, str>` 交给工厂，`load_into` 需要调用方提供 `&mut String`
缓冲区：

```rust
use mpr::csv::{loads_into, CsvError, IntoOptions};

let data = "code,close\nsh600000,10.5\n";
let rows: Vec<f64> = loads_into(
    data,
    |mut fields| Ok::<_, CsvError>(fields.remove(1).parse::<f64>().unwrap()),
    IntoOptions { header: true, ..IntoOptions::default() },
)
.unwrap();
```

各语言进度与测试命令见 [csv.md](csv.md) §1 / §4。

Go 与 Zig 的零拷贝入口同样接收输入字节，不合转义的字段直接引用输入：

```go
rows, err := csv.LoadsInto("code,close\nsh600000,10.5\n",
    func(fields []string) (float64, error) { return strconv.ParseFloat(fields[1], 64) },
    csv.IntoOptions{Header: true})
```

```zig
const rows = try csv.loadsInto(Bar, allocator, data, makeBar, .{ .header = true });
```
