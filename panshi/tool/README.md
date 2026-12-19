# tool：工程任务工具

与仓库基础设施打交道的工具都收在这一层：工单、发布，以及版权头、许可证审计、VS Code 配置同步、
性能剖析（火焰图与 PGO）、文档转 PDF、模块运行器。

## 目录

| 路径 | 作用 | 入口 |
| --- | --- | --- |
| `git/issue/` | 工单：新建、维护、跨平台同步（Codeberg / Gitee / GitHub） | `labs-git-issue` |
| `git/pr/` | Pull Request：新建（Codeberg / Gitee / GitHub） | `labs-git-pr` |
| `git/_libs/` | git 工具共用层：HTTP / 配置 / git 状态推导，不反向引用功能包 | — |
| `publish/` | 发布流水线：构建、检查、上传 | `labs-tool-publish` |
| `profile/` | 多语言 CPU 火焰图与 PGO：perf/ETW/JFR 采集、pprof/folded/JFR 输入、Rust/C++/Go/Java PGO | `labs-profile` |
| `license/` | 许可证合规工具域：`header/`（写头）与 `audit/`（审计）同处一层 | — |
| `license/header/` | 源码版权/许可证头部统一写头，按语言分 handler | `labs-license-header` |
| `license/audit/` | 第三方依赖许可证审计与归档，按语言扫描，每个库只留最新版本并校验归档与声明一致 | `labs-license-audit` |
| `vscode_sync/` | `.vscode-default/` + `.vscode-<platform>/` 深合并成 `.vscode/` | `labs-vscode-sync` |
| `md2pdf/` | Markdown 转 PDF：表格列宽自动分配、可插目录、公文版式页边距 | `labs-md2pdf` |
| `archify/` | 调用本机 archify 把 architecture JSON 渲染成架构图 HTML；按锁定上游裁出独立架构图 CLI | `labs-archify` / `labs-archify-trim` |
| `run_module.py` | 把 py 文件路径换算成模块路径并以 `python -m` 运行（VSCode Code Runner 用） | `labs-run-module` |
| `vendored.py` | vendor 引入的第三方源码目录判定（目录名通则 + 嵌套仓库），供版权头与审计共用 | — |

各子目录自带 README，写明用法、参数与边界。

## 调用

```bash
python -m panshi.tool                        # 本层索引: 列出子包与用法
python -m panshi.tool.license.audit          # 子包工具
python -m panshi.tool.license.header -n      # 子包工具
python -m panshi.tool.profile --help         # 性能剖析
python -m panshi.tool.md2pdf docs/x.md --toc # Markdown → PDF
python -m panshi.tool.run_module x.py        # 单文件工具
```

console script 在 `pip install -e .` 后可用；源码树内一律以 `python -m panshi.tool.<name>` 为准。
所有 `labs-*` 入口都支持 `-V` / `--version`，输出版本号（`panshi.__version__`）后退出。

## 子工具结构约定

子包工具按 `license/header/` 的形态组织：

```text
panshi/tool/<name>/
├── __init__.py    # 包文档 + __all__
├── __main__.py    # python -m panshi.tool.<name>, 委托 cli.main
├── cli.py         # main(args=None) -> int, 统一参数与退出码
└── handlers/      # 按语言/平台拆的扫描器(需要时才有)
```

- 入口返回退出码 int，`__main__.py` 用 `raise SystemExit(main())`；
- 入口第一件事调用 `mpr.base.console.utf8_stdio()`：标准输入 / 输出 / 错误固定为 UTF-8，输出不随控制台代码页（`chcp`）变化；
- 只用标准库时不要引第三方依赖；确需新增，按 `pyproject.toml` 的依赖注释同步登记；
- 需要 console script 时在 `pyproject.toml` 的 `[project.scripts]` 注册，命名用 `labs-` 前缀。

## 边界

- 除 `git/issue` 调 API 用 `requests`（见 `pyproject.toml` 依赖注释）外，工具层只用标准库；
  `md2pdf` 的两份依赖（`markdown` / `playwright`）是可选组 `panshi[pdf]`，未装时该工具报错退出、
  不影响其它工具；`run_module` 只用本仓的项目布局推演；
- `run_module` 把目标文件所在仓库的模块基准目录放到子进程 `sys.path` 最前：项目以普通
  `pip install`（非 `-e .`）安装后，仓内文件仍跑仓库代码，仓外才回落到已安装包；
- `license/audit` 的语言 handler 里内置包名与目录表按单一布局写死，要扫本仓需另开单调整；
- `license/audit` 对同一库只保留最高版本的记录与归档，被淘汰版本的目录随审计清理。
- 全部 MIT（与 `pyproject.toml` 的 `license = "MIT"` 一致）。

## License

MIT，见仓库根 [LICENSE](../../LICENSE)。
