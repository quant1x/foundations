# #182 特性[mpr]:补 mpr.yaml 的 C++ / Go / Zig 对等实现

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-07T04:22:24+01:00 |
| 关闭 | 2026-12-07T04:41:09+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/182 |

## 正文

## 背景（为什么要有它）

`mpr/yaml` 的 Python spec 与 Rust 生产实现已随 #180 / #181 落地：零三方依赖、保注释格式化、
证据链完整。按仓库的语言角色（§2.2），C++ / Go / Zig 是可选对等实现，目前三侧都还没有 YAML
模块，`mpr/yaml/` 目录下的功能表只能写 `—`。

## 需求（要什么）

- 在 `mpr/yaml/` 下补齐 `yaml.h` / `yaml.cpp`、`yaml.go`、`yaml.zig`，路径与 Python / Rust 同形；
- 公开能力对位：解析文本 / 文件、格式化输出 / 写出，节点树（标量 / 映射 / 序列）与注释
  （`head` / `trailing`）；错误区分语法错误与未实现写法；
- 语义与 Python spec 一致：类型解析表、块 / 流式集合、块标量、跨行裸标量、注释四种位置、
  统一版式、幂等；
- 零三方依赖；未实现特性（锚点 / 别名、标签、多文档、复杂键、合并键）返回明确错误；
- 各语言用例与 Python 同一批边界样本；格式化文本由 Python 侧生成期望值，只做比对。

## 不在本次范围

- YAML 1.2 全量特性；
- 切换 `mpr/base/config.py` 与 `labs/sta` 的 PyYAML 调用；
- 把三侧纳入发布物（`mpr` 仍随 `panshi` 分发 Python；Rust `publish = false`）。

## 验收（怎么算做完）

- `go test ./mpr/yaml/`、C++（CMake 预设）与 Zig 用例全部通过；
- 三侧对仓内 201 个 YAML 的格式化输出与 Python 逐字节一致，二次格式化稳定；
- C++ `clang-tidy` / `clang-format --dry-run -Werror`、Go `gofmt -l` / `go vet`、Zig
  `zig fmt --check` 干净；
- `mpr/yaml/yaml.md` 的 §1 / §2 状态与载体同步，目录 `README.md` 文件表补齐。

## 评论（4）

### 1. 2026-12-07T04:41:07+01:00 · wangfeng

已随 032bd67 落地：C++ / Go / Zig 对等实现与用例通过；仓内 201 个 YAML 的格式化文本与 Python 逐字节一致；gofmt / go vet / clang-format / zig fmt 干净。C++ 本机以 clang++ 构建验证，MSVC 预设因 Conan 缺 libcurl/openssl prebuilt 未跑。

### 2. 2026-12-07T05:13:15+01:00 · wangfeng

Conan 预编译已补齐并验证：本机以 --build=missing 从源码构建 openssl/3.6.4 与 libcurl/8.21.0 并写入本地缓存；随后 conan install 1.3s 完成，cmake --preset release-dynamic 配置成功，MSVC v143 构建 mpr_yaml_test 通过，ctest -R mpr_yaml 通过（1/1）。

### 3. 2026-12-07T05:20:15+01:00 · wangfeng

补记（462052d）：Go 用例 52 条、语句覆盖 97.7%；Zig 用例 13 组；C++ 覆盖率缺口（行 82.86% / 分支 75.96%）已写入 yaml.md §4.2 与 §5 TODO，按决定暂搁置。

### 4. 2026-12-07T05:25:15+01:00 · wangfeng

Go 覆盖率已补齐：用例 55 条，语句覆盖 100%；yaml.md 将 Go 门槛收紧为 100%。随 80c1369。
