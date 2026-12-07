# config：用户配置

进程级配置：定位 `quant1x.yaml`、解析成字典、按配置派生数据目录。与 `base` 同级，**不在** `base`
下面 —— 配置要解析 YAML、要读用户环境，属于"读进来的东西"，不是基础原语；放进 `base` 会让
`base` 反过来依赖配置。

**收什么**：配置文件定位与解析、`~/.quant1x` 下的目录派生（数据 / 元数据 / K 线）、进程级单例。
**不收什么**：`.env` 与环境变量（`mpr/base/dotenv.py`）、业务字段校验、运行时热加载。

## 路径口径

| 项 | 位置 |
| --- | --- |
| 配置文件 | `~/runtime/etc/quant1x.yaml`，不存在时退到 `~/.quant1x/quant1x.yaml` |
| 主目录 | `mpr.base.filesystem.homedir()`（`PANSHI_HOME` > `HOME` > `USERPROFILE` > 临时目录） |
| 元数据 | `<主目录>/.quant1x/meta` |
| 数据 | 配置里的 `basedir`；缺省 `<主目录>/.quant1x/data` |
| K 线 | `<数据目录>/day` |

## 文件

| 文件 | 职责 |
| --- | --- |
| `__init__.py` | 包门脸：曝光 `config` 单例与三个函数 |
| `config.py` | 配置文件定位、`load_config`、`Quant1XConfig` 单例 |
| `config_test.py` | 离线用例：解析失败约定与目录派生 |

## 依赖方向

- 出向：`mpr.base.filesystem`（主目录）与 `mpr.yaml`（解析），两者都是标准库依赖。
- 入向：`mpr/base/cache.py`、`mpr/base/exchange.py` 需要数据 / 元数据路径。
- 这两处构成 `base → config`，而 `config → base.filesystem` 是 `base` 的子模块；`base` 的包级
  入口不做任何导入（`_api.py` 按需加载），且 `cache` / `exchange` 依赖 pandas，不移植到 Go，
  因此包级不会成环。

## 用法

```python
from mpr.config import config

config.meta_path   # 元数据目录
config.data_path   # 数据目录
config.kline_path  # K 线目录

from mpr.config import load_config
load_config('/path/to/quant1x.yaml')   # 只要字典, 不要单例
```

`load_config` 把文件不存在、YAML 语法错误与读取失败一律转成 `ValueError`，调用方不必关心
`OSError` / `YamlError` 的区别。空文件返回 `{}`。

## 失败约定

| 情况 | 结果 |
| --- | --- |
| 配置文件不存在 | `ValueError("配置文件 <路径> 不存在")` |
| YAML 语法错误 | `ValueError("YAML格式错误: <详情>")` |
| 读取失败（权限等） | `ValueError("加载配置失败: <详情>")` |
| 配置为空 | `{}`，数据目录落到缺省值 |

## 测试

`python -m mpr.config.config_test`：10 条用例，行 / 分支覆盖 100%。路径派生用 mock 替换
`filesystem.homedir` 与 `load_config`，不读真实用户目录；`load_config` 覆盖正常、空文件、
缺文件、语法错误与读取失败五种输入。
