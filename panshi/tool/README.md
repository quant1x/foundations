# tool：工程任务工具

与仓库基础设施打交道的工具都收在这一层：一部分是本仓自己的功能（工单、发布），一部分是从另一个项目
移植过来的通用工具（版权头、许可证审计、VS Code 配置同步、模块运行器）。

## 目录

| 路径 | 作用 | 入口 |
| --- | --- | --- |
| `git/issue/` | 工单：新建、维护、跨平台同步（Codeberg / Gitee / GitHub） | `labs-git-issue` |
| `publish/` | 发布流水线：构建、检查、上传 | `labs-tool-publish` |
| `license_header/` | 源码版权/许可证头部统一写头，按语言分 handler | `labs-license-header` |
| `license_audit/` | 第三方依赖许可证审计与归档，按语言扫描 | `python -m panshi.tool.license_audit` |
| `vscode_sync/` | `.vscode-default/` + `.vscode-<platform>/` 深合并成 `.vscode/` | `labs-vscode-sync` |
| `run_module.py` | 把 py 文件路径换算成模块路径并以 `python -m` 运行（VSCode Code Runner 用） | `labs-run-module` |

各子目录自带 README，写明用法、参数与边界。

## 调用

```bash
python -m panshi.tool                 # 本层索引: 列出子包与用法
python -m panshi.tool.license_audit   # 子包工具
python -m panshi.tool.run_module x.py # 单文件工具
```

console script 在 `pip install -e .` 后可用；源码树内一律以 `python -m panshi.tool.<name>` 为准。

## 子工具结构约定

子包工具按 `license_header/` 的形态组织：

```text
panshi/tool/<name>/
├── __init__.py    # 包文档 + __all__
├── __main__.py    # python -m panshi.tool.<name>, 委托 cli.main
├── cli.py         # main(args=None) -> int, 统一参数与退出码
└── handlers/      # 按语言/平台拆的扫描器(需要时才有)
```

- 入口返回退出码 int，`__main__.py` 用 `raise SystemExit(main())`；
- 只用标准库时不要引第三方依赖；确需新增，按 `pyproject.toml` 的依赖注释同步登记；
- 需要 console script 时在 `pyproject.toml` 的 `[project.scripts]` 注册，命名用 `labs-` 前缀。

## 移植边界

- 移植自外部项目的 `tools/` 目录，只换了包前缀与命令行前缀，业务逻辑未改；
- `license_audit` 的语言 handler 里仍有按原项目布局写死的内置包名与目录表，要扫本仓需另开单调整；
- 移植文件统一走 MIT（与 `pyproject.toml` 的 `license = "MIT"` 一致）。

## License

MIT，见仓库根 [LICENSE](../../LICENSE)。
