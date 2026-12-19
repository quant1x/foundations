# #215 特性[panshi]:在 panshi/tool 下新增 archify 架构图渲染工具

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-19T14:24:49+01:00 |
| 关闭 | 2026-12-19T14:35:42+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/215 |

## 正文

## 背景（为什么要有它）

本机已安装 `archify` 技能（`archify` 3.3.5，含 `pr` 与 `render`/`finalize` 等子命令），它接受 architecture JSON 并渲染成架构图 HTML。仓库尚无统一的命令行入口把一份架构 JSON 渲染成图，每次都要手拼 `node <archify>/bin/archify.mjs render architecture <json> <out>` 并自己找安装路径。

## 需求（要什么）

1. 在 `panshi/tool/` 下新增 `archify` 工具子包，入口为 `python -m panshi.tool.archify <input.json> [output.html]` 与 console script `labs-archify`；
2. 输入为 archify 的 architecture JSON，输出为架构图 HTML（缺省与输入同名同目录，`.html` 后缀）；
3. 自动定位本机 archify CLI（PATH 上的 `archify` 或常见技能安装目录里的 `bin/archify.mjs`），并支持 `--archify PATH` 显式指定；
4. 参数透传 `--quality standard|showcase`（缺省 `showcase`）与 `--repo-root DIR`；只支持 `architecture` 类型；
5. 失败约定：输入缺失 / 参数非法退出 2；找不到 archify 或 node、archify 渲染失败退出 1，并输出明确错误信息；
6. 同步更新 `panshi/tool/README.md`、`pyproject.toml` 的 `[project.scripts]` 与目录 `README.md`。

## 不在本次范围

- 不复制 archify 的渲染、布局、校验逻辑，不内嵌 archify 源码；
- 不支持 `architecture` 以外的图示类型、`pr` 工单包、explainer、story；
- 不自动安装或升级 archify。

## 验收（怎么算做完）

1. `python -m panshi.tool.archify --help` 可用，`-V` 输出版本号；
2. 用本机 archify 示例 JSON 端到端生成 HTML 架构图（验证产物非空且含 HTML）；
3. 离线用例覆盖 CLI 解析、archify 定位、成功与失败路径，`python -m panshi.tool.archify.cli_test` 等用例通过；
4. `ruff check`、`pyright` 对新增文件无报错；
5. 文档与 `panshi/tool/README.md` 索引同批落地。

## 评论（1）

### 1. 2026-12-19T14:36:00+01:00 · wangfeng

已随本提交落地：新增 `panshi/tool/archify/`（`cli.py` / `locate.py` / `render.py` / 用例 / `README.md`）与 `labs-archify` 入口，封装本机 archify 的 `render architecture`；同步 `panshi/tool/README.md`、`pyproject.toml` 与离线部署说明。`python -m panshi.tool.archify.{cli,locate,render}_test` 共 26 项通过，三模块行 / 分支覆盖率 100%；本机 archify 端到端生成架构图 HTML 通过；UTF-8 无 BOM / LF / 行宽检查与 `py_compile` 通过。当前环境未安装 `ruff` / `pyright`，这两项未实跑。
