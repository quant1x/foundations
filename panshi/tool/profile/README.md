# profile：多语言 CPU 火焰图与 PGO

把 C++、Rust、Go、Java、Zig 五门语言的 CPU 采样、栈折叠、火焰图渲染与 PGO 流程收成一个入口。
只依赖标准库；采集后端负责启动/停止系统 profiler，渲染与 PGO 参数生成不绑定具体构建系统。
`perf stat` 的 IPC、cache-miss 等计数器不在本工具范围内，这里只处理采样栈与 PGO profile。

## 能力矩阵

| 能力 | C++ | Rust | Go | Java | Zig |
| --- | --- | --- | --- | --- | --- |
| 火焰图：Linux `perf` 采集 | 可用 | 可用 | 可用 | 可用 | 可用 |
| 火焰图：Windows ETW 采集 | 可用（需管理员） | 可用（需管理员） | 可用（需管理员） | 可用（需管理员） | 可用（需管理员） |
| 火焰图：已有 pprof 输入 | — | — | 可用（跨平台） | — | — |
| 火焰图：JFR 输入 / 采集 | — | — | — | 可用（跨平台） | — |
| 火焰图：folded / perf script / ETW dumper 输入 | 可用 | 可用 | 可用 | 可用 | 可用 |
| PGO：generate / use / merge | 可用（clang/GCC/MSVC） | 可用 | 可用 | 可用（GraalVM，无 merge） | 未落地 |

说明：

- `perf` 与 ETW 的**解析**用固定样本在用例里验证；**现场采集**需要真实平台：
  Linux 装 `perf`，Windows 以管理员（或 Performance Log Users 组）运行 `xperf`。
- Go 的 pprof 是文件格式，任何平台都能读：`go test -cpuprofile` 的产物直接交给 `flame`。
- Java 用 JDK 自带的 JFR：`jfr print --json` 解析；`jcmd`/`jfr` 与目标 JVM 都需要 JDK 17+（8 的 JFR 需商业特性），Java 方法名由 JVM 提供。
- PGO 的 Java 只覆盖 GraalVM Native Image 的 `--pgo-instrument` / `--pgo`；JVM JIT 没有离线 PGO。
- C++ PGO 支持 clang、GCC、MSVC：clang 走 `llvm-profdata`，GCC 走 `gcov-tool`，MSVC 走
  `/GL` + `/LTCG` + `pgomgr`。`clang-cl` 未验证；MSVC 的参数与命令已按官方流程实现，但本机
  没有 `cl`/`pgomgr`，只做了 dry-run 与参数用例，未实跑。
- Zig 0.17.1 的 `build-exe` 没有 PGO 选项，`pgo` 明确报“不支持”，不生成假参数。

## 输入格式

| `--format` | 内容 | 来源 |
| --- | --- | --- |
| `folded` | 每行 `frame;frame;frame count` | `flamegraph.pl` / `inferno` 的中间格式，或本工具 `--folded-out` |
| `perf` | `perf script -i perf.data` 文本 | Linux `perf record` 之后 |
| `pprof` | pprof protobuf，gzip 自动解压 | Go `go test -cpuprofile`、`runtime/pprof` |
| `etw` | `xperf -a dumper` 文本 | Windows `xperf` 的 `SampledProfile` / `Stack` 事件 |
| `jfr` | JDK Flight Recorder 文件（`FLR\0`）或 `jfr print --json` 输出 | Java `jcmd JFR.start` / `-XX:StartFlightRecording` |
| `auto` | 按内容探测 | 默认；未压缩的 pprof 需显式 `--format pprof` |

栈帧统一成**根→叶**；`perf` 与 ETW 的原始栈是叶→根，解析时反转。折叠后按权重降序、
栈字典序升序排列，再渲染；同一输入多次生成的 SVG 与 folded 文本字节一致。

pprof 的权重优先取 `samples/count` 列，没有时退回 `cpu/nanoseconds`；folded 的计数就是权重，
perf / ETW / JFR 按采样次数计。图的标题栏因此写 `total` 而不是 `samples`。

## 应用要求

火焰图与 PGO 的要求不同：**火焰图要符号，PGO 不要符号**。

### 火焰图：要符号与栈回溯，但不要求 debug 版本

采样本身只记录地址；函数名由 profiler 解析。`perf` 读 ELF 符号，ETW 读 PDB，Go 的函数名来自
runtime 的 pclntab。**优化后的 release 加符号就可以**，不必用未优化的 debug 版本；反而应该测
接近生产的构建。

