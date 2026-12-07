# #181 特性[mpr]:补 mpr.yaml 的 Rust 对等实现

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-07T03:58:29+01:00 |
| 关闭 | 2026-12-07T04:21:23+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/181 |

## 正文

## 背景（为什么要有它）

`mpr/yaml` 的 Python spec 已随 #180 落地：只依赖标准库的解析 / 保注释格式化，63 条用例、行与分支
覆盖率 100%。按仓库的语言角色（§2.2），Rust 是生产实现，语义必须与 Python spec 一致；目前
`mpr/yaml/` 下只有 Python，Rust 侧缺失。

## 需求（要什么）

- 在 `mpr/yaml/yaml.rs` 落地 `mpr::yaml`，由 `mpr/mod.rs` 用 `#[path]` 声明，路径与 Python 同形；
- 公开 API 对位：`loads` / `load` / `dumps` / `dump`，`Document` / `Node`（`Scalar` / `Mapping` /
  `Sequence`）/ `MappingEntry` / `SequenceItem`，`YamlError` / `YamlUnsupportedError`；
- 语义与 Python spec 逐项一致：类型解析表、块 / 流式集合、块标量、跨行裸标量、注释四种位置的
  归属、统一版式、幂等与失败约定；
- 零三方运行时依赖，只用标准库；
- 未实现特性（锚点 / 别名、标签、多文档、复杂键、合并键）返回明确的错误类型，不静默降级。

## 不在本次范围

- C++ / Go / Zig 对等实现；
- 切换 `mpr/base/config.py` 与 `labs/sta` 的 PyYAML 调用；
- YAML 1.2 全量特性。

## 验收（怎么算做完）

- `cargo test -p quant1x-mpr --lib yaml` 通过，覆盖同一批边界样本（块 / 流式集合、块标量、
  注释归属、CRLF 输入、错误分类）；
- 期望值由 Python spec 生成，Rust 只做比对，不反向定义语义；
- `cargo fmt --check` 与 `cargo clippy -p quant1x-mpr -- -D warnings` 干净；
- `mpr/yaml/yaml.md` 的 §1 / §2 状态更新为「已落地」，Rust 载体与测试命令同步。

## 评论（1）

### 1. 2026-12-07T04:21:21+01:00 · wangfeng

已随 d836047 落地：Rust mpr::yaml 与 48 条用例通过，行 / 函数覆盖率 100%；全仓 201 个 YAML 的格式化文本与 Python 逐字节一致；cargo fmt / clippy 干净。
