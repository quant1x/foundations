# finance

财务口径资料。**跨品种**：不绑定证券、外汇等任一资产大类，放的是准则、科目、口径这类通用材料。

- 这里只收**原始资料与口径说明**；要落成数据契约与代码的，去 `panshi/data/`（Rust 侧同构）。
- 文件一律用 ASCII 小写下划线命名（中文文件名会让脚本、跨平台工具与 git 索引显示都变麻烦）。
- 新增资料请同步登记到**所在目录**的 README 索引，并写明主题与来源。
- 准则类资料由 `python scripts/casc_sync.py` 抓取，索引写入 `cas/README.md` 的 `casc-index` 标记位，不要手改标记之间的内容。

## 原文缺口

哪些资料不完整、缺在哪一节、影响哪个 TODO，统一登记在 [cas/source_gaps.md](cas/source_gaps.md)。

## 索引

**国内的会计类资料一律在 `cas/` 下**，`finance/` 本身不再按制度分目录：

| 目录 | 主题 | 说明 |
| --- | --- | --- |
| [cas](cas/README.md) | 中国会计准则体系 | 准则原文、解释、其他规定、工作通知、应用指南、附件，以及历次制度版本 |

`cas/` 下的历次制度版本：

| 子目录 | 主题 | 说明 |
| --- | --- | --- |
| [cas/liangze_1993](cas/liangze_1993/) | 两则两制（1993） | 法规清单台账、13 个行业会计制度全文与科目表 |
| [cas/qiye_kuaiji_2001](cas/qiye_kuaiji_2001/) | 企业会计制度（2001） | 财会〔2000〕25 号原文 PDF（456 页）与会企 01/02 核对 |
| [cas/jinrong_2001](cas/jinrong_2001/) | 金融企业会计制度（2001） | 财会〔2001〕49 号全文；无科目表，另附条文项目对照 |
| [cas/minhang_2003](cas/minhang_2003/) | 民航企业会计核算办法（2003） | 财会〔2003〕18 号；增设 6 个科目 |
| [cas/shigong_2004](cas/shigong_2004/) | 施工企业会计核算办法（2003） | 财会〔2003〕27 号；增设 7 个科目 |
| [cas/tielu_2004](cas/tielu_2004/) | 铁路运输企业会计核算办法（2004） | 财会〔2004〕4 号；增设 8 个科目 |
| [cas/dianxin_2003](cas/dianxin_2003/) | 电信企业会计核算办法（2002） | 财会〔2002〕17 号；增设 5 个科目 |
| [cas/nongye_2005](cas/nongye_2005/) | 农业企业会计核算办法（2004） | 财会〔2004〕5 号；附件 1 增设 15 个科目 |

## 文档解析工具链

本目录的原文是财政部网页、Word 附件和带文本层的 PDF，**都不需要 OCR**。现有链路全部用 pip 装得上的库：

| 层 | 工具 | 用途 |
| --- | --- | --- |
| 原生 PDF 文本与坐标 | `pymupdf` 1.28、`pdfplumber` 0.11 | 会企 01/02 的行次就是从 PDF 文本层取的 |
| Word 附件（.doc，UTF-16LE） | 标准库 + 正则 | 施工、农业、民航的 .doc 都走这条 |
| HTML 转载页 | 标准库 + 正则 | 铁路、电信的网页存档 |
| 图像预处理、红章分离 | `opencv-python-headless` 5.0 | 扫描件进来时才有用 |
| 中文大写金额转数字 | `cn2num` | 回单金额交叉校验用 |

**OCR 引擎在 Python 3.15 上装不了**（环境固定为 3.15.0，只走 pip）：

```
pip install torch          → No matching distribution found
pip install onnxruntime    → No matching distribution found
pip install openvino       → No matching distribution found
pip install paddlepaddle   → No matching distribution found
```

清华源与官方源（`--index-url https://pypi.org/simple`）都试过，结论一致：PaddleOCR、RapidOCR、EasyOCR
这些包本身能装，但它们的推理后端（paddle / onnxruntime / torch / openvino）都还没有 3.15 的轮子。
`pytesseract` 是纯 Python 包装，缺系统级 `tesseract` 二进制，也已卸载。

所以扫描件与拍照件**暂不接入**：等后端发布 3.15 轮子后直接 `pip install`，不需要改现有链路。
在此之前，凡是带文本层的政府文件、Word 附件、电子对账单，用上面四个库就够。

## 制度时间轴

1993-07-01 两则两制（13 个分行业会计制度）→ 2001-01-01《企业会计制度》（85 个科目）→
行业核算办法在《企业会计制度》上增设专用科目：民航 2003（+6）、电信 2003（+5）、
施工 2004（+7）、铁路 2004（+8）、农业 2005（+15）→ 2007-01-01 企业会计准则（CAS）。
金融走另一条线：1993 财会字〔1993〕11 号 → 财会〔2001〕49 号（无科目表，2011 年废止）。

1993→2001 的科目级迁移覆盖 11 个行业、692 个科目（工业、商品流通、旅游饮食服务、房地产、
施工、交通运输、铁路、农业、对外经济合作、民航、邮电）；银行与金融性公司只做到条文项目。