| 语言 | 建议构建方式 | 说明 |
| --- | --- | --- |
| C++ | `-O2 -g -fno-omit-frame-pointer` | `-g` 留 DWARF，帧指针让 `perf -g` 能走栈；用 `--call-graph dwarf` 时可省帧指针 |
| Rust | `[profile.release] debug = 1`，`RUSTFLAGS="-C force-frame-pointers=yes"` | 默认不 strip；Windows 下 PDB 随 exe 生成 |
| Zig | `-fno-strip -fno-omit-frame-pointer` | 不要用 `-fstrip`；ReleaseFast 也可以带符号 |
| Go | `go test -cpuprofile` 或正常 `go build`（不要 `-ldflags "-s -w"`） | pprof 的函数名来自 runtime；用 perf/ETW 采 Go 时同样别 strip |
| Java | JFR（`-XX:StartFlightRecording` 或 `jcmd`），建议加 `-XX:+UnlockDiagnosticVMOptions -XX:+DebugNonSafepoints` | Java 方法名由 JVM 提供；native 帧仍要符号 |

Windows 上把 PDB 所在目录加进 `_NT_SYMBOL_PATH`，否则 ETW 只能得到 `module!0x...`。Linux 上
`perf -g` 走帧指针；二进制省略了帧指针时改用 `perf record --call-graph dwarf`（仍需 `-g`）。

Zig 的 `ReleaseFast` 会精简调试信息：在 `build.zig` 里设 `exe.root_module.strip = false`，或直接
`zig build-exe -fno-strip -fno-omit-frame-pointer`。`ReleaseSafe` 保留完整 DWARF 与安全检查，
适合调试；性能采样用 `ReleaseFast` 加符号。

### PGO：不要符号，要插桩构建、代表性负载与同版本工具链

PGO 不读函数名，也不需要 debug 信息。它要求：

- **generate**：用支持插桩的编译器构建（Rust `-Cprofile-generate`、clang/GCC 的
  `-fprofile-generate`、MSVC 的 `/GL` + `/LTCG:PGI`、Go 的 `go test -cpuprofile`、Java 的
  `native-image --pgo-instrument`），跑一段代表性负载，产生非空 profile；
- **use**：用**同一套工具链**重新构建（Rust 的 `llvm-profdata` 要与 rustc 同源，clang 的
  `llvm-profdata` 要与 clang 同版本；GCC 的输出文件名/路径要与 generate 一致，MSVC 用
  `/LTCG:PGO` + `/PGD` 指回 `.pgd`；Go 用同一 Go 版本；Java 用同一 GraalVM 的 `--pgo=<iprof>`）；
- 优化目标本来就是 release，不需要为了 PGO 改成 debug；
- 不要拿插桩后的二进制去做火焰图：插桩版本更慢、调用路径也不同；火焰图用普通 release + 符号，
  PGO profile 单独从插桩版本采集。

### 工具如何判断“不能测”

- 火焰图：解析完成后统计**无符号叶子帧**的权重占比。`[unknown]`、纯地址、`module!0x...` 都算无符号；
  ≥90% 直接报错退出 1，叶子 ≥20% 或帧 ≥50% 打印警告但继续出图。工具不检查 debug/release，也不预读 DWARF/PDB：
  `cargo bench`、`go test` 这类命令会拉起子进程，预检可执行文件并不可靠，采样回来的帧名才是事实。
- PGO：`use` 阶段要求 profile 文件存在且非空；`merge` 要求至少有一个非空输入；缺工具/工具链不支持
  退出 2。PGO 不做符号检查。Java 的 `merge` 直接报不支持（GraalVM 只接受单个 `.iprof`）。

常见失败提示：

| 场景 | 提示与退出码 |
| --- | --- |
| 找不到 `perf` / `xperf` / `llvm-profdata` | `[error] 找不到外部工具 ...`，退出 2 |
| ETW 非管理员 | `[error] ETW 采集需要管理员权限 ...`，退出 2 |
| `--pid` 缺 `--duration` | `[error] 附加到进程需要 --duration (秒)`，退出 2 |
| ETW/JFR 使用 `--event` | `[error] ... 后端不支持 --event ...`，退出 2 |
| JFR 没有 `--pid` | `[error] JFR 后端只支持 --pid ...`，退出 2 |
| JFR 没有 `jdk.ExecutionSample` | `[error] ... 没有 jdk.ExecutionSample 样本`，退出 1 |
| 采样为空 | `[error] ... 没有可用的采样数据`，退出 1 |
| 叶子帧全无符号 | `[error] ... 的采样叶子帧没有符号 ...`，退出 1 |
| PGO `use` 缺 profile | `[error] ... use 阶段需要已合并的 profile 文件 ...`，退出 1 |
| PGO `merge` 输入为空 | `[error] profile 文件为空: ...`，退出 1 |

