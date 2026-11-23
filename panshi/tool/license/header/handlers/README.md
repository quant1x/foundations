# handlers：按语言的头部写入策略

每种语言的注释语法不同，写头/删头/识别的差异各收一个 handler，公共骨架在 `base.py`。每个 handler
实现同一接口，注册到 `handlers/__init__.py` 的扩展名表；调用方用 `handler_for(suffix)` 取，
`core.py` 与 `cli.py` 只按扩展名分派，不判断语言。

| 文件 | 覆盖扩展名 |
| --- | --- |
| `python.py` | `.py` |
| `cpp.py` | `.c` `.h` `.cc` `.cpp` `.hpp` 等 |
| `rust.py` | `.rs` |
| `go.py` | `.go` |
| `zig.py` | `.zig` |
| `java.py` | `.java` |
| `javascript.py` | `.js` `.jsx` `.mjs` |
| `typescript.py` | `.ts` `.tsx` |
| `html.py` | `.html` `.htm` |
| `css.py` | `.css` `.scss` |
| `vue.py` | `.vue` |

**边界**：只处理注释语法与头部位置，不判断许可证内容是否合适 —— SPDX 值来自项目元数据。
