# csv：CSV 行级读写

只依赖标准库的 CSV 读写：读入文本得到 `list[list[str]]`，每个字段都是原样的字符串；写出时按最小
必要加引号，字段内的分隔符 / 引号 / 换行都能往返。与 `yaml/` 平级独立成包，不依赖 `mpr.base` 或
`panshi`。Python 为 spec。

**收什么**：RFC 4180 核心语法、可替换的分隔符 / 引号字符 / 行尾、引号内换行、BOM 处理、空行与
空字段、解析失败的行号。
**不收什么**：表头语义、字段类型推断、dataclass ↔ CSV 映射、`QUOTE_ALL` / `QUOTE_NONNUMERIC`
等扩展引用模式、流式迭代、业务字段校验。

## 文件

| 文件 | 职责 |
| --- | --- |
| `__init__.py` | Python 包门脸，只曝光公开 API |
| `csv.py` | Python spec：解析器、格式化器、文件读写 |
| `csv_test.py` | Python 离线用例（35 条，行 / 分支覆盖 100%） |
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

各语言进度与测试命令见 [csv.md](csv.md) §1 / §4。
