# #191 重构[mpr]:config 从 base 迁出，与 base 同级

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/任务 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-07T22:22:55+01:00 |
| 关闭 | 2026-12-07T22:35:49+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/191 |

## 正文

# 重构[mpr]:config 从 base 迁出，与 base 同级

## 背景

配置现在挂在 `mpr/base` 下：`base/config.py` 的 `ReadConfigFiles`（读包内 `cfg.yaml`）与
`base/base.py` 的 `get_quant1x_config_filename` / `load_config` / `Quant1XConfig` / `config` 单例。
两个问题：

1. **功能边界不清**：`base` 是与业务域无关的底层能力（文件、日志、时间、网络、数值），而配置要解析
   YAML、要按用户环境派生数据目录，属于"读进来的东西"，不是"基础原语"。
2. **依赖会成环**：`base/cache.py`、`base/exchange.py` 要读 `config.meta_path` / `data_path`，
   于是 `base → config`；而 `config` 又要 `base.filesystem.homedir()`，于是 `config → base`。
   Python 靠模块惰性导入没炸，Go 的包级导入不允许环。

另外 `ReadConfigFiles` 读的是 `mpr/base/cfg.yaml`，仓内没有这个文件，入口 `python -m mpr.base.config`
必抛 `FileNotFoundError`，且没有任何调用方。

## 需求

- 新建 `mpr/config/`，与 `mpr/base` 同级：`config.py` 承载配置文件定位、`load_config`、
  `Quant1XConfig` 与 `config` 单例；`__init__.py` 曝光；`README.md` 说明职责与依赖方向。
- 配置解析改走 `mpr.yaml`，不再依赖第三方 PyYAML（与 #190 同一轮落地）。
- 删除 `mpr/base/config.py`（`ReadConfigFiles` 无数据文件、无调用方）与 `mpr/base/base.py`
  （迁出后为空）。
- `base/cache.py`、`base/exchange.py` 改从 `mpr.config` 取路径。
- 依赖方向写进文档：`config → base.filesystem` / `mpr.yaml`；反向只有 `base` 的
  `cache` / `exchange` 两个 Python-only 模块，Go 侧不移植它们，包级没有环。
- 同步 `mpr/README.md`、`mpr/base/README.md`、`mpr/yaml/yaml.md` 与 `panshi/data/tzdb.py`
  里指向旧路径的说明。

## 不在本次范围

- `labs/sta` 的 48 处 PyYAML 调用（#190）。
- `cache.py` / `exchange.py` 的职责重划分；它们留在 `base`，只换配置来源。

## 验收

- `mpr/base` 下不再有 `config.py` / `base.py`，`mpr/config` 可独立 `import`。
- `from mpr.config import config` 取值与迁移前一致（同一份 `quant1x.yaml` 得到相同 `data_path` /
  `meta_path` / `kline_path`）。
- `python -m labs.sta.validate` 输出与迁移前逐字节一致。
- `ruff` / `pyright` 干净，`mpr/yaml` 五门用例与覆盖率不回退。

## 评论（1）

### 1. 2026-12-07T22:35:30+01:00 · wangfeng

## 落地

- 新增 `mpr/config/`：`config.py`（`get_quant1x_config_filename` / `load_config` / `Quant1XConfig` /
  `config` 单例）、`__init__.py` 曝光、`README.md`（路径口径、依赖方向、失败约定）、
  `config_test.py`（10 条用例，行 / 分支覆盖 100%）。
- 删除 `mpr/base/config.py`（`ReadConfigFiles` 要读 `mpr/base/cfg.yaml`，仓内没有这个文件，
  入口 `python -m mpr.base.config` 必抛 `FileNotFoundError`，且无调用方）与 `mpr/base/base.py`
  （配置迁出后为空）。
- `mpr/base/cache.py`、`mpr/base/exchange.py` 改从 `mpr.config` 取 `meta_path` / `data_path` /
  `kline_path`；`base` 包不再导入配置。
- `load_config` 改走 `mpr.yaml`：文件不存在、语法错误、读取失败分别转成三类 `ValueError`，
  异常链用 `from None` 收口；`yaml.YAMLError` → `YamlError`。
- `panshi/data/tzdb.py` 里指向 `mpr.base.base.config` 的说明改写为 `mpr.config`，理由从
  「会 import PyYAML」改为「会解析用户配置并建单例」。

## 验证

- 配置取值与迁移前逐项一致：`data_path` / `meta_path` / `kline_path` /
  配置文件路径与顶层键都一样。
- `python -m labs.sta.validate` 226 行输出，去掉时间戳与 ANSI 后与迁移前 **0 差异**，退出码 0。
- `python -m mpr.config.config_test`：10 条通过，`coverage run --branch` 报 45 行 / 6 分支 100%。
- `ruff check mpr labs panshi/data` 与 `pyright mpr/config mpr/base/cache.py mpr/base/exchange.py`
  干净。
- `mpr/yaml` 的 Python 95 条用例仍全绿（未改动其实现）。
