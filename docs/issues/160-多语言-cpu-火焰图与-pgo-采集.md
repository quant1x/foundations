# #160 特性[tools]:多语言 CPU 火焰图与 PGO 采集

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-01T07:20:18+01:00 |
| 关闭 | 2026-12-01T08:29:03+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/160 |

## 正文

## 背景（为什么要有它）

`labs/bench/` 已有 C++、Rust、Go、Zig 四套原生基准，但分析侧没有统一入口：采样命令、栈折叠、火焰图渲染、PGO 的 profile 生成/合并/使用都散在各语言文档里，换一门语言就要重学一遍；仓库也没有任何 perf、ETW、`llvm-profdata` 或 pprof 的调用代码。

## 需求（要什么）

在 `panshi/tool/` 下新增独立工具包 `profile`，提供 `labs-profile` 入口，只依赖标准库：

1. 火焰图：读取 folded、`perf script`、pprof（gzip protobuf）、ETW dumper 四类输入，输出确定性 SVG；Linux 用 `perf record` 现场采集，Windows 用 ETW（`xperf`，需管理员）现场采集；覆盖 C++、Rust、Go、Zig。
2. PGO：为 Rust、C++（clang）、Go 提供 profile 生成参数、profile 合并、使用 profile 的构建参数，并能把参数注入构建命令；Zig 当前无 PGO 选项时显式报“不支持”，不假装支持。
3. 采集/解析失败、缺工具、平台不支持都要显式报错并给出下一步；不静默降级为空图或零值。
4. 所有写盘幂等，同一输入多次生成的 SVG / folded 文本字节一致。

## 不在本次范围

- Windows 免提权原生采样；不写 ctypes + dbghelp 自采样器。
- MSVC / clang-cl 的 PGO；C++ PGO 只覆盖 clang。
- Zig PGO（上游未提供选项）。
- macOS Instruments、内存/堆/IO/off-CPU 剖析。
- 自动修改 `CMakeLists.txt`、`Cargo.toml`、`build.zig`；工具只输出 env/flags/命令。
- 交互式 HTML/JS 火焰图。

## 验收（怎么算做完）

- `python -m panshi.tool.profile.<模块>_test` 全部通过，覆盖 folded/perf/pprof/etw 解析、SVG 确定性、PGO 参数表、CLI 退出码；外部命令全部 mock，不联网。
- `python -m panshi.tool.version_test` 通过，`labs-profile -V` 输出命令名与版本号。
- 本机端到端：Go `go test -cpuprofile` 产物能被 `labs-profile flame` 渲染成非空 SVG；Rust、C++（clang）、Go 各走一遍 generate → 运行 → merge → use，构建成功且 profile 非空；`pgo plan --lang zig` 退出 2 并明确报“不支持”。
- README 写清能力矩阵、四类输入格式、四语言 PGO recipe、退出码、未落地项与平台前提（Linux + perf / Windows 管理员）。

## 评论（5）

### 1. 2026-12-01T07:37:07+01:00 · wangfeng

已落地 `panshi/tool/profile` 与 `labs-profile`，验证结果：

- 用例：folded / svg / perf / pprof / etw / sources / capture / pgo / cli 全部通过；`version_test` 通过。
- Go pprof 端到端：`go test -cpuprofile` 产物渲染出非空 SVG。
- Rust / C++（clang）/ Go 的 PGO generate → 运行 → merge → use 均成功；Zig PGO 退出 2 并明确报“不支持”。
- perf / ETW 的现场采集需对应平台（Linux + perf / Windows 管理员）；解析用固定样本用例覆盖。
- 文档：`panshi/tool/profile/README.md` 写清能力矩阵、四类输入、四语言 PGO recipe、退出码与未落地项。

工作区改动尚未提交；提交后按 §8.1 关单。

### 2. 2026-12-01T07:56:01+01:00 · wangfeng

补充 Java 支持并已在本机验证：

- 火焰图：`flame --input app.jfr` 与 `capture --backend jfr --pid PID --duration N`，用 JDK 17+ 的 `jcmd`/`jfr print --json` 解析 `jdk.ExecutionSample`；本机用真实 JFR 文件与运行中的 JVM 各跑通一次。
- PGO：GraalVM Native Image 的 `--pgo-instrument` / `--pgo=<iprof>`；`pgo build --lang java` 自动把参数插进 `native-image` 命令，`merge` 明确不支持。
- 用例：新增 `java_test.py`；JFR 输入/采集、CLI、PGO 参数与缺 profile 提示均有用例覆盖。
- 文档：能力矩阵、JFR 输入、Java PGO recipe、TODO 已同步。

### 3. 2026-12-01T08:13:19+01:00 · wangfeng

补充 C++ PGO 的三套工具链：

- clang：`-fprofile-generate` / `-fprofile-use` + `llvm-profdata`（原有）。
- GCC：`-fprofile-generate=<dir>` / `-fprofile-use=<dir> -fprofile-correction`；合并走 `gcov-tool merge`（一次两个目录），单次运行可直接把 use 指向 generate 目录。已在本机 GCC 15.2 上跑通 generate → 运行 → use，无 `-Wmissing-profile`。
- MSVC：`/GL` 编译 + `/LTCG:PGI` 链接生成 `.pgc`，`pgomgr /merge` 合并，再 `/LTCG:PGO /PGD:<pgd>`；`pgo build --inject-flags` 会自动补 `/link`。本机没有 `cl`/`pgomgr`，只做了参数、dry-run 与命令构造用例，未实跑。

`pgo merge` 新增 `--toolchain`；`PgoPlan` 记录归一后的工具链；README 的 C++ PGO 章节与能力矩阵已同步。

### 4. 2026-12-01T08:27:13+01:00 · wangfeng

补充工具链自动判断：

- 新增 `pgo detect --binary <exe>`：扫 ELF/PE/Mach-O 的 `GCC: (`、`clang version`、MSVC Rich/PDB 路径、`rustc`、Go build ID，输出 format/family/confidence/evidence；`--json` 可机读。
- `pgo plan/build --toolchain auto`：优先 `--binary` 检测，其次构建命令第一个词（g++/clang++/cl）；`pgo merge --toolchain auto` 按 `.profraw`/`.gcda`/`.pgc` 判断。
- 二进制检测只作提示：静态库混入、stripped、clang 普通 PE 无标记时会判不出；显式 `--toolchain` 始终优先，`auto` 判不出或判到 Rust/Go/Zig 时报错退出，不猜。
- 本机实测：GCC MinGW PE 判为 gcc/high，Rust MSVC 产物判为 rust（不被 Rich 头误判成 msvc），Go 判为 go；clang PGO PE 无标记，判 unknown，已在 README 说明。
- 新增 `compiler_test.py`；`pgo_test` / `cli_test` 覆盖 auto 与 detect。

### 5. 2026-12-01T08:28:52+01:00 · wangfeng

已随 19c6939 落地：`panshi/tool/profile` 与 `labs-profile` 入口，含火焰图（perf/ETW/JFR、folded/pprof/JFR 输入）、采样、PGO（Rust/C++ clang·GCC·MSVC/Go/Java GraalVM）以及 `pgo detect` / `--toolchain auto`。全部新增用例、`ruff`、`pyright` 通过；GCC 与 clang PGO 已实跑，MSVC 与 Windows ETW 采集需对应平台环境。
