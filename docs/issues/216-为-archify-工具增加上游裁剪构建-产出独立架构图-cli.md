# #216 特性[panshi]:为 archify 工具增加上游裁剪构建，产出独立架构图 CLI

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-19T15:06:23+01:00 |
| 关闭 | 2026-12-20T00:21:30+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/216 |

## 正文

## 背景（为什么要有它）

`panshi/tool/archify` 目前调用本机安装的 archify 技能（skill 目录形态）。archify 运行时本身是零 npm 依赖的独立 Node CLI，只是被封装成技能分发；为了在新机器离线部署、不依赖技能安装目录，需要把上游源码按裁剪清单裁成一份独立可执行的架构图渲染工具。

## 需求（要什么）

1. 在 `panshi/tool/archify/` 下新增裁剪构建工具 `trim.py`（入口 `python -m panshi.tool.archify.trim` / `labs-archify-trim`）；
2. 从上游仓库按锁定信息拉取（repo / 精确 commit / 归档 sha256），支持 `--source` 使用本地源码目录或本地归档离线构建；
3. 通过保留清单（keep-list）只拷贝裁剪所需的渲染资源到输出目录，不修改上游文件；生成自有薄入口 `bin/archify.mjs`、`package.json`、`README.md` 与 `UPSTREAM.json`；
4. 产物兼容现有 `labs-archify --archify <path>` 调用：支持 `render architecture <input.json> [output.html] [--quality standard|showcase] [--repo-root DIR]`；`architecture` 以外的类型或其它子命令明确报错；
5. 保留上游许可证与声明文件（`LICENSE`、`LICENSE-MIT`、`NOTICE`、`THIRD_PARTY_NOTICES.md`），构建产物不进入仓库（落在 `temp/` 或用户指定目录）；
6. 重复构建同一输入产物一致（幂等）；输出目录非空且非本工具产物时拒绝覆盖，除非 `--force`。

## 不在本次范围

- 不把上游任何 JS 源码提交进本仓；
- 不保留 archify 的 `pr` / `story` / `explainer` / `code-analysis` / `finalize` / `browser-check` 等子命令；
- 不引入上游源码 patch 队列（本形态靠清单裁剪 + 自有入口即可，无须 patch）；
- 不自动发布 npm 包。

## 验收（怎么算做完）

1. 用上游锁定版本构建出独立目录，含 `bin/archify.mjs`、裁剪后的渲染资源与许可证文件，体积明显小于完整技能目录；
2. 用本机 Node 实际运行产物 `render architecture` 生成 HTML 架构图，并与本地 archify 渲染结果同构（非空 HTML）；非法 JSON 返回非零；
3. 现有 `python -m panshi.tool.archify input.json out.html --archify <产物>/bin/archify.mjs` 可直接工作；
4. 单元测试覆盖裁剪清单、锁定校验、本地归档/目录源、幂等与拒绝覆盖、CLI 退出码；`python -m panshi.tool.archify.trim_test` 通过；
5. 同步更新 `panshi/tool/archify/README.md`、`panshi/tool/README.md`、`pyproject.toml`，编码与 `py_compile` 检查通过。

## 评论（1）

### 1. 2026-12-20T00:21:30+01:00 · wangfeng

已随本提交落地：新增 `panshi/tool/archify/trim.py`（锁定上游 commit/sha256、保留清单裁剪、`--source` 本地源码目录/归档离线构建、幂等替换与 `--force` 保护、许可证与声明保留）与 `launcher.mjs`（薄 Node 入口，兼容 `render architecture`，仅支持 architecture），同步 `labs-archify-trim` 入口、`launcher.mjs` package-data 与 README。`python -m panshi.tool.archify.trim_test` 31 项通过，`trim.py` 行/分支覆盖率 100%；产物 131 文件 5,126,310 字节，锁定归档源与本地技能目录源产物逐文件 sha256 一致；产物渲染 HTML（946,187 字节）与本机完整 archify 渲染逐字节一致，现有 `labs-archify --archify` 可直调；非法 JSON 退出 1，不支持类型/子命令退出 2；编码、行宽、`py_compile`、`node --check` 与 IDE lint 通过；当前环境未安装 `ruff` / `pyright`，这两项未实跑。
