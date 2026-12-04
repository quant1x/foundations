# #14 任务[ci]:panshi 作为唯一安装目录, labs 与 mpr 不再随包分发

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/任务 / status/已完成 |
| 指派 | wangfeng |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-10-29T11:00:57+01:00 |
| 关闭 | 2026-10-29T11:07:13+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/14 |

## 正文

## 背景

现在 `quant1x-foundations` 一次装进来三套东西：`panshi`（数据域契约，本仓的对外能力）、`mpr`
（早期基础设施与策略库）、`labs`（实验项目，`sta` 是完整记账系统）。实测三者互不引用：
`panshi/` 里没有 `from mpr` / `import labs` 的语句。

对外发布时把 `mpr` 与 `labs` 一并装进 site-packages，代价有三：包体变大、依赖被拽进来（pandas /
numpy / loguru / PyYAML / GitPython 等多为 `mpr` 使用）、顶层包名被占用。而真正需要安装的只有
`panshi`；`mpr` 与 `labs` 是仓库内的存量代码与实验项目，从源码树运行即可。

## 需求

- `pyproject.toml` 的 `packages` 只保留 `panshi` 及其子包；`mpr`、`labs` 移出安装清单；
- `labs.sta` 的 `package-data`（`spec/*.yaml` 等）随之失效，一并清理；
- 运行时依赖按实际使用重核：`panshi` 用到的保留（如 `holidays`、`mopr`），仅为 `mpr` 服务的
  依赖下线或移入 extras；不追求一次到位，但要在正文里写明取舍；
- 仓库内的运行方式不变：`mpr` / `labs` 仍可从源码树导入（开发时 `pip install -e .` 之后，
  它们不再是安装包，需靠仓库根在 `sys.path` 上运行）。

## 不在本次范围

- 不删除 `mpr/` 与 `labs/` 的代码，也不改它们的目录结构；
- 不处理工具集（`tools/`）的包名与命令入口——那是独立提案，见 #13；
- 不做 `labs/sta` 的独立发行包（将来若需要再单独立项）。

## 验收

- `pip install .` 后，site-packages 里只有 `panshi`（及工具集，若 #13 定案为随包分发）；
- `import panshi.data.calendar` 正常，`import mpr` / `import labs` 在安装态下失败；
- 从仓库根运行时，`python -m labs.sta` 与 `python -m mpr.core.option` 仍可用（源码树语义）；
- `pyproject.toml` 无遗留的 `labs` / `mpr` 包登记与 package-data；
- `ruff check .` 通过。

## 评论（2）

### 1. 2026-10-29T11:03:31+01:00 · wangfeng

工具已迁到 `panshi/tools/`，随 `panshi` 一起安装。所以本单的 `packages` 只需保留 `panshi` 系列（含 `panshi.tools.*`），`mpr` / `labs` 移出即可，不必再为工具单独留顶层包。

### 2. 2026-10-29T11:07:11+01:00 · wangfeng

已随 6f096d7 落地。

**验证方式**：`pip wheel . --no-deps` 后检查产物（清掉旧的 `build/` 与 egg-info 再构建，否则历史
SOURCES.txt 会把两者重新塞回 wheel）：

```
顶层目录: ['panshi', 'quant1x_foundations-0.1.20.dev2.dist-info']
mpr: 0 条目   labs: 0 条目   panshi: 12 条目
```

**具体改动**

- `packages` 只留 `panshi` / `panshi.data` / `panshi.data.holiday` / `panshi.tools.*`；
- `labs.sta` 的 `package-data`（`spec/*.yaml` 等）整块删除；
- 运行时依赖按 AST 逐文件核对后重写：只留 `holidays` / `mopr` / `requests`；仅 mpr、labs 用到的
  `pandas` / `numpy` / `loguru` / `icecream` / `PyYAML` / `python-dateutil` / `GitPython` 收进
  `optional-dependencies` 的 `legacy` extra（从源码树跑存量代码时装 `[legacy]`）；
- 工具集随之挂在 `panshi.tools.git.codeberg`，不占顶层包名。

**未做的（如实记下）**：`mpr/` 与 `labs/` 的代码未删、目录未动；从源码树运行时它们仍可导入
（仓库根在 `sys.path` 上），只是不再进 wheel。
