# archify — 用本机 archify 从 JSON 生成架构图

> 模块目录 `panshi/tool/archify/`，分发为 `panshi.tool.archify`，命令行入口 `labs-archify`。

薄封装：不自带渲染器与 schema，把一份 archify 的 **architecture JSON** 交给本机已安装的
[archify](https://github.com/tt-a1i/archify) 技能渲染成架构图 HTML。校验、布局与产物格式
以 archify 为准，本工具只负责定位入口、传参与映射退出码。

## 定位与边界

- **做**：定位本机 archify（PATH 上的 `archify` 或技能安装目录中的 `bin/archify.mjs`，也可
  `--archify` 显式指定）；`render architecture` 透传 `--quality` / `--repo-root`；
- **不做**：只支持 `architecture` 图示类型；不处理 `archify pr` 工单包、explainer、story；
  不安装或升级 archify，不重复实现 schema 校验与布局。

## 调用方式

```text
python -m panshi.tool.archify app.architecture.json            # 输出 app.architecture.html
python -m panshi.tool.archify app.json docs/app.html --quality standard
python -m panshi.tool.archify app.json --archify ~/.codebuddy/skills/archify/bin/archify.mjs
labs-archify app.json                                           # console script 等价入口
```

| 选项 | 语义 |
| --- | --- |
| `src` | architecture 输入 JSON |
| `dst` | 输出 HTML；缺省与输入同目录同名、后缀换 `.html` |
| `--quality {standard,showcase}` | archify 质量档，默认 `showcase`；密集图改 `standard` |
| `--repo-root DIR` | 透传给 archify，作为源码证据校验根目录 |
| `--archify PATH` | archify 入口路径（`bin/archify.mjs` 或可执行文件）；缺省自动探测 |

入口探测顺序：`--archify` 显式路径 → PATH 上的 `archify` → 用户主目录下
`.codebuddy` / `.claude` / `.codex` / `.agents` 的 `skills/archify/bin/archify.mjs`。
`.mjs` / `.js` / `.cjs` 入口经 `node` 启动，需要 Node.js 18+。

退出码：`0` 已生成 HTML；`1` 找不到 archify 或 node、archify 渲染失败或未产出文件；
`2` 参数非法或输入 JSON 不存在。

## 离线部署（无外网）

运行期零联网：本工具只用标准库与同仓 `mpr.base.console`（导入期不加载第三方包），archify 的
`render` 也是本地 Node 渲染。目标机只需 Python ≥ 3.12 与 Node.js ≥ 18，不需要 PyPI / GitHub / npm。

1. 在已装好本工具与 archify 的机器上打包两份目录：本仓源码，以及 archify 技能目录
   （`~/.codebuddy/skills/archify`；自包含、无 `node_modules`）；
2. 解压到目标机（示例 `/opt/foundations` 与 `/opt/archify`），从源码目录直接运行：

   ```bash
   cd /opt/foundations
   python -m panshi.tool.archify input.json /tmp/app.html \
       --archify /opt/archify/bin/archify.mjs
   ```

   不想每次传 `--archify` 时，把技能目录放到 `~/.codebuddy/skills/archify`（命中自动探测），
   或在 PATH 上放包装脚本 `exec node /opt/archify/bin/archify.mjs "$@"`；
3. 需要 `labs-archify` 命令时，在有构建环境的机器上打 wheel 再拷贝安装：

   ```bash
   pip wheel --no-deps -w dist <本仓源码目录>
   pip install --no-index --no-deps dist/panshi-*.whl
   ```

   本工具不依赖 `holidays` / `requests`，`--no-deps` 不影响它；用 panshi 其它功能时再按需离线提供。

可选：设 `ARCHIFY_UPDATE_CHECK_DISABLED=1` 关闭 archify 的更新检查（`render` 本身不检查）。

## 目录结构

```text
panshi/tool/archify/
├── __init__.py     # 包文档与对外导出
├── __main__.py     # python -m panshi.tool.archify 入口，委托 cli.main
├── cli.py          # 参数解析、默认输出路径、退出码映射
├── locate.py       # 定位 archify 入口（显式 / PATH / 技能安装目录）
├── render.py       # 组装 argv 并调用 subprocess（全包唯一子进程出口）
├── render_test.py  # 命令组装与成败判定用例
├── locate_test.py  # 入口探测用例
└── cli_test.py     # CLI 解析与退出码用例
```

端到端渲染依赖本机真实 archify（外部运行时），入库用例用 mock 覆盖命令组装与错误路径。

## License

本工具随 panshi 以 **MIT** 协议授权（[LICENSE](../../../LICENSE)）。
