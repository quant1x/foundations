# assets

出图用的素材原图。这里只放脚本的输入，不放产物。

| 文件 | 尺寸 | 用途 | 供给脚本 |
| --- | --- | --- | --- |
| `new-red-page-mouse.png` | 1536×1536 | 生肖鼠圆形剪纸的原始生成图，右下角带「元宝AI生成」水印，需在流水线第 1 步抹掉并转透明底 | `logo_prepare.py` |
| `seal-shu.png` | 216×216 | 篆书「鼠」字形，白底黑字，用于替换开光内的原美术字 | `logo_seal_glyph.py`、`logo_inner_circle.py` |

消费方是 `scripts/logo_*.py`，流程见 [scripts/README.md](../../scripts/README.md#logo-流水线) 的 logo 流水线一节。
新增素材时请在上面表格补一行，注明尺寸、用途与消费脚本。
