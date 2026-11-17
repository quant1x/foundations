# license：许可证合规工具域

与「许可证」相关的两件事各占一层子目录，共用上一层 `panshi.tool.vendored` 的 vendor 目录判定：

| 路径 | 作用 | 入口 |
| --- | --- | --- |
| `header/` | 仓库源码版权/许可证头部统一写头，按语言分 handler | `labs-license-header` / `python -m panshi.tool.license.header` |
| `audit/` | 第三方依赖许可证审计与归档，按语言扫描并刷新仓库根 `THIRD-PARTY-NOTICES.md` 机器区段 | `labs-license-audit` / `python -m panshi.tool.license.audit` |

两者各自带 README，写明用法、参数与边界。

## 结构

```text
panshi/tool/license/
├── __init__.py        # 包文档: 本层只做归属聚合, 不包一层调度器
├── header/            # 写头: cli / core / project_meta + 各语言 handlers
└── audit/             # 审计: cli / report / notices / todo / fetch + 各语言 handlers
```

## 边界

- 两个子工具都只用标准库，`python -m panshi.tool.license.<name>` 从仓库根执行，默认根取 cwd；
- `header` 只改源码文件顶部，`audit` 只写仓库根的声明 / 待办文件与 `third_party/licenses/` 归档；
- `audit` 对同一第三方库只保留**最高版本**一条记录：表格、闭包、待办与归档目录都只针对该版本，
  被淘汰版本的归档目录随审计清理，收尾还会校验归档与声明一致（缺目录 / 同库多版本 /
  版本不符都进待办），详见 [`audit/README.md`](audit/README.md)。

## License

本工具随 panshi 以 **MIT** 协议授权（[LICENSE](../../../LICENSE)）。