## 火焰图

```bash
# 已有输入 → SVG（缺省输出与输入同名）
labs-profile flame --input cpu.pprof
labs-profile flame --input trace.txt --format etw --output trace.svg

# 同时留一份折叠文本，方便二次处理
labs-profile flame --input perf.txt --folded-out perf.folded

# Linux 现场采集：采样频率 999Hz，产物为 perf.data / profile.txt / folded.txt / flame.svg
labs-profile capture --backend perf --output temp/profile -- ./target/release/bench

# 已在运行的服务：附加 30 秒（等价 perf record -F 999 -p 11229 -g -- sleep 30）
labs-profile capture --backend perf --pid 11229 --duration 30 --output temp/profile

# 事件采样：sched:sched_switch 等；权重是事件次数，不计算阻塞时长
labs-profile capture --backend perf --pid 11230 --duration 180 --event sched:sched_switch \
    --output temp/offcpu --title "Off-CPU (sched_switch)"

# Windows：需要管理员；--process 只保留指定进程
labs-profile capture --backend etw --output temp/profile --process bench.exe -- bench.exe

# Windows 附加：ETW 仍采系统级样本，按 --pid 过滤
labs-profile capture --backend etw --pid 11229 --duration 30 --output temp/profile

# Java：读已有 JFR，或附加到运行中的 JVM 采 30 秒（jcmd/jfr 需 JDK 17+）
labs-profile flame --input app.jfr
labs-profile capture --backend jfr --pid 12345 --duration 30 --output temp/profile
```

`capture` 的 `--backend auto` 在 Linux 选 `perf`、Windows 选 ETW，其余平台直接报“没有原生采样后端”；
Java 要显式 `--backend jfr`（auto 不从进程类型推断）。`--pid` 模式需要 `--duration`，与直接运行命令互斥；
ETW/JFR 不支持 `--event`。
ETW 默认保留全系统样本；要只看某个进程，给 `--process`（进程名与 dumper 里的名字一致，通常带 `.exe`）
或 `--pid`。
ETW 的函数名依赖符号：把 PDB 所在目录加进 `_NT_SYMBOL_PATH`，否则栈帧显示为 `module!0x...`。
`perf` 默认用 `-g`（帧指针）；优化后的二进制栈太浅时，改用 `perf record --call-graph dwarf` 再交给
`perf script`，用 `flame --format perf` 渲染。非 root 运行时受 `kernel.perf_event_paranoid` 限制；
采内核栈或 `sched:` 事件通常需要更高权限，权限不足会由 `perf` 报错，工具按退出码 1 结束。

Java 的 `jfr` 后端只录 `jdk.ExecutionSample`（CPU 采样），不覆盖 wall-clock、分配、锁竞争；
需要这些时用 async-profiler 等工具生成 folded 后交给 `flame --format folded`。JFR 文件里的
Java 方法名不依赖外部符号，native 帧仍需二进制/PDB。

SVG 是静态文件：根在底部、叶在顶部，宽度与权重成正比，颜色由帧名哈希固定，悬停提示给出
`self` / `total` / 百分比；没有时间戳或随机数。

## PGO

`pgo` 分三段：`plan` 输出参数，`merge` 合并 profile，`build` 把参数注入构建命令。五门语言的
差异都在参数表里，不复制 cargo / cmake / go 的构建逻辑。

### Rust

```bash
# 1. 插桩构建（RUSTFLAGS 由工具追加到现有值）
labs-profile pgo build --lang rust --stage generate --profile temp/pgo/rust -- cargo build --release

# 2. 运行代表性负载，profraw 落在 temp/pgo/rust/
./target/release/bench

# 3. 合并；工具优先用 rustc sysroot 自带的 llvm-profdata
labs-profile pgo merge --lang rust --input temp/pgo/rust --output temp/pgo/rust.profdata

# 4. 用 profile 重新构建
labs-profile pgo build --lang rust --stage use --profile temp/pgo/rust.profdata -- cargo build --release
```

只想要参数时用 `labs-profile pgo plan --lang rust --stage generate --profile temp/pgo/rust --format flags`。

### 自动判断工具链

`pgo detect` 从已有二进制猜编译器；`--toolchain auto` 用它填 C++ 工具链：

