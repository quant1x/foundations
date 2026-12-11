# md2pdf — Markdown 文档转 PDF

> 模块目录 `panshi/tool/md2pdf/`，分发为 `panshi.tool.md2pdf`，命令行入口 `labs-md2pdf`。
>
> 链路两段：Markdown 先转成带打印样式的整页 HTML，再交给 Playwright 的无头 Chromium
> 打印。表格按「表头长度 + 内容采样」自动分配列宽，短列不会被压成一字宽。

## 定位与边界

给仓库里的长文档（设计稿、工单汇总、规范整理）出一份能直接发出去的 PDF：

- **做**：表格列宽分配、目录、纸张与页边距（含 GB/T 9704-2012 公文版式）、页脚页码、
  相对路径图片；
- **不做**：不认 Markdown 方言扩展（脚注、数学公式、mermaid 都不管），不改源文件，
  也不基于模板生成封面与页眉。

产物只有目标 PDF 一个：中间 HTML 落到源文件所在目录（`.<目标名>.md2pdf.html`），打印
结束即删除。之所以不放到别处，是因为 Chromium 只允许 `file://` 文档加载 `file://`
子资源 —— 与源文件同目录才能按正文里的相对路径取到图片，又不必改写图片 URL。

## 调用方式

```text
python -m panshi.tool.md2pdf docs/某设计.md          # 输出 docs/某设计.pdf
python -m panshi.tool.md2pdf docs/某设计.md --toc     # 标题后插目录
python -m panshi.tool.md2pdf x.md out.pdf --preset gb # 指定输出名与公文版式
labs-md2pdf docs/某设计.md                            # console script 等价入口（pip install -e . 后）
```

| 选项 | 语义 |
| --- | --- |
| `src` / `dst` | 源 Markdown 与目标 PDF；`dst` 缺省与源同名、同目录 |
| `--page-size {A4,A3,Letter,Legal}` | 纸张，默认 `A4` |
| `--landscape` | 横向 |
| `--font` / `--font-size` | 字体与正文字号，默认微软雅黑 + `13px` |
| `--preset {compact,report,gb}` | 页边距预设：`compact` 12mm/10mm、`report` 四边 25mm、`gb` 公文版式 37/26/35/28mm |
| `--margin` | CSS 简写页边距（1 / 2 / 4 段），覆盖 `--preset` |
| `--toc` / `--toc-depth` | 在首个一级标题后插目录，默认列到三级标题 |
| `--no-page-numbers` | 不打印页脚 `当前页 / 总页数` |
| `--col-weights FILE` | 列宽配置 JSON（`{表头: 权重}`），覆盖个别列的自动权重 |

退出码：`0` 已生成；`1` 缺可选依赖或本机没有 Chromium；`2` 参数非法 / 源文件不存在。

## 两处口径

- **列表缩进**：本仓 Markdown 用 2 空格缩进，python-markdown 只认 4 空格才算嵌套，
  转换前翻倍；围栏代码块内的行不动。引用块里的列表同样处理，`>` 后的那个空格不算缩进。
- **表格列宽**：默认由表头长度与最多 8 个单元格的内容长度估权重，再按占比换成百分比；
  命中 `--col-weights` 的表头用给定权重。任何列都不低于平均权重的 35%，避免被挤成
  一字宽。
- **删除线**：`~~文字~~` 由正则转成 `<del>` —— `del_ins` 扩展不在 python-markdown
  的标准扩展里。

## 依赖

两个第三方包都是可选依赖，装不上不影响 panshi 核心能力：

```bash
pip install "panshi[pdf]"     # markdown + playwright
playwright install chromium   # 首次使用需下载浏览器（约 120MB）
```

缺包或缺浏览器时报错并给出上面两条命令，不会静默降级成纯文本或空 PDF。

## 目录结构

```text
panshi/tool/md2pdf/
├── __init__.py     # 包文档与对外 API (main)
├── __main__.py     # python -m panshi.tool.md2pdf 入口，委托 cli.main
├── cli.py          # 参数解析、列宽配置读取、流程编排与退出码
├── render.py       # Markdown → 整页 HTML（CSS、目录、列宽、列表缩进）
├── pdf.py          # HTML → PDF（Playwright 无头 Chromium、纸张与页边距）
└── md2pdf_test.py  # 渲染与参数解析用例 (python -m panshi.tool.md2pdf.md2pdf_test)
```

`render` 与 `pdf` 之间只传一段 HTML 字符串，因此不装 Chromium 也能单独校验渲染结果。

## License

本工具随 panshi 以 **MIT** 协议授权（[LICENSE](../../../LICENSE)）。
