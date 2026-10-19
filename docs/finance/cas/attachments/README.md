# attachments

`cas/` 下各条目引用的原件（PDF / DOCX / DOC / XLSX）。

- 文件名由 `scripts/casc_sync.py` 生成，格式 `<条目 slug>_att<N>.<ext>`，与条目 markdown
  里的相对链接一一对应；**不要手工改名**。
- 原件优先于转换文本：正文抽取失败（影印件、旧版 .doc 等）时，以本目录的原件为准。
- 每个条目的附件清单与出处链接见对应 `../<slug>.md` 的「附件」段。