```bash
labs-profile pgo detect --binary ./app
# format: pe
# family: gcc
# confidence: high
# evidence: GCC: (x86_64-posix-seh-rev1, ...) 15.2.0

labs-profile pgo plan --lang cpp --toolchain auto --binary ./app \
    --stage generate --profile temp/pgo/gcc
```

`pgo build --toolchain auto` 没有 `--binary` 时看构建命令第一个词：`g++`/`gcc` → GCC，
`clang++`/`clang` → clang，`cl` → MSVC。`pgo merge --toolchain auto` 看 profile 后缀/目录：
`.profraw` → clang，`.gcda` → GCC，`.pgc` → MSVC。

检测是启发式的：静态库/启动对象可能混入 `GCC:` 字符串，stripped 或没有 PDB 会丢证据，clang 的
普通 PE 也可能完全认不出。**显式 `--toolchain` 优先级最高**；`auto` 判不出或判到 Rust/Go/Zig
时会报错，不会猜一个继续跑。

### C++（clang / GCC / MSVC）

`--toolchain` 选实现：`clang`（默认）、`gcc`、`msvc`；`clang-cl` 未验证。直接调编译器时用
`--inject-flags`，参数会插到命令里；MSVC 的链接参数前会自动补 `/link`。

#### clang

```bash
labs-profile pgo build --lang cpp --toolchain clang --stage generate --profile temp/pgo/cpp --inject-flags -- \
    clang++ -O2 bench.cpp -o bench
./bench
labs-profile pgo merge --lang cpp --toolchain clang --input temp/pgo/cpp --output temp/pgo/cpp.profdata
labs-profile pgo build --lang cpp --toolchain clang --stage use --profile temp/pgo/cpp.profdata --inject-flags -- \
    clang++ -O2 bench.cpp -o bench
```

#### GCC

```bash
labs-profile pgo build --lang cpp --toolchain gcc --stage generate --profile temp/pgo/gcc --inject-flags -- \
    g++ -O2 bench.cpp -o bench
./bench

# 单次运行直接把 use 指向 generate 目录；多个 .gcda 目录才需要 merge（gcov-tool 一次两个目录）
labs-profile pgo merge --lang cpp --toolchain gcc --input temp/pgo/gcc-a temp/pgo/gcc-b \
    --output temp/pgo/gcc-merged
labs-profile pgo build --lang cpp --toolchain gcc --stage use --profile temp/pgo/gcc --inject-flags -- \
    g++ -O2 bench.cpp -o bench
```

GCC 的 `.gcda` 按目标文件名/路径命名：generate 与 use 的 `-o` 必须一致，否则会出现
`-Wmissing-profile` 并退回未优化路径。

#### MSVC

在 Developer Command Prompt 中运行（`cl` / `link` / `pgomgr` 在 PATH）：

```bash
labs-profile pgo build --lang cpp --toolchain msvc --stage generate --profile app.pgd --inject-flags -- \
    cl /O2 bench.cpp /Fe:bench.exe
bench.exe

# 运行后得到 .pgc；把它们合并回插桩链接生成的 app.pgd
labs-profile pgo merge --lang cpp --toolchain msvc --input . --output app.pgd
labs-profile pgo build --lang cpp --toolchain msvc --stage use --profile app.pgd --inject-flags -- \
    cl /O2 bench.cpp /Fe:bench.exe
```

`pgo build` 会自动形成 `cl /GL ... /link /LTCG:PGI /PGD:app.pgd`（use 阶段换成 `/LTCG:PGO`）。
CMake/MSBuild 需重新 configure，把 `/GL` 放进 `CMAKE_CXX_FLAGS`，把 `/LTCG:* /PGD:...` 放进
`CMAKE_EXE_LINKER_FLAGS`。本机没有 `cl`/`pgomgr`，MSVC 只做了参数、dry-run 与命令构造用例，
未实跑；GCC 与 clang 已实跑。

### Go

Go 的 profile 由代表性负载产生，不走插桩构建：

```bash
labs-profile pgo plan --lang go --stage generate --profile default.pgo
# 输出：go test -run=NONE -bench=. -cpuprofile=<绝对路径> ./...
go test -run=NONE -bench=. -cpuprofile=default.pgo ./...

# 用 profile 构建（GOFLAGS 由工具注入）
labs-profile pgo build --lang go --stage use --profile default.pgo -- go build -o app ./cmd/app
```

多个 pprof 合并：

```bash
labs-profile pgo merge --lang go --input temp/profiles --output temp/merged.pprof
```

### Java（GraalVM Native Image）

