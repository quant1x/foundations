# #190 特性[mpr/yaml]:调用方从 PyYAML 切换到 mpr.yaml

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-07T22:13:02+01:00 |
| 关闭 | 2026-12-07T22:35:55+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/190 |

## 正文

# 特性[mpr/yaml]:调用方从 PyYAML 切换到 mpr.yaml

## 背景

`mpr.yaml` 已把语法面补齐（锚点 / 别名、core 标签、多文档、合并键 `<<`、复杂键 `? `、日期标量），
五门语言用例全绿、覆盖率 100%。但本仓仍有两处消费方走外部 PyYAML：`mpr/base/config.py`、
`mpr/base/base.py` 与 `labs/sta` 的 28 个文件（48 处 `yaml.safe_load`）。此前切换的唯一阻塞是
类型差异，已随 #189 消除：同一批 201 个 YAML，PyYAML 与本实现的取值逐值比对 **0 差异**。

## 需求

- `mpr/base/config.py`、`mpr/base/base.py` 改走 `mpr.yaml`，异常类型从 `yaml.YAMLError` 换成
  `YamlError`，对外错误语义不变（`load_config` 仍抛 `ValueError`）。
- `labs/sta` 的 48 处 `yaml.safe_load(...)` 改为 `mpr.yaml.loads(...).value`，保持 `or {}` / `or []`
  的空文件语义。
- 移除对第三方 `yaml` 的 import；`mpr/base` 与 `labs/sta` 不再依赖 PyYAML。
- 五个语言的对等实现不动，规格以 Python spec 为准。

## 不在本次范围

- 引入"更安全"或"更宽松"的解析开关；`mpr.yaml` 的口径即口径。
- 改写调用方对取值的处理逻辑（键一律字符串是既有约定，调用方不依赖非字符串键）。
- 发布物依赖清单的调整（依赖由打包配置统一处理）。

## 验收

- `mpr/base` 与 `labs/sta` 下不再出现 `import yaml`。
- `python -m labs.sta.validate` 通过（退出码 0），与切换前输出一致。
- `python -m mpr.config` 能取到配置单例；配置文件的归属迁移见 #191。
- 201 个 YAML 的对拍脚本仍报 0 差异；`mpr/yaml` 五门用例与覆盖率不回退。
- `docs/issues` 与本单状态同步，`yaml.md` §3 / §5 更新。

## 评论（1）

### 1. 2026-12-07T22:35:31+01:00 · wangfeng

## 落地

- `mpr/base` 与 `labs/sta` 下不再有 `import yaml`：28 个文件、48 处 `yaml.safe_load` 改成
  `loads(...).value`，11 处 `yaml.safe_dump` 改成 `dumps(...)`（`allow_unicode` / `sort_keys`
  两个 PyYAML 专有参数随之去掉，`mpr.yaml` 本来按 `sort_keys=False` + UTF-8 输出）。
- 局部 `import yaml as _yaml`（`filing` / `notes` / `reports` / `validate` 共 13 处）同样换成
  `from mpr.yaml import loads, dumps`；`validate.py` 里 3 处缩进的 `import yaml` 换成本模块的
  `loads`。
- `mpr/config/config.py` 的解析也走 `mpr.yaml`（随 #191 一起落地）。
- `mpr/yaml/yaml.md` §1 / §3 / §5 同步：入向依赖换成 `mpr/config` 与 `labs/sta`，§5 由待办表改成
  「暂无」。

## 验证

- 切换前先对拍：仓内 201 个 YAML，PyYAML `safe_load` 与本实现 `loads().value` 逐值比对，
  **0 差异**（递归比较类型、长度、键集合与标量）。
- `python -m labs.sta.validate` 退出码 0，226 行输出去掉时间戳 / ANSI 后与切换前 **0 差异**。
  这是本单最硬的回归依据：它跑完导入、期间结转、报表、稽查断言与写入回读全链路。
- `python -m labs.sta.{importer,period,reports,audit,notes,multi,opening,filing,store}` 九个入口
  全部 `rc=0`，无 `Traceback`。
- `ruff check labs/sta` 干净（含 isort 的导入归位）。

## 遗留

- `scripts/coa_body_draft.py`、`coa_body_todo.py`、`coa_descriptions.py` 仍 `import yaml`。
  它们是财务转录用的离线脚本，不在本单范围；`pyproject.toml` 的 `PyYAML` 依赖因此保留。
- `mpr/base` 下没有 PyYAML 痕迹，`mpr` 的运行时依赖不变。
