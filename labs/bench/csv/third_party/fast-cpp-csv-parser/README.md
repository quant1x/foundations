# fast-cpp-csv-parser（vendor）

Ben Strasser 的单头文件 CSV 解析器，仅用于 `labs/bench/csv` 的对照基准，不进任何生产目标。

| 项 | 值 |
| --- | --- |
| 上游 | <https://github.com/ben-strasser/fast-cpp-csv-parser> |
| 取用时 commit | `574a9fe4d323ba63416877a4a5fe59088d37aa34`（master HEAD） |
| 文件 | `csv.h`（原样拷贝，未改动）、`LICENSE`（BSD-3-Clause） |
| 许可证 | BSD-3-Clause，见同目录 `LICENSE` |

**为什么 vendor**：该库没有发布到 conan / vcpkg 的常规源，只有单头文件分发；基准要能离线复现，
只能把原文件随仓库带入，并在文档里写明来源与 commit。

**已知限制**：`LineReader::next_line()` 按 `\n` 切行，不跟踪引号状态，**不支持引号内换行**。
因此它只在 `corpus_singleline.csv`（无跨行记录）上与其余实现对比，不参与主语料 `corpus.csv`。