JVM 的 JIT 没有离线 PGO；这里只支持 GraalVM Native Image 的 `--pgo-instrument` / `--pgo`：

```bash
# 插桩构建；pgo build 会把 --pgo-instrument 插到 native-image 后面
labs-profile pgo build --lang java --stage generate --profile default.iprof -- \
    native-image -o app-instrumented Main

# 运行代表性负载，当前目录生成 default.iprof
./app-instrumented

# 用 profile 重新构建
labs-profile pgo build --lang java --stage use --profile default.iprof -- \
    native-image -o app Main
```

`native-image` 必须在 PATH 上；缺工具退出 2。`--pgo` 只接受单个 `.iprof`，所以
`pgo merge --lang java` 明确报不支持。JDK 的 AOT cache（`-XX:AOTMode`/`-XX:AOTCache`）不在
本工具的 PGO 范围内。`pgo build` 把参数插在命令第一个词之后，命令要以 `native-image` 开头；
用 `gu` 等包装时先用 `pgo plan --format flags` 取参数再手工拼。

### Zig

```bash
labs-profile pgo plan --lang zig --stage generate --profile temp/pgo
# [error] 不支持 Zig PGO: ...
# 退出码 2
```

## 退出码

| 退出码 | 含义 |
| --- | --- |
| `0` | 成功 |
| `1` | 输入解析失败、符号不足、渲染失败、构建/被测命令失败、profile 为空 |
| `2` | 平台不支持、缺外部工具、权限不足、参数组合非法 |

`-V` / `--version` 输出 `labs-profile <版本>` 后退出 0。

## 目录

```text
panshi/tool/profile/
├── cli.py          # argparse 子命令与退出码
├── errors.py       # ProfileError / UnsupportedError / MissingToolError
├── process.py      # 唯一 subprocess 出口
├── folded.py       # Stack 模型、folded 解析/聚合
├── perf.py         # perf script 解析、Linux 采集
├── pprof.py        # protobuf wire 解码
├── compiler.py     # 从 ELF/PE/Mach-O 猜编译器家族
├── etw.py          # xperf dumper 解析、Windows 采集
├── java.py         # JFR 采集与 jfr print --json 解析
├── sources.py      # 格式探测与统一读取
├── quality.py      # 符号覆盖检查与拒绝阈值
├── svg.py          # 折叠树与确定性 SVG
├── pgo.py          # PgoPlan、合并、构建注入
└── *_test.py       # 各模块用例
```

## 测试

```bash
python -m panshi.tool.profile.folded_test
python -m panshi.tool.profile.svg_test
python -m panshi.tool.profile.perf_test
python -m panshi.tool.profile.pprof_test
python -m panshi.tool.profile.compiler_test
python -m panshi.tool.profile.etw_test
python -m panshi.tool.profile.java_test
python -m panshi.tool.profile.sources_test
python -m panshi.tool.profile.quality_test
python -m panshi.tool.profile.capture_test
python -m panshi.tool.profile.pgo_test
python -m panshi.tool.profile.cli_test
```

用例不联网、不跑真编译器、不启动 perf/ETW；外部命令全部 mock。`perf` 与 ETW 的现场采集要在
对应平台手工验证。

## TODO

| 待办 | 缺什么 | 卡在哪 | 优先级 |
| --- | --- | --- | --- |
| Windows 免提权原生采样 | 无管理员时的采样器 | ETW 需要提权；自写 dbghelp 采样器复杂且难测 | 低 |
| MSVC PGO 实跑 | `cl` / `pgomgr` 环境 | 本机没有 MSVC；参数、dry-run、命令构造已覆盖 | 中 |
| Zig PGO | `-fprofile-generate` / `-fprofile-use` | Zig 0.17.1 未提供相关选项 | 低 |
| macOS Instruments | `xctrace` 后端 | 未实现 | 低 |
| off-CPU 归因 | 阻塞时长与唤醒链 | `--event` 只采事件栈，不按等待时长加权 | 中 |
| Java wall / 分配 / 锁 | async-profiler 等事件与格式 | JFR 只覆盖 `jdk.ExecutionSample` | 中 |
| JDK AOT cache | `-XX:AOTMode` / `-XX:AOTCache` | 属于启动优化，不是 GraalVM PGO | 低 |
| 内存 / IO 专项 | 堆/IO 事件字段 | 当前只做栈与计数 | 低 |
| 交互式 HTML | 搜索、缩放、点击钻取 | 当前只输出静态 SVG | 低 |

## License

MIT，见仓库根 [LICENSE](../../../LICENSE)。
