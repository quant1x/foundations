# #113 特性[data.zone]:Rust/Go/C++ 接入跨语言对拍样本

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-19T09:57:26+01:00 |
| 关闭 | 2026-11-19T10:00:57+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/113 |

## 正文

## 背景

跨语言对拍样本 `zone_samples.json` 已由 Python 生成，Zig 已接入（#112）。Rust / Go / C++
仍用各自手写的期望值，等于三份“自证”。

## 需求

- Rust / Go / C++ 的 zone 用例读取同一份 `panshi/data/zone_samples.json`：
  - 先比对自己拼出的 TZif 的 SHA-256，确认与 Python 字节一致；
  - 再逐条断言时区清单、偏移、墙钟分类与时间戳。
- 各语言的处理：
  - Rust：`CARGO_MANIFEST_DIR` 定位文件，`serde_json` + `sha2`（已是依赖）；
  - Go：同目录相对路径，`encoding/json` + `crypto/sha256`；
  - C++：编译期传入源码根，`rapidjson` + EVP 摘要。
- 文档：`zone.md` 的契约测试段改成五侧共用同一份样本。

## 不在本次范围

- 真实下载样本；Zig 的下载引导（#111）。
- 样本内容扩展（仍由 Python 的 `--write-samples` 决定）。

## 验收

1. `cargo test -p panshi data::zone`、`go test ./panshi/data/`、
   `ctest -R panshi_data` 均包含“样本一致”用例并通过。
2. 任一语言改动 TZif 构造或换算语义时，该用例失败。
3. `zone.md` 与代码一致。

## 评论（0）
