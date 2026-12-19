# archify — 用本机 archify 从 JSON 生成架构图

> 模块目录 `panshi/tool/archify/`，分发为 `panshi.tool.archify`，命令行入口 `labs-archify`，裁剪构建入口 `labs-archify-trim`。

薄封装：不自带渲染器与 schema，把一份 archify 的 **architecture JSON** 交给本机已安装的
[archify](https://github.com/tt-a1i/archify) 技能渲染成架构图 HTML。校验、布局与产物格式
以 archify 为准，本工具只负责定位入口、传参与映射退出码。另带一个**裁剪构建**工具：
按锁定版本从上游仓库拉取源码，用保留清单裁出独立的架构图 JS CLI（只存配方，不把上游源码
提交进本仓）。

## 定位与边界

- **做**：定位本机 archify（PATH 上的 `archify` 或技能安装目录中的 `bin/archify.mjs`，也可
  `--archify` 显式指定）；`render architecture` 透传 `--quality` / `--repo-root`；
  另提供 `trim` 从上游锁定 commit 裁剪独立 JS CLI；
- **不做**：只支持 `architecture` 图示类型；不处理 `archify pr` 工单包、explainer、story；
  不安装或升级 archify，不重复实现 schema 校验与布局；裁剪构建不保留上游其它子命令，也
  不维护上游源码 patch 队列（上游保留文件原样拷贝，差异由自有薄入口承担）。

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

## 裁剪构建（独立 JS 工具）

`trim.py` 把上游 archify 按配方裁成一份独立、零 npm 依赖的架构图 CLI：

- **锁定来源**：上游仓库 `https://github.com/tt-a1i/archify`、版本 `3.3.5`、精确 commit
  与归档 sha256 写在 `trim.py` 顶部，下载与缓存命中都校验 sha256，并核对上游
  `package.json` 的版本；
- **保留清单**（`KEEP_PATHS`）：`renderers/architecture`、`renderers/shared`、`assets`、
  `locales`、`brand-marks`、`explainer`、`scripts/check-render-output.mjs`、
  `story/vendor/html-parser.mjs`（后三项是架构渲染器修复链的静态依赖）以及
  `LICENSE` / `LICENSE-MIT` / `NOTICE` /
  `THIRD_PARTY_NOTICES.md`（运行期声明模块会在导入时读取）；上游文件原样拷贝，不修改；
- **自有产物**：`bin/archify.mjs`（薄入口，兼容 `archify render architecture <json> [html]
  [--quality ...] [--repo-root ...]`）、`package.json`、`README.md`、`UPSTREAM.json`
  （记录锁定来源与保留清单）。以上在 `launcher.mjs` 与 `trim.py` 中维护，上游源码不入仓；
- **输入源**：缺省从缓存（输出目录旁的 `upstream-cache/`）或锁定归档下载；`--source` 可给
  本地源码目录（含 `archify/` 的仓库根或技能目录本身）或本地 `.tar.gz` 归档，用于离线构建；
- **写出约定**：输出到 `--out`（缺省 `temp/panshi/tool/archify/dist`，不入库）；同一输入
  重复构建逐字节一致；已存在目录仅空目录或带 `UPSTREAM.json` 的本工具产物可替换，
  其它情况需 `--force`；失败清理暂存目录。

```text
python -m panshi.tool.archify.trim                      # 缺省输出 temp/panshi/tool/archify/dist
python -m panshi.tool.archify.trim --source /opt/archify-3.3.5 --out /opt/archify-dist
python -m panshi.tool.archify app.json out.html \
    --archify temp/panshi/tool/archify/dist/bin/archify.mjs
labs-archify-trim --force                              # console script 等价入口
```

| 选项 | 语义 |
| --- | --- |
| `--out DIR` | 输出目录（缺省 `temp/panshi/tool/archify/dist`） |
| `--source PATH` | 本地上游源码目录或 `.tar.gz` 归档；缺省按锁定 commit 下载 / 用缓存 |
| `--force` | 允许覆盖非空且非本工具产出的输出目录 |

裁剪产物只支持 `render architecture`；其它类型或子命令以退出码 `2` 明确拒绝。其许可证随上游
为 Apache-2.0（保留四份上游许可证与声明文件）。

## 离线部署（无外网）

运行期零联网：本工具只用标准库与同仓 `mpr.base.console`（导入期不加载第三方包），archify 的
`render` 也是本地 Node 渲染。目标机只需 Python ≥ 3.12 与 Node.js ≥ 18，不需要 PyPI / GitHub / npm。

1. 在已装好本工具与 archify 的机器上准备两份：本仓源码，以及 archify 运行时 —— 可直接
   拷贝技能目录（`~/.codebuddy/skills/archify`；自包含、无 `node_modules`），或先用
   `python -m panshi.tool.archify.trim` 裁出一份独立目录（约 5 MB、无技能外壳）带走；
2. 解压到目标机（示例 `/opt/foundations` 与 `/opt/archify`），从源码目录直接运行：

   ```bash
   cd /opt/foundations
   python -m panshi.tool.archify input.json /tmp/app.html \
       --archify /opt/archify/bin/archify.mjs
   ```

   不想每次传 `--archify` 时，把运行时放到 `~/.codebuddy/skills/archify`（命中自动探测），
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
├── trim.py         # 裁剪构建：上游锁定拉取、清单裁剪、产物写出
├── launcher.mjs    # 裁剪产物的自有薄 Node 入口模板（随包分发）
├── render_test.py  # 命令组装与成败判定用例
├── locate_test.py  # 入口探测用例
├── cli_test.py     # CLI 解析与退出码用例
└── trim_test.py    # 裁剪构建用例（不触网、不依赖 Node）
```

端到端渲染依赖本机真实 archify（外部运行时），入库用例用 mock 覆盖命令组装与裁剪逻辑；
裁剪产物另由 `node <out>/bin/archify.mjs render architecture` 实跑验证。`launcher.mjs` 在
`pyproject.toml` 的 `package-data` 中声明，否则安装后的裁剪构建会缺入口模板。

## License

本工具代码随 panshi 以 **MIT** 协议授权（[LICENSE](../../../LICENSE)）；裁剪产物包含
上游 archify 的 Apache-2.0 代码，产物内保留 `LICENSE` / `NOTICE` /
`THIRD_PARTY_NOTICES.md` / `LICENSE-MIT` 并注明来源 commit。
