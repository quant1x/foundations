# #211 特性[panshi/tool]:把 md2pdf 整理为 labs-md2pdf 工具

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-11T03:47:47+01:00 |
| 关闭 | 2026-12-11T03:52:14+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/211 |

## 正文

## 背景（为什么要有它）

`panshi/tool/` 下出现一份未入库的 `md2pdf.py`：把 Markdown 文档转成 PDF（HTML + Playwright
无头 Chromium）。它原本是某个具体项目里的排版脚本，整份搬进来时处处带着原项目的痕迹：

- 版权头沿用了原项目那一份（AGPL-3.0-only），与本仓头部的写法不一致；
- 用法与默认源写死成 `python scripts/md2pdf.py` + `PROJECT-PLAN.md`，本仓两者都不存在；
- 中间 HTML 写死到 `ROOT/temp/md2pdf/`，与源文件不同目录，正文里的相对路径图片取不到；
- 内置一份六十余行的表头列宽权重表，只对那份计划文档成立；
- 没有用例、没有 README，也没在 `pyproject.toml` 注册入口。

## 需求（要什么）

- 落成子包 `panshi/tool/md2pdf/`（`cli.py` / `render.py` / `pdf.py`、`__init__.py`、
  `__main__.py`），符合本层「子工具结构约定」；
- 版权头与包文档按本仓口径重写；
- 注册 console script `labs-md2pdf`，第三方依赖 `markdown` + `playwright` 收进可选组
  `panshi[pdf]`，缺包时报错并给出安装命令，不静默降级；
- 去掉写死的默认源与 `temp/` 中间 HTML：源文件必须显式给出，中间 HTML 落源文件同目录、
  打印后删除（Chromium 只允许 `file://` 文档加载 `file://` 子资源，同目录才能取到相对路径图片）；
- 列宽改为按「表头长度 + 内容采样」自动分配，保留 `--col-weights` 覆盖个别列；
- 补 `md2pdf_test.py` 用例与本目录 `README.md`，并在 `panshi/tool/README.md` 登记。

## 不在本次范围

- 不扩 Markdown 方言（脚注、数学公式、mermaid 一律不管）；
- 不做封面、页眉与自定义模板；
- 不做 Rust / Go 对等实现（纯排版工具，不进跨语言契约）；
- 不改 `markdown` / `playwright` 的版本策略，也不把浏览器下载纳入仓库脚本。

## 验收（怎么算做完）

- `python -m panshi.tool.md2pdf.md2pdf_test` 通过；
- `python -m panshi.tool.md2pdf <dir>/x.md --toc` 生成 PDF，打印结束后目录内不留
  `.<名>.md2pdf.html`；
- `labs-md2pdf -V` 输出版本号后退出；
- `ruff check panshi/tool/md2pdf` 与 `pyright panshi/tool/md2pdf` 无告警。

## 评论（1）

### 1. 2026-12-11T03:52:14+01:00 · wangfeng

已随 80f1d38 落地：新增 `panshi/tool/md2pdf/` 子包（cli / render / pdf）与 `labs-md2pdf` 入口，`markdown` + `playwright` 收进可选组 `panshi[pdf]`；原项目的 `PROJECT-PLAN.md` 默认源、`scripts/` 用法、`ROOT/temp` 中间 HTML 与那份表头权重表一并去掉，中间 HTML 改落源文件同目录、打印后删除。`python -m panshi.tool.md2pdf.md2pdf_test` 28 条通过，`ruff check` 与 `pyright` 无告警，端到端生成 PDF 后不残留中间文件。未 push。
