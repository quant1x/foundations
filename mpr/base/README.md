# base：通用能力层

配置、文件、日志、时间戳、网络、交易所适配、数值，以及进程环境与项目布局推演。`panshi/tool` 下的
工具只借用这里的项目布局部分（`environment` / `filesystem` / `dotenv` / `globmatch`），其余模块供
`mpr` / `panshi` 与源码树内的存量代码使用。

**收什么**：与业务域无关的通用能力。
**不收什么**：策略与因子（`labs/misc`）、契约层的数据口径（`panshi/data`）。

## 加载方式

`__init__.py` 只做曝光，取用按需加载（表与逻辑在 `_api.py`）：导入包或某个子模块时，不会连带
`loguru` / `numpy` 等可选依赖。`__all__` 列出的是再导出名；`from mpr.base import filesystem`
这类写法取到子模块本身。

## 文件

| 文件 | 职责 |
| --- | --- |
| `_api.py` | 再导出表与按需加载逻辑 |
| `app.py` / `filesystem.py` | 应用定位、文件与目录操作、主目录 |
| `environment.py` / `dotenv.py` | 项目布局推演（项目根、包名、模块路径）、`.env` 读取 |
| `console.py` | 标准流编码：把 stdin / stdout / stderr 固定为 UTF-8，与运行环境的代码页解耦 |
| `expandvars.py` | 文本变量展开（`$NAME` / `${NAME}`，含递归、断环与 `$$` 转义） |
| `hotreload.py` | 文件热加载（按 mtime 快照决定是否重新取数），`dotenv` 的缓存即挂在它上面 |
| `logger.py` | 日志门面 |
| `timestamp.py` | 时间区间与交易时段 |
| `network.py` / `exchange.py` | 网络地址判定、交易所适配 |
| `numerics.py` | 数值判定与取整 |
| `globmatch.py` / `.rs` / `.h` / `.cpp` / `.go` / `.zig` / `globmatch.md` | 锚定 glob 匹配（`**` 为 globstar，零到多段；与 `PurePath.full_match()` 同义）；五语言对等实现 |
| `slab.py` / `.rs` / `slab.md` | 固定容量的分级内存池：小对象按 2 的幂切槽、大对象取连续整页、整池可一次性释放；Python 与 Rust 对等实现 |
| `slab_mt.zig` / `.c` / `.h` / `_slab_mt.c` / `slab_mt.py` / `slab_mt.md` | 每线程堆的并发 slab 内存池：页内自由链 + 页级远程释放链 + 密集尺寸类 + buddy；Zig 与 C11 两份实现，Python 经 CPython 扩展（引擎静态链入，优先）或 `ctypes` 绑定为 `SharedSlabPool` |
| `device.py` / `.rs` / `.h` / `.cpp` / `.go` / `.zig` / `device.md` | 操作系统页大小；五语言对等实现 |
| `pattern.py` / `version.py` | 单例、版本读取 |
| `vercmp.py` / `vercmp.md` | 多版本体系解析与排序（SemVer / PEP 440 / Go / Debian / RPM / Maven / 数字段） |
| `cache.py` / `market.py` / `config.py` | 行情缓存、市场定义、YAML 配置读取 |
| `base.py` | 上述模块共用的基础定义 |
| `types.py` / `types.md` | 跨语言标量类型契约（`i8..u64` / `f32` / `f64`） |

## 分发

本目录与 `mpr/flag/flag.py` 随 `panshi` 的 wheel / sdist 分发；`panshi/tool` 的模块运行器与
`.env` 读取通过该发行包依赖本目录。`core/` 不分发。详见 [../README.md](../README.md)。
