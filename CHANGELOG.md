# Changelog
All notable changes to this project will be documented in this file.

## [Unreleased]

## [0.5.9] - 2026-12-20
### Changed
- feat[python]:新增 labs-archify 架构图渲染工具
  - 工单：#215
  - 新增 panshi/tool/archify（cli / locate / render 与用例），封装本机 archify 的 render architecture，把 architecture JSON 渲染成 HTML
  - 定位顺序为 --archify → PATH 上的 archify → 技能安装目录；只支持 architecture 类型，失败按 1 / 2 退出
  - 同步 panshi/tool/README.md、pyproject.toml 的 labs-archify 入口与本目录 README（含离线部署说明）
  - 验证：python -m panshi.tool.archify 三组用例共 26 项通过，新增三模块行 / 分支覆盖率 100%；本机 archify 端到端生成 HTML 通过；UTF-8 无 BOM / LF 检查与 py_compile 通过；当前环境未装 ruff / pyright
- feat[python]:为 archify 工具增加上游裁剪构建
  - 工单：#216
  - 新增 panshi/tool/archify/trim.py 与 launcher.mjs：按锁定上游 commit / 归档 sha256 与保留清单裁出独立架构图 CLI，不存上游源码、不改上游文件
  - 支持 --source 本地源码目录或 tar.gz 归档离线构建、幂等替换与 --force 覆盖保护，保留上游许可证与声明文件
  - 同步 labs-archify-trim 入口、launcher.mjs package-data、README 与工单台账
  - 验证：trim_test 31 项通过，trim.py 行 / 分支覆盖率 100%；产物 131 文件约 5.1 MB，归档源与本地源码目录产物逐文件一致；产物渲染 HTML 与本机 archify 渲染逐字节一致，现有 labs-archify --archify 可直调；非法 JSON 退出 1、不支持类型 / 子命令退出 2；编码、py_compile、node --check 与 IDE lint 通过；当前环境未装 ruff / pyright
- release version 0.5.9

## [0.5.8] - 2026-12-17
### Changed
- docs[multi]:工单台账与代码同批提交
  - CONTRIBUTING §8.1：五步流程第 4 步补「与代码同一个提交」，新增「台账与代码同批提交」约定，禁止事后单独补评论 / 台账的提交
  - docs/issues/README.md：五步流程第 4 步同步「与代码同一个提交」
  - 本次仅规范文档修订，未建单
- docs[multi]:#214 补录工单台账
  - 工单：#214
  - 台账：新增 docs/issues/214-工单台账与代码同批提交.md，记录 394f291 的落地评论与关闭状态；docs/issues/README.md 索引补 #214 行
  - 说明：补录历史工单（394f291 已落地，平台侧建成即关闭）
- release version 0.5.8

## [0.5.7] - 2026-12-11
### Changed
- docs[rust]:#213 台账记录 serde yank 的结论
  - 工单：#213
  - 结论：Cargo.lock 按库的惯例不入库（CONTRIBUTING §5.6），本单无仓库改动；本机锁文件已把 serde / serde_core / serde_derive 升到 1.0.230
  - 验证：cargo tree -i serde 与 cargo check --workspace 均无 yanked 告警
  - 台账：docs/issues/213-*.md 与索引
- release version 0.5.7

## [0.5.6] - 2026-12-11
### Changed
- feat[python]:run_module 显式优先运行仓库内代码
  - 工单：#212
  - 子进程 PYTHONPATH 由 run_module 重建：目标文件所在仓库的模块基准目录置于最前，已在列表中则不重复插入
  - 普通 pip install（非 -e .）下仓内文件仍跑仓库代码，仓外（含 site-packages 副本）回落到已安装包；不依赖 cwd 进 sys.path 的隐含机制，-P / PYTHONSAFEPATH 下同样成立
  - docstring 新增「源码优先级」一节，删掉开发期必须 pip install -e . 的过时口径；panshi/tool/README.md 同步边界说明
  - 新增 panshi/tool/run_module_test.py：路径换算、PYTHONPATH 首位与去重、PYTHONSAFEPATH 下的仓库代码优先端到端用例
  - 验证：python -m panshi.tool.run_module_test 5 项通过；python -m panshi.tool.version_test 通过；ruff check 与 pyright 无告警
  - 台账：docs/issues/212-*.md 与索引
- docs[python]:#212 台账补提交号
  - 工单：#212
  - 台账：docs/issues/212-*.md 补 8d9c089 的落地评论与关闭时间，正文需求 1~4 保持与实际一致
  - 索引：docs/issues/README.md 的状态与标签同步为 closed / kind/特性 / status/已完成
- release version 0.5.6

## [0.5.5] - 2026-12-11
### Changed
- feat[python]:从原项目收敛 md2pdf 为 labs-md2pdf 工具
  - 工单：#211
  - 新增 panshi/tool/md2pdf/（cli / render / pdf）与 labs-md2pdf 入口，markdown + playwright 收进可选组 panshi[pdf]
  - 去掉原项目残留：PROJECT-PLAN.md 默认源、scripts/ 用法、ROOT/temp 中间 HTML、只对那份计划文档成立的表头权重表
  - 中间 HTML 改落源文件同目录、打印后删除：Chromium 只允许 file:// 文档加载 file:// 子资源，同目录才能取到相对路径图片
  - 列宽按「表头长度 + 内容采样」自动分配，保留 --col-weights 覆盖个别列
  - 版权头与包文档按本仓口径重写
  - 验证：python -m panshi.tool.md2pdf.md2pdf_test 28 条通过；ruff check 与 pyright 无告警；端到端生成 PDF 后中间 HTML 不残留
  - 文档：panshi/tool/README.md 登记，台账 docs/issues/211-*.md 与索引
- docs[python]:#211 台账补提交号
  - 工单：#211
  - 台账：docs/issues/211-*.md 补评论与关闭时间，评论说明 80f1d38 已落地、未 push
  - 索引：docs/issues/README.md 的状态与标签同步为 closed / kind/特性 / status/已完成
- release version 0.5.5

## [0.5.4] - 2026-12-11
### Changed
- docs[bench]:#206 amd64 补 C++ csv-parser 对照与复测
  - 工单：#206
  - `amd64.md`：C++ `loads` 补 csv-parser 2.3.0 对照行，三行按复测结果更新（HEAD `5559065`），
    说明段写清各行测量时机与跨语言不可直接横比
  - `mpr/csv/csv.md` §4.5 同步 C++ 行与结论
  - 复测数据：`loads` 38.9 / csv2 57.8（1.5×）/ csv-parser 37.1（0.95×）；`dumps` 468.0 / 237.5；
    `loads_into` 1029 ns/row
- docs[bench]:#206 台账补落地说明与关闭状态
  - 工单：#206
  - `docs/issues/206-amd64-补-c-csv-parser-对照与复测.md` 入库
  - `docs/issues/README.md` 索引补 #206 一行
- feat[bench]:#207 csv C++ 对照补 fast-cpp-csv-parser
  - 工单：#207
  - vendor Ben Strasser 的 `csv.h`（commit 574a9fe，BSD-3-Clause）到
    `labs/bench/csv/third_party/fast-cpp-csv-parser/`，附 LICENSE 与来源说明
  - 新增 `corpus_singleline.csv`（5000 行 × 6 字段，242 984 字节）：该库按行切分，不支持引号内换行，
    只能在无跨行记录的语料上对照；场景名 `loads_singleline`
  - `mpr_csv_bench` 在单行语料上跑四份实现（本仓 / csv2 / csv-parser / fcpp）
  - 结果（amd64）：本仓 39.3、csv2 69.1（1.76×）、csv-parser 52.3（1.33×）、fcpp 146.0 MiB/s（3.71×）；
    fcpp 原地按 NUL 切分、列变量复用，是四份里最快的
  - 文档：`README.md` 记两份语料与限制，`amd64.md` 加单行语料表，`csv.md` §4.5 提一句
  - 验证：`cmake --build ... --target mpr_csv_bench`、`ctest -R mpr_csv`、`clang-format` 通过
- docs[bench]:#207 台账补落地说明与关闭状态
  - 工单：#207
  - `docs/issues/207-补-ben-strasser-fast-cpp-csv-parser-对照.md` 入库（含两条评论）
  - `docs/issues/README.md` 索引补 #207
- perf[cpp]:#208 csv 转义字段不再按剩余输入预留缓冲
  - 工单：#208
  - `parse_field` 里含 `""` 的字段不再按 `length - start` 预留，改为从空串按需增长
  - 主语料 `loads` 39.2 → 202.5 MiB/s、`loads_into` 61.9 → 516.8 MiB/s（同机六轮中位数）
  - 单行语料四份同轮重测：本仓 201.4、csv2 67.7、csv-parser 44.4、fcpp 140.4 MiB/s；fcpp 读侧零拷贝，bench 为落表再 `assign` 一次
  - 文档：`mpr/csv/csv.md` §4.5、`labs/bench/csv/{README,amd64,arm64}.md`
  - 台账：`docs/issues/208-*.md`
  - 验证：`ctest -R mpr_csv`；OpenCppCoverage `csv.cpp` 280/280、`csv.h` 22/22；`clang-format --dry-run -Werror`
- docs[rust]:#209 建单：csv 转义字段按剩余输入预留缓冲
  - 工单：#209
  - 台账：`docs/issues/209-*.md`，索引补一行
  - 背景：#208 在 C++ 侧修掉的容量预留，Rust `parse_field` 的 `String::with_capacity(length - start)` 是同一形态
  - 待办：改从空串按需增长，同机 A/B 复测 `loads` / `dumps` / `loads_into` 并更新分册
- docs[cpp]:#208 台账补提交号
  - 工单：#208
  - 台账：`docs/issues/208-*.md` 的评论补 7306d31，说明未 push
- docs[rust]:#209 台账补空评论节
  - 工单：#209
  - 台账：`docs/issues/209-*.md` 补 `## 评论（0）`，与本目录其它工单的结构一致
- perf[rust]:#209 csv 转义字段不再按剩余输入预留缓冲
  - 工单：#209
  - `parse_field` 的转义缓冲不再 `String::with_capacity(length - start)`，改从空串按需增长
  - 成对交错六轮：`loads` 5.58 → 2.36 ms（2.4×）、`loads_into` 1.02 → 0.92 ms（1.1×）
  - 与 `csv` 1.4 的差距 5.9× → 1.9×（本机本轮对照 187.6 MiB/s）
  - 文档：`mpr/csv/csv.md` §4.1 / §4.2 / §4.5、`labs/bench/csv/{amd64,arm64}.md`
  - 台账：`docs/issues/209-*.md`
  - 验证：`cargo test -p quant1x-mpr --lib csv`（30 条）、`cargo fmt --check`、`cargo clippy -D warnings`、`cargo llvm-cov`
- docs[rust]:#209 台账补提交号
  - 工单：#209
  - 台账：`docs/issues/209-*.md` 的评论补 60767cd，说明未 push
- docs[bench]:#210 csv 基准说明补 Zig 的 arena 分配与计时窗口
  - 工单：#210
  - `README.md`「读数的含义」补一段：`csv_bench.zig` 每轮用 arena 分配每行一组切片，`round.deinit()` 跑在计时窗口之后，所以 Zig 的 `loads` 与 `loads_into` 几乎相等
  - 注明 Zig 的入口本就显式收 `Allocator`，跨语言对表时要把这一段扣掉；数字与 harness 未动
  - 台账：`docs/issues/210-*.md` 与索引
- release version 0.5.4

## [0.5.3] - 2026-12-08
### Changed
- feat[python]:mpr 新增 CSV 行级读写
  - 工单：#193
  - 新增 mpr/csv：loads / load / dumps / dump 与 CsvError，只依赖标准库
  - 覆盖 RFC 4180 核心、可替换方言、引号内换行、BOM、空行与失败行号
  - 用例 35 条，行 / 分支覆盖 100%；ruff / pyright 零报错
  - 同步 mpr/README.md、根 README.md 与 docs/issues 台账
- docs[python]:#193 台账补落地说明与关闭状态
  - 工单：#193
  - 台账状态改为 closed，标签补 status/已完成，关闭时间按平台回填
  - 追加落地评论与提交号 fc98dc8
  - docs/issues 索引同步
- feat[python]:mpr.csv 新增零拷贝行构造
  - 工单：#194
  - 新增 loads_into / load_into：字节输入，字段以 memoryview 交给行工厂或类
  - 无转义字段零拷贝；含 "" 的字段只在字段内复制一次；支持 header 跳过表头
  - 现有 loads / load / dumps / dump 的签名与行为不变
  - 用例 56 条，行 / 分支覆盖 100%；ruff / pyright 零报错
  - 同步 csv.md、mpr/csv/README.md、mpr/README.md 与根 README
- docs[python]:#194 台账补落地说明与关闭状态
  - 工单：#194
  - 台账状态改为 closed，标签补 status/已完成，关闭时间按平台回填
  - 追加落地评论与提交号 960bd10
  - docs/issues 索引同步
- feat[cpp]:mpr.csv 增加 C++ 对等实现
  - 工单：#195
  - 新增 mpr/csv/csv.h / csv.cpp：loads / load / dumps / dump、loads_into / load_into 与 Error
  - 零拷贝字段以 std::string_view 交给 std::span 工厂，Table<T> 保活转义副本与文件字节
  - 写出用 Cell 承接空值 / 布尔 / 整数 / 浮点 / 字符串；Rows 与 CellRows 都可直接写
  - C++ 用例 75 条断言，OpenCppCoverage 行覆盖 100%（csv.cpp 213 / 213、csv.h 21 / 21）
  - 同步 CMakeLists、csv.md、mpr/csv/README.md、mpr/README.md 与根 README
- docs[cpp]:#195 台账补落地说明与关闭状态
  - 工单：#195
  - 台账状态改为 closed，标签补 status/已完成，关闭时间按平台回填
  - 追加落地评论与提交号 c194453
  - docs/issues 索引同步
- feat[rust]:mpr.csv 增加 Rust 对等实现
  - 工单：#196
  - 新增 mpr/csv/csv.rs：loads / load / dumps / dump、loads_into / load_into、Cell、CsvError、FileError
  - 零拷贝字段以 Cow<'a, str> 交给工厂；load_into 用调用方 &mut String 缓冲区避免自引用
  - Cargo 用例 29 条；cargo llvm-cov 函数 100%、行 99.59%、区域 99.46%
  - 同步 mpr/mod.rs、csv.md、mpr/csv/README.md、mpr/README.md 与根 README
- docs[rust]:#196 台账补落地说明与关闭状态
  - 工单：#196
  - 台账状态改为 closed，标签补 status/已完成，关闭时间按平台回填
  - 追加落地评论与提交号 81359a9
  - docs/issues 索引同步
- feat[go,zig]:mpr.csv 增加 Go / Zig 对等实现
  - 工单：#197
  - 新增 mpr/csv/csv.go：Loads / Load / Dumps / Dump、LoadsInto / LoadInto、Cell、Error
  - 新增 mpr/csv/csv.zig：loads / load / dumps / dump、loadsInto / loadInto、Cell、Diagnostic
  - Go 零拷贝字段为 string 子串；Zig 为 []const u8 切片，转义字段由 allocator 分配一次
  - Go 28 条用例、语句覆盖 100%；Zig 12 组用例，zig build test 通过
  - 同步 build.zig、csv.md、mpr/csv/README.md、mpr/README.md 与根 README
- docs[go,zig]:#197 台账补落地说明与关闭状态
  - 工单：#197
  - 台账状态改为 closed，标签补 status/已完成，关闭时间按平台回填
  - 追加落地评论与提交号 8bdf562
  - docs/issues 索引同步
- test[zig]:mpr.csv 覆盖补齐到 100%
  - 工单：#197
  - Zig 用例补引号内 CRLF / CR、dump 失败与读方言非 ASCII 分支
  - csv.zig 行覆盖 195 / 195（kcov，WSL Linux 目标）
  - csv.md 补 Zig 覆盖率命令与 WSL 路径说明
- docs[rust]:#196 覆盖率口径收口
  工单：#196
  - csv.md §4.2 写明 Rust 行 729 / 732 中 3 条为 assert! 宏展开的计数条目，源码行已全覆盖
  - 196 台账补覆盖率收口评论
- feat[multi]:新增 csv 五语言基准
  - 工单：#198
  - `labs/bench/csv/`：五份 harness（Python / Rust / C++ / Go / Zig）共读 `corpus.csv`
    （5000 行 × 6 字段，244 650 字节，含引号内换行与空字段），测 `loads` / `dumps` / `loads_into`
  - 各用原生工具链：`cargo bench -p labs --bench csv_bench`、CMake 目标 `mpr_csv_bench`、
    `go test -run=NONE -bench=. ./labs/bench/csv/`、`zig build csv-bench -Doptimize=ReleaseFast`
  - 登记：根 `CMakeLists.txt`、`labs/Cargo.toml`（`[[bench]]` 与 `quant1x-mpr` dev-dependency）、
    `build.zig` 的 `csv-bench` 步骤与 `mpr_csv` 模块、`labs/bench/README.md` 与 `labs/README.md` 索引
  - `mpr/csv/csv.md` §4.5 补 `loads` 基线与口径说明
  - 验证：五侧命令均跑通并出同口径结果；`cargo fmt`/`clippy --benches`、`clang-format`、
    `gofmt`/`go vet`、`ruff`/`pyright`、`zig fmt`、`zig build test` 通过
- docs[bench]:#198 台账补落地说明与关闭状态
  - 工单：#198
  - `docs/issues/198-mpr-csv-五语言基准.md` 状态、标签、关闭时间与评论补齐
  - `docs/issues/README.md` 索引同步为 closed
- feat[bench]:#198 csv 基准补各语言生态对照
  - 工单：#198（重新打开，补齐对照）
  - Python：标准库 `csv` 与 pandas 3.1.1（`read_csv` / `to_csv`）
  - Rust：`csv` 1.4（`labs` 的 `[dev-dependencies]`，不进生产依赖）
  - C++：csv2 0.2（conan 依赖，只被 `mpr_csv_bench` 链接）
  - Go：`encoding/csv`（`ReadAll` / `WriteAll`）
  - Zig：生态包停在 0.11 / 0.12，与 0.17 的 `std.Io` 不兼容，对照改用 `std.mem` 切分基线并在文档标明
  - 输出统一加 `lib=` 字段；`labs/bench/csv/README.md` 与 `mpr/csv/csv.md` §4.5 换成本仓 / 对照 / 倍率表
  - 验证：五侧命令跑通（Python 含 pandas、Rust 含 `csv` crate、C++ 含 csv2）；`cargo fmt`、
    `clippy --benches`、`clang-format`、`gofmt` / `go vet`、`ruff`、`zig fmt`、`zig build test`、
    `cargo test -p quant1x-mpr --lib csv` 通过
- docs[bench]:#198 台账补生态对照与重新打开
  - 工单：#198
  - `docs/issues/198-mpr-csv-五语言基准.md` 状态回到 open，补对照结果评论（评论数 2）
  - `docs/issues/README.md` 索引同步为 open
- perf[multi]:#199 csv Rust / C++ 解析与格式化提速
  - 工单：#199
  - Rust：`loads` 直接解析进预分配的 `Row`，去掉每行 `Vec<Cow>` 增长与二次 `collect`；
    `dumps` 直接往输出缓冲写字面量与整数，不再为每个单元格建临时 `String`
  - C++：`loads` 改走新的 `detail::parse_rows`，直接进 `Rows`，不再经 `std::function` 回调与每行
    一个 `vector<string_view>`；`dumps(const Rows&)` 直接写文本，`append_cell` 用 `std::to_chars`
    写整数、文本走 `string_view`，不再每格构造 `std::string`
  - 补用例：`dumps(Rows)` 的空记录与非法行尾、`loads_into` 的前导空行与无末尾换行
  - 验证：`cargo test -p quant1x-mpr --lib csv`（30）、`cargo llvm-cov`（函数 100%，行 761 中 3 行为
    宏展开计数）、`ctest -R mpr_csv`、OpenCppCoverage 269 / 269、`clang-format`、`clippy -D warnings` 通过
- docs[multi]:#199 基准补优化后结果与差距说明
  - 工单：#199
  - `labs/bench/csv/README.md` 结果表换成优化后的实测值，结论补 Rust `loads` 的分配瓶颈分析
  - `mpr/csv/csv.md` §4.5 同步数字与说明，基线指向 `04ad2d9`
- docs[multi]:#199 台账补落地说明与关闭状态
  - 工单：#199
  - `docs/issues/199-mpr-csv-rust-c-吞吐优化.md` 状态、标签、关闭时间与评论补齐
  - `docs/issues/README.md` 索引同步为 closed
- docs[bench]:#198 台账补优化后基准数字
  - 工单：#198
  - 198 台账补 #199 优化后的基准数字评论（评论数 3）
- docs[bench]:#198 台账修正评论时间
  - 工单：#198
- perf[multi]:#200 csv Python / Go / Zig / C++ 解析、格式化与零拷贝提速
  - 工单：#200
  - 变更概述：Python `loads` 改 C 级正则、`dumps` 单次判定；Go `Dumps` 单次字节扫描并按行预留输出；Zig `dumps` 单次 `indexOfAny`、预分配容量与栈缓冲整数，`loadsInto` 预分配；C++ `dumps` 单遍扫描、`parse_into` 复用字段缓冲、`build_rows` 预留行容量
  - 语言与文件：python（`mpr/csv/csv.py`、`csv_test.py`）、go（`mpr/csv/csv.go`）、cpp（`mpr/csv/csv.cpp`、`csv.h`）、zig（`mpr/csv/csv.zig`）；文档与台账：`labs/bench/csv/{README,amd64,arm64}.md`、`labs/bench/README.md`、`mpr/csv/{README.md,csv.md}`、`docs/issues/200-*.md`、`docs/issues/README.md`
  - 语义一致性：API、方言校验、错误行号与失败口径不变；四侧与 Python 使用同一批用例；Rust 未改（`mpr` 在 arm64 无法构建，arm64 分册无 Rust 行）
  - 验证：`python -m mpr.csv.csv_test`（58 条，行 / 分支 100%）、`go test ./mpr/csv/`（语句 100%）、`zig test mpr/csv/csv_test.zig`（12 组）、C++ `csv_test`（llvm-cov 行 100%）；`ruff` / `pyright` / `gofmt` / `go vet` / `clang-format` / `zig fmt` 通过；同机基准见 `labs/bench/csv/arm64.md`
- perf[multi]:#200 csv Go loads 与 Zig dumps 提速
  - 工单：#200
  - 变更概述：Go `LoadsInto` 每行按 8 个字段预分配切片，砍掉 `append` 的 1→2→4→8 扩容，分配 21 691 → 6 683 次；Zig `dumps` 的引号判定改成 8 字节一组 SWAR（尾部查表），输出按 64 B/行预留
  - 语言与文件：go（`mpr/csv/csv.go`）、zig（`mpr/csv/csv.zig`、`csv_test.zig`）；文档与台账：`labs/bench/csv/arm64.md`、`mpr/csv/csv.md`、`docs/issues/200-*.md`
  - 语义一致性：API、方言校验、错误行号与 `""` 转义不变；Go 行切片容量由精确值变为 8，元素与长度不变；Zig 补多字节字段的 `dumps` 用例，Python / C++ 未动
  - 验证：`go test -cover ./mpr/csv/`（语句 100%）、`go vet` / `gofmt`；`zig test mpr/csv/csv_test.zig`（12 组）、`zig fmt`；同机基准 Go `loads` 433.6 → 621.8 MiB/s（对 `encoding/csv` 0.70×）、Zig `dumps` 1215 → 1584 MiB/s（对 `std.mem` 下限 0.93×），见 `labs/bench/csv/arm64.md`
- fix[rust]:mpr/simd 支持非 x86_64 构建
  - 工单：#201
  - 变更概述：38 处 `if N == 4 / 8 && use_avx2()` 与 `use_avx2()` 加 `#[cfg(target_arch = "x86_64")]`；非 x86_64 上 AVX2 分支不参与编译，直接走 `simd_generic.rs`
  - 语言与文件：rust（`mpr/simd/simd.rs`、`mpr/simd/simd.md`）；台账：`docs/issues/201-*.md`、`docs/issues/README.md`
  - 语义一致性：x86_64 的运行期探测、数值与对拍用例不变；arm64 使用通用实现，暂无手写 NEON 核
  - 验证：arm64 `cargo build/test -p quant1x-mpr --lib`（265 条）、`cargo clippy -p quant1x-mpr --lib -- -D warnings`、`cargo fmt --check` 通过；`cargo bench -p labs --bench csv_bench` 可跑通
- perf[multi]:#200 csv 增加 csv-parser 对照与 C++ / Rust SWAR
  - 工单：#200
  - 变更概述：C++ 基准增加 csv-parser 2.3.0 的 `loads` 对照（Conan / CMake 接入）；C++ `loads` 的未加引号字段、Rust `loads` / `dumps` 换成 8 字节一组 SWAR，命中后逐字节定位
  - 语言与文件：cpp（`mpr/csv/csv.cpp`、`labs/bench/csv/csv_bench.cpp`、`CMakeLists.txt`、`conanfile.py`）；rust（`mpr/csv/csv.rs`）；文档：`labs/bench/{README.md,csv/*.md}`、`mpr/csv/csv.md`、`docs/issues/200-*.md`
  - 依赖与声明：`conanfile.py` 增加 `vincentlaucsb-csv-parser/2.3.0`；`THIRD-PARTY-NOTICES.md` 的 C++ 组件表补上 `csv2 0.2` 与该库，许可证全文归档到 `third_party/licenses/cpp/`
  - 语义一致性：方言校验、错误行号与 `""` 转义不变；Rust 写方言含非 ASCII 字符时仍走 `chars`，C++ / Rust 的读方言仍是单字节 ASCII；arm64 的 simd 回退见 #201
  - 验证：C++ `csv_test` 全过、llvm-cov `csv.cpp` 396 / 396 行；Rust 265 条用例、clippy、fmt；arm64 基准：C++ `loads` 480.2（A/B 1.74×）、Rust `dumps` 1528.3（A/B 1.24×，对 `csv` 1.4 为 0.84×）
- feat[multi]:#202 simd 补 C++ / Rust / Go 基准与 arm64 数据
  - 工单：#202
  - 变更概述：新增 C++ / Rust / Go 的 simd 基准，op 集合 add / mul / fma / min / rsqrt / reduce / exp，数据 1M 个 f32；C++ / Rust 逐批 `reduce_add`，Go 走切片 API；Zig 基准文档按 amd64 / arm64 分册并补 arm64 数据
  - 语言与文件：cpp（`labs/bench/simd/simd_bench.cpp`、`CMakeLists.txt`）、rust（`labs/bench/simd/simd_bench.rs`、`labs/Cargo.toml`）、go（`labs/bench/simd/simd_bench_test.go`）；文档：`labs/bench/{README.md,simd/*.md}`、`mpr/simd/simd.md`、`docs/issues/202-*.md`、`docs/issues/README.md`
  - 语义一致性：只增加基准与文档，不改 `mpr/simd` 的实现、API、参考值与用例；各语言入口形状不同，不跨语言对绝对值
  - 验证：CMake `mpr_simd_bench`、`cargo bench -p labs --bench simd_bench`、`go test -run=NONE -bench=. ./labs/bench/simd/` 均跑通；`clang-format`、`cargo fmt --check`、`cargo clippy`、`gofmt`、`go vet` 干净；arm64 结果见 `labs/bench/simd/arm64.md`
- docs[multi]:#202 simd 基准补四语言横向对比
  - 工单：#202
  - 变更概述：`arm64.md` 把 Zig 与 C++ / Rust / Go 的结果放进同一张 ns/元素 表，注记 lane、入口形状与「非同一次进程」的口径；README 的语言表指向该表
  - 文件范围：`labs/bench/simd/{README.md,amd64.md,arm64.md}`
  - 语义一致性：只改文档，不动 harness、数值与实现；amd64 仍只有 Zig 数据，并指向 arm64 的横向表
  - 验证：链接与 UTF-8 / LF 检查通过；数字来自已提交的 `simd_bench{.cpp,.rs,_test.go}` 与 Zig harness
- fix[multi]:#203 WAL 补 arm64 构建与用例并补四语言基准
  - 工单：#203
  - 变更概述：`fsyncDir` 从 `std.posix.fsync` 改走 `std.c.fsync`（Zig 0.17 的 Darwin 未导出前者）；`store.h` 在 `PageTx` 前补 `class PageStore;`；`labs/bench/wal/README.md` 增加 arm64 的提交 / checkpoint 数据，`panshi/wal/wal.md` 记录平台差异与 arm64 用例状态
  - 语言与文件：zig（`panshi/wal/wal.zig`）、cpp（`panshi/wal/store.h`）；文档与台账：`labs/bench/wal/README.md`、`panshi/wal/wal.md`、`docs/issues/203-*.md`、`docs/issues/README.md`
  - 语义一致性：WAL 格式、语义、API 与恢复逻辑不变；`fsync` 仍刷目录项，仅换 libc 入口；C++ 只补前向声明
  - 验证：arm64 `zig build test`（WAL 28 项）、`cargo test -p panshi wal`（70）、`go test ./panshi/wal/` 通过；四语言 `wal-bench` 跑通；C++ 用例仍受 rapidjson 1.1.0 在 clang 21 下的编译问题阻挡（测试依赖，第三方），已在文档记录
- docs[multi]:#203 WAL 基准文档按 amd64 / arm64 分册
  - 工单：#203
  - 变更概述：`labs/bench/wal/README.md` 改为索引与共同口径，Windows 表移入 `amd64.md`、Apple M5 Pro 表独立为 `arm64.md`；`panshi/wal/wal.md` §4.5 补 arm64 数字与分册链接
  - 文件范围：`labs/bench/wal/{README,amd64,arm64}.md`、`labs/bench/README.md`、`panshi/wal/wal.md`、`docs/issues/203-*.md`
  - 语义一致性：只改文档，不动 harness、代码与数值；amd64 表保持原测量，arm64 表沿用 #203 已记录的运行
  - 验证：分册间链接、UTF-8 / LF 检查通过；`#203` 已补文档拆分评论
- docs[multi]:#203 关单
  - 工单：#203
  - 203 台账状态、标签、关闭时间补齐
  - `docs/issues/README.md` 索引同步为 closed
- docs[multi]:#200、#201、#202 关单
  - 工单：#200、#201、#202
  - 三单台账状态、标签、关闭时间补齐
  - `docs/issues/README.md` 索引同步为 closed
- docs[multi]:#177、#186–#189、#198 关单
  - 工单：#177、#186、#187、#188、#189、#198
  - 六单台账状态、标签、关闭时间补齐，索引同步为 closed
  - 复核：#186–#189 的五侧 yaml 用例通过（Python 95 / Rust 83 / Go / Zig 54），`yaml.md` 功能表均为已落地；#198 的五语言 csv 基准与分册文档已收口；#177 的 wheel 为 `py3-none-any`、sdist 不含 C 源与 `setup.py`
- release version 0.5.3

## [0.5.2] - 2026-12-08
### Changed
- feat[python]:新增 mpr.yaml 的 YAML 读取与保注释格式化
  - 工单：180
  - 新增 mpr/yaml 包：只依赖标准库的解析、节点树、保注释格式化与文件读写
  - 覆盖块 / 流式集合、块标量、跨行裸标量、类型解析；锚点 / 标签 / 多文档 / 复杂键显式抛错
  - 用例 63 条，行与分支覆盖率 100%
  - 验证：python -m mpr.yaml.yaml_test；coverage run --branch 报告 100%；ruff / pyright 干净
- feat[python,rust]:补 mpr.yaml 的 Rust 对等实现
  - 工单：181
  - 新增 mpr/yaml/yaml.rs 与 yaml_test.rs：零三方依赖，API / 类型 / 注释模型 / 版式与 Python 对位
  - Python spec 修正非法 \U 码点的失败类型，并补对应用例
  - Rust 48 条用例，行 / 函数覆盖 100%；全仓 201 个 YAML 的格式化文本与 Python 逐字节一致
  - 验证：cargo test -p quant1x-mpr；cargo fmt / clippy；python -m mpr.yaml.yaml_test；ruff / pyright
- docs[multi]:补 181 台账与关单记录
  - 工单：181
  - 181 台账补落地评论、关闭时间与索引状态
- feat[multi]:补 mpr.yaml 的 C++ / Go / Zig 对等实现
  - 工单：182
  - 新增 mpr/yaml 的 C++（mpr_yaml 静态库）、Go（包 yaml）与 Zig 实现及用例
  - 三侧与 Python / Rust 同一批语义；仓内 201 个 YAML 的格式化文本逐字节一致
  - C++ 88 条断言、Go 38 条、Zig 8 组；gofmt / go vet / clang-format / zig fmt 干净
  - 验证：go test ./mpr/yaml/；clang++ 构建并通过 yaml_test；zig test / zig build test；Python 与 Rust 用例照常
- docs[multi]:补 182 台账与关单记录
  - 工单：182
  - 182 台账补落地评论、关闭时间与索引状态
- docs[multi]:补 182 的 Conan 预编译验证记录
  - 工单：182
  - 182 台账追加 MSVC v143 + CMake/Conan 验证评论
- test[go,zig]:补 mpr.yaml 的 Go / Zig 用例与覆盖率记录
  - 工单：182
  - Go 补根节点写出、浮点格式、全转义、流式键类型与错误分支用例，语句覆盖 91.2% → 97.7%
  - Zig 补根节点、数值边界、流式键类型、全转义与裸 `-` 嵌套用例（13 组）
  - yaml.md 记录 C++ 覆盖率缺口（行 82.86% / 分支 75.96%），按决定暂搁置
- docs[multi]:补 182 的 Go / Zig 用例与覆盖率记录
  - 工单：182
  - 182 台账追加 Go 97.7%、Zig 13 组与 C++ 缺口搁置说明
- test[go]:补齐 mpr.yaml 的 Go 语句覆盖率到 100%
  - 工单：182
  - Go 用例 52 → 55 条，语句覆盖 97.7% → 100%
  - 覆盖接口标记、panic 分支、IO 失败、极值整数、嵌套错误传播与剩余防御路径
  - yaml.md 将 Go 覆盖率门槛收紧为 100%（语句），README 计数同步
- docs[multi]:补 182 的 Go 100% 覆盖率记录
  - 工单：182
  - 182 台账追加 Go 55 条 / 语句覆盖 100% 评论
- test[rust,cpp]:补齐 mpr.yaml 的 Rust 区域覆盖与 C++ 覆盖率
  - 工单：183
  - Rust 用例 48 → 49 条：新增 21 个最小失败输入，把 27 个 `?` 错误传播与短路区域清零，行 / 函数 / 区域均 100%
  - C++ 断言 88 → 141 条：补转义全表、UTF-8 多字节、数值边界、浮点格式、流式引号、空集合写出与文件错误前缀
  - C++ 覆盖率：行 82.86% → 99.44%、区域 88.32% → 99.50%、函数 97.14% → 100%
  - 清掉为覆盖率暴露的死分支：`parse_float` 的 strtod 结束位置、`format_float` 的 `e` 缺失与 stoi 回落、`parse_plain` 折叠后回车清理
  - 空集合写出改走 `inline_scalar`，输出不变且消除两处不可达分支
  - 用例数、覆盖率快照与剩余不可达点同步进 `yaml.md` / `README.md`；C++ 侧 201 个 YAML 仍逐字节对拍一致
- docs[multi]:补 183 台账与关单记录
  - 工单：183
  - 183 台账补落地评论、关闭时间与索引状态
- test[cpp]:补齐 mpr.yaml 的 C++ 分支覆盖
  #184

  - 新增 C++ 用例覆盖类型前缀大小写、浮点扫描、引号/转义边界、块标量指示符、流式跨行等
  - 清理已证实不可达的守卫分支，不改变解析/格式化语义
  - 分支 880/890（98.88%），行 1413/1421，区域 1143/1147，函数 70/70
  - 剩余 10 个分支与 4 个区域/8 行在 yaml.md §4.2 记录
- test[cpp]:把 mpr.yaml 的 C++ 覆盖率补到 100%
  #184

  - FlowParser 的边界读取改用 at()，去掉配平后不可达的显式守卫
  - dump 在 close() 后检查流状态，覆盖缓冲区直到关闭才失败的写错误
  - 新增 Windows 文件锁用例触发 close() 写失败，断言 196 条
  - clang llvm-cov 行 / 区域 / 函数 / 分支四项 100%，未加排除标注
- fix[cpp]:恢复流式引号扫描的块尾判断
  #184

  - 引号扫描保留 while (pos_ < size) 与块尾语法错误，避免畸形输入抛 std::out_of_range
  - 其余配平后不可达的边界读取仍用 at()
  - 新增 [1','}] 用例覆盖引号扫描出口，断言 197 条
  - 行 / 区域 / 函数 / 分支四项仍为 100%，未加排除标注
- test[zig]:补齐 mpr.yaml 的 Zig 行覆盖
  #185

  - Zig 用例 13 → 18 组，覆盖 CRLF / BOM、流式与键引号、转义全表、空集合、浮点与分配失败
  - 把 unquoteSingle / unquoteDouble / scalarFromText 收紧为非空 *Parser，删除 parserAllocator 空回退
  - kcov（Linux 目标，-O Debug -fllvm）行覆盖 922 / 922 = 100%
  - yaml.md §4.2 记录 kcov 命令与 WSL / Windows 差异
- test[zig]:补 mpr.yaml 的 Zig 边界用例
  #185

  - 补负数 inf / nan、正负号单值、浮点格式、根引号标量、块标量 |+ 与空块、流式引号键
  - kcov 行覆盖保持 922 / 922 = 100%
  - yaml.md 说明 kcov 的 taken/total 是行内基本块，不是分支覆盖
- test[zig]:补 mpr.yaml 的 Zig 覆盖边界用例
  #185

  - 补负数 inf / nan、正负号单值、浮点格式、根引号标量、块标量 |+ 与空块、流式引号键
  - dumps 也走 checkAllAllocationFailures，覆盖格式化阶段的分配失败
  - kcov 行覆盖保持 922 / 922 = 100%
- docs[cpp]:补 mpr.yaml 的 OpenCppCoverage 复核记录
  #184

  - 记录 /Od /Zi + /DEBUG 构建与 OpenCppCoverage 命令
  - yaml.cpp 973 / 973、yaml.h 9 / 9，行覆盖 100%
  - 未排除闭括号行时 1143 / 1150；MSVC 把 `}` / `} else {` / `catch` 单独映射成序列点
  - OpenCppCoverage 只给行覆盖，分支仍以 llvm-cov 的 858 / 858 为准
- docs[multi]:补五门语言的覆盖率测试方法
  #184 #185

  - 新增 §7.6：Python / Rust / C++ / Go / Zig 的覆盖率命令、门槛与记录口径
  - C++ 同时记录 llvm-cov 与 OpenCppCoverage，分支以 llvm-cov 为准
  - Zig 记录 kcov / WSL、-fllvm 与行覆盖口径
  - AGENTS.md 索引补「跑覆盖率」
- docs[java]:补 JDK 8–21 的覆盖率测试方法
  #184 #185

  - CONTRIBUTING §7.6 增加 Java 行与 JaCoCo 小节
  - 覆盖 Maven / Gradle / Ant、JDK 8/11/17/21 版本矩阵与常见坑
  - 说明 Cobertura / OpenClover 的适用边界
- docs[mpr]:更新 yaml TODO 的现状与阻塞
  #180

  - 三条待办改为「待建单」，#180 已关闭不再作为跟踪单
  - 切换调用方补日期类型阻塞：PyYAML 的 datetime.date 与 mpr.yaml 的字符串，201 个 YAML 有 2764 处差异
- feat[python,rust,cpp,zig]:yaml 支持锚点别名、core 标签与多文档
  - #186
  - Python spec 新增 `_Segment` / `_split_stream` / `_parse_stream`、`loads_all` / `load_all` /
    `dumps_all`，以及 `_read_properties` / `_coerce_text` / `_resolve_alias` / `_finish`；
    `_Parser.anchors` 与 `_FlowParser.anchors` 承载锚点表，core 标签共 7 个。
  - Rust 同步：`Segment` / `split_stream` / `loads_all` / `load_all` / `dumps_all`，
    `Parser.anchors`、`CORE_TAGS`、`resolve_alias`、`finish`，`FlowParser` 改为借用锚点表。
  - C++ 同步：`split_stream` / `parse_stream` / `loads_all` / `load_all` / `dumps_all`，
    `Parser::anchors_`、`core_tags`、`resolve_alias`、`finish`，`Properties` 用 `std::optional`。
  - Zig 同步：`splitStream` / `loadsAll` / `loadAll` / `dumpsAll`，`Parser.anchors`（StringHashMap）、
    `core_tags`、`resolveAlias`、`finish`，`FlowParser` 持有 `*Parser`。
  - 用例：Python 76 条、Rust 64 条、C++ 312 条断言、Zig 34 组，覆盖锚点 / 标签 / 多文档的全部
    失败路径与错误行号重定位。
  - 覆盖率：Python 行 1099 / 分支 592、Rust 行 2169 / 函数 114 / 区域 1813、C++ 行 1840 / 区域
    1440 / 函数 93 / 分支 1088、Zig 行 1122，均为 100%。
  - `yaml.md`、`mpr/yaml/README.md` 与四门语言的模块说明同步；§5 删掉已完成的锚点一行，补 Go 待办。
- feat[go]:yaml 支持锚点别名、core 标签与多文档
  - #186
  - 新增 `LoadsAll` / `LoadAll` / `DumpsAll`；`Loads` 遇到多份文档时按第二份文档的 `---` 行号报错，
    `parseStream` 把段内行号加上段首偏移还原成原文行号。
  - `parser.anchors` 承载锚点表；新增 `readProperties` / `coerceText` / `resolveAlias` / `finish` /
    `bind`，`scalarFromText` 与 `parsePlain` 增加可选标签参数，`parseKey` 支持别名键与带标签的键。
  - `flowParser` 借用同一张锚点表，新增 `readPropertiesFlow` / `finishFlow`，流式集合里的锚点、
    别名与标签一并支持。
  - 用例 55 → 71 条：锚点 / 别名、core 标签、多文档流与全部失败路径；`go test -cover` 语句覆盖
    100%。与 Python 对拍 80 个高级语法输入，`dumps` 文本与错误类别全部一致。
  - `yaml.md` §1 / §2 / §4.1 / §5 与 `mpr/yaml/README.md` 同步；§5 删掉 Go 待办一行。
- feat[python,rust,cpp,go,zig]:yaml 支持合并键 `<<`
  - #187
  - Python spec 新增 `_merge_sources` / `_merge_into` / `_place_entry`，块映射与流式映射共用；
    `_add_entry` 在裸 `<<` 上走合并路径，显式键覆盖合并值时按「键 → 条目下标」原位替换。
  - Rust / C++ / Go / Zig 同步：`merge_sources`、`merge_into`、`place_entry`，映射解析的
    去重集合换成「显式键集合 + 合并键下标表」两张表。
  - 只有裸 `<<` 是合并键，`'<<'` / `"<<"` 仍是普通键；写出时按合并结果展开，不保留 `<<`。
  - 用例：Python 83、Rust 71、C++ 336 条断言、Go 78、Zig 41；覆盖块 / 流式合并、序列合并、
    覆盖顺序、位置保留与全部失败路径。
  - 覆盖率：Python 行 1128 / 分支 608、Rust 行 1892 / 函数 118 / 区域 2246、C++ 行 1891 /
    区域 1454 / 函数 88 / 分支 1112、Go 语句、Zig 行 1156，均为 100%。
  - 与 Python 对拍 91 个语法输入，Go 的 `dumps` 与错误类别全部一致；仓内 201 个 YAML 输出不变。
  - `yaml.md` §2 / §4 / §5 与 `mpr/yaml/README.md` 同步；§5 的「复杂键与合并键」改成只剩复杂键。
- feat[python,rust,cpp,go,zig]:yaml 支持复杂键 `? `
  - #188
  - Python spec 新增 `_is_explicit_key` / `_is_value_indicator` / `_add_explicit` /
    `_parse_explicit_value`；`_parse_node` 把 `?` 行路由到 `_parse_mapping`，块映射循环遇到
    `?` 行时交给 `_add_explicit`。
  - Rust / C++ / Go / Zig 同步：`is_explicit_key`、`is_value_indicator`、`add_explicit`、
    `parse_explicit_value`；序列项与流式映射里的 `?` 键继续抛未实现。
  - 语义：键只收标量；`:` 行必须与 `?` 对齐；无 `:` 行、`:` 行为空、下一行仍是 `?` 时值为空；
    行内 `? a: 1` 抛未实现；`? <<` 是普通键；写出时按 `key: value` 输出。
  - 用例：Python 92、Rust 80、C++ 368 条断言、Go 86、Zig 49。
  - 覆盖率：Python 行 1163 / 分支 624、Rust 行 1980 / 函数 122 / 区域 2332、C++ 行 1942 /
    区域 1495 / 函数 92 / 分支 1144、Go 语句、Zig 行 1184，均为 100%。
  - 与 Python 对拍 53 个语法输入，Go 的 `dumps` 与错误类别全部一致；仓内 201 个 YAML 输出不变。
  - `yaml.md` §2 / §4 / §5 与 `mpr/yaml/README.md` 同步；§5 只剩调用方切换一条。
- feat[python,rust,cpp,go,zig]:yaml 日期标量按 PyYAML 解析成 date
  - #189
  - Python spec 新增 `_DATE_RE`，`_resolve_plain(text, line)` 增加日期分支，产出 `datetime.date`；
    `_inline` / `_value_node` 认日期，`_plain_safe` 把非法日期的解析异常当作「不能裸写」。
  - Rust / C++ / Go / Zig 各新增日期类型（`Date`）与取值分支；五门共用同一套语法判定
    （四位年-两位月-两位日）与日历校验（闰年、大小月、年份 1–9999）。
  - 键仍按字符串处理，`2004-03-31: 1` 的键是字符串；带时间的完整时间戳保持字符串；
    看起来像日期但作为字符串持有的文本写出时加引号，往返后仍是字符串。
  - 用例：Python 95、Rust 83、C++ 401 条断言、Go 89、Zig 54。
  - 覆盖率：Python 行 1175 / 分支 628、Rust 行 2023 / 函数 127 / 区域 2389、C++ 行 1991 /
    区域 1552 / 函数 97 / 分支 1192、Go 语句、Zig 行 1211，均为 100%。
  - 与 PyYAML 对 201 个 YAML 做类型对拍，2764 处 date/str 差异归零；Go 与 Python 的 `dumps`
    输出逐字节一致。
  - `yaml.md` §2 类型表 / §4 / §5 与 `mpr/yaml/README.md` 同步。
- refactor[mpr]:config 从 base 迁出，与 base 同级
  #191
  - 新增 mpr/config：配置文件定位、load_config、Quant1XConfig 单例与离线用例
  - 删除 mpr/base/config.py 与 mpr/base/base.py；解析改走 mpr.yaml，失败统一转 ValueError
  - mpr/base 的 cache / exchange 改从 mpr.config 取数据与元数据路径
  - 同步 mpr/README.md、mpr/base/README.md 与 panshi/data/tzdb.py 的路径说明
- refactor[python]:labs/sta 的 YAML 读写切换到 mpr.yaml
  #190
  - 48 处 yaml.safe_load 改为 loads(...).value，11 处 safe_dump 改为 dumps
  - 28 个文件的 import yaml 换成 from mpr.yaml，含 13 处局部导入
  - yaml.md §1 / §3 / §5 同步：入向依赖改为 mpr/config 与 labs/sta，TODO 改为暂无
- docs[yaml]:功能表补配置项样本，TODO 收口
  #192
  - §2 功能表加「样本（YAML）」列，14 项各给最小输入，逐条实跑验证取值
  - §5 收口为「当前无待办项」，删掉与 §2 重复的状态回顾与取舍复述
  - §1 的标签由「当前位置与下一步」改为「当前位置」
- release version 0.5.2

## [0.5.1] - 2026-12-05
### Changed
- fix[python]:发布清理跳过符号链接与 stat 失败
  - 工单：179
  - clear_readonly 先判 is_symlink，悬空链接不再跟随目标
  - is_file / chmod 的 OSError 统一容错，单个坏路径不中断清理
  - 补用例：悬空链接、is_file 抛错、只读位清除
  - 验证：publish_test 12 项通过（1 项因环境无符号链接权限跳过）；ruff、pyright 干净
- docs[multi]:补 179 台账与索引
  - 工单：179
  - 新增 #179 的本地台账：正文、属性、落地评论
  - 索引补一行并标记 closed
- release version 0.5.1

## [0.5.0] - 2026-12-04
### Changed
- build[rust]:约束最低 Rust 版本并把依赖收紧到 patch 级
  - 工单：178
  - [workspace.package] 增加 rust-version = "1.100.1"，四个成员 crate 继承；与 rust-toolchain.toml 同值
  - [workspace.dependencies] 的第三方 crate 全部写到 patch：jiff 1.0.3、ureq 3.5.2、serde_json 1.0.154、zip 9.9.0、sha2 0.11.3、proc-macro2 1.0.107、quote 1.0.47、syn 3.0.10
  - CONTRIBUTING §2.1 / §9 补最低版本出处与依赖写全 patch 的规则
  - 验证：cargo metadata 四个包 rust_version 均为 1.100.1；cargo check --workspace 与 cargo test --workspace 通过
- docs[multi]:补 178 台账与索引
  - 工单：178
  - 新增 #178 的本地台账：正文、属性、落地评论
  - 索引补一行并标记 closed
  - 提交 9334d25 的正文首条已改为工单 178
- release version 0.5.0

## [0.4.0] - 2026-12-04
### Changed
- build[python]:发行物取消 slab C 扩展，恢复纯 Python
  - 工单：177
  - 删除 setup.py；MANIFEST.in 不再收录 C 源码与构建脚本；pyproject 去掉 languages 声明
  - sdist / wheel 只带纯 Python，扩展保留在源码树，用 labs/ext/slab 本地构建
  - 发布工具的扩展识别与 languages 声明能力保留，只取消本仓的声明
  - 同步 CONTRIBUTING、labs/README 与 slab.md 的发行口径
  - 验证：wheel 为 py3-none-any，两类产物均无 .c/.h/.pyd/setup.py；第 6 步通过；安装后 binding() 为 ctypes；publish_test 9 项通过
- release version 0.4.0

## [0.3.1] - 2026-12-04
### Changed
- fix[python]:sdist 校验按声明放行 C 扩展源码
  - 工单：174
  - sdist 携带 mpr.base.slab_python 的 C 源码，供没有预编译 wheel 的平台现场编译；wheel 只含当前平台编译出的 .pyd
  - pyproject 声明 [tool.labs-publish] languages = ["c++"]，C 与 C++ 同组
  - 第 6 步识别 setup.py 的 ext_modules 与 [tool.setuptools] ext-modules，命中时提示声明对应语言，不自动放行；失败文案改为「去掉清单条目 / 声明语言」两条出路
  - 验证：publish_test 9 条通过；sdist 274 项无其它语言文件；从 sdist 重建 wheel 成功；wheel 安装后 slab.binding() 为 extension，slab_test 17 项通过、1 项跳过；ruff、pyright 干净
- docs[multi]:工单归档文件名带简要标题
  - 工单：175
  - 新单归档成 docs/issues/<编号>-<简要标题>.md：编号原样做前缀、不补零；简要标题取标题冒号后的主体，保留汉字与字母数字，其余字符换成连字符
  - 早期只有编号的 <编号>.md 保持原名，不批量改名
  - CONTRIBUTING §8.1 与 docs/issues/README.md 同步；导出后按规则改名并同步索引
  - #174 的台账按新规则改名，索引链接指向新文件
  - 验证：索引链接逐条核对，无失效
- docs[multi]:工单台账文件名统一带简要标题
  - 工单：175
  - docs/issues 下 1-171 的台账从 <编号>.md 改为 <编号>-<简要标题>.md；编号原样做前缀，标题取冒号后主体，保留汉字与字母数字，其余字符换成连字符
  - 索引链接同步到新文件名，173 行与 173 份文件一一对应，无失效链接
  - CONTRIBUTING §8.1 与 docs/issues/README.md 删去「早期编号文件保持原名」的表述
  - 验证：逐行核对索引链接均可打开，目录下无纯编号文件
- fix[python]:工单导出按台账规则命名并归一异常出口
  - 工单：176
  - export 生成 <编号>-<简要标题>.md，已有带标题或纯编号文件沿用；export --index 只替换索引里自己那一行，不再拉全量工单
  - 索引按编号排序并转义竖线；全量刷新后与原 173 条链接逐字一致
  - HTTP 传输异常与坏 JSON 包成 GitHostError；codeberg.update_issue 只在改标签或状态时才做结案标签校验
  - 修正 show 的两条过时用例，补命名、索引、异常与关单回归用例
  - 验证：issue_test 39、export_test 21、http_test 2、sync_test 23 全绿；ruff、pyright 干净
- fix[python]:补工单工具的分页、清除与托管方推导
  - 工单：176
  - list_all 与 _all_issues 遇重复页或超过 50 页报错, 不再静默截断或死循环
  - edit --assignee "" 清空指派, --milestone "" 在 Codeberg 用 milestone=0 清除; 帮助与 README 同步
  - origin 域名不认识时报错要求 --host; sync 的目标仓库取自 origin 时在 stderr 提示
  - 验证：issue_test 41、export_test 22、sync_test 23、http_test 2 全绿；ruff、pyright 干净
- docs[multi]:工单改为本地台账、平台镜像
  - CONTRIBUTING §8.1：正文草稿从 `temp/` 移到 `docs/issues/draft-<slug>.md`，命令块去掉收尾 `export`、补 `edit --body-file` 与拿到返回值改名一步
  - §8.1 工单文件一条由「export 生成、不要手改」改为「本地台账、编号由建单接口返回、五步流程、不从平台导入」
  - docs/issues/README.md 改为「Issue 本地台账」：文件表加 `draft-<slug>.md`，流程由导出三步改为台账五步
  - 本次仅规范文档修订，未建单
- docs[multi]:收尾 174/175/176 台账并让工单草稿离开 temp
  - 工单：174、175、176
  - 174/175 的台账属性与索引改为 closed / status/已完成，与平台状态一致
  - 补 176 的本地台账：正文、属性、落地评论，索引加一行
  - AGENTS.md 与工单工具 README 的建单示例改为 docs/issues/draft-<slug>.md，不再指向 temp
  - 验证：索引链接可达，仓库内不再有 temp 下的工单正文路径
- docs[multi]:注明 172、173 为已删除的测试工单
  - 工单：无（说明 172、173 测试单的归档状态）
  - 在索引区外补一行备注：172、173 是测试 issue，已在平台删除，不留档
  - 避免后来者把编号跳号当成漏归档
  - 验证：备注位于索引标记之外，刷新索引不会覆盖
- fix[cpp]:tzdb 选 wheel 改用 ends_with
  - 工单：162
  - pick_wheel 的后缀判断改用 std::string_view::ends_with，去掉 compare 长度参数造成的恒不成立
  - 验证：clang-format 通过；最小 C++20 样本验证 -none-any.whl 命中、tar.gz 跳过；完整 Conan 构建因 libcurl/openssl 无预编译包未跑
- docs[multi]:收尾 158、162-165 台账
  - 工单：158、162、163、164、165
  - 五张单的属性表与索引同步为 closed / kind-*/status-已完成
  - #158/#163/#164/#165 核对确认已实现；#162 随 78e50fc 修复
  - 验证：索引链接可达，工作区无其它改动
- release version 0.3.1

## [0.3.0] - 2026-12-04
### Changed
- fix[tools]:工单评论分页在正好 50 条时死循环
  - 工单 #168
  - 变更概述：comments_of 每页先按 id 去重，本页全是被去重掉的旧记录就收尾；托管方对越界页码会返回最后一页，只按「不满一页」判断会让评论数为 50 整数倍的工单永远取到同一批
  - 文件范围：panshi/tool/git/issue/export.py、panshi/tool/git/issue/export_test.py
  - 验证：python -m panshi.tool.git.issue.export_test 10 条通过，ruff check 通过；对评论恰 50 条的工单跑 export --index 正常结束，产物与既有 docs/issues 记录字节一致
- fix[tools]:export 与 show 透传 --repo，跨仓导出不再取错库
  - 工单 #169
  - 变更概述：comments_of、write_issue、export_one、list_all、export_all 增加 repo 形参并透传给 provider；export 的单张、全量与索引刷新三条路径与 show 都传 args.repo
  - 文件范围：panshi/tool/git/issue/export.py、panshi/tool/git/issue/__main__.py、panshi/tool/git/issue/export_test.py
  - 验证：python -m panshi.tool.git.issue.export_test 13 条通过，ruff check 通过；在 foundations 目录下 --repo NextAccounting/source-traceable-accounting export --index 154 得到该库 #154 的 50 条评论，产物与该库已提交记录字节一致
- docs[tools]:#168 与 #169 收尾，同步工单记录与索引
  - 工单 #168、#169
  - 变更概述：两张单的落地说明写入托管方并关单，导出 docs/issues/168.md 与 169.md，README 索引补到第 169 行
  - 文件范围：docs/issues/168.md、docs/issues/169.md、docs/issues/README.md
  - 验证：两份记录状态均为 closed、标签 kind/缺陷 与 status/已完成，索引共 169 行
- refactor[tools]:show 与 export 共用一套渲染，属性表补指派与截止
  - 工单 #170
  - 变更概述：show 改为打印 export.render 的结果（直接写 UTF-8 字节，重定向出的文件与归档文件一致）；render 的属性表补「指派」「截止」两行，行序为状态/标签/指派/截止/里程碑/创建/关闭/链接；_print_issue 收回成终端摘要视图，删掉 body 与 comments 参数
  - 文件范围：panshi/tool/git/issue/export.py、panshi/tool/git/issue/__main__.py、panshi/tool/git/issue/export_test.py，docs/issues/ 170 份记录按新格式重导
  - 验证：export_test 14 条通过（含指派与截止两行断言），ruff 通过；show --index 170 与导出文件逐字节一致（2493 字节）
- fix[tools]:导出文本统一 LF，正文里的 CRLF 一并归一
  - 工单 #170
  - 变更概述：_clean 除 BOM 与首尾空白外，把正文与评论里的 CRLF / CR 归一成 LF，归档文件不再与仓库的行尾口径冲突
  - 文件范围：panshi/tool/git/issue/export.py、panshi/tool/git/issue/export_test.py，docs/issues/13.md 重导
  - 验证：export_test 15 条通过（新增 CRLF 归一用例），ruff 通过；13.md 不再含 CR 字节
- docs[tools]:#170 收尾，同步工单记录与索引
  - 工单 #170
  - 变更概述：落地说明写入托管方并关单，170.md 重导为 closed 状态，README 索引同步
  - 文件范围：docs/issues/170.md、docs/issues/README.md
  - 验证：170.md 状态为 closed、带 `指派` 与 `截止` 两行，索引共 170 行
- fix[tools]:评论超过一页时用 since 续取，取不全就报错
  - 工单 #171
  - 变更概述：codeberg.list_comments 增加 since 形参，新增 comment_total 读 X-Total-Count；comments_of 满页时按 provider 能力用 since 或 page 续取，满页取完后对总数校验，少了抛 GitHostError 不写半份记录；http.request 支持把响应头写进 meta
  - 文件范围：panshi/tool/git/_libs/http.py、panshi/tool/git/issue/codeberg.py、export.py、export_test.py、README.md
  - 验证：export_test 18 条通过（新增 since 续取、缺口报错、恰好取全三例），ruff 通过；comment_total 实测目标库 #154=50、本仓 #170=1；跨仓导出 #154 仍取到 50 条且与归档文件字节一致
- docs[tools]:#171 收尾，同步工单记录与索引
  - 工单 #171
  - 变更概述：落地说明写入托管方并关单，导出 docs/issues/171.md，README 索引补到第 171 行
  - 文件范围：docs/issues/171.md、docs/issues/README.md
  - 验证：171.md 状态为 closed、标签 kind/缺陷 与 status/已完成，索引共 171 行
- docs[tools]:#171 补真实数据实测结论
  - 工单 #171
  - 变更概述：在私有探针仓造一张 51 条评论的工单做端到端验证，结论回写工单并重导 171.md
  - 文件范围：docs/issues/171.md
  - 验证：导出取到 51 条（修复前到 50 条即止），末两条时间戳相同仍靠 since 游标取到第 51 条，show 与归档文件逐字节一致
- release version 0.3.0

## [0.2.87] - 2026-12-04
### Changed
- refactor[python]:labs/formula 的 formula_plus.py 并入 formula.py
  - 并入 deprecated 装饰器与 SUMBARSFAST/DSMA/SAR/TDX_SAR 四个函数, 按核心函数与指标函数分段落位
  - 顶部补 functools/math/warnings 三个标准库导入; 原 formula_plus 里对 quant1x.formula 的三符号导入不再需要
  - formula_plus 中的 HHV/LLV 与 formula.py 已有实现同名同义, 去重后只保留 formula.py 那一份
  - 函数内局部变量按本仓 snake_case 命名
  - 删除 labs/formula/formula_plus.py, 包内通配重导出自动带出新函数
  - 验证: 四个函数与改前实现在 200 根随机序列上逐值对拍一致; ruff check 与 pyright 均零报错
- fix[python]:labs/formula 的 BARS 系列函数按通达信口径修正
  - BARSLAST: 条件首次成立之前由「从数据起点计数」改为哨兵 -1, 成立当天仍为 0, 之后按索引差递增
  - BARSLASTCOUNT: 返回值改为 int64, 与整数周期口径一致, 数值不变
  - BARSSINCEN: 窗口不足 N 周期、窗口内条件从未成立两种情况由 0 改为 -1; 首个真值位置改用 flatnonzero 定位, 修正窗口含 NaN 时的取位错误
  - 验证: 多个序列与改前实现逐值对拍, BARSLASTCOUNT 只有 dtype 变化, BARSSINCEN 只有哨兵位与 NaN 位变化; ruff check 与 pyright 零报错
- feat[zig]:新增 mpr/simd 向量原语, 以 xsimd 14.3.0 为锚点逐位对拍
  - 工单：#163
  - 新增 mpr/simd/simd.zig: f32/f64/i32/i64/u32/u64 的 batch 运算、比较与选择、取整、转换、归约、洗牌与对齐/非对齐读写
  - 语义锚点为 xsimd 14.3.0 (commit 4ed4186e), 参考构建固定为 x86-64 AVX2 + FMA、-ffp-contract=off; 3668 行参考值与 Zig 输出逐位一致
  - 新增 simd_xsimd_ref.cpp 与 testdata/simd_xsimd_avx2.txt; 参考值生成器需要外部 xsimd 检出, 不纳入 CMake / Conan
  - 用例覆盖参考值逐行对拍、负零与 NaN 的最值/取负、零值取整、整数除法截断、内存读写与洗牌
  - 文档按五节落地 simd.md, 记明本模块不以 Python 为 spec、以 xsimd 为锚点的例外; mpr/README 与根 README 登记 simd/
  - 验证: zig test mpr/simd/simd_test.zig (Debug 与 ReleaseFast)、zig build test、zig fmt --check、clang-format --dry-run -Werror 均通过
- feat[zig]:simd 补 exp/log 族与浮点分解/余数
  - 工单：#163
  - 新增 exp / exp2 / log / log2 / log10 (f32 / f64), 按 xsimd common 的 range reduction 与 Horner 逐式移植
  - 新增 frexp / ldexp / nextafter / remainder, 补齐浮点分解与位级余数
  - 对拍基准扩至 4004 行、82 个运算名; 新增用例覆盖指数/对数与 frexp/ldexp/nextafter
  - 复刻 xsimd f64 log 对次正规数的指数位取缩放前值的行为, 保持逐位一致
  - 验证: zig test (Debug 与 ReleaseFast)、zig build test、zig fmt --check、clang-format --dry-run -Werror 均通过
- feat[zig]:simd 补 pow 与 cbrt
  - 工单：#163
  - 新增 pow: 按 xsimd common 的零/一/负底/奇偶指数分支, 由 log/exp 组合
  - 新增 cbrt: frexp + Horner + ldexp 结构, 含次正规数缩放与 f64 的两次牛顿修正
  - 对拍基准扩至 4052 行、84 个运算名; 新增「幂与开方」用例
  - 验证: zig test (Debug 与 ReleaseFast)、zig build test、zig fmt --check、clang-format --dry-run -Werror 均通过
- feat[zig]:simd 补 expm1 与 log1p
  - 工单：#163
  - 新增 expm1: 按 xsimd common 的约减、多项式与 f64 的 ct1/ct2 分支移植
  - 新增 log1p: 复用 log 的约减与多项式, 加入 log(1+x)-log(u) 修正项
  - 对拍基准扩至 4100 行、86 个运算名; 指数/对数用例补 expm1 与 log1p 断言
  - 验证: zig test (Debug 与 ReleaseFast)、zig build test、zig fmt --check、clang-format --dry-run -Werror 均通过
- feat[zig]:simd 补 exp10
  - 工单：#163
  - 新增 exp10 (f32 / f64): 按 xsimd common 的 exp10 约减、Horner 与 f64 有理式移植
  - 对拍基准扩至 4124 行、87 个运算名
  - 验证: zig test (Debug 与 ReleaseFast)、zig build test、zig fmt --check、clang-format --dry-run -Werror 均通过
- feat[zig]:simd 补 sin/cos/sincos/tan 与 fdlibm 大参数归约
  - 工单：#163
  - 新增 sin / cos / sincos / tan (f32 / f64), 按 xsimd common trigo 的约减、求值、象限与符号逐式移植
  - 移植 fdlibm 的 __ieee754_rem_pio2 与 __kernel_rem_pio2, 覆盖超过 mediumpi 的大参数分支
  - 对拍基准扩至 4244 行、92 个运算名; 新增「三角」用例
  - 验证: zig test (Debug 与 ReleaseFast)、zig build test、zig fmt --check、clang-format --dry-run -Werror 均通过
- feat[zig]:simd 补反三角与双曲函数
  - 工单：#163
  - 新增 asin / acos / atan / atan2 与 sinh / cosh / tanh / asinh / acosh / atanh (f32 / f64)
  - 按 xsimd common trigo 的 kernel_atan、asin/acos 多项式与 exp/log1p 组合逐式移植
  - 对拍基准扩至 4484 行、102 个运算名; 新增「反三角与双曲」用例
  - 验证: zig test (Debug 与 ReleaseFast)、zig build test、zig fmt --check、clang-format --dry-run -Werror 均通过
- feat[zig]:simd 补 erf 与 erfc
  - 工单：#163
  - 新增 erf / erfc (f32 / f64), 按 xsimd common 的 erf1 / erfc2 / erfc3 分段有理逼近移植
  - 对拍基准扩至 4532 行、104 个运算名; 新增「误差函数」用例
  - 验证: zig test (Debug 与 ReleaseFast)、zig build test、zig fmt --check、clang-format --dry-run -Werror 均通过
- feat[zig]:simd 补 reciprocal/rsqrt 与矩阵转置
  - 工单：#163
  - reciprocal / rsqrt 采用精确实现 (1/x、1/sqrt(x)), 不参与 xsimd 近似指令的对拍, 文档已注明
  - 新增 transpose: N x N 批次矩阵原地转置, 长度不符返回 error.InvalidLength
  - 关闭 §5 中 rsqrt/reciprocal 与 transpose 两项待办
  - 验证: zig test (Debug 与 ReleaseFast)、zig build test、zig fmt --check 均通过
- docs[zig]:修正 simd TODO 表的过期条目
  - 工单：#163
  - 移除已完成 erf/erfc 的过期行, 合并没有空行分隔的洗牌行
  - 验证: 仅文档改动
- feat[zig]:simd 补 tgamma 与 lgamma
  - 工单：#163
  - 新增 tgamma / lgamma (f32 / f64), 按 xsimd common 的 gammalnA/B/C、stirling 与负参数反射式移植
  - 对拍基准扩至 4572 行、106 个运算名; 新增「伽马函数」用例
  - 修正 xsimd 的两个不收敛边界: tgamma 对大 x 直接返回 inf, lgamma f64 对 a < -34 走反射式; 参考值生成器跳过会挂起的输入
  - 验证: zig test (Debug 与 ReleaseFast)、zig build test、zig fmt --check、clang-format --dry-run -Werror 均通过
- feat[zig]:simd 接入 8/16 位标量
  - 工单：#163
  - scalar_types 扩到 i8 / i16 / u8 / u16; IntOf / UintOf / FloatOf、mulHi、符号位与转换同步扩展
  - 对拍基准扩至 5154 行、10 种标量; 新增「8/16 位标量」用例
  - swizzle 与 to_float 仍只对 32 / 64 位开放 (各 ISA 的 byte/word 洗牌语义不一致, xsimd 的 as_float 没有窄类型)
  - 验证: zig test (Debug 与 ReleaseFast)、zig build test、zig fmt --check、clang-format --dry-run -Werror 均通过
- feat[zig]:simd 补齐剩余洗牌并收口 Zig TODO
  - 工单：#163
  - 新增 zipLo / zipHi、slideLeft / slideRight、compress / expand; 8/16 位 swizzle 使用同一套按 lane 取模规则
  - 这些洗牌在 xsimd 各 ISA 上语义不一致, 采用模块自定义的可移植语义, 不参与逐位对拍, 由「其余洗牌」用例约束
  - Zig TODO 除 Rust / Go 列外清空
  - 验证: zig test (Debug 与 ReleaseFast)、zig build test、zig fmt --check、clang-format --dry-run -Werror 均通过
- docs[zig]:更新 simd 路线图为 Zig 侧收口
  - 工单：#163
  - 路线图改为只剩 Rust / Go 列; Zig 侧含洗牌组已完成
  - 验证: 仅文档改动
- feat[zig]:simd 补充 xsimd 杂项 API
  - 工单：#163
  - 新增 mod / get / insert / isEven / isOdd / batchBoolCast / countlZero / countlOne / countrZero / countrOne / infinity / minusInfinity
  - 新增「补充 API」用例; Zig TODO 仍只剩 Rust / Go 列
  - 验证: zig test (Debug 与 ReleaseFast)、zig build test、zig fmt --check、clang-format --dry-run -Werror 均通过
- feat[zig]:flag 补齐自定义 Value 与 visit/visitAll
  - 工单：#164
  - 新增 CustomValue vtable 与 varFlag; setValue / valueString / typeName / zeroString / is_bool 接入
  - 新增 visit / visitAll, 按名字升序回调; visit 只遍历已设置项
  - 用例新增自定义取值与遍历覆盖
  - 验证: zig test mpr/flag/flag_test.zig、zig build test、zig fmt --check 均通过
- feat[zig]:vercmp 补 Zig 对等实现
  - 工单：#165
  - 新增 Version.parse / compare、compareVersions、sortVersions, 覆盖 SemVer / PEP 440 / Go / Debian / RPM / Maven / numeric
  - 新增 vercmp_test.zig: 与 Python 同一批排序阶梯、等价、非法与规范形式样本
  - build.zig 登记 mpr_vercmp 模块与离线用例; vercmp.md 与 base/README 同步
  - 验证: zig test mpr/base/vercmp_test.zig、zig build test、zig fmt --check 均通过
- fix[cpp]:simd 参考值生成器在无 xsimd 时跳过编译
  - 工单：#163
  - 整个编译单元由 SIMD_XSIMD_REF_BUILD 控制, clangd / clang-tidy 在没有外部 xsimd 路径时不再报 file not found
  - 文档构建命令补上该宏; 定义宏时重生成的参考值与入库文件逐字节一致
  - 验证: clang++ -c 无宏编译通过、带宏重生成 diff 为空、clang-format 通过
- feat[zig]:simd 增加 AVX2/NEON 原生加速层首片
  - 工单：#163
  - 新增 native.zig: 按目标架构选 AVX2 / NEON, 通用 @Vector 实现保留为兜底
  - native_x86 / native_arm 覆盖 f32 算术、FMA、sqrt、rsqrt/reciprocal (vrsqrtps/vrcpps 与 frsqrte/frecpe 内联汇编)、min/max、归约与读写
  - native_test 与通用实现逐 lane 对齐; aarch64 交叉编译通过
  - build.zig 登记 mpr_simd_native; README 与 simd.md 同步
  - 验证: zig test mpr/simd/native_test.zig、zig build test、zig fmt --check 均通过
- feat[zig]:simd 加速层补 f64 与指令集对照表
  - 工单：#163
  - native_x86 / native_arm 扩到 f64: 算术、FMA、sqrt、rsqrt / reciprocal、min / max、归约
  - AVX2 用 vaddpd / vminpd / vmaxpd 等; f64 rsqrt 走 vcvtpd2ps -> vrsqrtps -> vcvtps2pd
  - NEON f64 用 .2d 变体的 fadd / fmin / frsqrte / frecpe
  - simd.md 新增 §2.1: 功能、AMD64/AVX2 指令、ARM64/NEON 指令、C++/Rust/Zig/Go 实现对照
  - 验证: zig test mpr/simd/native_test.zig (x86 与 aarch64 交叉编译)、zig build test、zig fmt --check 均通过
- feat[zig]:simd 加速层补齐超越函数与比较/转换入口
  - 工单：#163
  - native.zig 增加 exp/log/三角/erf/gamma 等包装, 原生宽度下复用 common 多项式
  - 增加 eq/lt/select/batchCast 入口, LLVM 生成 vcmpps / vblendvps / vcvttps2dq 等
  - native_test 扩到 exp/log/sin/select; 指令集对照表同步
  - 验证: zig test (x86 与 aarch64 交叉编译)、zig build test、zig fmt --check 均通过
- feat[zig]:simd 加速层补 swizzle 的 AVX2/NEON 指令
  - 工单：#163
  - AVX2: f32 用 vpermps; f64 把 64 位索引展开成 32 位对后 vpermps
  - NEON: 拼字节索引后用 tbl (f32 16 字节 / f64 每 lane 8 字节)
  - native_test 增加 f32/f64 swizzle 与通用实现对比; aarch64 交叉编译通过
  - 验证: zig test、zig build test、zig fmt --check 均通过
- perf[zig]:simd 增加通用/原生吞吐基准
  - 工单：#163
  - 新增 labs/bench/simd: add / mul / fma / min / rsqrt / swizzle / reduce / exp 的 generic vs AVX2 对比
  - 结果: 算术/FMA/min/reduce/exp 无收益; rsqrt 原生约 1.48x; swizzle 动态索引持平
  - build.zig 增加 simd-bench; simd.md §4.5 与 labs/bench/README 同步
  - 验证: zig build simd-bench -Doptimize=ReleaseFast、zig build test 通过
- perf[zig]:simd 去掉无收益的 min/max 汇编并补融合基准
  - 工单：#163
  - min/max 改回 select 实现, 基准显示 asm 屏障反而更慢
  - simd_bench 增加 zscore 融合场景: 原生约 1.08x, 归约/访存占主导
  - README 与 simd.md 更新结论: 逐指令搬运不是加速, 空间在算法层
  - 验证: zig build simd-bench -Doptimize=ReleaseFast、zig build test 通过
- perf[zig]:simd 基准补标量基线, 量化 SIMD 收益
  - 工单：#163
  - simd_bench 增加 scalar 列: 算术约 2x, 归约约 4.5x, exp 约 7x
  - 修正 zscore 的标量基线; 原生相对标量约 1.19x, 相对通用 1.06x
  - README 与 simd.md 更新结论
  - 验证: zig build simd-bench -Doptimize=ReleaseFast、zig build test 通过
- perf[zig]:simd 基准加入滚动波动率真实 kernel
  - 工单：#163
  - simd_bench 增加 rolling_vol(window=20): 标量 / 通用 / 原生三方对比
  - 结果: SIMD 约 1.4x, 原生再快约 1.03x; 窗口递推与访存主导
  - README 与 simd.md 更新
  - 验证: zig build simd-bench -Doptimize=ReleaseFast、zig build test 通过
- perf[zig]:simd 基准加入 exp/log compute-bound kernel
  - 工单：#163
  - simd_bench 增加 exp_log(exp(log(x)*0.5+0.1)): 标量/通用/原生对比
  - 结果: SIMD 约 3.9x, native 持平; rolling_vol 约 1.5x
  - README 与 simd.md 更新
  - 验证: zig build simd-bench -Doptimize=ReleaseFast、zig build test 通过
- perf[zig]:simd 基准加入整段归一化 kernel
  - 工单：#163
  - simd_bench 增加 series_zscore: 整段均值/方差 + 缩放
  - 结果: SIMD 约 3.1x; exp_log 约 3.6x; rolling_vol 约 1.4x; native 与通用基本持平
  - README 与 simd.md 更新
  - 验证: zig build simd-bench -Doptimize=ReleaseFast、zig build test 通过
- perf[zig]:simd 基准否决 rolling_vol 前缀和改写
  - 工单：#163
  - 增加 rolling_vol_prefix: 比滑动递推慢 4-5x, 前缀数组访存代价更高
  - README 记录负结果: 当前窗口长度下递推版已接近最优
  - 验证: zig build simd-bench -Doptimize=ReleaseFast、zig build test 通过
- perf[zig]:simd rolling_vol 改多链并行, 再快约 15%
  - 工单：#163
  - 8 条独立链, 向量跨链并行; rolling_vol 1.44 -> 1.24 ns/elem, native 1.35 -> 1.17
  - README 记录跨链并行收益与标量基线
  - 验证: zig build simd-bench -Doptimize=ReleaseFast、zig build test 通过
- perf[zig]:simd rolling_vol 调优到 4 条链
  - 工单：#163
  - 4/8/16/32 链对比: 4 最优 0.7324 ns/elem, 约为单链 2 倍
  - 8 链受 YMM gather/scatter 开销, 16/32 明显退化
  - README 与 simd.md 更新
  - 验证: zig build simd-bench -Doptimize=ReleaseFast、zig build test 通过
- perf[zig]:simd 基准加入滚动相关性, native rsqrt 收益 1.23x
  - 工单：#163
  - rolling_corr(4 链): scalar 13.56, generic 1.70, native 1.38 ns/elem
  - native 比 generic 快 1.23x, 相对标量 9.8x
  - README 与 simd.md 更新
  - 验证: zig build simd-bench -Doptimize=ReleaseFast、zig build test 通过
- feat[go]:simd 补 float32 AVX2 核心与标量兜底
  - 工单：#163
  - 新增 mpr/simd Go 包: Add/Sub/Mul/Div/FMA/Sqrt/Rsqrt/Reciprocal/ReduceAdd 的 []float32 API
  - GOAMD64=v3 走 Plan 9 AVX2 汇编, 其余构建走标量兜底
  - 用例覆盖算术/FMA/开方/近似倒数/归约; v1 与 v3 均通过
  - README 与 simd.md 更新 Go 列与 TODO
  - 验证: GOAMD64=v1/v3 go test ./mpr/simd、go vet、zig build test 通过
- feat[go]:simd 扩到 f64 与整数的 AVX2 汇编核
  - 工单：#163
  - 导出 54 个切片 API：f32/f64 算术、FMA、开方、近似倒数、最值、归约；i8–u32 的加减乘与最值、i64/u64 加减
  - simd_amd64.s 补 54 个 Plan 9 核，含 vfmadd231ps/pd、vrsqrtps、vrcpps、vpadd*/vpsub*/vpmull*/vpmin*/vpmax*
  - min/max 按 xsimd 的操作数序实现，NaN 与 ±0 取第一个参数；reduce_add 按 xsimd 的归约树
  - 标量兜底与汇编同语义；v1/v3 双构建用例通过，覆盖整批/尾部/非对齐/重叠写入/整数回绕
  - 新增 simd_bench_test.go：L1 常驻下 add 2.3x、i32 add 1.6x、reduce 7.1x；L2 下 add 收敛到带宽
  - 文档同步 simd.md（功能表、指令对照、基准、TODO）与两级 README；.gitattributes 补 *.s
  - 验证: GOAMD64=v1/v3 go test、go vet、go test -cover 99.7%、arm64/386 交叉编译、zig build test
- feat[go]:simd 补比较/选择、转换、洗牌/截断与点积
  - 工单：#163
  - 比较 CmpEq/Ne/Lt/Le/Gt/Ge（vcmpps/pd，掩码 lane 全 1）与 Select（vblendvps/pd，只看最高位）
  - 绝对值/按位取负（vandps/pd、vxorps/pd）；Clip = vmaxps + vminps，NaN 归属与 xsimd 一致
  - 类型转换 ToInt32/ToFloat32/WidenF32/NarrowF64（vcvttps2dq、vcvtpd2ps 等）
  - 洗牌 Swizzle/RotateLeft/Right（vpermps）；f64 没有 qword 变址 permute，用成对 32 位索引复用 vpermps
  - 点积/平方和/范数 Dot/SumSquares/Norm（vfmadd231ps/pd 按 lane 累加后归约，顺序与 reduce_add 一致）
  - 标量兜底同语义；v1/v3 双构建用例通过，覆盖 NaN/±0、索引取模、负位移、越界转换与尾部
  - 基准(L1, 1024 元素)：CmpGtF32 2.0x、ClipF32 1.8x、SwizzleF32 8.1x、DotF32 5.4x
  - 文档同步 simd.md（功能表、指令对照、用例、基准、TODO）与 simd/README.md
  - 验证：GOAMD64=v1/v3 go test、go vet、coverage 97.7%、arm64 交叉编译
- feat[go]:simd 补 exp 与 f32 log 的 AVX2 核
  - 工单：#163
  - ExpF32/ExpF64: 移植 xsimd common 的 exp, vroundps 归约 + 5 项 Horner + vpslld 缩放 + minlog/maxlog 选择
  - LogF32: 次正规缩放 + vpsrld 拆阶码 + s=f/(2+f) 有理逼近 + isnez/inf/负数三次选择
  - 参考值生成器加可选的第二个输出参数, 产出 testdata/simd_go_math.txt (exp/log 各 128 行)
  - 标量兜底逐步复现同一算式, GOAMD64=v1 与 v3 结果逐位相同
  - 用例 TestMathGolden 对 exp/log 逐位对拍 (含尾部); f64 log 待实现
  - 基准(L1, 1024 元素): ExpF32 14.1x, LogF32 8.4x
  - 文档同步 simd.md (功能表、指令表、用例、§4.6 对拍与重生成命令、基准、TODO) 与 README
  - 验证: GOAMD64=v1/v3 go test、go vet、coverage 97.1%、arm64 交叉编译; cmp 确认 Zig 基准未变
- feat[go]:simd 补 log 家族、exp2 与 hypot
  - 工单：#163
  - LogF64: 高 32 位拆阶码 + hi/lo 补偿; int64 阶码用 1.5*2^52 魔数转 double
  - Exp2F32/Exp2F64: vroundps 归约 + 5 项多项式 + vpslld/q 按 2^k 缩放
  - Log2F32/Log2F64: 与 log 同一归约; f64 末段 hi/lo 拆分 + Kahan 求和
  - Log10F32/Log10F64: hibits/lobits 拆 f 后与 ivln10hi/lo 做四次 fma
  - HypotF32/HypotF64: vmul + vfmadd + vsqrt 的平方和开方
  - 参考值扩到 exp/log/exp2/log2/log10/hypot; TestMathGolden 与 TestHypotGolden 逐位对拍
  - 标量兜底复现同一算式; f32 的 fma 用 float64 模拟, 极少数输入差 1 ulp, 已在文档与用例中标注
  - 基准(L1, 1024 元素): LogF64 3.5x, Exp2F32 80x, Log2F32 41x, Log10F32 6.8x; HypotF32 无收益(sqrt 吞吐)
  - 文档同步 simd.md 与 simd/README.md
  - 验证: GOAMD64=v1/v3 go test、go vet、coverage 96.4%、arm64 交叉编译
- feat[go]:simd 补整数一元运算、i64/u64 最值、整数截断与乘积累积
  - 工单：#163
  - NegI8/U8/I16/U16/I32/U32/I64/U64（vpsub* 从零向量减）；AbsI8/I16/I32（vpabsb/w/d）
  - AbsI64 用 vpcmpgtq + vpsubq + vblendvpd 拼出（AVX2 没有 vpabsq）
  - MinI64/MaxI64 用 vpcmpgtq + vblendvpd；MinU64/MaxU64 先用 vpxor 翻符号位再比
  - ClipI32/ClipU32 = vpmaxs* + vpmins*
  - ReduceMulF32/F64：整批按 lane 累乘，再按 reduce_add 的树形收尾
  - TestEmpty 扩到新增的全部入口；用例补整数一元、i64/u64 最值、整数截断与乘积顺序
  - 文档同步 simd.md 的功能表、指令对照与用例清单
  - 验证：GOAMD64=v1/v3 go test（24 个用例）、go vet、coverage 97.0%、arm64 交叉编译；
    参考值可由生成器逐字节重建，zig build test 通过
- feat[go]:simd 补 pow 的 AVX2 核
  - 工单：#163
  - PowF32/PowF64: 内联 log 与 exp 主核, 按 xsimd 的 common pow 组合 exp(y*log|x|)
  - 零底数先把 log 输入换成 1、正指数强制归零; 负底数按指数奇偶取负, 非整数指数给全部位 NaN
  - 奇偶用 |y|-2*trunc(|y|/2)==1 判定, 避开"减一"在大指数上舍入
  - 标量兜底逐步复现同一算式; powScalarF32/F64 在 TestPowGolden 里逐条复核
  - 参考值生成器加 dump_pow: 每个底数配 12 个指数(±0、±1、2、3、0.5、-0.5、123、±inf、qNaN)
  - simd_go_math.txt 1280 → 2816 行, 旧 1280 行逐字节保留
  - loadHypot 合为 loadPair; loadMathGolden 跳过六字段行, 不再误收 hypot/pow
  - 基准(L1, 1024 元素): PowF32 20x, PowF64 3.6x (对标 math.Pow)
  - 文档同步 simd.md 与 simd/README.md
  - 验证: GOAMD64=v1/v3 go test(25 个用例)、go vet、coverage 97.8%、arm64 交叉编译、zig build test;
    参考值可由生成器逐字节重建
- refactor[zig]:simd 合并为单一入口, 去掉 native 第二命名空间
  - 工单：#163
  - simd.zig 成为唯一入口: 对外 API + 按目标架构分派; 原通用实现移到 simd_generic.zig
  - 原生核 simd_x86.zig / simd_arm.zig 只被入口引用, 不再作为独立模块 mpr_simd_native 暴露
  - 分派加宽度守卫: 只有 f32/f64 且 lane 数等于原生宽度才走核, 其余回落通用实现
  - rsqrt/reciprocal 保持精确契约; 近似指令单独命名 rsqrtApprox/reciprocalApprox
  - 修 simd_x86.zig 里 f64 reciprocal 的标量除向量; batchCast 改为保持入参 lane 数
  - build.zig 去掉第二个模块与 native 别名; bench 改用 simd / simd.generic 两组
  - 用例 simd_native_test.zig 改为 simd_dispatch_test.zig, 对齐入口与通用实现
  - 文档同步 simd.md / README / bench README 的文件表、列口径与基准说明
  - 验证: zig build test(16 个用例)、zig fmt --check、ReleaseFast 构建含 simd-bench、
    Go 侧 GOAMD64=v1/v3 用例
- refactor[zig]:simd 按架构命名实现文件, 分派用例并入 simd_test.zig
  - 工单：#163
  - simd_x86.zig 改为 simd_amd64.zig, simd_arm.zig 改为 simd_arm64.zig,
    与 Go 侧 simd_amd64.go / simd_amd64.s 同名同架构 token
  - simd.zig 的导入与分派标识符同步为 amd64 / arm64
  - simd_dispatch_test.zig 并入 simd_test.zig(16 个用例), build.zig 去掉单列测试项
  - 文档同步 README 文件表、simd.md §1 与 §4.1 用例数
  - 验证: zig build test、zig fmt --check、GOAMD64=v3 go test ./mpr/simd
- feat[rust]:simd 起步通用实现与参考值对拍
  - 工单：#163
  - mpr::simd 注册进 mpr/mod.rs, 源文件与 Go / Zig 同处 mpr/simd/
  - simd.rs 为入口: Batch<T, N>、Float 与对外函数; simd_generic.rs 放通用实现
  - 覆盖 f32 / f64 的 neg / abs / add / sub / mul / div / sqrt / fma / min / max / reduce_add
  - 归约顺序与 xsimd 一致: f32 先并半、4 lane 相邻两两, f64 按对半树
  - 用例用同一 SplitMix64 语料重建 64 个标量, 逐条比对 simd_xsimd_avx2.txt 的位模式
  - 文档同步 simd.md 的 Rust 列与 README 文件表
  - 验证: cargo test -p quant1x-mpr --lib(102)、cargo clippy -D warnings、cargo fmt --check
- feat[rust]:simd 补比较与选择
  - 工单：#163
  - Mask<N> 与 eq / neq / lt / le / gt / ge, 直接用 PartialOrd 比较; NaN 语义与 xsimd 一致
  - select(cond, a, b): cond 为真时取 a
  - 用例补 golden_compare(六个谓词按 0/1 逐 lane)与 golden_select
  - 文档同步 §2 比较行 Rust 列、§1 说明、§4.1 用例数、§4.6 对拍清单与 README
  - 验证: cargo test -p quant1x-mpr --lib(104)、cargo clippy -D warnings、cargo fmt --check
- feat[rust]:simd 补齐 f32 / f64 的对等实现
  - 工单：#163
  - simd.rs 为入口, simd_generic.rs 放通用实现; Batch<T, N> 与 Float 约束
  - 算术与自增自减、FMA 家族、sqrt / hypot / cbrt、取负/绝对值、最值/截断、取整六则
  - 比较/选择、符号与符号位、余数 (fdim / fmod / remainder / nextafter)、位运算五则
  - 归约 (add / mul / min / max)、谓词 (isnan / isinf / isfinite / is_flint)
  - 超越函数: exp / exp2 / exp10 / expm1 / log / log2 / log10 / log1p / pow
  - frexp / ldexp: 指数字段用关联类型 Exp (f32 → i32, f64 → i64)
  - 用例内联在 simd.rs: 同一 SplitMix64 语料重建 64 个标量, 逐位比对 simd_xsimd_avx2.txt
  - 修 simd_generic.zig 里 fmas 的注释方向 (偶数 lane 减, 与 vfmaddsub 一致)
  - 文档同步 simd.md 的 Rust 列、用例数、对拍清单与 README 文件表
  - 验证: cargo test -p quant1x-mpr --lib(125)、cargo clippy -D warnings、cargo fmt --check
- feat[rust]:simd 补 sin / cos 与 fdlibm 参数归约
  - 工单：#163
  - 移植 fdlibm 的 rem_pio2: kernel_rem_pio2 与 two_over_pi / npio2_hw / pio2_table 三张表
  - 三角归约按 xsimd 的整批分支: pi/4 -> pi/2 -> 20pi -> mediumpi -> 逐 lane 的 rem_pio2
  - sin / cos 的象限选择与符号位照 xsimd; 多项式常量按生成器舍入后的位模式写死
  - Float 增加三角常量、quadrant、sin_eval / cos_eval 与 f64 互转方法
  - 用例 golden_trig 覆盖 f32 8 批、f64 16 批(含 2^52 / 2^53 的大参数分支)
  - 文档同步 §2 三角行、§1 Rust 行、§4.1 用例数、§4.6 与 README
  - 验证: cargo test -p quant1x-mpr --lib(126)、cargo clippy -D warnings、cargo fmt --check、zig build test
- feat[rust]:simd 补 tan 与 sincos
  - 工单：#163
  - tan / sincos 复用 trig_reduce 与 sin_eval / cos_eval / tancot_eval
  - tancot_eval: f32 是六项多项式, f64 是三/四项有理式
  - sincos 一次归约同时给出正弦与余弦, 两路符号位分别照 xsimd 拼
  - 用例 golden_tan_sincos 覆盖 tan / sincos_sin / sincos_cos
  - 文档同步 §2 三角行、§1 Rust 行、§4.1 用例数、§4.6 与 README
  - 验证: cargo test -p quant1x-mpr --lib(127)、cargo clippy -D warnings、cargo fmt --check
- feat[rust]:simd 补反三角 asin / acos / atan / atan2
  - 工单：#163
  - asin: f32 双分支; f64 三分支(x < 2^-26 / x > 0.625 / 其余有理逼近)
  - acos: 按 xsimd 先做 sqrt(0.5 - 0.5|x|) 变换再调 asin, 用 pi 与 pi/2 补角
  - atan: kernel_atan 的 pi/2 与 pi/4 分界, 再补符号位
  - atan2: |y/x| 走同一内核, 按 x 的符号补角, 乘 y 的非零符号
  - Float 增加 PI 常量; acos / atan / atan2 用 trait 默认方法
  - 用例 golden_inverse_trig 覆盖四则在 f32 8 批 / f64 16 批
  - 文档同步 §2 反三角行、§1 Rust 行、§4.1 用例数、§4.6 与 README
  - 验证: cargo test -p quant1x-mpr --lib(128)、cargo clippy -D warnings、cargo fmt --check
- feat[rust]:simd 补双曲 sinh / cosh / tanh
  - 工单：#163
  - sinh: |x| < 1 走小参数核, 其余走 exp 组合; 按 xsimd 的整批 any/all 分支选路
  - cosh: exp 组合, x > maxlog - ln2 时改用 (e^(x/2))^2
  - tanh: |x| < 5/8 走小参数核, 其余走 1 - 2/(1+e^(2x))
  - Float 增加 LN2 / MAX_LOG 与 sinh_kernel / tanh_kernel, cosh 用 trait 默认方法
  - 用例 golden_hyperbolic 覆盖三则在 f32 8 批 / f64 16 批
  - 文档同步 §2 双曲行、§1 Rust 行、§4.1 用例数、§4.6 与 README
  - 验证: cargo test -p quant1x-mpr --lib(129)、cargo clippy -D warnings、cargo fmt --check
- feat[rust]:simd 补反双曲 asinh / acosh / atanh
  - 工单：#163
  - asinh: f32 走 |x| < 0.5 的小参数核 + hypot 拼接, f64 走 log1p 路径
  - acosh: 超过 2^23 / 2^52 时用 log1p(a) + ln2, 否则 log1p(x + sqrt(2x + x^2))
  - atanh: |x| < 0.5 时 log1p(2x), 否则 log1p(2x/(1-x)); 乘 0.5 再补符号
  - Float 增加 ONE_OSQRT / ONE_OTWO 与三个 *_batch 方法
  - 用例 golden_inverse_hyperbolic 覆盖三则在 f32 8 批 / f64 16 批
  - 文档同步 §2 双曲行、§1 Rust 行、§4.1 用例数、§4.6 与 README
  - 验证: cargo test -p quant1x-mpr --lib(130)、cargo clippy -D warnings、cargo fmt --check
- feat[rust]:simd 补误差函数 erf / erfc
  - 工单：#163
  - erf: f32 分 x < 2/3 两支; f64 分 0.65 / 2.2 三支, 用 erf1 / erfc2 / erfc3
  - erfc: f32 分 3x < 2; f64 同样三支, +inf 归零、负端用 2 - r
  - 六个多项式按生成器舍入后的位模式写死, f64 的 erfc2 / erfc3 是有理式
  - Float 增加 erf / erfc 两个方法
  - 用例 golden_erf 覆盖两则在 f32 8 批 / f64 16 批
  - 文档同步 §2 误差行、§1 Rust 行、§4.1 用例数、§4.6 与 README
  - 验证: cargo test -p quant1x-mpr --lib(131)、cargo clippy -D warnings、cargo fmt --check
- feat[rust]:simd 补 lgamma
  - 工单：#163
  - lgamma 按 xsimd 的 common 实现逐支移植: 非正整数与 -inf -> NaN, +inf -> +inf
  - 小参数用 gammalnB / gammalnC / gammaln2 (f32) 与 gammaln1 / gammalnA (f64) 的有理逼近
  - 负参数走 sin_pi 反射式; f64 的 x < -34 走大负参数分支
  - sin_pi 复用 sin_eval / cos_eval 与符号位, 供后续 tgamma 复用
  - 用例 golden_lgamma: f32 8 批; f64 按生成器的 safe 判定取 13 批
  - 文档同步 §2 伽马行、§1 Rust 行、§4.1 用例数、§4.6 与 README
  - 验证: cargo test -p quant1x-mpr --lib(132)、cargo clippy -D warnings、cargo fmt --check
- feat[rust]:simd 补 tgamma
  - 工单：#163
  - tgamma: x < -33 走 stirling + sin_pi 的反射式, 按 floor(x/2) 的奇偶定符号
  - 其余走归约循环 + tgamma_kernel; x >= split 时用 (e^(-x/2))^2 的变形避免上溢
  - 边界: x == 0 用 copysign(inf, x); 非正整数与 NaN 给全 1 位 NaN; 超阈值给 +inf
  - 用例 golden_tgamma 按生成器的 |x| > 10000 整批跳过规则取参考行
  - 文档同步 §2 伽马行、§1 Rust 行、§4.1 用例数、§4.6 与 README
  - 验证: cargo test -p quant1x-mpr --lib(133)、cargo clippy -D warnings、cargo fmt --check
- feat[rust]:simd 整数批次起步与 Scalar 契约
  - 工单：#163
  - 新增 Scalar trait(ZERO/ONE、add/sub/mul/div/negate/abs/reduce_add), Float 继承它
  - 整数按二进制补码回绕, div 向零截断; Scalar 覆盖 f32/f64 与 i8-i64/u8-u64
  - 算术入口的约束从 Float 放宽为 Scalar: add/sub/mul/div/min/max/incr/decr/neg/abs/四个归约
  - 归约补 reduce_tree_add, 整数与 f64 共用; f32 仍走先并半、4 lane 相邻两两
  - 用例 golden_int32: i32/u32 各 64 个标量, 覆盖算术、最值、自增自减与四个归约
  - 文档同步 §1、§2 四行、§4.1 用例数、§4.6 与 README
  - 验证: cargo test -p quant1x-mpr --lib(134)、cargo clippy -D warnings、cargo fmt --check
- feat[rust]:simd 补整数移位、旋转与 popcount
  - 工单：#163
  - Int: Scalar 契约: BITS、shl/shr(有符号算术右移)、rotl/rotr/popcount, 覆盖 i8-i64 与 u8-u64
  - 公开 shl/shr/shl_var/shr_var/rotl/rotr/popcount
  - clip 的约束从 Float 放宽到 Scalar
  - 用例 golden_int_bits 覆盖 i32/u32 的 shl3/shr3/rotl3/rotr3/shlv/shrv 与 u32 的 popcount
  - 文档同步 §2 移位行、§1 Rust 行、§4.1 用例数、§4.6 与 README
  - 验证: cargo test -p quant1x-mpr --lib(135)、cargo clippy -D warnings、cargo fmt --check
- feat[rust]:simd 补饱和加减、平均与高低半乘
  - 工单：#163
  - sadd / ssub: 整数走饱和加减, 浮点退化为普通加减
  - avg: 浮点 (a+b)/2; 无符号 (a&b)+((a^b)>>1); 有符号再按符号位补 (a^b)&1
  - avgr: 在 avg 上补最低位做四舍五入
  - mul_hi / mul_lo: 按 128 位宽乘法取高/低半(i8->i16 ... i64->i128)
  - Scalar 增加四个方法; 8 个整数实现改为有符号/无符号两个 macro_rules
  - 用例 golden_int_saturating 覆盖 i32/u32 的 sadd/ssub/avg/avgr/mul_hi/mul_lo
  - 文档同步 §2 饱和行、§1 Rust 行、§4.1 用例数、§4.6 与 README
  - 验证: cargo test -p quant1x-mpr --lib(136)、cargo clippy -D warnings、cargo fmt --check
- test[rust]:simd 补 i64/u64 用例覆盖
- test[rust]:simd 补 i8/u8/i16/u16 用例覆盖
- feat[rust]:simd 原生核起步, AVX2 覆盖加减乘除
- feat[rust]:simd 原生核补 fma/sqrt/abs
- feat[rust]:simd 原生核补 min/max
- feat[rust]:simd 补齐广播、读写、转换、洗牌与杂项 API
  - 工单：#163
  - splat / broadcast, load / store(含 aligned / unaligned 别名)
  - all / any / none / count, countl_* / countr_*
  - swizzle(索引按 lane 数取模)、rotate_left / rotate_right 对拍 golden
  - batch_cast / bitwise_cast / to_int / to_float, 转换语义按 xsimd 的边界规则
  - transpose、zip_hi / zip_lo、slide_left / slide_right、compress / expand
  - get / insert / is_even / is_odd / rem / infinity
  - rsqrt_approx / reciprocal_approx(AVX2 近似, 其余退回精确)与 dot / sum_squares / norm
  - 用例新增 misc_api、slides、casts_and_bitcasts、golden_swizzle、golden_conversions、dot_and_approx
  - 验证: 默认与 AVX2 两种构建 cargo test(152)、clippy -D warnings、fmt --check
- docs[simd]:点积与范数补记 Rust 列
- feat[go]:simd 补 f32 三角与 fdlibm 归约
  - 工单：#163
  - simd_trig.go: rem_pio2 的 fdlibm 内核与三张表, 归约按 xsimd 的整批分支
  - SinF32 / CosF32: 象限选择、sin/cos 多项式与符号位照 xsimd; 尾部走单 lane 同逻辑
  - 用例 TestTrigBatchF32 用同一语料对拍 sin/cos f32 的参考值;
    TestTrigF32AgainstLibm 再用 4096 个抽样点与 libm 对照并覆盖大参数分支
  - 文档同步 §2 三角行、§4.1 用例数、§4.6 对拍清单、§5 与 README
  - 验证: GOAMD64=v3/v1 go test、go vet、coverage 95.4%、arm64 交叉编译
- feat[go]:simd 补 f64 三角与 tan/sincos
  - 工单：#163
  - 补 f64 的 sin/cos: 同一 rem_pio2, 换 f64 多项式与 4 lane 批次
  - TanF32/TanF64: tancot 多项式与 swap 象限取倒数
  - SincosF32/SincosF64: 一次调用给出正弦与余弦
  - 用例 TestTrigBatchF64 与 TestTanSincosBatch 对拍参考值
  - 文档同步 §2 三角行、§4.1 用例数、§4.6、§5 与 README
  - 验证: GOAMD64=v3/v1 go test(29)、go vet、coverage 95.5%、arm64 交叉编译
- feat[go]:simd 补反三角 asin/acos/atan/atan2
  - 工单：#163
  - asin: f32 双分支, f64 三分支; acos 由 asin 变换并补 pi / pi/2
  - atan: kernelAtan 的 pi/2 与 pi/4 分界, 再补符号位; atan2 用 |y/x| 与 signnz 组合
  - 用例 TestInverseTrigBatch 对拍四则的 f32 8 批与 f64 16 批
  - 文档同步 §2 反三角行、§4.1 用例数、§4.6、§5 与 README
  - 验证: GOAMD64=v3/v1 go test(30)、go vet、coverage 95.9%、arm64 交叉编译
- feat[go]:simd 补双曲、反双曲与 erf/erfc
  - 工单：#163
  - sinh/cosh/tanh: 整批 any/all 分支, 小参数多项式与大参数 exp 组合
  - asinh/acosh/atanh: 移植 log1p(f32/f64), 按分支拼接 hypot 与反射式
  - erf/erfc: erf1 / erfc2 / erfc3 的六个多项式, 分支阈值照 xsimd
  - 用例 TestHyperbolicBatch、TestInverseHyperbolicBatch、TestErfBatch 对拍整批参考值
  - 文档同步 §2 双曲/误差行、§4.1 用例数、§4.6、§5 与 README
  - 验证: GOAMD64=v3/v1 go test(33)、go vet、coverage 96.1%、arm64 交叉编译
- feat[go]:simd 补 tgamma / lgamma
  - 工单：#163
  - 移植 sin_pi、gammalnB/C/2(f32)、gammaln1/A(f64) 与 stirling、tgamma_kernel
  - 非正整数与 -inf 给 NaN, +inf 给 +inf; 大负参数走反射式
  - 用例 TestGammaBatch 按生成器的跳过规则对拍; 另加 TestGammaAgainstLibm 抽样对照
  - 修 GOAMD64=v3 下 a*b+c 被融合成 FMA 的 1 ulp 偏差(对数与伽马的组合式)
  - 文档同步 §2 伽马行、§4.1 用例数、§4.6、§5 与 README
  - 验证: GOAMD64=v3/v1 go test(35)、go vet、coverage 95.4%、arm64 交叉编译
- feat[rust]:simd 原生核补 reduce_add 与 swizzle
  - 工单：#163
  - reduce_add: f32 用 extract + hadd 复现「先并半、4 lane 相邻两两」, f64 用对半树
  - swizzle: f32 用 vpermps; f64 无 qword 变址 permute, 把索引展开成 32 位对复用 vpermps
  - Scalar 增加 swizzle_batch 默认方法, f32/f64 在原生宽度上覆盖
  - 两种构建下 golden_reduce_* 与 golden_swizzle 均逐位一致
  - 文档同步 §1 Rust 行与 §5 TODO
  - 验证: 默认与 AVX2 两种构建 cargo test(152)、clippy -D warnings、fmt --check
- perf[go]:simd 三角去掉逐批分配并补基准
  - 工单：#163
  - Sin/Cos/Tan/Sincos 的 f32/f64 把 scratch 提到每次调用分配一次, 不再逐 8/4 lane 分配
  - 基准: SinF32 约 23.7 µs 对 34.4 µs(1.5×); SinF64 25.9 µs 对 9.9 µs(比 math.Sin 慢 2.6×)
  - 文档补 §4.5 的三角基线与 §5 的「Go 三角汇编核」待办
  - 验证: GOAMD64=v3/v1 go test(35)、go vet、gofmt
- perf[go]:simd 三角 f32 求值走 AVX2 汇编核
  - 工单：#163
  - sinEvalBlockF32 / cosEvalBlockF32: 批量多项式、象限选择与符号位在一条核里完成
  - 归约仍由 Go 按整批分支决策, 汇编只处理所选分支的求值; v1 与 arm64 回落标量版本
  - 基准: SinF32 约 8.0 µs 对 math.Sin 25 µs(约 3×), 此前纯 Go 为 23.7 µs
  - 文档同步 §4.5 的三角基线与 §5 的剩余项
  - 验证: GOAMD64=v3/v1 go test(35)、go vet、coverage 94.5%、arm64 交叉编译
- perf[go]:simd 三角 f64 求值走 AVX2 核
  - 工单：#163
  - sinEvalBlockF64 / cosEvalBlockF64: pd 版本的批量多项式、象限选择与符号位
  - 修 f64 的 cos 多项式: 应使用 1 - y*z, 不是 f32 的 1 + fma(z,-0.5,(y*z)*z)
  - 用例补 TestTrigF64AgainstLibm, 覆盖 1e300 与随机指数量级
  - 基准: SinF64 约 14.2 µs 对 math.Sin 7.3 µs(仍慢约 2×)
  - 文档同步 §4.5 基线与 §5 剩余项
  - 验证: GOAMD64=v3/v1 go test(36)、go vet、coverage 94.5%、arm64 交叉编译
- perf[go]:simd 三角 tan 求值走 AVX2 核
  - 工单：#163
  - tanEvalBlockF32 / tanEvalBlockF64: tancot 多项式、象限取倒数与符号位
  - f32 的乘法分组按 xsimd 的 fma(y, zz*z, z), 避免 (y*zz)*z 的额外舍入
  - f64 的分母按 horner1 处理, 最内层是 zz + c3 而不是 c3
  - 文档同步 §4.5 与 §5
  - 验证: GOAMD64=v3/v1 go test(36)、go vet、coverage 94.5%、arm64 交叉编译
- perf[go]:simd f64 归约核与整段求值
  - 工单：#163
  - trig20PiF64 / trigMediumF64: 把 20pi 与 mediumpi 两个分支的归约搬进 AVX2
  - Sin/Cos/Tan/Sincos 的 f64 改为归约按 4 lane 批、求值一次调用覆盖整个 head
  - 实测 SinF64 仍在 14-15 µs, 瓶颈是 Go 侧逐块归约与分支扫描, 继续提速需整批分支也进汇编
  - 文档: §4.5 更新结论, §4.2 覆盖率改按 v1 统计并注明原因
  - 验证: GOAMD64=v3/v1 go test(36)、go vet、arm64 交叉编译
- docs[simd]:收口模块文档的现状描述
  - 工单：#163
  - simd.md §1：去掉「三角与伽马待补」「Rust 侧起步」，Rust 行状态改为已落地，Go 行补超越函数与剩余缺口
  - simd.md §2：删掉重复的「伽马函数 未落地」与「近似倒数」两行，内容并入对应行；归约行改「Go 缺 reduce_min / reduce_max」
  - simd.md §2.1：补 Rust 原生核列，拆出三角 / 反三角 / 双曲 / 误差 / 伽马的指令行，注明三种实现都按编译期目标特性选核
  - simd.md §4.1：Go 用例 27→36 并注明两个测试文件，§4.4 的 zig fmt 覆盖整个目录
  - simd.md §5：拆出 Go 语义缺口与 arm64 阻塞项，运行时派发改成三种实现对等描述
  - README：Go / Rust 的文件职责与构建命令补齐
  - simd.rs 模块注释：去掉「只有通用实现、原生核待补」
  - 验证：GOAMD64=v3/v1 go test(36)、coverage 91.7%、go vet/gofmt、cargo test 默认与 AVX2 两种构建(54)、clippy -D warnings、cargo fmt --check、zig build test(16)、zig fmt --check
- feat[go]:simd 补齐 exp10/expm1/log1p/cbrt/round 与最值归约
  - 工单：#163
  - Exp10 / Expm1 / Log1p / Cbrt / Round 的 f32、f64 按 xsimd 的 common 算式逐式移植
  - 凡是 a*b+c 的位置都拆成「单次舍入的乘积 + 加」, 避免 GOAMD64=v3 把两步融合成 FMA 而差 1 ulp
  - ReduceMin / ReduceMax 的 f32、f64: 整批按 lane 取 min/max, 再走 min(高半, 低半) 的对半树, 尾部顺序折叠, 空切片返回 ±Inf
  - 参考值生成器补 dump_go_math_extra 与 dump_go_reduce, 追加 640 行一元结果与 48 行归约结果; 原 2816 行逐字节不变
  - 用例: TestMathGolden 扩到 14 种一元运算, 新增 TestReduceMinMaxGolden / TestReduceMinMaxEdges / TestExpFamilyAgainstLibm, Go 用例 36→39
  - 文档: simd.md 的 §1 / §2 / §2.1 / §4.1 / §4.2 / §4.6 / §5 与 README 同步; §4.4 注明 C++ 文件尚未按 .clang-format 重排
  - 验证: GOAMD64=v3/v1 go test(39)、coverage 91.9%、go vet/gofmt、GOARCH=arm64 交叉编译、cargo test(54)、zig build test(16)
- perf[go]:simd 三角归约搬进 AVX2 汇编
  - 工单：#163
  - 新增 trigReduceBlockF32 / trigReduceBlockF64: 一批一次调用完成取绝对值、整批分支判定与 ≤π/4 / ≤π/2 / ≤20π 的象限与主值
  - 超出 20π 返回 1, 由 Go 侧沿用 mediumpi / fdlibm 分支; 非 AVX2 构建由标量兜底给出同语义
  - Sin / Cos / Tan / Sincos 的 head 循环改用 reduceBlockF32 / reduceBlockF64, 不再逐 lane 调 math.Abs 与 allLE
  - 基准(1024 元素): SinF32 8.0→4.5 µs(对 math.Sin 5.2×), SinF64 14–15→8.5 µs(对 math.Sin 6.0 µs)
  - 文档同步 §1 / §2.1 / §4.5 / §5
  - 验证: GOAMD64=v3/v1 go test(39)、go vet/gofmt、GOARCH=arm64 交叉编译、coverage 91.9%
- fix[go]:simd 标量算式显式阻断 arm64 的 FMA 融合
  - 工单：#163
  - arm64 上 Go 会把 a + b*c 自动融合成 FMADDD / FMSUBD, 与 xsimd 的两步舍入差 1 ulp; 用 math.FMA(x, y, 0) 把乘积固定成单独一步
  - 涉及 exp2 f64 的归约、log / log2 / log10 / log1p 的 hfsq、log 的 t1 / t2、cos 多项式、erf 的 1 - x*y 与 log1p 的常数项
  - 新增 hfsqF32 / hfsqF64 承载「半个平方」的写法
  - amd64 结果不变(GOAMD64=v3 / v1 全量用例通过); arm64 在 qemu 下由 6 个用例失败变为全部通过
  - 验证: GOAMD64=v3/v1 go test(39)、go vet、gofmt、GOARCH=arm64 + qemu-aarch64 全量用例
- feat[go]:simd arm64 NEON 核
  - 工单：#163
  - 新增 simd_arm64.s / simd_arm64.go: f32 / f64 的加减乘除、FMA、开方、绝对值、取负、最值与 reduce_add
  - min / max 用 FCMGT + BSL 拼出 xsimd 的「NaN 或相等取第一个参数」, 不用 FMIN / FMAX
  - reduce_add 复现 xsimd 的归约顺序: f32 先用 VEXT 换到相邻对再 VFADDP, f64 两段 VFADD 后 VFADDP
  - 上述标量兜底从 simd_generic.go 移到 simd_scalar.go(build tag !amd64.v3 && !arm64), simd_generic.go 只留其余部分
  - 文档: simd.md 的 §1 / §2 / §2.1 / §4.1 / §4.4 / §5 与 README 同步
  - 验证: GOARCH=arm64 + qemu-aarch64 全量用例通过; GOAMD64=v3/v1 go test(39)、go vet、gofmt、coverage 91.9%
- feat[go]:simd arm64 整数 NEON 核
  - 工单：#163
  - simd_arm64.s 补 50 个整数核: 8/16/32/64 位的加减, 16/32 位乘法, 各宽度最值, 取负, 有符号绝对值, 32 位截断
  - 有符号最值用 VCMGT + VBIT, 64 位无符号用 VCMHI + VBIT; 32 位无符号与截断用 VUMIN / VUMAX
  - 50 个标量兜底从 simd_generic.go 移到 simd_scalar.go(与上一轮的浮点核同一归属)
  - 文档: simd.md §1 / §2 / §5 与 README 同步
  - 验证: GOARCH=arm64 + qemu-aarch64 全量用例通过; GOAMD64=v3/v1 go test(39)、go vet、gofmt、coverage 91.9%、386 / darwin-arm64 交叉构建
- feat[go]:simd arm64 比较、选择与转换的 NEON 核
  - 工单：#163
  - simd_arm64.s 补 18 个核: 六个比较谓词(f32 / f64)、SelectF32 / SelectF64、ToInt32 / ToFloat32 / WidenF32 / NarrowF64
  - 比较用 VFCMEQ / VFCMGT / VFCMGE, NE 用 VCMEQ 生成的全 1 掩码异或取反; 结果按 lane 写全 1 / 0
  - Select 只认掩码最高位: 先 VSSHR 到全 1 再 VBIT, 与 vblendvps 的语义一致
  - ToInt32 用 FCVTZS 后修正越界: ARM 对正向溢出饱和到 INT_MAX, 这里统一改成 xsimd 的 INT_MIN
  - 18 个标量兜底从 simd_generic.go 移到 simd_scalar.go
  - 文档: simd.md §1 / §2 / §5 与 README 同步
  - 验证: GOARCH=arm64 + qemu-aarch64 全量用例通过; GOAMD64=v3/v1 go test(39)、go vet、gofmt、386 / darwin-arm64 交叉构建
- feat[go]:simd arm64 浮点截断 NEON 核，洗牌暂留标量
  - 工单：#163
  - simd_arm64.s 补 clipF32 / clipF64: 两次 VFCMGT + VBIT 拼出 min(hi, max(a, lo))
  - 洗牌的 VTBL 版本在本机 qemu 上对所有索引都返回表首元素, 索引向量与表寄存器都用中间值核对过;
    先放到 simd_arm64_scalar.go 用标量实现保证语义, NEON 版本待真机复核
  - swizzleF32 / clipF32 / clipF64 的标量兜底从 simd_generic.go 移到 simd_scalar.go
  - 文档: simd.md 的 §2 / §5 与 README 同步
  - 验证: GOARCH=arm64 + qemu-aarch64 全量用例通过; GOAMD64=v3/v1 go test(39)、go vet、gofmt、386 / darwin-arm64 交叉构建
- feat[go]:simd arm64 洗牌走 NEON
  - 工单：#163
  - 上一轮的 VTBL 版本失败是索引构造错误: 4*idx 只写进了每个 32 位 lane 的最低字节, 高三个字节为 0,
    加 [0,1,2,3] 后得到 [4i,1,2,3] 而不是 [4i,4i+1,4i+2,4i+3]; 那串索引刚好查出 10.0, 被误判成 qemu 问题
  - 修法: 先 VMUL 0x01010101 把低字节复制到四个字节, 再 VSHL 2 得到 4*idx, 最后 VADD 字节偏移
  - 每批 8 lane 用两条 VTBL, 表为 32 字节的两个 q 寄存器
  - 删掉临时的 simd_arm64_scalar.go(标量洗牌), arm64 的 Swizzle 与整批旋转都走 NEON
  - 文档: simd.md §2 / §5 与 README 同步, arm64 只剩超越函数是标量
  - 验证: GOARCH=arm64 + qemu-aarch64 全量用例通过; GOAMD64=v3/v1 go test(39)、go vet、gofmt、386 / darwin-arm64 交叉构建
- feat[go]:simd arm64 exp / exp2 的 NEON 核
  - 工单：#163
  - simd_arm64.s 补 expF32 / expF64 / exp2F32 / exp2F64: 取 k、补偿归约、FMA 多项式、2^k 缩放与上下溢夹取
  - AArch64 的 FMA 目的地同时是加数, 多项式每一步先把系数拷到临时寄存器再 VFMLA, 与 VFMADD213 的写法不同
  - exp / exp2 的标量兜底从 simd_generic.go 移到 simd_scalar.go
  - 文档: simd.md §2 / §5 与 README 同步, arm64 的超越函数还剩 log 系列、三角与伽马
  - 验证: GOARCH=arm64 + qemu-aarch64 全量用例通过; GOAMD64=v3/v1 go test(39)、go vet、gofmt
- feat[go]:simd arm64 log（f32）的 NEON 核
  - 工单：#163
  - simd_arm64.s 补 logF32: 次正规缩放、拆阶码与尾数、s=f/(2+f) 有理逼近、FMA 多项式与特殊值
  - 特殊值按 Go 标量的顺序夹取: a==0 → -inf、a==+inf → a、!(a>=0) → NaN
  - logF32 的标量兜底从 simd_generic.go 移到 simd_scalar.go
  - logF64 的移植在循环里覆盖了常量寄存器(T2C3/T2C2 被当作临时寄存器), 产生 lane 2/3 与 1 ulp 以上的偏差;
    本轮先保持标量, 重写版待下一轮
  - 文档: simd.md §2 / §5 与 README 同步
  - 验证: GOARCH=arm64 + qemu-aarch64 全量用例通过; GOAMD64=v3/v1 go test(39)、go vet、gofmt
- feat[go]:simd arm64 log（f64）的 NEON 核
  - 工单：#163
  - simd_arm64.s 补 logF64: 64 位拆阶码、按 sqrt(2) 归约、s=f/(2+f) 有理逼近与 FMA 多项式
  - 修掉上一轮的内核缺陷: 多项式原先把 T2C3 / T2C2 常量寄存器当临时寄存器, 循环第二趟起系数被覆盖,
    现在常量全部预置在 V10..V29, 循环顶部重载 smallest / scale54 腾出 V8 / V9 作 scratch
  - logF64 的标量兜底从 simd_generic.go 移到 simd_scalar.go
  - 文档: simd.md §2 / §5 与 README 同步
  - 验证: GOARCH=arm64 + qemu-aarch64 全量用例通过; GOAMD64=v3/v1 go test(39)、go vet、gofmt
- feat[go]:simd arm64 log2 的 NEON 核
  - 工单：#163
  - simd_arm64.s 补 log2F32 / log2F64: 与 log 共用归约, 末段换成 hi/lo 补偿的乘 1/ln2
  - f32 用 -hfsq 作 FMA 加数后再加 f, 再 fma(inner, 1/ln2, dk); f64 把 f-hfsq 拆成 hi(高 32 位)/lo 两段补偿
  - log2 的标量兜底从 simd_generic.go 移到 simd_scalar.go
  - 文档: simd.md §2 / §5 与 README 同步
  - 验证: GOARCH=arm64 + qemu-aarch64 全量用例通过; GOAMD64=v3/v1 go test(39)、go vet、gofmt
- feat[go]:simd arm64 log10 的 NEON 核
  - 工单：#163
  - simd_arm64.s 补 log10F32 / log10F64: 归约与 log 共用, 末段把 f-hfsq 拆成 hi/lo 再乘 1/log2(10) 的多段补偿
  - f32 用 fma32 串起 TwoLo / IvLo / IvHi 与 TwoHi 四步; f64 按 amd64 的顺序保持乘积单独舍入, valHi / valLo 两路补偿后与 dk 相加
  - 特殊值: a==0 → -inf、a==+inf → a、!(a>=0) → NaN; 零与全 1 掩码在循环内用 VEOR / VCMEQ 现算, 不占用常量寄存器
  - log10 的标量兜底从 simd_generic.go 移到 simd_scalar.go
  - 文档: simd.md §2 / §5 与 README 同步
  - 验证: GOARCH=arm64 + qemu-aarch64 全量用例通过; GOAMD64=v3/v1 go test(39)、go vet、gofmt
- feat[go]:simd arm64 的 pow 复用 log / exp 核
  - 工单：#163
  - 新增 simd_pow_arm64.go: powF32 / powF64 在 arm64 上按 xsimd 的组合方式实现 —— |base| 走 NEON log、乘指数、再走 NEON exp, 最后逐 lane 修正特殊值
  - 两步与逐标量实现完全同序, 结果与 golden 逐位一致; 没有写单支融合汇编, 省掉一份 log+exp 的常量表
  - 抽出 powFixF32 / powFixF64 承载单位元、正零底数与负底数的奇偶/非整数指数规则, 供标量与 arm64 共用
  - powF32 / powF64 的标量兜底从 simd_generic.go 移到 simd_scalar.go
  - 文档: simd.md §2 / §5 与 README 同步
  - 验证: GOARCH=arm64 + qemu-aarch64 全量用例通过; GOAMD64=v3/v1 go test(39)、go vet、gofmt
- feat[go]:simd arm64 sin / cos 的 f32 求值核
  - 工单：#163
  - simd_arm64.s 补 sinEvalBlockF32 / cosEvalBlockF32: 3 项 Horner 多项式、象限选择与符号处理
  - 新增 nativeTrig 常量区分「f32 三角求值走本架构汇编」: amd64 / arm64 为 true, 其它为 false;
    simd_trig.go 的 sin / cos 块改用它, f64 与 tan 仍按 avx2Build 走各自路径
  - sin / cos 的 f32 标量兜底从 simd_generic.go 移到 simd_scalar.go
  - 文档: simd.md §2 / §5 与 README 同步
  - 验证: GOARCH=arm64 + qemu-aarch64 全量用例通过; GOAMD64=v3/v1 go test(39)、go vet、gofmt
- feat[go]:simd arm64 三角求值核补齐 f64 与 tan
  - 工单：#163
  - simd_arm64.s 补 sinEvalBlockF64 / cosEvalBlockF64: 6 项 sin 与 7 项 cos 的 Horner, 象限选择与符号同 amd64
  - simd_arm64.s 补 tanEvalBlockF32: tan 有理式 + 象限取倒数(-1/y) 与符号
  - simd_trig.go 的 f64 sin/cos 与 tan 块改用 nativeTrig, 与 f32 sin/cos 一致
  - 两个 f64 求值核与 tan f32 的标量兜底从 simd_generic.go 移到 simd_scalar.go
  - 文档: simd.md §2 / §5 与 README 同步
  - 验证: GOARCH=arm64 + qemu-aarch64 全量用例通过; GOAMD64=v3/v1 go test(39)、go vet、gofmt
- feat[go]:simd arm64 补 tan 的 f64 求值核
  - 工单：#163
  - simd_arm64.s 补 tanEvalBlockF64: num/den 有理式(3 项 / 4 项)、象限取倒数与符号
  - tan 的 f64 块改用 nativeTrig, 至此 arm64 的 sin / cos / tan 求值核(f32 + f64)全部落地
  - tanEvalBlockF64 的标量兜底从 simd_generic.go 移到 simd_scalar.go
  - 文档: simd.md §2 / §5 与 README 同步
  - 验证: GOARCH=arm64 + qemu-aarch64 全量用例通过; GOAMD64=v3/v1 go test(39)、go vet、gofmt
- feat[go]:simd arm64 三角 f32 的整批归约核
  - 工单：#163
  - simd_arm64.s 补 trigReduceBlockF32: 一批 8 lane 一次完成 abs、8 lane 最大值判分支与 ≤20π 的象限/主值
  - 象限号走整数路径(VFCVTZS → &3 → VSCVTF), 避开 VFRINTM 在该场景取不到正确 floor 的问题
  - 分支用 CMPW 比较最大值位型(非负浮点的位序与整数序一致), 省掉标量浮点比较
  - trigReduceBlockF32 的标量兜底从 simd_generic.go 移到 simd_scalar.go
  - 文档: simd.md §2 / §5 与 README 同步
  - 验证: GOARCH=arm64 + qemu-aarch64 全量用例通过; GOAMD64=v3/v1 go test(39)、go vet、gofmt
- feat[go]:simd arm64 三角 f64 的整批归约核
  - 工单：#163
  - simd_arm64.s 补 trigReduceBlockF64: 一批 4 lane(两个 q 寄存器)完成 abs、最大值判分支与 ≤20π 的象限/主值
  - 象限号同样走整数路径(VFCVTZS → &3 → VSCVTF), 分支用 CMP 比较最大值位型
  - 至此 arm64 的三角(求值 + 归约, f32 与 f64)全部走 NEON; 伽马/误差/双曲在 amd64 上也是标量, 无架构差异
  - trigReduceBlockF64 的标量兜底从 simd_generic.go 移到 simd_scalar.go
  - 文档: simd.md §2 / §5 与 README 同步
  - 验证: GOARCH=arm64 + qemu-aarch64 全量用例通过; GOAMD64=v3/v1 go test(39)、go vet、gofmt
- docs[simd]:整理 arm64 覆盖描述并移除已完成的 TODO
  - 工单：#163
  - §2 的 arm64 覆盖段落按能力分组重排, pow 的组合方式单独成句
  - §5 删掉已完成的「Go 的 arm64 超越函数」一行
  - 验证: 三平台用例通过(GOAMD64=v3/v1 各 39、arm64 + qemu 39、cargo 54、zig build test)
- docs[simd]:修正 Zig 加速层的历史 TODO
  - 工单：#163
  - 删掉「三角/反三角/双曲/误差/伽马迁到原生核」的待办: 这些在 simd_generic.zig 里已是 @Vector 代码,
    LLVM 生成的就是同一批 AVX2 / NEON FMA 指令, labs/bench/simd 实测再包一层原生核没有收益
  - §2.1 的表注补上这条结论, 并说明只有 rsqrtApprox / reciprocalApprox 这类必须用特定指令的运算才单列原生核
  - 验证: GOAMD64=v3 go test(39)、arm64 + qemu(39)、git diff --check
- docs[simd]:同步 Go 覆盖率
  - 工单：#163
  - GOAMD64=v1 实测 91.2%(此前记录 91.9%), 更新 §4.2
  - 验证: GOAMD64=v3 / v1 go test -cover、arm64 交叉编译
- feat[go]:simd arm64 补 f32 的 mediumpi 归约核
  - 工单：#163
  - simd_arm64.s 补 trigMediumF32: 2/π 取 fnv、整数象限, 以及 p2/p3 各带一个补偿项的六步归约
  - trigReduceF32 的 medium 分支在 8 lane 批次上改走该核, 其余长度仍按标量
  - 文档: simd.md §2 / §5 与 README 同步; 只剩 >mediumpi 的 fdlibm 分支留在 Go 侧
  - 验证: GOARCH=arm64 + qemu-aarch64 全量用例通过; GOAMD64=v3/v1 go test(39)、go vet、gofmt
- docs[simd]:§5 三项待办经评估后关闭
  - 工单：#163
  - Go 三角超大参数分支: fdlibm rem_pio2 逐 lane 不可向量化, 输入域不出现, 实现已正确
  - Rust 比较/选择与三角原生核: 三角多项式 LLVM 已生成同样的 FMA; 掩码 [bool; N] 的打包抵消收益
  - 运行时派发: 三种实现按编译期目标特性选核; 运行时切换与 GOAMD64 的语义冲突且收益有限
  - §5 由待办表改为决策记录, 模块没有未决项
  - 验证: GOAMD64=v3 go test(39)、git diff --check
- feat[rust]:simd 比较与选择走 AVX2
  - 工单：#163
  - simd_amd64.rs 补 cmp_f32/cmp_f64(谓词 IMM8)与 select_f32/select_f64: 比较用 vcmpps/vcmppd + vmovmsk 展开成 [bool; N], 选择把 bool 字节转成 32/64 位全 1 掩码后走 vblendvps/vblendvpd
  - Scalar 增加 eq_batch/neq_batch/lt_batch/le_batch/gt_batch/ge_batch/select_batch 默认走通用实现, f32/f64 在 N=8/4 时覆盖为原生核; 公开函数改走 trait 方法
  - 注意 Rust 的 bool 是 0x01, 符号扩展后符号位不置位, 需取负换成 0xFFFF_FFFF 再交给 blendv
  - 文档: §5 去掉 Rust 那项, 运行时派发按要求留在 TODO; §1 与 README 的 Rust 原生核清单同步
  - 验证: 默认与 AVX2 两种构建 cargo test(54)、clippy -D warnings、cargo fmt --check
- chore[go]:go.mod 的 go 指令升到 1.27.4
  - 工单：#163
  - 跟随本机工具链 go1.27.4; CONTRIBUTING 的口径是 1.27+, 无需改
  - 验证: go build ./...、GOAMD64=v3/v1 go test ./mpr/simd(39)、go vet ./mpr/simd
- chore:统一各语言清单里的仓库地址到 GitHub 镜像
  - 工单：#163
  - go.mod 的 module 改为 github.com/quant1x/foundations, 同步改 labs/bench/wal 的导入与 mpr/README 的包路径
  - pyproject 的 Homepage、Cargo 的 repository 一并指向 GitHub
  - README 增加「仓库与镜像」: 开发/工单/发布在 Codeberg, GitHub 是定时同步的只读镜像; Go 模块路径取 GitHub 以便 go get 解析
  - 验证: go build/test ./...、cargo test(54)、zig build test 全过
- docs[simd]:§5 恢复运行时派发为待办并记三层路线
  - 工单：#163
  - §2.1 脚注: 编译期选核把 AVX2 + FMA 写成运行要求, 缺扩展的 x86-64 上执行到原生核是非法指令
  - §5 待办: 运行时派发优先级 低→中, 关联 #163; 补能力表 / Python 探测器 / 启动初始化三层路线
  - §5 各语言阻塞: Go 保持 GOAMD64=v1 仍可编入 AVX2 汇编, 缺 CPUID + XGETBV; Rust 改函数级 target_feature; Zig 按表 comptime 分支
  - 验证: git diff --check
- feat[simd]:新增本机能力探测 probe, 输出 JSON 清单
  - 工单：#163
  - mpr/simd/probe.py: 探测 CPU 架构、SIMD 扩展、NUMA 节点数与可见加速器, 输出 JSON 清单, --output 落文件
  - 扩展项: x86 的 sse2/avx/avx2/fma/avx512f, arm64 的 asimd/fp16/dotprod/sve; 取不到记 null, 与确定不支持的 false 分开
  - 探测来源: Linux 取 /proc/cpuinfo 标记(内核已按 OSXSAVE 过滤), Windows 走 IsProcessorFeaturePresent, macOS 走 sysctl; arm64 的 Windows 无稳定接口, 报不支持
  - mpr/simd/__init__.py: 让探测可按 python -m 运行; Python 只承载探测与构建期特化, 不参与向量语义判定
  - probe_test.py: 35 条用例, 覆盖名称归一、cpuinfo 解析、清单形状、渲染稳定性与写盘一致性
  - 文档: simd.md 的 §1/§4.1/§4.4/§5 与 README 的文件表、命令同步
  - 验证: python -m mpr.simd.probe_test、ruff check mpr/simd、pyright mpr/simd/probe*.py、git diff --check
- feat[simd]:探测能力项对齐 Go 的 internal/cpu 清单
  - 工单：#163
  - x86 增补 ssse3 / sse41 / sse42 / f16c / avx512bw / avx512dq / avx512vl / bmi2 / popcnt, 共 14 项
  - arm64 换成 asimd / asimdhp / asimddp / asimdfhm / asimdrdm / jscvt / fcma / sve / sve2 / i8mm / bf16, 与 Linux HWCAP 同名
  - 标记名与能力名不一致的两处由映射表兜住: /proc/cpuinfo 的 sse4_1 / sse4_2, macOS 的 avx1.0
  - Windows 仍只有 IsProcessorFeaturePresent 暴露的 7 项, fma / f16c / avx512bw 一族 / bmi2 / popcnt 记 null, 完整清单留给各语言启动时自取
  - 文档: simd.md §5 记明能力名的来源、密码学类不入表的理由, §4.1 用例数同步 37
  - 验证: python -m mpr.simd.probe_test、ruff check mpr/simd、pyright、git diff --check
- feat[simd]:新增能力表, 探测器按表算内核与降级目标
  - 工单：#163
  - capability.py: FEATURES 列能力名与顺序, DETECTION 列各平台的探测键, TIERS 列分派层与降级目标
  - select_kernel: 按层序挑第一个依赖全为真的内核; null(未知)按不支持处理, 缺 fma 的机器稳定退到 generic
  - probe.py 改为读表, 删掉重复的能力名与标记映射; 清单新增 kernel / fallback 两项
  - capability_test.py: 21 条用例, 覆盖表自身完整(标记齐全、Windows 下标不重复、层依赖可查)与分层回退
  - 文档: simd.md 的 §1 / §4.1 / §5 与 README 的文件表、命令同步
  - 验证: python -m mpr.simd.capability_test、python -m mpr.simd.probe_test(38)、ruff check mpr/simd、pyright、git diff --check
- feat[rust]:simd 改按运行期检测选 AVX2 核
  - 工单：#163
  - simd_amd64.rs 的 28 个核函数标 #[target_feature(enable = "avx2,fma")], 模块改为只按 target_arch 编入
  - simd.rs 的 38 处编译期 cfg 换成 use_avx2() 运行期判定(avx2 + fma), 默认构建不再需要 RUSTFLAGS
  - 缺扩展的机器直接走 simd_generic, 不会执行到未支持指令; arm64 只用到基线 NEON, 不受影响
  - 文档: simd.md 的 §1 / §2.1 脚注 / §4.4 / §5 与 README 同步, 记明 Go / Zig 仍是编译期选核
  - 验证: cargo test -p quant1x-mpr simd(54)、RUSTFLAGS="-C target-feature=+avx2,+fma" 下同套用例、cargo fmt --check、cargo clippy -D warnings、git diff --check
- feat[go]:simd 改按运行期检测选 AVX2 汇编核
  - 工单：#163
  - simd_amd64.s/.go: 133 个核函数改名 *AVX2, 构建标记从 amd64.v3 放宽到 amd64
  - simd_scalar.go / simd_generic.go: Go 实现改名 *Go, 不再按构建排除; arm64 与其它架构由分派层转发
  - 新增 simd_cpu_amd64.go/.s: CPUID 叶 1(OSXSAVE/AVX/FMA) + 叶 7(AVX2) + XGETBV 判定, sync.Once 缓存; simd_cpu_other.go 恒 false
  - 新增 simd_impl_amd64/arm64/other.go: 分派层按 avx2() 选汇编核或 *Go, 由 dispatch_gen.py 生成
  - 三角与用例里的编译期 avx2Build / nativeTrig 改成运行期判定
  - 新增 TestGoFallbackMatchesNative 逐位对拍两边; avx2() 接 debug_no_avx2 开关, 整套用例可强制走 Go 兜底
  - 文档: simd.md 的 §1 / §2.1 / §4.1 / §4.2 / §5 与 README 同步
  - 验证: go test(40) 默认与 debug_no_avx2=1 均通过、GOAMD64=v3 通过、go vet、GOARCH=arm64/riscv64/386 go vet、gofmt -l 空、ruff、pyright
- feat[zig]:simd 补运行期 CPU 能力检测
  - 工单：#163
  - simd_cpu.zig: CPUID 叶 1(OSXSAVE/AVX/FMA) + 叶 7(AVX2) + XGETBV, 无锁一次性初始化
  - simd.zig: 暴露 hostBackend() 与 hostSupportsBackend(), Backend 收敛到 simd_cpu.zig
  - 用例: 新增第 17 条, 核对本机内核取值与编入的内核是否相符
  - 文档: §2.1 脚注 / §4.1 / §5 与 README 同步; Zig 的单二进制多 ISA 仍记为待办, 写明模块层做不到的原因
  - 验证: zig test(17)、zig build test、aarch64-linux 交叉编译、zig fmt --check
- feat[zig]:simd 补双对象路径, AVX2 核单独编译成目标文件
  - 工单：#163
  - simd_avx2_abi.zig: 6 个 f32 核的 C ABI 出口(add/mul/fma/min/rsqrt/reduce_add), 按含 avx2 + fma 的 -mcpu 单独编译
  - simd_avx2.zig: 调用侧的 extern 声明; 需消费方链接目标文件, 未链接即未定义符号, 因此不进公开 API
  - build.zig: 新增 mpr_simd_avx2 目标文件与 mpr_simd_avx2 用例(仅 x86_64); 用例链接它并逐位对拍通用实现, 不支持 AVX2 的机器跳过
  - 文档: §2.1 脚注 / §4.1 / §5 与 README 同步; 待办改为「公开 API 走双对象」并写明限制
  - 验证: zig build test(含双对象用例)、zig build simd-bench、zig fmt --check、git diff --check
- docs[simd]:同步模块文档并把待办收敛到一条
  - 工单：#163
  - §1: 当前位置改写成现状(Go / Rust 运行期选核, Zig 编译期选核 + 双对象), Zig 加速行补双对象指向
  - §4.1: Zig 17 条、双对象 1 条、Go 40 条(arm64 39)与用例说明同步
  - §4.4: Python 补 ruff / pyright, Zig 的 fmt 覆盖 build.zig
  - §4.5 / §4.6: 去掉 GOAMD64=v3 的构建标记(运行期选核后不再需要)
  - §5: 待办收敛为「Zig 公开 API 走双对象」一条; 三层现状压成五条要点, 删除已完成项的阻塞说明
  - README: Go 兜底的措辞, 补 simd_dispatch_test.go 与双对象文件行
  - 验证: ruff check mpr/simd、pyright mpr/simd、git diff --check
- feat[c++]:simd 新增 xsimd 薄封装, 依赖走 Conan
  - 工单：#163
  - conanfile.py: 声明 xsimd/14.3.0
  - CMakeLists: find_package(xsimd) + INTERFACE 库 mpr_simd + 用例 mpr_simd_test
  - simd_xsimd.h: 只做类型别名与转发(splat/load/store、四则、FMA 家族、sqrt/rsqrt/reciprocal/abs、min/max/clip、reduce_add), 语义全在 xsimd
  - simd_xsimd_test.cpp: 12 条用例, 转发结果与标量写法逐位一致
  - 参考值生成器仍用上游检出: 要 -ffp-contract=off 与 clang, MSVC 下缺 xsimd::popcount
  - 文档: simd.md 的 §1/§2/§3/§4.1/§4.4/§4.6 与 README 同步; THIRD-PARTY-NOTICES 由 labs-license-audit cpp 刷新(新增 xsimd 14.3.0)
  - 验证: clang++ 与 MSVC 各编跑一次(12 条通过)、clang-format --dry-run、git diff --check
- feat[c++]:xsimd 改由本仓 Conan 快照提供, 生成器走同一份包
  - 工单：#163
  - third_party/conan/xsimd: 配方 pin 上游 commit 4ed4186e 的源码快照, 版本 14.3.0.4ed4186e
  - conanfile.py: requires xsimd/14.3.0.4ed4186e; Conan Center 的 14.3.0 是上游 tag, 缺本模块依赖的三处修复(有符号旋转 / pow 单位元 / unsigned batch popcount)
  - CMakeLists: mpr_simd 链 xsimd::xsimd; 新增 mpr_simd_ref 目标(EXCLUDE_FROM_ALL), 参数对齐 xsimd 的 AVX2 + FMA 构建(/arch:AVX2 /fp:precise 或 -mavx2 -mfma -ffp-contract=off)
  - simd_xsimd_ref.cpp: 标量 popcount 改走 xsimd::detail::popcount, 输出格式不变
  - 文档: §1 / §3 / §4.6 与 README 同步, 去掉 $XSIMD_ROOT; THIRD-PARTY-NOTICES 刷新为 14.3.0.4ed4186e
  - 验证: conan create 与 conan graph info 通过; 用 Conan 包头文件 + clang++ 生成的参考值与仓库逐字节一致; MSVC 下 simd_xsimd_test 12 条通过; git diff --check
- feat[zig]:simd 公开 API 接双对象函数表
  - 工单：#163
  - simd_abi.zig: 函数表类型(add/mul/fma/min/rsqrt/reduce_add 的 f32 8 lane 核)
  - simd.zig: setAbi/abiActive/abiCovers; 六个入口查到表且本机支持 AVX2 时走目标文件, 否则回落通用实现; 模块不引用外部符号, 未链接对象也不会链接失败
  - lanes(): x86_64 上固定 AVX2 宽度(f32 8 / f64 4), 基线构建也用这组宽度, 运行期换核不改对外类型
  - simd_avx2_abi.zig: 导出 simd_avx2_abi() 函数表; simd_avx2.zig 增加 install()
  - 用例: 注入函数表后核对六个公开入口与通用实现一致, 并断言 abiCovers
  - 文档: §2 批次宽度、§5 待办清零、§4.1 双对象用例数(2) 与 README 同步
  - 验证: zig build test 与 zig build test -Dcpu=baseline 均通过(后者走函数表路径)、zig fmt --check、git diff --check
- docs[simd]:TODO 清零, 选核说明移入功能表
  - 工单：#163
  - §2 新增 2.2 能力表、探测与选核, 把能力表/探测器/Rust/Go/Zig 的选核方式列成表
  - Go 三角超大参数分支归入 §2 统一口径
  - §5 只留「无未决项」, 引用改到 §2.2
- docs[repo]:工单记录落 docs/issues, 新增 export 子命令
  - 工单：#166
  - panshi/tool/git/issue/export.py: 工单导出(属性/正文/全部评论), 幂等; 评论按 id 去重并在不满一页时收尾; 429 退避重试; 去掉正文里的 BOM
  - CLI 新增 export 子命令: --index 单张(并刷新索引), 省略即全量
  - docs/issues: 从 #1 起 166 张工单全量补齐, README 带说明与索引
  - 规范: CONTRIBUTING §3.5/§8.1 划清 temp 与 docs/issues 的边界并加入导出步骤; AGENTS 的规则、命令表与自检同步; docs/README 增索引
  - 验证: export_test 7 条通过, 全量导出连跑两次字节一致, pre-commit 文本校验通过
- docs[repo]:#166 收尾, 同步工单文件与索引
  - 工单：#166
  - 0166.md 补上落地评论并把状态改为 closed, README 索引同步
- docs[repo]:工单文件名不补零, 直接用编号
  - 工单：#166
  - export._filename: 去掉四位补零, 编号原样拼 .md; 编号是托管方给的不透明字符串, 补零等于假设上限, 超过一万就撞名
  - 现有 166 个文件按新规则改名, README 索引同步
  - export_test: 用例改为核对不补零与五位数编号
- fix[tools]:show 打印工单评论
  - 工单：#167
  - _cmd_show 取全部评论并交给 _print_issue, 在正文之后打印 评论（N）: 序号 / 时间 / 作者 / 正文
  - export: _comments / _author 改为公开的 comments_of / author_of, 供 show 复用
  - 用例: 新增 show 带评论的用例, 原有 show 用例补 list_comments mock
  - 文档: 工具 README 的 show 描述与导出命令
  - 验证: issue_test 37 条、export_test 7 条通过
- docs[repo]:#167 收尾, 同步工单文件与索引
  - 工单：#167
  - 167.md 补上落地评论并改为 closed, README 索引同步
- release version 0.2.87

## [0.2.86] - 2026-12-01
### Changed
- refactor[multi]:labs/bench 按被测对象分目录, WAL 基准移入 wal
  - 工单：#159
  - `labs/bench/wal/`：四份提交 / checkpoint harness 与负载、命令、结果说明整体移入
  - `labs/bench/README.md` 索引补 wal 一行；`labs/README.md` 的 bench 说明同步
  - 跟随改路径：`build.zig` 的 Zig 源码、根 `CMakeLists.txt` 的 C++ 源、Cargo bench 目标
    （从 `panshi` 移到 `labs`，`panshi` 作 dev-dependency）、`panshi/wal/wal.md` §4.5 与
    `panshi/wal/README.md` 的链接与命令
  - 验证：`zig build wal-bench -Doptimize=ReleaseFast`、`cargo bench -p labs --bench wal_bench`、
    `go test -run=NONE -bench=NONE ./labs/bench/wal/` 与 `go vet` 通过；C++ 仅改源路径，本机未编译
- feat[python]:新增多语言性能采集与 PGO 工具
  - 工单：160
  - 新增 panshi/tool/profile：火焰图支持 folded/perf/pprof/ETW/JFR，采集支持 perf/ETW/JFR，PGO 支持 Rust/C++(clang/GCC/MSVC)/Go/Java(GraalVM)
  - 新增 labs-profile 入口，含 pgo detect 与 --toolchain auto 工具链判断
  - 验证：python -m panshi.tool.profile.*_test、python -m panshi.tool.version_test 通过
- docs[python]:完善 labs-git-issue 的 host/repo/token 默认值说明
  - 工单：161
  - 顶层 --help 列出 host/repo/token 默认链，子命令提示全局参数位置
  - README 增加默认值一览，修正 .env 查找顺序与 labs-git-pr 同类说明
  - 验证：python -m panshi.tool.git.issue.issue_test、python -m panshi.tool.git.pr.pr_test、python -m panshi.tool.version_test 通过
- release version 0.2.86

## [0.2.85] - 2026-12-01
### Changed
- feat[python,rust]:新增 slab 内存池
  - 工单：#153
  - 变更概述：新增 SlabPool，覆盖页切分、2 的幂槽位分级、大对象连续整页、空闲页段合并、整池释放与统计快照；分配以字节偏移返回，Python 用 bytearray 模拟、Rust 用 Vec<u8>，同一串操作两侧得到同一组偏移
  - 文件范围：mpr/base/slab.py、slab_test.py、slab.rs、slab.md，以及 mpr/base/{mod.rs,README.md,_api.py} 与 mpr/README.md 的索引更新
  - 语义一致：10 条同名用例两侧逐条对齐；固定样本的偏移序列 0 / 8 / 4096 / 8192 / 12288 / 16384 / 20480，释放后复用 0 与 28672，末态 pages_free=7、bytes_used=22584 完全一致
  - 其他说明：池内不加锁，单线程语义，并发由调用方加锁；C++ / Go / Zig 未落地，文档留列留行并在 §5 登记；mpr.base.SlabPool 已可按需导入
  - 验证：Python 10 项；Rust 10 项（mpr 全量 108 项）；ruff / pyright / cargo clippy -D warnings / rustfmt --check 干净；3 万步随机分配释放压测无重叠、结束后页全回收
- feat[zig,python]:slab_mt 改为每线程堆并新增 mimalloc 对比基准
  - 工单：#154
  - 变更概述：slab_mt 重写为每线程堆 + 页内自由链 + 页级远程释放链 + 空页回收；快路径不再有全局自由链、位图与原子操作；大对象仍走 buddy；C ABI 改为 heap 句柄，Python 绑定用 threading.local 隐藏线程堆；新增 labs/bench 与 mimalloc 原生对比
  - 文件范围：mpr/base/slab_mt.{zig,py} 与两侧用例、slab_mt.md、mpr/base/{README.md,_api.py}、mpr/README.md、build.zig、labs/bench/**、labs/README.md
  - 语义一致：Zig 与 Python 跑同一组用例（10 / 12 项），固定样本偏移 0 / 8 / 4096 / 8192 / 12288 / 16384 / 24576、末态 pages_free=9、bytes_used=14400 一致；跨线程释放、空页回收与线程堆上限单独覆盖
  - 其他说明：重复释放不再检测（快路径不写占用位图）；线程堆上限默认 64；大对象与批量页仍走全局 buddy，已登记后续 TODO
  - 验证：zig build test 23/23 步（slab_mt 10/10）；Python 12 项；既有 slab_test 10 项不回退；zig fmt / ruff / pyright 干净；基准见 labs/bench/README.md
- perf[zig,python]:slab_mt 大对象线程本地缓存与 64 KiB 默认页
  - 工单：#154
  - 变更概述：大对象按阶缓存在线程堆里，分配/释放只动本地链，缓存空/满才走全局 buddy；默认页从 4096 改为 65536，8 KiB 及以下改走槽位；基准 C++ harness 的挡优化指针改为 thread_local，消除所有线程写同一缓存行
  - 文件范围：mpr/base/slab_mt.{zig,py} 与两侧用例、slab_mt.md、labs/bench/README.md、labs/bench/mimalloc/bench.cpp
  - 语义一致：Zig 11 项、Python 13 项通过；固定样本（显式 page_size=4096）的偏移序列与末态统计不变，另加默认页 64 KiB 的用例
  - 其他说明：8 KiB 从 39.1 ns 降到 14.6 ns（本地大对象缓存），64 KiB 页后 5.8 ns；batch 从 46.8 ns 降到 6.4 ns；mimalloc 的线程数原先被共享 volatile 指针压住（#136 T2/T3），修复后同样伸缩
  - 验证：zig build test 23/23 步（slab_mt 11/11）；Python 13 项；既有 slab_test 10 项不回退；zig fmt / ruff / pyright 干净
- feat[multi]:新增 C11 版 slab_mt 并优化热路径除法
  - 工单：#154
  - 变更概述：新增 C11 版 slab_mt（每线程堆、页内自由链、页级远程释放、按阶大对象缓存、buddy，接口与 Zig 的 C ABI 同名）与 C 用例；Zig 与 C 的分配/释放热路径把 offset / page_size 的运行时除法改为缓存的 page_shift 移位与掩码；新增 labs/bench/slab_c 原生 CMake 基准，跑 C11 / Zig / mimalloc 三方对比
  - 文件范围：mpr/base/slab_mt.{c,h}、slab_mt_test.c、slab_mt.zig、slab_mt.md、mpr/base/README.md、labs/bench/slab_c/**、labs/bench/README.md、labs/README.md
  - 语义一致：C11 版按 Zig 的同一组语义实现并通过 6 组 45 条断言；Zig 11 项用例全绿，固定样本偏移与末态统计不变
  - 其他说明：C 版 churn 从 9.4–11.6 ns 降到 6.0–6.3 ns，Zig 从 5.8 ns 降到 5.2–5.7 ns；两版在 256 B / 1 KiB / 8 KiB churn 上快于 mimalloc，mimalloc 在 16/64 B 与 batch 上略优
  - 验证：ctest 1/1；zig build test 23/23 步（slab_mt 11/11）；Python 13 项；ruff / pyright / zig fmt 干净
- fix[multi]:基准补内存开销对照并记录 batch 噪声
  - 工单：#154
  - bench：新增 memoryReport，按请求字节打印 slab_mt 槽宽与 mimalloc usable_size
  - labs/bench/README.md：补内存开销对照表与 batch 波动说明，结论改为时间持平、内存落后
  - mpr/base/slab_mt.md：TODO 增加密集尺寸类一项，说明 2 的幂槽宽最多浪费 2 倍
- feat[multi]:slab_mt 尺寸类改密集分档
  - 工单：#154
  - Zig 与 C11 两版：槽宽 8 字节一档到 64 字节，之后每个 2 的幂区间再分 4 档（约 1.25 倍），
    类数 13 → 44，单块内部碎片上限从 100% 降到 25%，与 mimalloc 的 usable_size 对齐
  - 释放的对齐校验：2 的幂槽宽走掩码，其余用 ceil(2^32/槽宽) 回乘，保留错对齐检测
  - 槽宽、槽数、掩码、整除因子随页保存，释放路径只读当前页，不再二次索引类表
  - 分配按 (size - 1) >> min_shift 查表选类，省掉区间算术分支
  - Stats 的 class 数组 32 → 48，C 头文件与 Python ctypes 同步；页结构体填满 64 字节
  - 用例：Zig 12 项（新增密集分档碎片上限与逐类落位）、C 7 组 54 条断言（同类检查）
  - 基准：Zig churn 5.4–5.7 ns，256 B / 1 KiB / 8 KiB 快于 mimalloc；C11 与 mimalloc 同档
- feat[python]:slab_mt 新增 CPython 扩展绑定
  - 工单：#155
  - `mpr/base/_slab_mt.c`：CPython 扩展，导出与 ctypes 同名的 `SharedSlabPool` 类型
    （`alloc` / `alloc_zeroed` / `free` / `reset` / `write` / `read` / `stats` / `close` 与四个只读属性）
  - 引擎不换：`configure(path)` 加载同一份 `slab_mt` 动态库并缓存函数指针，调用是直接 C 调用；
    路径仍由 Python 侧按 `SLAB_MT_LIB` → `zig-out/` 的规则解析后传入
  - 每线程堆存 `Py_tss_t`，不再经过 `threading.local()` 的属性查找
  - `slab_mt.py`：扩展可用时 `SharedSlabPool` 指向扩展类型，否则退回 ctypes；路径发现抽成 `_library_path`
  - `labs/ext/slab_mt/`：原生 CMake 工程，产物直接落进 `mpr/base/`；`.pyd` 加入 `.gitignore`
  - 开销（64 字节，单线程 20 万次取最小）：`free` 478.6 → 58.1 ns，分配+释放 1316.7 → 71.6 ns
  - 用例：扩展与 ctypes 两条绑定各 13 项全绿；`zig build test` 12/12；C11 用例通过；ruff/pyright 干净
- feat[python]:slab_mt 扩展改为静态链入引擎并接入打包
  - 工单：#155
  - `_slab_mt.c` 不再 dlopen 动态库：与 `slab_mt.c` 编进同一个扩展，去掉 `configure`，
    `slab_mt.py` 只按扩展是否可导入选择绑定
  - 新增 `setup.py` 声明 `ext_modules`：MSVC 用 `/std:c11 /experimental:c11atomics`，
    POSIX 用 `-std=c11`（pyproject 的 ext-modules 不支持按平台给编译参数）
  - `MANIFEST.in` 登记 `setup.py` 与 C 源码，sdist 安装时现场编译
  - 开销（引擎为 C11 版）：`free` 478.6 → 49.9 ns，分配+释放 1316.7 → 57.4 ns
  - `python -m build` 产出 `cp313-win_amd64` wheel，内含 `_slab_mt.cp313-win_amd64.pyd`；
    从该 sdist 再建 wheel、装到独立目录后 `binding()` 为 extension
  - 文档同步：绑定选择、打包命令、wheel 只覆盖构建机平台一条写进 TODO
- docs[python]:写清 slab_mt 的打包与发布步骤
  - 工单：#155
  - `mpr/base/slab_mt.md` 新增 §4.7 打包与发布：构建命令、两个产物里各有什么、平台标签的含义、
    发完的验收命令，以及版本号由 tag 决定的约束
  - `CONTRIBUTING.md` §9 补一条：带 C 扩展的模块随 `panshi` 编进 wheel，细则指向模块文档
  - 按文档原样复跑：`python -m build --sdist --wheel` 产出 tar.gz 与 cp313-win_amd64 wheel，
    装到独立目录后 `binding()` 为 extension
- fix[multi]:slab_mt 补零值保护与并发不变式说明, 新增跨线程释放压力用例
  - 工单：#154
  - `ilog2_floor` 增加 `value == 0` 的返回, 避免 `__builtin_clzll(0)` 的未定义行为
  - 把「2^32」提成 `SLAB_MT_MAGIC_BASE`, 并给 `class_of` 补上查表范围的前置条件
  - 写清两条并发推理: 池头注释给出「每块只释放一次」推出的空闲数不变式, `reclaim_empty` 据此说明
    回收不会与在途的 `push_remote` 重叠; `drain_remote` 的 `acq_rel` 交换已与各次 release CAS 同步,
    链指针用 `relaxed` 读是正确的
  - 同一套说明同步到 `slab_mt.zig` 的对应函数
  - 新增 `test_cross_thread_free_stress`: 4 线程互相释放对方的块并各自继续分配, 覆盖远程释放 + 空页回收;
    两个引擎各连跑 20 次无失败
- test[python]:slab_mt 新增两绑定对拍用例
  - 工单：#155
  - `BindingParityTest`：扩展（C11 引擎）与 ctypes（Zig 引擎）跑同一段分配 / 释放 / 读写 / `reset`，
    逐值比较偏移序列与整份统计快照，两个引擎跑偏时这条先红
  - 缺扩展时对拍用例跳过，其余用例照常在 ctypes 路径上跑
  - 文档 §4.1 用例数改为 15，§4.6 记下对拍口径
- refactor[multi]:labs/bench 按被测对象分目录, 内存池基准移入 pool
  - 工单：#156
  - `labs/bench/pool/`：Zig 基准、mimalloc 工程、C11 工程与说明文档整体移入
  - `labs/bench/README.md` 改为索引：只列被测对象与入口，写出「各用原生工具链、各测各的」约定
  - 跟随改路径：`build.zig` 的基准源码、两个 CMake 工程的相对引用与命令注释、`labs/README.md`、
    `mpr/base/slab_mt.md` 的链接与 ctest 命令
  - 构建产物目录同步改名：`build/labs-bench-pool-slab-c`、`build/labs-bench-pool-mimalloc`
  - 顺带删掉基准 README 里对已不存在的 `slab_bench.rs` 与 `temp/` 下一次性脚本的引用
- feat[multi]:slab_mt 线程堆可归还复用, reset 收回堆
  - 工单：#154
  - 引擎（Zig / C11）：池里加无锁释放链与代际；`acquireHeap` 先弹释放链、复用同一个堆槽（页链与
    大对象缓存一并复用），空了才发新号；`reset` 收回全部堆并把代际 +1；`heaps_used` 改用「在用堆数」
  - C ABI：堆句柄改为令牌（堆槽 + 代际），新增 `slab_mt_heap_destroy` 归还；过期句柄返回 7
    `SLAB_MT_STALE_HEAP`
  - ctypes 绑定：线程局部放一个哨兵 + `weakref.finalize`，线程结束时把堆还给池；句柄过期时丢弃缓存、
    重新领堆并重试一次
  - CPython 扩展：池对象持有自己的 `threading.local`，finalize 只带弱引用与函数对象，不形成对池的强引用；
    同样支持过期重领；池类型补 weakref 支持
  - 用例：Zig 13 项（新增堆槽复用与 reset 收回）、C 8 组 63 条断言（新增复用与过期句柄）、
    Python 17 项（新增线程反复创建、reset 后重领）
  - 实测：64 堆的池连续创建 4096 个短命线程不再耗尽，常驻页从 64 降到 4，结束后 `heaps_used` 归零
- docs[multi]:补 slab_mt 的优化过程与结构/取舍记录
  - 工单：#154
  - `labs/bench/pool/README.md`：把「诊断」一节扩成按发现顺序的八步优化过程（全局自由链 → 每线程堆 →
    页对齐 → 大对象缓存 → 页大小 → 除法 → 密集分档 → Python 绑定 → 堆复用），每步写现象/定位/改动/数字；
    新增「测量方法上的坑」：基准自身写共享变量、热漂移不能跨会话比较、要轮转 A/B、最小值的取法
  - `mpr/base/slab_mt.md`：新增 §2.1 结构（池/堆/页/块四层与四条路径）与 §2.2 取舍与踩过的坑（12 条
    现象→定位→处理，含三条明确边界）
  - 标题与开篇改成 `pool` 基准的口径，结果表标注「同一会话、看相对关系」
- refactor[mpr/base]:slab 命名收敛, 删单线程池、去 _mt、扩展用 slab_ 前缀
  - 工单：#157
  - 删除单线程池 `slab.py` / `slab.rs` / `slab.md` / `slab_test.py`，以及 `mpr/base/mod.rs` 的
    `pub mod slab;` 与 `_api.py` 的 `SlabPool` 导出；`mpr.base.slab` 现在只有一套语义
  - `slab_mt*` 去掉 `_mt`：`slab.zig` / `slab.c` / `slab.h` / `slab.py` / `slab.md` /
    `slab_test.zig` / `slab_test.c` / `slab_test.py`
  - Python 扩展按「前缀 + 后置关键字」命名为 `slab_python.c`，模块 `mpr.base.slab_python`，
    产物 `slab_python.pyd`；`slab.py` 优先导入它
  - C ABI 与宏同步去 `_mt`：`slab_new` / `slab_heap_*` / `SLAB_*` / `slab_pool` / `slab_heap` /
    `slab_stats_t`；环境变量 `SLAB_MT_LIB` → `SLAB_LIB`，动态库名 `slab.dll`
  - 构建入口：`zig build slab-lib`、`slab-bench`、模块 `mpr_slab`；`labs/ext/slab/`、
    `labs/bench/pool/slab_bench.zig`、CMake 目标与产物名同步
  - 文档、索引、CONTRIBUTING 的指向全部改名；基准标签统一为 `allocator=slab`
- perf[multi]:用 mimalloc 1.15.5 重跑基准, 并统一 slab 的定位措辞
  - 工单：#154
  - mimalloc 已从 1.9.5 升到 1.15.5（`MI_MALLOC_VERSION 11505`），重建其静态库与基准，5 轮轮转重测：
    Zig 版 churn 5.5–6.3 ns，全面快于 mimalloc 的 8.6–17.3 ns；batch 6.6 vs 6.6 持平；
    C11 版 7.5–8.8 ns，与 mimalloc 同档或更快；内存分档（`mi_usable_size`）与 1.9.5 一致，无需改表
  - `zig build slab-bench` 现在同时安装 `zig-out/bin/slab-bench.exe`，便于重复采集
  - 定位措辞统一为「线程安全的无锁内存池」：`slab.md` 标题与开篇、`mpr/base/README.md`、`slab.py`
    docstring、`slab.c` / `slab.h` / `slab.zig` 文件头；并明确写出「只有这一个版本，没有单线程变体」
- docs[mpr/base]:slab 文档开篇只写是什么、有什么
  - 工单：#154
  - 删掉「只有一个版本 / 没有单线程变体」这类与不存在方案对照的说明，开篇仍按「固定容量的线程安全无锁池 + 结构要点」描述
- docs[pool]:记录三列调用边界差异与 batch 的引擎差异
  - 工单：#154
  - 基准文档新增「三列不在同一条调用边界」：同会话实测 C 引擎 256 B 批量, 直接调 5.87–6.28 ns/对,
    经函数指针 6.34–6.81, 逐次代际检查约 0.2 ns; C11 列偏高 0.5–0.7 ns 来自这两层, 不是引擎慢
  - 结果表下加提示, 文末补 TODO（统一调用边界、batch 的引擎差异）
- perf[multi]:基准统一调用边界, 并以 C11 为 slab 的规范实现
  - 工单：#154
  - 三个 harness 改成同一条边界: 两个 C harness 用模板直接调用（`SlabAllocator` / `MimallocAllocator` /
    `CrtAllocator` 各写 `take` / `give`，去掉 `Allocator` 的函数指针）；Zig harness 改为经导出的
    C ABI 调用，不再走模块内部 API 享受内联
  - `slab.zig` 的 C ABI 从 `export fn` 改为 `pub export fn`：只改可见性，符号与语义不变，供基准调用
  - 同边界重测（5 轮轮转取最小）：Zig churn 5.8–6.5 / C11 6.2–6.4 / mimalloc 5.5–11.2；
    batch 6.72 / 6.63 / 5.88；8 线程聚合 1.10 / 1.12 / 1.31。C11 列从 7.5–8.8 回落到 6.2–6.4，
    之前的差距主要是边界造成的
  - `slab_test.py` 新增随机差分用例：两套引擎跑同一串随机操作（含 `reset`），逐步比较偏移与统计快照
  - 文档：`slab.md` 把 C11 定为规范实现、Zig 逐函数对齐（对齐由差分用例约束）；基准 README 记录
    边界历史、剩余的两处干扰（跨 harness 的 mimalloc、每个分配器一个进程）
- docs[pool]:记录空页回收的尾延迟测量
  - 工单：#154
  - 基准文档新增「尾延迟：空页回收是唯一的慢路径」：64 MiB 池、1023 页各留 1 个活块时，
    触发回收的那次 alloc 实测 10–11 µs，稳态是 6 ns 量级
  - 试过「远程链为空时跳过原子交换」，实测无差别，未保留
  - 模块与基准的 TODO 各记一条：按尺寸类维护整页空闲页栈，把回收做到 O(1)
- perf[multi]:slab 绑页改惰性自由链, 首次分配从十几微秒降到百纳秒
  - 工单：#154
  - 起因：对照一篇分配器长跑对比（碎片 / 峰值回收 / 尾延迟），量了我们自己的尾延迟
  - 定位：`bind_page` 会把整页空闲块预先串成自由链——64 KiB 页、8 字节槽要写 8192 个指针。
    实测全新池第一次 `alloc` 要 16–50 µs，触发回收的那次 10–11 µs
  - 改法（C11 为准，Zig 逐函数对齐）：页内加 `bump` 槽号，新鲜页顺序发、块被释放时才进自由链；
    尺寸类页链改成双向（`class_prev`），摘链 O(1)
  - 结果：全新池第一次 `alloc` 200–300 ns，触发回收的 `alloc` 0.4–0.5 µs
  - 试过又撤回的两条：「远程链为空时跳过原子交换」实测无差别；「整页空闲页栈做 O(1) 回收」在
    8 线程随机压力下会把仍有活块的页还回 buddy，撤掉并在文档记下
  - 用例：Zig 13 项、C 8 组 63 条、Python 18 项（两条绑定），随机差分用例覆盖 C 与 Zig 的一致性
- docs[multi]:补惰性绑页一节与 slab 的结构/坑记录
  - 工单：#154
  - 基准文档的优化过程补第 9 步（绑页预建自由链 -> 惰性 bump），并把尾延迟一节的两次未采用尝试写清
  - slab.md 的 §2.1 页字段补 bump / class_prev，§2.2 表格补第 13 条（首次分配十几微秒），
    并记下「整页空闲页栈」试过又撤回的原因
- docs[pool]:拆解与 mimalloc 的剩余差距
  - 工单：#154
  - 同进程实测: 模块内部调用 6.09–6.18 ns, 经 C ABI 6.28–6.39 ns, 边界差约 0.2 ns
  - 结论写进基准文档: 引擎本身与 mimalloc 持平; 表里更大的差距来自 ABI 边界与 harness 上下文
    (mimalloc 在两个 harness 之间就能差 20%), 并给出两条收窄路径的取舍
- fix[multi]:slab 块对齐补到 max_align_t, 16 字节以上按 16 的倍数分档
  - 工单：#154
  - 问题：尺寸类原来按 8 字节步长排到 64（8/16/24/32/40/48/56），24、40、56 三档的块只有
    8 字节对齐；把 `long double`、SSE 类型放进这种块属于未定义行为
  - mimalloc 的口径：`MI_MAX_ALIGN_SIZE = 16`，64 位下走 `MI_ALIGN2W`，尺寸类从 16 起就是 16 的倍数
  - 改法（C11 为准，Zig 对齐）：8 / 16 / 32 / 48 / 64，之后仍是每个 2 的幂区间 4 档
  - 结果：`mi_usable_size` 对照逐点一致（17→32、33→48、65→80、129→160 …），单块碎片上限仍是 25%
  - 用例：三侧各加一条对齐用例（1..2048 字节逐一分配，`size <= 8` 验 8 对齐、其余验 16 对齐）
  - 文档：§2 补「对齐」口径；基准的内存对照表同步为与 mimalloc 逐点相同
- perf[bench]:基准改成一个分配器一个进程, 重录三方结果
  - 工单：#154
  - 三个 harness 都要一个分配器参数（`slab|malloc`、`slab_c|mimalloc|malloc`、`mimalloc|malloc`），
    一次进程只测一个：同进程里连着跑，后跑的会吃到先跑的预热与频率状态
  - 实测证据：把 slab_c 与 mimalloc 的运行顺序对调，先跑的普遍慢 1.5–2 ns，mimalloc 自己在两种顺序
    之间差 30%（8.59/5.61 对 6.59/4.95）
  - 采集按 5 轮轮转、每轮每个分配器各起一个进程，取最小值
  - 重录结果：Zig 版只在 16 B churn 落后 0.4 ns（6.80 对 6.40），64 B 持平，
    256 B / 1 KiB / 8 KiB / batch / threads 全部持平或反超（8 KiB 6.46 对 15.55）；C11 列仍慢 0.5–1.4 ns
  - 文档同步：运行命令带分配器参数、采样口径、顺序效应的实测表、剩余 TODO 重写
- fix[bench]:改用 mimalloc v3.7.1 重测并更正版本口径
  - 工单：#154
  - 之前的对比用的是 mimalloc v1 线（dev 分支, MI_MALLOC_VERSION 11505 / 标签 v1.15.4）;
    mimalloc 维护 v3 / v2 / v1 三条并行发布线, 最新发布是 v3.7.1（dev3, 30701）
  - 用 v3.7.1 重编 mimalloc 基准, 一个分配器一个进程、5 轮轮转重测:
    16 B 6.28 对 2.73, 64 B 5.87 对 2.71, 256 B 6.05 对 3.23, 1 KiB 6.20 对 6.63,
    8 KiB 5.86 对 14.93, batch 6.59 对 7.07, 8 线程 1.10 对 0.81
  - 差距的主因写进文档: v3 的页头就在对齐 chunk 里, free 用指针掩码直接得到页头、不做校验;
    我们的页元数据在独立页表, free 多一次依赖访存加三四个分支
  - TODO 改为「页头搬进页首」, 并标明代价（每页少 64 字节、reset 与统计要重写）
- perf[cpp]:slab 分配热路径拆出慢路径, 小对象 churn 降三成
  - 工单：#158
  - 反汇编 heap_alloc 定位到真开销：大对象路径与 drain_remote 被内联，每次调用 8 个 push + 8 个 pop，
    热路径还无条件加载 slots_per_page；取页是 class_head[slot] → pages[page_no] 两条依赖加载
  - heap_alloc 只留「链头页本地链弹一块」；尺寸越界与大对象落 heap_alloc_wide，页内无块/收编远程链/
    要新页落 heap_alloc_slow，类链提升落 move_page_to_head，三者一律 noinline
  - 池增加 small_limit：热路径用 size - 1 >= small_limit 一次比较筛掉 size == 0、越界与大对象
  - class_head 由存页号改为存 page_t *，pages[] 那次换算从热路径去掉；heap_next / class_prev 仍是页号
  - 与此前判断相反：拆分后逐次校验（堆代际、块对齐、页属主）合计只占 0.38 ns，故全部保留
  - 基准（同一会话轮转 5 轮取最小）：churn 16 B 6.59 → 4.50、64 B 6.38 → 4.49、256 B 6.41 → 4.44、
    1 KiB 6.23 → 4.59、8 KiB 6.27 → 4.44、batch 7.07 → 5.26、8 线程聚合 1.30 → 0.87
  - 文档：labs/bench/pool/README.md 增补优化过程第 10 节与「小于 0.5 ns 的差异先怀疑自己」，
    mpr/base/slab.md 坑表补 #14–#16 并记下 Zig 侧同步待办
  - 验证：slab-c-test 通过（新增尺寸边界断言）；python -m mpr.base.slab_test 19 项通过
- refactor[cpp]:slab 去掉分配快路径里恒假的类链判断
  - 工单：#158
  - 快路径取的 page 就是 heap->class_head[slot]，而链头的 class_prev 恒为 SLAB_NIL，
    「page->class_prev != SLAB_NIL 就挪到链头」这条分支不可能成立，是纯开销
  - 慢路径仍可能出现非链头页，改用抽出来的 move_page_to_head，两处共用一份实现
  - 实测中性（同一会话轮转：churn 16 B 3.57 → 3.62，属噪声），纯粹是去死代码与去重
  - 验证：slab-c-test 通过；python -m mpr.base.slab_test 19 项通过
- perf[zig]:slab 热路径与 C11 对齐, 归档 mimalloc 源码对照结论
  - 工单：#158
  - 变更概述：Zig 侧按 C11 的形状重排分配热路径，并清掉已空转的「整页空闲栈」
  - 涉及语言与文件范围：Zig（`mpr/base/slab.zig`）；文档（`mpr/base/slab.md`、
    `labs/bench/pool/README.md`）
  - Zig 侧四处对齐：`class_head` 由存页号改为存 `?*Page`；`Pool.small_limit` 让热路径用
    `size -% 1 >= small_limit` 一次比较筛掉 `size == 0` / 越界 / 大对象；`alloc` 只留「链头页弹一块」，
    `allocWide` 与 `allocSlow` 都是 `noinline`；快路径删掉恒假的类链挪动判断
  - 同时清掉 `empty_head` / `in_empty` / `empty_next` / `pushEmptyPage` / `popEmptyPage`
    （push 只挂在 `and false` 后面，回收一直走扫页链），`Page` 补 `pad0` 保持 64 字节
  - 语义一致性：分配/释放/回收的偏移序列与统计与 C11 逐值一致，由 `slab_test.py` 的差分用例约束；
    清掉的是从未生效的分支，不改变任何可观察行为
  - 文档：`labs/bench/pool/README.md` 新增「mimalloc v3.7.1 的源码对照」一节（源码逐项对比，
    以及进出双链、换编译器、冷分支挪出三条路径的实测数字与不采用的理由），结果表换成
    C11 / Zig / mimalloc 同窗口三方；`mpr/base/slab.md` 坑表补 #17–#19，路线图与 §4.5 更新，
    删掉已完成的「Zig 侧同步」TODO
  - 验证：`zig build test -Doptimize=ReleaseSafe` 112/112 通过（`mpr_slab` 14 项）；
    `zig build slab-lib` 重建动态库后 `python -m mpr.base.slab_test` 19 项通过；
    `slab-c-test` 通过
- release version 0.2.85

## [0.2.84] - 2026-11-30
### Changed
- feat[multi]:新增以 WAL 为核心的崩溃安全页存储与五语言系统页大小
  - 工单：#145、#146
  - 变更概述：新增 panshi/wal，提供段文件管理、缓冲池、页分配、事务提交、checkpoint 与打开即恢复；mpr/base/device 补齐五语言的操作系统页大小查询
  - 文件范围：panshi/wal/*.py 与 *.rs、panshi/wal/{README,wal}.md、panshi/wal/fixtures/golden.json；mpr/base/device.{py,rs,h,cpp,go,zig,md} 及各语言用例；panshi/{mod.rs,README.md,Cargo.toml}、mpr/base/{mod.rs,README.md,globmatch.go}、CMakeLists.txt、build.zig
  - 语义一致：Python 是 spec、Rust 是对等实现，同一操作序列产出的 WAL 段与数据文件逐字节相同（fixtures/golden.json）；device 的五语言实现同口径返回操作系统页大小，且不进入任何持久化格式
  - 验证：python -m panshi.wal.{format,log,reader,pager,store,golden}_test 共 167 项、python -m mpr.base.device_test、cargo test -p panshi、cargo test -p quant1x-mpr、go test ./mpr/base/、zig test mpr/base/device_test.zig、ctest -R mpr_device 全部通过；ruff、pyright、cargo fmt、clippy、gofmt、go vet、zig fmt 干净
- test[multi]:补齐 WAL 与 device 用例并达到 100% 行覆盖
  - 工单：#145、#146
  - 变更概述：Python 215 项 WAL 用例与 Rust 41 项 WAL 用例、device 的五语言用例补齐；Python、Rust、Go 的覆盖率均达到 100%
  - 文件范围：panshi/wal/*_test.py、panshi/wal/*.rs 内联用例、mpr/base/device_test.{py,rs,go}、mpr/base/globmatch_test.go；随之收敛 panshi/wal/{format,log,reader,pager,store}.{py,rs} 与 mpr/base/device.go
  - 语义一致：新增用例两侧同名同义；修复 resume 在段边界多跳一段的问题（Python 与 Rust 同错），删除被更早校验覆盖的不可达分支，行为与 Python spec 一致
  - 验证：python -m panshi.wal.{format,log,reader,pager,store,golden}_test、python -m mpr.base.device_test、cargo test -p panshi wal、cargo test -p quant1x-mpr --lib、go test ./mpr/base/、zig test mpr/base/device_test.zig 全部通过；coverage 100%、cargo llvm-cov 中 wal 与 device 的行 Missed 为 0、go test -cover 100%；ruff、pyright、gofmt、go vet、zig fmt、cargo fmt、clippy 干净
- feat[go]:新增 WAL 页存储实现并达到 100% 语句覆盖
  - 工单：#147
  - 变更概述：新增 panshi/wal 的 Go 实现，提供段文件管理、缓冲池、页分配、事务提交、checkpoint 与打开即恢复，语义与 Python spec 一致
  - 文件范围：panshi/wal/{wal,log,reader,pager,store,io}.go、panshi/wal/sync_{unix,windows}.go、panshi/wal/wal{,_extra,_branch,_fail,_final,_matrix}_test.go；panshi/wal/{README,wal}.md 的 Go 行与用例数
  - 语义一致：Go 的格式、LSN 与段号换算、记录头、页 0 头、批次可见性、写前规则、checkpoint 与恢复逐项对齐 Python；同一操作序列产出的数据文件与 WAL 段 sha256 与 fixtures/golden.json 相同
  - 覆盖边界：I/O 走 io.go 的可注入接缝，失败分支由故障注入用例覆盖；不可达的内部判断已删除，不保留死分支
  - 验证：go test ./panshi/wal/ 105 项通过、go test -cover 100.0% of statements、gofmt -l 无输出、go vet 干净
- feat[multi]:补齐 WAL 的 C++ 与 Zig 实现
  - 工单：#147
  - 变更概述：新增 panshi/wal 的 C++ 与 Zig 实现，覆盖格式、段管理、缓冲池、事务、checkpoint 与打开即恢复，语义与 Python spec 一致
  - 文件范围：panshi/wal/*.{h,cpp} 与 wal_test.cpp、panshi/wal/*.zig 与 wal_test.zig；CMakeLists.txt 的 panshi_wal 库与 panshi_wal_test 目标、build.zig 的 panshi_wal 模块与离线用例；panshi/wal/{README,wal}.md
  - 语义一致：两侧的格式、LSN 与段号换算、记录头、页 0 头、批次可见性、写前规则、checkpoint 与恢复逐项对齐 Python；同一操作序列产出的数据文件与 WAL 段 sha256 与 fixtures/golden.json 相同，Zig 产物另与 Python 逐字节对比一致
  - 语言差异：C++ 用 std::span / std::unique_ptr / 异常类；Zig 用 []u8 / *PageTx / 错误集，日志复位方法因 resume 是关键字命名为 rewind，WalScan 自带 arena
  - 验证：cmake --build 无警告且 ctest -R panshi_wal 通过（132 项断言）；zig test panshi/wal/wal_test.zig（15 项）与 zig build test 通过且无内存泄漏；go test ./panshi/wal/、python -m panshi.wal.golden_test、ctest 回归通过；clang-format --dry-run 与 zig fmt --check 干净
- docs[multi]:同步 WAL 落地后的模块索引与 TODO
  - 工单：#147
  - 变更概述：根 README 的多语言产物路径由只列 mpr 改为同时列 panshi，目录树补 panshi/wal；panshi/README 的范围与 mod.rs 说明补齐；wal.md 的 TODO 去掉已关闭工单的引用
  - 文件范围：README.md、panshi/README.md、panshi/wal/wal.md
  - 验证：wal.md 逐节对照 MODULE-TEMPLATE 通过；三个文件 UTF-8 无 BOM、LF、末尾单换行
- feat[multi]:WAL 增加页级 CRC 旁路表
  - 工单：#148
  - 变更概述：新增 store.crc（每页 4 字节 CRC-32C），从磁盘读页时校验，刷盘时同步更新；数据文件 fsync 之后才 fsync 校验表，checkpoint 只在两者都持久后推进 redo
  - 文件范围：五语言的 pager 与 store（panshi/wal/pager.{py,rs,go,h,cpp,zig}、store 的同名文件）、file.{h,cpp} 的 flush 与可读新建、wal.zig 的 readAt；store_test.py、pager_test.py、wal_test.cpp、wal_test.zig、wal_extra_test.go、wal_final_test.go
  - 语义一致：校验表缺失或偏短时按已有数据页重建，偏长时截到 page_count×4；读页不符报 WalCorruptError；数据与 WAL 字节不变，金样本不受影响，format_version 暂保持 1
  - 验证：Python 218 项、Rust 42 项、Go 121 项（语句覆盖 100%）、C++ 135 项断言、Zig 16 项全部通过；ruff、pyright、cargo fmt、clippy、gofmt、go vet、zig fmt 干净
- feat[multi]:WAL 增量页记录、页级 CRC 与后台刷脏
  - 工单：#148、#149
  - 变更概述：格式升到 v2，新增增量页记录（单段字节区间）与页级 CRC 旁路表；后台刷脏线程在 Python / Go / C++ 落地；Python CRC-32C 改为 8 字节批量查表
  - 文件范围：panshi/wal 的 py/rs/go/h/cpp/zig 实现、wal_delta_test.go、wal_flush_test.go、fixtures/golden.json、README.md、wal.md
  - 语义一致：五语言共用同一份金样本（含整页、增量、提交、checkpoint 四类记录），数据文件与 WAL 段逐字节相同；增量以首个到末个差异字节为界，首次改动仍写整页
  - 验证：Python 239 项、Rust 47 项、Go 135 项均 100% 覆盖；C++ 137 项、Zig 16 项通过；ruff、pyright、cargo fmt、clippy、gofmt、go vet、zig fmt 干净
- feat[multi]:WAL 增加跨进程写者锁
  - 工单：#149
  - 变更概述：Python 与 Rust 打开库时对 store.lock 取排它锁，第二个写者直接报 WalStateError；锁随实例释放
  - 文件范围：panshi/wal/store.py 与 store_test.py、store.rs、reader.rs（clippy 嵌套 if 放行）、README.md、wal.md
  - 语义一致：两侧锁文件同名、同目录、非阻塞排它；Python 用 msvcrt / fcntl，Rust 用 File::try_lock；同进程第二次打开同样被拒
  - 验证：Python 242 项、100% 覆盖；Rust 48 项、行/函数 100%；ruff、pyright、cargo fmt、clippy -D warnings 干净
- feat[multi]:WAL 增加 C++ 与 Go 写者锁
  - 工单：#149
  - 变更概述：C++ 与 Go 打开库时对 store.lock 取排它锁，第二个写者报 WalStateError；锁随实例释放
  - 文件范围：panshi/wal/file.{h,cpp}、store.{h,cpp}、store.go、lock.go、lock_{unix,windows}.go、wal_test.cpp、wal_lock_test.go、wal_matrix_test.go、README.md、wal.md
  - 语义一致：四个已落地语言共用同名 store.lock 与非阻塞排它语义；C++ 用 LockFileEx / flock 加进程内路径登记，Go 做法相同
  - 验证：Go 138 项、语句覆盖 100%（含子进程持锁用例）；C++ 139 项通过；Python 242 项/100%、Rust 48 项/100% 回归通过
- feat[zig]:WAL 增加跨进程写者锁
  - 工单：#149
  - 变更概述：Zig 打开库时对 store.lock 取排它锁，第二个写者报 error.State；锁随 PageStore 释放
  - 文件范围：panshi/wal/lock.zig（LockFile + Windows LockFileEx / POSIX flock）、store.zig（进程内登记表与生命周期）、wal_test.zig、README.md、wal.md
  - 语义一致：与 Python / Rust / C++ / Go 同名 store.lock、非阻塞排它；登记表自己持有键，锁句柄独立于 wal.File，避免重复关闭与悬垂键
  - 验证：Zig 17 项通过、zig build test 全绿、zig fmt --check 干净、testing.allocator 无泄漏
- feat[python]:WAL 增加整文件共享 / 排它锁原语
  - 工单：#149
  - 变更概述：新增 panshi/wal/lock.py，按路径取整文件锁，支持共享 / 排它与阻塞 / 非阻塞；PageStore 改用它取写者排它锁
  - 文件范围：panshi/wal/lock.py、lock_test.py、store.py、README.md、wal.md
  - 语义一致：POSIX fcntl 整文件锁遇 EINTR 重试，Windows LockFileEx 覆盖 0xFFFFFFFF 字节（与 APR 同范围）；同进程按路径登记读写者，冲突统一报 BlockingIOError
  - 验证：Python 七组 259 项全过、行覆盖 100%；ruff / pyright 干净；跨进程子进程持锁用例验证互斥
- feat[c++]:WAL 增加整文件共享 / 排它锁原语
  - 工单：#149
  - 变更概述：新增 panshi/wal/lock.{h,cpp}，acquire_lock 支持共享 / 排它与阻塞 / 非阻塞；PageStore 的写者锁改用它
  - 文件范围：panshi/wal/lock.{h,cpp}、store.{h,cpp}、wal_test.cpp、CMakeLists.txt、README.md、wal.md
  - 语义一致：POSIX fcntl 记录锁偏移 0、长度 0 即整文件，EINTR 重试；Windows LockFileEx 范围对齐 Python 与 APR 的 0xFFFFFFFF 字节；同进程按路径登记写者集合与读者计数
  - 验证：C++ 154 项全过（新增 15 项，含自身子进程持锁的跨进程互斥）；MSVC /W4 零告警、clang-format 干净
- feat[rust]:WAL 增加整文件共享 / 排它锁原语
  - 工单：#149
  - 变更概述：新增 panshi/wal/lock.rs，acquire 支持共享 / 排它与阻塞 / 非阻塞；PageStore 的写者锁改用它；POSIX 锁对象统一为 flock
  - 文件范围：panshi/wal/lock.rs、store.rs、mod.rs、lock.py、lock.{h,cpp}、README.md、wal.md
  - 语义一致：Windows 一律 LockFileEx 覆盖 0xFFFFFFFF 字节；POSIX 一律 flock —— fcntl 与 flock 在 Linux 上是彼此独立的锁空间，混用会让不同语言的写者互不排斥，而 Rust 标准库只提供 flock，故五门语言统一到 flock
  - 验证：Rust 53 项全过，lock.rs 行 157/157、函数 17/17，wal/*.rs 无未覆盖行；clippy -D warnings、cargo fmt 干净；Python 259 项 / 100%、C++ 154 项回归通过
- feat[go]:WAL 增加整文件共享 / 排它锁原语
  - 工单：#149
  - 变更概述：lock.go 重写为 FileLock + AcquireLock(path, shared, blocking)，支持共享 / 排它与阻塞 / 非阻塞；PageStore 的写者锁改用它
  - 文件范围：panshi/wal/lock.go、lock_unix.go、lock_windows.go、store.go、wal_lock_test.go、README.md、wal.md
  - 语义一致：POSIX 走 syscall.Flock（SH / EX 加 NB），Windows 走 LockFileEx 且范围从 1 字节改成 0xFFFFFFFF，与 Python / Rust / C++ 对齐；同进程按路径登记写者集合与读者计数
  - 验证：Go 139 项全过、语句覆盖 100%；gofmt 与 go vet 干净；跨进程用例覆盖子进程排它持锁与共享持锁两种情形
- feat[zig]:WAL 增加整文件共享 / 排它锁原语
  - 工单：#149
  - 变更概述：lock.zig 扩成 LockFile.acquire(io, path, shared, blocking)，支持共享 / 排它与阻塞 / 非阻塞；同进程登记表从 store.zig 迁入，条目改为写者与读者计数
  - 文件范围：panshi/wal/lock.zig、store.zig、wal_test.zig、README.md、wal.md
  - 语义一致：POSIX 走 flock（LOCK.SH / LOCK.EX 加 LOCK.NB），Windows 走 LockFileEx 且范围从 1 字节改成 0xFFFFFFFF，与其余四侧对齐；登记表持有键的副本，最后一个持有者离开时随记录一起释放
  - 验证：Zig 18 项全过、zig build test 全绿、testing.allocator 无泄漏、zig fmt --check 干净
- feat[zig]:WAL 增加后台刷脏线程
  - 工单：#149
  - 变更概述：StoreConfig 增加 flush_interval_ms，PageStore 增加 Io.Mutex 与 Io.Condition，open 时按间隔起线程周期刷脏，close 先停线程再关文件
  - 文件范围：panshi/wal/store.zig、wal_test.zig、README.md、wal.md
  - 语义一致：与 Python / Go / C++ 同口径——间隔 0 关闭、线程只做 pager.flush(false)、I/O 错误记录后退出；写事务与 checkpoint 走同一把存储锁，checkpoint 拆出 checkpointLocked 供自动 checkpoint 复用
  - 验证：Zig 19 项全过（新增后台刷脏用例）、zig build test 全绿、testing.allocator 无泄漏、zig fmt --check 干净
- feat[rust]:WAL 增加后台刷脏线程
  - 工单：#149
  - 变更概述：StoreConfig 增加 flush_interval_ms，PageStore 把 WAL 与缓冲池收进 Arc<Mutex<Inner>>，open 时起线程按间隔刷脏，Drop 先停线程再释放写者锁
  - 文件范围：panshi/wal/store.rs、wal.md
  - 语义一致：与 Python / Go / C++ / Zig 同口径——None 关闭、线程只做 pager.flush(&mut log, false)、I/O 错误即停；log 与 pager 同处一个 Inner，避免两把锁顺序不一致导致的死锁
  - 验证：Rust 54 项全过，wal/*.rs 行 Missed Lines 全 0、store.rs 1002 行与 72 函数均 100%；clippy -D warnings、cargo fmt 干净
- refactor[rust]:合并后台刷脏的线程入口
  - 工单：#149
  - 变更概述：把 flush_loop 合并进 flush_until_stopped，线程闭包直接调用并忽略返回的错误
  - 文件范围：panshi/wal/store.rs
  - 语义一致：行为不变，仍按间隔刷脏、遇 I/O 错误停止、Drop 时 join
  - 验证：Rust 54 项全过、wal/*.rs 行覆盖 100%、clippy 与 fmt 干净
- feat[python]:WAL 增加多进程只读视图
  - 工单：#149
  - 变更概述：新增 StoreReader，读页 0 与 WAL 并重放最后一个 checkpoint 之后的已提交批次；写者持排它锁时读者仍可按页读已提交状态
  - 文件范围：panshi/wal/store.py、store_test.py、__init__.py
  - 语义一致：不写盘、不抢写者锁——数据文件只被刷脏写到脏页，有 WAL 记录的页由重放覆盖，没有 WAL 记录的页不会被改写
  - 验证：Python 七组 268 项全过、行覆盖 100%；ruff / pyright 干净
- feat[rust]:WAL 增加多进程只读视图
  - 工单：#149
  - 变更概述：新增 StoreReader::open / get / page_count，重放最后一个 checkpoint 之后的已提交批次；顺带把后台刷脏用例改成固定等待，消除偶发的时间竞态
  - 文件范围：panshi/wal/store.rs
  - 语义一致：与 Python 同口径——不写盘、不抢写者锁，增量基线不在重放窗口时回退读数据文件
  - 验证：Rust 57 项全过、连续运行 5 次稳定；wal/*.rs 行 Missed Lines 全 0；clippy -D warnings、fmt 干净
- feat[cpp]:WAL 增加多进程只读视图
  - 工单：#149
  - 变更概述：新增 panshi::wal::StoreReader（读页 0 与 WAL 并重放到内存），提供 page_count / get
  - 文件范围：panshi/wal/store.{h,cpp}、wal_test.cpp
  - 语义一致：与 Python / Rust 同口径——不写盘、不抢写者锁，增量基线不在重放窗口时回退读数据文件
  - 验证：C++ 163 项全过；MSVC /W4 零告警、clang-format 干净
- feat[go]:WAL 增加多进程只读视图
  - 工单：#149
  - 变更概述：新增 OpenReader 与 StoreReader（PageCount / Get / Close），重放最后一个 checkpoint 之后的已提交批次
  - 文件范围：panshi/wal/store.go、wal_store_reader_test.go、wal_store_reader_edge_test.go
  - 语义一致：与 Python / Rust / C++ 同口径——不写盘、不抢写者锁；扫描阶段已校验增量载荷，重放不再重复报错
  - 验证：Go 148 项全过、语句覆盖 100%；gofmt 与 go vet 干净；含手工构造 WAL 的无基线增量与段身份不符用例
- feat[zig]:WAL 增加多进程只读视图
  - 工单：#149
  - 变更概述：新增 store_mod.StoreReader（open / get / pageCount / deinit），重放最后一个 checkpoint 之后的已提交批次
  - 文件范围：panshi/wal/store.zig、wal_test.zig
  - 语义一致：与其余四侧同口径——不写盘、不抢写者锁，增量基线不在重放窗口时回退读数据文件
  - 验证：Zig 20 项全过、zig build test 绿、testing.allocator 无泄漏、zig fmt --check 干净
- docs[multi]:WAL 同步只读视图的功能表与用例数
  - 工单：#149
  - 变更概述：wal.md 补「读者可见性」统一口径、功能表与 §2.1 只读层、各语言用例数与路线图；README.md 同步文件表、公开路径与用例数
  - 文件范围：panshi/wal/wal.md、README.md
  - 其他说明：TODO 表清空，#149 的四项均已落地
  - 验证：功能表五列齐全，用例数 Python 268 / Rust 57 / C++ 163 / Go 148 / Zig 20 与实测一致
- feat[labs]:原子实验 T1 锁自由退化
  - 工单：#136
  - 变更概述：新增 labs/atomic，T1 场景在 C++（MSVC）与 Rust 两侧实现，K 次重复取中位数与最小值；README 记录机器与工具链、T1 数字、标准库回退落点与复现命令
  - 文件范围：labs/atomic/{README.md,atomic.cpp,atomic.rs}、labs/Cargo.toml（[[bin]] atomic-lab）、CMakeLists.txt（atomic_lab）
  - 口径说明：Windows 侧 C++ 一律 MSVC，MinGW / libstdc++ / libatomic 不在本目录范围内；数字只做同机同日相对比较
  - 验证：MSVC /W4 零告警、clang-format 干净；cargo clippy -p labs --all-targets -D warnings 与 cargo fmt 干净
- feat[labs]:原子实验补齐 Zig 侧 T1 与三语言 T2–T5
  - 工单：#136
  - 变更概述：Zig 侧 T1 与三语言的 T2 缓存行颠簸、T3 伪共享、T4 ABA 与 CAS 重试、T5 顺序陷阱一并落地；README 增加结论总表、T2–T5 数字与检查规则
  - 文件范围：labs/atomic/{atomic.cpp,atomic.rs,atomic.zig,README.md}、build.zig（atomic-lab step）
  - 口径说明：结论按 已复现 / 不可表达 / 未复现 标注；x86 掩盖的项（弱 CAS 收益、relaxed 乱序）明确记未复现，不宣称已证明
  - 验证：三侧一条命令跑通（MSVC /W4、cargo、zig build 均零告警）；clang-format / cargo fmt / clippy -D warnings / zig fmt 干净
- feat[sta]:会金融 03/04 补齐银行与保险版
  - 工单：#60
  - 变更概述：新增会金融 03 银行版 / 保险版现金流量表与会金融 04 银行版权益变动表；A216 / A217 / A218 分别钉住三张表的归行与勾稽
  - 文件范围：labs/sta/reports.py、labs/sta/validate.py、docs/finance/cas/jinrong_2018/README.md
  - 口径说明：再保现金净额挂 1928 应收分保账款、保单红利挂 2251、保户储金 2611；「返售业务资金净增加额」原文两处重复，只保留经营流出段，偏差已记进模块 README；`_mixed_cashflow` 的余额行现在允许一行写多个科目（存放中央银行和同业款项 = 1003 + 1011）
  - 验证：A216 / A217 / A218 单独运行均返回空错误列表；ruff 干净
- docs[finance]:登记 1998 保险公司会计制度的来源并转录总则
  - 工单：#60
  - 变更概述：新增 docs/finance/cas/baoxian_1998/，README 记三份来源与双源对校要求、原文结构与转录状态；fulltext 落第一章总则
  - 文件范围：docs/finance/cas/baoxian_1998/{README.md,baoxian_1998_fulltext.md}、docs/finance/cas/source_gaps.md
  - 其他说明：source_gaps 把保险制度一条改为「已定位来源、正文待转录」，证券公司制度仍记未归档
  - 验证：python scripts/finance_md_check.py 全仓 297 个文件零报错
- docs[finance]:按层级重排 1998 保险制度的来源，总则降为占位稿
  - 工单：#60
  - 变更概述：来源表加「层级」列，明确中央发文 / 中央级数据库 / 中央级转载 / 地方转载四档；定稿规则改为「分歧只在中央级来源之间裁决」，地方转载只补缺不裁决；第一章总则改标为占位稿
  - 文件范围：docs/finance/cas/baoxian_1998/{README.md,baoxian_1998_fulltext.md,raw/}
  - 其他说明：归档税屋 / 河北 / 安徽 / 会计视野四份底稿；法宝页抓取只得 986 B 反爬空壳，未归档；分歧表列出五处待中央级来源核对
  - 验证：python scripts/finance_md_check.py 全仓 297 个文件零报错
- docs[finance]:新增剩余工作计划并链入缺口登记
  - 工单：#60
  - 变更概述：新增 docs/finance/cas/plan-remaining.md，按 P0–P5 列出未完成工作、卡点与验收口径；source_gaps.md 头部链入该计划
  - 文件范围：docs/finance/cas/plan-remaining.md、docs/finance/cas/source_gaps.md
  - 其他说明：P0（1998 保险制度转录）拆成六步，第一步是用中央级来源对校第一章五处分歧；取源总则写明中央发文为主源、地方转载只作补充
  - 验证：python scripts/finance_md_check.py 全仓 298 个文件零报错
- feat[multi]:WAL 补齐组提交、读者跟随、基准与崩溃注入
  - 工单：#150
  - 变更概述：提交点前移到 WAL 追加完成，并发提交共享一次 fsync；StoreReader 增加已提交水位、增量刷新与等待 LSN，读到数据文件页校验 store.crc；自动 checkpoint 移入后台线程并单次最多回收 4 段；新增组合金样本、并发压力、五语言崩溃注入与读者边界报错对表
  - 文件范围：panshi/wal/{store,log,reader}.{py,rs,go,cpp,h,zig} 及各侧用例、fixtures/golden_matrix.json、panshi/benchmark/wal_bench.{rs,cpp,zig} 与 wal_bench_test.go、CMakeLists.txt、build.zig、panshi/Cargo.toml
  - 基准：新增提交路径与 checkpoint 专项基准，五侧固定负载同机对比，数值记入 wal.md §4.5
  - 顺带修复：C++ checkpoint 未清空 images_ 导致 checkpoint 后仍写 delta、WAL 与其余四侧不一致；Go pager 新建帧未入 LRU 队列，大事务驱逐时 front 为 nil 会 panic；Zig commitTx 残留同步 log.sync() 使组提交失效
  - 验证：Python 312 项 / 行覆盖 100%；Rust 64 项 / wal/store.rs 行覆盖 100%；Go 160 项 / 语句覆盖 100%；C++ 235 项；Zig 25 项；ruff、pyright、clippy、cargo fmt、gofmt、go vet、clang-format、zig fmt 全干净
- feat[multi]:WAL 补齐非 Python 侧的跨进程读者压力
  - 工单：#150
  - 变更概述：Rust / C++ / Go 的子进程复用各自用例入口跑读者循环，Zig 新增 panshi-wal-reader 子进程与 wal_process_test.zig；四侧都在写者提交期间持续刷新并读页，校验只看到已提交值、水位单调且推进到写入后的提交末尾
  - 文件范围：panshi/wal/{store.rs,wal_test.cpp,wal_reader_process_test.go,wal_process_test.zig,reader_child.zig}、build.zig、panshi/wal/README.md、panshi/wal/wal.md
  - 其他说明：Zig 的子进程路径经 build_options 传入，随 zig build test 运行；单文件 zig test panshi/wal/wal_test.zig 只覆盖 25 项
  - 验证：Python 312 项 / 行覆盖 100%；Rust 66 项 / wal/store.rs 行覆盖 100%；Go 161 项 / 语句覆盖 100%；C++ 271 项；Zig 26 项（单文件 25 + 进程 1）；五侧格式与静态检查干净
- fix[multi]:WAL 后台维护失败后统一拒绝提交
  - 工单：#150
  - 变更概述：Rust 新增 maintenance_error 并在 commit 入口拒绝，Go 的 commitAppend 补 flushErr 检查，Zig 的 commitTx 补 flush_error 检查；此前只有 Python 与 C++ 覆盖这条路径，Rust / Go / Zig 在后台刷脏失败后仍会继续写
  - 文件范围：panshi/wal/{store.rs,store.go,store.zig,wal_flush_test.go,wal_test.zig}、panshi/wal/README.md、panshi/wal/wal.md
  - 语义一致：五侧统一为「后台刷脏或后台 checkpoint 失败后，后续提交报错」，已提交的数据不受影响
  - 验证：Python 312 项 / 行覆盖 100%；Rust 67 项 / wal/store.rs 行覆盖 100%；Go 162 项 / 语句覆盖 100%；C++ 271 项；Zig 27 项；五侧格式与静态检查干净
- test[multi]:WAL 增加撕裂尾部逐字节穷举
  - 工单：#150
  - 变更概述：对最后一段的每个截断点重开，断言只出现已提交值、可读页长度正确、页数不回退、完整段恢复 3 页；Python、Rust、Go、C++、Zig 各一份
  - 文件范围：panshi/wal/{store_test.py,store.rs,wal_tear_test.go,wal_test.cpp,wal_test.zig}、panshi/wal/README.md、panshi/wal/wal.md
  - 其他说明：每个截断点开一次库，单语言约 2k 次重开（8–18s）；穷举未发现恢复缺陷，五侧都只报格式 / 损坏或恢复出有效前缀
  - 验证：Python 315 项 / 行覆盖 100%；Rust 68 项 / wal/store.rs 行覆盖 100%；Go 163 项 / 语句覆盖 100%；C++ 272 项；Zig 28 项；五侧格式与静态检查干净
- feat[multi]:checkpoint 记录显式 redo LSN，格式升到 v3
  - 工单：#150
  - 变更概述：checkpoint 载荷从 4 字节页数改为 12 字节（redo_lsn u64 + page_count u32），恢复从 redo_lsn 起重放；五语言同步实现并重新生成金样本；Python 后台 checkpoint 改为两阶段（锁内取脏页快照、锁外刷盘、锁内写记录与分批回收），提交不再被刷盘阻塞
  - 文件范围：panshi/wal/{format,reader,store,pager}.{py,rs,go,cpp,h,zig}、fixtures/golden.json、fixtures/golden_matrix.json、各侧用例、README.md、wal.md
  - 语义一致：手动 checkpoint 的 redo 取记录之后；后台 checkpoint 的 redo 取快照时的 WAL 末尾，记录可跨过并发提交，被跨过的批次仍会重放
  - 其他说明：Rust / Go / C++ / Zig 的后台 checkpoint 仍是存储锁内同步实现，已登记 TODO；格式版本不兼容旧库
  - 验证：Python 323 项 / 行覆盖 100%；Rust 69 项 / wal/store.rs 行覆盖 100%；Go 164 项 / 语句覆盖 100%；C++ 272 项；Zig 28 项；五侧格式与静态检查干净
- perf[multi]:后台 checkpoint 改为两阶段，刷盘不再持有存储锁
  - 工单：#150
  - 变更概述：Rust / Go / C++ / Zig 按 Python 的结构移植两阶段 checkpoint：锁内取脏页快照并记录 WAL 末尾，锁外把快照写进数据文件与校验表并 fsync，再锁内追加记录、持久后清 images 与回收
  - 文件范围：panshi/wal/{store,pager}.{py,rs,go,cpp,h,zig}、各侧用例、panshi/wal/README.md、panshi/wal/wal.md
  - 语义一致：手动与后台 checkpoint 共用 checkpoint 互斥；后台维护失败后手动 checkpoint 也拒绝推进 redo；记录可写在并发提交之后，redo 仍指向快照点
  - 其他说明：Go 新增两阶段跳过与错误分支用例；Rust 用 Maintenance 结构收拢后台参数，避免参数过多
  - 验证：Python 323 项 / 行覆盖 100%；Rust 70 项 / wal/store.rs 行覆盖 100%；Go 172 项 / 语句覆盖 100%；C++ 272 项；Zig 28 项；五侧格式与静态检查干净
- fix[python]:清理全仓 pyright 报错
  - 工单：#151
  - 变更概述：测试输出改经 output_text 读取 StringIO；lookup 返回值先断言非 None 再使用；POSIX 专用 os.sysconf 与可选 mopr 导入加 pyright 忽略；os.utime 的 ns 改为显式二元组
  - 文件范围：mpr/flag/flag_test.py、mpr/base/{device_test,dotenv_test,hotreload_test}.py、labs/sta/fx.py
  - 其他说明：只改测试与可选导入的注解，不动 FlagSet.output 的生产类型与运行期行为
  - 验证：python -m pyright 全仓 0 error / 0 warning；四个测试模块全部通过；ruff 干净
- fix[multi]:收敛 cmake 行宽与 Windows fileno 弃用警告
  - 工单：#151
  - 变更概述：CMakeLists 的两条 PANSHI_SOURCE_DIR 定义改成多行，消除 cmake-lint C0301；File::descriptor 在 Windows 上用 _fileno，消除 clang 的 deprecated-declarations
  - 文件范围：CMakeLists.txt、panshi/wal/file.cpp
  - 其他说明：行为不变，只调整排版与 Windows 分支的函数名
  - 验证：CMakeLists 无超过 80 列的行；clang++ -fsyntax-only 对 file.cpp 零告警；C++ 272 项通过
- feat[multi]:时区模块自带 TZif 解析并统一 offset_info
  - 工单：#152
  - 变更概述：Python 的 tzif.py 按 RFC 8536 解析 v1–v4（两份头、32/64 位块、缩写表与 POSIX 尾部），Tzif 同时实现 tzinfo；新增 offset_info 一次给出偏移、缩写与 isdst，Rust 用 jiff、Go 用 Zone 与 IsDST，C++ / Zig 扩展自解析器保留缩写与尾部名字；固定偏移的缩写为 UTC 与 -08 / +08
  - 文件范围：panshi/data/{tzif,zone}.{py,rs,go,h,cpp,zig}、各侧用例、zone_samples.json、zone.md、README.md
  - 语义一致：598 个时区、1,597,679 个探测点上 offset / 缩写 / isdst / to_timestamp 差异为 0；fold 与 classify_local 各 2 条豁免（America/Nuuk 2023 年无夏令时，文件末条转移与尾部名义换季重合）
  - 其他说明：样本新增 Test/Posix（只有 POSIX 尾部、没有转移表）与 infos 段；Python 解析不再经过 zoneinfo，1970 年之前的负时间戳照常可查
  - 验证：Python 71 项；Rust 96 项；Go 7 项；C++ 30 项；Zig 7 项；ruff / pyright / cargo fmt / clippy / gofmt / go vet / clang-format / zig fmt 全部干净
- feat[multi]:时区模块补 load_posix 与区间转移查询
  - 工单：#152
  - 变更概述：新增 load_posix 按 POSIX TZ 字符串取时区（不读盘，残缺规格直接报错）；新增 transitions 返回区间内偏移、缩写或 DST 标志发生变化的时刻，转移表之外按尾部规则推算；五侧同名同义，Go 因标准库尾部解析过宽，先做严格校验再交给 LoadLocationFromTZData
  - 文件范围：panshi/data/{tzif,zone}.{py,rs,go,h,cpp,zig}、各侧用例、zone_samples.json、zone.md、README.md
  - 语义一致：样本新增 posix 四条规格与 transitions 三个区间，五侧逐条一致；阶段 A 的 1,597,679 点对拍重跑，offset / 缩写 / isdst / to_timestamp 仍为 0 差异，fold 与 classify_local 各 2 条既有豁免
  - 其他说明：闰秒按 wheel 现状（598 个文件 leapcnt 全为 0）不做补偿，解析时按长度跳过并登记 TODO；Python 的 POSIX 解析改为严格模式，残缺尾部不再静默退化
  - 验证：Python 87 项；Rust 97 项；Go 8 项；C++ 37 项；Zig 8 项；ruff / pyright / cargo fmt / clippy / gofmt / go vet / clang-format / zig fmt 全部干净
- docs[data]:时区路线图补 offset_info、transitions 与 load_posix
  - 工单：#152
  - 变更概述：zone.md 的当前位置段落列出阶段 B / C 新增的三个入口，与实际能力一致
  - 文件范围：panshi/data/zone.md
  - 验证：文档改动，无代码影响
- release version 0.2.84

## [0.2.83] - 2026-11-29
### Changed
- fix[python]:sdist 改为包含式清单，只打包 Python 源码与包数据
  - 工单：142
  - MANIFEST.in 先用 global-exclude * 清空 setuptools_scm 文件查找器塞进来的 SCM 文件，再按清单加入要随包分发的内容
  - sdist 由 280 个文件降到 209 个：去掉 third_party 归档，以及 panshi/mpr 下的 .rs/.go/.cpp/.h/.zig、Cargo.toml、CMakeLists.txt、conanfile.py、build.zig(.zon)、.clang-*、.vscode-*
  - 随包数据显式登记 notices-template.md 与 zone_samples.json；THIRD-PARTY-NOTICES.md 随源码分发，许可证全文归档不进包
  - 删除已失效的 mpr/_version.py 排除项：该文件已不再生成
  - 验证：wheel 内容前后完全一致；由新 sdist 重建 wheel 并 pip install 后 import panshi, mpr 正常
- feat[python]:发布工具在构建后校验 sdist 只含 Python 源码与包数据
  - 工单：143
  - 新增第 6 步「校验 sdist 内容」：按语言归集其它语言的源码后缀与构建清单，出现未声明的条目即失败并列出命中文件
  - 支持 [tool.labs-publish] languages 声明随包分发的其它语言（rust / go / c++ / zig / java / kotlin / c#），声明后整组放行，未知名报错
  - build-system 出现 maturin / setuptools-rust / scikit-build / setuptools-zig 等后端时，失败信息提示去声明对应语言，不自动放行
  - 步骤数 8 改为 9，README、包说明与模块说明同步
  - 验证：publish_test 6 条通过；改前 sdist 命中 54 个、改后 0 个；ruff / pyright 无报错
- chore[rust]:升级依赖要求并把过程宏迁到 syn 3
  - 工单：144
  - Cargo.toml 的 zip 下限由 9.7 抬到 9.9；syn 由 2 升到 3，其余依赖的兼容范围已覆盖最新版，不动
  - crates/macros 按 syn 3 的 ItemFn 新增字段调整解构（补 ..），宏生成结果不变
  - 重跑 labs-license-audit rust：THIRD-PARTY-NOTICES.md 与 third_party/licenses/rust/ 收敛到 Cargo.lock 当前版本
  - 验证：cargo test --workspace 通过；cargo clippy --workspace --all-targets -- -D warnings 与 cargo fmt --check 干净
- release version 0.2.83

## [0.2.82] - 2026-11-29
### Changed
- fix[python]:Rust 闭包解析固定按已提交 Cargo.lock 取数
  - handlers/rust.py 的 cargo metadata 补 --locked，锁与清单不同步时命令失败，不再就地重写目标项目的 Cargo.lock
  - 失败改抛 SystemExit 并提示先用 cargo update / cargo build 同步，与 go 侧 -mod=readonly 同义
  - 模块行为说明补上 --locked 口径
  - audit_test.py 新增 RustMetadataTest：断言命令含 --locked、失败提示含 Cargo.lock
  - 验证：pytest panshi/tool/license/audit/audit_test.py -q 99 passed；在 quant1x 重跑 rust 子命令退出码 0、产物字节不变
  工单：#140
- fix[python]:工具链失败统一抛 RuntimeError，修正 --locked 用例的异常类型
  - 工单：139
  - go.py / cpp.py 的 raise SystemExit 改为 RuntimeError，cli 的 except Exception 才能兜住并继续其余语言
  - rust 侧失败同口径：f11fb08 的提交信息写的是 SystemExit，实际代码已为 RuntimeError，此处据实订正说明
  - test_locked_failure_asks_to_sync 改断言 RuntimeError；新增 HandlerFailureTest 覆盖 go list 与 conan 失败
  - 验证：python -m panshi.tool.license.audit.audit_test 101 用例通过；python -m panshi.tool.license.audit rust 退出码 0 且 THIRD-PARTY-NOTICES.md 无变化；ruff / pyright 无报错
- docs[rust]:订正 rust-toolchain.toml 注释的前提与错误断言，同步 Rust 版本基线
  - 工单：141
  - 头部补上 rustup 代理前提（PATH 上的 cargo / rustc 为 shim），去掉无法兑现的 CI / 生产一致性保证
  - 删掉「1.100.0 起完整支持 edition 2024」的错误断言（edition 2024 在 1.85.0 已稳定）
  - rust-analyzer 段的报错改为 proc-macro ABI 不一致，不再误写成 invalid metadata version
  - CONTRIBUTING.md 最低版本表的 Rust 由 1.98.1 改为 1.100.1
- release version 0.2.82

## [0.2.81] - 2026-11-29
### Changed
- fix[python]:骨架待办改为条件登记，元数据齐备时不再写待办文件
  - 工单：138
  - 删除无条件的 TEMPLATE_TODO，改为 meta_todo 按缺失项判断
  - 头部项目名 / 版权持有人 / SPDX 齐备时不登记待办，THIRD-PARTY-TODO.md 不被写出
  - 缺项时文案点明缺失字段与补全位置（pyproject.toml / Cargo.toml / pom.xml）
  - 新增用例覆盖元数据齐备时 issues 为空；NoticesTemplateTest 9 条通过
  - 验证：python -m panshi.tool.license.audit.audit_test 通过，ruff / pyright 无报错
- release version 0.2.81

## [0.2.80] - 2026-11-29
### Changed
- fix[python]:合规骨架按目标项目填充项目信息并订正 LICENSE 版权人
  - 工单：137
  - 根 LICENSE 版权人与 pyproject 的 [project].authors 对齐为 Quant1X <wangfengxy@sina.cn>
  - notices-template.md 的项目名 / 版权持有人 / 许可改为占位符，由 write_template 按目标仓库的标准项目配置填充，取不到时退化为中性表述
  - 模板内「本仓 conanfile.py / go.mod / pom.xml」等只对本仓成立的状态断言改为条件表述，去掉归档组件数
  - project_meta.MetaSource 增加项目名，三个解析器分别取 pyproject / Cargo.toml / pom.xml 的 name
  - 验证：python -m panshi.tool.license.audit.audit_test 与 python -m panshi.tool.license.header.header_test 通过，ruff / pyright 无报错
- release version 0.2.80

## [0.2.79] - 2026-11-29
### Changed
- chore[mutil]: 更新rust工具链版本到1.100.1
- release version 0.2.79

## [0.2.78] - 2026-11-28
### Changed
- fix[python]:清理 audit_test 的 pyright 类型告警
  - 工单：134
  - 测试里的 fake _Dist 显式 cast 为 Distribution, 满足 _metadata_homepage 的参数类型
  - parse_pkg_licenses / fetch_pkg_licenses 的可空返回值改用 assert 收窄后再解包与下标
  - 验证: pyright panshi/tool/license/audit/audit_test.py 0 报错; audit_test 89 项通过; ruff check 通过
- fix[python]:归档清理只删除本工具声明过的组件
  - 工单：135
  - notices.py: 新增 component_names, 只从声明文件机器围栏区段读组件名, 作为归档清理的管理面
  - archive.py: prune_undeclared 增加 managed 参数, 目录须在旧机器区段出现过且不在本次声明面才删除; vendored/人工表目录永不清理, managed 为空时不删
  - cli.py: 收尾清理传入 notices.component_names 得出的管理面
  - audit_test.py: 覆盖 vendored 目录保留、旧机器区段限定清理范围、managed 为空不删
  - handlers/python.py: scan_third_party_imports 的 extra 参数改为 set | None, 消除 pyright 类型告警
  - 验证: audit_test 93 项通过; ruff check 与 pyright 均 0 报错
- release version 0.2.78

## [0.2.77] - 2026-11-28
### Changed
- fix[python]:Rust 闭包组标题改用真标题消除 MD036
  - 工单：133
  - notices.py: 闭包组标题由整行加粗改为 `###` 真标题, 新生成文件不再触发 MD036
  - _parse_closure 兼容旧版加粗标题, 旧文件重跑时注文与组件行序照常继承并平移
  - THIRD-PARTY-NOTICES.md: 重跑 rust 审计, 14 个组标题全部转为 `###`
  - audit_test.py: 新增真标题渲染与旧加粗兼容解析用例
  - 验证: python -m panshi.tool.license.audit.audit_test 89 项通过; ruff check 通过
- release version 0.2.77

## [0.2.76] - 2026-11-27
### Changed
- feat[python]:各语言许可证审计自动补齐文本与版权/主页
  - 工单：132（关联 130、131）
  - license_text.py: 新增共用的版权行提取、SPDX 官方文本下载（GitHub 走代理）与全文读取, 各语言 handler 复用
  - go: 归集改为包依赖（-deps -test）, 缓存缺源码时按 pkg.go.dev 模块页/包页/无版本页回退, 修正 BSD-3 判定, 版权行与 pkg.go.dev 主页自动填表
  - python: dist-info 缺文本时按元数据 SPDX 类型取官方文本, 主页取 Project-URL, import 名经 packages_distributions 映射, build-system.requires 视为已声明
  - rust: 本地无缓存时下载 .crate 并按 Cargo.lock sha256 校验, 仍无文本取 SPDX 官方文本; 履行注文按表达式自动生成, 仅 copyleft OR 组留待办
  - cpp/java: 缺文本时按配方 license / POM licenses 取 SPDX 官方文本, 版权行与 homepage/url 自动填表; Java 扫描目录与内部包按仓库实际布局推导
  - 文档、notices 模板与 THIRD-PARTY-NOTICES.md 同步自动补取口径
  - 验证: python -m panshi.tool.license.audit.audit_test 88 项通过; ruff check 通过; quant1x 全语言审计退出码 0 且待办清零
- release version 0.2.76

## [0.2.75] - 2026-11-27
### Changed
- fix[python]:go 许可证审计改为只读扫描模块缓存
  - 工单：129
  - handlers/go.py: 改为 go list -mod=readonly -m -json all 取构建列表, 从模块缓存根目录读 LICENSE/LICENCE/COPYING/UNLICENSE 并识别 SPDX 类型, 删除 go-licenses 与自动 go install
  - 依赖信息不全时直接失败并提示先 go mod tidy, 不再改写目标项目的 go.mod/go.sum；归档按模块路径落盘并清理已移除模块的目录
  - audit_test.py: 新增类型识别、JSON 流解析、只读参数、归档复制与清理、空构建列表清理等用例
  - README / docstring / notices 模板 / THIRD-PARTY-NOTICES.md 同步为模块缓存口径
  - 验证: python -m panshi.tool.license.audit.audit_test 65 项通过; ruff check 通过; -mod=mod 探针上 go.mod/go.sum 字节不变
- release version 0.2.75

## [0.2.74] - 2026-11-27
### Changed
- fix[python]:发布工具上传时按项目根给出 dist 下的发行物路径
  - 工单：128
  - upload() 传给 twine 的改为 relative_to(root) 的路径, 不再只传文件名导致 twine 在项目根找不到 dist/ 里的发行物
  - README 第 7 步的命令样例同步为 dist/<发行物>
  - 新增 panshi/tool/publish/publish_test.py: 断言交给 twine 的每个路径按 cwd 拼出都指向存在的文件
  - 验证: python -m panshi.tool.publish.publish_test 与 python -m panshi.tool.version_test 通过; pyright 与 ruff 对 panshi/tool/publish 零报错; 旧实现下该用例失败
- release version 0.2.74

## [0.2.73] - 2026-11-27
### Changed
- fix[python]:修正 labs/formula 指标函数的类型检查与单行语句告警
  - 工单：127
  - formula.py: Series.values 改为 to_numpy()(20 处), 常量窗口进入 rolling/range 前收敛为 int(6 处), 7 处单行语句拆行
  - formula_plus.py: HHV/LLV 同口径修正, 删除 3 条失效的 # type: 注释, 2 处单行语句拆行
  - pyproject.toml: pyright extraPaths 增加 ../quant1x, 覆盖可编辑安装不提供静态导入路径的情况
  - labs/formula/__init__.py: 通配重导出补 noqa 说明
  - 验证: python -m pyright labs/formula 零报错; python -m ruff check . 通过; 76 个函数与改前版本逐值对拍一致
- release version 0.2.73

## [0.2.72] - 2026-11-27
### Changed
- fix[python]:发布工具日志改为一步一行, 去掉空行与耗时
  - 工单：125
  - 快步骤只占一行 `[n/8] 标题: 结果`；构建与上传先打表头，子进程输出跟在其后，结束补 `[ OK ] 结果`
  - 去掉步骤之间的空行与每步耗时；失败行统一为 `[FAIL] 第 n/8 步 标题: 原因`
  - 清理步骤不再逐条打印删除项，只报删除项数；只读位处理与查重不再另打过程行
  - 文档同批：README 的终端输出示例改为紧凑格式
  - 验证：`--dry-run`、样例工程全流程（上传打桩）、`--skip-clean` + `--allow-existing`、版本已存在与构建失败两条失败路径
- fix[python]:发布失败同样清理构建残留
  - 工单：125
  - 去掉失败后“保留 dist/ 供排查”的行为：除 --skip-clean 外，成功与失败都清掉 dist/、*.egg-info、build/ 与解包残留
  - 清空后的 build/ 目录一并删除，仍留着别的工具产物时不动
  - 失败清理前先去掉只读位，避免 Windows 上删除失败留下半截目录
  - 文档同批：README 的失败口径、build/ 清理约定与实现同步
  - 验证：样例工程在版本已存在(退出码 2)与构建失败(退出码 1)后只剩源文件；--skip-clean 下产物仍保留
- fix[python]:发布工具改为逐行转发子进程输出
  - 工单：126
  - build/twine/pip 的 stdout 与 stderr 合并后由工具读出来逐行打印，不再继承控制台：终端始终只有一个写入者，去掉“子进程整块倒出输出后立刻退出”的时间窗（VS Code / Zed 的 ConPTY 在该窗口丢尾部）
  - 子进程环境加 PYTHONUNBUFFERED=1，输出按行到达而不是攒到退出
  - 行内回车只保留最后一段，进度条覆盖不在日志里留裸 \r
  - 文档同批：README 终端输出说明与模块文档同步
  - 验证：样例工程全流程输出完整，构建期逐行实时（同一子进程三行输出分别在 0.06/0.66/1.26s 到达）；版本已存在与构建失败退出码不变；ruff 与 version_test 通过
- fix[python]:发布工具退出前等终端排空, 不再丢尾部日志
  - 工单：126
  - 在 mpb 工程上复现并量出：VS Code 里丢的正好是最后 24 行 / 926 字节，即进程退出时还没被 ConPTY 转发完的尾部
  - 输出接在终端上时，flush 后停 0.3 秒再退出，让终端把最后几行渲染完；重定向到文件或管道时不停
  - 文档同批：README 的终端输出说明补上这次停顿的原因
  - 验证：tty 下 0.30s、非 tty 0.00s；成功路径与失败路径输出完整、退出码不变；ruff 与 version_test 通过
- fix[python]:发布工具按终端宽度折行, 避免控制台改用绝对光标
  - 工单：126
  - 用 ConPTY 抓到终端实际收到的字节流: 输出本身完整, 但 build 有一条 144 字符的长行, 写满最后一列后 conhost 发 ESC[<row>;<col>H 按屏幕坐标重绘, 终端对这种回跳处理不一致时, 后面的输出就被画花或看不见
  - 所有日志改为按显示宽度折行(全角算两列), 并留两列余量; 重定向到文件或管道时不折
  - 验证: 同一份 mpb 发布在 ConPTY 下重跑, 除启动序列外不再出现 ESC 定位序列, 尾部 24 行与结尾横幅完整; ruff、version_test 通过
  - 文档同批: README 终端输出与模块文档补充折行原因
- refactor[python]:发布工具不再接管子进程输出
  - 工单：126
  - _run 改回直接继承控制台: 接管 stdout 后子进程会把它当管道、自己改成块缓冲, 输出攒成一批才出现, 反而更不像实时
  - 去掉转发专用的 Steps.output、PYTHONUNBUFFERED 与相关说明; 子进程的 stderr 也不再被合并到 stdout
  - 保留每步一行、按终端宽度折行、退出前排空
  - 验证: 样例工程全流程输出完整, 版本已存在仍为退出码 2; ruff 与 version_test 通过
- fix[python]:子命令结束后立刻刷新 stdout, 子进程不再缓冲输出
  - 工单：126
  - _run 在子进程返回后立刻 sys.stdout.flush(), 本进程的缓冲不留到退出
  - 子进程环境加 PYTHONUNBUFFERED=1: 不设的话子进程按 8KB 块缓冲攒到退出才写, 那一批正好撞上终端丢尾部的时机
  - 文档同批: README 终端输出说明补充子进程不缓冲
  - 验证: 样例全流程与版本已存在路径输出完整、退出码不变; ruff 与 version_test 通过
- fix[python]:子进程改为 -u 运行并把 bufsize 设为 0
  - 工单：126
  - Python 子进程的命令行插 -u: 标准流缓冲为 0, 写一行落一行, 不把最后一批攒到退出
  - subprocess.run 显式传 bufsize=0
  - 验证: 样例全流程输出完整, 命令回显为 python -u -m build --sdist --wheel; ruff 与 version_test 通过
- release version 0.2.72

## [0.2.71] - 2026-11-27
### Changed
- add[python]: 新增myTT代码
- fix[python]:发布工具按八步输出进度与成功失败结论
  - 工单：125
  - 每步先打 `[n/8] 标题`，结束打 `[ OK ]` / `[WARN]` / `[FAIL]` 并带该步耗时；序号固定，被参数跳过的步骤照样占号
  - 失败行写明第几步失败，构建之后失败时提示 `dist/` 的保留位置；成功结尾给包名、版本与总耗时
  - 所有日志行 flush，修正重定向与管道下 `[n/8]` 表头被 build 输出挤到后面、顺序颠倒的问题
  - 子进程命令以 `$ ` 回显；只读位处理与 PyPI 查重动手前先说明，去掉 pip 升级成功即报“已是最新”的不实结论
  - 文档同批：README 步骤表改为八步并补成功/失败示例，包文档由“五步”改为八步
  - 验证：`python -m panshi.tool.publish --dry-run`、样例工程全流程（上传打桩）、版本已存在/构建失败/根目录缺失三条失败路径、`python -m panshi.tool.version_test` 均符合预期
- release version 0.2.71

## [0.2.70] - 2026-11-25
### Changed
- feat[python]:新增多版本体系解析与排序模块 vercmp
  #122

  - 新增 mpr/base/vercmp.py:支持 SemVer、PEP 440、Go 工具链、Debian、RPM、Maven 与纯数字多段七种体系的解析、规范化与排序
  - 提供 Version、parse_version、compare_versions、sort_versions 入口;跨体系拒绝比较,非法输入抛 VersionError
  - 补 mpr/base/vercmp_test.py 共 55 项用例与五节模块档案 vercmp.md
  - 更新 mpr/base/README.md 与 _api.py 的模块清单和按需加载表
- fix[cpp]:消除 conanfile.py 的 pyright 类型误报
  #123

  - requirements() 与 layout() 用 cast(Any, ...) 取 self.requires / self.settings 的运行时形态, 不改变运行时行为
  - msvc 分支对 settings.compiler 再 cast 一次, 抵消 pyright 在等值比较后的 Literal 收窄
  - 验证: python -m pyright conanfile.py 0 errors; ruff 通过; conan inspect 输出不变
- refactor[mpr]:将 file.py 并入 filesystem.py
  #124

  - 删除 mpr/base/file.py;app.py / base.py / logger.py 改用 filesystem.homedir()
  - _api.py 的 mkdirs / touch / homedir 导出改指向 filesystem, README 文件表与示例同步
  - 行为变化: 不再识别 QUANT1X_HOME / GOX_HOME, 统一 PANSHI_HOME > HOME > USERPROFILE > 临时目录
  - 验证: python -m mpr.base.dotenv_test 17 项、hotreload_test 7 项通过; ruff 与 pyright 无报错
- release version 0.2.70

## [0.2.69] - 2026-11-23
### Changed
- feat[python]:license-header 支持 Zig 源码
  - 工单：121
  - 新增 ZigHandler：注释符 `//`, 扩展名 `.zig`, 头部两行行注释, 与 Rust/Go 同构; `//!` 容器级文档注释允许被头部前置
  - 扩展名表注册 ZigHandler, handlers 包文档与 __all__ 同步
  - 遍历剪枝增加 `.zig-cache` / `zig-out`, 避免给生成的 `dependencies.zig` 写头
  - header README 与 handlers README 同批更新语言表、剪枝清单与目录结构
  - 补 build.zig 头部: 仓库内唯一缺头的 Zig 文件, 其余 18 个已含目标头部
  - 验证: python -m panshi.tool.license.header --check 由 294 增至 314 个文件全部通过; python -m panshi.tool.license.header.header_test 17 项通过; zig build test 通过; ruff check 与 pyright 对改动目录零报错
- release version 0.2.69

## [0.2.68] - 2026-11-23
### Changed
- feat[python]:labs-git-issue show 打印工单正文
  - 工单：#120
  - _print_issue 增 body 参数：show 在属性行之后原样打印正文，空正文不留空段；create / edit 的回显仍只打属性
  - README 维护段的 show 注释补「与正文」，实现与「单张的全部字段」的定位对齐
  - 用例：show 带出正文、空正文止于链接两条
  - 验证：python -m panshi.tool.git.issue.issue_test 33 条通过；ruff check 两个文件通过；cd foundations 后 python -m panshi.tool.git.issue show --index 120 打出正文，全程未传 --host / --repo / 令牌
- release version 0.2.68

## [0.2.67] - 2026-11-21
### Changed
- fix[python]:标准流固定 UTF-8, 输出不再跟随控制台代码页
  - 工单：119
  - 新增 mpr/base/console.py 的 utf8_stdio(), 把标准输入 / 输出 / 错误切到 UTF-8; 幂等, 标准流缺失或不可重配时保持原样
  - 八个入口在 main() 起始处调用: git/issue、git/pr、publish、license/header、license/audit、run_module、vscode_sync 与 python -m panshi.tool
  - license/audit 四个 handler 与 rust 里的内联副本删除, 统一到同一实现
  - 文档同批: mpr/base 与 panshi/tool 的 README 各补一行, CONTRIBUTING 5.7 补入口约定
  - 验证: python -m mpr.base.console_test 与 issue/sync/pr/audit/header/layers/jsonc/vendored/version 用例通过; 重定向与管道下 encoding 均为 utf-8, 8 个入口 --version 正常, ruff 无告警
- release version 0.2.67

## [0.2.66] - 2026-11-19
### Changed
- build[zig]:补 build.zig
  - 工单：#118
  - 暴露 panshi_data（root zone.zig）/ mpr_flag / mpr_argparser / mpr_globmatch 模块
  - zig build test 跑 6 个离线用例；test-live 单独跑真实下载，默认不执行
  - AGENTS 的 Zig 用例命令改为 zig build test
  - 验证：zig build test 与 test-live 通过；zig fmt --check 与 zig ast-check 通过
- release version 0.2.66

## [0.2.65] - 2026-11-19
### Changed
- build[zig]:补 build.zig.zon 骨架
  - 工单：#117
  - 新增根目录 build.zig.zon：name = .foundations、fingerprint 固定、version 0.0.0、
    minimum_zig_version 0.17.1、dependencies 为空；paths 纳入 mpr / panshi/data / LICENSE
  - .editorconfig 的 C++ 与源码扩展名去掉 .hpp，.zon 归入 Zig 的 4 空格规则；
    .gitattributes 为 *.zon 加 text eol=lf
  - 验证：zig ast-check 与 zig fmt --check 对 build.zig.zon 通过
- release version 0.2.65

## [0.2.64] - 2026-11-19
### Changed
- refactor[python,rust,go]:补齐 tzif 读取模块
  - 工单：#115
  - 三侧新增 tzif 模块：只做「TZif 字节 → 运行时对象」，解析分别委托 zoneinfo / jiff /
    time.LoadLocationFromTZData；不重复实现解析器
  - zone 的加载改走各自的 tzif.parse / Parse；C++ / Zig 的 tzif 仍自解析
  - 文档：data/README 与 zone.md 写明五侧 tzif 的分工
  - 验证：python / cargo / go 用例全过；ruff / pyright / cargo fmt / gofmt 通过
- refactor[cpp]:头文件扩展名统一为 .h
  - 工单：#116
  - mpr 与 panshi/data 的 11 个头文件由 .hpp 改为 .h，包含与文档引用同步
  - CONTRIBUTING 增加硬规定：本仓自有 C++ 源码的头文件一律 .h，禁止 .hpp；
    许可证工具对外支持的扩展名不在本条范围
  - 验证：cmake 构建通过；ctest 5 项全过；python -m panshi.tool.license.header.header_test 通过
- release version 0.2.64

## [0.2.63] - 2026-11-19
### Changed
- feat[python]:tzdb 自建与托管模式，zone 增加加载与墙钟换算
  - 工单：#105
  - 数据源改为 PyPI tzdata wheel：首次使用时下载并解出 TZif 到缓存目录，每天最多探测一次，
    按索引给出的 sha256 校验，解到临时目录后整体改名并原子切换 current，旧版本保留
  - 冷启动不看探测标记，没有数据就每次尝试；显式设置 PANSHI_TZDB_DIR 即托管模式，只读、
    不探测、不下载、不建目录，缺数据直接报错
  - 只落 TZif 与 tzdata.zi 里的 IANA 版本：其它条目（__init__.py、*.tab、leapseconds）跳过；
    zip 条目挡住绝对路径、..、反斜杠与冒号
  - zone 新增 load / offset_at / classify_local / to_timestamp；UTC 与 Etc/GMT±n 直接构造，
    不触发下载；缺口与折叠分开回答，取值按 PEP 495 的 fold=0
  - workday / trading_calendar / holiday._api / cache.cron 的 ZoneInfo 调用改走 zone.load；
    cron 的缺省时区改用 datetime.timezone.utc，用例改用 Etc/GMT-8 以保持离线
  - 文档：新增 zone.md（路线图、功能、依赖、测试、TODO 与缓存契约），同步 data/README、
    workday.md、cache.md；THIRD-PARTY-NOTICES 增「运行时获取的组件」人工条目
  - 验证：python -m panshi.data.zone_test 47 项、python -m panshi.cache.cron_test、
    python -m panshi.cache.store_test 全过；ruff / pyright 无告警；真实下载落 598 个 TZif，
    IANA 版本按 tzdata.zi 首行写入 iana
- feat[python,rust]:tzdb 落地 Rust 侧并统一模块名
  - 工单：#105
  - Rust 侧新增 panshi/data/tzdb.rs 与 zone.rs：与 Python 同一份缓存契约（托管模式、每日探测、
    sha256 校验、只落 TZif、记录 IANA 版本、原子换目录、文件锁），TZif 由 jiff 解析
  - 移除 chrono / chrono-tz（chrono 已被 RUSTSEC-2026-0543 标为 unmaintained）：cron、store 与
    过程宏用例改用 jiff；next_after 的入参与返回值统一为 Timestamp，删除同义的 next_after_utc
  - tzdb 引导新增 ureq / serde_json / zip / sha2；jiff 关闭内置数据源，只读自建缓存
  - Python 的 _tzdb.py 改名 tzdb.py：跨语言同一语义的词干必须一字不差（CONTRIBUTING §3.2），
    私有性改由 __all__ 与模块文档表达
  - 文档：zone.md 的路线图 / 功能表 / 依赖 / 测试 / TODO 按 Rust 落地更新；cache.md、两份 README、
    macros/README、CONTRIBUTING §5.6 同步
  - 依赖台账：labs-license-audit rust 刷新，移除 chrono 系归档，新增依赖的许可证目录，
    r-efi 补 MIT / Apache-2.0 / LGPL-2.1 全文，新许可证组补履行注文，待办清零
  - 验证：cargo test --workspace（panshi 22、mpr 96）全过；cargo fmt --check 与
    clippy -D warnings 通过；python -m panshi.data.zone_test 47 项、panshi.cache.cron_test、
    panshi.cache.store_test 全过
- test[rust]:补 tzdb 真实下载用例
  - 工单：#105
  - 新增 #[ignore] 的 live_download_from_pypi：临时 PANSHI_HOME 下从 PyPI 实拉一次，
    覆盖探测 / 下载 / 解压 / 换目录 / IANA 版本落盘
  - zone.md 的用例数与 TODO 同步，删掉「Rust 下载路径无用例」
  - 验证：cargo test -p panshi --lib data::zone -- --ignored 通过；cargo fmt --check 与
    clippy -D warnings 干净
- feat[python]:zone 暴露全量时区清单，地区映射移交业务
  - 工单：#107
  - zone 新增 zones() 与 contains()：598 个时区名可枚举、可判断；固定偏移直接为真，不触盘
  - 安装 wheel 时把 tzdata/zones 落到 <版本>/zones；老缓存没有清单时退化为遍历 zoneinfo
  - timezone_of 与那张 20 条表移到 region.py，明确标注为业务默认映射；workday /
    trading_calendar / holiday._api 改从 region 导入，行为不变
  - zone 不再承载地区映射；Rust / Go 尚未同步 zones / contains，已在 zone.md 标注（#107）
  - 验证：python -m panshi.data.zone_test 50 项、python -m panshi.data.region_test 3 项、
    panshi.cache.cron_test 与 store_test 全过；ruff / pyright 无告警；真实下载后 zones() 返回
    598 项且有序
- feat[rust]:同步全量时区入口，地区映射移交业务
  - 工单：#108
  - zone 新增 zones() 与 contains()：全量清单来自 <版本>/zones，缺清单时遍历 TZif 目录
  - tzdb 安装时把 tzdata/zones 落到 <版本>/zones，与 Python 同布局
  - timezone_of 与那张表移到 region.rs，标注为业务默认映射；zone 不再承载地区映射
  - zone.md 的路线图 / 功能表 / 两层 API / TODO 同步；Go 的缺口保留（#106）
  - 验证：cargo test -p panshi 25 通过、1 忽略；真实下载用例（--ignored）通过，zones() 取到
    全量清单并可用于 contains；cargo fmt --check 与 clippy -D warnings 干净
- feat[go]:tzdb 的 Go 对等实现与全量时区入口
  - 工单：#106
  - 新增 panshi/data/zone.go 与 tzdb.go：与 Python / Rust 同一份缓存契约（托管模式、每日探测、
    sha256 校验、只落 TZif、IANA 版本、原子换目录、文件锁），只用标准库
  - zone 提供 Zones / Contains：清单来自 <版本>/zones，缺清单时遍历 TZif 目录；固定偏移不触盘
  - timezone_of 与那张表放到 region.go，标注为业务默认映射；zone 不再承载地区映射
  - 用例：zone_test.go 覆盖码表之外的固定偏移 / 非法名 / 缺口折叠 / 托管目录 / 全量清单，
    region_test.go 覆盖映射；TestLiveDownload 默认跳过，PANSHI_LIVE_TZDB=1 时跑真实下载
  - zone.md 的路线图 / 功能表 / 两层 API / 测试 / TODO 同步，data/README 更新
  - 验证：go test ./... 全过；gofmt -l 无输出；go vet 无告警；真实下载用例通过，清单 > 500 项
- feat[cpp]:tzdb 的 C++ 对等实现与全量时区入口
  - 工单：#109
  - 新增 panshi/data/tzdb.{hpp,cpp}：与三侧同一份缓存契约（托管模式、每日探测、sha256、
    只落 TZif、IANA 版本、zones 清单、原子换目录、文件锁），依赖 libcurl / openssl /
    rapidjson / minizip
  - 新增 tzif.{hpp,cpp}：RFC 8536 TZif v1/v2/v3 解析（转移表 + POSIX footer）；标准库没有
    从自建目录加载的接口，date 的 manual 模式读的是 IANA 源码，均不采用
  - 新增 zone.{hpp,cpp} 与 region.{hpp,cpp}：zones / contains / load / offset_at /
    classify / to_timestamp；地区映射属业务口径
  - CMake 注册 panshi_data 与 panshi_data_zone_test；22 条离线用例，仓库不存 TZif 字节
  - 文档：zone.md 的四侧对照、依赖理由与测试行；data/README 更新
  - 台账：labs-license-audit cpp 刷新，rapidjson 许可证人工补录，待办清零
  - 验证：cmake 构建通过；ctest -R panshi_data 通过；clang-format --dry-run -Werror 通过
- feat[zig]:zone 计算层与只读 tzdb 缓存
  - 工单：#110
  - 新增 tzif.zig：TZif v1/v2/v3 解析（转移表、类型记录、POSIX footer）
  - 新增 zone.zig：Cache(io/allocator/base) + load / zones / contains / ianaVersion；
    Zone 提供 offsetAt / classify / toTimestamp；固定偏移不触盘
  - 新增 region.zig：业务默认映射，表外返回 UTC
  - 新增 zone_test.zig：6 条离线用例，现拼 TZif，仓库不存二进制
  - 文档：zone.md 填 Zig 列并标注只读缓存；data/README 更新
  - 验证：zig test panshi/data/zone_test.zig 6 条通过；zig fmt --check 通过
  - 下载引导不在本次范围，另开 #111
- test[python,zig]:zone 计算层跨语言对拍样本
  - 工单：#112
  - Python 新增 --write-samples：输出 zone_samples.json，含两个合成 TZif 的 SHA-256、清单、
    偏移用例与墙钟(分类 + 时间戳)用例
  - 常规用例重新计算并与样本比对，防止代码与样本漂移
  - Zig 读同一份 JSON：先比对 TZif 字节摘要，再逐条断言偏移 / 分类 / 时间戳
  - 文档：zone.md 的测试段写明样本来源与用法
  - 验证：python -m panshi.data.zone_test 全过；zig test 7 条全过；ruff 通过
- test[rust,go,cpp]:zone 用例接入 Python 对拍样本
  - 工单：#113
  - Rust / Go / C++ 读 zone_samples.json：先比对 TZif 的 SHA-256，再断言清单、偏移与墙钟
  - Rust 用 serde_json + sha2；Go 用 encoding/json + crypto/sha256；C++ 用 rapidjson + EVP
  - CMake 为测试传入源码根，供定位样本
  - zone.md 的用例数与契约测试段同步
  - 验证：python / cargo / go / ctest / zig 五侧用例全过；clang-format 通过
- feat[zig]:tzdb 下载引导
  - 工单：#111
  - 新增 tzdb.zig：缓存根、每日探测、std.http.Client 下载、std.zip 解包、sha256 校验、
    只落 TZif、IANA 版本、原子换目录；显式接收 io / allocator / base，不读环境变量
  - zone.zig 的 Cache 增加 managed：托管模式只读；load / zones / ianaVersion 走 tzdb.ensure
  - 真实下载用例 tzdb_live_test.zig（手动运行）：下载后 Asia/Shanghai 可用、清单 > 500
  - 文档：zone.md 五侧全部「已落地」，Zig 的差异（显式 base、锁不清理陈旧）写明
  - 验证：zig test zone_test 7 条、tzdb_live_test 1 条；python / go / ctest 全过；zig fmt 通过
- fix[zig]:清理陈旧的 tzdb 锁
  - 工单：#114
  - 锁创建遇到 PathAlreadyExists 时读 mtime，超过 10 分钟删除并重试，与其余四侧一致
  - zone.md 去掉 Zig 的「锁无陈旧清理」差异
  - 验证：zig test zone_test 7 条、tzdb_live_test 1 条；zig fmt 通过
- release version 0.2.63

## [0.2.62] - 2026-11-19
### Changed
- docs[multi]:明确本仓是 Quant1X 组织的并行研究项目
  - 工单：#104
  - README 新增「与组织内其它项目的关系」：本仓为 Quant1X（鲲腾）组织内其它项目（如集成项目
    quant1x、工具库 mopr）做功能研究与试错，语义先在这里成形，稳定后由对方按需迁入
  - 三条边界：仓内自足（不依赖组织内其它项目的实现）、允许阶段性重复（本仓负责试错与收敛）、
    迁出即各自发展（不做跨仓双向同步）
  - CONTRIBUTING §1 补同口径一段作为契约侧出处；AGENTS 保持只做入口索引
  - 验证：仅 Markdown 改动；labs-license-header --check 267 个文件通过
- release version 0.2.62

## [0.2.61] - 2026-11-19
### Changed
- docs[multi]:globmatch 与忽略清单文档去掉 gitignore 参照
  - 工单：#101
  - 规则只按自身名字描述：锚定仓库根的 glob，`**` 为 globstar（零到多段），与 Python 3.13
    PurePath.full_match()、bash globstar 同义；删除与 .gitignore 的同义比较、「不支持 ! /
    结尾 /」的负向清单
  - globmatch.md §5 去掉「补齐 gitignore 写法」的待办行，§1 的下一步改为「仅剩接口形态统一」
  - 保留 core.py 里「.gitignore 追踪的文件不纳入写头」的既有说明（讲的是 git 追踪，与本模块无关）
  - 验证：grep gitignore 仅剩 core.py 那处；python -m mpr.base.globmatch_test 8 项、
    panshi.tool.license.header.header_test 13 项通过；ruff / pyright、cargo fmt、gofmt、
    zig fmt 均无告警
- feat[python,rust,cpp,go,zig]:globmatch 支持项目根绝对写法（前导 /）
  - 工单：#102
  - 规则固化：path 与 pattern 都可带前导 `/`，表示从项目根算起，与相对写法等价、可混写；
    匹配始终以项目根为锚，前导 `/` 不放松锚定（`/x/mpr/3rd/a.h` 对 `/mpr/3rd/**` 仍不命中）
  - 五语言各加 root_absolute_form 用例：Python 9 项、Rust 8 项、C++ 8 项、Go 8 项、Zig 8 项
  - 文档：globmatch.md §2 增加「项目根绝对形式」条目与「文件系统绝对路径不是本模块输入」的边界，
    §4.1 用例数同步；五语言模块文档与 header README 的忽略清单节写明等价关系
  - 验证：cargo fmt/test、gofmt / go test、zig fmt/test、ctest mpr_globmatch、ruff / pyright 全绿
- release version 0.2.61

## [0.2.60] - 2026-11-19
### Changed
- fix[python]:license header 配置文件按两段独立用途命名与报错
  - 工单：#99
  - project_meta.FALLBACK_CONFIG 改名 CONFIG_FILENAME，注释写明 [ignore].paths 始终生效、
    [copyright] / [license] 仅在标准配置给不出 SPDX 时兜底；core / cli 的引用同步
  - 缺元数据时报错补口径：只写 [ignore] 是允许的，此时 holder / spdx 须由 pyproject.toml /
    Cargo.toml / pom.xml 提供，三类都不存在时才要求写 [copyright] 与 [license]；
    CONFIG_HINTS 的示例带上注释掉的 [ignore] 段
  - 文档：README 配置来源第 4 条与 license-header.toml 示例按两段独立用途重写，
    __init__ 与 --help 同步
  - 用例：只含 [ignore] 的配置 load_config 返回空覆盖项且不报错
  - 验证：header_test 12 项、audit_test 54 项、version_test 4 项通过；ruff check 与 pyright
    零报错；labs-license-header --check 全仓 258 个文件通过
- feat[python,rust,cpp,go,zig]:忽略清单改为锚定 globstar，路径匹配收敛到 mpr/base
  - 工单：#100
  - 变更概述：license header 忽略清单的匹配规则从 pathlib 的右对齐 match 改为锚定 globstar，
    并把路径匹配能力从 panshi/tool 收敛到 mpr/base，同批补齐 C++ / Go / Zig 对等实现
  - 文件范围：python — mpr/base/globmatch.py、mpr/base/_api.py（SUBMODULES 收录）、
    panshi/tool/license/header/{core,cli,project_meta}.py 及 README；rust — mpr/base/globmatch.rs、
    mpr/base/mod.rs、mpr/mod.rs；c++ — mpr/base/globmatch.hpp / .cpp 与 CMake 目标 mpr_globmatch；
    go — mpr/base/globmatch.go；zig — mpr/base/globmatch.zig；用例与 mpr/base/globmatch.md 同批
  - 语义一致性：五语言同一批样本逐条对齐（globstar 零/多段、尾段 /** 要求至少一个条目、锚定、
    单段通配、未闭合 [ 按字面量、[a-] 尾随连字符、大小写敏感、空输入）；Python 另与
    PurePosixPath.full_match() 做 12 条路径 × 11 条模式对拍，零分歧
  - 验证：python -m mpr.base.globmatch_test 8 项、cargo test -p quant1x-mpr 95 项、
    go test ./mpr/base/ 7 项、zig test 7 项、ctest -R mpr_globmatch 1/1 通过；
    cargo fmt/clippy、gofmt/go vet、zig fmt、ruff/pyright 均无告警；
    labs-license-header --check 267 个文件通过
- release version 0.2.60

## [0.2.59] - 2026-11-19
### Changed
- feat[python]:panshi/tool 各入口支持 -V/--version
  - 工单：#95
  - setuptools_scm 的 write_to 改为 panshi/_version.py，版本文件随 wheel / sdist 分发；
    panshi/__init__ 导出 __version__（未构建过的源码树按 unknown 处理，不影响导入）
  - 七个 console script 与 audit.fetch 的根解析器都加 -V / --version，输出「命令名 版本号」后
    以 0 退出；run_module 删掉私有的元数据 / _version.py / git describe 取版本逻辑
  - 新增 panshi.tool.version_test：各入口 -V 输出、--version 等值、run_module 走 sys.argv
  - 验证：python -m panshi.tool.version_test 4 项通过；pip wheel 产物含 panshi/_version.py；
    ruff check 与 pyright 零报错
- fix[python]:license header 空文件不写头导致全仓 --check 永久报缺失
  - 工单：#96
  - core.transform 对空文本（含只有 BOM 的文件）按「无头部」处理：生成该语言头部行并以文件
    自身行结束符收尾，动作记 add；写模式不再当「已含目标头部」跳过，检查模式不再报缺失
  - 由工具为 panshi/data/__init__.py 补头（0 字节文件），header README 补空文件口径
  - 用例：空文本写头后可过 has_target_header；0 字节文件落盘后 --check 认可
  - 验证：labs-license-header --check 全仓 258 个文件通过；header_test 通过
- fix[python]:license audit 未声明组件的归档目录改为自动删除
  - 工单：#97
  - Report 增加声明面（declare / declared_by），与「本次扫到元数据的组件」分开；python 登记
    全部声明名（含本机未安装的），rust 用锁定闭包，cpp 用 conan 图节点，java 用 artifactId
  - 新增 archive.prune_undeclared：删掉名字不在声明面的 <name>-<version>/ 目录，名字按小写 +
    -/_/. 折叠比较，声明面为空时一个目录都不动；收尾顺序改为 prune_undeclared → prune_stale →
    check_archives
  - 文档：audit README、notices 模板与根 THIRD-PARTY-NOTICES.md 同步「依赖移除后归档与表行一并消失」
  - 用例：未声明的单/多版本目录删除、名字归一不误删、空声明面不动手、全流程收尾无待办
  - 验证：audit_test 54 项通过；temp 样例仓实测自动清理 apscheduler-3.11.3 且退出码 0
- feat[python]:license header 支持忽略清单
  - 工单：#98
  - 仓库根 license-header.toml 增加 [ignore].paths（始终读取，与 [copyright]/[license] 的兜底
    角色无关）：<dir>/** 连目录本身一起命中，* 不跨级、** 跨级
  - 命中即整文件不碰：写头不改、--check 不判缺失，两者共用同一份判定，且优先于命令行点名
  - 可见性：逐条打印 [ignore] <相对路径> 并计数，info 子命令列出当前生效条目
  - 顺带修复 check() 传相对路径单个文件时 f.relative_to(repo_root) 抛 ValueError（改用 rel_posix）
  - 用例：模式匹配、单文件不走写头且上游版权原样保留、--check 通过、过滤保序、无配置时行为不变
  - 验证：header_test 11 项通过；样例仓实测忽略后上游版权不变；ruff 与 pyright 零报错
- release version 0.2.59

## [0.2.58] - 2026-11-19
### Changed
- fix[python]:license audit 归档待办按成因区分扫描环境较旧与库已移除
  - 工单：#94
  - 归档版本高于本次声明时，待办改为列出高出版本并说明本次扫描所用环境比归档时旧，先提示在发布
    所用环境重跑（低于声明的目录会被自动清理），确认要按当前声明归档后再删除高版本目录；单目录
    高出版本同样按此措辞
  - 库已不在本次声明的组件中时，待办改为写明「已不在本次声明的组件中，确认不再随产物分发后删除
    全部目录」，去掉「只能保留与声明一致的一个版本（当前声明 未声明）」这类前提不成立的说法
  - 判定不变：仍只自动删除低于声明版本的目录，高出版本、归属不明、已无声明的一律不动手
  - 文档：archive.py 模块 docstring、audit/README.md、notices-template.md 与根 THIRD-PARTY-NOTICES.md
    同步成因说明
  - 用例：新增归档版本高于声明、未声明库多版本、单目录低版本三项，test_version_mismatch_reported
    随新措辞调整
  - 验证：python -m panshi.tool.license.audit.audit_test 47 项通过；ruff check 与 pyright 零报错；
    labs-license-header --check panshi/tool/license 34 个文件通过
- release version 0.2.58

## [0.2.57] - 2026-11-17
### Changed
- refactor[python]:base/reload 改名 base/hotreload
  - 文件: reload.py 改为 hotreload.py, reload_test.py 改为 hotreload_test.py, 用 git mv 保留历史
  - dotenv: 导入改 from .hotreload import Reloader, 注释里的模块路径同步为 base/hotreload.py 与 base/hotreload.Reloader
  - 用例: 导入与 Reloader 引用改走 hotreload
  - README: 文件表 reload.py 改为 hotreload.py
  - 未动: 类名 Reloader 与用例方法名保持原样, CHANGELOG 属历史记录不改
  - 验证: python -m mpr.base.hotreload_test 7 项、python -m mpr.base.dotenv_test 17 项通过; 静态检查无告警
- release version 0.2.57

## [0.2.56] - 2026-11-17
### Changed
- refactor[python]:license_audit 与 license_header 合并为 panshi.tool.license 并按库只留最新版本
  - 工单：#93
  - 目录：panshi/tool/license_audit → panshi/tool/license/audit、license_header → panshi/tool/license/header，模块入口改为 panshi.tool.license.audit / panshi.tool.license.header；console script 名不变，pyproject 入口点与 package-data 同步，包内相对导入层级随之下沉
  - 版本收敛：report 新增 version_key / latest_index / latest_components，组件按「同语言同名」只留最高版本（数字段按数值比，预发布低于同号正式版）；rust / cpp / java 归档前先收敛，python / go 本身单版本
  - 归档一致性：新增 audit/archive.py（prune_stale / check_archives / split_dir_name），cli 收尾删除被淘汰版本的归档目录，并把「声明已归档却缺目录 / 同库多版本并存 / 目录版本与声明不符」记入根 THIRD-PARTY-TODO.md；扫描失败的语言本次不校验其归档，go 归档按模块路径落盘不参与版本收敛
  - 产物：实跑 labs-license-audit rust，直接依赖与闭包由 41 行收敛为 39 行（syn 2.0.119 与 3.0.9 合并为 3.0.10），归档清掉 bumpalo-3.20.3 / cc-1.10.0 / syn-2.0.119 / syn-3.0.9，补入当前锁定版本的 3 个目录
  - 文档：新增 license/README.md，同步 tool/README、audit README、handlers README、header README 的路径与口径，声明模板与根 THIRD-PARTY-NOTICES.md 补上「一库一版本 + 归档校验」说明
  - 修复：vendored_test 的审计用例模板缺 __init__.py，扫描目录推导恒为空导致既有失败，补上后通过
  - 验证：panshi.tool.license.audit.audit_test 44 项、panshi.tool.license.header.header_test 3 项、panshi.tool.vendored_test 5 项通过；ruff check 与 pyright 零报错；labs-license-header --check panshi/tool 71 个文件通过
- release version 0.2.56

## [0.2.55] - 2026-11-16
### Changed
- feat[python]:base 拆出 expandvars / reload 两个通用单元, dotenv 接入变量展开与热加载
  - expandvars: 变量展开独立成模块, 公开 `expand(text, values, fallback=None)`; 支持 `$NAME` / `${NAME}`、递归展开、`$$` 转义, 引用查不到时原样保留, 引用成环时整段原样返回
  - reload: 通用文件热加载容器 `Reloader(paths, load)`, 按 `(路径, st_mtime_ns)` 快照判定, 路径每次取值现问, `reset()` 作废缓存
  - dotenv: 缓存改由 `Reloader` 承载, 两处 `.env` 的存在性与修改时间一动就重新读盘; 原 `_load` 拆成 `_parse_all`(读盘+合并+展开) 与 `_load`(取缓存), 展开交 `expandvars`
  - 用例: 新增 expandvars_test 9 项、reload_test 7 项; dotenv_test 17 项, 原"缓存不重读"拆成未动不重读 / 改动后重读 / 运行期新建可发现
  - README: 文件表补 expandvars.py 与 reload.py
  - 验证: 上述三份用例全过; panshi.tool.git.issue.issue_test 31 项、pr_test 32 项通过; 静态检查无告警
- release version 0.2.55

## [0.2.54] - 2026-11-16
### Changed
- feat[python]:base/dotenv 改为两处 .env 逐键合并 + 进程内缓存 + 变量展开
  - 查找口径: 只认用户主目录 `~/.env` 与项目根 `.env`, 两份都读、逐键合并, 同名键取项目根, 只有主目录那份有的键取主目录; 删掉原先的就近查找与 "找到哪份就停"
  - 项目根: 按 `environment.find_project_root` 的标记向上定位, 起点仍为工作目录 / 入口脚本目录 / 本模块目录; `environment` 依赖本模块, 故在 `_project_root()` 内延迟导入以免成环; 主目录取 `Path.home()`, 不走 `filesystem.homedir()` 以免绕回自身
  - 缓存: 合并结果落进程内键值表, 首次取值读盘, 之后只查表; 不做热加载
  - 变量展开: `${NAME}` / `$NAME` 取合并表, 缺的退系统环境变量, 都查不到时原样保留; 引用可嵌套, 成环处保留字面量, `$$` 为字面 `$`
  - dotenv_test: 19 项, 覆盖逐键合并、项目根向上定位、缓存只读一次盘、展开各分支
  - _libs/README: 边界里 "不缓存" 随 `.env` 缓存下沉到 dotenv 一并修正
  - 验证: python -m mpr.base.dotenv_test 19 项通过; panshi.tool.git.issue.issue_test 31 项、pr_test 32 项通过; 单独验证先导入 dotenv 再导入 environment 不成环; 静态检查无告警
- release version 0.2.54

## [0.2.53] - 2026-11-16
### Changed
- docs[python]:第三方声明表格分隔行统一为空格风格, 消除 markdownlint MD060/MD032/MD034
  - notices-template.md: 7 处表格分隔行由 `|---|` 改为 `| --- | --- |`; SPDX 履行原则列表前后补空行; 源码地址裸 URL 包成自动链接
  - notices.py: 闭包分组表头分隔行同步改为空格风格, 否则重跑工具会把紧凑写法写回
  - THIRD-PARTY-NOTICES.md: 11 处分隔行、SPDX 列表空行、18 处裸 URL 一并刷新; 「版权 / 主页」列按组件名整格继承, 改写后重跑不回退
  - 验证: license_audit_test 26 项通过; markdownlint-cli2 实跑, 模板与根声明 MD060/MD032/MD034 清零(仅余 MD013 与闭包组标题的 MD036); 改动后闭包区段仍解析为 4 组、40 条目且注文完整, Python 组件表 17 行可读回; 文件 UTF-8 无 BOM、LF、末尾换行
- release version 0.2.53

## [0.2.52] - 2026-11-16
### Changed
- fix[rust]: 调整rust工具链的说明
- docs[multi]:梳理协作开发规范并补齐四语言文档注释
  - AGENTS.md 收成智能体入口: 开工前必读、硬约束、主题索引、常用命令、交付前自检, 细则不再复述
  - CONTRIBUTING.md 承接原 AGENTS.md 的 git 提交规范, 并补全语言角色、目录布局、命名、注释、文档、测试、变更流程、版本发布各节, 冲突时以本文为准
  - 注释口径落到四门语言: python 的 docstring 按 :param / :return 三段写, rust 用 ///, go 用 //, zig 用 ///
  - python: labs/sta 与 scripts 的报表、契约自检、抓取与图像脚本逐个补写; labs/misc 与 panshi 侧的注释随实现在位
  - rust / go / zig: mpr 的 argparser、flag 与 panshi/cache 按实现补写, 接口实现方法不重复注释
  - zig parser.zig 里原本挂在 Include 上的命令注释还给 Parser
  - 验证: python compileall 与 ruff 全过、python -m labs.sta.validate 退出码 0; rust cargo fmt --check 与 clippy --all-targets -D warnings 全绿、cargo test -p quant1x-mpr 88 项通过; go vet 与 gofmt 无告警、go test ./mpr/flag/... ./mpr/argparser/... 两个包 ok; zig fmt --check 通过、四个测试文件 53 项全过
- release version 0.2.52

## [0.2.51] - 2026-11-15
### Changed
- docs[python]:清理 docstring 里失效的 python -m tools.<name> 口径
  - license_audit/handlers/{python,cpp,rust,go,java}.py: 删掉「源码树 (未安装)」那一行, 首行注释由「安装为 panshi 包后」改为「从仓库根执行」
  - 三个 __main__.py: 括号内的源码树写法与安装态已一致, 改为「入口, 委托 cli.main」
  - vscode_sync/__init__.py 与 license_header/cli.py: 包文档里成句的源码树说明一并删掉
  - 验证: panshi 下 *.py 已无 python -m tools. 命中; license_header_test 3 项、license_audit_test 8 项、vscode_sync/layers_test 22 项通过; ruff 与 pyright 无报错
- fix[python]:license_audit 的 Python 扫描目录与内部包名对齐本仓布局
  - handlers/python.py: _INTERNAL_TOP 收敛为 panshi / mpr / labs; _SCAN_DIRS 由历史目录
    (python / base / runtime / distributed / machine / tools / log / storage / encoding)
    改为 panshi 与 mpr, 与 pyproject.toml packages.find 的 include 前缀一致
  - 同文件 docstring: 扫描范围改口为 packages.find; 当前声明依赖由 loguru 更正为 holidays 与 requests
  - README: python 行同步声明依赖与扫描范围; 定位段与 java 行去掉源项目的 distributed/id、
    junit-jupiter / disruptor、loguru 说法, 写明本仓无 Java 源码、java 子命令只输出空组件清单
  - 验证: handlers.python 单跑扫到 122 个 .py, 未声明 import 为零, _internal_top_names 含 panshi/mpr/labs;
    license_audit_test 8 项通过; ruff 与 pyright 无报错
- refactor[python]:license_audit 的 Python 扫描目录改为按目标仓库配置推导
  - 前提: 该工具面向任意仓库, 目录表与内部包名不能写死成本仓布局
  - handlers/python.py: 删掉 _INTERNAL_TOP / _SCAN_DIRS 两个常量, 新增 _read_pyproject / _declared_top_names /
    _scan_dirs, 按目标仓库 pyproject 的 setuptools packages / packages.find.include / package-dir 推导扫描目录,
    推导不出时兜底取仓库根下含 __init__.py 的目录 (跳过 build / dist / target / temp 等); _internal_top_names
    改为按实际目录与模块名推导; declared_dependencies 复用 _read_pyproject
  - 文档: 模块 docstring 去掉本仓依赖举例与写死目录的说法; handlers/README 的边界条改口; README 的 python 行改口
  - 用例: license_audit_test 增 ScanDirsTest 四项 (packages.find / package-dir 前缀 / 无配置兜底 / 内部包名覆盖未分发包),
    合计 12 项通过
  - 实测: 本仓推导出 (panshi, mpr), 122 个 .py, 未声明 import 为空; quant1x 仓得出 (quant1x,);
    mopr 仓按 packages 清单得出 14 个目录, 三种布局都无需改代码
  - 验证: ruff 与 pyright 无报错
- feat[python]:license_audit 在声明文件缺失时自动生成模板骨架
  - notices.py: 新增 NOTICES_FILENAME / TEMPLATE_TODO 与 write_template(); 内置骨架含头部声明、维护边界说明、
    六个围栏区段 (CPP / RUST_DIRECT / RUST_CLOSURE / GO / PYTHON / JAVA) 与四列表头, 归档与更新流程段收尾
  - refresh(): 声明文件缺失时先生成骨架并登记待办, 只有生成失败才报错退出; 已存在时一律不覆盖
  - cli.py: 收尾前先写骨架并打印提示, 待办与 refresh 共用同一句 (Report 去重), 保证经脚本调用也能提示人工补内容
  - 骨架按 LF 写盘 (newline="\n"), 与仓库「UTF-8 无 BOM、LF」约定一致
  - 用例: 增 NoticesTemplateTest 四项 (区段齐全且 LF 无 BOM、已存在不覆盖、refresh 自动生成并记待办、
    生成后可直接渲染组件行), 合计 16 项通过
  - 实测: 空目录执行 labs-license-audit python, 生成 2319 字节骨架 (crlf 0、无 BOM), 落 1 条待办, 退出码 1
  - 文档: README 的输出段、缺失与待办段、目录结构行与 cli docstring 同步
  - 验证: ruff 与 pyright 无报错
- fix[python]:license_audit 剔除 conan 根节点自身, 空履行注文持续报待办
  - handlers/cpp.py: 抽出 external_deps(graph); 按 graph.root 的节点 id 与 recipe: Consumer 剔除本仓自身包,
    不再硬编码 "panshi" (该包名在其它仓库不存在, 本仓 FoundationsRecipe 会把 foundations/0.0.0 当成第三方组件)
  - notices.py: 闭包分组「履行注文」为空与缺失同等对待; 原逻辑只在首次出现表达式组时报一次,
    文件里留下空组后待办消失, 空注文永久滞留
  - 用例: 增 ConanDepsTest (根节点 / Consumer / build 上下文 / 空 ref 的过滤) 与 ClosureNoteTest
    (连续两轮都必须报注文待办), 合计 18 项通过
  - 实测: 本仓跑 labs-license-audit, 待办由 17 项降到 15 项 — 骨架提示与 conan 自身包两条消失;
    注文四项此前会在重跑时静默消失, 现已恢复常报
  - 验证: ruff 与 pyright 无报错
- fix[python]:骨架的 Rust 直接依赖表改为三列
  - notices.py: _TEMPLATE 里 RUST_DIRECT 区段的表头去掉「版权 / 主页」列; 该表按已发布声明的实际形态
    为三列 (组件 / 版本 / 许可证), 四列会让每个 crate 都产生一条版权待办, 凭空造出人工作业
  - 用例: 增「Rust 直接依赖表不产生版权待办」一项, 合计 19 项通过
  - 实测: 本仓重跑, rust 侧 5 条版权待办消失, 待办由 15 项降到 10 项 (另有 1 条骨架提示只在生成时出现)
  - 验证: ruff 与 pyright 无报错
- docs[multi]:入库第三方声明与许可证全文归档
  - 新增仓库根 THIRD-PARTY-NOTICES.md: 由 labs-license-audit 按内置模板生成骨架并刷新机器区段;
    Rust 直接依赖表 (三列) 与依赖闭包 (含 purl / sha256) 已由 Cargo.lock 生成
  - 闭包四组履行注文按 mopr 既有声明回填: MIT、MIT OR Apache-2.0、Apache-2.0 OR MIT、
    (MIT OR Apache-2.0) AND Unicode-3.0 各按其原文注文填写
  - 新增 third_party/licenses/: 随产物分发的第三方许可证全文, 共 90 个文件约 561 KB
    (python 13 份、rust 77 份); 其中 loguru 0.7.3 的 wheel 未随附许可证文件, 文本取自 mopr 的既有归档
  - Python / C++ / Go / Java 区段当前只有表头: cpp / go / java 本仓无对应依赖, Python 侧待待办清零后刷新
  - 现存 5 条待办 (icecream / GitPython / TA-Lib / akshare / pandas-stubs 未安装) 记在根 THIRD-PARTY-TODO.md,
    该文件不随版本控制
  - 验证: labs-license-audit 重跑, 待办 5 项、退出码 1; 声明文件与归档目录一致
- fix[python]:缺依赖不再置失败返回码, 已确定组件照常入表
  - 起因: 个别可选依赖未安装就返回 1, cli 据此判定该语言扫描失败, 整段区段不刷新,
    于是 12 个已确定组件被一并丢弃, Python 表一个组件都没有
  - handlers/{python,cpp,rust,java}.py: 缺许可证文本 / 依赖未安装 / 人工列待补一律只记待办,
    返回码只表示清单能否解析 (0 完成, 1 工具链或解析失败); go 侧本就恒返回 0
  - handlers/__init__.py 与 cli.py 文档: 写明返回码语义与「区段何时保持原样」
  - handlers/python.py: 许可证取证顺序改为 License-Expression → OSI 分类器 → License 头首行
    (跳过 Copyright 行); numpy 的许可证列由版权行更正为 BSD License、matplotlib 更正为
    Python Software Foundation License
  - THIRD-PARTY-NOTICES.md: Python 表补 12 个组件行的「版权 / 主页」列, 内容取自 mopr 既有声明
    与各组件归档文本的版权行, 主页取自发行物元数据
  - 用例: 增 HandlerReturnCodeTest (声明一个未安装依赖时返回码仍为 0 且产生未安装待办),
    合计 20 项通过
  - 实测: 本仓重跑, Python 表 12 行入表, 待办由 17 项降到 5 项, 只剩 5 个 [legacy] 可选依赖未安装
  - 验证: ruff 与 pyright 无报错
- feat[python]:可选依赖补齐后 Python 区段全绿, 许可证列改按短标识取证
  - 环境: 按 pyproject 的 [legacy] 装上 icecream 2.2.0 / GitPython 3.2.1 /
    pandas-stubs 3.1.0.261029 / akshare 1.20.64 / TA-Lib 0.8.3 (TA-Lib 0.8 自带二进制 wheel, 无需本地 C 库)
  - THIRD-PARTY-NOTICES.md: Python 表补 5 个组件的「版权 / 主页」列 (版权行取自各自归档文本,
    主页取自发行物元数据); TA-Lib 的许可证类型元数据未标注, 按归档文本人工补录整行 (BSD 2-Clause),
    下一轮由机器列从旧行继承
  - handlers/python.py: 许可证取证顺序定为 License-Expression → License 头短标识 → OSI 分类器;
    短标识判据是 ≤40 字符且跳过 Copyright / All rights reserved / Redistribution / Permission is hereby
    样板行, numpy 的许可证列由「All rights reserved.」更正为 BSD License, matplotlib 为 PSF License
  - 归档: 新增上述 5 个组件的许可证全文
  - 用例: 增 MetadataLicenseTest 四项 (表达式优先 / 短标识保留 / 全文退回分类器 / 未标注返回空),
    合计 24 项通过
  - 实测: labs-license-audit 全量重跑退出码 0, 无待办 (THIRD-PARTY-TODO.md 按规则自动删除)
  - 验证: ruff 与 pyright 无报错
- docs[python]:声明文件骨架补齐为完整维护手册
  - notices.py 的 _TEMPLATE 由摘要式骨架换成完整正文: 文档结构与维护边界(机器区段表 / 人工维护内容 / 维护规则)、各语言小节导语与表外注记、SPDX "OR" 履行原则、归档目录、更新流程、SBOM 与合规映射
  - THIRD-PARTY-NOTICES.md 按新骨架重排章节(顺序为 Python → C++ → Rust 直接依赖 → Go → Java → Rust 闭包 → 归档目录 → 更新流程 → SBOM), 围栏内机器区段原样平移, 组件行与 sha256 未改动
  - 围栏外正文除项目特定内容(panshi 本体 MIT 授权、语言覆盖面、空表说明、归档数量)外与 mopr 同名文件逐行一致
  - 测试 test_template_covers_all_sections 改为按独立行计数围栏: 维护边界表格会内联引用同样的围栏名
  - 验证: python -m panshi.tool.license_audit.license_audit_test 24 项通过; labs-license-audit 全语言退出码 0 且无待办; ruff / pyright 无告警
- docs[python]:声明文件补入审计工具小节
  - THIRD-PARTY-NOTICES.md 末尾新增「## 审计工具」: 工具位置与分发名、调用方式与语言取值、离线数据来源、三类产物、退出码含义、fetch 补录入口、README 指向
  - notices.py 的 _TEMPLATE 同步同一小节, 删档重生时骨架自带工具说明
  - 该小节位于围栏之外, 属人工维护正文, 刷新不会触碰
  - 验证: 两处小节逐行一致; license_audit_test 24 项通过; labs-license-audit 全语言退出码 0 且无待办; ruff / pyright 无告警
- docs[python]:审计工具小节改按外部读者口径写来源与安装
  - 「审计工具」小节改为声明工具的来源与安装方式: 随 panshi 发行(PyPI 包名 panshi, MIT)、源码仓库路径、对任意项目通用
  - 安装步骤单独成条: pip install panshi 后即得 labs-license-audit 命令, 源码树内用 pip install -e .
  - 模块文档指向补明是源码仓库中的 README, 避免读者按 site-packages 内的相对路径找
  - notices.py 的 _TEMPLATE 同步同一小节
  - 验证: 两处小节逐行一致; license_audit_test 24 项通过; labs-license-audit 退出码 0 且无待办; ruff / pyright 无告警
- refactor[python]:声明文件骨架拆为随包发行的 notices-template.md
  - notices.py 不再内联 _TEMPLATE 字面量: 改为读取同目录 notices-template.md(模块唯一的模板来源), 读取失败时 write_template 返回 None 并由 refresh 记待办
  - pyproject 增加 [tool.setuptools.package-data], 显式把该 md 打进 wheel; 实测 wheel 内含 panshi/tool/license_audit/notices-template.md
  - 新增 test_template_file_is_shipped: 骨架文件存在、LF 收尾、六个围栏各占独立一行
  - README 同步: 生成骨架改按该文件、目录结构补一行、缺失待办说明改引用
  - 验证: license_audit_test 25 项通过; labs-license-audit 退出码 0 且无待办; ruff / pyright 无告警; python -m build --wheel 产物含模板
- fix[python]:内部顶层名并入 [project].name, 覆盖仓库根即包的布局
  - handlers/python.py 新增 _project_name: 把 pyproject 的 [project].name 归一为 import 形态(小写, - / . 转 _)后计入 _internal_top_names
  - 补齐判定缺口: package-dir 把包名映射到 "." 的布局下仓库根不在「含 __init__.py 的子目录」之列, from <name> import ... 会被误判成未声明的第三方 import
  - handlers/README 的边界说明补这一条
  - 新增 test_internal_top_names_covers_root_package: 根即包布局下内部名含项目名, 扫描不报未声明
  - 验证: license_audit_test 26 项通过; 对 mopr 仓库只读实测 internal 含 mopr、undeclared 为空; 本仓审计退出码 0 且无待办; ruff / pyright 无告警
- release version 0.2.51

## [0.2.50] - 2026-11-15
### Changed
- docs[python]:同步 console script 与 argparser 迁出后的文档口径
  - panshi/tool/license_header/README.md: 入口表去掉已失效的 python -m tools.license_header, 目录树注释改用 panshi.tool.license_header
  - panshi/tool/license_audit/README.md: 目录树注释改用 panshi.tool.license_audit
  - panshi/tool/vscode_sync/README.md: 调用方式删掉重复且失效的 python -m tools.vscode_sync 一行
  - labs/README.md: 移除 argparser 行后残留的空行导致表格断行, 合并回一张表
  - 复查范围: 仓内 md 已无 labs/argparser、mpr/scoring、labs_argparser 与 python -m tools.* 残留 (CHANGELOG 历史条目按工具生成不动)
  - 验证: 上述三类旧引用在 md 中 grep 均无命中; 本轮只动 md, 不涉代码
- release version 0.2.50

## [0.2.49] - 2026-11-15
### Changed
- refactor[python]:run_module 的帮助首行改用 console script 名
  - run_module.py 引入 prog 常量并统一引用, 帮助首行由「使用方法: labs-run-module [选项] ...」改为
    「usage: labs-run-module [-V | -h] ...」, 与其它 console script 同形
  - 版本行改由 prog 拼出, 不再硬编码命令名
  - 手写解析保持不变: --help / --version 仍只认首个参数, 透传参数不受影响
  - 验证: labs-run-module --help 首行为 usage: labs-run-module [-V | -h] <python文件> [参数...];
    labs-run-module -V 输出 labs-run-module 0.2.46.dev0 且退出码 0; 无参数打印帮助并退出码 1;
    ruff 与 pyright 无报错
- release version 0.2.49

## [0.2.48] - 2026-11-15
### Changed
- fix[python]:license_header 与 vscode_sync 的帮助首行改用 console script 名
  - license_header/cli.py 的 prog 由 python -m panshi.tool.license_header 改为 labs-license-header
  - vscode_sync/cli.py 的 prog 由 python -m panshi.tool.vscode_sync 改为 labs-vscode-sync
  - 至此 [project.scripts] 登记的七个命令里, 用 argparse 的六个 prog 与脚本名一一对应 (run_module 不解析参数, 无 prog);
    未登记的 fetch.py 仍保留模块入口名
  - 验证: labs-license-header --help 首行为 usage: labs-license-header [-h] [--dry-run] [--check] [--year YEAR];
    labs-vscode-sync --help 首行为 usage: labs-vscode-sync [-h] [--root DIR] [--os {linux,macos,windows}];
    license_header_test 3 项、vscode_sync/layers_test 22 项通过; ruff 与 pyright 无报错
- release version 0.2.48

## [0.2.47] - 2026-11-15
### Changed
- fix[python]:license_audit 的帮助首行改用 console script 名
  - cli.py 的 prog 由 python -m panshi.tool.license_audit 改为 labs-license-audit, 经脚本调用时 usage 首行显示脚本名
  - 同段 docstring 写明 console script 与模块入口等价, 并修正残留的 tools.license_audit 旧路径
  - 验证: labs-license-audit --help 首行为 usage: labs-license-audit [-h] [{python,cpp,rust,go,java} ...];
    python -m panshi.tool.license_audit.license_audit_test 8 项通过; ruff 与 pyright 无报错
- release version 0.2.47

## [0.2.46] - 2026-11-15
### Changed
- feat[python]:为 license_audit 登记 console script
  - pyproject.toml 的 [project.scripts] 增加 labs-license-audit = panshi.tool.license_audit.cli:main, 命名按 labs- 前缀与 kebab 形态
  - panshi/tool/README.md 的入口列由 python -m 改为 labs-license-audit
  - license_audit/README.md 的调用方式补 console script 一行, 源码树入口按现行包路径写
  - 验证: pip install -e . 后 importlib.metadata 的 console_scripts 可见
    labs-license-audit -> panshi.tool.license_audit.cli:main; labs-license-audit --help 正常输出;
    python -m panshi.tool.license_audit.license_audit_test 8 项通过
- release version 0.2.46

## [0.2.45] - 2026-11-15
### Changed
- refactor[python,rust,go,cpp,zig]:将 argparser 由 labs 迁入 mpr
  - 目录整体迁移: labs/argparser/ → mpr/argparser/，五侧源码、用例与两份文档一并随迁，git 识别为改名
  - Python: mpr.argparser 取代 labs.argparser（import 与 python -m 运行命令），内部相对导入不变
  - Rust: 模块由 labs crate 的 argparser 移到 quant1x-mpr crate，mpr/mod.rs 增加 pub mod argparser，labs/mod.rs 去掉该模块
  - C++: 头文件包含路径改为 mpr/argparser/*.hpp，CMake 目标 labs_argparser* 改名为 mpr_argparser*（含两个 ctest 用例名）
  - Go: 包路径 labs/argparser → mpr/argparser，包名仍为 argparser；Zig 侧是相对 @import，路径随目录自动跟随
  - 文档: argparser.md / README.md 的路径、目标名、cargo 包名（-p labs → -p quant1x-mpr）与运行命令同步更新；mpr/README.md 增补 argparser 目录行与构建命令，labs/README.md 移除该行
  - 分发: mpr.argparser 的 Python 侧随 panshi 的 wheel / sdist 分发，MANIFEST.in 排除 rust / go / c++ / zig 源文件
  - 语义一致性: 只有路径与工程名变化，五侧行为与用例断言未改；Rust 侧 crate::argparser 路径在迁移后语义相同
  - 验证: python -m mpr.argparser.{parser,help,complete,derive}_test 全绿；cargo test -p quant1x-mpr 中 argparser 61 项通过；
    go test ./mpr/argparser 通过且 go vet 无输出；ctest -R mpr_ 3 项通过（mpr_flag / mpr_argparser / mpr_argparser_complete）；
    zig test 三份用例 25 + 9 + 5 通过；ruff、pyright、gofmt、zig fmt --check、cargo fmt --check、clippy -D warnings 均无报错
- release version 0.2.45

## [0.2.44] - 2026-11-15
### Changed
- refactor[go]:将 scoring 迁出 mpr，改由 quant1x 的 learn/scoring 承接
  - 删除 mpr/scoring 的 Go 存量实现（scoring.go / processors.go / scoring_test.go / README.md）
  - mpr/README.md 去掉 scoring 目录行，分发边界改为只描述 base 与 flag
  - 根 README.md 语言角色表、目录树与 Go 单模块说明去掉 mpr/scoring
  - CONTRIBUTING.md 语言角色表与 Go 演进说明去掉 mpr/scoring
  - pyproject.toml 包排除项与 MANIFEST.in 的 prune 同步移除 mpr/scoring
  - mpr/base/README.md 与 .editorconfig 的 scoring 表述一并清理
  - 验证：go build ./... 与 go vet ./mpr/... 均通过
- release version 0.2.44

## [0.2.43] - 2026-11-15
### Changed
- fix[python]: 修订源代码版权信息
- release version 0.2.43

## [0.2.42] - 2026-11-15
### Changed
- docs[multi]:argparser 的定位改为借鉴 argparse 与 clap
  - 标题行的定位由「把 argparse 的语义与 clap 的交互合到一处」改为「借鉴 Python argparse 与
    Rust clap 实现的命令行参数解析器」
  - README 同步同一口径: 原第 3 行的「Python argparse 的语义 + Rust clap 的交互」并入标题, 不再
    重复一遍定位
  - 正文里「与 argparse 一致」「与 clap 同形」「兼容 clap 的 SetTrue 拼法」等是借用处的具体落点,
    保持原样
  - 关联 #90
- feat[python]:argparser 由命令定义生成 bash / zsh / fish 补全脚本
  - 新增 complete(parser, shell, prog=None): shell 只认 bash / zsh / fish, 其余抛 ValueError,
    prog 缺省取 parser.prog
  - 候选词按「已敲定的子命令链」给, 顺序为 选项名(hide 不列, 含自动的 -h / --help, 子命令里再追加
    祖先的 global_ 选项) → 可见子命令名 → 位置参数的 choices, 去重保序, 含空白的词跳过; 不区分
    「正在写取值」的语境, 也不补文件路径
  - bash / zsh 用 case "$cmd|$word" 的子命令链状态机逐层下沉, fish 改用
    __fish_seen_subcommand_from 条件; 函数名取 _argparser_<prog>(非标识符字符换成下划线),
    换行一律 LF、脚本以单个 LF 收尾
  - 包门脸导出 complete 与 SHELLS
  - 用例 complete_test.py 27 条: 三种 shell 的骨架与注册行、状态机、hide 不进候选、全局参数下沉
    子命令、位置参数 choices、prog 覆盖与函数名归一、fish 的单引号转义、未知 shell 报 ValueError
  - 文档: argparser.md 统一口径新增第 16 条、功能清单新增「补全生成」行(python 已落地, 其余四侧
    写 — 并在 TODO 登记)、§1 路线图与 §4.1 / §4.2 / §4.6 同步, 首段「不做 shell 补全」改为「不做
    命令分发与业务校验」; README 补用法、文件表与用例命令
  - 验证: parser_test 159 / help_test 54 / complete_test 27 全绿; ruff 与 pyright 均 0 报错;
    生成的 bash 脚本过 bash -n(校验时按 LF 落盘); zsh 与 fish 本机无解释器, 只做人工审阅
  - 关联 #90
- feat[rust]:argparser 补上由命令定义生成补全脚本
  - 新增 complete.rs：complete(parser, shell, prog) 输出 bash / zsh / fish 脚本，shell 只认这三种、
    其余返回错误消息，prog 缺省取 parser.prog，与 Python spec 的 complete 同口径
  - 候选词按「已敲定的子命令链」给：选项名（hide 不列，含自动的 -h / --help，子命令里再追加祖先的
    global 选项）→ 可见子命令名 → 位置参数的 choices，去重保序，含空白的词跳过；不区分「正在写取值」
    的语境，也不补文件路径
  - bash / zsh 用 case "$cmd|$word" 的子命令链状态机逐层下沉，fish 改用 __fish_seen_subcommand_from
    条件；函数名取 _argparser_<prog>（非标识符字符换成下划线），脚本以单个 LF 收尾
  - 空的 help 与空的 about 不写 -d，与 Python 侧「说明为假值即不写」对齐
  - mod.rs 登记 pub mod complete，并补模块文档里的一行
  - 用例 4 条（内联 mod tests）：三种 shell 的脚本与 Python 样本逐字节比对、prog 覆盖与函数名归一、
    无子命令时不留状态机、空说明文字不写 -d、未知 shell 报错
  - 文档：argparser.md 的 §1 路线图与阶段表、§2 补全生成行（rust 列填入）、§4.1 用例数（56 → 61）、
    §4.6 补全脚本的对拍状态、§5 TODO 收窄到 C++ / Go / Zig；README 文件表补 complete.rs
  - 验证：cargo fmt -p labs -- --check 与 cargo clippy -p labs --all-targets -- -D warnings 均通过，
    cargo test -p labs 61 条全绿
  - 关联 #90
- feat[cpp,go,zig]:argparser 补全生成补齐 C++ / Go / Zig 三侧
  - C++: 新增 complete.hpp / complete.cpp, complete(parser, shell, prog) 生成 bash / zsh / fish 脚本,
    shell 只认这三种、其余抛 std::invalid_argument, prog 用 std::optional 给; CMake 的 labs_argparser
    目标纳入 complete.cpp
  - Go: 新增 complete.go, 导出 Complete(parser, shell, prog) (string, error) 与 Shells, 子命令链遍历、
    候选词去重、fish 转义与 Python spec 同口径; prog 传空串表示取 Parser.Prog()
  - Zig: 新增 complete.zig, complete(parser, shell, prog) 生成脚本, shell 不认时返回
    error.UnsupportedShell, 内存一律取自 parser.mem() 的 arena
  - 三侧与 Rust 一致: 候选词按「已敲定的子命令链」给(选项名 hide 不列 → 可见子命令名 → 位置参数
    choices), bash / zsh 走 case "$cmd|$word" 状态机, fish 用 __fish_seen_subcommand_from 条件,
    空的 help / about 不写 -d
  - 用例各 5 条: complete_test.cpp(9 处断言, 并新增 labs_argparser_complete 的 ctest 目标)、
    complete_test.go、complete_test.zig, 都是三种 shell 的脚本与 Python 样本逐字节比对, 另加 prog 覆盖
    与函数名归一、无子命令时不留状态机、空说明文字不写 -d、未知 shell 报错
  - 文档: argparser.md 的 §1 路线图与阶段表、§2 补全生成行(五侧填满)、C++ / Go / Zig 命名差异补失败
    口径、§4.1 用例数与 §4.6 对拍状态、§4.4 Zig 静态检查文件表、§5 TODO 删掉补全生成一项; README 文件表
    与运行命令同步
  - 验证: ctest -C Debug -R labs_argparser 2/2 通过; go vet 与 go test ./labs/argparser 通过、gofmt 无
    输出; zig test 的 parser 25 / help 9 / complete 5 全过, zig fmt --check 通过; clang-format
    --dry-run -Werror 三个新文件 0 违规
  - 关联 #90
- refactor[multi]:argparser 签名数字整体当取值, 口径固化为五侧一致
  - 口径: 签名数字(可选 `+` / `-` 号加整数或小数, 如 `-1`、`-.5`、`+3`、`-1.5`)整个 token 就是一个取值
    参数, 既不参与短选项聚合, 也不拆成「短选项 + 粘值」; 解析行为保持原样, 不引入 allow_negative_numbers
    一类的开关
  - 五侧判定由「负数形态」改名为「签名数字」并把 `+` 号纳入: python `_SIGNED_NUMBER`、rust
    `is_signed_number`、c++ `is_signed_number`、go `isSignedNumber`、zig `is_signed_number`;
    `is_option_token` / `IsOptionToken` 的注释同步为「签名数字以外的 `-` 开头 token 是选项」
  - 定义期拒绝的文案改为「签名数字不能作选项名, 会被整体当成取值」, 五侧一致
  - 用例: 解析与定义期两侧都按签名数字钉住 —— 位置参数依次收下 `-1` / `-.5` / `+1` / `-1.5` / `+.5`
    (五侧同名用例各自断言), 定义期拒绝 `-1` 作名字的用例标签同步改名
  - 文档: argparser.md §2 统一口径第 2 条改写为签名数字的整条规则, §4.1 覆盖边界与 Python 用例条数
    (159 → 160, 合计 240 → 241)同步, §5 TODO 删掉「负数形态的选项名」一项
  - 验证: python 用例 160 条全绿, ruff 与 pyright 均 0 报错; cargo fmt --check / clippy -D warnings 通过,
    cargo test -p labs 61 条全绿; ctest 侧 labs_argparser 全部断言通过, clang-format 0 违规; go test 与
    gofmt 通过; zig test 25 条全过、zig fmt --check 通过
  - 关联 #90
- feat[python]:argparser 增加由 dataclass 注解派生参数定义
  - 新增 derive.py: from_dataclass(cls, prog=None, **parser_kwargs) 按字段顺序与类型注解建一条命令,
    add_arguments(parser, cls) 把同一批定义挂到已有命令上(子命令场景), 返回登记到的参数定义
  - 映射: str 不设 type; int / float 用 parse_int() / parse_float(); bool 当开关(默认真时 store_false,
    不吃取值); X | None 给 nargs="?"; list / set / frozenset / tuple 给 nargs="*" 并按元素取转换器;
    Literal 与 Enum 子类的取值进 choices、转换器按取值共同类型推; 其余注解在定义期抛 ValueError,
    不静默退回字符串
  - 字段名去下划线加 `--` 成选项名、dest 沿用字段名; field(metadata={"positional": True}) 标位置参数,
    metadata={"help": "..."} 给说明文字; 没有 default 与 default_factory 的字段必填(位置参数除外);
    default_factory 在定义时取一次值; Enum 默认值落成成员取值
  - 定义期还挡住: 非 dataclass 报 TypeError、X | None 不是恰好两个成员、布尔出现在可空或多值位置、
    Literal / Enum 取值类型不一致
  - 用例 33 条(derive_test.py): 四种标量转换、布尔两种默认、可空裸写与带值、多值与元素转换、Literal 与
    Enum 可选值、位置参数元数据、说明文字、字段顺序与 dest、挂载到已有命令、四类定义期报错
  - 包门脸导出 from_dataclass / add_arguments
  - 文档: argparser.md §2 第 17 条写映射表与派生规则, 功能清单补一行(python 已落地, 其余四侧无运行期
    注解), §1 路线图与阶段表、§4.1 用例数与覆盖边界同步, §5 TODO 收口为无待办; README 文件表、用法与
    运行命令同步
  - 验证: parser_test 160 / help_test 54 / complete_test 27 / derive_test 33 全绿(合计 274), ruff 与
    pyright 均 0 报错
  - 关联 #90
- release version 0.2.42

## [0.2.41] - 2026-11-15
### Changed
- feat[python]:新增 labs/argparser 命令行解析模块
  - 语义取 Python argparse（选项 / 位置参数 / nargs / 取值动作 / 子命令 / 互斥组 / parse_known_args），
    交互取 Rust clap（富错误与相似项建议、长短双解帮助、环境变量兜底、默认值与可选值标注、双横线
    与等号语法、短选项聚合、全局参数下沉到子命令）
  - 实现分四个模块：spec 定义参数本体与类型转换器，error 定义异常与错误类别（ErrorKind），parser
    负责匹配与校验，help 负责 usage / 帮助 / 错误版式与着色
  - 失败约定：parse_args 只抛异常、不打印不退出；parse_or_exit 才输出并落到退出码（帮助与版本 0，
    用法错误 2）
  - 用例 parser_test.py 覆盖取值形态、数量形态、十种动作、冲突依赖互斥、环境变量、子命令、错误类别、
    退出码与输出流；help_test.py 覆盖 usage 组成、章节顺序、标注、分组、对齐折行与着色开关
  - 文档同批：labs/argparser/README.md、labs/argparser/argparser.md（口径 / 功能清单 / 测试 / TODO），
    labs/README.md 索引补一行
  - 工单：#90
  - 验证：python -m labs.argparser.parser_test、python -m labs.argparser.help_test 全绿
- docs[multi]:模块文档模板入协作规范并按新骨架重写 argparser 文档
  - 模板按本仓口径校准：必实现语言收窄为 python（spec）与 rust（生产主线），列序
    python → rust → c++ → go → zig（本仓无 Java 存量），c++ / go / zig 按需写 —；交叉引用改指
    §2.2；Python 用例按 §7.1 的 python -m 入口；静态检查改 ruff ＋ pyright；重复度与基准、
    契约测试注明本仓现状（无 jscpd / benchmark 基础设施）
  - CONTRIBUTING §6.3 由「六段结构」改为「五节结构 + 骨架唯一来源 docs/MODULE-TEMPLATE.md」，
    补硬规则：缺节视为未完成、指令与骨架分离、成稿不留占位符、非已落地项须可追溯、同功能跨语言
    同行；§6.4 落地状态改为与模板同一判据（python + rust 均有实现且有用例才算已落地）
  - AGENTS.md 作业前置补一句骨架出处，docs/README.md 说明模板属于规范而非资料
  - labs/argparser/argparser.md 按新骨架重写：路线图表、统一口径十一条 + 跨语言功能表、
    出入向依赖、测试六小节（覆盖率 / 重复度 / 静态检查 / 基准 / 契约逐项交代）、TODO 表
  - 工单：#91
  - 验证：python -m labs.argparser.parser_test、python -m labs.argparser.help_test 全绿
- docs[multi]:跨语言口径明确为 python 与 rust 必实现、其余留位不强制
  - 模板填写规则改为「文档必须是全的」：五门语言的列与行一律预留，未实现的格写 —、未落地的行写
    「未落地」，删行删列视同缺节；占位符只能删正文里的多余占位行，表格行列不删
  - 模板 §1 路线图表补 Zig 行并改为「五门一律列出」，§2.1 与 §4.1 / §4.2 / §4.4 / §4.5 表补 Zig 行；
    §2 示例行按新判据重写（可选语言未落地不改变状态）
  - CONTRIBUTING §6.3 硬规则与 §6.4 同步：python 与 rust 必实现，c++ / go / zig 可选但要留位；
    §1 快照表与 §4 各表按语言留行
  - AGENTS.md 作业前置补一句「五门语言的列与行一律预留」
  - labs/argparser/argparser.md：§1 补 Zig 行，§4.1 / §4.2 / §4.4 补 Rust / C++ / Go / Zig 占位行，
    §5 的 C++ / Go 待办扩到 Zig
  - 工单：#91
  - 验证：python -m labs.argparser.parser_test、python -m labs.argparser.help_test 全绿；
    六份相关文档的表格列数逐表核对一致
- docs[multi]:修正 argparser 路线图里对可选语言的措辞
  - 路线图「当前位置与下一步」把 rust 表述为「必实现的生产语言」，c++ / go / zig 明确为可选，
    与 §2 判据（可选语言未落地不改变状态）一致
  - 工单：#91
  - 验证：文档措辞调整，不改代码；python -m labs.argparser.parser_test 与 help_test 全绿
- docs[multi]:把 zig 显式占位写成硬规则并落实到 argparser 文档
  - 模板与 CONTRIBUTING §6.3 增加「zig 必须显式占位」：zig 属可选语言，但可选不等于可省略 ——
    §2 / §2.1 表头要有 zig 列，§1 与 §4.1 / §4.2 / §4.4 / §4.5 的表要有 zig 行（该节的表存在时），
    没有落地计划也照写 — /「未落地」，缺列缺行按缺节处理
  - 模板 §2 判据示例改为显式写明 c++ / go / zig 未落地不改变状态；§4 说明补「一旦建表就必须带 zig 行」
  - AGENTS.md 前置约束点明「其余（含 zig）」
  - labs/argparser/argparser.md：§4.2 zig 行的工具写明「zig build test 的覆盖率导出（工具待定）」，
    §4.5 明说五门语言（含 zig）都不设基准行，§4.6 列出 rust / c++ / go / zig 四门均未落地
  - 工单：#91
  - 验证：六份相关文档表格列数逐表核对一致；python -m labs.argparser.parser_test 与 help_test 全绿
- docs[multi]:统一文档文件名串形规范并改名两处违例文档
  - 约定：文档（*.md）文件名一律 kebab-case（串形），全小写、单词间用半角连字符，不用下划线、空格与驼峰
  - 两条例外均由「名字必须与它描述的对象对齐」推出，非风格偏好：模块档案随代码词干（代码 snake_case 则文档 snake_case）、仓库级规范与索引文件全大写
  - 改名必须同批更新所有引用（目录 README 索引、正文相对链接、脚本内路径），一次提交完成，不留指向旧名的链接
  - AGENTS.md 作业前置硬约束、CONTRIBUTING.md 新增 §6.6 及 §6 索引行、docs/MODULE-TEMPLATE.md 骨架使用说明同步该规则
  - 改名 docs/security/dengbao_nist_iso_mapping.md → dengbao-nist-iso-mapping.md，同步 docs/security/README.md 索引
  - 改名 labs/misc/vix_algorithm.md → vix-algorithm.md，同步 labs/misc/README.md 索引
  - 存量：docs/finance/ 下仍有一批下划线命名的资料文档（该目录另有 TRANSCRIBE.md 转录标准），改名单独一轮收敛，新写文档不得沿用旧形态
  - 验证：全仓库扫描 vix_algorithm 与 dengbao_nist_iso_mapping 无残留引用；两处改名均用 git mv，版本历史保留
- feat[python]:argparser 回收未知选项并可自动生成 help 子命令
  - parse_known_args 不再对未知选项报错：只把该 token 本身收进 extras，其后的 token 照常按位置参数分配（与 argparse 一致，不连带吞取值）；parse_args 仍严格报错并保留相似项建议
  - extras 连扫描序号一起收，跨命令层按命令行顺序还原，避免父子命令各自计数导致顺序错位
  - 登记子命令后自动生成 help：prog help 打印本命令长帮助，prog help a b 沿子命令名逐级下沉；走 HelpRequested 控制流，不写命名空间、也不进 SubParsers.commands()，只在帮助的 Commands 节末行占一行
  - help 仅在本命令位置参数已够填时生效；用户自己登记了同名子命令时以用户的为准；指向未登记的名字报 UsageError（unrecognized subcommand）
  - 文件范围：labs/argparser/parser.py、help.py、parser_test.py、help_test.py，文档同批更新 argparser.md（§2 口径与功能清单、§4.1 用例数与边界、§5 TODO 摘掉这两项）与 README.md
  - 语义一致性：两处改动都只落在 Python spec 侧，Rust 侧按 §2 新口径落地时对拍
  - 用例：parser_test 113 → 128，help_test 52 → 54，共 182 条
  - 工单：#90
  - 验证：python -m labs.argparser.parser_test、python -m labs.argparser.help_test 全绿；python -m ruff check labs/argparser 无告警
- feat[rust]:argparser 落地 Rust 侧 spec 与 error 两层
  - 新增 labs/argparser/mod.rs、spec.rs、error.rs：参数本体（Value / Namespace / Action / Nargs / Choices / DefaultValue / ValueParser / Argument）与失败口径（ErrorKind / UsageError / ParseError / best_match）
  - 类型与字段按语言机制改名并登记对照：nargs 收成 Nargs 枚举、const / type / global_ 分别落为 const_value / value_parser / global，MISSING 与 SUPPRESS 收成 DefaultValue::{Missing,Suppress}，HelpRequested 改携带命令全名 prog 而非借用
  - 浮点文本按 Python str(float) 对齐（整数补 .0、inf / nan 小写）；相似度与转换器文案的期望值一律由 Python 生成（--verbose ↔ --version = 0.8825、--flah ↔ --flag = 0.9333）
  - 23 条内联用例盖动作是否吃取值、Nargs 数量与收集形态、三个转换器的合法 / 非法 / 越界、Argument 占位与指代、命名空间写入顺序、相似项阈值、UsageError 非着色版式、ParseError 退出码
  - 文件范围：labs/mod.rs（声明子模块）、labs/argparser/{mod,spec,error}.rs；文档同批改 argparser.md（路线图、功能清单 rust 列与字段对照表、§3 依赖、§4.1 用例、§4.2 / §4.4 工具命令、§4.6 对拍样本、§5 拆成 parser / help 两项）、argparser/README.md、labs/README.md
  - 语义一致性：只新增 Rust 侧，Python spec 未改；parser 与 help 仍未落地，故两侧对拍暂只覆盖 spec / error 两层
  - 工单：#90
  - 验证：cargo fmt --all -- --check、cargo clippy -p labs --all-targets -- -D warnings、cargo test -p labs（23 passed）全绿；python -m labs.argparser.parser_test 与 help_test（182 条）照旧全绿
- docs[multi]:同步 labs 索引里 argparser 的 Rust 落地状态
  - labs/README.md 的项目表把 argparser 状态改为「Rust 侧 spec / error 已落、parser / help 未落」
  - 与 labs/argparser/argparser.md 路线图的表述对齐
  - 验证：纯文本索引改动，无代码影响
- docs[python]:修正 best_match 注释里与实现不符的相似度说明
  - 原注释称阈值 (Jaro-Winkler > 0.8) 能挡住 `--verbose` 与 `--version` 的互相推荐，实测二者相似度为 0.8825，已越过阈值
  - 改为陈述实际行为：前缀相同的长选项容易越过阈值，输入错一处时二者会互相推荐；阈值本身与 clap 的 did_you_mean 一致这一点不变
  - 只改注释，算法与阈值未动
  - 工单：#90
  - 验证：python -m labs.argparser.parser_test、python -m labs.argparser.help_test 全绿；python -m ruff check labs/argparser 无告警
- feat[rust]:argparser 落地 Rust 侧解析引擎
  - 新增 parser.rs: token 形态与短选项聚合、长选项前缀与歧义、位置参数分配与 REMAINDER、
    子命令与自动 help 子命令、env 兜底、必填 / 互斥 / 冲突 / 依赖校验、usage 片段
  - parse 走非宽容路径 (未知选项保留相似项建议), parse_known 仍收 extras, 两者共用 parse_run
  - with_version 登记 -V / --version, 子命令继承父命令版本时一并登记, 与 Python 侧构造期登记同口径
  - ParseError::Usage 改为 Box<UsageError>, 新增 Definition 变体 (命令链 dest 重复等, 退出码 1)
  - 文档同批: argparser.md 的路线图 / 功能表状态 / 覆盖清单 / 对拍样本 / TODO, 两个 README 的文件与状态列
  - 关联工单: #90
  - 验证: cargo test -p labs (43 条全过), cargo clippy -p labs --all-targets -- -D warnings,
    cargo fmt --check, python -m labs.argparser.parser_test
- feat[rust]:argparser 落地 Rust 侧 help 层与版式接入
  - 新增 labs/argparser/help.rs: usage 行、分节帮助(短/长)、错误块与 ANSI 着色,
    内联 9 条用例覆盖 usage 组成、章节顺序、标注、分组、对齐折行、子命令继承全局参数、
    错误版式与着色
  - parser.rs 接入渲染入口: format_help / format_usage / help_target 下沉,
    全局参数随子命令帮助带出
  - mod.rs 曝光 help 模块, 删去"帮助渲染尚未落地"的说明
  - 验证: cargo test -p labs 52 条全绿; cargo fmt -p labs -- --check 与
    cargo clippy -p labs --all-targets -- -D warnings 均无输出
  - 关联 #90
- feat[cpp]:argparser 落地 C++ 侧四层与用例
  - 新增 spec.hpp/.cpp: 取值动作、数量形态、转换器、参数定义与命名空间
  - 新增 error.hpp/.cpp: 用法错误类别、帮助与版本控制流、Jaro-Winkler 相似项建议
  - 新增 parser.hpp/.cpp: 选项匹配、位置参数分配、子命令与自动 help 子命令、校验
  - 新增 help.hpp/.cpp: usage 行、分节帮助、错误块与 ANSI 着色
  - 新增 parser_test.cpp: 31 个用例 / 155 处断言, 含 9 组帮助版式用例
  - 根 CMakeLists.txt 增 labs_argparser 库与 labs_argparser_test 目标, 接入 ctest
  - 语义与 Python spec 一致: 单趟左到右扫描、缺省值优先级、校验顺序、
    失败只抛异常不打印
  - 验证: cmake --build build/debug-dynamic --config Debug --target labs_argparser_test
    与 ctest -C Debug -R labs_argparser 通过
  - 关联 #90
- feat[go]:argparser 落地 Go 侧四层与用例
  - 新增 spec.go: 取值动作、数量形态、转换器、参数定义与命名空间
  - 新增 error.go: 用法错误类别、帮助与版本控制流、Jaro-Winkler 相似项建议
  - 新增 parser.go: 选项匹配、位置参数分配、子命令与自动 help 子命令、校验
  - 新增 help.go: usage 行、分节帮助、错误块与 ANSI 着色
  - 新增 parser_test.go / help_test.go: 31 条用例, 其中 9 条帮助版式用例
  - 语义与 Python spec 一致: 单趟左到右扫描、缺省值优先级、校验顺序、
    失败只返回错误不打印; 导出符号按 Go 约定 PascalCase, 包内私有保持小驼峰
  - 验证: go test ./labs/argparser 全绿(覆盖率 80.6%); gofmt -l 与 go vet 无输出
  - 关联 #90
- feat[zig]:argparser 落地 Zig 侧四层与用例
  - 新增 spec.zig: 取值动作、数量形态、转换器、参数定义与命名空间
  - 新增 error.zig: 用法错误类别、帮助与版本控制流、Jaro-Winkler 相似项建议
  - 新增 parser.zig: 选项匹配、位置参数分配、子命令与自动 help 子命令、校验
  - 新增 help.zig: usage 行、分节帮助、错误块与 ANSI 着色
  - 新增 parser_test.zig / help_test.zig: 21 条与 8 条用例(59 条断言)
  - 语义与 Python spec 一致: 定义与解析结果的字符串由解析器自身的 arena 持有,
    有效期到 deinit; 解析结果用 Outcome union 分出 ok / usage / help / version / definition
  - 验证: zig test labs/argparser/parser_test.zig 与 help_test.zig 全绿;
    zig fmt --check labs/argparser 无输出
  - 关联 #90
- docs[multi]:同步 argparser 五侧落地状态与用例统计
  - labs/README.md 状态行改为 Python spec + Rust / C++ / Go / Zig 四侧四层齐,
    明确 parse_or_exit / print_help 未落
  - labs/argparser/README.md 文件表补齐 C++ / Go / Zig 四层与各自用例文件,
    用法段补 cargo / cmake / ctest / go / zig 运行命令
  - argparser.md 按 docs/MODULE-TEMPLATE.md 校准: 路线图改四侧已落四层,
    功能清单补齐 c++ / go / zig 列的符号与命名差异, 测试节写实测用例条数
    (Python 128 + 54 / Rust 52 / C++ 31 / Go 31 / Zig 21 + 8) 与 Go 覆盖率 80.6%,
    契约节记录五侧版式对拍口径, TODO 收敛到 parse_or_exit / print_help 等五项
  - 验证: 文档所述命令逐条实跑, python -m + cargo test + ctest + go test + zig test 全绿
  - 关联 #90
- feat[zig]:argparser 补 parse_or_exit 与 print_help 入口
  - parser.zig 新增 print_help(writer, long): 帮助写流, 末尾补一个换行
  - parser.zig 新增 parse_or_exit(argv, out, err): 帮助 / 版本写 out 退 0,
    用法错误写 err 退 2, 成功不打印; 定义期错误 panic, 与其余四侧同口径
  - 新增 ExitResult union(ok / exit) 与 exit_code(), 收口入口的返回形态
  - 帮助下沉按 HelpRequested.prog 定位命令链上的目标解析器(parser_by_prog),
    子命令帮助写到同一路流
  - help_test.zig 新增「帮助: 打印与退出码」用例, 覆盖 print_help 末尾换行、
    三条退出路径与子命令帮助下沉
  - 验证: zig test labs/argparser/parser_test.zig 21 条、help_test.zig 9 条全绿;
    zig fmt --check labs/argparser 无输出
  - 关联 #90
- docs[multi]:同步 argparser 五侧入口收口状态
  - argparser.md 路线图与阶段表: Rust / C++ / Go / Zig 四侧由「部分落地」改「已落地」,
    说明改为四层与入口齐
  - 功能清单「解析入口与退出码」行补齐各侧 parse_or_exit / print_help 符号并改已落地,
    Zig 命名差异补入口收 *std.Io.Writer 与 ExitResult union
  - 测试节写实测条数(Zig help_test.zig 9 个用例 / 73 条断言), 覆盖边界补入口落点,
    契约节同步断言条数
  - TODO 删去「四侧收口」一项, 下一步指向派生式声明与 shell 补全
  - labs/README.md 状态行改为「四层与 parse_or_exit / print_help 入口齐」
  - 验证: python -m labs.argparser.parser_test / help_test、cargo test -p labs(52)、
    ctest -R labs_argparser、go test ./labs/argparser、zig test 两侧全绿
  - 关联 #90
- feat[python,rust,cpp,go]:argparser 落地 @file 前缀取参
  - Python spec 新增 fromfile_prefix_chars 与 _expand_files, 展开只在解析入口做一次,
    子命令沿用展开后的 token(与 argparse 一致)
  - 口径: 每行原样作一个 token(不拆词、不去空白、不认注释), 按 LF 拆行并去掉行尾 CR,
    末尾换行不多出空 token; 展开结果里再出现的前缀继续展开; 嵌套超过 16 层按用法错误报
    (挡住自引用); 打不开文件报 UsageError(kind=OTHER), 文案 unable to open file '<路径>'
  - Rust / C++ / Go 对等: with_from_file_prefix_chars / with_from_file_prefix_chars /
    WithFromfilePrefixChars, 各带一条用例(嵌套展开与打不开报错)
  - Zig 侧未落: 0.17 起文件读写要传 Io, 解析入口要么收 Io 要么改由调用方预展开,
    形态未定, 已在模块文档 §5 登记
  - 验证: python -m labs.argparser.parser_test 137 条、help_test 54 条全绿, ruff 通过、
    pyright 无新增报错; cargo test -p labs 53 条、cargo fmt --check 与 clippy 全绿;
    ctest -R labs_argparser 通过; go test 32 条、gofmt -l 与 go vet 无输出
  - 关联 #90
- docs[multi]:同步 argparser 的 @file 取参口径与用例数
  - argparser.md 路线图与阶段表补 @file 取参的落地范围(Python / Rust / C++ / Go 四侧,
    Zig 因 0.17 起文件读写要传 Io 暂未落)
  - 统一口径新增第 13 条: 每行原样一个 token、按 LF 拆行去行尾 CR、嵌套继续展开、
    16 层上限、打不开按用法错误报
  - 功能清单新增 @file 行, 五侧符号逐列写齐, Zig 记 — 与原因; 状态记部分落地
  - 测试节改用例数(Python 137 / Rust 53 / C++ 32 用例 157 处断言 / Go 32),
    覆盖边界补 @file 的七项
  - TODO 拆成两条: Zig 侧 @file 取参(入口形态待定, 中)、shell 补全(低)
  - labs/argparser/README.md 用法补 fromfile_prefix_chars 一条
  - 验证: python -m 两侧用例、cargo test / fmt / clippy、ctest -R labs_argparser、
    go test / gofmt / go vet 全绿
  - 关联 #90
- feat[python,rust,cpp,go,zig]:argparser 落地 overrides_with
  - Spec 层 Argument 新增 overrides_with(名字或 dest), 收尾顺序改为
    覆盖 → 环境变量兜底 → 校验 → 填默认值
  - 口径: 双向、命令行上后出现的留下、先出现的退回默认值; 环境变量与默认值不参与
    「出现顺序」, 只看命令行
  - 五侧各记命令行出现顺序(Python 用 _Run.seen, Rust/C++/Go 用 seen, Zig 复用有序的
    present), 并按 dest 摘掉落选者
  - Namespace 增加删除入口: Python __delitem__ / Rust remove / C++ erase / Go Remove /
    Zig remove
  - 五侧各带一条用例, 覆盖「后出现者胜」与反向时先出现的退回默认值
  - 引用解析失败统一报 overrides_with / conflicts_with / requires 指向了未登记的参数
  - 验证: python -m labs.argparser.parser_test 146 条、cargo test -p labs 54 条、
    ctest -R labs_argparser 33 个用例、go test 33 条、zig test 22 条全绿
  - 关联 #90
- feat[python,rust,cpp,go,zig]:argparser 落地帮助宽度自适应
  - 五侧 Parser 新增 auto_width(默认关)与生效宽度入口: Python width() /
    Rust Parser::width / C++ Parser::width / Go Parser.Width / Zig Parser.width,
    帮助渲染改用生效宽度, 不再直接读 max_width
  - 口径: 默认仍固定 max_width(100), 不读 COLUMNS, 各平台版式一致; 开了 auto_width 才按
    COLUMNS 取, 去掉首尾空白后须为正整数, 否则退回 max_width
  - Go / Zig 的子命令把 auto_width 一并继承, 与 max_width 同一处
  - 各侧一条用例: 默认不读 / 未开不生效 / 开了读 COLUMNS / 非法与非正退回 / 缺省退回
  - Zig 侧 with_max_width 的入参更名 limit, 避开与新增 width() 的名字遮蔽
  - 验证: python -m labs.argparser.parser_test 152 条、cargo test -p labs 55 条(clippy 与
    fmt 全绿)、ctest -R labs_argparser 34 个用例 / 165 处断言、go test 34 条、
    zig test 23 条 + help 9 条, 全部通过
  - 关联 #90
- docs[multi]:同步 argparser 的覆盖与宽度口径
  - 统一口径新增第 14 条: overrides_with 双向、后出现者胜、先出现的退回默认值,
    只认命令行顺序, 收尾顺序固定为 覆盖 → 环境变量 → 校验 → 默认值
  - 统一口径第 11 条改宽度口径: 默认仍固定 max_width、不读 COLUMNS, 开 auto_width 才读,
    去掉首尾空白须为正整数, 否则退回 max_width
  - 功能清单新增「覆盖」「帮助宽度」两行, 五侧符号逐列写齐
  - 路线图与用例数改用实测值(Python 206 / Rust 55 / C++ 34 用例 165 处断言 / Go 34 /
    Zig 23), 覆盖边界补 overrides_with 与宽度的七项
  - TODO 里 overrides_with 与终端宽度自适应两项已落地, 前者收窄为 required_unless_present /
    多值组与覆盖叠加时的优先级
  - labs/argparser/README.md 用法补 overrides_with 与 auto_width 两条
  - 验证: 五侧用例与静态检查实跑全绿
  - 关联 #90
- feat[zig]:argparser 补齐 @file 取参
  - Zig 0.17 起标准库的文件读写都要传 Io, 故入口形成为「前缀与 Io 一起登记」:
    Parser.with_fromfile_prefix_chars(chars, io), 内部把两样收进 Include 结构,
    不登记即不展开, 不会出现「登记了前缀却没有 Io」的中间态
  - 展开口径与其余四侧逐条一致: 每行原样一个 token(不拆词、不去空白、不认注释)、
    按 LF 拆行去行尾 CR、末尾换行不多出空 token、嵌套继续展开、16 层上限、
    打不开文件报 UsageError(kind=other, 文案 unable to open file '<路径>')
  - 读文件走 std.Io.Dir.cwd().readFileAlloc(io, ...), 分配用解析器自身的 arena
  - 新增用例: 临时目录里写内层/外层文件, 断言嵌套展开的结果与打不开的报错
  - 验证: zig test labs/argparser/parser_test.zig 24 条、help_test.zig 9 条全绿;
    zig fmt --check labs/argparser 无输出
  - 关联 #90
- feat[multi]:argparser 支持必选组与条件必填并接入 clang 配置
  - 五语言落地「必选组」与「条件必填」: add_value_group 登记的组内参数可以同时出现,
    required 为真时至少出现一个(缺了报 <组名> 那行); required_unless_present 列出的参数
    只要有一个出现过, 本参数就不算必填
  - 校验顺序五侧统一为 conflicts_with → 互斥组 → 多值组 → requires → 必填; 判据只看校验
    时刻的「出现过」集合, 因此被 overrides_with 覆盖掉的参数不再算出现过, 依赖它的条件
    必填回退为必填
  - 涉及语言与文件: python(parser/spec)、rust(parser/spec)、cpp(parser/spec 的 .hpp/.cpp)、
    go(parser/spec)、zig(parser/spec) 五侧同名文件同步, 用例 python 159 / rust 56 /
    cpp 35(172 处断言) / go 35 / zig 25+9 条
  - Python 侧补 ValueGroup 到包门脸, 并清掉 pyright 的 90 条报错: Namespace 声明
    __getattr__、SubParsers 先断言非空、help_test 用 bool() 收窄、add_argument 把位置参数
    的名字挪到窄化未受干扰处取出
  - 接入仓库根的 .clang-format / .clang-tidy / .clangd: C++ 12 个源文件按配置重排(6557 处,
    本提交的 diff 大部分是排版), clang-tidy 告警 131 → 0(倒序遍历改 views::reverse、
    version/parser_by_prog/expand_files/parse_tokens/Value::text 改迭代、Value 的值语义递归
    按 NOLINT 豁免、系统头 xutility 由 HeaderFilter 排除), clangd 走 .clangd 的兜底参数
  - 文档: argparser.md 同步统一口径第 6/15 条、功能清单、用例数、覆盖率与 C++ 门禁状态;
    README 补 add_value_group 与 required_unless_present
  - 验证: python all checks passed、cargo test 56 passed、ctest 2/2、go test ok、
    zig test 25+9 全绿; clang-format --dry-run -Werror 12 文件 0 违规、clang-tidy 7 个 TU
    0 告警、clangd --check 0 errors、ruff 与 pyright 均 0 报错
  - 关联 #90
- release version 0.2.41

## [0.2.40] - 2026-11-14
### Changed
- add[vscode]: 新增vscode各环境配置
- release version 0.2.40

## [0.2.39] - 2026-11-14
### Changed
- fix[python]:对齐 mopr 的 license 工具修复
  - notices 写 THIRD-PARTY-NOTICES.md 固定 newline="\n"，Windows 上不再产出 CRLF
  - python 审计优先读 PEP 639 的 License-Expression，只声明表达式的包不再判为未标注
  - 手写首尾 | 切片改用 removeprefix/removesuffix；rust 处理器的未使用变量恢复 _hit_dir
  - 验证：python -m panshi.tool.license_audit.license_audit_test 8 项、
    python -m panshi.tool.license_header.license_header_test 3 项通过
  - 工单: #89
- release version 0.2.39

## [0.2.38] - 2026-11-14
### Changed
- docs[multi]:同步 source_gaps 与 #60 的剩余缺口
  - 删除「民航 2001–2002 制度归属文件」：该期间无专属制度，按《企业会计制度》执行，
    结论已写在 minhang_2003/README.md
  - 保险/证券口径改为「1998 年前后发布的单行会计制度」，不锁具体年份
  - 验证：python scripts/finance_md_check.py 0 违规 / 295
  - 工单: #87
- build[rust]:将 rust-analyzer 纳入工具链组件
  - rust-toolchain.toml 的 components 增加 rust-analyzer，由 rustup 装同版本 server
  - 编辑器指向 $CARGO_HOME/bin/rust-analyzer.exe 即可随工具链切换，避免
    proc-macro-srv 与 rustc 版本错位导致 invalid metadata version
  - 验证：rust-analyzer --version 为 1.100.0；cargo test --workspace 全部通过
  - 工单: #88
- release version 0.2.38

## [0.2.37] - 2026-11-13
### Changed
- fix[python]:附件按 URL 去重并核对两份 2026 征求意见稿附件
  - casc_sync 按附件 URL 去重：页面在「附件」清单与「附件下载」各列一次，同一 PDF
    原被判成两个附件，正文整段重复
  - 重新生成工作通知 5 条（15/16/21/22 号解释与 30 号配套），删除多归档的 PDF 与重复正文
  - 核对：解释第 21 号 13 页 + 起草说明 7 页；22 号 6 + 4 页；会计科目修订稿 178 + 13 页，
    正文均到末页
  - 写文件改用 newline="\n"，避免 Windows 上产出 CRLF
  - 验证：python scripts/finance_md_check.py 0 违规 / 307；attachments 索引无重复行
- refactor[python]:去掉跨分类重复条目与重复整理稿
  - casc_sync 按正文指纹去重：同一文件同时挂在「工作通知」「其他规定」时只收先出现的一条
  - 删除 10 个重复条目：解释 16/17/19/20 的印发通知、2020–2025 五份年报通知、
    2023 年度保险公司报表格式通知；保留解释与其他规定下的同名条目
  - 删除 cas_coa_draft_2026.md / .pdf 与起草说明：与财办会〔2026〕35 号通知的附件 1、2
    字节一致，只保留通知条目
  - README 工作通知表由 52 条改为 42 条并重排编号；35 号行改指 cas_notice_20260930.md
  - 清理 3 个随条目删除而孤立、且与保留条目重复的 PDF
  - 验证：python scripts/finance_md_check.py 0 违规 / 295；附件无孤儿、无缺失
- release version 0.2.37

## [0.2.36] - 2026-11-13
### Changed
- docs[multi]:归档 2024 应用指南汇编 41 章
  - 新增 guides/: casg_00..casg_42（缺 15、38）, 按准则编号归档
  - 底稿存 guides/raw/, 来源审计文库, 抓取 2026-11-13
  - source_gaps.md 的 CAS 15 个科目改为"指南已归档, 待逐条核对"
  - cas/README.md 增加 guides 目录说明
  - 验证: python scripts/finance_md_check.py 0 违规
  - 工单: #84
- release version 0.2.36

## [0.2.35] - 2026-11-13
### Changed
- docs[multi]:归档财政部官网 49 号原文
  - 归档 raw/mof_2001_49.html（162 KB, UTF-8 无 BOM / LF）
  - README 的来源改为财政部官网, 维基文库作校对源
  - 注明官网页面无表格, 确认 49 号不含报表格式
  - 验证: python scripts/finance_md_check.py 0 违规
  - 工单: #81
- docs[multi]:澄清 49 号报表格式由企业会计制度兜底
  - source_gaps.md 删除"银行/保险历史主表格式缺"一条, 节号顺延
  - jinrong_2001/README.md 说明 49 号只约定报表种类/项目/附注, 表样沿用会企 01/02
  - 验证: python scripts/finance_md_check.py 0 违规
  - 工单: #82
- docs[multi]:归档 1993 金融保险企业财务制度
  - 新增 finance_insurance_1993_11_fulltext.md: 13 章 93 条 + 固定资产分类折旧年限表
  - 归档底稿 raw/cjtax_1993_11_insurance.html（GBK 转 UTF-8）与 raw/dongao_143997.html
  - liangze_1993/README.md 索引与财务制度表改为已归档, 去掉过时线索
  - source_gaps.md 删除该条, 节号顺延
  - 验证: python scripts/finance_md_check.py 0 违规
  - 工单: #83
- release version 0.2.35

## [0.2.34] - 2026-11-13
### Changed
- docs[multi]:同步原文缺口登记的剩余过时表述
  - source_gaps.md: 49 号改为银行/保险 2019 年后已由 36 号落库, 2001-2018 区间仍需自设计
  - source_gaps.md: 37 号改为会保险 01-04 已全落; OCR 环境改为 3.13.17; 优先级 5 的三项标记已归档
  - baoxian_2023/README.md: 36 号银行/保险版 01/02 已落, 03/04 未落
  - 验证: python scripts/finance_md_check.py 0 违规
  - 工单: #77
- docs[multi]:精简 source_gaps 只保留当前缺口
  - 删除已补齐的 2003-2005 行业核算办法、1993 两则两制与金融各制度条目
  - 保留 49 号银行/保险历史主表、金融保险财务制度、未归档子行业制度
  - 并入地方教育附加 9 个地区, 保留非文件类四项
  - 删除历史完成项与优先级列表
  - 验证: python scripts/finance_md_check.py 0 违规
  - 工单: #78
- docs[multi]:归档财会〔2003〕17 号证券公司执行金融企业会计制度衔接规定
  - 新增 zhengquan_2003_17.md: 通知 + 会计政策变更 + 12 项科目修改 + 报表项目调整 + 附表清单
  - 归档底稿 raw/mof_80363.html（UTF-8 无 BOM / LF）
  - 页面两处字体乱码按上下文恢复; 表样引用 zhengquan_2004 的会证系列
  - jinrong_2001/README.md 增补证券公司衔接规定一节
  - 验证: python scripts/finance_md_check.py 0 违规
  - 工单: #79
- docs[multi]:为 49 号补维基文库底稿
  - 归档 raw/wikisource_2001_49.wiki（133 KB wikitext, UTF-8 无 BOM / LF）
  - README 的来源与底稿两行改为维基文库, 去掉"未留存"
  - 注明维基版 164 条 15 章与全文一致, 可作校对源
  - 验证: python scripts/finance_md_check.py 0 违规
  - 工单: #80
- release version 0.2.34

## [0.2.33] - 2026-11-13
### Changed
- docs[multi]:归档 1984 年征收超标准排污费财务管理和会计核算办法
  - 新建 docs/finance/cas/paiwu_1984/: 正文十条、README、底稿
  - 底稿 raw/esnai_2619.html 转 UTF-8 无 BOM / LF
  - cas/README.md 制度版本表登记
  - 验证: python scripts/finance_md_check.py 0 违规
  - 工单: #76
- release version 0.2.33

## [0.2.32] - 2026-11-13
### Changed
- docs[multi]:同步财政制度原文缺口的过时表述
  - source_gaps.md: 施工 70 号、交通 1 号的报表格式改为已补齐; 民航 12 号按 TRANSCRIBE §5.2 不再计为缺口
  - source_gaps.md: 36 号与 32 号的落地状态改为已落; 1993 金融 11 号补记报表编制说明未取得
  - source_gaps.md: 行业财务制度改为已归档 8 份, 仅剩金融保险企业财务制度
  - liangze_1993/README.md: 施工全文的报表格式与归档状态同步
  - 验证: python scripts/finance_md_check.py 0 违规
  - 工单: #74
- docs[multi]:补齐 1993 金融企业会计制度的报表编制说明
  - 归档底稿 raw/esnai_29558.html（会计视野法规库, UTF-8 无 BOM, LF）
  - finance_industry_1993_11_fulltext.md 补录第五章「三、会计报表编制说明」四节
  - 同步文件头部的来源/底稿/完整度, 以及 README 与 source_gaps 的缺口表述
  - 验证: python scripts/finance_md_check.py 0 违规
  - 工单: #75
- release version 0.2.32

## [0.2.31] - 2026-11-13
### Changed
- fix[rust]:将 panshi-macros 调整为 dev-dependency
  - panshi 的 lib 代码不引用宏, 只有 cache::store 的 #[cfg(test)] 用例使用
  - 声明在 [dependencies] 会触发 cargo::unused_dependencies 警告
  - 移到 [dev-dependencies] 后 cargo check 不再告警, cargo test 仍可编译宏用例
  - 验证: cargo check -p panshi / cargo test -p panshi / cargo clippy --workspace --all-targets -- -D warnings
- build[rust]:将工具链升级到 1.100.0
  - rust-toolchain.toml 的 channel 从 1.98.1 调整为 1.100.0, 同步注释中的版本说明
  - 验证: cargo check / test / clippy / fmt 在 1.100.0 下通过
  - 工单: #73
- release version 0.2.31

## [0.2.30] - 2026-11-12
### Changed
- fix[multi]:将 Cargo.toml 的行尾规范回 LF
  - 工作区此前被 Python write_text 写成 CRLF, git add 规范化后索引为 LF, 掩盖了工作区状态
  - auto-changelog 按工作区原行尾提交, CRLF 被写入 blob, 导致 git status 长期显示假改动
  - 将 Cargo.toml 转为 LF 并重新暂存, 恢复 .gitattributes 的 eol=lf 约束
  - 验证: git ls-files --eol 为 i/lf w/lf, git diff --ignore-space-at-eol 为空
- release version 0.2.30

## [0.2.29] - 2026-11-12
### Changed
- refactor[python]:将 labs/core 改名为 labs/misc
  - core 只是策略与算法实验代码, 不具备 core 地位; 迁移到 labs/misc
  - 导入与文档路径由 labs.core / labs/core 改为 labs.misc / labs/misc
  - 验证: import labs.misc.option 通过; python -m mpr.flag.flag_test 通过; labs 不随发行物打包
  - refs #70
- release version 0.2.29

## [0.2.28] - 2026-11-12
### Changed
- refactor[python]:将 types 迁入 mpr/base
  - mpr/types.py 与 types.md 移到 mpr/base/, 避免包根公共类型造成循环引入
  - mpr.base 的按需加载表加入 types 子模块, 支持 from mpr.base import types
  - 更新 base/mpr README、CONTRIBUTING 与 types 文档路径; 清掉已过时的断链说明
  - 验证: from mpr.base.types import SCALAR_SPECS; python -m mpr.flag.flag_test;
    python -m mpr.base.dotenv_test; wheel 含 mpr/base/types.py
  - refs #68
- refactor[python]:将 core 从 mpr 迁入 labs
  - mpr/core 整体迁到 labs/core, 内部导入由 mpr.core 改为 labs.core, mpr.base 引用保持不变
  - mpr/labs/panshi README、CONTRIBUTING、pyproject 与 MANIFEST 同步; core 仍不随发行物打包
  - 更新目录树与已知断链说明, 清理已不存在的 mpr.core 排除项
  - 验证: import labs.core.option; python -m mpr.flag.flag_test; wheel/sdist 不含 labs/core
  - refs #69
- release version 0.2.28

## [0.2.27] - 2026-11-12
### Changed
- refactor[python,rust,go,cpp,zig]:将 flag 收拢到 mpr/flag 目录
  - `mpr/flag.*` 与各语言用例、flag.md 迁入 mpr/flag/, 新增 Python 包门脸与目录 README
  - Python 变为 `mpr.flag` 包; Rust 用 `#[path = "flag/flag.rs"]` 保持 `mpr::flag`;
    Go 包名改为 `flag`, C++ 命名空间改为 `mpr::flag`, CMake 目标路径同步
  - 根 README、mpr README、MANIFEST 与测试命令同步; wheel 只带 mpr/flag 下的 Python 文件
  - 验证: python -m mpr.flag.flag_test; cargo test --workspace; go test ./mpr/flag;
    ctest --preset release-dynamic; zig test mpr/flag/flag_test.zig
  - refs #67
- release version 0.2.27

## [0.2.26] - 2026-11-12
### Changed
- feat[cpp,go,zig]:补齐命令解析库的多语言实现
  - 语言轴线调整为 Python spec + Rust 生产主线, Go 工具链/对等实现, C++ 存量依赖, Zig 技术储备;
    AGENTS、CONTRIBUTING、README 同批更新
  - C++: 新增 panshi/cli/flag.hpp / flag.cpp 与用例; 根 CMakeLists.txt、CMakePresets.json、
    conanfile.py 走 MSVC v143 + C++20 + Conan 2, 与 mopr 的构建布局一致
  - Go: 新增 panshi/cli/flag.go 与用例, 包 cli
  - Zig: 新增 panshi/cli/flag.zig 与用例, 已覆盖内建类型与 func; 自定义 Value / 遍历留 TODO
  - 语义一致性: 各语言使用同一批边界与期望值; 错误文案 parse error / value out of range、
    usage 版式与退出码一致
  - 验证: python -m panshi.cli.flag_test; cargo test --workspace; go test ./panshi/cli;
    ctest --preset release-dynamic; zig test panshi/cli/flag_test.zig
  - refs #64
- refactor[python,rust,go,cpp,zig]:拆分 mpr 为独立基础库并重组 crates
  - mpr 从 panshi 移出为一级模块: Python 发行包 quant1x-mpr(import mpr)、Rust 包
    quant1x-mpr(lib 名 mpr), panshi 与 mpr 不再共享发布物
  - flag 从 panshi/cli 迁到 mpr/flag.*, 删除 panshi/cli; Go 包改为 mpr, C++ 目标改为
    mpr_flag, Zig 测试路径同步
  - panshi 声明 quant1x-mpr 依赖(工具的项目布局与 .env 读取); 两个 pyproject 分别构建,
    wheel/sdist 内容与依赖已核对
  - macros 迁入 crates/macros; lib.rs 只保留宏入口, 实现拆到 cron_cache.rs
  - 同步 Cargo 工作区成员、CMake/Conan 目标、README/CONTRIBUTING/各层模块文档
  - 验证: python -m mpr.flag_test; python -m mpr.base.dotenv_test; cargo test --workspace;
    cargo clippy --workspace --all-targets -- -D warnings; go test ./mpr/...;
    ctest --preset release-dynamic; zig test mpr/flag_test.zig
  - refs #65
- build[python,rust]:取消 mpr 单独发行并随 panshi 捆绑
  - 删除 mpr/pyproject.toml、MANIFEST.in、LICENSE; 根 pyproject 将 mpr 与 mpr.base 纳入
    panshi 的 wheel/sdist
  - 去掉 panshi 对 quant1x-mpr 的依赖; 根 MANIFEST 恢复 graft mpr, 继续排除 mpr/core 与
    mpr/scoring
  - Rust 侧 mpr/quant1x-mpr 标 publish = false, 保留工作区成员与 mpr::flag 路径
  - 文档同步: 只发布 panshi 一个发行包, mpr 版本随 panshi
  - 验证: 单一 wheel 同时含 mpr 与 panshi 且无 core/scoring; 安装后 import mpr 可用;
    Python/Rust/Go/C++/Zig 用例通过
  - refs #66
- chore[python]:将 pyright 的 pythonVersion 对齐到 3.12
  - 与 pyproject.toml 的 requires-python 基线保持一致, 类型检查目标不再高于运行基线
- release version 0.2.26

## [0.2.25] - 2026-11-12
### Changed
- feat[python,rust]:命令解析库 Rust 落地并补齐浮点口径
  - Python spec 修正浮点解析: 十六进制浮点必须带 p 指数, 下划线按 Go 字面量规则, NaN 不接受
    符号; 与 Go 1.27 的 ParseFloat 对齐
  - Rust 新增 panshi/cli/flag.rs 与 mod.rs: FlagSet / Flag / Value、string/bool/int/float、
    var/func、usage、错误与 help, 由 panshi/mod.rs 声明 pub mod cli
  - 语义一致性: 两侧使用同一批边界与期望值; 错误文案 parse error / value out of range、
    usage 版式与退出码一致; Rust 自定义 Value 需 Clone 并以 Rc 共享状态
  - 涉及范围: panshi/cli/{flag.py,flag_test.py,flag.rs,mod.rs,flag.md,README.md} 与 panshi/mod.rs
  - 验证: python -m panshi.cli.flag_test; cargo test --workspace; cargo clippy -p panshi
    --all-targets -- -D warnings; cargo fmt --all -- --check
  - refs #63
- release version 0.2.25

## [0.2.24] - 2026-11-12
### Changed
- feat[python]:实现 Go flag 风格的命令行解析库
  - 新增 panshi.cli.flag: FlagSet / Flag / Value, 支持 -name、--name、-name=value、-name value、
    -- 终止符与首个非 flag 参数停止解析
  - 内建 string / bool / int / float 与 var / func 扩展; 错误文案、usage 版式与退出码对齐 Go 1.27
  - 新增 panshi/cli 目录文档与用例, panshi/README 登记子目录
  - 验证: python -m panshi.cli.flag_test 通过; 与本机 Go 1.27.3 的 flag 按同一批参数向量对拍
  - refs #62
- release version 0.2.24

## [0.2.23] - 2026-11-11
### Changed
- docs[multi]:重建金融企业会计制度全文并归档报表原件
  - 正文按厦门大学会计发展研究中心转载（`raw/xmu_info2403_5264.html`）重建：章节标题补 `##` / `###`，银行业 72 与金融性公司 82 两张科目表按列还原为单栏，会金 01/02/03 与 02 表附表 1 的表格转内嵌 HTML
  - 归档财政部 11 号文「会计报表」附件原件 `raw/mof_1993_11_forms.doc`（193.5 KB，MD5 1ecc07841bd571c0083d88180247f84d），只有四张空白表样
  - 四张报表与该原件逐格核对一致：项目名、行次共 186 个数、「编制单位」/「编报单位」用字各有出处
  - 03 表行次 17、18 与 26–28、36 的空号为原件如此，非漏抄，已在文首「核对」条注明
  - `README.md` 索引补底稿与核对结论，「已知缺口」记入报表编制说明尚未取得
  - 验证：python scripts/finance_md_check.py 违规 0 / 260
- release version 0.2.23

## [0.2.22] - 2026-11-09
### Changed
- docs[multi]:归档施工企业会计制度网页与 5 个 doc 附件
  - 底稿来自正保会计网校法规库：网页（GBK 转 UTF-8）与会计科目表、科目使用说明、
    会计报表种类和格式、会计报表编制说明、附录分录举例 5 个 .doc
  - 附件含 65 个科目、会施 01/02/03 与附表 1，补齐现有全文缺的报表格式与使用说明
  - 文本抽取脚本沿用 MS-DOC 分片表方案，正文待按原文重建后再替换 md
- docs[multi]:施工企业会计制度全文按正保会计网校附件重建
  - 正文取正保会计网校法规库页面：总说明、附注、二、会计科目、三、会计报表与附录
  - 5 个 .doc 附件按 MS-DOC 分片表抽取：会计科目表、科目使用说明、会计报表种类和格式、
    会计报表编制说明、附录分录举例
  - 补回上一版缺的科目使用说明（65 条）与会施 01/02/03、附表 1 表体；会施 01 两页合并
  - 表格转内嵌 HTML，利润分配表与分录表补回竖排表头，附录分录表 1030 行
  - 验证：65 个科目、65 条使用说明、8 张表、全角字母数字 0
- docs[multi]:归档施工、房地产开发企业财务制度全文
  - 来源厦门大学会计发展研究中心（〔93〕财预字第 6 号），底稿 raw/xmu_finance_1993_6.html
  - 十二章 96 条按原文分章，章节标题补为 ##，全角字母数字转半角
  - README 财务制度台账：第 4 项文号补为〔1993〕财预字第 6 号，状态改为已归档
  - 验证：12 章、96 条，正文与网页逐段对应
- docs[multi]:归档工业企业财务制度全文
  - 来源厦门大学会计发展研究中心（〔1992〕财工字第 574 号），底稿 raw/xmu_finance_industry_1992_574.html
  - 十二章 89 条按原文分章，章节标题补为 ##，全角字母数字转半角
  - README 财务制度台账：第 1 项文号补为〔1992〕财工字第 574 号，状态改为已归档
  - 废止日 2008-01-31（来源页字段）
- docs[multi]:归档工业企业执行企业会计制度衔接规定
  - 财会〔2003〕31 号，来源国务院国资委转载财政部文件
  - 收进 qtye_kuaiji_2001 目录：通知、附件全文（调账原则、账目调整、会计报表三节），段落按原文分段
  - 底稿 raw/industry_transition_2003.html，README 资料说明登记
- docs[multi]:邮电通信企业会计制度全文按原文重排
  - 来源厦门大学会计发展研究中心，底稿 raw/xmu_post_1993_13.html
  - 章节补齐：一、总说明／二、会计科目（一）（二）／三、会计报表（一）（二）
  - 63 个科目、会邮 01/02/03 与附表 1/2 共 7 张表转内嵌 HTML，同表头跨页合并
  - 原文标「（略）」的使用说明与分录举例不补，按用户口径举例类不作为缺项
  - 验证：63 个科目、7 张表、全角字母数字 0
- docs[multi]:归档农业企业财务制度全文
  - 来源厦门大学会计发展研究中心（〔1992〕财农字第 344 号），底稿 raw/xmu_finance_agriculture_1992_344.html
  - 十三章 81 条按原文分章，章节标题补为 ##，全角字母数字转半角
  - 与《农业企业会计制度》同文号但内容不同：本份为财务制度条文，无会计科目与报表
  - README 财务制度台账第 5 项状态改为已归档
- docs[multi]:新增 docs/finance 原文转录规格与检查脚本
  - docs/finance/TRANSCRIBE.md：编码、字符、结构、表格、举例、验收六节，明确禁止制表符画框与管道表
  - scripts/finance_md_check.py：检查 BOM/CRLF/非 UTF-8、全角字母数字、画框表、管道表、_fulltext 缺章节
  - 顺带修正 README、证监会附注、房地产全文、三份 README 的 CRLF 与全角数字
  - 当前 19/256 份不达标，清单见脚本输出
- docs[multi]:在 AGENTS.md 固定法规原文转录标准
  - 作业前置硬约束新增一条：整理 docs/finance 下 Markdown 前必读 TRANSCRIBE.md 并按规则执行
  - 明确自查用 scripts/finance_md_check.py，报错改到零；不涉及 git 钩子
- docs[multi]:商品流通企业会计制度全文按行重建
  - 按 <br> 分行重抽，章节补齐：一、总说明／二、会计科目（一）（二）／三、会计报表（一）（二）
  - 65 个科目合成一张表，会商 01/02/03 与附表 1/2 共 7 张表转内嵌 HTML
  - 附表 2 的竖排表头按 rowspan/colspan 还原（销售净收入／成本各分人民币、美元）
  - 科目使用说明原文页没有，在文件头与小节处注明，不补写
  - 验证：65 个科目、7 张表、全角字母数字 0、自查无报错
- docs[multi]:对外经济合作企业会计制度全文按行重建
  - 按 <br> 分行重抽，章节补齐；底稿 raw/xmu_foreign_1993_3.html
  - 科目表 91 行补成 4 列（左右半栏），外经会 01/02/03 与附表共 7 张表转 HTML
  - 附表按 12 列还原：项目、行次 + 5 个业务的金额与外币折美元数
  - 科目使用说明原文页没有，注明不补；分录举例标「略」不补
  - 验证：7 张表、全角字母数字 0、无画框残留、自查通过
- docs[multi]:为缺章节的法规全文补 ## 标题
  - 按一、总说明/二、会计科目/三、会计报表/第X章补章标题，共 47 处
  - 覆盖施工 2004、铁路 2004、农业 2005、民航 2003、外商投资、金融 2018、个体户、电信、交通运输等
  - 转录规格自查：违规文件由 19 降至 6
- docs[multi]:个体户会计制度补章节标题
- docs[multi]:金融企业财务报表格式补章节标题
- docs[multi]:修正金融企业会计制度 README 的监管规则归档状态
- docs[multi]:清理电信/农业/铁路全文尾部的网页残渣
- docs[multi]:按原书 PDF 补全工业企业会计制度编制说明断句
- docs[multi]:旅游饮食服务企业会计制度全文按表重建
  - 按 <br> 分行重抽，章节补齐；47 个科目单独成表
  - 会服 01 竖排表头按 8 列重拼，会服 03 表头行与表体 38 行合并，附表 1/2 按 4/7 列还原
  - 底稿 raw/shanghai_1993_68_service.html
  - 验证：47 个科目、7 张表、全角字母数字 0
- docs[multi]:农业企业会计制度全文按表重建
  - 按 <br> 分行重抽厦大原文，章节补齐；底稿 raw/xmu_agriculture_1992_344.html
  - 农会 01/02/03、附表 1/2/3/4（01 表）、附表 1/2/4/5/6/7/8（02 表）与报表种类表共 16 张转内嵌 HTML
  - 农会 02 附表 3 主要产品成本表因原文表头 26 列、数据行 23 列不一致，未重建，文内标注待补
  - 验证：16 张表、无画框残留、自查通过
- docs[multi]:运输（铁路）企业会计制度全文按行重建
  - 按 <br> 分行重抽厦大原文，章节补齐；底稿 raw/xmu_railway_1993_8.html
  - 66 个科目、会铁 01/02/03 与附表 1 共 6 张表转内嵌 HTML
  - 科目使用说明原文标「（略）」，注明不补
  - 验证：66 个科目、6 张表、自查通过
- docs[multi]:为施工企业会计核算办法补章节标题
- docs[multi]:归档邮电通信企业财务制度全文
- docs[multi]:归档商品流通企业财务制度全文
- docs[multi]:补齐商品流通企业财务制度全文内容
- docs[multi]:归档旅游饮食服务企业财务制度全文
- docs[multi]:归档对外经济合作企业财务制度全文
- docs[multi]:转录规格要求标明原文链接并纳入自查
- release version 0.2.22

## [0.2.21] - 2026-11-09
### Changed
- docs[multi]:归档交通运输企业会计制度全文与会交报表格式
  - 来源改为正保会计网校法规库：网页正文 + 5 个 .doc 附件（会计科目表、会计科目使用说明、会计报表种类和格式、会计报表编制说明、附录分录举例）
  - 补齐此前缺失的会交 01/02/03 三张主表与附表 1/2 表体；67 个科目、五张报表的编制说明、分录举例齐全
  - .doc 按 MS-DOC 结构读 FIB 的 CLX 分片表逐片解码（olefile，8 位片 cp936、16 位片 UTF-16LE），表格用全角制表符画框照录
  - 底稿存 raw/chinaacc_transport_1993_01.html 与 att1–att5.doc
  - 删除同制度的另一份 WPS 转录 transport_1993_01_fulltext.md（表体缺失、缩进失效），其 raw 底稿保留
  - 同步更新 README 索引、13 个行业制度状态与已知缺口，修正 coa_plan 的引用
  - 验证：逐行比对 5 个附件的抽取结果，内容零缺失
- docs[multi]:法规原文转录改半角与内嵌 HTML 表格
  - 交通运输企业会计制度全文重排：正文与表格中的全角字母、数字一律转半角，中文标点与全角空格保留
  - 7 张表格由全角制表符画框改为内嵌 HTML（科目表、报表种类表、会交 01/02/03、附表 1/2），
    按原文行列建 thead/tbody
  - 跨页续表接成一张表并删去重复表头：科目表四页合并为 73 行；会交 01、会交 03 各两页合并
  - 报表种类表的附表行合入上一行首格，格内换行用 <br>；主营业务收支明细表的竖排三行表头按列拼合
  - docs/finance/cas/README.md 归档约定补两条：全角字母数字转半角、表格用内嵌 HTML
  - 验证：逐单元格比对 5 个附件内容零缺失；全角字母数字残留 0；7 张表行列数一致、标签配对 202/202
- docs[multi]:统一 docs/finance 原文转录口径与编码
  - docs/finance/README.md 增「原文转录规范」：UTF-8 无 BOM / LF、全角字母数字转半角、
    表格转内嵌 HTML（跨页续表合并、去重复表头、格内 <br>、合并单元格 rowspan/colspan）
  - cas/README 的归档约定改为引用该规范，并新增「表格待重建」清单
  - 251 份 md 复核：全部 UTF-8 无 BOM、LF，无 UTF-16/GBK
  - 金融企业会计制度（7 张表）、民航制度摘要（8 张表）、施工企业会计制度（1 张表）的
    框线表转 HTML，逐单元格与原文比对一致
  - 其余含全角字母数字的文件仅转正文；框线表因原抽取已拆行，保留原样待重建
  - 验证：已处理正文的全角字母数字残留为 0
- docs[multi]:施工企业会计制度全文按原文分章重排
  - 从 raw/jscj_construction_1992_70.html 重抽：补回「一、总说明」「二、会计科目」与
    （一）会计科目表、（二）会计科目使用说明两级标题，总说明逐条成段
  - 原文按版面硬折行的地方合回整段；「第X号科目」单独成段并加粗
  - 65 个科目的科目表由制表符画框转内嵌 HTML，两页接成一张、删去重复表头
  - 修正完整度说明：本页含科目使用说明，止于第 159 号科目断页，并非「只到科目表」
  - docs/finance/README 的转录规范补「结构」「段落」两条
  - 验证：正文与旧文本逐字比对一致，差异仅为补回的章节标题
- docs[multi]:民航企业会计制度全文按原文分章重排
  - 从 raw/shanghai_1993_12_aviation.html 重抽：补回「一、总说明」「二、会计科目」「三、会计报表」
    与（一）（二）层级，去掉网页导航、语音阅读器、页脚脚本等残留
  - 段落按原文缩进重排，逐条列示的条款各自成段
  - 科目表与会航 01/02/03、附表 1/2 由制表符画框转内嵌 HTML；跨页续表接成一张、删重复表头
  - 正文与旧文本逐字比对：差异仅为删去的导航与重复标题、补回的章节标题
  - 验证：全角字母数字 0，7 张表行列一致
- docs[multi]:工业企业会计制度全文按原文分章重排
  - 从 raw/xmu_industry_1992_67.html 重抽：补回总说明、会计科目、会计报表与（一）（二）层级，
    去掉网页导航与页脚
  - 段落按原文缩进重排，逐条列示的条款各自成段；60 个「第X号科目」单独成段
  - 科目表与会工 01/02、附表共 7 张表由制表符画框转内嵌 HTML；两页接成一张、删续表表头
  - 原文页在编制说明末尾截断（「…偿还数后的余?」），附录分录举例缺失，已在文件头注明
  - 验证：正文与旧文本逐字比对，差异仅为删去的导航/续表表头与补回的章节标题
- docs[multi]:房地产开发企业会计制度全文按原文分章重排
  - 从 raw/shanghai_1993_2_realestate.html 重抽：补「一、总说明」「二、会计科目」「三、会计报表」
    与（一）（二）层级，段落按原文缩进重排
  - 61 个科目、会开 01/02 与附表共 6 张表转内嵌 HTML；科目表补回 7 列的表头
  - 去掉网页页脚、分页脚本与界面文字
  - 验证：61 个科目、6 张表、全角字母数字 0
- docs[multi]:归档旅游饮食服务制度网页底稿
  - 存档上海市财政局原文页 raw/shanghai_1993_68_service.html（UTF-8，已去 BOM）
  - 正文与科目表已可抽取；会服 01/02/03 表头在原文竖排跨行，待按 rowspan/colspan 手工建表后再改 md
- release version 0.2.21

## [0.2.20] - 2026-11-09
### Changed
- fix[rust]:移除 panshi/mpr 的独立 crate 登记
  - 删除 `panshi/mpr/Cargo.toml` 与 `panshi/mpr/mod.rs`: 该目录是存量代码寄放处
    (Python + 冻结的 Go), 不是独立 crate; 原两文件只是一个只有注释的空壳实验 crate (#57)
  - 根 `Cargo.toml`: `members` 去掉 `panshi/mpr`, 注释同步; `Cargo.lock` 本地重生成后
    不再有 `mpr` 条目(该文件按库惯例不入库)
  - 文档: `CONTRIBUTING.md` §3.1 / §9、`README.md` 目录树与说明、`panshi/mpr/README.md`
    的「其它语言」段不再把 mpr 描述成 Rust crate
  - Python 侧 `panshi.mpr.base` 随 wheel / sdist 分发不变
  - 验证方式: `cargo metadata` 成员仅 `panshi` / `labs` / `panshi-macros`,
    `cargo check --workspace --offline` 通过; `issue_test` 31 项、`sync_test` 23 项、
    `dotenv_test` 11 项通过; ruff 与 pyright 全过
- refactor[rust]:把 mpr 收敛为 panshi 的模块
  - 恢复 `panshi/mpr/mod.rs` 作为 `panshi::mpr` 的模块根, `panshi/mod.rs` 加
    `pub mod mpr;`: mpr 位于 panshi 树下, 收敛为该 crate 的模块, 不是独立 crate (#58)
  - `panshi/mpr/Cargo.toml` 保持删除, 根 `Cargo.toml` 的 `members` 不列 mpr;
    mpr 的 Rust 侧由 `panshi` crate 编译, 不再单列清单
  - 文档: 根 `Cargo.toml` 注释、`CONTRIBUTING.md` §3.1 / §9、`README.md` 目录树与说明、
    `panshi/mpr/README.md` 统一改为「panshi 的模块」表述
  - 验证方式: `cargo check --workspace --offline` 与 `cargo check -p panshi --offline`
    编译通过(模块被解析); `cargo metadata` 成员仍为 panshi / labs / panshi-macros;
    `issue_test` 31 项、`dotenv_test` 11 项通过; ruff 与 pyright 全过
- release version 0.2.20

## [0.2.19] - 2026-11-09
### Changed
- feat[python]:--repo 缺省时从当前仓库 origin 推导
  - `_base.py`: 抽出 `origin_url()`, 新增 `origin_repo()` 解析 https / `ssh://` /
    `git@host:` 三种远端地址里的 `owner/name`, 剥掉端口与 `.git` 后缀 (#53)
  - 三个 provider: 仓库标识兜底改为 `<HOST>_REPO` → 当前仓库 origin → 内置默认值;
    github 不再在能读到 origin 时报「仓库未指定」, `.env` 里可以不写 `<HOST>_REPO`
  - 用例: 覆盖三种远端写法、路径不合法与非 git 返回空串、github 免配置可用;
    原有「仓库未指定」用例按无 origin 打桩
  - 文档: issue/README.md 支持矩阵、鉴权与优先级、`.env` 示例与 `--repo` 帮助文本同步
  - 验证方式: issue_test 31 项、sync_test 23 项通过; ruff check 与 pyright 全过;
    create --dry-run 冒烟不指定 --repo 仍正确带上仓库标识
- feat[python]:新增 git pr 功能并抽出 _libs 共用层
  - 新增 `panshi/tool/git/_libs/` 收拢 HTTP 与鉴权、配置读取、git 仓库与远端推导;
    依赖方向单向为 `<功能包>/* → _libs/*`, `_libs` 不反向引用 issue / pr, 避免
    功能包互相引用私有模块造成循环 (#54)
  - `issue/_base.py` 改为门面: 保留三个工单数据模型, 通用能力从 `_libs` 再导出,
    issue 下 9 个现有 import 不动; `issue_test.py` 的 4 处 patch 目标迁到新位置
  - 新增 `panshi/tool/git/pr/` 与 `labs-git-pr`: 本期只做 `create`, Codeberg 走
    `POST /repos/{owner}/{repo}/pulls`; `--head` 缺省取当前分支, `--base` 缺省读本地
    `refs/remotes/origin/HEAD`, 都在本地推导不联网; `--dry-run` 只打印报文不发请求
  - github / gitee 保留在 `--host` 选项中, 分发前显式抛 `NotImplementedError`,
    README 与 TODO 记「部分落地(缺 github/gitee 适配器)」; 不自动 git push、
    不做 list/show、不重试不批量、令牌不进日志
  - 文档同批: `_libs/README.md`、`pr/README.md`、`git/README.md`、`tool/README.md`
    与 `pyproject.toml` 的入口注册
  - 验证方式: `python -m panshi.tool.git.pr.pr_test` 14 项、`issue_test` 31 项、
    `sync_test` 23 项通过; `ruff check .` 与 `pyright` 全过; `python -m
    panshi.tool.git.pr --help`、`create --dry-run` 冒烟(本仓推出 head=0.2.x、
    base=master、repo=quant1x/foundations), 未实现 host 退 1
- docs[multi]:修正 issue/README.md 相关文档的相对链接层级
  - `panshi/tool/git/issue/` 距仓库根四层, `CONTRIBUTING.md` / `AGENTS.md` 的
    相对链接补上一级 `../`, 使链接能解析到仓库根
  - 验证: 从 README 所在目录解析链接指向仓库根且文件存在
- feat[python]:为 git pr 适配 GitHub 建 PR
  - 新增 `pr/github.py`: `POST https://api.github.com/repos/{owner}/{repo}/pulls`,
    `auth="bearer"`(由 `_libs.http.request` 统一给 GitHub 请求头), 令牌键 `GITHUB_TOKEN`;
    支持 `draft` 字段, `head` 跨 fork 的 `owner:branch` 写法原样透传 (#55)
  - 新增 `pr/_common.py` 收拢两个 provider 的参数校验与响应回显; Codeberg 传 `--draft`
    时显式报错, 不静默忽略; `--main__.py` 的 `IMPLEMENTED` 加入 github 并新增 `--draft`,
    gitee 继续在分发前抛 `NotImplementedError`
  - 用例: `pr_test.py` 扩到 24 项, 新增 GitHub 契约(bearer 鉴权、draft 报文与回显、
    fork head、令牌来自配置、参数校验、422 错误映射)与 CLI 双 host 干跑 / draft 差异
  - 文档: `pr/README.md` 支持矩阵与 TODO(只缺 gitee)、`git/README.md`、`tool/README.md`
    与 `pyproject.toml` 注释同步
  - 验证方式: `python -m panshi.tool.git.pr.pr_test` 24 项、`issue_test` 31 项、
    `sync_test` 23 项通过; `ruff check .` 与 `pyright` 全过; `--host github create
    --dry-run --draft` 冒烟, Codeberg 传 `--draft` 退 1
- feat[python]:为 git pr 适配 Gitee 建 PR, 三家齐备
  - 新增 `pr/gitee.py`: `POST https://gitee.com/api/v5/repos/{owner}/{repo}/pulls`,
    `auth="query"`(`access_token` 与其它字段一起走表单, 由 `_libs.http.request` 注入),
    令牌键 `GITEE_TOKEN`; `head` 跨仓库的 `namespace:branch` 写法原样透传;
    Gitee 无草稿字段, 传 `--draft` 时显式报错 (#56)
  - `_common.py` 的回显兼容 `head` / `base` 为分支名字符串或 `{ref: ...}` 对象,
    链接回退到 `url` 字段; 三个 provider 共用同一份校验与回显
  - `__main__.py` 的 `IMPLEMENTED` 加入 gitee, 三家齐备; 列表外的 host 仍显式抛
    `NotImplementedError`, 不静默降级
  - 用例: `pr_test.py` 扩到 32 项, 新增 Gitee 契约(表单字段含 `access_token` 且无 `draft`、
    请求头无 `Authorization`、响应回显、令牌来自配置、参数校验、403 错误映射)与 CLI
    gitee 干跑 / `--draft` 报错, 并断言三家全覆盖
  - 文档: `pr/README.md` 三家支持矩阵、目录与鉴权、`git/README.md`、`tool/README.md`
    与 `pyproject.toml` 注释同步; 三家已落地, 不再留 TODO 段
  - 验证方式: `python -m panshi.tool.git.pr.pr_test` 32 项、`issue_test` 31 项、
    `sync_test` 23 项通过; `ruff check .` 与 `pyright` 全过; `--host gitee create
    --dry-run` 冒烟, Gitee 传 `--draft` 退 1
- release version 0.2.19

## [0.2.18] - 2026-11-08
### Changed
- fix[python]:.env 优先于系统环境变量并统一读取口
  - 读取顺序改为 `.env` 优先、系统环境变量只作临时覆盖: 此前环境变量在前, 机器上
    残留同名令牌时, 改了 `.env` 完全不生效 (#52)
  - panshi/mpr/base/dotenv.py: 去掉 python-dotenv 依赖, 解析改用标准库, 容忍 BOM、
    `export ` 前缀与行内注释; 查找按路径最短优先, 都没有再退 `~/.env`; 就近那份
    缺该键即交系统环境变量; 值取字面量, `${NAME}` / `$NAME` 不展开
  - panshi/tool/git/issue: 删掉自备的 .env 解析, setting() 统一走 panshi.mpr.base.dotenv;
    缺令牌的报错文案与 README 不再把「设环境变量」写成首选
  - 用例: 新增 panshi/mpr/base/dotenv_test.py 11 项, 覆盖优先级、就近取值、主目录兜底、
    字面量不展开与解析容错; issue_test 改为按新读取口打桩
  - 验证方式: python -m panshi.mpr.base.dotenv_test 11 项、python -m
    panshi.tool.git.issue.issue_test 29 项通过; ruff check 通过; 实跑 list 仍读到
    .env 中的令牌
- release version 0.2.18

## [0.2.17] - 2026-11-08
### Changed
- refactor[python]:工单工具去掉 LABS_GIT_* 前缀配置
  - gitee / github 的仓库键收为单一 REPO_ENV (GITEE_REPO / GITHUB_REPO),
    codeberg 同样显式定义 REPO_ENV, 不再读 LABS_GIT_REPO (#51)
  - codeberg: 去掉 _host() / HOSTS / DEFAULT_HOST 与 LABS_GIT_HOST 环境变量,
    API 根改为常量 API_BASE —— 该模块本就只服务 codeberg
  - __main__.py: --host 只按参数或 origin 远端推导, 不再写 os.environ 旁路
  - 用例: 补 REPO_ENV 断言, 并覆盖 LABS_GIT_REPO 不被读取
  - 文档: issue/README.md 去掉 LABS_GIT_* 提法
  - 验证方式: issue_test 29 项、sync_test 23 项通过; ruff check 与 pyright 全过;
    list --limit 1 实测仍能读到 .env 中的令牌
- release version 0.2.17

## [0.2.16] - 2026-11-08
### Changed
- feat[python]:工单令牌按仓库域名推导并默认读项目 .env
  - _base.py: 新增 host_of() (https / ssh:// / scp 风格仓库地址都取域名首段)、
    token_env() (首段大写 + _TOKEN)、origin_host(); project_root() 改为按当前
    工作目录定位, 装到 site-packages 后也能读到所操作项目的 .env (#51)
  - 规范键名: codeberg.org → CODEBERG_TOKEN, github.com → GITHUB_TOKEN,
    gitee.com → GITEE_TOKEN; x.y / x.y.z 只取 x
  - 三个 provider 各自从站点域名推出键名, 不再各写一份硬编码清单;
    GH_TOKEN / LABS_GIT_TOKEN 保留为低优先级别名
  - __main__.py: 未给 --host 时取 origin 远端域名首段; 不在支持列表内退回 codeberg
  - 用例: issue_test.py 新增 TokenConfigTest, 覆盖域名解析、键名、.env 读取、
    项目根定位与 CLI 默认 host
  - 文档: issue/README.md 的支持矩阵与鉴权段同步
  - 验证方式: ruff check . 与 pyright 全过; issue_test 27 项、sync_test 23 项通过;
    本仓实测三个规范键名均可从 .env 读到, create --dry-run 默认 host 为 codeberg
- refactor[python]:工单令牌只认域名推导出的键名
  - gitee / github 去掉 GH_TOKEN 与 LABS_GIT_TOKEN 别名, TOKEN_ENVS 收为单一
    TOKEN_ENV, 与 codeberg 一致 (#51)
  - 只设别名时按「缺少访问令牌」报错, 用例已覆盖
  - 文档: 支持矩阵与鉴权段同步, 不再提别名
  - 验证方式: issue_test 28 项、sync_test 23 项通过; ruff check 与 pyright 全过
- release version 0.2.16

## [0.2.15] - 2026-11-08
### Changed
- fix[python]:清理 panshi/tool 剩余的类型检查错误
  - git/issue/sync.py: provider_of 的返回类型由 object 改为 ModuleType —— provider
    本身就是模块, 以 object 返回会把 provider.* 的调用全判成未知名属性 (#48)
  - git/issue/sync.py: _source_issue_id 显式处理 issue_id 为 None, int() 不再收到
    int | str | None (缺 ID 与非法 ID 同样按无法去重报错)
  - license_header/project_meta.py: _holder_from 的 entries 接受 None —— 函数体本就
    按 entries or [] 处理, 与 TOML dict.get 的缺省值对齐
  - 验证方式: python -m pyright panshi/tool/ 0 errors; sync_test 23 项、issue_test 21 项、
    license_audit_test 8 项、license_header_test 3 项、vendored_test 5 项全部通过;
    ruff check panshi/tool 通过
- fix[python]:清理 panshi 下 mpr 的类型检查错误
  - mpr/types.py: `from . import strings` 指向不存在的模块, 整个 types.py 实测
    ImportError; 就地补 to_snake_case, get_field_names 恢复可用 (#49)
  - mpr/base/filesystem.py: homedir() 补上 docstring 已承诺的临时目录兜底, 不再
    在无 home 环境变量时返回 None
  - mpr/base/version.py: 轻量标签没有 tag 对象, 取打标人前判空
  - mpr/base/cache.py: date 标注 str | None; to_dict() 的键按列名 cast 为 str
  - mpr/base/config.py: DictToClass.to_object 动态建类, 标注 dict[str, Any] -> Any
  - mpr/base/exchange.py: 三处 base_date 标注 str | None; 删掉 searchsorted 返回
    数组的死分支 (标量入参恒返回标量下标), numpy 依赖随之去掉
  - 绘图三处: plt.Line2D 改从 matplotlib.lines 导入, plt.legend 改走 plt.gca(),
    Axes.patch 不在 stub 内改用 set_facecolor('none'), fill_between 传 ndarray
  - mpr/base/__init__.py: __all__ 由 _api.EXPORTS 动态生成, 关掉该规则的提示
  - mpr/core/test-snapshot-premarket.py: akshare 属可选依赖 [full], 按行忽略
    未解析导入
  - 验证方式: python -m pyright panshi/ 0 errors 0 warnings; ruff check panshi/ 通过;
    改动文件 compileall 通过; types / base / 绘图模块 import 与 to_object 冒烟通过
- fix[python]:labs 与 scripts 的 pyright 类型与校验修正
  - 全仓 pyright 由 91 处错误降到 0; 其中几处是代码缺校验, 不只是标注 (#50)
  - sta/fx.py: 无可用汇率源时 failure 为 None, 改为抛 ContractError
  - sta/cashflow.py / management.py / statements.py: period 与 year 至少给一个,
    补显式校验后再 date(year, 1, 1)
  - sta/consolidation.py: 母公司账套缺失时显式报错; 减值区间二次筛选补判空
  - sta/multi.py: 期初明细缺 as_of 时报错; 折算取余额收进 balances_of
  - sta/period.py: 留存利润科目改在 special 分支内取, 不再先算成 None
  - sta/validate.py: A13/A74 缺申报记录给出错误项; A79 用 isinstance 判定入账失败
  - sta/opening.py: 没有期初文件时显式返回, 不把 None 当日期
  - scripts: imread 判空、warpAffine 的 dsize 转 int、cvtColor 用 np.array 构造、
    fit_circle 的半径参数标为 float; 删掉未用的 cv2 导入
  - sta/api.py: Service.route 的响应体是 JSON 或 HTML, 标注 Any; handler 判空
  - sta/asof.py / ledger.py / reports.py / statements.py / demo.py: Optional 与
    返回类型对齐 (profile_eras 标为 tuple, _merge_reports 返回二元组)
  - pyproject.toml: [tool.pyright] extraPaths = ["labs"], 与 scripts 运行时把 labs
    挂到 sys.path 的口径一致
  - 验证方式: python -m pyright 0 errors 0 warnings; python -m ruff check . 通过;
    python -m labs.sta.validate 全部 OK (0 FAIL); panshi.tool 五组用例全过
- release version 0.2.15

## [0.2.14] - 2026-11-08
### Changed
- fix[python]:修正 license_audit 的两处类型检查错误
  - java.py: `_artifact_spdx` 的 names 显式标注 List[str] —— 空列表此前被推成
    list[Unknown], names[0] 随之为 Unknown, dict.get 落到返回 Optional 的重载,
    与 str 返回类型冲突 (#47)
  - license_audit_test.py: todo.dump() 的返回值可能为 None, 加 assert 收窄后再
    read_text (unittest 的 assertIsNotNone 不做类型收窄)
  - 验证方式: python -m pyright panshi/tool/license_audit/ 0 errors;
    python -m panshi.tool.license_audit.license_audit_test 8 项通过; ruff check 通过
- release version 0.2.14

## [0.2.13] - 2026-11-08
### Changed
- chore[python]: 修复源代码版权信息
- release version 0.2.13

## [0.2.12] - 2026-11-08
### Changed
- fix[python]:版权头与许可证审计跳过 vendor 引入的第三方源码
  - 新增 panshi/tool/vendored.py: 目录名为 third_party / 3rdparty / vendor /
    vendored / external / extern (连字符、下划线、大小写变体都算), 或目录内含 .git
    (submodule、整仓 clone), 即判定为 vendor 引入的第三方源码 (#46)
  - license_header: 目录剪枝纳入该判定, 写头与 --check 不再改写上游版权头;
    显式点名的文件仍照常处理, 排除只作用于目录遍历
  - license_audit: python / java 的源码 import 扫描改为剪枝遍历, 上游代码的 import
    不再被计为本仓未声明依赖
  - 用例: panshi/tool/vendored_test.py 覆盖目录判定与两处遍历剪枝
  - 文档: license_header / license_audit / panshi/tool 三处 README 同步
  - 验证方式: python -m panshi.tool.vendored_test 与
    python -m panshi.tool.license_audit.license_audit_test 通过; ruff check panshi/tool 通过;
    含 third_party/ 的工程里 labs-license-header --dry-run 只列出本仓源码
- fix[python]:版权头不写 docs 与 temp 目录
  - core: 新增 NON_SOURCE_DIRS (docs / temp) 并纳入 is_excluded_dir —— 不论在哪一级
    目录都不写头、不参与 --check (#46)
  - 强制: 显式点名的文件或目录照常处理, 排除只作用于自动遍历
  - 用例: panshi/tool/license_header/license_header_test.py 覆盖多级 docs / temp、
    同名文件不被误判与点名强制
  - 文档: license_header README 的遍历范围同步
  - 验证方式: python -m panshi.tool.license_header.license_header_test 通过;
    本仓 --check 由 129 项降到 11 项 (余下为本仓真缺头的源码); ruff check panshi/tool 通过
- release version 0.2.12

## [0.2.11] - 2026-11-07
### Changed
- fix[go]:调整go版本到1.27.3
- release version 0.2.11

## [0.2.10] - 2026-11-05
### Changed
- docs[multi]:新增等保三级与 NIST/ISO 三框架映射文档
  - 新增 docs/security/ 索引与映射正文，覆盖等保三级 71 控制点 / 211 要求项的逐项对照
  - 校正取版与编号口径：ISO 只用 2022 版 A.5–A.8，NIST 基线取 800-53B，隐私归 PT 族
  - 补主控制矩阵列定义、覆盖强度判据、证据复用前提与覆盖度算法
  - 验证：Markdown 编码与行尾检查通过（无 CRLF、无行尾空白、末尾单换行）
  - 工单：#45
- release version 0.2.10

## [0.2.9] - 2026-11-04
### Changed
- docs[multi]:把 --host 说明归到 git-issue 入口
  - 段落标题只保留命名约定; 托管方选项是 git-issue 自己的参数, 移回它那一行(#44)
- release version 0.2.9

## [0.2.8] - 2026-11-04
### Changed
- feat[python]:在 panshi/tool 下补充四个工程工具
  - 新增 license_header、license_audit、vscode_sync 三个子包与 run_module.py,
    分别做版权头写入、依赖许可证审计、VS Code 配置分层同步、模块路径运行(#43)
  - 三个 console script 按本仓前缀注册: labs-license-header / labs-run-module / labs-vscode-sync
  - 项目布局推演所需的 environment / filesystem / dotenv 落在 panshi/mpr/base;
    base/__init__.py 改为按需加载, 取子模块时不连带 loguru / numpy
  - panshi/tool 随 wheel 分发, 故 panshi.mpr.base 一并进包: 打包排除收窄为
    panshi.mpr.core 与 panshi.mpr.scoring, MANIFEST.in 同步
  - 新增 panshi/tool/README.md 作为本层索引; panshi/README.md 与 panshi/mpr/README.md 同步
  - 许可证统一 MIT
  - 验证方式: python -m compileall 与 ruff check 通过; python -m panshi.tool 与各工具 --help 正常;
    run_module --version 输出本仓版本; vscode_sync 两个离线测试(12+22)通过;
    wheel 与 sdist 均含 panshi/mpr/base、不含 core 与 scoring
- docs[multi]:工具文档与注释改为只描述现状
  - panshi/tool/README.md 去掉来源叙述, 改为按"有什么、做什么"组织; 边界段只留依赖与许可证
  - panshi/mpr/README.md 去掉"迁入""移植来"的说法, 直述导入前缀与分发边界
  - run_module.py、license_audit/__init__.py、vscode_sync/layers_test.py 删除历史沿革说明
  - publish/README.md 去掉"替代早先脚本"的对比, 只留能力描述
  - pyproject.toml 的 scripts 注释改为工具清单(#43)
- refactor[python]:按 §5.5 收口包入口并补齐目录 README
  - panshi/tool/__init__.py 只保留曝光, iter_tool_names 移到 _index.py
  - panshi/mpr/base 的按需加载表与取用逻辑移到 _api.py, __init__.py 只做委托
  - 新增 panshi/mpr/base、license_audit/handlers、license_header/handlers 三份 README,
    补齐目录职责、文件清单与上下层关系(#43)
  - CONTRIBUTING §5.5 的 mpr 导入说明只保留现行口径
  - 验证: compileall 与 ruff 通过; python -m panshi.tool 正常; base 子模块导入不连带
    loguru / numpy; vscode_sync 两个离线测试通过
- docs[multi]:补齐目录 README 与 license_audit 用例
  - 新增 mpr/core、mpr/core/data、mpr/core/output、tool/git 四份 README:
    职责与边界、文件清单、上下层引用(#44)
  - 重写 mpr/scoring/README.md: Go 包角色、文件职责与验证命令
  - 新增 license_audit_test.py: 组件去重、待办落盘、markdown 表格解析, 离线可跑
  - 把工具里残留的旧目录写法统一到 panshi/tool 路径
  - 验证: panshi 下每个目录都有 README; compileall 与 ruff 通过; 新用例 8 条通过
- chore[python]:core 的样本数据改放 temp
  - 移除 panshi/mpr/core/data 目录(样本 CSV 与其 README), 文件移到 temp/panshi/mpr/core/data/
  - 样本属临时产物, 按 §3.5 不入库; 代码中没有对该路径的引用
  - panshi/mpr/core/README.md 的子目录清单同步(#44)
  - 验证: 全仓无 core/data 引用; compileall 与 ruff 通过
- chore[python]:core 的回测产物改放 temp
  - 移除 panshi/mpr/core/output 目录(三个产物与目录 README), 文件移到 temp/panshi/mpr/core/output/
  - 产物是 power.py 运行时生成的临时数据, 按 §3.5 不入库; 代码只写不读该路径
  - panshi/mpr/README.md 与 core/README.md 的说明同步(#44)
  - 验证: 全仓无 core/output 引用; compileall 与 ruff 通过
- docs[multi]:命令行入口逐条注明用途
  - pyproject.toml 的 [project.scripts] 每个入口单列一行注释, 说清该命令做什么
  - 同步修正 --host 的说明: 已支持 codeberg / gitee / github(#44)
- release version 0.2.8

## [0.2.7] - 2026-11-04
### Changed
- chore[python]:清理 panshi/mpr 的 IDE 文件头注释
  - 7 个文件的 @Project / @Package / @File / @Author / @Date 头注释删除,
    @Desc 提成单行 module docstring, 如 """通达信函数"""(#42)
  - __init__.py 的 @Desc 是模板占位 $END$, 整段删除, 不留空 docstring
  - SPDX 三行头与任何业务代码均未改动
  - 验证: python -m compileall panshi/mpr 与 ruff check panshi/mpr 通过;
    全目录 .py 已无 @Project / @Package / @File / @Author / @Date / @Desc 残留
- release version 0.2.7

## [0.2.6] - 2026-11-04
### Changed
- refactor[multi]:将 mpr 目录迁入 panshi/mpr
  - 变更概述: 顶层 mpr/ 整体迁到 panshi/mpr/, 10 个文件的 11 行绝对导入改为 panshi.mpr.*;
    Go 三个源文件与 go.mod 不动, Rust 实验 crate 保留为工作区成员 panshi/mpr(#41)
  - 涉及语言与文件范围: python(panshi/mpr/base 与 core 的导入前缀)、rust(根 Cargo.toml 成员与
    panshi/mpr/Cargo.toml 随迁)、go(仅目录位置, 按 AGENTS 不参与语言标注)、
    构建配置(pyproject/MANIFEST/.gitattributes/.editorconfig) 与文档(根 README、CONTRIBUTING、
    AGENTS、panshi 及 labs 各层 README、新增 panshi/mpr/README.md) 同批
  - 语义一致性: 纯位置搬迁, 只改导入前缀与引用路径, 未碰任何业务实现; 保持存量代码不随
    wheel/sdist 分发的既有边界 —— pyproject 显式排除 panshi.mpr*、MANIFEST 在 graft 之后 prune
  - 验证方式: python -m compileall panshi/mpr 与三个模块导入通过; ruff check panshi/mpr 通过;
    go build 与 go test ./panshi/mpr/scoring 通过; cargo test --workspace 通过且
    cargo package --list -p panshi 无 mpr; 构建 wheel 与 sdist 并核对两者均不含 panshi/mpr;
    全仓无旧顶层 mpr/ 路径残留
- release version 0.2.6

## [0.2.5] - 2026-11-02
### Changed
- feat[python]:工单同步支持 Gitee 来源与 Codeberg 目标
  - sync 由"Codeberg -> GitHub"通用化为"来源 -> 目标": 来源取 --host(codeberg|gitee),
    目标取 --target-host(codeberg|github), 另加 --skip-assignees 与 --limit 试跑(#40)
  - 幂等标记按来源打前缀, 旧的 codeberg-issue:/codeberg-comment: 继续被识别;
    单号支持 Gitee 的字符串形式(IKRKC9), 排序仍走内部 ID
  - 标签走"来源表 -> 本体 -> 目标表", 状态按各自原生枚举换算; Gitee 靠工作项状态关单、
    常常没挂结案标签, 这时补上推导出的 status/*, 让目标端"关单必须说明原因"的校验通过
  - gitee.py: list_issues / list_milestones 支持分页, 新增 list_comments, _issue_of 补 issue_id
  - codeberg.py: create_issue 增加 require_type, 与 github 对齐, 否则同步历史单会 TypeError
  - README 的同步章节改写为跨平台对齐, 讲清标记、指派、附件与目标端独有单的口径
  - 验证: python -m panshi.tool.git.issue.sync_test 与 issue_test 全绿, ruff check 通过;
    另用真实 Gitee 数据做只读冒烟, 关闭单补出 status/done、平台私有标签(2027-07)原样透传
- release version 0.2.5

## [0.2.4] - 2026-11-02
### Changed
- fix[python]:避免把 pull_request 为空的 Codeberg Issue 误过滤
  - 仅排除包含实际 Pull Request 数据的记录，普通 Issue 保留
  - 验证同步使用 state=all，open 与 closed Issue 均可进入同步
  - 关联任务：Codeberg Issue #39
  - 验证：provider 测试 16 项、同步测试 11 项通过
- release version 0.2.4

## [0.2.3] - 2026-11-02
### Changed
- feat[python]:按 Codeberg Issue 内部 ID 升序同步并输出进度
  - 记录 Codeberg Issue 内部 ID，按 ID 升序创建和处理 GitHub 镜像
  - 输出同步阶段、每张工单的操作与评论数及最终汇总
  - 关联任务：Codeberg Issue #38
  - 验证：同步测试 11 项、provider 测试 16 项及语法检查通过
- release version 0.2.3

## [0.2.2] - 2026-11-02
### Changed
- feat[python]:增加 Codeberg 工单至 GitHub 的幂等同步
  - 新增 GitHub REST API provider 与同步命令，覆盖工单字段、标签、里程碑和评论
  - 通过源工单及评论标记实现可重复同步，并保留、报告 GitHub 独有工单
  - 关联任务：Codeberg Issue #37
  - 按要求未运行同步与测试，由用户自行执行
- release version 0.2.2

## [0.2.1] - 2026-11-02
### Changed
- fix[python]:edit 单给 --label status/done 即可关单
  - codeberg.update_issue 不再拿当前状态顶替缺省的 state: 传了状态标签就交给 labels.check 推导,
    推导出的原生状态回填进报文, 否则标签挂上了、单子没关(#35)
  - 与 gitee.update_issue 的 `state or ""` 口径对齐, 帮助文本回到真话
  - edit 的 --label 标注"可重复传", --state 改为"可省, 缺省由状态标签推出"
  - 状态矛盾报错补上"关单去掉 --state 或改为 closed"; README §四 同步
  - 验证: 单给 --label status/done 关掉 #35 并带 status/已完成; status/done 配 state=open 仍报错;
    摘掉结案标签却不重开仍被拦; ruff check 通过
- release version 0.2.1

## [0.2.0] - 2026-11-01
### Changed
- fix[python]:钉住 holidays 取名字的语言以恢复节假日映射
  - 新增 `_HOLIDAY_LANGUAGES`, CN/HK/MO/TW 用中文、JP 日文、DJ 法文、SG 本地英文
  - `_closed_masks_of()` 把语言传给 `country_holidays()`, 不再吃库默认的 en_US
  - 文档同批: `holiday/README.md` 判定链路与建区流程、`sources.md` 缺陷表
  - 验证: DJ 2025 ~ 2027 闭市 9/7/8、UEMOA 三年逐格相等、2026 全年名字 0 未命中
  - close #21
- feat[python]:补充周五六双休的地区清单
  - 新增 `_FRIDAY_SATURDAY_REGIONS`, 18 个中东 / 北非 / 南亚 / 东非地区
  - `_REST_DAYS` 由该集合展开出 `(_FRIDAY, _SATURDAY)`, `rest_days_of()` 不变
  - 伊朗(仅周五)、文莱(周五 + 周日)是另两种形态, 不并入
  - 模块文档串第 4 条同步
  - 验证: DJ 2025 ~ 2027 闭市 9/7/8 不变, UEMOA 24 格全中, ruff / text_check 通过
  - close #22
- feat[python]:新增 Weekend 类按地区枚举每周休息日
  - `Weekend(iso)` 校验 alpha-2 大写码, 规则仍只取 `trading_calendar._REST_DAYS`
  - `days` 给星期号, `dates(start, end)` 闭区间枚举落在休息日的日子
  - `data/README.md` 文件表同批补一行
  - 验证: DJ / CN / HK / SA 2026 全年各 104 天, 非法码与空区间行为符合预期
  - close #23
- refactor[python]:按契约/数据/功能拆分 calendar 相关模块
  - `trading_calendar.py` 从 1068 行降到 498 行, 只留判定与推导函数 + `TradingCalendar`
  - 新增 `holiday_rules.py`: 全部规则表与补假口径, 零逻辑
  - `HolidayMask` 移入 `calendar.py`, 与 `CalendarType` 并列
  - `_REST_DAYS` / `rest_days_of()` 移入 `weekend.py`, 与 `Weekend` 类同处
  - 依赖单向: calendar ← weekend ← holiday_rules ← trading_calendar
  - 文档同批: `data/README.md` 文件表、`holiday/README.md` / `sources.md` / `gha.md`
    的模块路径引用
  - 验证: 19 地区 × 2022 ~ 2032 共 209 组 `closed_dates_of` 与拆分前逐组相等;
    DJ 2025 ~ 2027、UEMOA 三年、2026 名字覆盖、`Weekend` 探针全部重跑通过
  - close #24
- fix[python]:补上文莱与伊朗两种周末形态
  - 文莱 `BN` 登记为周五 + 周日(周六上班), 伊朗 `IR` 登记为仅周五
  - `_REST_DAYS` 注释改为"休息日是任意组合, 不限于双休", 不再把少数形态排除在外
  - `trading_calendar` 文档串第 4 条同批更新
  - 验证: BN 2026 全年 104 天(前两周 01-02/01-04/01-09/01-11), IR 全年 52 天,
    DJ / UEMOA / 2026 名字覆盖回归全部通过
  - close #25
- feat[python]:支持登记为不设每周休息日的地区
  - `rest_days_of()` 返回空元组即表示"一周都不休", 不按周末剔除任何一天
  - 澳门 `MO` 登记为空集: 作息无可靠依据, 不猜, 交给事实数据
  - `Weekend.days` / `dates()` 与 `trading_calendar` 文档串同步空集语义
  - 未登记地区仍缺省周六日, 改缺省会波及 CN 以外全部地区
  - 验证: `Weekend("MO").dates()` 全年为空, `rest_days_of("MO") == ()`;
    DJ / UEMOA / 2026 名字覆盖回归全部通过
  - close #26
- refactor[python]:收回 weekend 对 calendar 体系的依赖
  - 作息表与 `rest_days_of()` 回归 calendar 侧: 数据在 `holiday_rules`, 判定在 `trading_calendar`
  - `weekend.py` 只留 `Weekend` 类, 单向 import `trading_calendar`
  - 依赖恢复为 calendar ← holiday_rules ← trading_calendar ← weekend
  - 文档同批: `data/README.md` 职责、`calendar.py` 与 `trading_calendar.py` 的行内引用
  - 验证: DJ 2025 ~ 2027 仍 9/7/8 天, UEMOA 24 格全中, 2026 名字覆盖全中,
    澳门闭市日仍 23 / 25 / 25, `Weekend` 探针不变
  - close #27
- refactor[python]:weekend 拆成独立模块不与 calendar 整合
  - `weekend.py` 自成一体: 自带作息表与 `Weekend` 类, 不 import 任何 calendar 侧模块
  - calendar 侧 `_REST_DAYS` 恢复为 HK + 18 个周五六, 移出文莱 / 伊朗 / 澳门
  - 两套作息表暂时并存, 合并留到后续
  - 验证: 19 地区 × 2022 ~ 2032 共 209 组汇市交易日与基线逐组相等; 澳门闭市日恢复 19 天
  - close #28
- docs[python]:清掉 weekend 模块里残留的 calendar 提法
  - `weekend.py` 文档串只描述每周休息日本身
  - `data/README.md` 的 weekend 行同步
  - 验证: `weekend.py` 全文 grep 不到 "calendar"; 单独 import 时 `sys.modules` 只有 `panshi.data`
  - close #29
- feat[python]:引入 workday 工作日规则模块
  - 从 mopr 迁入 `workday.py` / `workday.md` 并按本仓口径精修
  - 覆盖 GLB / CN / US 与五地双休约定, CN 含单休、大小周、双休三段历史
  - 附默认 09:00-18:00 的工作时段 `WorkSpan` 与泛型日内区间 `TimeRange`
  - 许可头改为 MIT; `Optional` / `Union` 收敛为 `X | None` / `X | Y`
  - `workday.md` 重写, 去掉跨语言实现表, 补上与 weekend / holiday_rules 的分工
  - 验证: CN 三个历史边界抽查正确, ruff 与 text_check 通过
  - close #30
- refactor[python]:workday 改用 ISO 码作键并移除 mopr 依赖
  - 键从 `Region` 枚举改为 ISO 3166-1 alpha-2 字符串, 空串走兜底, 未收录码报错
  - 去掉 `EU` / `UEMOA`(非 ISO 码), 新增 `MO` 走周六日双休
  - 时间类型由 `mopr.base.Timestamp` 改为标准库 `date` / `datetime` / `time`
  - 时区改由 `_TIMEZONES` 表 + `zoneinfo` 提供, 新增 `timezone_of()`
  - 裸 `datetime` 按地区时区解释, 避免 naive/aware 比较异常
  - `workday.md` 同步口径, 记录 `DJ` 仍按周六日、与 `weekend.py` 不一致
  - 验证: CN 三段边界、兜底、未收录报错、澳门双休、工作时段与 `TimeRange` 均正确;
    模块导入不再拉起 `mopr`; ruff 与 text_check 通过
  - close #31
- refactor[python]:去掉 holiday_rules 与 trading_calendar 对 mopr 的依赖
  - 新增 `zone.py`: ISO 码到 IANA 时区, workday 与 trading_calendar 共用
  - `holiday_rules` 删 `_REGION_ISO` 与 `Region` 导入
  - `trading_calendar` 删 `iso_of()` / `Region` / `mopr_config`;
    `TradingCalendar(region, years)` 改为 `TradingCalendar(iso_code, years)`
  - 事实数据目录改由 `PANSHI_META_PATH`(缺省 `~/.mopr/meta`)加 `calendar` 拼出
  - `workday` 的时区表并入 `zone.py`, 不再各自维护
  - 验证: 导入 `trading_calendar` 不再拉起 mopr; CN / DJ / MO 2026 闭市 19 / 7 / 19 天;
    DJ 2025 ~ 2027、UEMOA 24 格、2026 名字覆盖全部通过; ruff / text_check 通过
  - close #32
- refactor[python]:去掉 panshi 对 mopr 的全部运行时依赖
  - `holiday/_api.py`: `mopr.io` 换标准库 `urllib.request`, `Region` 换 ISO 码,
    `Timestamp` 换 `datetime`
  - `pyproject.toml` 删 `mopr>=0.0.99`, 依赖清单与 I001 注释同步
  - `holiday/README.md` §八 更新: MO / TW 现在也能拿到完整 `TradingCalendar`
  - 验证: 导入 `panshi.data` 全部模块后 sys.modules 里无 mopr; DJ / UEMOA /
    名字覆盖 / workday 探针全部通过; ruff 与 text_check 通过
  - close #33
- release version 0.2.0

## [0.1.33] - 2026-11-01
### Changed
- fix[python]:为 text_check 的 _git 增加重载以消除 pyright 报错
  - pyright 把 _git 的返回推断成 bytes | str，调用处的 split / startswith /
    count 因此报类型错误
  - 用 @overload 按 binary 收窄返回类型，并补 staged_files / added_lines /
    scan / main 的注解
  - 验证：pyright 无诊断；ruff check 通过；钩子用例 9 项全过
- feat[python,rust]:cache 增加 purge_expired 主动清理过期条目
  - Python _CronCache.purge_expired() 与 Rust CronCache::purge_expired()：删除已过触发点
    的条目并返回条数，不动计数、不动未过期条目
  - 默认仍是读时失效、不做后台清扫；文档写明调用判据（键会膨胀或返回值较大）
  - 用例：两侧各加"过期与未过期混存"的场景，校验只删过期项且计数不变
  - macros/README：说明属性宏只暴露调用本身，维护接口在显式 CronCache 形态上
  - 验证：python store_test 17 项、cargo test 13 项、ruff / clippy -D warnings / fmt 通过
- refactor[rust]:把 LRU 抽成 cache::lru 的独立类型
  - 新增 panshi/cache/lru.rs：Lru<K, V>（容量 + 访问序号），签名
    get_mut / insert / retain / clear / len
  - store.rs 只消费 Lru：Entry 去掉 used、Inner 去掉 tick，淘汰逻辑移出写入路径
  - 用例：Lru 单测 3 项（淘汰顺序、无上限、retain/clear）；store 的 LRU 集成用例保留
  - 文档：README 文件表、cache.md 的载体与语言差异、测试数（Rust 16 项）
  - 验证：cargo test 16 项、clippy -D warnings、cargo fmt --check；python 用例不受影响
- refactor[rust]:LRU 类型改用完整名称 LeastRecentlyUsed
  - panshi/cache/lru.rs 的类型 `Lru` 改名为 `LeastRecentlyUsed`; 模块名仍为 `lru`
    (模块命名领域, 类型用完整词)
  - store.rs 的引用与测试同步; README 文件表、cache.md 的语言差异段同步
  - 验证: cargo test 16 项、clippy -D warnings、cargo fmt --check
- release version 0.1.33

## [0.1.32] - 2026-10-31
### Changed
- feat[python]:新增按 cron 表达式过期的缓存装饰器
  - panshi/cache.py：cron_cache / CronSchedule，API 对齐 lru_cache（cache_clear /
    cache_info / cache_parameters / __wrapped__）
  - 失效口径为写入时刻之后的下一个 cron 触发点；5 段语法，日与周同时受限时按 Vixie OR，
    0 与 7 都是周日；非法与永不成立的表达式在构造时抛 ValueError
  - panshi/cache_test.py：35 项用例覆盖触发点、非法表达式、命中与重算、LRU 淘汰与异常不入缓存
  - panshi/README.md：补目录索引与 cache 的用法、口径与边界
  - 验证：python -m panshi.cache_test 全过；ruff check 通过
  - 工单：#19
- refactor[python]:cache 改为独立子包，按门脸加 _api 组织
  - panshi/cache.py 移到 panshi/cache/_api.py，新增门脸 __init__.py，只曝光
    cron_cache / CronSchedule / CacheInfo
  - cache_test.py 移到 panshi/cache/_api_test.py，运行方式改为 python -m panshi.cache._api_test
  - 新增 panshi/cache/README.md 作模块文档；panshi/README.md 改为文件与子目录清单
  - 验证：python -m panshi.cache._api_test 全过；ruff check 通过
  - 工单：#19
- feat[rust]:实现 cache 的 cron 过期缓存
  - panshi/cache/mod.rs：CronSchedule（5 段解析、日与周取或、0/7 为周日、可触发性校验）
    与 CronCache（LRU、统计、时钟注入），语义与 Python spec 逐项对齐
  - Cargo.toml 引入 chrono 0.4 / chrono-tz 0.10，理由见 panshi/cache/cache.md 的依赖段
  - 语言差异写进文档：返回值需 Clone、键需 Hash+Eq+Clone、DST 缺口按 LocalResult 跳过
  - 新增 panshi/cache/cache.md（六段结构），cache/README.md 改为目录索引
  - 验证：cargo test --lib 8 项通过；cargo clippy --all-targets -- -D warnings 通过；
    python -m panshi.cache._api_test 仍全过
  - 工单：#19
- refactor[python,rust]:cache 按职责拆分，门脸改由 __init__ 承担
  - Python：_api.py 拆为 cron.py（表达式与触发点）与 store.py（缓存与统计），
    __init__.py 直接作门脸；用例拆为 cron_test.py（21 项）/ store_test.py（13 项）
  - Rust：mod.rs 只声明 cron 与 store，实现拆到 cron.rs / store.rs；不做再导出，
    公开路径即语义路径（§4.3）
  - CONTRIBUTING §5.5：门脸改为 __init__.py，_api.py 仅在必须收敛时使用
  - 文档：cache.md 与 cache/README.md 同步载体、测试命令与公开路径
  - 验证：python -m panshi.cache.cron_test 21 项、store_test 13 项通过；cargo test --lib 8 项、
    clippy -D warnings 与 rustfmt 通过
  - 工单：#19
- refactor[python]:cache 门脸只曝光 cron_cache
  - __init__.py 只导入并导出 cron_cache；CronSchedule 留在 panshi.cache.cron，
    CacheInfo 作为 cache_info() 的返回类型不经门脸导出
  - cron_test.py 改为从 panshi.cache.cron 取 CronSchedule
  - 文档同步公开路径：cache/README.md、cache.md、panshi/README.md
  - 验证：cron_test 21 项、store_test 13 项、ruff 通过；cargo test --lib 8 项
  - 工单：#19
- feat[rust]:改造为 Cargo 工作区并新增 cron_cache 属性宏
  - 根 Cargo.toml 变为工作区清单：成员 panshi / mpr / labs / macros；
    panshi 可发布、lib 根指向 panshi/mod.rs，公开路径与 Python 同形
  - mpr 与 labs 为实验 crate（publish = false）；mpr 名字已被 crates.io 占用
  - 新增 macros/（panshi-macros）：#[cron_cache(expr, tz, maxsize, debug_clock)]，
    只支持非泛型同步函数，async / 泛型 / 方法 / 引用参数在编译期报错
  - cron.rs 补 parse_tz 与 UnknownTimezone；panshi 加 extern crate self as panshi
  - 文档：README 目录树、CONTRIBUTING §2.2/§3.1/§5.6、cache.md、cache/README.md、
    macros/README.md
  - 验证：cargo test --workspace 12 项、clippy -D warnings、cargo fmt --check；
    python 用例 21 + 13 项不受影响
  - 工单：#20
- build[rust]:仓内依赖改用无上限版本约束并固化版本规则
  - [workspace.dependencies] 的 panshi-macros 由 "0" 改为 ">=0.1"：宏 crate 版本随
    [workspace.package] 继承，跨 0.x / 1.x 都不必再改这一行
  - CONTRIBUTING §9：写明 Rust 唯一版本源是 [workspace.package] version、由 autochangelog
    写入；仓内依赖约束不随版本维护；发布顺序 macros → panshi；mpr / labs 不发布
  - 验证：工作区版本临时置 1.0.0 时 cargo check 通过；cargo test 12 项、clippy -D warnings、
    cargo fmt --check；python 用例 21 + 13 项
  - 工单：#20
- release version 0.1.32

## [0.1.31] - 2026-10-31
### Changed
- docs[multi]:精简 AGENTS.md 提交规范并归档复盘
  - 修正自相矛盾与过期引用：&& 前序命令、临时文件名、CalendarKind 示例、build 类型、
    release version 豁免条款
  - 第 2 节从 86 行压缩为规则+流程+判据，机理与两次事故复盘移入 docs/git/
  - 补「作业前置」硬约束速查；核对清单去重并删掉不可判定项
  - 修正 mpr/types.md 指向 AGENTS.md 已不存在章节的指针
  - CONTRIBUTING 的 auto-changelog 统一为 autochangelog
  - 验证：git diff --check 通过，改动文件无 BOM、LF 行尾，grep 无过期引用残留
  - 工单：Codeberg 建单被限流（30 分钟内已建 11 张），单号待补
- fix[python]:消除 text_check 的 ruff 报错并改用 capture_output
  - subprocess.run 改用 capture_output=True 并显式 check=False（UP022 / PLW1510）
  - 两处 % 格式化改为 f-string（UP031）
  - 保留 # -*- coding: utf-8 -*-：UP009 按 pyproject 既定约定不处理
  - 验证：ruff（项目配置）通过；临时仓库 9 项钩子用例全过；py_compile 通过
- chore[python]:统一编码声明为 UTF-8 并清除 CSV 文件头 BOM
  - 25 个 .py 的编码声明由 utf-8 改为 UTF-8，与仓库其余 93 个文件对齐
  - 5 个 mpr/core 下的 CSV 去掉文件头 BOM
  - CONTRIBUTING §5.7 增加编码声明书写规范，LF 与无 BOM 明确为硬规定；AGENTS.md 速查同步
  - 验证：全仓扫描 118 个声明全部为 UTF-8、文件头 BOM 为 0；git diff --check 通过
- chore[multi]:收窄 gitattributes 与 editorconfig 的约束范围
  - 去掉 [*] 兜底，按源码 / 项目配置 / Markdown 文档三类逐条声明
  - 资料与数据类（pdf、doc(x)、xlsx、png、html、csv、ipynb、wiki、txt、yaml 数据）不再设属性
  - .gitattributes 去掉 csv/ipynb；补 sh/ps1、无扩展名配置与两个钩子脚本
  - CONTRIBUTING §5.7 写明覆盖范围，并注明资料类不补规则
  - 验证：check-attr 对资料类均为 unspecified，源码/配置/文档为 text+eol=lf；文本仍全部 i/lf
- chore[multi]:规定 YAML 统一 .yaml 扩展名并纳入行尾约束
  - 全仓当前无 .yml 文件（含大小写变体），本条规定为约定先行，docs 下无需改名
  - CONTRIBUTING §3.4 增加扩展名收口：YAML 一律 .yaml，禁止 .yml
  - .gitattributes 与 .editorconfig 纳入 *.yaml（UTF-8 无 BOM、LF、2 空格）
  - CONTRIBUTING §5.7 的覆盖范围同步，yaml 不再列为「不设属性」
  - 验证：check-attr 对 .yaml 返回 text 与 eol=lf；工作区无文件被重新归一化
- chore[multi]:YAML 约束只覆盖本仓自有的源与数据
  - .gitattributes 的 *.yaml 收窄为 labs / panshi / mpr / scripts 四棵源码树
  - .editorconfig 同步，docs/ 下的外部资料不再套用 YAML 规则
  - 契约 §3.4 注明外部资料不受扩展名约定约束；§5.7 覆盖范围同步
  - 验证：check-attr 对 labs 下 yaml 为 text+eol=lf，docs/finance 下为 unspecified
- docs[multi]:明确 temp 目录必须镜像项目结构、禁止扁平堆放
  - CONTRIBUTING §3.5 把「层级复刻源码结构」升级为硬约束，禁止扁平堆在 temp/ 根
  - 补充三类落位示例：单文件探针、配套产物、跨目录审计脚本
  - AGENTS.md 作业前置速查同步
  - 本次产物归位：钩子用例移至 temp/.githooks/text_check_test.py，已用完的探针删除
- docs[multi]:禁止智能体在项目目录外写文件
  - AGENTS.md 作业前置新增「只在项目目录内写文件」，项目外写入仅限用户明确要求，且须在回复里点名路径
  - CONTRIBUTING §3.5 增加落点边界条目：家目录、桌面、系统临时目录、外部仓库一律不写
  - 工具自身缓存（__pycache__/、target/）由工具管理，不在该约束内
- release version 0.1.31

## [0.1.30] - 2026-10-31
### Changed
- docs[multi]:整套 logo 红色改为正红 #EE1C25
  - 覆盖 docs/logo 下全部 10 张图（五组 × 两个尺寸）
  - 原图红色实测 #C6251C，偏暗的朱漆红；统一映射到国旗红 #EE1C25（238,28,37）
  - 按饱和度加权改色：红墨按目标色相与明度重映射，白底与浮雕投影的中性灰保持不变
  - 纸纹与浮雕明暗结构完整保留，改后主色实测 P75 = 238,29,36，与目标一致
- chore[python]:新增 logo 生成流水线脚本（scripts/logo_*.py）
  - 新增 8 个脚本：logo_common 公共工具、6 个阶段脚本、logo_build 总入口
  - 覆盖原始图去水印与透明底、圆内白底、开光换篆书字、只留内圈、浮雕、统一改色
  - 关键参数（水印位置、开光圆心、裁切半径、字高与间隙、浮雕强度、目标红）集中在各脚本顶部常量，便于后续调整
  - 输入只需两张图：原始生成图与篆书字形；重跑命令 python scripts/logo_build.py
  - 验证：全流程跑通，产物与 docs/logo 成品观感一致
- docs[multi]:新增 scripts 目录 README，按表格列出各脚本功能
  - 按会计数据同步、COA 本体、STA 校验与压测、logo 流水线、发布五组分类
  - 每个脚本给出功能说明与常用入口，logo 组另列关键参数常量名
  - 补充 logo 流水线的输入图要求与六步执行顺序
- chore[multi]:出图输入素材移入 docs/assets，脚本默认路径同步
  - 新增 docs/assets/new-red-page-mouse.png 与 seal-shu.png，作为 logo 流水线的固定输入，不再依赖 temp
  - scripts/logo_*.py 的 --src / --glyph 默认值改指 docs/assets，temp 被清理后可直接重跑
  - logo_common.save 自动创建输出目录，写盘失败抛错，避免 imwrite 静默失败丢文件
  - 新增 docs/logo、docs/assets 两个 README，并把两者登记进 docs 索引表
  - 验证：删除输出目录后执行 python scripts/logo_build.py，六步全跑通，产物与 docs/logo 一致
- docs[multi]:细化 assets 目录 README 的资源表格
  - 表格拆成「文件 / 尺寸 / 用途 / 供给脚本」四列，与目录实际内容一一对应
  - 补充新增素材时的登记约定
- release version 0.1.30

## [0.1.29] - 2026-10-31
### Changed
- docs[multi]:新增仅内圈的篆书 logo（1024 与 666）
  - 新增 docs/logo/mouse-round-1024-white-seal-inner.png 与 -666 版
  - 去掉外圈回纹带，沿内圈红线的外沿圆形裁切，圈外全透明
  - 内层补一圈均匀红边，使各方向边框一致；鼠字与红圈保持 2px 间隙
  - 与已有六个文件并存，不覆盖原图
- docs[multi]:新增内圈版浮雕 logo（1024 与 666）
  - 新增 docs/logo/mouse-round-1024-white-seal-inner-relief.png 与 -666 版
  - 以内圈版为底，按红色墨迹高度图做法线打光，笔画边缘形成柔和高光与投影
  - 明暗系数控制在 ±13.5%，转角高光同步减半，浮雕隐约可辨而不抢眼
  - 斜面宽度随输出尺寸等比缩放，两个尺寸观感一致
- release version 0.1.29

## [0.1.28] - 2026-10-31
### Changed
- docs[multi]:新增生肖鼠剪纸 logo 图（1024 与 666 透明底）
  - 新增 docs/logo/mouse-round-1024.png 与 docs/logo/mouse-round-666.png
  - 图片为生肖鼠圆形剪纸稿：已去除生成水印、裁切至主体并转为透明底
  - 仅新增图片资源，不涉及代码与构建配置
- docs[multi]:新增圆内白底版生肖鼠剪纸 logo（1024 与 666）
  - 新增 docs/logo/mouse-round-1024-white.png 与 docs/logo/mouse-round-666-white.png
  - 与已有透明镂空版并存：圆内补实心白底、圆外仍透明，适合放在浅色或彩色底上使用
  - 仅新增图片资源，不涉及代码与构建配置
- docs[multi]:新增小篆「鼠」字版剪纸 logo（1024 与 666）
  - 新增 docs/logo/mouse-round-1024-white-seal.png 与 mouse-round-666-white-seal.png
  - 顶部开光内原粗黑美术字「鼠」替换为小篆字形，笔画按剪纸线宽加粗
  - 篆书字形取自《说文解字》小篆，经维基共享资源矢量化转储，属公版
  - 圆内实心白底、圆外透明，与已有四个文件并存，不覆盖原图
- docs[multi]:篆书「鼠」字改用新字形重绘（1024 与 666）
  - 更新 docs/logo/mouse-round-1024-white-seal.png 与 mouse-round-666-white-seal.png
  - 开光内字样换为新的小篆「鼠」，按开光内径 86% 定高、笔画略作加粗
  - 圆内实心白底、圆外透明的处理保持不变
  - 新旧字形结构不同：新字形头部作臼形、下部带长垂尾
- release version 0.1.28

## [0.1.27] - 2026-10-30
### Changed
- refactor[python]:panshi 下 tools 目录改名 tool
  - 领域层用单数: 目录 panshi/tools 改为 panshi/tool, 模块路径 panshi.tools.* 改为 panshi.tool.*
  - 包说明写清单数理由: 它是领域层, 领域下按模块/功能分层(git/issue、publish); 复数既不合 Python
    包命名习惯, 也让 CLI 段位对不上 —— labs-tool-publish 的 tool 段在路径里应有对应层
  - pyproject 的两个 console_scripts 入口、依赖注释、包发现注释, 以及 CONTRIBUTING 与两个 README
    的路径一并更新(CHANGELOG 为历史条目, 不动)
  - 验证: python -m panshi.tool.publish --dry-run 正常; 重装后 labs-tool-publish 与 labs-git-issue
    均可用(labs-git-issue label map 正常); ruff 与 pyright 通过; 除 CHANGELOG 外无 panshi.tools 引用
  - 关联 #18
- release version 0.1.27

## [0.1.26] - 2026-10-30
### Changed
- feat[python]:新增 labs-tools-publish, 把 PyPI 发布收成 panshi 的工具
  - 新增 panshi/tools/publish: 项目根 → 项目名 → 依赖 build/twine → 构建 → 版本查重 → twine 上传
    → 清残留, 五步各自可复现; 项目根缺省从当前目录向上找 pyproject.toml, --root 可指定
  - 产物名按归一后的前缀认(Demo_Pkg -> demo_pkg), 不只认 [project] name 字面值;
    build/ 只清 setuptools 自己的子目录, 别的工具的构建树不动
  - 子进程统一带 PYTHONSAFEPATH=1: 工作目录不进 sys.path, 仓库里的 build/ 不会顶替 build 包
  - 退出码 0 成功 / 1 失败 / 2 版本已存在; 新增 --dry-run 只解析项目根与项目名
  - scripts/publish.ps1 / publish.sh 一并通用化: 去掉单仓库假设(-Root/--root, 脚本在 scripts/
    下取父目录, 找不到 pyproject.toml 立即失败); publish.sh 记 100755
  - pyproject 注册 labs-tools-publish 入口; CONTRIBUTING §9 改指向该命令, 脚本保留给未装 panshi 的环境
  - 验证: labs-tools-publish --dry-run 解析出 panshi; --help 正常; 纯函数冒烟覆盖根解析/项目名/
    产物解析/清理(残留目录删、同名源码目录留、dist 删)/PyPI 查重(requests 2.32.0 命中、999.0.0 未命中);
    ps1 语法解析与 -Help 通过; sh 的 bash -n 与 --help 通过; ruff 与 pyright 通过
  - 关联 #17
- refactor[python]:命令行入口改名为 labs-tool-publish
  - pyproject 的 [project.scripts]、argparse 的 prog、README 与 CONTRIBUTING §9 一并改名
  - 重装后旧的 labs-tools-publish.exe 由 pip 自动清除, Scripts 下只剩新名字
  - 验证: labs-tool-publish --help 显示新命令名, --dry-run 仍解析出 panshi; ruff 与 pyright 通过
  - 关联 #17
- release version 0.1.26

## [0.1.25] - 2026-10-30
### Changed
- 调整项目名称
- release version 0.1.25

## [0.1.24] - 2026-10-30
### Changed
- feat[python]:工单标签引入本体层, 按仓库映射到 codeberg 与 gitee
  - 新增 panshi/tools/git/issue/labels.py: 本体用英文槽位(type/feature|bug|task|docs、
    status/todo|in_progress|done|reserved|deferred|obsolete、area/data|accounting|tooling),
    每个托管方一张声明式映射表, 平台标签名不再散落在 provider 里
  - Codeberg 默认仍走现有中文标签(kind/特性、status/已完成 等), 远端不动; 新增仓库级覆盖
    REPO_LABELS, NextAccounting/su-zhen-erp 直接用本体英文名, 一个 provider 两种落地
  - Gitee 以 su-zhen-erp 既有标签为准(feature/bug、待办/进行中/已完成/预留/搁置); 缺格的
    (任务/文档/领域/作废)提示"已忽略", 不自动建标签; 表外名字(月份/模块)原样透传
  - 校验收敛到 labels.check: 状态至多一个、关单必须写状态、结案状态不挂在开着的单上;
    同一本体态按平台能力落原生态 —— 搁置在 codeberg 落 closed, 在 gitee 落 progressing
  - 平台名可当入参并自动归一(kind/特性 -> type/feature); list/show 按本体名显示, show 另列
    平台原始标签; 新增 label map; --dry-run 给出平台标签、丢弃项与原生状态
  - README §五 重写为本体与映射表, 修正 §三 中已失效的 --label 提案/数据 示例
  - 验证: codeberg label map/list/show 与 gitee(su-zhen-erp) list 读回正确; 干跑拦下双状态标签、
    缺类别标签; ruff 与 pyright 通过
- release version 0.1.24

## [0.1.23] - 2026-10-29
### Changed
- feat[python]:接入 Gitee 托管方(--host gitee)
  - 公共部件抽到 panshi/tools/git/_base.py: 数据模型(Issue/Label/Milestone)、异常、配置读取、
    请求发送; 鉴权形态由 auth 参数区分(header=Gitea, query=Gitee)
  - 新增 panshi/tools/git/gitee/_api.py: 与 codeberg 同一套函数面, 差异收在 adapter 内 ——
    建单路径 /repos/{owner}/issues(repo 在表单里)、无 closed 字段(建完再 PATCH)、
    标签传逗号分隔名字、无截止日期、状态原生含 progressing / rejected
  - 结案映射: status/已完成 <-> closed, status/已拒绝 <-> rejected, status/已搁置 <-> progressing
    (Gitee 没有"搁置", 只能借"进行中", 已在 README 注明)
  - CLI 按 --host 分发; 状态取值随平台校验; 能力缺失显式报错(--due 在 Gitee 上报错, 干跑同样拦),
    不静默丢弃
  - 验证: codeberg 全链路回归通过; gitee 的干跑报文、令牌缺失提示、--due 拒绝均符合预期;
    ruff 与 pyright(panshi/tools) 通过; Gitee 的真实建单/评论待提供令牌后验证
  - 关联 #16
- refactor[python]:工单工具改为 panshi/tools/git/issue, provider 用单文件模块
  - 目录按"模块 + 功能 + provider"三级: panshi/tools/git/issue/{__main__,_base,codeberg,gitee}
  - codeberg 与 gitee 由子包降为单文件模块: 一家的差异只在路径、鉴权头、字段名与状态枚举,
    几百行以内, 再套一层子包只会让"改一家要翻三层"; 复杂到需要拆分时再成包
  - README 补目录分工与新增 provider 的落地步骤(加 github.py + HOSTS/STATES 各一行)
  - 入口改为 panshi.tools.git.issue.__main__:main, 命令名 labs-git-issue 不变
  - 验证: pip install -e . 后 labs-git-issue --help / list 正常; --host gitee 仍按缺令牌报错;
    ruff 全通过; pyright panshi/tools 0 errors
  - 关联 #16
- fix[python]:按 Gitee 实测口径修正更新路径与状态处理
  - 更新接口路径改为 PATCH /repos/{owner}/issues/{number}, repo 放表单: 带 repo 的路径对该方法
    返回 404 "project or enterprise"(与建单同一约定)
  - 工单编号允许字符串: Gitee 用 IKRKC9 这类编号, Issue.number 与 --index 不再限定 int
  - 建单后回读一次: 建单响应缺 labels 等字段, 直接打印会误报"没有标签"
  - rejected 实测不可写: 更新接口返回 400 "state does not have a valid value"(只有列表筛选认它),
    故 status/已拒绝 退化为 closed + 标签, --state rejected 显式报错并给出替代做法
  - README 的 Gitee 结案映射按实测改写
  - 验证: Gitee 私有仓库 quant1x/source-traceable-accounting 上 建单/查看/评论/open→progressing→closed
    全部通过, 拒绝态的报错文案符合预期; codeberg 回归通过; ruff 与 pyright 通过
  - 关联 #16
- fix[python]:按 Gitee 工作项状态(id)处理结案, 并把真实状态显示出来
  - 查明 Gitee 的真实状态是"工作项状态": issue_state / issue_state_detail.id
    1 待办的 ↔ open, 2 进行中 ↔ progressing, 3 已完成 ↔ closed, 4 已拒绝(无对应 state 值)
  - 更新接口对 state 只收 open/progressing/closed; 已拒绝只能用未文档化的 issue_state_id=4,
    工具据此写入并把服务端拒绝原样抛出
  - 实测限制: 状态按"工作项类型"限定, 默认任务类型(id=1)只有 1/2/3, 写 4 返回
    403 "状态不属于该任务的工作项类型"; 且建单的 issue_type 参数被服务端忽略(始终为任务),
    故已拒绝需在仓库设置里给任务类型加上该状态才可达
  - Issue 增加 state_detail, show/list 显示真实状态, 如 closed(已完成)
  - README 记录 id 对照表与上述限制
  - 验证: Gitee 私有仓上 open/progressing/closed 往返通过; rejected 返回 403 且消息完整;
    codeberg 回归正常; ruff 与 pyright 通过
  - 关联 #16
- docs[python]:补充 Gitee 标签差异的实测口径
  - 建标签: Gitee 只收 name + color(都必填), 没有描述与互斥; 名字 2-20 字, 允许 / 与汉字,
    故 status/已完成、kind/特性 这类与 Codeberg 同构的命名可直接沿用
  - 打标签: 建单/改单传逗号分隔的名字, 且是整组替换(实测 feature replaced by kind/特性);
    PUT .../issues/{n}/labels 要求 JSON body, 表单会 400 Problems parsing JSON, 故统一走改单接口
  - 删标签: 按名字, 含 / 时必须 URL 编码, 否则被当成路径分隔符(实测 DELETE 失败, 编码后成功)
  - 顺手修 README 章节编号: 此前有两个「〇」且插入段落用了「四之二」
  - 验证: 建单带 status/已完成 直接落 closed(已完成); CLI label create 在 Gitee 上可用;
    探针标签与探针工单已清理
  - 关联 #16
- release version 0.1.23

## [0.1.22] - 2026-10-29
### Changed
- fix[python]:消除 update_issue 里对可能为 None 的 current 取属性
  - current 先置 None 再按需赋值的写法, 类型上恒为 Issue | None, 后面直接读 current.labels /
    current.state, pyright 报 "labels is not a known attribute of None"; 运行时走不到但类型不成立
  - 改为两个必然有值的局部量 known_labels / known_state: 缺哪个就把当前值补上, 都不缺就直接用
  - 顺带注释说明意图: 没传的字段保持原样, 但标签与状态必须一起判, 否则放过"摘掉结案标签却没重开"
  - 验证: pyright 该文件 0 errors; ruff 与 py_compile 通过
- release version 0.1.22

## [0.1.21] - 2026-10-29
### Changed
- build[python]:新增 MANIFEST.in, sdist 只打 panshi
  - 发布前实测: wheel 干净(panshi 51KB), 但 sdist 42MB / 896 个文件, 把 docs/(477, 含 91 个 PDF)、
    labs/(272)、mpr/(53)、scripts/(11) 全打进去了; 与 #14"只分发 panshi"的结论相悖
  - MANIFEST.in 显式列白名单(pyproject/README/LICENSE/CHANGELOG + graft panshi), 其余目录 prune;
    根目录里只与其它语言或协作流程相关的文件(AGENTS/CONTRIBUTING/Cargo.toml/go.mod/lib.rs 等)排除
  - 结果: sdist 从 42MB 降到 193KB / 60 条目, 只剩 panshi 与根级说明文件; wheel 仍为 panshi
  - 验证: twine check 两个产物均 PASSED; 0.1.20 已上传 PyPI; 干净虚拟环境里从 PyPI 安装后
    panshi 来自 site-packages, mpr / labs / tools 均不可导入, labs-git-issue 命令可用
  - 关联 #15
- build[python]:pyproject 用 find 收口包发现, 显式排除 docs/mpr/labs
  - [tool.setuptools] 由手写 packages 清单改为 [tool.setuptools.packages.find]:
    include = ["panshi", "panshi.*"], exclude = docs / mpr / labs / scripts / temp / build / dist
  - 好处: 新增 panshi 子包不必回来改清单; 仓库内其它目录被明确挡在 wheel 外, 与 #14 的结论一致
  - MANIFEST.in 补一句交叉说明: sdist 的同一约束在 MANIFEST, 两处要一起改
  - 验证: 重建后 wheel 顶层只有 panshi, 含 packages 恰为 panshi / panshi.data / panshi.data.holiday /
    panshi.tools / panshi.tools.git / panshi.tools.git.codeberg; sdist 60 条目; pip install -e . 后
    labs-git-issue 可用; ruff 通过
- release version 0.1.21

## [0.1.20] - 2026-10-29
### Changed
- feat[python]:工单工具包装为 pip 可安装的 CLI(labs-issue)
  - 命令行入口: pyproject 增加 [project.scripts], 命令名 labs-issue(kebab, labs 前缀); 装好后在任意
    目录可用, 参数与原来的 -m 形态完全一致, 两者共用同一实现
  - 模块迁入 labs/issue: 顶层包 tools 过于通用, 随 wheel 装到 site-packages 易与别的发行版撞名;
    收进本仓已有的 labs 顶层包, 顶层包只剩 mpr / panshi / labs
  - argparse 的 prog 定为 labs-issue, 避免 usage 里露出旧模块路径
  - 文档同步: labs/issue/README.md 补安装与两种调用形态; CONTRIBUTING §8 的建单命令与链接改为
    labs-issue / labs/issue/README.md
  - 验证: pip install -e . 后在 /d/projects 下执行 labs-issue --help 与 labs-issue list 正常;
    python -m labs.issue --help 输出一致; import tools 已不可用; ruff 与 py_compile 通过
  - 关联 #13
- Revert "feat[python]:工单工具包装为 pip 可安装的 CLI(labs-issue)"
  This reverts commit 0ef609f3d9a83241aaa45115d09697f67cc26222.
- chore[python]:只分发 panshi, 工具挂到 panshi.tools, mpr 与 labs 移出安装清单
  - packages 只留 panshi 系列: mpr/ 与 labs/ 是仓库内的存量代码与实验项目, 从源码树运行,
    不进 wheel; labs.sta 的 package-data 随之删除
  - 工具从顶层 tools/ 迁到 panshi/tools/git/codeberg, 模块路径 panshi.tools.git.codeberg;
    顶层包名 tools 让出, 不再与其它发行版撞名
  - 运行时依赖按 AST 逐文件核对后重写: 只留 holidays / mopr / requests; 仅 mpr 与 labs 用到的
    pandas / numpy / loguru / icecream / PyYAML / python-dateutil / GitPython 收进
    optional-dependencies 的 legacy extra(从源码树跑存量代码时再装)
  - .env 定位改为向上找仓库根(带 pyproject.toml 或 .git 的目录): 迁一次目录 parents[N] 就指错,
    令牌会静默读不到
  - 验证: pip wheel 产物顶层只有 panshi(12 条目), 无 mpr/ 与 labs/; 旧的 build/ 与 egg-info
    会带着历史 SOURCES.txt 把两者重新塞进 wheel, 必须先清干净再构建
  - 关联 #13 #14
- feat[python]:工单工具包装为命令行 labs-git-issue(方案 B)
  - 命令名按 domain-module-feature 分层: labs-git-issue; 托管方作参数 --host(缺省 codeberg),
    将来接 GitHub / Gitee 只加 adapter 与 host 映射, 命令本身不动
  - pyproject 增加 [project.scripts]: labs-git-issue = panshi.tools.git.codeberg.__main__:main;
    模块形态 python -m panshi.tools.git.codeberg 参数完全一致
  - _api 增加 HOSTS 映射与 _host()/_api_base(): 未实现的 host 直接报错并列出已支持项, 不静默落到
    codeberg 上跑错仓库; CLI 的 --host 通过 LABS_GIT_HOST 传递给实现
  - argparse 的 prog 定为 labs-git-issue, usage 不再露出模块路径
  - README 补安装与调用、托管方支持矩阵(注明 GitHub 缺 due_date、milestone 只认 number)
  - 验证: pip install -e . 后可在仓库外执行 labs-git-issue --help / list; --host github 报
    "暂不支持 host='github'; 目前支持: codeberg"; ruff 通过
  - 关联 #13
- release version 0.1.20

## [0.1.19] - 2026-10-29
### Changed
- refactor[python]:重整 panshi/data 的目录结构
  - 新增 panshi/data/README.md 作为目录索引: 职责与边界、文件与子目录清单、上下游、命名约定
  - 目录命名按语义定单复数: 集合用复数、模块用单数
    - bank/ -> banks/: 里面是各地区银行信息的聚合, 每地区一份
    - holidays/ -> holiday/: 节假日是一个功能模块, 用单数
  - holiday.py 并入 holiday/__init__.py, 代码与资料同处一个目录: 模块路径 panshi.data.holiday
    对调用方不变, 且以后按地区加资料不会让 panshi/data 的列表继续膨胀
  - pyproject 的 packages 登记 panshi.data.holiday(目录变成包, 不登记打包会漏)
  - 同步引用: banks/*.md 的 ../holiday/<地区>.md、trading_calendar.py 注释、holiday/README.md 的
    实现说明、CONTRIBUTING.md 的目录树与命名示例
  - 验证: 全仓 Markdown 相对链接零断链; import panshi.data.holiday 正常(Holiday 区间摊平、
    dates_of 可用); ruff 全通过; 相关 .py 编译通过
- refactor[python]:节假日门脸与实现分离
  - panshi/data/holiday/__init__.py 里的取数实现(10KB)移到 _api.py, 门脸只保留 from ._api import
    与 __all__, 不再承载业务代码; 调用方路径 panshi.data.holiday 不变
  - 曝光面收敛为功能: 只留 Holiday / dates_of / get_holidays; HOLIDAY_API_URL 与私有映射表属
    实现依赖, 留在 _api 内 —— 调用方不必知道数据从哪来, 换源时也不该改到别人的代码
  - 门脸 docstring 只说明模块是什么, 不复述协作规则(规则在 CONTRIBUTING §5.5, 两处会分叉)
  - CONTRIBUTING §5.5 补两条: 包入口只做曝光 / 只曝光功能不曝光实现依赖; 并修正 -m 示例
    (门脸没有 __main__, 可执行入口是实现模块)
  - 同步 holiday/README.md 与 panshi/data/README.md 的实现说明
  - 验证: import panshi.data.holiday 正常, __all__ 三项, get_holidays.__module__ 为 _api;
    python -m panshi.data.holiday._api 可运行; ruff 全通过
- feat[python]:新增 Codeberg 工单工具与提案模板
  - tools/git/codeberg/: 建单 / 维护 / 列单 / 评论 / 标签 / 里程碑; 字段按三类组织 —— 内容(标题与正文)、
    属性(标签 / 指派 / 截止 / 里程碑 / 状态)、时间(平台 created_at / closed_at, 接口不可回填, 不写进正文)
  - 标签三维: 类别(特性 / 缺陷 / 任务 / 文档)、结案(已完成 / 已拒绝 / 已搁置)、领域(数据 / 会计 / 工具);
    工具强制"关闭必须有且只有一个结案标签, 未关闭不得带结案标签"
  - 接口两处坑已避开并记在注释里: PATCH /issues/{index} 的入参没有 labels 字段, 标签要走
    PUT /issues/{index}/labels 整组替换; Codeberg 的网页令牌是全权令牌, 无 scope 细分
  - .gitea/ISSUE_TEMPLATE/proposal.md: 背景 / 需求 / 不在本次范围 / 验收; 标题模板 <type>[<scope>]:<一句话>
  - CONTRIBUTING §8 记入"先建单, 再动手", 完成后把工单号写进提交信息正文
  - pyproject 登记 tools / tools.git / tools.git.codeberg
  - 验证: 12 张历史需求已回填(标题带 scope、类别/领域/结案标签、指派), 见 #1 ~ #12; ruff 全通过
- refactor[python]:标签改为作用域命名, 只让结案类互斥
  - 标签三维定稿: kind/(类别, 可多选) + status/(结案, 互斥) + area/(领域, 可多选); 仓库 10 枚标签已
    按此重命名, 工单按 ID 关联, 12 张单无需重打
  - exclusive 是 Forgejo 的作用域标签: 只在同一 scope 内互斥, scope 取名字最后一个 / 之前的部分,
    名字不含 / 即使标 exclusive 也不生效 —— 故只有 status/ 设互斥, 类别与领域放宽
  - 实测: exclusive 只在网页界面生效, 直接用 API 仍可给同一张单打两个 status/ 标签; 因此"结案只能
    一个"由工具的 _check_labels 兜底(缺结案标签 / 未关闭却带结案 / 一次两个结案, 三者都报错)
  - create_label 增加 exclusive 参数并校验名字带 scope; 新增 update_label(改名不影响已打的单);
    CLI 增加 label create --exclusive、label edit, label list 输出互斥标记
  - 验证: 12 张单标签已随改名更新(如 #12 = area/数据,kind/特性,status/已完成); ruff 通过
- release version 0.1.19

## [0.1.18] - 2026-10-29
### Changed
- chore[multi]:收敛编辑器与 git 属性配置, 删除 C++ 遗留配置
  - .editorconfig 按本仓实际语言重写: 补 Rust(4 空格/100 列)与 Go(tab)两段, 把指向不存在 tests/ 的
    空规则改成 **/*_test.py, toml 并入配置文件段
  - .gitattributes 删掉 mopr 的 go module export-ignore 整块与本仓不存在的 cpp/h/java/proto/cmake 类型,
    只保留按实际文件的行尾归一表(含 .githooks/* 与 bat/cmd 的 GBK 例外)
  - 删除 .clang-format / .clang-tidy / .clangd: 从 mopr 拷来, 本仓无任何 C/C++ 源码
  - 验证: git ls-files --eol 显示属性已生效, 工作树无 CRLF 文件, 无归一化引发的连带改动
- chore[rust]:规范化 Cargo 清单并将 crate 改名为 quant1x-foundations
  - 补齐 authors / description / repository / include 白名单, 仓库地址取 pyproject.toml 的 Homepage
  - crate 名加 quant1x- 前缀(foundations 已被 crates.io 占用), 库名 quant1x_foundations, 代码路径
    随之变为 quant1x_foundations::panshi::...
  - include 只收根 lib.rs 与各模块的 *.rs / *.md, 避免把 Python 源码与会计准则资料打进 crate 包
  - 验证: cargo metadata 显示 package/lib 名正确, cargo check 通过, cargo package --list 列出 29 项
- docs[multi]:新增协作规范 CONTRIBUTING.md
  - 收录语言角色(Python spec / Rust 生产 / Go 存量冻结)、目录与多语言布局、命名与数据契约、
    代码规范、文档规范、测试规范、变更流程与版本发布
  - 与 AGENTS.md 分工: 架构、语义、目录、文档、测试归本文件, git 提交规范仍以 AGENTS.md 为准,
    AGENTS.md 增加一行入口指针
  - 测试与临时产物分道: 入库用例放模块旁, 一次性脚本与数据进 temp/ 垃圾站, 后者不入库也不被引用
  - 验证: UTF-8 无 BOM / LF, 章节锚点与文件引用已逐个核对
- chore[rust]:补齐空模块的版权与 SPDX 头
  - labs/mod.rs 与 mpr/mod.rs 原为 0 字节空文件, 无版权与许可证标识, 补成与 lib.rs /
    panshi/mod.rs 一致的两行头(版权声明 + SPDX-License-Identifier: MIT)
  - 许可证合规核对: cargo package 产出的 crate 内含 LICENSE 且与仓库文件字节一致, 无需
    license-file 字段(与 license 互斥, 同时写会触发 cargo 警告)
  - 验证: cargo check 通过, 四个 .rs 文件均已带 SPDX 头
- feat[python]:接入 BCEAO 八国节假日规则并沉淀数据源文档
  - trading_calendar: 新增 BJ/BF/CI/GW/ML/NE/SN/TG 八国规则块, 条目名以 holidays 库为准, 掩码按
    rili 类型推定(全部 ALL, 多哥斋月首日按 NONE 处理), 2022 ~ 2032 全区间无未命中
  - holidays-xof.md: 八国合写一份(共用法定框架, 差异只在独立日与国家级纪念日), 含取数配置、共同
    框架矩阵、专属日表、与 rili 的差异、参考量与 TODO
  - holidays-sources.md: 沉淀数据源分层与对账方法(一手/事实/第三方/代码库), 记录八国 2026 三家对照
    结果与各源已知缺陷
  - holidays.md: 索引挂载八国与数据源文档, 流程补"无 CFETS 基准时用第三方旁证"
  - 验证: closed_dates_of 跑 2022 ~ 2032 零告警; US/GB/GH/SL 结果保持 10/8/14/12 天不变
- docs[python]:将 XOF 文档更名为 UEMOA 并区分货币码与地区码
  - XOF 是西非法郎的货币码, 不是地区码, 原文件名 holidays-xof.md 与"holidays-<regionCode>.md"
    的约定冲突; 改名为 holidays-uemoa.md, 指向成员国所在的联盟
  - 文档开头补一句口径: 地区码一律 ISO 3166-1 alpha-2, XOF 只用于币种维度描述(如 CFETS 不发布
    XOF 休市日), 不作文件名与规则表的键
  - 同步 trading_calendar 的注释与 holidays.md 索引: UEMOA 一行从"永远拿不到"改为"整体拿不到,
    成员国按 ISO 码分别取"
  - 验证: 两份文档无断链; 八国 2026 闭市日数量不变(11/12/11/9/12/14/10/9)
- feat[python]:新增 bank 目录, 收录吉布提与 BCEAO 八国的商业银行名录
  - 新增 panshi/data/bank/ 目录与 README: 文件按 ISO 3166-1 alpha-2 小写命名, 字段口径(名称/简称/
    注册号/成立/官网/备注)与收录原则(监管名录优先、只收在营持牌、官网逐个探测、不猜域名)
  - dj.md: 取自吉布提中央银行「持牌机构」页, 10 家常规商业银行 + 3 家伊斯兰银行 + 1 个伊斯兰窗口,
    官网按可达性分档; 单列 CBD 与 Silk Road 两条"已不在名录"以免误用
  - bj/bf/ci/gw/ml/ne/sn/tg.md: 取自 BCEAO「Liste des établissements de crédit agréés au
    31 décembre 2025」, 解析出 136 家银行(14/16/29/6/14/14/29/14), 与官方汇总表逐国吻合
  - 集团官网已核对到可达(BSIC/Ecobank/Coris/Sonibank/Bange/BICICI/SIB/BDM/SUNU 等), 小行独立
    域名尚未确认的一律写"待补"; orabank.com 实测已变成域名停放页, 记入文档
- docs[python]:补 CN/HK/US/GB 的商业银行汇率页清单
  - 收录口径与名录不同: 只收"能看到汇率页面"的商业银行, 并记下页面类型、验证结果与抓取难点
  - 已验证: 中行 / 工行 / 招行 / 恒生 / 汇丰香港 / Wells Fargo / Bank of America / Barclays /
    Lloyds / NatWest, 逐个探测状态码并在返回 HTML 里查汇率关键词
  - 待核的逐条记下试过的路径与现象(404 / 302 / TLS 超时 / 前端渲染), 不猜路径
  - 口径提示: 美英页面是零售换汇价(含点差与手续费), 不能当基准; 逐日基准用 Fed H.10、ECB 参考
    汇率、BoE 即期; 香港牌价现钞/现汇与客户档位不同
- refactor[python]:去掉 MarketCalendar 槽位字段的重复声明
  - __slots__ 已声明 _days / _masks, __init__ 里再写 self._days: list / self._masks: list 属于重复
    声明, PyCharm 报 "Declaration '_masks' is obscured by a declaration of the same name"
  - 类型注解上移到类体, __init__ 只做普通赋值; 槽位与类体注解不冲突(注解不创建类属性)
  - 验证: 带掩码的排序/查询(mask_of、select、latest)、不传掩码全零、越界返回 None 三种路径与
    改动前一致
- refactor[python]:全仓统一 Optional[X] 为 X | None
  - panshi: calendar / holiday / trading_calendar 共 14 处注解改写, 文档串里的 `Optional[int]`
    一并更新, 三个文件移除 typing.Optional 导入
  - mpr: power.py 6 处、option.py 1 处由 ruff UP045 自动修复; waves_test.ipynb 6 处手工替换
    (ipynb 整份重写会产生 788 行噪声, 只改单元格源码文本)
  - panshi 顺带清掉两条既有告警: trading_calendar 的 defaultdict 死导入、TradingCalendar.__slots__
    未排序
  - 验证: ruff check --select UP045 全仓通过; panshi 三模块导入正常, mpr 两模块 py_compile 通过
    (power.py 依赖未安装的 TA-Lib, 无法 import)
- chore[python]:按 ruff 清理可自动修复项
  - 执行 ruff check --fix (安全修复), 55 个文件 409 处: 主要是 FURB157 的 Decimal 构造简化
    (Decimal('1') -> Decimal(1), 整数常量等价)、UP037 去掉多余的前向引用引号、RUF022/RUF023
    的 dunder 排序
  - 有意排除: UP006(typing.List -> list, 与 pyproject 中 UP035 的保留口径一致)、UP009(删 coding 头)、
    *.ipynb(整份重写会产生 788 行噪声)
  - 顺带修两处存量 F821: audit.py 的 'OfficeRules' 改成实际类型 RuleBook; jurisdiction.py 补
    from .asof import Span
  - 未修: validate.py:225 的 rates 未定义(错误分支里的真 bug, 需先定展示哪档费率)
  - 验证: 55 个改动文件 py_compile 通过; labs.sta 51 个子模块导入正常
- chore[python]:显式固定 ruff 规则集
  - 之前只写了 ignore 没写 select, ruff 随版本变化启用 405 条规则, 全仓一次性冒出 2060 条告警
    (1460 条 UP031、296 条 UP006 等), 与本仓既有风格冲突
  - 改为显式 select = ["E4", "E7", "E9", "F", "UP037", "UP045"]: 只开已清理干净的两族加两条注解
    规则; ignore 补 E402(.githooks/scripts 先改 sys.path)与 E741(记账代码里 l 指凭证行)
  - 未纳入的 UP006 / UP009 / UP031 / UP035 连原因一起写进注释, 避免下次无从判断
  - 补 target-version = "py312"(与 requires-python 一致)、line-length = 120(与 .editorconfig 一致)、
    extend-exclude = ["*.ipynb"](ruff --fix 会整份重写 notebook)
  - 验证: 生效规则 405 -> 59, 全仓告警 2060 -> 34, panshi 保持 0
- fix[python]:修复波浪分段漏参与类型问题, 并清理 ruff 剩余告警
  - 真 bug 修复:
    - waves.py detect_main_wave_in_range 调 build_wave_segments 漏传 low_list, 调用即 TypeError
    - casc_sync.py 的 class 属性值可能为 None, 'infoCon' in None 会抛 TypeError
  - 类型问题(由 pyright basic 模式发现):
    - exchange.py 返回注解 (MarketType, str, str) 不是合法类型, 改 tuple[...]
    - cache.py __main__ 里 stock_name = stock_name(code) 遮蔽同名函数
    - numerics.py 参数标注 float 却中途赋成 str, 改用独立变量, 保留先转字符串的原意
    - period.py 的 bank 可能是 None, 标注放宽为 str | None
    - api.py 类属性 service 初值 None, 标注改为 Service | None
  - ruff 剩余 33 条清零: base/__init__.py 补 __all__(20 项再导出), 删 10 处无副作用死赋值,
    file.py 保留 open 副作用, waves.py 的裸 except 收窄为 except Exception, reports.py 的
    lambda 赋值改为 def, validate.py 消息去掉未定义的 rates
  - power.py 的 params 死赋值改为文档串标注"**kwargs 暂未生效", 不擅自接语义
  - 配置: [tool.pyright] 增加 exclude(build / target / temp / __pycache__), 避免旧构建副本重复计数
  - 验证: ruff check 全通过; pyright 由 284 降到 135 个(剩余为 pandas/numpy stub 噪声与缺失的可选依赖);
    py_compile 全通过, waves 分段实测可调通
- fix[python]:修正 RiskIndicator.trade_date 的类型注解
  - 注解写的是 datetime, 而唯一构造处取的是 datetime.strptime(...).date(), 传的是 date,
    pyright 报 "date is not assignable to datetime"
  - 该字段只存不用(全仓无外部引用), 业务语义是交易日这类纯日期, 同文件 params 的 trade_date
    也是日期粒度, 故按构造处收紧为 date
  - 验证: pyright mpr/core/option.py 0 errors; ruff 通过
- fix[python]:修正 power.py 的类型问题并补 dev 可选依赖
  - 根因: 环境缺 pandas-stubs 时 Series/DataFrame 的方法类型退化成 Any/Unknown, 一处正常代码会报
    几十条假阳性; 装上后全仓 pyright 由 135 降到 117
  - power.py 六处修正:
    - _safe_zscore 两个分支合并为 np.asarray(x, dtype=float), np.mean/std 的类型可判
    - np.tanh 作用在 Series 上运行时返回 Series, 显式包回 Series, 行为不变而类型明确
    - stock_data / buy_signals 加 pd.DataFrame 标注, 布尔索引不再退化成 ndarray
    - avg_return / max_drawdown 用 float() 收敛成标量, 与 BacktestResult 字段对齐
    - 信号赋值由 iloc + get_loc 改为 .at[index, 'final_signal'], 绕开重载不匹配
    - analyze_batch 入参改 Sequence(协变), list[str] 可传; 随之清掉未使用的 typing.List
  - 新增 dev 可选依赖(ruff / pyright / pandas-stubs), 注释说明 pandas-stubs 为何必需
  - 验证: power.py pyright 由 11 条降到 1 条(仅 talib 需本地 C 库, 属环境缺依赖);
    ruff check 全通过; py_compile 通过
- fix[python]:BBANDS 入参显式转为 float64 ndarray
  - TA-Lib 的 C 接口只接受 float64 的 ndarray; 传 Series 能跑是它内部做了转换, 类型上与
    NDArray[float64] 不匹配, basedpyright 报 reportArgumentType
  - 改为 df['close'].to_numpy(dtype=np.float64), 同时把精度固定住, 避免上游列是 float32/object
    时中途变形; 返回值仍是三条 ndarray, 后续算法未动
  - 全仓仅此一处 talib 调用, 无同类待改点
  - 验证: ruff 全通过, py_compile 通过; 本机 talib 缺 C 库装不上, 类型告警需在有 talib 的
    环境复核
- chore[multi]:把 output/ 一并纳入忽略
  - output/ 是模块跑完直接落盘的产物(all_signals.csv / trades.csv / backtest_summary.json),
    与 temp/ 同属临时产物, 不该散落在工作区里等下次提交
  - 验证: git check-ignore 命中 output/all_signals.csv, git status 不再显示该目录
- release version 0.1.18

## [0.1.17] - 2026-10-29
### Changed
- fix[multi]:调整仓库地址
- release version 0.1.17

## [0.1.16] - 2026-10-28
### Changed
- refactor[python]: 修改项目名称为quant1x-foundations
- fix[python]:GH 补齐非盟日与伊斯兰节日校正, 补假撞车再顺延
  - _HOLIDAY_TYPES 增加 African Union Day; _HOLIDAY_YEAR_SPAN 登记为 2002 ~ 2018
  - 新增 _ESTIMATED_FIX: 库标 (estimated) 且事实已证明落在别天的 7 条伊斯兰节日按事实改日期, 改完再判星期
  - 新增 _next_free 与正日集合避让: 补假落在休息日、别的正日或已排休市日上时继续往后推; Public Holiday 本身就是补假结果, 不进避让集合
  - 文档: holidays-gha.md 补顺延撞车证据表、估算校正说明与残差处理口径
  - 验证: 2025-09-19 ~ 2026-10-27 的 15 天逐日相等; 2011 / 2013 / 2014 / 2017 ~ 2025 全中; 2010 / 2011 / 2016 的圣诞与节礼日补假与事实吻合; 2027 闭市 13 天(新增 12-28); CN / HK / MO / TW / US / GB / SG / JP / DJ / SL 逐年比对无变化
- release version 0.1.16

## [0.1.15] - 2026-10-28
### Changed
- chore[python]:ruff 忽略 I001 与 UP035
  - pyproject.toml 新增 [tool.ruff.lint], ignore = ["I001", "UP035"]
  - 只设 ignore 不设 select, 规则集沿用 ruff 默认, 不额外引入检查项
  - 验证: tomllib 解析通过; panshi/data/holiday.py 的 I001 与 UP035 告警消失, 余下 UP006 / UP045 未动
- fix[python]:GH 日历按汇率历史腿校正休市日
  - 新增 _HOLIDAY_YEAR_SPAN: 共和国日 07-01 收口到 2018 —— 库在 2002 ~ 2018 与 2025 起都发这条, 直接清零会把 2002 ~ 2018 改错
  - 新增 _OBSERVED_SHIFT 并给 GH 打开 _RECOMPUTE_OBSERVED: 周六 +2、周日 +1 顺延到下一个工作日, 先于 US 的硬编码口径
  - 新增 _MOVED_HOLIDAYS: 2026 宪法日 01-07 开市, 休市日落在 01-09
  - 文档: holidays-gha.md 的验证基准改为 ~/.mopr/data/forex/bog/ghs, 修正非盟日的错述, holidays.md 同步 GH 状态
  - 验证: 2025-09-19 ~ 2026-10-27 的 15 个事实闭市日与规则逐日相等; 2025 / 2026 / 2027 闭市 14 / 14 / 12; US 与 CN 结果未变
- release version 0.1.15

## [0.1.14] - 2026-10-28
### Changed
- refactor[python]:抽出地区码表到 calendar_zone 模块
  - RiliRegion 与 _REGIONS(210 条) 从 holiday.py 搬到 calendar_zone.py, 条目内容与顺序逐字不变
  - holiday.py 不再携带该表(内部本无引用, 不保留死导入), 文档中对其的提及改为指向 calendar_zone
  - 字段 ISO_3166_1_alpha_2 更名为 iso_3166_1_alpha_2; 表头注释里的 regionCode 对齐为字段名 code
  - 验证: 210 条目与八个分区不变, 模块导入与 Holiday.dates() 正常, calendar_zone.py 无 lint 告警
- release version 0.1.14

## [0.1.13] - 2026-10-24
### Changed
- refactor[python]:规则类 YAML 移出 data 归入 spec 目录
  - 177 个规定类文件由 labs/sta/data 迁入 labs/sta/spec: coa/report/tax/rules/audit/geo 及 regimes/taxonomy
  - data 只保留演示账套实例(opening/demo/documents/flows/fx 与实体档)与运行时缓存, sta.db 默认路径改到 labs/sta/data
  - 修正 package-data 的 glob 不递归: 原 ["data/*.yaml","data/*/*.yaml"] 漏掉 47 个文件, 改为显式列出 spec 三层与 data 五子目录, auth 与 *.db 不进包
  - 同步 30 处路径常量与 DESIGN/README/docs 中的路径引用
  - 验证: python -m labs.sta.validate 216 项全 OK; 构建 wheel 核对 194 个 YAML 全覆盖, auth 与 *.db 未混入
- release version 0.1.13

## [0.1.12] - 2026-10-24
### Changed
- feat[python]:本体键由编码改名称, 补交通运输与个体户制度, 新增税费减免层
  - 科目本体: 第二层键由本体码改为**科目名称**(身份), code 降为条目属性, 3 位码(1993 行业制度)
    可直接作载体; SUPPORTED_FROM 由 2001-01-01 下移到 1993-07-01; A181 改为 24 套制度逐条投影
    对平(846 条 1993 科目一条不缺); 本体 259 → 439, 再补 5 个保险组合层面科目到 444
  - 1993 交通运输: 会交 01/02 按原文编制说明还原(存货含辅助营运费用, 待摊费用含船舶固定/维护与
    集装箱固定费用), 新增 fmt_1993_transport; A125 从"缺格式必须报错"改为验表
  - 个体工商户(财会字〔1997〕19 号): 25 个科目 + 会个体 01/02/03 三张表; 结转适配业主投资/
    本年应税所得/留存利润, 税后列支费用单独转留存利润; 不进企业本体, A214 单独守
  - 保险: 依《应用指南汇编2024》第二十五章补 5 个组合层面科目(1618 保险获取现金流量资产、
    1619/1620 分保摊回资产、2614 未到期责任负债、2615 已发生赔款负债), 会保险 01 四个合同行
    改按组合层面汇总, A188/A189 同步
  - 税费减免层: 新增 relief.py + tax/reliefs.yaml, 按"税种 + 纳税人 + 起征点 + 期间"叠加
    exempt/halve/base_deduct/credit 四类处理, 凭证 source 带政策文号; accrue_surcharges 支持
    taxpayer, A215 验小规模 8 万/12 万/一般纳税人/留抵退税四档
  - 报表映射: 把写成编码的其他综合收益、合同负债、合同资产改回语义键, 新增 A213 全量扫描;
    A134 改为语义键与编码都认
  - 地方教育附加 9 省按 2% 上限兜底(标注"合规兜底·上限占位", verified=false), A197 扩充;
    计划表拆出"重要但不紧急(TODO)", 不再阻塞主线
  - 验证: python -m labs.sta.validate 216 项通过; python -m labs.sta.demo 勾稽正常
- release version 0.1.12

## [0.1.11] - 2026-10-24
### Changed
- feat[python]:新增应上交及应弥补款项表与民航利润分配表, 归档制度原文三份
  - 新增 payable_table()（A212）：会企 01 表附表 4，105 行三栏并排，按 `税种=` 标签在
    应交税金/其他应交款上取数（应交=贷方发生额、已交=借方发生额、年初年末=余额），
    增值税应交增值税专栏行与关税仅已交行按表样留空
  - 新增 minhang_profit_distribution()（A211）：民航 会企 02 表附表利润分配表，22 行，
    含应拨调节费、利润归还投资、补充流动资本、单项留用利润、应交调节费等民航特有行；
    本年利润/利润分配科目按名称取，不再写死 3141/3151（2001 制度与 1999 证券编码不同）
  - 归档 1993 年民航企业会计制度报表格式（厦大转载，含会航 01 完整行次）、
    2001 年企业会计制度全文（中华会计网校 Word 版，antiword 抽取，第四章报表格式原文即「(略)」）、
    国资委 2020 年度决算编制说明中「应上交应弥补款项表（企财07 表）」一节
  - 更正此前判断：附表 4 不是民航独创，也非 1993 民航制度或 2001 制度正文的附表，
    而是全国通用财政决算表（会工01-1 表 → 会附表1 → 企财07 表），民航只是列为附表 4
  - 文档：minhang_tables_inventory 记五源核查与来路结论，新增 docs/finance/decai/ 目录说明
  - 验证：python -m labs.sta.validate，A0–A212 共 213 项通过
- release version 0.1.11

## [0.1.10] - 2026-10-23
### Changed
- feat[python]:补齐会证合与证券会金融格式, 新增权益变动表(会金融04)
  - 会证合 01–03: 合并资产负债表/利润表/现金流量表, 只做呈现(合并数由 worksheet 提供);
    利润表单列少数股东损益(37)与未确认投资损失(38), 现金流量表沿用 1999 会证 03 行项目(A205/A206)
  - 会证股 01/02 与两张附表: 股本口径、自营证券净额、股东权益增减变动、利润分配(A203/A204)
  - 会金融 04 证券版: 矩阵式 25 行 × 8 列, 利润分配在盈余公积与未分配之间对冲, 按名称取"利润分配"
    科目编码以适配 1999(3151)与 CAS(4104)(A207)
  - 修正: 未分配利润取数改为 3141+3151(月末结转只到本年利润, 只看 3151 会漏), 同步修正
    2004 版权益变动表与利润分配表
  - 计划表 #23 状态与下一步同步(A191–A207)
  - 验证: python -m labs.sta.validate → A0–A207 全部通过(208 项)
- feat[python]:补齐会证合附表1、会保险04与银行/保险版会金融, 证券金融格式收口
  - 会证合 02 附表 1: 合并利润分配表, 三段分配自算(A208), 会证合 4 张全齐
  - 会保险 04: 与金险版共用计算, 行少"其他"一行(24 行)(A208), 会保险 01–04 全齐
  - 会金融 01/02 银行版: 去掉证券专用行, 加存 放同业/发放贷款和垫款/吸收存款/同业存放
    (fmt_2018_yinhang, A209)
  - 会金融 01/02 保险版: 存出资本保证金/未到期责任准备金/保户储金/独立账户, 2019–2022 适用,
    2023 起自动切会保险格式(A210)
  - 摊回三项(6201/6202/6203)仍留空: 费用减项, 映射引擎只有 credit/debit 两桶
  - 计划表: #23 移入已完成, 进行中与待办清空
  - 验证: python -m labs.sta.validate → A0–A210 全部通过(211 项)
- release version 0.1.10

## [0.1.9] - 2026-10-23
### Changed
- feat[python]:比较期间列示每股收益
  - comparison.YearRow 增 eps 字段, build 支持传股本登记簿, 不传则读默认登记
  - 有普通股时比较表多一列「基本每股收益」, 逐年各用各的加权股数
  - 没有股本登记的主体不列空列, 与附注的"不适用"保持一致
  - 新增 A118: 2025 年 10.00、2026 年 9.08; 无登记时整列不出现
  - 验证: python scripts/sta_check.py 通过(A0-A118 共 119 项)
- feat[python]:合并口径每股收益
  - 新增 consolidated_eps: 分子取归母净利润, 分母取母公司加权股数, 不拿净利润合计去除
  - 股本登记挂在合并根节点; 根是虚拟汇总节点时返回 None(不适用), 不代选上市公司
  - 接口新增 consolidations/<id>/eps, 返回 applicable/basic/diluted/weighted
  - 新增 A119: 母 10000 + 子 20000×80% -> 归母 26000, EPS 26.00(错用合计会得 30.00)
  - 验证: python scripts/sta_check.py 通过(A0-A119 共 120 项)
- feat[python]:加纳成员账套与合并成员语义
  - entities 与期初余额补 GH-01/GH-02(本位币 GHS), GH-GROUP 从"虚拟空表"变成真账
  - build_ledgers 把每条账套推进到全部业务的最晚日期: 没有本期业务的主体也要走完
    制度迁移与年结, 否则报表里还挂着 2001 制度科目(3101), 权益整块读不出来
  - A72 改为两个口径都必须完整, 缺席成员用构造出来的口径验证
  - A109 增加加纳口径整包导出断言, 缺席成员改用 ZZ-99 构造口径
  - 合并类检查统一按 CN-GROUP 成员过滤账套, 不再把 GHS 主体一起并进 CNY 口径
  - 验证: python scripts/sta_check.py 通过(A0-A119 共 120 项); GHS 230000 = CNY 138000
- docs[multi]:归档两则两制资料与工业企业会计制度科目表
  - 台账 xlsx 从 cas/ 移到 docs/finance/liangze_1993/, 按目录规范改 ASCII 文件名
  - 新增 scripts/liangze_ledger.py: xlsx -> md 只读镜像, 避免手抄台账出错
  - 归档《工业企业会计制度》财会字〔1992〕67号 的 60 个科目表, 注明来源链接与页面截断位置
  - 目录 README 写明 12 个行业制度、报表格式附件、逐科目迁移映射三处缺口
  - docs/finance 索引登记新目录
  - 验证: python scripts/liangze_ledger.py 生成 98 行; python scripts/sta_check.py 通过(120 项)
- docs[multi]:补齐全套工业企业会计制度全文与报表格式
  - 归档 1992 年 67 号制度全文纯文本(2940 行), 来源厦大会计发展研究中心转载
  - 结构化整理会工 01 资产负债表 45/90 行次与会工 02 损益表 20 行次
  - 记下关键体例差异: 损益表止于利润总额, 所得税在附表 1 利润分配表
  - 补记废止日 2015-02-16, 目录 README 更新三处缺口状态
  - 验证: 纯文档改动, python scripts/sta_check.py 通过(120 项)
- feat[python]:接入 1993 工业企业会计制度
  - 科目表 liangze_1993_industry.yaml: 财会字〔1992〕67号 60 个科目, 233 待扣税金方向如实标借
  - regimes 加 1993-07-01~2000-12-31 并标 industry: 工业; 2001 制度起始前移到 2001-01-01
  - 制度解析加行业维度: Book.coa 带 industry, 行业不符直接拒绝; Ledger 增 industry 字段
  - 报表格式加 fmt_1993(会工 01/02): 资产负债表只映射净额避免科目重复计入
  - open_books 的现金/银行存款改按科目名取, 不再假定 1002(1993 是 102)
  - 新增 A120: 60 科目、试算平衡、会工 01/02 数字、未标行业拒绝、1993-07-01 前无制度
  - 验证: python scripts/sta_check.py 通过(A0-A120 共 121 项)
- feat[python]:接入 1993 商品流通企业会计制度
  - 科目表 liangze_1993_commerce.yaml: 财会字〔1992〕69号 65 个科目(无成本类)
  - 制度解析改为按「日 + 行业」取表: 同期可并存多套分行业制度, 同行业内部才查区间重叠
  - 报表格式加行业维度: _format_of/_balance_mapping/_income_mapping 带上 industry
  - 会商 01/02 映射: 存货含受托代销/进销差价/削价准备, 损益表先扣销售折扣与折让
  - 归档商品流通制度全文(2140 行)
  - 新增 A121: 65 科目、会商 01/02 数字、两套格式按行业分派、同码不同义(135)
  - 验证: python scripts/sta_check.py 通过(A0-A121 共 122 项)
- docs[multi]:补 13 个行业会计制度清单与文号
  - 按财会〔2015〕3 号废止目录补齐 11 个待补制度的名称、文号与发布日
  - 标注已归档(工业 67 号、商品流通 69 号)与待补, 并给出检索线索
- feat[python]:接入 1993 旅游、饮食服务企业会计制度
  - 科目表 liangze_1993_service.yaml: 财会字〔1992〕68号 47 个科目, 无成本类
  - 制度与报表格式按行业并存: 工业/商品流通/旅游饮食服务 同区间各一套
  - 会服 01/02 映射: 营业收入-营业成本-营业费用-税金及附加, 再减管理/财务费用
  - 归档制度全文(1482 行), 来源上海市财政局转载
  - 新增 A122: 47 科目、无成本类、会服 01/02 数字与格式分派
  - 验证: python scripts/sta_check.py 通过(A0-A122 共 123 项)
- feat[python]:接入 1993 施工企业会计制度
  - 科目表 liangze_1993_construction.yaml: 财会字〔1992〕70号 65 个科目, 含四个成本类
  - 会施 01/02 映射: 存货含物资采购/采购保管费/周转材料/工程施工, 临时设施单列净值
  - 上海财政局与厦大站点收录的通知附件均标"略", 科目表据两处转载互校, 标 verified: false
  - 新增 A123: 65 科目、成本类 401/411/421/431、会施 01/02 数字、格式分派
  - 验证: python scripts/sta_check.py 通过(A0-A123 共 124 项)
- feat[python]:接入 1993 房地产开发企业会计制度
  - 科目表 liangze_1993_realestate.yaml: 财会字〔1993〕2号 61 个科目
  - 会开 01/02 映射: 存货含开发产品/分期收款/出租开发产品/周转房/开发成本
  - 库存设备、固定资产购建支出单列; 成本类只有开发成本与开发间接费用
  - 归档全文(866 行), 该页附件齐全(科目表+使用说明+报表)
  - 新增 A124: 61 科目、特有科目名、会开 01/02 数字与格式分派
  - 验证: python scripts/sta_check.py 通过(A0-A124 共 125 项)
- docs[multi]:归档运输企业财务制度并区分两制
  - 归档《运输企业财务制度》财工字〔1992〕577号全文(344 行)
  - 目录 README 增设「10 个行业财务制度」一节, 标明与 13 个会计制度不是一一对应
  - 财务制度不含会计科目, 明确不进 data/coa/, 只作口径依据
- feat[python]:接入 1993 运输(交通)企业会计制度
  - 科目表 liangze_1993_transport.yaml: 财会字〔1993〕1号 67 个科目
  - 五个成本类(辅助营运/营运间接/船舶固定/船舶维护/集装箱固定), 收入按运输/装卸/堆存/代理/港务五对
  - 来源页面只有科目表, 会交 01/02 报表格式缺失: 记账与试算可用, 出表直接报错
  - 新增 A125: 67 科目、成本类清单、特有科目名、试算平衡、缺格式必须拒绝出表
  - 归档全文(1267 行)
  - 验证: python scripts/sta_check.py 通过(A0-A125 共 126 项)
- feat[python]:接入 1993 运输(铁路)企业会计制度
  - 科目表 liangze_1993_railway.yaml: 财会字〔1993〕8号 66 个科目
  - 铁路没有成本类: 运输收入/运输支出/完成工作清算全在损益类
  - 会铁 01/02 映射: 制服垫款、上下级往来、运输收入往来、铁路建设基金等系统内科目
  - 归档全文(1044 行), 来源页面科目表与报表格式齐全
  - 新增 A126: 66 科目、无成本类、特有科目名、会铁 01/02 数字与格式分派
  - 验证: python scripts/sta_check.py 通过(A0-A126 共 127 项)
- docs[multi]:复核施工制度科目表与转载来源的差异
  - 河北省注协那份可解析 56 个科目, 与本仓逐条比对只发现两处转载笔误
  - 156 应为固定资产清理(转载写成"固定资产资产清理"), 231 应为预提费用(转载写成"预提借款")
  - 结论保留 verified: false: 两处转载互校不等于核过官方扫描件
- feat[python]:接入 1993 农业企业会计制度
  - 科目表 liangze_1993_agriculture.yaml: 财农字〔1992〕344号 68 个科目
  - 六个成本类(农业/工业/运输/施工/辅助生产 + 制造费用), 家庭农场往来与包干利润单列
  - 农会 01/02 映射: 应收/应付家庭农场款、待转家庭农场上交款、专项应付款、应交包干利润
  - 归档全文(3935 行, 含家庭农场核算章节)
  - 新增 A127: 68 科目、成本类清单、农会 01/02 数字与格式分派
  - 验证: python scripts/sta_check.py 通过(A0-A127 共 128 项)
- feat[python]:接入 1993 对外经济合作企业会计制度
  - 科目表 liangze_1993_foreign.yaml: 财会字〔1993〕3号 68 个科目, 五类齐全
  - 外经特有: 应收票据贴现(资产类贷方)、融资租入固定资产及折旧、出国人员费、
    建造费用、辅助生产费用; 收入/成本各分"本期"与"递延"两侧; 清算费用与清算损失
  - 外经会 01 只映射人民币金额列(原表还有外币折美元列, 属于附注口径)
  - 归档全文(2008 行)
  - 新增 A128: 68 科目、五类、特有科目名、外经会 01/02 数字与格式分派
  - 验证: python scripts/sta_check.py 通过(A0-A128 共 129 项)
- feat[python]:接入 1993 运输(民用航空)企业会计制度
  - 科目表 liangze_1993_aviation.yaml: 财会字〔1993〕12号 62 个科目
  - 民航特有: 航材消耗件/高价周转件/普通器材/机上供应品; 国际与国内票证结算两侧;
    应交民航基础设施建设基金; 无成本类, 运输/通用航空/机场服务三对收支直接进损益
  - 会计视野页面科目表标"略", 62 个科目取自河北注协与上海财政局两处转载(逐条一致)
  - 会航 01/02 映射: 主营业务收入=运输+通用航空+机场服务; 成本同口径
  - 新增 A129: 62 科目、无成本类、特有科目名、会航 01/02 数字与格式分派
  - 验证: python scripts/sta_check.py 通过(A0-A129 共 130 项)
- feat[python]:接入 1993 邮电通信企业会计制度
  - 科目表 liangze_1993_post.yaml: 财会字〔1993〕13号 63 个科目
  - 邮电用"收支差额/收支差额分配"(321/322)代替"本年利润/利润分配", 结账按名称回退
  - 邮电特有: 营业款结算(116)、附属生产(134)、集邮商品(136)、特准储备物资/基金、
    应交/所属上交收支差额(224/225)
  - 会邮 01/02 映射
  - 新增 A130: 63 科目、收支差额结转后余额、损益清零、会邮 01/02 数字与格式分派
  - 验证: python scripts/sta_check.py 通过(A0-A130 共 131 项)
- feat[python]:接入 1993 金融企业会计制度(银行业)
  - 科目表 liangze_1993_bank.yaml: 财会字〔1993〕11号 第三章银行业 72 个科目
  - 银行特有: 存放央行/同业/联行款项、拆放同业、各类贷款与呆帐准备、活期/定期/储蓄/财政性存款、
    向中央银行借款、应解汇款、外汇买卖
  - 会金 01/02 映射: 存贷款分列列示, 利息收支/往来收支分开
  - 第四章金融性公司 82 个科目是另一套, 尚未接入(DESIGN 已记)
  - 新增 A131: 72 科目、六个特有科目名、会金 01/02 数字与格式分派
  - 验证: python scripts/sta_check.py 通过(A0-A131 共 132 项)
- feat[python]:金融性公司单独成口径, 不与银行合并
  - 科目表 liangze_1993_nonbank.yaml: 财会字〔1993〕11号 第四章 82 个科目
  - 与银行是两套: 103 银行是贵金属、金融性公司是应收帐款; 银行有联行存放, 金融性公司有信托/委托/证券承销/租赁
  - 各占一个 industry 键、各一份 COA 与报表映射; A132 钉住"同码不同义"与格式互不覆盖
  - DESIGN 写明金融机构不合并成一个大类的原因(科目、报表、监管核查口径都不同)
  - 新增 A132: 82 科目、六个特有科目名、银行口径未被覆盖、会金 01/02 数字
  - 验证: python scripts/sta_check.py 通过(A0-A132 共 133 项)
- feat[python]:外商投资按"参照行业 + 三金叠加"接入
  - 制度第70条明确不设行业科目表: 参照行业会计科目, 分类顺序编号也参照
  - 新增 overlays/foreign_invested.yaml: 储备基金(314)/企业发展基金(315)/职工奖励及福利基金(215)
  - Ledger 增 foreign_invested 开关, coa() 在行业科目上叠加三金; 不占 industry 键
  - 报表映射改为"科目不存在则整行不列示", 普通账套不会多出 0.00 行
  - 新增 A133: 三金分别列项、普通账套不受影响、把"外商投资"当行业取表必须报错
  - 归档全文(909 行), 13 个行业会计制度至此全部归档
  - 验证: python scripts/sta_check.py 通过(A0-A133 共 134 项)
- test[python]:校验行业映射完整性并整理待办
  - 新增 A134: 12 个行业的报表映射不得引用不存在的科目, 资产负债权益科目必须都有落点
  - 允许引用叠加科目(外商投资三金), 缺报表格式的行业(交通运输)由 A125 单独钉住
  - 重写 DESIGN §9: 记下"科目名称作唯一事实标准、编码只是映射"的设计方向与三个待解问题
  - 待办补真实汇率快照与 2001 年后金融/保险/证券制度
  - 验证: python scripts/sta_check.py 通过(A0-A134 共 135 项)
- feat[python]:补 2001 企业会计制度报表格式
  - 新增 balance_2001.yaml: 会企 01 表行项目, 覆盖 2001-01-01~2006-12-31
  - 利润表映射补 其他业务收入/支出、补贴收入, 与会企 02 对齐
  - fmt_2001 起始日从 2006-01-01 前移到 2001-01-01, 2001-2005 不再出平铺报表
  - 新增 A135: 2003 年账套命中 2001 格式, 会企 01/02 数字与平衡
  - DESIGN 待办移除已完成的"2001-2005 报表格式"
  - 验证: python scripts/sta_check.py 通过(A0-A135 共 136 项)
- docs[multi]:明确不向 1955–1992 再扩
  - 从待办移除 1955–1992 一条, 改在"范围"里写明不做的两条理由
    没有账簿需要重放; 增减记账与工商统一税无法映射到现在的借贷记账与增值税
  - 往前只到 1993 的理由: 制度原文可得, 且与 2001 制度直接衔接
- feat[python]:1993→2001 科目迁移按行业显式映射
  - 新增 data/coa/migrations/liangze_1993_to_2001.yaml: 工业 50 个科目对应
  - migrate() 先找(旧制度,新制度,行业)的显式映射表, 找不到才退回科目 lineage
  - 缺表且旧科目仍有余额时拒绝, 不把旧科目静默留在新制度里
  - 新增 A136: 工业迁移后旧科目清零、新科目落位、凭证标注财会〔2000〕25 号、重复调用幂等
  - DESIGN 待办改为"其余行业的迁移表待补"
  - 验证: python scripts/sta_check.py 通过(A0-A136 共 137 项)
- fix[python]:按原文核对 2001 科目表并归档制度全文
  - 用 AEGIS 整校的 456 页原文 PDF 逐条比对: 一级科目 85 个, 数量一致
  - 删除本仓多出的 5504 营业费用(原文只有 5501), 报表映射与 2007 lineage 同步改到 5501
  - 补 1815 未确认融资费用; 修正科目表头"仅收录子集"的过期说明
  - 归档原文 PDF 与核对结论到 docs/finance/qiye_kuaiji_2001/
  - 记下两处有意保留的差异: 3101 简写、原文 1402 误排
  - 验证: python scripts/sta_check.py 通过(A0-A136 共 137 项)
- feat[python]:补齐 1993→2001 工业全表 60 科目迁移并登记行业特有科目
  - 迁移表改为逐科目携带源/目标名称与 strategy(merge/split/industry_ext/out_of_scope/unmappable),
    覆盖 1993 工业全表 60 个一级科目, 补上原先缺失的 11 个损益类科目
  - 新增 industry_specific_accounts.yaml: 民航 122 航材消耗件/123 高价周转件/134 机上供应品/
    204 国际票证结算/205 国内票证结算, 金融 112 信托贷款(out_of_scope)
  - migrate() 对 out_of_scope/unmappable 且仍有余额的科目直接拒绝, 不再就近硬塞
  - 修复 2001 科目表 56 个科目被误设 effective 2006-01-01~2006-12-31 的问题:
    该区间导致 2001-2005 只解析出 29 个科目, 现按制度区间全程生效
  - 新增 A137: 校验迁移表覆盖完整、源/目标名称与科目表一致、目标科目在切换日生效,
    以及行业特有表内部一致; 全量自检 138 项
  - 验证: python -m labs.sta.validate 138 项全绿; A137 用三处故意破坏做过负向验证
- docs[multi]:归档民航企业会计核算办法并按原文定版行业科目归宿
  - 新增 docs/finance/minhang_2003/: 通知与附件原件、11 个补充科目摘录、与 1993 民航科目的对应表
  - 附件 .doc 只含总说明 + 1215/1216 使用说明, 在 1216 账务处理中途截断; 票证结算与民航基金两节
    取自维基文库转载并标注待原文复核
  - industry_specific_accounts.yaml 按原文改判: 122→1215、123→1216、204→2128、205→2126、
    新增 224→2173; 票证结算与民航基金由 merge 改为 industry_ext —— 2003 办法专设科目,
    并入应付账款/其他应交款会把待结算票款与一般应付款混在一起
  - 134 机上供应品保留 merge→1231: 2003 办法未为它设科目
  - 两个 README 补充制度替代关系: 1993 民航制度 2003-01-01 起不再执行
  - 验证: python -m labs.sta.validate 138 项全绿, A137 校验行业表名称与目标科目一致
- docs[multi]:归档金融企业会计制度全文并确认其不设会计科目表
  - 新增 docs/finance/jinrong_2001/: 财会〔2001〕49 号全文(15 章 164 条, 财政部文告 2002 年第 5 期转录)
    与 README; 施行 2002-01-01 限上市金融企业, 2011-02-21 废止
  - 核对结论: 正文不含会计科目表与报表格式, 科目由金融企业自设(第 157 条), 因此
    "1993 三位码 → 2001 四位码"在 49 号口径下没有官方映射; 网上流传的四位表
    (1001 库存现金/2011 吸收存款/6011 利息收入/6601 业务及管理费)属 2006 年企业会计准则应用指南
  - 信托贷款条目的目标改为引用第 159 条: 短期/长期信托贷款是信托资产运用的类别名称, 不是科目编号
  - 银行与金融性公司两个行业的 1993→2001 迁移表不做, 理由写入 README
  - 验证: python -m labs.sta.validate 138 项全绿
- docs[multi]:出 1993 金融→49 号条文项目对照并加 A138 回原文校验
  - 新增 docs/finance/jinrong_2001/mapping_1993_to_49_items.yaml: 1993 银行 72 科目 + 金融性公司
    82 科目逐条落到财会〔2001〕49 号的条文项目/核算类别, 不出现任何 4 位科目码
  - 三类策略: itemize(条文明确列举) / category_only(只给类别名, 科目企业自设) / no_item(无对应列举)
  - 新增 A138: 逐条回原文核对 clause 存在且 item 是该条字面词, 同时强制两行业科目全覆盖、
    禁止 4 位码混入、no_item 必须写明理由; 故意改错两处做过负向验证
  - README 补两代制度的定科目权对照: 1993 第六条先给法定科目表再容许增减, 49 号第 157 条只给口径
  - 验证: python -m labs.sta.validate 139 项全绿
- feat[python]:为民航 2003 办法建制度并按基表继承科目表
  - regimes.yaml 新增 minhang_2003(行业民航, 2003-01-01~2006-12-31), 不复制 85 行基表
  - contracts.Regime 增加 coa_base: 继承基表科目并按本制度区间重设生效期, 补充科目与基表重码直接报错
  - 新增 coa/minhang_2003_supplement.yaml: 财会〔2003〕18 号增设的 1215 航材消耗件、
    1216 高价周转件、2126 国内票证结算、2128 国际票证结算、2173 应交民航基础设施建设基金、
    5403 民航基础设施建设基金; 科目数 85 → 91
  - 新增 A139: 基表科目不丢不改名、六个增设科目与办法原文一致、无重码、区间正确
  - 行业特有表里民航五条目标挂上 regime: minhang_2003, 由 A137 连带校验名称
  - A134 跳过带 coa_base 的行业制度: 民航企 01–22 未录入, 会企 01/02 没有新科目的行
  - 2001-01-01~2002-12-31 民航按通用企业会计制度解析
  - 验证: python -m labs.sta.validate 140 项全绿
- feat[python]:补民航 2003 会企 01/02 报表格式并归档办法全文
  - 归档财会〔2003〕18 号全文(约 6 万字): 六个增设科目、会企 01/02 民航版格式与编制说明、
    民航企 01–22 报表目录; 通知页那份附件只到 1216 科目, 不再以它为准
  - 新增 balance_2003_aviation.yaml / income_2003_aviation.yaml: 负债侧在应交税金之后单列
    国际票证结算(76)、国内票证结算(77)、应交民航基础设施建设基金(78), 存货含航材消耗件与高价周转件,
    利润表在主营业务税金及附加之后增加"转作民航基础设施建设基金"(6)
  - formats.yaml 增加 fmt_2003_aviation(行业民航, 2003-01-01~2006-12-31)
  - 修复报表格式解析: 行业专用格式原先排在通用格式之后, 民航 2003 会解析成 fmt_2001;
    现与制度解析同一口径, 精确行业优先
  - A134 重新覆盖民航; A139 增加三处报表差异校验(三行负债、存货含航材、基金减项)
  - 验证: 140 项全绿; 民航账套冒烟(购航材、计提基金)资产负债表与利润表出数正确
- fix[python]:委托贷款改按长期列示并把列示口径缺口记成 TODO
  - balance_2001.yaml: 1431 委托贷款从短期投资改列长期债权投资 —— 会企 01 编制说明按 1 年期限分列,
    账簿只有科目余额分不出期限, 整体按长期列示, 表内留 T1 标记
  - 1815 未确认融资费用并入长期应付款按净额列示(会企 01 未单列该项目), 表内留 T2 标记
  - balance_2003_aviation.yaml 同口径, 表头"与通用表的差异"从三处改为两处
  - DESIGN §9 重写迁移映射条目: 民航目标制度已建但迁移表未给, 银行/金融性公司明确不做科目级迁移;
    新增 T1 到期期限重分类、T2 未确认融资费用列示、T3 民航企 01–22、T4 民航 2001–2002 归属、
    T5 金融报表格式, 每项写明找到依据后按编号调整的位置
  - 验证: 140 项全绿
- feat[python]:补商品流通 1993→2001 科目级迁移并记录各行业 2003 核算办法边界
  - migrations/liangze_1993_to_2001.yaml 增加商品流通块: 65 个一级科目全表覆盖,
    商品削价准备→存货跌价准备、加工商品→委托加工物资、出租商品/特准储备物资并入库存商品、
    经营费用→营业费用、汇兑损益→财务费用等, 逐条带 note
  - A137 自动校验通过: 源/目标名称与两张科目表逐字一致、目标科目在 2001-01-01 生效、无遗漏
  - 冒烟: 商品流通账套 2001-01-01 切换, 库存商品 30000 落到 1243, 旧科目清零
  - DESIGN §9 记录 T6: 施工有财会〔2003〕27 号办法(增设周转材料 1233、临时设施、工程结算、
    工程施工、机械作业等 7 个科目), 房地产/交通/铁路/农业/外经/邮电需逐个确认后再决定目标端,
    在此之前不给这些行业的科目级迁移表
  - 验证: 140 项全绿
- feat[python]:按财会〔2003〕27 号建施工 2004 制度并归档办法原件
  - 新增 shigong_2004(行业施工, 2004-01-01~2006-12-31), 以 qiye_kuaiji_2001 为基表,
    增设 1233 周转材料、1506 临时设施、1507 临时设施摊销、1702 临时设施清理、
    2123 工程结算、4104 工程施工、4110 机械作业, 科目数 85 → 92
  - A139 从只查民航改为按表检查各行业办法的科目继承: 基表不丢不改名、增设科目与原文一致、无重码
  - 归档 docs/finance/shigong_2004/: 财政部会计司附件原件与 7 个增设科目的说明;
    该附件不含"三、会计报表", 施工版报表格式记入 T7
  - A134 的跳过条件收紧为"基表继承且解析到通用格式": 民航已有行业格式照常检查, 施工等表补上再纳入
  - DESIGN §9 更新 T6 并新增 T7
  - 验证: 140 项全绿
- fix[python]:拦住跨制度切换时没有去处的旧科目余额
  - migrate(): 无显式迁移表时, 先扫账上所有凭证科目, 凡在新制度科目表里没有对应且仍有余额的,
    直接拒绝并列出科目码 —— 原先只查"上一条制度"的科目表, 中间那次切换没做的账套会一路
    静默通过, 余额留在账上却不在任何报表里
  - 同一处补上基表继承的恒等切换: new.coa_base == 旧制度 时余额原样结转, 不生成重分类凭证
    (企业会计制度 → 民航 2003 / 施工 2004 都是只增设科目)
  - 新增 A140: 施工 1993 直切 2004、民航 1993 直切 2003 都必须被拦下; 企业会计制度切民航 2003
    必须放行且不出凭证
  - DESIGN §9 新增 T8 自设科目: 行业办法允许企业自设的科目(拨付所属资金/内部往来等)没有容器,
    施工跨 2001 这一段因此走不通, 在 T8 落地前不给施工的科目级迁移表; T7 施工报表格式保留
  - 验证: 141 项全绿
- feat[python]:支持企业自设科目并按 parent 归并报表
  - ledger.py 新增 ExtensionAccount 与 Ledger.extend(code, name, parent, category, direction):
    自设科目接在科目表末尾, 有名字、类别、方向, 没有国家编码
  - reports._mapped_balance: 自设科目按登记的 parent 归并到法定科目, 不再单列成"其他-"行
  - period.migrate: 自设科目原样结转, 既不参与重分类, 也不计入搁浅余额拦截
  - 新增 A141: 自设科目进得了科目表、报表归并到 parent、换制度不出凭证且余额保留
  - DESIGN §9 T8 标记为已实现, 同时记下仍缺的一环: 跨制度后自设科目要不要改挂新设法定科目
    (施工临时设施 2001-2003 挂 1501, 2004 后应改挂 1506), 引擎只做原样结转
  - 验证: 142 项全绿
- feat[python]:补施工 1993→2001 迁移, 施工特有科目走自设科目承接
  - migrations 增加施工块: 65 个一级科目全覆盖, 其中 8 个走 extension(内部往来、周转材料、
    拨付所属资金、临时设施、临时设施摊销、上级拨入资金、工程施工、机械作业), 各带 parent 建议
    (1133/1231/1133/1501/1502/3101/4101/4101) 与 2004 年改挂目标
  - period._STRATEGIES 增加 extension: 无 target_code 但不算 unmappable, 账套登记后原样结转
  - 新增 A142: 登记自设科目的施工账套 1993→2001 切换后, 临时设施与工程施工余额原样保留、
    法定科目照常搬迁; 未登记时直接拒绝, 不会硬塞进固定资产
  - shigong_2004/README 补账套登记示例; DESIGN §9 更新已接行业清单
  - 验证: 143 项全绿
- feat[python]:补民航 1993→2001 迁移并打通到 2003 办法的两段切换
  - migrations 增加民航块: 62 个一级科目全覆盖; 航材消耗件、高价周转件、国际/国内票证结算、
    应交民航基础设施建设基金 5 个走 extension, parent 分别为 1211/1231/2121/2121/2176,
    note 写明 2003 年改挂 1215/1216/2128/2126/2173
  - 同一账套连穿两次切换: 2001 年到企业会计制度时法定科目搬迁、自设科目保留;
    2003 年到 minhang_2003 时按基表继承恒等放行, 不再生成凭证
  - 新增 A143: 校验两段切换的余额走向与报表归并(航材并入存货、票证结算并入应付账款)
  - industry_specific_accounts.yaml 收缩为民航/施工之外的例外(金融 out_of_scope),
    民航与施工的行业科目改由迁移表登记, 避免同一科目两处给答案
  - DESIGN §9 更新已接行业清单
  - 验证: 144 项全绿
- feat[python]:按财会〔2004〕4 号建铁路 2004 制度并补行业办法调研结论
  - 新增 tielu_2004(行业铁路, 2004-01-01~2006-12-31), 以 qiye_kuaiji_2001 为基表, 增设
    1453 拨付所属投资、1902 特准储备物资、2178 应交铁路建设基金、2185 运输进款结算、
    2236 内部往来、2332 特准储备资金、3102 上级拨入投资、5103 完成工作清算, 科目数 85 → 93
  - A139 的行业办法清单增加铁路; 归档 docs/finance/tielu_2004/
  - DESIGN §9 T6 补调研结论: 铁路/施工/民航已落; 农业财会〔2004〕5 号(2005-01-01,
    生物资产和农产品 + 社会性收支)已确认存在但未落; 房地产/交通/外经/邮电待确认
  - 验证: 144 项全绿
- feat[python]:补房地产 1993→2001 迁移, 开发类科目走自设科目
  - migrations 增加房地产块: 61 个一级科目全覆盖; 开发成本、开发产品、出租开发产品、周转房、
    开发间接费用 5 个走 extension, parent 分别为 4101/1243/1243/1243/4105
  - 依据: 房地产没有 2003 年前后的专门核算办法, 财会〔2004〕3 号 解答(四)只规范出租开发产品,
    其余由企业在企业会计制度上自行增设; 该判断写进迁移表文件头
  - DESIGN §9 T6 补调研: 邮电对应《电信企业会计核算办法》财会〔2002〕17 号(2003-01-01, 5 个增设科目),
    农业财会〔2004〕5 号仍待落; 交通、外经待确认
  - 冒烟: 房地产账套 2001-01-01 切换, 开发成本 40000 原样保留, 银行存款 60000 落到 1002
  - 验证: 144 项全绿
- feat[python]:补铁路 1993→2001 迁移, 铁路口径科目走自设科目
  - migrations 增加铁路块: 66 个一级科目全覆盖; 拨付所属投资、特准储备物资、上下级往来、
    运输收入往来、特准储备资金、上级拨入投资、铁路建设基金、所属上交利润、完成工作清算
    9 个走 extension, parent 与 2004 年改挂目标逐条写在 note 里
  - 铁路建设基金(权益类)在 2004 办法里没有对应科目——办法只有 2178 应交铁路建设基金(负债),
    性质不同, 保留自设并在 note 说明
  - 冒烟: 铁路账套 1993→2001 生成 8 行迁移凭证, 运输支出 30000 落到 5401;
    2004 切到 tielu_2004 恒等放行, 完成工作清算与上下级往来原样保留
  - DESIGN §9 更新已接行业清单
  - 验证: 144 项全绿
- feat[python]:按财会〔2002〕17 号建电信 2003 制度
  - 新增 dianxin_2003(行业邮电, 2003-01-01~2006-12-31), 以 qiye_kuaiji_2001 为基表,
    增设 1132 营业款结算、1212 库存材料、1245 出租商品、1902 特准储备物资、5403 共同费用,
    科目数 85 → 90
  - A139 的行业办法清单增加电信; 归档 docs/finance/dianxin_2003/
  - 记录一处同码不同义: 5403 在民航 2003 办法里是"民航基础设施建设基金", 两套制度各自编号
  - DESIGN §9 T6 更新: 邮电已落, 只剩农业财会〔2004〕5 号待做
  - 验证: 144 项全绿
- feat[python]:补邮电 1993→2001 迁移, 收支差额改按利润核算
  - migrations 增加邮电块: 63 个一级科目全覆盖; 321 收支差额 → 3131 本年利润、322 收支差额分配
    → 3141 利润分配, 对应 2003 年电信办法「收支差额核算改为利润核算」
  - 营业款结算、拨付所属资金、特准储备物资、应交/所属上交收支差额、特准储备基金、上级拨入资金、
    共同费用 8 个走 extension, parent 与 2003 年改挂目标逐条写在 note 里
  - 冒烟: 邮电账套 1993→2001 生成 6 行迁移凭证, 营业款结算与共同费用原样保留;
    2003 切到 dianxin_2003 恒等放行
  - DESIGN §9 更新: 只剩农业、交通、外经
  - 验证: 144 项全绿
- feat[python]:按财会〔2004〕5 号建农业 2005 制度并记录附件重码
  - 新增 nongye_2005(行业农业, 2005-01-01~2006-12-31), 以 qiye_kuaiji_2001 为基表, 科目数 85 → 100,
    并入附件1 生物资产和农产品的 15 个科目: 1135 应收家庭农场款、1246 农产品、1247 幼畜及育肥畜、
    1504 生产性生物资产、1506 生物资产累计折旧、1508 成熟生产性生物资产减值准备、
    1607/1608 生物性在建工程及减值、1821/1822 消耗性林木资产及跌价、1905 公益林、
    2183/2221 家庭农场往来、3151 公益林基金、4102 农业生产成本
  - 发现并记录原文冲突(T9): 附件2 的 1508 社会性固定资产与附件1 的 1508 成熟生产性生物资产减值准备
    同号, 会计视野与维基文库两处转载一致; 附件2 的 4 个科目暂不并入, 待确认后补齐
  - A139 的行业办法清单增加农业; 归档 docs/finance/nongye_2005/
  - 验证: 144 项全绿
- feat[python]:补农业 1993→2001 迁移, 家庭农场往来走自设科目
  - migrations 增加农业块: 68 个一级科目全覆盖; 应收家庭农场款、内部往来、幼畜及育肥畜、
    应付家庭农场款、待转家庭农场上交款 5 个走 extension, parent 与 2005 年改挂目标写在 note 里
  - 401 农业生产成本 → 4101 生产成本, note 标明 2005 年起应改挂 4102;
    411/421/431/441 四个成本类一并归 4101
  - 冒烟: 农业账套 1993→2001 生成 8 行迁移凭证; 2005 切到 nongye_2005 恒等放行,
    家庭农场往来与幼畜原样保留, 农业生产成本留在 4101
  - DESIGN §9 更新: 只剩交通 67、外经 68
  - 验证: 144 项全绿
- feat[python]:补交通、外经、旅游饮食服务迁移, 13 个行业定性完毕
  - 交通运输 67: 运输/装卸/堆存/代理/港务管理五对收支并入 5101/5401(业务类别靠明细),
    营运间接费用 → 4105, 船舶与集装箱费用 → 4101
  - 对外经济合作 68: 内部往来走 extension; 递延营业收入 → 2131 预收账款、递延营业成本按完工
    百分比并回 5401; 清算费用与清算损失标 out_of_scope(清算会计不在企业会计制度范围内)
  - 旅游饮食服务 47: 没有行业特有科目, 全部是通用科目改名或归并
  - A136 的负向用例从交通运输改为银行: 交通已有迁移表, 而银行按 49 号不做科目级迁移
  - 迁移表现有 11 块、692 个科目; DESIGN §9 记录 13 个行业的最终定性
  - 验证: 144 项全绿
- docs[multi]:补财务资料索引与制度时间轴, 并记录会企 01/02 格式核对结论
  - docs/finance/README.md 补齐 6 个缺失目录条目(金融 2001、民航/施工/铁路/电信/农业办法),
    增加制度时间轴: 两则两制 → 企业会计制度 → 各行业核算办法 → CAS, 金融另走 49 号线
  - qiye_kuaiji_2001/README.md 增加会企 01/02 格式核对: 按 PDF 第 192–193 页逐行比对,
    列出固定资产三行合一、已归还投资并入实收资本、一年内到期项目未单列、待处理财产损溢多一行
    等六处差异, 全部标注为有意简化而非漏配
  - 验证: 144 项全绿(本次只改文档)
- fix[python]:委托贷款改回短期投资口径, A134 改为显式待补名单
  - 1431 委托贷款从长期债权投资改回短期投资: 制度正文「委托贷款应视同短期投资进行核算」,
    会企 01 编制说明(第 202/203 页)才按到期日分列; 账簿没有到期日, 按正文口径整体列示(T1 仍未解)
  - T2 结案: 第 204 页第 39 项明确「长期应付款」项目按减去未确认融资费用后的金额填列,
    与 balance_2001.yaml 把 2321/1815 同列一行的净额口径一致
  - 2001 报表核对表补两行: 委托贷款列短期投资、其他流动资产/其他长期资产无余额可兜底
  - A134 不再按"有没有 coa_base"静默跳过, 改为显式 _REPORT_PENDING 名单: 新加行业制度若忘配
    报表格式会直接报错; 负向验证把 tielu_2004 移出名单后报出 7 个未映射科目
  - 验证: 144 项全绿
- docs[multi]:T3 民航专表记录真实卡点——缺的是明细维度不是原文
  - 民航企 01 是「项目 × 航线」矩阵(国内/国际/香港/澳门航线、通用航空、机场服务六栏),
    靠 5101/5401 的航线明细出数; 账套模型只有科目余额, 没有航线与机型维度, 录了表样也出不了数
  - 表结构与编制说明已在 minhang_2003_18_fulltext.md 里, 原文不是缺口
  - 与 T1 的到期日同属"缺账套侧维度"这一类, 落地前先解决维度模型
  - 验证: 144 项全绿(本次只改文档)
- feat[python]:按到期日拆分委托贷款, 落实资产侧期限重分类
  - Line.aux 支持"到期日=YYYY-MM-DD"标签; Ledger.maturity_split 把科目余额拆成 1 年内与超过 1 年,
    没标到期日的按制度正文"委托贷款应视同短期投资进行核算"整体算短期
  - 报表行可声明 maturity_long_to: 短期投资行的超过 1 年部分自动挪到长期债权投资,
    未标到期日时行为不变(不影响既有报表)
  - Ledger.balance_by(account, dim) 提供通用维度汇总, 供后续航线/机型等 T3 维度使用
  - 新增 A144: 短期 5000(2006-12-31 到期) + 未标 2000 进短期投资 7000,
    长期 10000(2009 到期) 进长期债权投资
  - DESIGN §9 T1 改为"资产侧已实现", 记下负债侧一年内到期部分仍未做
  - 验证: 145 项全绿
- fix[python]:到期口径改为 12 个月, 满 12 个月的算短期
  - maturity_split 的期限从 as_of+365 天改成按日历加 12 个月: 官方口径的"1 年"就是 12 个月,
    365 天在闰年会差一天
  - 新增 _add_months: 月末溢出退到当月最后一天(2 月 29 日 → 次年 2 月 28 日, 1 月 31 日 → 次年 1 月 31 日)
  - A144 增加边界用例: 2006-06-30 起算, 到期日 2007-06-30 正好满 12 个月, 计入短期投资
  - 报表注释与 DESIGN T1 的措辞统一为 12 个月
  - 验证: 145 项全绿
- feat[python]:负债侧与长期债权投资也按 12 个月转列, 期限重分类收口
  - 报表行新增 maturity_short_to: 长期借款/应付债券/长期应付款的 12 个月内到期部分转到
    "一年内到期的长期负债", 长期债权投资的同期部分转到"一年内到期的长期债权投资"
  - _mapped_balance 把两段逻辑合成按 section 处理, 资产取正、负债取反, 方向不再各写一套
  - 两张表补上"一年内到期的长期债权投资/长期负债"行(会企 01 第 21、86 行)
  - A144 增加 1402 用例: 长期债权投资 = 1431 长期 10000 + 1402 长期 6000 = 16000;
    A145 覆盖负债侧: 长期借款 70000、一年内到期的长期负债 40000(含未标到期日 10000)
  - DESIGN §9 T1 标记为已实现, 2001 报表核对表同步
  - 验证: 146 项全绿
- feat[python]:按受托人与委托人区分委托业务, 行业特有表并入条文对照
  - 口径写入 DESIGN §11: 受托人(1993/2001 金融企业)的委托贷款、委托投资、委托存款、信托存款
    是代理/信托业务, 不列自营投资; 委托人(2001 企业会计制度下的一般企业)才设 1431,
    核算视同短期投资、列报按 12 个月拆到短期/长期。同一笔钱两套表不能互相映射
  - mapping_1993_to_49_items.yaml 的 112/116/117/213 四条 note 补上"受托人维度"与业务性质
  - 删除 industry_specific_accounts.yaml: 民航、施工的行业科目已由迁移表的 extension 承接,
    金融的由条文对照表承接, 再留一份登记就是第三个事实源; A137 相应的校验段与 linked 变量一并移除
  - 三处 README 里的旧引用改成迁移表/条文对照表
  - 验证: 146 项全绿
- fix[python]:把委托贷款的出处钉到条文, 并给条文对照加受托人角色
  - A138 的 116 委托贷款改引第十三条(三): 归档原文里"自营贷款与委托贷款分别核算"只在第十三条,
    第十二条只分短/中/长期贷款; 起草时按"第十二条(三)"引用被 A138 当场拦住, 说明回原文核对有效
  - 112/116/117/213 增加 role: trustee 字段, A138 校验取值只能是 trustee / principal,
    受托人与委托人的区分从注释变成机器可查的字段, 不再另建一张 agency 表
  - binding note 补上"只收手续费、不得代垫资金、风险由委托人承担"
  - 「委托贷款应视同短期投资进行核算」统一标注为财会〔2000〕25 号第十六条(委托人口径),
    49 号里没有这句话; DESIGN §11 同时记下第四十八条与"不承担风险的委托贷款不计提损失准备"
  - jinrong_2001/README 增加「委托贷款：49 号只定义、不给科目」一节
  - 验证: 146 项全绿
- feat[python]:代理类科目标 role 并加"列举项≠业务定性"校验
  - mapping_1993_to_49_items.yaml 给 122/123/124/125/212/221/222/223/224 补 role: trustee,
    note 写明代理业务性质与配对关系(122↔221、123↔222、124↔223、125↔224)
  - A138 新增规则: role 为 trustee 且引第十一条或第六十三条(报表项目列举)时, note 必须写明
    "代理"性质 —— 这两条是列举不是定性, 光引用会把代理业务当成自营资产/负债;
    负向验证去掉 note 里的"代理"二字, A138 立即报错
  - 新增 docs/finance/jinrong_2001/trustee_accounts_1993_financial.md: 13 个受托类科目逐条标
    49 号能给什么(条文/列举项/无), 225 卖出回购证券款标注为自营不属受托;
    人类说明进 md, YAML 只留机器字段, 不建第三张表
  - 验证: 146 项全绿
- fix[python]:修好条文表里被半角逗号截断的 21 条 note, 并补 117/127 的处理
  - mapping_1993_to_49_items.yaml 的 flow 映射里写了半角 ", ", YAML 把它当成新的键值对,
    21 条 note 在逗号处被静默截断(包括刚加的受托人说明); 现在全部改成全角逗号并复查解析结果
  - 117 委托投资: note 补全"委托人出资、风险收益归委托人、不并入自营投资", 保留 no_item
    (49 号没有委托投资条文, 与 124/125 同性质)
  - 127 存出证券: role 标 principal_or_custody —— 券/权利既不是钱(清算备付金)也不是担保(存出保证金),
    可能与自营头寸或代客保管都有关, 不硬归 trustee
  - A138 三条新规则: role 扩到 trustee/principal/principal_or_custody; principal_or_custody 不得有目标;
    trustee 的 no_item 必须在 note 写明代理性质(213 据此补全)
  - trustee_accounts_1993_financial.md 补 127 与三层角色的说明
  - 验证: 146 项全绿
- docs[multi]:清理 DESIGN §9 里两处重复段落
  - 迁移条目末尾重复了一段"银行/金融性公司不做科目级迁移"，与条目正文重复
  - T6 末尾的"交通、外经仍待确认"与段首重复
  - 验证: 146 项全绿(仅文档)
- feat[python]:按农业办法的报表说明落地会企 01, A134 覆盖农业
  - 查了三个行业的报表部分: 农业有完整的「三、补充报表格式及编制说明」, 铁路只有章节标题
    (正文在标题处截断、附件区为空), 电信的转载根本没有报表章节
  - 新增 balance_2005_nongye.yaml + fmt_2005_nongye(行业农业, 2005-01-01~2006-12-31):
    生产性生物资产、生物资产累计折旧、成熟生产性生物资产减值准备、生物性在建工程、
    消耗性林木资产、公益林、公益林基金、农产品/幼畜及育肥畜/农业生产成本各按其位落行
  - 原文要求"应收家庭农场款减待转家庭农场上交款后列其他应收款", 引擎按科目类别定向,
    两个科目分列两侧并在文件末注明口径比原文粗一档
  - A134 的待补名单删掉 nongye_2005, 农业纳入常规检查
  - DESIGN §9 新增 T10 记录铁路/电信报表说明未取得; 三份行业 README 同步
  - 顺手清掉 balance_2001.yaml 里已过期的 T2"待复核"注释
  - 冒烟: 生产性生物资产 30000、折旧 -2000、存货 5000, 资产与负债权益合计均为 201000
  - 验证: 146 项全绿
- docs[multi]:新增原文缺口登记, 逐份说明缺在哪一节
  - docs/finance/source_gaps.md: 按"已有什么/缺什么/缺在哪/影响哪个 TODO"登记 5 份行业办法、
    金融 49 号、1993 三份不完整制度、4 份待补财务制度、未归档的保险证券办法
  - 判断标准写明: 页面上真实存在的文字才算有, 标题留下而正文截断的一律记为缺
  - 民航 18 号单列说明: 19 张专表齐全但来源是九段转载而非原件, 已见"贷币资金""天形资金"等错字
  - docs/finance/README.md 增加入口
  - 验证: 146 项全绿(仅文档)
- docs[multi]:补齐原文底稿与转换稿, 缺口登记移入 cas
  - docs/finance/source_gaps.md 移到 docs/finance/cas/source_gaps.md, 索引链接同步
  - 7 个资料目录的 README 统一增加「资料说明」: 来源 / 原文标题 / 原文件底稿 / 转换稿, 逐项写实
  - 补齐底稿: 铁路与电信的网页存档、农业两份 .doc 落到 raw/, 施工 .doc 移入 raw/;
    新增 tielu/dianxin/nongye(2)/shigong 五份转换稿, 并在转换稿里保留截断位置说明
  - 删除 README 中与「资料说明」重复的原文 URL 行, 避免两处各写一份
  - 文档解析工具链: pymupdf 1.28 / pdfplumber 0.11 已在用; 新装 opencv-python-headless 5.0、
    cn2num、pytesseract; PaddleOCR 与 MinerU 因 Python 3.15 没有 paddlepaddle/torch 轮子无法安装,
    Tesseract 缺系统级二进制, 结论与替代路径写进 docs/finance/README.md
  - 验证: 146 项全绿(仅文档改动)
- docs[multi]:把工具链说明改成实测结论, 去掉装不上的路径
  - 逐一实测 torch / onnxruntime / openvino / paddlepaddle 在 Python 3.15 下均无轮子,
    清华源与官方源结论一致; PaddleOCR、RapidOCR、EasyOCR 包本身能装但推理后端装不上
  - 卸载 pytesseract: 纯 Python 包装, 缺系统级 tesseract 二进制, 留着只会误导
  - 工具链表改成"已装且在用"的四项, 并写明扫描件暂不接入, 等后端出 3.15 轮子即可
  - 验证: 146 项全绿(仅文档)
- docs[multi]:国内会计资料统一收进 cas 目录
  - docs/finance 下 8 个制度目录(两则两制、企业会计制度 2001、金融 2001、民航/施工/铁路/电信/农业办法)
    全部移入 docs/finance/cas/, finance 本身不再按制度分目录
  - finance/README 索引改成两级: finance → cas → 各制度版本; cas/README 增加"历次制度版本"段
  - 同步路径: A138 读取 49 号原文的目录、5 份科目表补充文件的"依据"注释、DESIGN 与各 README 的引用
  - 验证: 146 项全绿
- feat[python]:补齐施工办法报表部分, 落地施工版会企 01
  - 原文: 江苏财经信息网完整版补齐「补充报表项目及编制说明」四条; 底稿 raw/jscj_6273.html,
    转换稿重写为 GBK 网页解码版(原先会计司 .doc 版到科目说明结束)
  - 新增 balance_2004_shigong.yaml + fmt_2004_shigong: 周转材料并入存货、临时设施单列
    (1506+1702−1507)、工程施工与工程结算按原文分列两侧; A134 的待补名单只剩铁路与电信
  - 修复一个真 bug: _mapped_balance 按类别分流时漏掉成本类, 生产成本/工程施工余额整块不进
    资产负债表, 导致资产合计与负债权益合计差出同额; 现在成本类按存货处理, 新增 A146 钉住
  - 更新施工 README、DESIGN T7(结案)、source_gaps 的施工行与优先级列表
  - 验证: 147 项全绿; 施工冒烟 存货 100000、预收账款 50000、临时设施 90000, 两侧均 551000
- docs[multi]:存档两个降级副本源, 施工办法有两处转载互校
  - 新增 docs/finance/cas/mirrors/: 江苏财经信息网行业会计、正保会计网校法规库两个入口页存档,
    写明编码(jscj 为 GBK、chinaacc 为 UTF-8)、路径特征与"只作副本、以财政部为准"的引用约定
  - 你给的示例页经核实就是《施工企业会计核算办法》财会〔2003〕27 号, 与 jscj 那份完全对应
    (同样含补充报表项目四条), 存为 chinaacc_shigong_27.html 作为互校副本
  - 施工 README 的资料说明补一行"副本互校"; cas/README 增加降级副本源入口
  - 验证: 147 项全绿(仅文档)
- docs[multi]:存档铁路办法的文告版, 确认第三节在四个来源里都止于标题
  - 新增底稿 raw/wengao2004_7_t20080519_20231.html(财政部文告 2004 年第 7 期)
  - 与政府信息公开页、会计视野法规库、常州财政局转载四处比对: 全部止于「三、补充会计科目表及
    报表披露说明」标题, 正文应是随文附件, 网页转载里没有; 这比"页面截断"的结论更准确
  - tielu README 的资料说明与缺口语述、source_gaps 的铁路行同步改写
  - 补回 T10: 上一轮用区间替换改 T7 时把它一起删掉了, 现在重新写入 DESIGN
  - 验证: 147 项全绿(仅文档)
- docs[multi]:用第二份官方附件确认农业 1508 重码属原文冲突
  - 存档财政部信息公开页与两份附件(11865.1.doc、11885.doc)到 nongye_2005/raw/
  - 与会计司那份逐字互证: 附件1 写「1508 成熟生产性生物资产减值准备」, 附件2 写「1508 社会性固定资产 /
    1509 社会性固定资产累计折旧」, 两份文件来源不同、体积不同、编号一致 —— 排除转载错误
  - nongye_2005 README、source_gaps、DESIGN T9 的结论从"两处转载一致"升级为"两份官方附件互证"
  - 附件2 的四个科目仍不并入, 等财政部对重码的处理口径
  - 验证: 147 项全绿(仅文档)
- docs[multi]:同步已补齐文件的 TODO 状态
  - 施工(T7)、农业(1508 重码)在 TODO 与缺口登记里标记为资料已齐: 施工补报表、农业补附件互证
  - T9 改写为"资料已齐, 缺的是口径": 两份附件全文都在仓里, 只剩财政部对重码的处理口径
  - T6 把交通/外经从"待确认"改成检索结论: 两轮未见专门办法, 按无办法处理, 假设写进迁移表文件头
  - 民航 README 修正专表数量: 目录编号到 22, 实际只发 01–16 与 20–22 共 19 张, 17–19 号原文没有
  - 施工 README 的改挂条目补上 T8 指向, 说明 T8 只解决"能挂"未解决"自动改挂"
  - 验证: 147 项全绿(仅文档)
- feat[python]:农业 1508 重码定论并并入社会性收支, 民航过渡期写成定论
  - 1508 成因查清: 附件1 用 1504/1506/1508 间隔取偶数, 附件2 用 1508/1509 连号成对,
    两套编号各自自洽, 是两个模块独立起草撞号, 不是单字排错
  - 5311 社会性收入、5611 社会性支出与附件1 无冲突, 并入 nongye_2005(85 → 102 科目);
    新增 income_2005_nongye.yaml 把两项列进利润表, 农口冒烟 8000/3000 正确
  - 1508/1509 不并入, 农垦企业按账套自设科目登记(1510/1511, parent=1501/1502), 写进 README 与 T9
  - T4 定论: 2001-2002 民航按企业会计制度执行、专用科目自设, 18 号是对实践的正式化;
    regimes.yaml 的 minhang_2003 上加过渡期注释, 区间不动
  - 验证: 147 项全绿
- docs[multi]:归档证监发〔2000〕76 号, T5 方向从"缺财政部附件"改为监管口径
  - 新增 docs/finance/cas/jinrong_2001/regulatory/: 第 4 号保险公司财务报表附注特别规定
    (证监发〔2000〕76 号) 的底稿与转换稿; 通篇是附注表样, 不含资产负债表/利润表主表
  - 该号第七条引用同系列第二号(商业银行), 据此确认系列结构: 第2号银行、第4号保险、第3号证券待核
  - T5 重写: 49 号本来就没有格式附件, 格式与披露在证监会编报规则; 第2/3号待补, 补到前金融两行业不出报表
  - source_gaps 与 jinrong README 同步; mirrors 补上中国 CFO 网这一源及其 GB2312/截断特征
  - 验证: 147 项全绿(仅文档)
- docs[multi]:补齐证监会编报规则第 2、6 号, T5 定论为"监管只管附注"
  - 归档第 2 号(商业银行财务报表附注)、第 6 号(证券公司财务报表附注)的底稿与转换稿,
    与第 4 号(保险)同属证监发〔2000〕76 号 2000-11-02 同批发布; 系列里第 1/5 号是招股说明书, 不属报表口径
  - 三份齐后 T5 定论: 监管只规定附注披露, 主表没有统一模板; 金融企业出报表只能沿用会企 01/02
    行次并按 49 号分类拆细
  - 如实记录第 2 号的缺陷: 三个转载(中国 CFO 网、法律快车、110 网)都只剩条款文字, 格式表样缺失
  - regulatory/README 重写为三份总表 + 各自内容 + 完整度; DESIGN T5 与 source_gaps 同步
  - 验证: 147 项全绿(仅文档)
- feat[python]:行业办法生效时按名称自动改挂自设科目
  - period._adopt_extensions: 切到 coa_base 制度时, 在本次新增的法定科目里按名称完全相同匹配
    账套自设科目, 命中则出「改挂」凭证把余额转过去; 对上多个同名科目时拒绝, 不猜
  - A142/A143 改为断言改挂结果: 施工临时设施 5000 → 1506、工程施工 3000 → 4104;
    民航航材 20000 → 1215、国际票证结算 −3000 → 2128(报表上单列"国际票证结算")
  - A142 的取数时点改成 2004-06-30, 否则历史时点上看到的是改挂前的余额
  - DESIGN T8 补齐"自动改挂已实现", 施工 README 的"需人工重新登记"改成实际行为
  - 验证: 147 项全绿
- docs[multi]:归档证监会年报准则第 2 号修订稿, 与金融附注规则分线存放
  - 新增 docs/finance/cas/regulatory/: 年报内容与格式准则第 2 号修订稿的 PDF 底稿与文本转换稿(63 页)
  - 归档说明写清版本: 修订稿, 施行后废止 2021 年修订版(证监会公告〔2021〕15 号); 修订稿自身发布日期文中未标
  - 该准则第七十条只列要披露哪几张表(比较式资产负债表/利润表/现金流量表/权益变动表+附注),
    附注格式再转引证监会的财务报告规定, 全文无"会企01"字样 —— 再次印证 T5 的结论
  - cas/README 增加"监管披露口径"段, 区分通用年报准则与分行业附注特别规定
  - 验证: 147 项全绿(仅文档)
- docs[multi]:归档民航统计报表制度, 补 T3 的维度枚举出处
  - 新增 minhang_2003/reference/: 《民航综合统计报表制度》(民航局制定、统计局批准, 2015-12, 132 页)
    的 PDF 底稿与文本转换稿
  - 如实定性: 这是统计报表制度(36 张统计表), 不是会计制度, 不含民航企 01–22 会计表样
  - 对 T3 的用处写清: 航线分国内/国际/香港/澳门、分机型、运输总周转量等指标名称有官方出处,
    设计维度模型时可直接采用; 但会计表样仍缺, 两者口径不同不能互相替代
  - DESIGN T3 与民航 README 同步
  - 验证: 147 项全绿(仅文档)
- docs[multi]:补齐民航 1993 制度全文, 62 个科目逐字核对一致
  - 上海市财政局那份是全文: 62 个科目表、会航 01/02/03 与两张附表、编制说明齐全;
    原文自己标注「会计科目使用说明(略)」, 该节仍缺
  - 与仓里摘要版(aviation_accounting_1993_12.md)逐字比对: 62 个科目编号与名称全部一致, 无差异
  - 新增 aviation_accounting_1993_12_fulltext.md + raw 底稿, 两则两制索引与 source_gaps 同步
  - DESIGN T3 补一条: 航线矩阵不是 2003 年才有, 1993 会航 02 表附表 2 就是按航线分栏的主营业务收支明细表
  - 验证: 147 项全绿(仅文档)
- docs[multi]:核对三个民航来源, 确认官方附件只到 1216 科目
  - 会计准则委员会通知页(站内标注来源会计司)已存档; 其附件与仓里的 notice_2003_18.doc
    MD5 完全一致(ae0096cd...), 可确认本仓那份是会计司原件镜像而非第三方改版
  - 但该附件只有总说明与 1215/1216, 22 张专表的表样仍只有卫税科技转载一个来源
  - 会计视野 mview/16198 经核对是 1993 年《运输(民用航空)企业会计制度》, 不是 2003 办法;
    维基文库那条抓取失败(HTTP 000), 本机访问不通
  - minhang README 资料说明与 source_gaps 的民航行同步改写
  - 验证: 147 项全绿(仅文档)
- docs[multi]:归档中国航空集团 2023 半年报样本, 记录其可用边界
  - 上交所债券公告的 69 页 PDF 存为 minhang_2003/reference/raw/, 附注部分转文本
  - 如实记录: 第 1–10 页四大主表全是扫描图片无文本层, 本仓无 OCR 引擎取不出行次;
    且执行 2023 年 CAS, 不能当 2003 年办法的报表格式依据
  - 定位: 只作行业列报惯例的旁证(航材、票证结算、航线补贴等附注口径)
  - 验证: 147 项全绿(仅文档)
- docs[multi]:补维基文库校对稿, 民航 19 张专表有两个独立来源
  - 直连 HTML 页仍超时, 改用 index.php?action=raw 取到 121 KB wikitext, 存为 raw 底稿
  - 转换后 66,495 字, 含会企 01/02 民航版、19 张民航企表与编制说明; 航线维度出现 114 次
  - 与卫税科技那份互校: 维基版是"货币资金""无形资产", 卫税版是"贷币资金""天形资产";
    两处错字在维基版不存在, 逐字引用改以维基版为准
  - minhang README 的转换稿与来源说明、source_gaps 的民航行同步
  - 验证: 147 项全绿(仅文档)
- docs[multi]:建民航专表清单, 把"17–19 缺失"改口为编号跳号
  - 新增 minhang_tables_inventory.md: 4 张通用表 + 19 张民航企专表, 逐表列填报主体/编报期/
    维度/建议取数科目; 开头写死"19 张, 最大编号 22, 17–19 从未发布"
  - 原文依据是 18 号文件表一的目录, 编制说明里"本三张表"(20/21/22)的说法也一并记下
  - T3 从"民航企 01–22 报表"重写为"民航专表的维度投影": 只需 03/12/20/22 四张的维度,
    一维靠 balance_by, 二维(航线×机型)还没有; 明确不留"补 17–19"的幽灵条目
  - minhang README 与 source_gaps 的表述同步
  - 验证: 147 项全绿(仅文档)
- docs[multi]:确认会计司三处路径指向同一份 45KB 残件
  - 会计司页(t20080522_33558)的附件 P020080522637095987855.doc 与本仓 notice_2003_18.doc
    MD5 完全一致(ae0096cd...), 与会计准则委员会页的附件也是同一份
  - 该附件不是"长文档": Word 元数据 1 页、923 字、5,266 字符, 只有总说明与 1215/1216,
    到 1216 账务处理就结束 —— 是会计司上传的残件, 不是下载截断
  - 存档会计司通知页, README 的资料说明与附件说明改写
  - 验证: 147 项全绿(仅文档)
- docs[multi]:补第三份民航全文来源, 三份互相校对
  - 汇报书法规库的转载存为 minhang_2003_18_huibaoshu.md + raw 底稿, 48,720 字
  - 三份在 6 个增设科目、19 张民航企表目录上完全一致; 汇报书与维基都没有"贷币资金""天形资产"错字
  - README 与 source_gaps 的引用规则改成"以两份一致的为准", 不再单点依赖维基
  - 验证: 147 项全绿(仅文档)
- feat[python]:维度汇总支持二维键, 落地民航企01 矩阵表
  - Ledger.balance_by 的 dim 参数接受维度名或维度元组: 一维返回 {值: 金额}, 二维返回 {(值1, 值2): 金额};
    缺任何一维标签的分录不计入, 不做"未分类"兜底
  - reports 增加 Matrix 类型与 minhang_01(): 民航企01 的 7 个财务行 × 6 个航线/业务栏,
    收入按贷方取正、成本费用按借方取正、营业利润逐列算, 不出合计(列间不可加)
  - A147 钉住一维/二维汇总, A148 钉住矩阵: 国内 80万收入-60万成本=20万利润, 国际 20-15=5万,
    没有明细的香港栏留空
  - 清单里民航企01 标为已实现, 03/12/20/22 的维度能力注明; DESIGN T3 同步
  - 验证: 149 项全绿
- docs[multi]:民航项目整体搁置, 重写 TODO 章节去掉重复段
  - DESIGN §9 开头标注"民航项目整体搁置(2026-10-21)", T3 改为搁置, 材料留在 minhang_2003/ 备查
  - §9 因前面几轮区间替换被写坏, 同一批条目重复 2–3 次(T1/T2/T8 各 3 处), 整段重写为一份
  - 民航专表清单头部同步"不做"状态
  - 验证: 149 项全绿(仅文档, 单独跑过)
- refactor[python]:删除民航专用的矩阵实现, 明确民航专表不属财务系统范围
  - 用户指出民航企 22 这类是航线经营成果分析(生产量/吨公里/飞行小时), 与财务报表无关, 公开年报也只披露通用财报
  - 删除 reports 里的 Matrix/MINHANG_* / minhang_01 与 A148: 它们是我今天为 T3 加的, 现在没有消费方
    且不属于财务系统范围; 通用的 Ledger.balance_by(含二维键) 保留
  - DESIGN §9 与民航专表清单改口: 19 张是行业管理/统计报表, 报行业主管部门, 不进对外财报
  - 验证: 148 项全绿
- feat[python]:恢复民航矩阵并实现民航企22 的表内公式
  - 你说得对: 民航企22 有收入、民航基金、税金、变动/固定成本、利润与单位水平, 是航线盈利分析(管理会计),
    不是纯统计表; 之前"不属财务系统"的判断收回
  - 恢复 Matrix / MINHANG_01_ROWS / minhang_01 与 A148, 新增 minhang_22_row(): 按原文栏号实现
    L28 收入净额、L46 贡献毛益、L47 毛益率、L64 利润与 L65–L94 各项单位水平, 分母为 0 给 0
  - A149 用一组数钉住: L28 169万、L46 79万、L64 29万、L93 16.11%, 另测分母为零
  - finance/README 按你的规则重写: 只讲本层直接包含的 README.md 与 cas/; 制度版本表、工具链、
    时间轴全部搬进 cas/README.md, 并修掉搬过去后多出来的 cas/ 前缀
  - DESIGN §9 与专表清单恢复"进行中", 写明还差跨表分摊模型
  - 验证: 150 项全绿
- feat[python]:实现民航企20 分航线、机型收入采集表
  - minhang_20(): 一行一个(航线, 机型), 12 栏照表样: 航线/国内国际/机型/运输收入合计/
    客运/行李/货运/邮件/民航基金/税金及附加/收入净额/起降费
  - 收入按 `运输类型=` 标签拆四栏, 基金与税金按(航线,机型)取, 起降费从 5401 按 `费用项=起降费`;
    净额 = 合计 − 基金 − 税金; 港澳按原文含在国际; 只出真实出现过的(航线,机型)组合
  - A150 用一组数钉住 12 栏, 含"四类收入合计=运输收入合计"的勾稽
  - 清单与 DESIGN T3 更新已实现范围
  - 验证: 151 项全绿
- feat[python]:实现民航企22 的成本分摊模型
  - allocate_by(total, weights): 按权重分摊, 分项之和严格等于原合计, 尾差落权重最大的项;
    权重全为零时不分摊(不平均分, 平均分等于编数据)
  - minhang_22_allocate(costs, volumes): 按原文权重把各成本费用表合计分到航线 —— 飞行小时费/航材/
    飞发日常修理/高价周转件/折旧/保险/租赁/训练按飞行小时, 航油按耗油量, 餐食按旅客人数,
    工资福利制服/其他直接/间接/管理/租机利息/其他财务/大修理/客舱服务按最大吨公里,
    行李货物赔偿按货邮行运量, 客运代理费按客运收入、货运代理费按货邮行收入; 起降费不参与分摊
  - A151 钉住: 三等分合计不变、零权重不分、工资 300 按 60:40 得 180/120、航油按耗油量 30/60
  - 清单更新已实现范围
  - 验证: 152 项全绿
- feat[python]:新增业务量容器, 民航22 的分摊权重有了来源
  - volumes.Volumes: 15 个业务量指标(班次/飞行小时/耗油量/旅客人数/最大吨公里等), 按(航线,机型)
    登记、按航线汇总; 业务量没有借贷方向, 不进分录, 否则破坏试算平衡
  - load_volumes() 从 YAML 读, 未知指标直接报错, 不静默忽略
  - minhang_22_allocate 的权重参数改成"权重名 → {航线: 数值}", 与 volumes.by_route() 直接对接;
    成本项到权重的映射照原文(飞行小时/耗油量/旅客人数/最大吨公里/收入比例)
  - A152 钉住: 按航线汇总、航线清单、未知指标报错、用业务量分摊工资 200 → 100/100
  - 清单与 DESIGN T3 更新
  - 验证: 153 项全绿
- feat[python]:民航企22 端到端跑通, 94 栏整表输出
  - minhang_22(book, ledger, volumes, costs, as_of): 20 表收入侧按航线跨机型汇总 + 业务量按航线汇总
    + 成本按原文权重分摊, 逐航线跑表内公式, 输出 L1–L94 全栏
  - 变动成本 = 起降费(直接取 20 表) + 九项分摊; 固定成本 = 十五项分摊; 列名用栏号, 与原文公式一致
  - A153 端到端钉住两条航线: 国内 L21 90万、净额 86.5万、变动 40.49万、固定 20万、利润 26.01万、
    吨公里收入 0.50; 国际 L21 22万、变动 23.51万、固定 10万、利润 −12.41万、吨公里收入 0.275
  - 清单里 22 表标为已实现, DESIGN T3 同步
  - 验证: 154 项全绿
- feat[python]:实现民航企03 运输成本表
  - minhang_03(): 24 个成本项 × 机型列, 末列"所有机型"为各机型之和; 成本项按 `机型=`+`费用项=`
    从 5401 取, 生产指标(飞行小时/周转量)来自 volumes.by_plane
  - 行次结构照原文: 1 运输成本 = 2 直接营运费 + 25 间接营运费; 4 空勤伙食/5 地勤伙食是 3 的
    "其中"项, 不重复计入; 29/30 单位成本 = 成本 ÷ 对应生产指标, 分母为零给 0
  - A154 钉住: 成本合计 65万 = 直接 52万 + 间接 13万, 每飞行小时成本 216.67、A320 200、
    每吨公里成本 0.270833
  - 清单与 DESIGN 更新
  - 验证: 155 项全绿
- feat[python]:实现民航企 07/08/09 三张费用表
  - 07 营业费用 50 行、08 管理费用 38 行、09 财务费用 13 行, 行次照原文逐行录入
  - 明细按 `费用项=` 标签从 5501/5502/5503 取; 合计取科目总账余额: 有费用没打标签时,
    "明细之和 ≠ 合计" 会直接暴露在表上, 比把差额摊进某一行诚实
  - 小计行与"其中"行按标签取, 不自动累加 —— 原文是"小计 + 其中"的层级, 自动累加会把其中项算两遍
  - A155 钉住: 07 合计含未打标签的 2000(37000)、工资行 30000、08 合计 40000、09 合计 70000 与租机利息 60000
  - 清单与 DESIGN 更新
  - 验证: 156 项全绿
- feat[python]:22 表成本项改为从 03/08/09 自动取数
  - 两套表叫法不同(03"飞机、发动机折旧费" = 22"飞发折旧"), 建显式对照 MINHANG_22_FROM_03,
    含正负系数: 工资按原文 = 行3 工资奖金 − 行6 飞行小时费
  - minhang_22_costs(three, eight, nine): 03 出 18 项成本, 08 出管理费用, 09 拆出租机利息与
    其他财务费用(合计 − 租机利息); 07 的代理费口径依赖"国内/国际×客/货×BSP/CASS"交叉, 不猜, 由调用方传
  - minhang_22 的 costs 改成可选, 不传就自动走这条链; tables 参数可传已算好的三张表免得重复计算
  - A156 钉住 8 个成本项的取数与工资的减法口径
  - 验证: 157 项全绿
- feat[python]:实现民航企 04 通用航空成本表与 06 机场服务费用表
  - 04 与 03 同构: 24 个成本项 × 机型列, 少了国际口径几行、多了作业准备费与作业赔偿费;
    单位成本按飞行小时(原文没有吨公里口径), 另有每飞行小时耗油量
  - 06 是 5401 里按 `业务=机场服务` 切出的一段, 27 行; 合计不含 2–4 三个"其中"行
  - A157 钉住: 04 成本 16万 = 直接 14万 + 间接 2万, 每飞行小时成本 160、耗油 200;
    06 合计 4万 = 工资 3万 + 保险 1万
  - 清单与 DESIGN 更新(04/06 标为已实现)
  - 验证: 158 项全绿
- feat[python]:实现民航企 05 间接营运费用明细表
  - 行按费用性质细分 21 项, 列是运输成本/通用航空成本/合计; 明细要求分录带 `业务=` 与 `费用项=` 两个标签
  - 22 行合计取明细之和, 4 个"其中"行不进合计; 与 03 行25、04 行23 的勾稽留给调用方核对
  - A158 钉住: 运输 25000、通用 8000(其中行 2000 未计入)、合计 33000, 福利费落在行5
  - 清单与 DESIGN 更新, 民航专表已实现 8 张
  - 验证: 159 项全绿
- fix[python]:清掉 2001 科目表核对中断留下的 57 条 verified:false, 未核实改为按制度分组
  - 起因: 用户问"101/102 这么普遍的科目为什么提示未核实"
  - 查明有两拨: 施工 1993 整表 65 条(官方附件缺失, 据两处转载互校, 属实);
    企业会计制度 2001 的 57 条 —— 前 27 条 true、后 57 条 false, 是核对做到一半留下的
  - 用脚本把 85 个科目名逐一回查 PDF 文本层, 全部命中, 清掉 57 条 false 并在表头写明核对方式
  - 未核实输出从逐条 554 行改成按制度分组, 现在 6 行, 能看出是整张表缺原件还是零散漏标
  - 验证: 159 项全绿
- fix[python]:用江苏财经的施工制度全文补齐科目表, 去掉 65 条 verified:false
  - 之前我只查了上海市财政局与厦大站点就断言"附件全是略", 实际没搜够 —— 江苏财经信息网的
    kjzd3.htm 有全文, 65 个科目齐全
  - 解析后与本仓逐条比对: 编号与名称 65/65 全一致, 无多无缺, 据此去掉 verified: false 并改表头来源
  - 该页只到科目表, 没有会施 01/02 报表格式, source_gaps 里未核实改为"报表格式仍缺"
  - 未核实契约从 212 条降到 143 条(只剩 CAS 科目表与 3 票种 1 税率)
  - 验证: 159 项全绿
- docs[multi]:补会计准则委员会的施工办法 wps 官方完整版
  - casc 页附件「施工企业会计核算办法.wps」(39 KB, UTF-16LE) 存为 raw 底稿并解码为 md
  - 它含总说明 + 7 个增设科目 + 补充报表项目及编制说明**六条**, 比会计司那份 .doc(只到科目说明)完整
  - 关键差异: 第(二)条 jscj 版漏了"减'工程结算'科目余额", 官方 wps 写全了 ——
    证实 balance_2004_shigong 把"已完工尚未结算款"按 工程施工 − 工程结算 处理是对的, 已在 YAML 注释注明出处
  - README 资料说明改为三来源(会计司 .doc / 会计司 .wps / 江苏财经), 以官方 wps 为准; source_gaps 同步
  - 验证: 159 项全绿(仅文档)
- feat[python]:实现民航企02 主营业务收入表
  - 55 行按收入类别展开: 运输(四航线×四类)、应扣基金、通用航空、机场服务、代理手续费、其他
  - 四条航线下的"客运收入"等同名项目靠标签前缀区分(国内航线/客运收入), 否则四段会互相串数
  - 小计自下而上累加, 行1 运输收入 = 行2 未扣基金的收入 − 行23 应扣基金(原文是相减关系)
  - A159 钉住: 国内 60万、未扣基金 68万、应扣 5万、运输 63万、通用 20万、机场 30万、合计 120万
  - 清单与 DESIGN 更新, 民航专表已实现 10 张
  - 验证: 160 项全绿
- feat[python]:加一套造数的民航演示账套, 十张表端到端可跑
  - data/demo/minhang_2004.yaml: 16 笔凭证(国内/国际两条航线、B737、收入/基金/税金/成本/三项费用)
    + 两条航线的业务量; 数字是造的, 科目与标签照真实业务结构摆
  - labs/sta/demo.py: 从 YAML 建账簿与业务量, tables() 一次算出 02/03/04/05/06/07/08/09/20/22;
    python -m labs.sta.demo 直接打印 22 表逐航线结果
  - A160 勾稽: 22 逐航线"利润 = 收入净额 − 变动 − 固定", 02 合计 = 20 表收入 = 5101 贷方合计
  - 演示结果: 国内 收入 107万/利润 37.35万/吨公里收入 0.51; 国际 收入 30万/利润 −1.35万
  - 验证: 161 项全绿
- feat[python]:实现民航企10 其他业务利润、营业外收支明细表
  - 左半其他业务(5102/5405)、右半营业外(5301/5601), 共 38 行; 取数标签用行名去掉序号(如"价拨材料收入")
  - 小计按原文: (三)其他业务利润 = 收入 − 支出, 一 = (三); 营业外收支净额 = 收入 − 支出;
    行 34"其中：工资"是 33 的明细, 不进合计
  - 演示账套补四笔(其他业务收入/支出、营业外收入/支出), demo.tables() 增加 '10'
  - A161 钉住: 其他业务收入 6万、支出 2万、利润 4万; 营业外收入 8千、支出 3千、净额 5千
  - 民航专表已实现 11 张
- feat[python]:实现民航企12 机型收支明细表
  - 34 行: 收入(四航线+通用航空)、机型总成本(运输/通用/三项期间费用)、生产情况、四项单位指标; 列按机型
  - 03/04 增加 business 参数: 两张表共用 5401, 不按业务线切会把同一笔成本同时算进运输与通用
  - 期间费用按各机型吨公里分摊; 单位指标在"所有机型"列上按合计算, 不是把各机型比率平均
  - A162 钉住: 收入 100万、运输成本 55万、通用 0、管理费 8万、总成本 63万,
    每吨公里收入 0.384615、每吨公里成本 0.242308、每飞行小时成本 196.875
  - 演示账套 tables() 增加 '12'
  - 民航专表已实现 12 张, 验证 163 项全绿
- feat[python]:实现民航企15 基建借款及专用借款表
  - Ledger.flow_by: 区间内按标签分组的发生额(借/贷两侧), balance_by 只给净额, 借款表要"本年借入多少、归还多少"
  - 六类借款各四行(年初/增加/减少/年末), 行次照原文写死(每组夹着借入数/利息/外币折差三个子项, 行次不连续)
  - 年末 = 年初 + 增加 − 减少, 由 A163 钉住; 原文再分解的三个子项未拆, 需要更细标签
  - 民航专表已实现 13 张, 验证 164 项全绿
- feat[python]:实现民航企16 固定资产、存货及运输生产指标表
  - 72 行按三块排列: 固定资产情况(1-39)、流动资产(40-43)、主要生产指标(44-72)
  - 能落到科目的行取余额: 原价 1501、累计折旧 1502、高价周转件 1216、航材消耗件 1215; 净值 = 原价 − 折旧
  - 生产指标取业务量: 座位数、最大吨公里/客公里、飞行小时、客公里、旅客与货邮运量, 航线口径按 49-63 拆
  - 如实标注: 固定资产增减明细、类别拆分、客座率/载运率/日利用率共 12 行没有取数来源, 保持 0, 不冒充真实数据
  - 另记: 民航企14 工资基金表三份全文都只有编制说明、没有表样, 已写进清单
  - A164 钉住 12 个可算行与净值勾稽; 民航专表已实现 15 张, 验证 165 项全绿
- feat[python]:实现民航企21 生产业务数据采集表
  - 一行一个(航线, 机型), 列是 15 项业务量, 全部取 Volumes 不碰账簿——这张本来就是生产口径录入表
  - 原文栏 16–22 把周转量按客运/行李/货物/邮件再拆四份, 本仓只有合计, 不列而不是填 0
  - 演示账套 tables() 增加 '16' 与 '21'
  - A165 钉住国内/国际两行与"缺失指标按 0"
  - 民航专表已实现 16 张, 验证 166 项全绿
- feat[python]:实现民航企13 任务成本表
  - 四条航线各七行: 成本费用合计、运输成本、其中油料、其中折旧、营业、管理、财务
  - 分摊依据照原文"总额除以运输飞行总周转量再乘以各航线周转量", 权重统一取吨公里;
    成本池取 03 行1/9/12 与 07/08/09 合计
  - 「其中」两行是运输成本的明细, 不进合计; A166 除逐栏断言外, 还验两条航线合计 = 成本费用总额 57万
  - 演示账套 tables() 增加 '13'
  - 民航专表已实现 17 张, 验证 167 项全绿
- feat[python]:业务量加周转量拆分, 实现民航企11 收入水平情况表
  - Volumes 增加 5 个指标: 客运客公里/客运吨公里/行李吨公里/货物吨公里/邮件吨公里,
    对应 21 表栏 16–22 与 11 表的客运、货邮运口径
  - minhang_11(): 周转量、运输收入、吨公里收入水平三段共 63 行; 收入水平 = 收入 ÷ 周转量,
    客运按客运吨公里、货邮运按行李+货物+邮件吨公里
  - 专包机相关的 4 组行没有取数来源(业务量里分不出专包机), 保持 0 并在文档写明
  - A167 钉住 210万周转量、92万收入、0.438095 综合水平、0.444444 客运、0.4 货运
  - 演示账套补上拆分指标并接入 '11'
  - 民航专表 18/19 已实现(只剩 14 无表样), 验证 168 项全绿
- feat[python]:21 表补齐周转量拆分栏, 演示命令输出全部表
  - MINHANG_21_COLUMNS 从 15 项扩到 20 项: 加上客运客公里/客运吨公里/行李/货物/邮件吨公里,
    对应原文栏 16–22; 没录的指标是 0, 不再"不列"
  - demo.main() 改为两段输出: 先看 22 表逐航线结果, 再列 16 张表的行列数
  - 演示账套现覆盖 02 03 04 05 06 07 08 09 10 11 12 13 16 20 21 22
  - 验证: 168 项全绿
- feat[python]:业务量加期间维度, 11 表补上年栏
  - Volumes.put/by_route/by_plane 增加 period 参数(默认"本年"), 11 表要本年/上年两栏对比
  - minhang_11 改成两栏输出, 上年数由 prior 参数给; 客运/货运收入水平分别用各自的收入和吨公里,
    不再拿总收入除总周转量
  - 演示账套加 prior 段(上年周转量与收入), demo 透传
  - A167 增加上年栏断言: 上年综合水平 0.440000、客运 0.447059
  - 验证: 168 项全绿
- feat[python]:维度取数支持区间, 民航企20 可按季度出数
  - Ledger.balance_by 增加 since: 传了只算区间内发生额, 不传仍是建账以来的累计
  - minhang_20 透传 since, 季度表的收入/基金/税金/起降费按区间取
  - A168 用两笔跨季度收入验证: 累计 30万、二季度 20万
  - 文档写明只有 20 表支持, 03/07/08/09/22 仍是累计口径, 出年度表不受影响
  - 验证: 169 项全绿
- docs[multi]:民航专表清单补演示账套与期间口径两节
- docs[multi]:拿到铁路办法的会计司附件, 但报表披露节不是纯文本
  - 会计准则委员会 2004/0701/203831 的「铁路运输企业会计核算办法.doc」(46 KB) 已存档
  - 它比网页版完整: 多出 8 个增设科目的使用说明(约 1.3 万字)
  - 但「三、补充会计科目表及报表披露说明」标题之后是字节错位的二进制(疑似图片或嵌入对象),
    文本层里没有该节内容; 全文检索"资产负债表"0 次佐证
  - 新建 tielu_2004_casc_text.md 记录可提取部分与提取限制; README 与 source_gaps 同步
  - 这条线到此为止: 要读那节只能人工用 Word 打开原件
- docs[multi]:查明铁路办法报表节是图片而非文本(有 Adobe Photoshop 标记)
- feat[python]:补齐民航企14 工资总额及工资基金表(行次自拟)
  - 三份全文都只有编制说明、没有表样网格, 行次按说明的项目顺序自拟, 表标题与文档都标注"行次自拟"
  - 工资总额取五项构成之和(岗位/绩效/年功/基础/加班), 工资基金五项按 `项目=` 从 2151 取;
    年末结余 = 年初 + 调整 + 提取 − 支出
  - 本年支出数是借方发生, 取正; 其余是贷方余额, 取负后再取反
  - A169 钉住五项与结余等式; 民航专表 19/19 全部实现(其中 14 为自拟行次)
  - 验证: 170 项全绿
- feat[python]:加报表表内勾稽, 任意账套都能跑
  - 新增 labs/sta/tieout.py: check_minhang(tables) 检查 02/03/04/10/11/12/13/22 的小计与明细等式,
    22 逐航线核 净额/毛益/利润 三式
  - 与 validate 里的 A 断言分工: A 系列用固定数据钉某次改动, tieout 是恒等式, 换数据也能跑
  - demo 每次输出勾稽结论; A170 拿演示账套钉住
  - 清单文档补"表内勾稽"一节
  - 验证: 171 项全绿
- docs[multi]:补民航表的取数标签指南, 机场服务标签改用项目名
  - 新增 usage.md: 每个辅助核算键(航线/机型/运输类型/收入项/费用项/业务/项目/借款种类)喂养哪几张表、
    三笔典型分录怎么写、漏打/错打/少打业务标签各自会出什么事
  - 机场服务那 18 行的 `收入项` 标签从行号(机场服务/35)改成项目名(机场服务/国内飞机起降服务收入),
    行号外部没人认得; 演示账套与 A159 同步
  - 验证: 171 项全绿
- fix[python]:清掉 reports.py 里 5 个重复函数, 补 16 表的架数与三项比率
  - reports.py 里 minhang_12/13/15/16/21 各有两份完全相同的定义(前面反复追加导致),
    Python 取最后一份, 前面的改动实际上被覆盖; 删掉重复块(250 行)
  - 16 表补齐: 45 期末飞机架数(新业务量指标"飞机架数")、65 正班客座率、70 正班载运率、
    71 飞机日利用率、66-69 分航线客座率; 公式是民航统计通用口径, 原文表样只给项目名
  - 新增 A171 钉住 10 架、80% 客座率、80.77% 载运率、0.658 小时/日
  - 验证: 172 项全绿
- fix[python]:CAS 科目表按 2006 附录核对, 未核实从 143 条降到 15 条
  - 用 cas_appendix_2006.pdf 的表格(pdfplumber)抽出官方 156 个一级科目, 与 zhunze_2007.yaml 逐条比对:
    官方科目**一个不缺**, 名称只有 1 处不同(6403 官方 2006 叫「营业税金及附加」, 仓里用的是 2016 改名后的「税金及附加」)
  - 仓里另有 15 个后续修订新增的科目(合同资产/合同负债/使用权资产/租赁负债/其他综合收益等),
    不在 2006 附录里, 保留 verified: false 并注明来源; 其余全部去掉 false
  - 表头写明三条事实: 156 官方全收、15 个后续新增待核、6403 改名口径
  - DESIGN §12 的"科目为五类业务子集待补全"改成实际状态
  - 验证: 172 项全绿
- fix[python]:地方教育附加按财综〔2010〕98号拆成两段
  - 全国统一 2% 自 2011-01-01 起(财综〔2010〕98号要求各省 2010-12-31 前报批开征方案), 该行标 verified
  - 2006-2010 各省自定(有的未开征、有的低于 2%), 保留 2% 的占位行以维持区间连续, 明确标 verified: false
    并注明"实际以地方口径为准"——不冒充已核实
  - 验证: 172 项全绿; 未核实项从"地方教育附加(口径不明)"变成"2011 前的占位行(原因明确)"
- fix[python]:三个电子发票票种按税务总局公告核实
  - 增值税电子普通发票: 2015 年第 84 号 第七条 自 2015-12-01 起全国推行(票样监制章经 2018 年第 31 号 修改)
  - 增值税电子专用发票: 2020 年第 22 号 自 2020-12-21 起在 11 个地区新办纳税人中实行, 2021-01-21 扩至 25 个地区, 受票方全国
  - 全面数字化电子发票: 2024 年第 11 号 第十二条 自 2024-12-01 起全国推广; 2021-12-01 起广东/上海/内蒙古试点
  - 三条都标 verified 并把批次、范围写进 note; 未核实契约从 5 条降到 2 条(15 个 CAS 后续新增科目 + 2011 前的税率占位行)
  - 验证: 172 项全绿
- docs[multi]:原文缺口登记补'非文件类缺口'一节, 说明汇率/OCR/维度/CAS修订各自缺什么
- feat[python]:加跨表勾稽, 修 03/04 共用 5401 导致的重复计成本
  - tieout.check_cross: 02 合计 = 20 表收入、03/04 = 12 表的运输/通用成本、12 三项费用 = 07/08/09 合计、
    13 四段合计 = 运输成本 + 三项费用; A172 用演示账套钉住
  - 修一个真 bug: 03 与 04 都从 5401 按"全部费用"取数, 同一笔运输成本同时进了运输成本表和通用航空成本表
    (跨表勾稽报 04=88万 ≠ 12 表的 0)。现在两表分别默认 `业务=运输`/`业务=通用`,
    账上一条业务线标签都没有时才回退到不分业务(老账套不受影响)
  - demo 输出分成"表内勾稽/跨表勾稽"两行
  - 验证: 173 项全绿
- feat[python]:跨表勾稽补 20/21/22 与 11/16 四条, 修起降费漏计
  - 20 表的"起降费合计"原来按 `费用项=起降费` 精确匹配, 而 03 表里叫"国内/国外机场起降服务费",
    结果 20 的起降费恒为 0, 22 的变动成本里整块少了起降费; 改成按"费用项含'起降'"归集
  - 22 表补 L34(起降费) 栏: 原先只把它并进 L29, L34 恒为 0, 表样里那一栏是空的
  - 修完后 20 起降费 6万/3万、22 L34 同额, 国内 L29 从 37.6万变 43.6万(补上了起降费)
  - 跨表勾稽新增: 20 起降费 = 22 L34; 21 的班次/小时/耗油/旅客/吨公里按航线 = 22 的 L1-L4/L15;
    11 总周转量 = 16 四条航线吨公里之和
  - 173 项全绿
- feat[python]:表内勾稽补 03/04/05 的"明细之和"校验
  - 03/04: 直接营运费 = 3 号行 + 6..24(22) 各明细之和, 4、5 是 3 的"其中"不重复计
  - 05: 间接营运费合计 = 各明细之和(排除 2/3/4/12 四个"其中"行)
  - 与已有的"成本 = 直接 + 间接"合起来, 把两级的加总都盯住; 演示账套无差异
  - 文档同步
  - 验证: 173 项全绿
- feat[python]:07/08 的小计行改为按明细自动累加
  - 原先小计行(07 的国内/驻外两段、代理业务手续费, 08 的公司经费与税金)只能靠标签取值,
    没打标签就是 0, 表上出现"明细合计 5 万、小计 0"的怪相
  - 改成按明细累加, 并按依赖顺序先算子级(代理业务手续费)再算一级段; 合计仍取科目余额,
    因而"小计之和 ≠ 合计"正好暴露没打标签的费用
  - 表内勾稽补 5 条(07 四段与合计、08 三项); 演示账套无差异
  - 验证: 173 项全绿
- feat[python]:勾稽补 22/15/14 的恒等式
  - 22: 逐航线加核"小计 = 分项"(客公里成本 L75=L76+L77、每班次 L81=L82+L83、飞行小时 L85=L86+L87)
    与代理费合计 L38 = L39 + L42
  - 15: 六类借款逐段 年初 + 增加 − 减少 = 年末; 段位行次按原文写死(每组中间夹着借入数/利息/汇差)
  - 14: 工资总额 = 五项构成之和, 年末结余 = 年初 + 调整 + 提取 − 支出
  - 写第一版时把 22 段(车船飞机借款, 减少 28/年末 29)归到了错误的分支, 演示数据全零没暴露,
    用一笔 40 万借入 + 10 万归还单独验过
  - 验证: 173 项全绿
- feat[python]:勾稽补 20↔22 分航线与 13 的油料折旧
  - 20 表按航线的运输收入 = 22 表该航线的 L21(原先只核了总数)
  - 13 表四段的"其中油料""其中折旧"之和 = 03 表行 9 / 行 12 —— 分摊不重不漏
  - 文档新增"看起来该相等、其实不该的"一节: 16 的 47/48 是可供运力、12 的 14 是实际产出;
    22 的 L21 与 02 的 55 口径不同; 11 的 22 要减应扣基金。判据是"口径是否同源"
  - 验证: 173 项全绿
- fix[python]:修正 16 表 49–52 的取数归属与 01 表业务线列
  - 16 表 49–52 是第 48 行「最大客公里投入」的航线拆分, 原先按吨公里取数, 与 48 恒不相等
  - 01 表「通用航空/机场服务」两列改按 `业务=` 取数, 机场服务的收支不再落进航线列
  - 02↔20 勾稽改对 02 第 1 行运输收入: 20 表只采运输收入, 不含机场服务与通用航空
  - 新增表内等式: 16 表三组「其中」之和、年末净值; 新增跨表: 01↔02 逐列、16↔21、11↔21
  - 演示账套: 机场服务收入改打业务标签, 补机场服务成本与最大客公里/可供座位
  - 新增 A173; A160/A164 按新口径更新; README 的断言区间改为 A0–A173
  - 验证: PYTHONPATH=. python -m labs.sta.validate 174 项全绿
- docs[multi]:修正民航 T3 进度与 10 表的实现标记
  - DESIGN §9 的 T3 原写"分摊模型未做、01 之外 17 张未实现", 与现状不符: 19 张已全部实现
  - 缺口收窄为三处: 11 表专包机 4 组行、16 表增减明细与类别拆分 10 行、14 表原文表样
  - 民航表清单里 10 表补上"已实现"标记(A161)
- feat[python]:接通 11 表的专包机口径
  - 11 表专包机 8 组行原恒为 0: 收入其实已有 `收入项=专包机客运/货邮运收入` 标签可读, 周转量无来源
  - `Volumes` 增 `专包机客运吨公里`/`专包机货邮吨公里`: 独立口径, 已含在 `吨公里` 合计里,
    21 表原文无此两栏, 只在 11 表用
  - `_minhang_11_values` 改为按 (合计, 客运, 专包机客运, 货邮, 专包机货邮) 五段取值,
    入参由 6 个字典降为 2 个, 周转量/收入/收入水平三段共用同一套行偏移
  - 表内勾稽增 11 表四段周转量与四段收入的「合计 = 四项之和」, 共 9 条
  - 演示账套补专包机客运收入 5 万、专包机周转量 7 万吨公里, 国内吨公里改为 217 万
  - A160 收入基线改 127 万; A167 扩展覆盖专包机周转量/收入/收入水平
  - 验证: PYTHONPATH=. python -m labs.sta.validate 174 项全绿
- docs[python]:修正 14 表前的节标题
  - reports.py 里 14 表的节标题误写成「12 机型收支明细表」, 与上面的 12 表重复, 14 表没有自己的标题
  - 改为「14 工资总额及工资基金表: 行次自拟(原文表样未取得)」
  - 验证: A169 通过
- fix[python]:02 表的应扣基金改从 5403 取数
  - 行 23–27 原读 5101 的 `收入项=应扣基金/…`, 但基金是 5403 的计提额, 行 23 恒为 0,
    行 1 因此等于行 2, 与 22 表 L26 的 4 万对不上
  - 24–27 改为 5403 按 `航线=` 的余额, 行 23 = 四航线之和; 演示账套行 1 = 123 万, 行 55 = 138 万
  - 02↔20 勾稽改对行 2「未扣基金的收入」: 行 1 已扣基金, 与 20 表运输收入口径不同
  - 新增跨表勾稽: 02 行 23 = 22 表 L26 合计
  - A159 的基金分录改记 5403(原为 5101 贷方, 与 18 号口径不符); A160 增 行1 = 行2 − 行23
  - 验证: PYTHONPATH=. python -m labs.sta.validate 174 项全绿
- fix[python]:12 表补四航线吨公里与飞行小时
  - 行 15–18(四航线吨公里)、22–25(四航线飞行小时)原恒为 0: 代码只取 `by_plane` 合计,
    数据其实在 `Volumes` 的(航线, 机型)键上
  - 14 行改为四航线之和(运输飞行总周转量不含专业飞行), 21 行改为 22–26 之和,
    26 行取 `通用航空` 航线的飞行小时
  - 19 行专业飞行换算吨公里(缺换算系数)与 27–29 熟练/公务/训练小时保持 0, 已在 docstring 注明
  - 表内勾稽增 12 表 5 条(收入/总成本/周转量/飞行小时合计/生产飞行小时)
  - 跨表勾稽增: 12 各机型周转量 = 11 表运输总周转量; 12 飞行小时 = 16 表完成飞行小时
  - A162 增 14/15/16/20/21/22/23 行断言
  - 验证: PYTHONPATH=. python -m labs.sta.validate 174 项全绿
- feat[python]:16 表的固定资产段改由台账汇总
  - 行 3–30、33–39 原先只有 13/31/32 有数, 其余 34 行(增减明细与类别拆分)恒为 0
  - `FixedAsset` 增五个台账字段: 类别、用途、取得方式、处置方式、湿租; `assets_from_rows()` 供账套文件内嵌台账
  - 新增 `minhang_16_assets()`: 年初/本年增加(购入/融资租入/盘盈/其他)/本年减少(报废/盘亏/其他)/年末,
    年末再按用途与类别拆分, 融资租入另按 33–38 再筛一遍, 湿租单列 39; 台账合计 = 1501
  - 演示账套补 8 张卡片与对应凭证(期初、购入、融资租入、湿租、报废), 16 表 13 行 = 1501 = 3780 万
  - 表内勾稽增 16 表 7 条(增减与年末原价的分解式), A164 增台账口径 18 行断言与 1501 勾稽
  - 民航表清单、DESIGN T3: 16 表改为已实现, 仅 14 表还缺原文表样
  - 验证: PYTHONPATH=. python -m labs.sta.validate 174 项全绿
- feat[python]:14 表改为模拟表样并注明出处状态
  - 原文只有编制说明、没有表样, 行次与项目按说明自拟: 表标题写「模拟表样：行次与项目自拟, 原文未取得」
  - 表体从 14 行扩到 19 行: 工资总额按两种切法各列一遍(项目=五项构成、人员=五类人员),
    工资基金五项(年初/调整/提取/支出/年末结余), 结余 = 年初 + 调整 + 提取 − 支出
  - 人员类别取 2151 的 `人员=` 标签, 与按构成的合计同为行 1, 由勾稽核对
  - 新增表内勾稽 14 表 3 条(两种切法各自等于行 1、基金结余式)
  - A169 改为两种切法 + 结余式 + 标题必须带「模拟表样」
  - 民航表清单与 DESIGN T3: 14 表标为模拟表样, 不再写"缺表样"
  - 验证: PYTHONPATH=. python -m labs.sta.validate 174 项全绿
- fix[python]:03/04 的间接营运费改为 05 表明细合计
  - 05 表原先取不到数: 03/04 的"间接营运费"读单列标签 `费用项=间接营运费`, 而 05 按自己的
    21 个费用项标签取数, 同一个池子两套口径, 演示账套里 03 行 25 = 9 万、05 合计 = 0
  - 03 行 25、04 行 23 改为按 05 的明细标签(排除"其中"行)汇总, 三张表同源
  - 跨表勾稽增: 05 运输合计 = 03 行 25、05 通用合计 = 04 行 23
  - 演示账套把 9 万改打 `1.工资、奖金、津贴和补贴`; A154/A156/A157/A162 的造数同步补 `业务=` 标签
  - 民航表清单: 03/05 的取数说明按新口径改写
  - 验证: PYTHONPATH=. python -m labs.sta.validate 174 项全绿
- docs[python]:自检项数改为 A0–A173
- fix[python]:部分处置只结转已处置份额的折算差额
  - 丧失控制权但保留股权时, 折算差额原按全部持股比例(80 个点)结转, 保留的 30 个点也被转进损益
  - 改为按 (持股 − 保留持股) 的比例结转, 与 CAS 19 第十四条「按处置的比例计算」一致
  - 新增 A174: 持 80% 卖 50 个点、留 30%, 累计折算差额 500 → 只转 250;
    全资/整笔处置的 A103 不受影响, 处置后合并资产负债表仍平
  - DESIGN §13.5 记下仍未建模的情形: 不丧失控制权的持股下调(边不终止, 差额进权益性交易)
  - README 与 DESIGN 的自检区间改为 A0–A174(175 项)
  - 验证: PYTHONPATH=. python -m labs.sta.validate 175 项全绿
- feat[python]:留存收益按各期平均汇率逐年累计折算
  - CAS 19 第十三条: 未分配利润应由折算后的利润表累加, 原实现让留存收益走期末汇率,
    折算差额因此混了"期末汇率与历史汇率之差", 不是真实的外币报表折算差额
  - `translate_balances`: 盈余公积/未分配利润/本年利润/利润分配按各年发生额 × 该年平均汇率累加;
    实收资本与资本公积仍走历史汇率, 其余期末汇率, 差额照旧由 OCI 承接
  - `attribute_components`: 权益成分改用折算后的本币权益变动(不再自己乘期末汇率),
    并删掉"取得日净资产汇率变动"那笔补记 —— 取得日在折算时已固化, 补记会重复计量
  - 顺带删掉因此失效的 `_equity_fc`
  - 新增 A175: 2020 年赚 100 美元(平均 6.6)、2026 年末 7.0 → 利润分配折算 660 而非 700,
    折算差额 440; A114 的两层外币 OCI 仍为 54(两处改动正好抵消)
  - README/DESIGN 自检区间改为 A0–A175(176 项)
  - 验证: PYTHONPATH=. python -m labs.sta.validate 176 项全绿
- fix[python]:期初余额按结转日汇率折算, 且不再与建账撞票号
  - 期初导入的凭证 doc_id 原为 `OPENING`, 与 open_books 的建账凭证同号, 同一本账里两者并存
    时第二笔会被当重复票据拒收; 改为 `OPENING-BALANCE`(仍以 OPENING 开头, 内部凭证识别不变)
  - `_accumulated_translation` 对期初导入那笔改用**结转日即期汇率**, 其余仍按各年发生额 ×
    该年平均汇率: 期初是以前年度累计的结转, 没有逐年发生日汇率, 用建账当年平均是近似
  - 新增 A176: 期初 100 美元(6.60) + 2020 年利润 100(平均 6.783333) → 利润分配 1338.33,
    而非 1356.67; 折算差额 461.67
  - translation.py 口径说明与 DESIGN §12 待办同步
  - README/DESIGN 自检区间改为 A0–A176(177 项)
  - 验证: PYTHONPATH=. python -m labs.sta.validate 177 项全绿
- fix[python]:按财政部解读核实 4 个持有待售科目, 6115 更名
  - 原文存档 `docs/finance/cas/raw/casc_20180314_持有待售准则解读.md`(来源 URL、日期、用途)
  - 1481/1482/2245/6115 由"未核实"改为已核实, 出处为财政部会计司 2018-03-14
    《关于持有待售准则有关问题的解读》一、关于会计科目——四个科目都写明了编号
  - 6115 科目名由"资产处置收益"更正为**"资产处置损益"**: 科目名是损益, 利润表行名才是收益
    (财会〔2017〕30号); `held_for_sale` 按科目名取数, 同步改
  - 未核实科目 15 → 11(剩 1124/2204/1612–1616/2703/4003/6117/6702, 编号取决于应用指南附录)
  - docs/finance/cas/README 增 raw/ 目录说明; DESIGN §12 进度同步
  - 验证: PYTHONPATH=. python -m labs.sta.validate 177 项全绿
- fix[python]:不丧失控制权的持股下调改为显式拒绝
  - 股权图用两条不同 stake 的边表示持股下调(80% [start, D−1]、70% [D, …])时, 合并利润表
    会把前一段边当全处置: 净利润出来是母公司的处置收益 100, 按 70/30 分给少数股东 30,
    合并底稿则把差额挤进「合并价差」70 —— 三处都是错的
  - 新增 `ownership.stake_cuts()` 识别这种配置; 合并利润表与合并资产负债表命中即报错,
    说明正确口径(差额调资本公积)并拒绝出数, 不再默默出表
  - 新增 A177 守住这条拒绝, 并校验报错里点明了"资本公积"
  - DESIGN §13.5 写出落地还差什么: 权益性交易进 worksheet 的抵销链, 再用反向断言替换 A177
  - README/DESIGN 自检区间改为 A0–A177(178 项)
  - 验证: PYTHONPATH=. python -m labs.sta.validate 178 项全绿
- docs[python]:按财政部解读核实 6117 其他收益
  - 原文存档 `docs/finance/cas/raw/kjs_20180222_政府补助准则解读.md`(来源 URL、日期、用途)
  - 6117 其他收益 由未核实改为已核实, 出处为财政部会计司 2018-02-22
    《关于政府补助准则有关问题的解读》三、关于"其他收益"科目——原文写明"6117 其他收益"
  - 生效日仍留 2018-01-01: 解读只说准则 2017 年 5 月印发, 没写 6117 的启用日, 不擅自改
  - 未核实科目 11 → 10(剩 1124/2204/1612–1616/2703/4003/6702)
  - DESIGN §12 进度同步
  - 验证: PYTHONPATH=. python -m labs.sta.validate 178 项全绿
- chore[multi]:.githooks 的两个钩子补执行位
  - commit-msg / pre-commit 由 100644 改为 100755: 克隆到 Linux/macOS 时才能直接执行
    core.hooksPath 下的钩子
  - 两个 .py 校验脚本仍保持 100644: 钩子用 `python <脚本>` 调用, 不需要自身可执行
- feat[python]:实现不丧失控制权的部分处置
  - 股权图里持股下调用两条相邻边表示(80% [start, D−1]、70% [D, …]), `stake_cuts()` 识别后
    不再当"退出合并"处理
  - 合并利润表: 该成员的损益与取得日用 `holding_start()` 沿连续边链回溯 —— 原先取得日被重置成
    下调日、损益被 until 截断在下调日, 净利因此少算 100; 母公司处置收益从合并损益剔除,
    折算差额按处置比例结转(CAS 19 第十四条)
  - 合并资产负债表: 权益性交易差额 = 价款 − 让渡份额 × 处置日净资产, 调资本公积
    (CAS 33 第四十九条); 处置掉那部分对应的留存补回, 母公司处置收益从留存剔除
  - A177 由"必须报错"改为正向断言: 净利 100(归母 70/少数 30)、处置损益调整 −100、
    权益 800 实收 + 90 资本公积 + 80 留存 = 970、少数股东 330、资产 1300
  - DESIGN §13.5 由"显式拒绝"改为已实现, 记下三处口径
  - 验证: PYTHONPATH=. python -m labs.sta.validate 178 项全绿
- feat[python]:汇率表换成人行定盘价快照
  - USD/HKD 由示例值改为 mopr 取到的人行(PBOC)中间价: 2006–2025 每年取 12-31 的定盘价,
    末段用 2026-10-20 的最近一次(2026 年 12-31 还没到定盘日); 每条带 publish_date 与来源
  - GHS 仍是示例值: BOG 缺 2024 起的人民币报价, 逐条 source 已标明, 不混着引用
  - A30/A32 的汇兑差额改为按同一 FxBook 的公式核对(原币 × (期末 − 交易日)汇率), 不再写死 400/-600
  - A49/A50 的平衡判断与"合计÷汇率"比较给 5 分容差: 逐科目折算四舍五入后会积累几分钱
  - A113 基线随快照重设(留抵额含外币采购的进项): 1491.95 / 330455.95 / 26052.56
  - DESIGN §12 与"外币折算"行同步
  - 验证: PYTHONPATH=. python -m labs.sta.validate 178 项全绿
- fix[python]:16 表的飞机架数按机型去重
  - 架数是机队存量: 同一机型飞多条航线时, 各航线登记的是同一批飞机, 原实现 `by_plane` 求和
    会把 10 架算成 20 架, 日利用率跟着腰斩
  - 改为按机型取各航线登记值的最大值, 再跨机型相加
  - A171 增一条国际航线(同机型、架数 10)守住: 行 45 = 10 而不是 20, 日利用率 0.986301
  - 演示账套补 `飞机架数: 2`(两条航线都登记同一批), 16 表 45 = 2、71 = 4.931507
  - 民航表清单注明"架数是机队存量, 不按航线相加"
  - 验证: PYTHONPATH=. python -m labs.sta.validate 178 项全绿
- docs[python]:核实 1124/2204, 并把"编号自定"与"未核实"分开
  - 收入准则应用指南（维基文库转录，已存档 docs/finance/cas/raw/）三、(十)/(十二) 给出了
    "合同资产""合同负债"的名称与核算内容, 但**通篇没有 4 位科目编号**
  - 1124/2204: verified 改为 true(名称与内容已核), 新增 `code_source: 本系统自定`,
    source 指向指南的条目号 —— 名称可核、编号不可核, 两件事不再混成一个开关
  - Account 增 `code_source` 字段; `validate` 增 [INFO] "科目编号自定 N 条", 与 [WARN] 未核实分开列
  - 未核实科目 10 → 8(剩 1612–1616/2703/4003/6702, 那几本应用指南尚未取得)
  - DESIGN §12 进度同步
  - 验证: PYTHONPATH=. python -m labs.sta.validate 178 项全绿
- fix[python]:合同资产/合同负债改正为 1462/2205
  - 原写 1124/2204 是错的: 最终版应用指南里没有 1124, 且 1124 会与预付账款减值准备撞号
  - 按《企业会计准则应用指南(2021 年版)》: 合同资产 1462(资产类一级科目)、合同负债 2205(负债类)
  - 三张报表格式的映射同步: balance_2019_a1/a2、balance_2027 的 1124/2204 → 1462/2205
  - 名称与核算内容仍指向《收入》应用指南 三、(十)/(十二); 备注写明更正缘由与日期
  - 去掉这两条的 `code_source: 本系统自定`(编号现在有出处)
  - DESIGN §12 与原始文献节录同步更正
  - 验证: PYTHONPATH=. python -m labs.sta.validate 178 项全绿
- feat[python]:科目身份层 key + aliases
  - `Account` 增 `key`(稳定身份, 默认取首个编码)与 `aliases`(该科目在其它时期的编码)
  - `resolve_key(accounts, code, day)`: 对外编码 → 身份, 同一时期一个编码指向两个科目直接报错
  - `code_for(accounts, key, day)`: 身份 → 当期编码; 主编码在别名段**退役**——
    1001 库存现金 2027 起改叫 cash, 之后再用 1001 是查不到, 不是"还认"
  - `Book.key_of()/code_of()` 两个便捷入口; 加载时做别名撞车校验
  - 新增 A178: 1001→cash 换号前后解析到同一身份、出表取当期编码、旧号退役、撞号报错
  - DESIGN §9: "科目名称作唯一事实标准"改为"科目身份层", 写明第一步已落地与剩余范围
  - 业务取数暂不改(仍走 code), 这一步先把两套编号的转换与校验建立起来
  - 验证: PYTHONPATH=. python -m labs.sta.validate 179 项全绿
- feat[python]:报表映射改按科目身份 key 取数
  - 三张资产负债表格式的 `accounts` 由编码改为 key: 合同资产 → contract_asset、合同负债 →
    contract_liability; 其余科目 key 默认等于编码, 数据不用动
  - 报表取数新增 `_resolve_codes()`: 按**账套当期科目表**把 key 换成编码, 认不出的科目
    (分行业/增设科目)整行跳过 —— 用 `ledger.coa()` 而不是 `book.coa()`, 否则 1993 会工/会商
    的行业专用科目会被通用科目表筛掉
  - 利润表与资产负债表的四处映射消费点(收入行、资产项目、到期重分类两支)全部走这个解析
  - 效果: 科目换号只加一行别名, 报表格式不用改; 上次 1124→1462 那种事不会再传染到三张表
  - DESIGN §9 更新进度: 映射已切 key, 剩余规则 yaml 与断言
  - 验证: PYTHONPATH=. python -m labs.sta.validate 179 项全绿
- feat[python]:校验规则里的科目引用在同期科目表存在
  - 规则 era 里写的是编码(role → 编码), 换号或改名后规则会静默指空, 出账时才炸
  - 新增 A179: 遍历 data/rules/*.yaml 的每个 era, 按该段起始日核对编码是否在同期科目表里,
    缺一个就报出文件名+段号+角色
  - 负向验证过: 把某段写成 1124(已废编码), 报 "bad.yaml 第1段 expense=1124 在 2007-01-01 的
    科目表里不存在"
  - DESIGN §9 补充: 规则仍写编码, 但换号漏改会当场报错; 规则本身切 key 仍待做
  - README/DESIGN 自检区间改为 A0–A179(180 项)
  - 验证: PYTHONPATH=. python -m labs.sta.validate 180 项全绿
- docs[python]:按租赁应用指南核 6 条科目, 只剩 2 条待核
  - 原文存档 `docs/finance/cas/raw/wikisource_租赁准则应用指南_会计科目.md`(维基文库转录,
    含来源 URL 与用途), 节录"三、应设置的相关会计科目和主要账务处理"的六个科目条目
  - 1612 使用权资产累计折旧、1613 使用权资产减值准备、2703 租赁负债(承租人);
    1614 融资租赁资产、1615 应收融资租赁款、1616 应收融资租赁款减值准备(出租人)
    六条改为 verified: true, source 指到指南的具体小节
  - 该指南与收入准则应用指南一样**只列科目名称、没有 4 位编号**, 六条标
    `code_source: 本系统自定`; validate 的 [INFO] 随之从 2 条变 6 条
  - 未核实从 8 条降到 2 条: 只剩 4003 其他综合收益、6702 信用减值损失
  - DESIGN §12 进度同步
  - 验证: PYTHONPATH=. python -m labs.sta.validate 180 项全绿
- docs[python]:按金融工具应用指南核 6702, 未核实只剩 4003
  - 原文存档 `docs/finance/cas/raw/wikisource_金融工具准则应用指南_会计科目.md`
  - 6702 信用减值损失: 指南"四、关于应设置的会计科目"第 23 项原文就是 "6702 信用减值损失",
    **带编号**, 所以 verified 改 true 且不标 code_source
  - 该节只有 24 项, 4 位编号零星出现: 1501 债权投资、1502 债权投资减值准备(由持有至到期投资
    改名)、1503 其他债权投资、1504 其他权益工具投资、6702
  - 记下待核: 1503 是改名还是新设、1504 是否新增, 该页在"十一、关于金融工具的减值"处截断,
    未动这两条
  - 未核实 2 → 1(只剩 4003 其他综合收益)
  - 验证: PYTHONPATH=. python -m labs.sta.validate 180 项全绿
- feat[python]:按 2018 金融工具指南改名 1501–1503 并新增 1504
  - 1501 持有至到期投资 → 债权投资、1502 持有至到期投资减值准备 → 债权投资减值准备、
    1503 可供出售金融资产 → 其他债权投资: 旧名称的生效区间截到 2017-12-31, 2018-01-01 起
    用新名称, 同一编号延续(指南 四、第 12–14 项)
  - 新增 1504 其他权益工具投资(第 15 项; 核算内容按指定为 FVOCI 的非交易性权益工具投资)
  - 三张格式补行: 债权投资(1501 减 1502)、其他债权投资(1503)、其他权益工具投资(1504)——
    原先这些科目的余额只能落进"其他-"兜底行
  - 1503 的措辞仍存疑(该页在"十一、关于金融工具的减值"截断), 备注里写明: 编号延续、
    核算内容按其他债权投资, 未见"改名/新设"的明确表述
  - 6702 已在上一提交核实; 未核实只剩 4003
  - 验证: PYTHONPATH=. python -m labs.sta.validate 180 项全绿
- docs[python]:记录其他综合收益的编号冲突, 4003 标为无原文依据
  - 会计百科（dongkuaiji）把"其他综合收益"定为 4004, 并把 4003 给了"上级拨入资金";
    财办会〔2026〕35号 附录用 4501; 本仓现行是 4003 —— 三个编号, 准则正文一个都没给
  - 原文摘录存档 `docs/finance/cas/raw/dongkuaiji_其他综合收益_编号冲突.md`, 列三个候选与出处
  - 4003 加 `key: other_comprehensive_income`, source 改为"第三十三条给出定义; 编号无原文依据",
    备注写明三处冲突, 暂不改号(改号会牵动报表映射与断言, 且没有哪一个是准则规定)
  - 未核实仍是 1 条(4003), 这是如实状态: 名称可核、编号不可核
  - 验证: PYTHONPATH=. python -m labs.sta.validate 180 项全绿
- docs[python]:按 2018 报表格式核对三行口径, 其他综合收益行改按 key
  - 原文存档 `docs/finance/cas/raw/wikisource_2018报表格式_金融资产行.md`(财会〔2018〕15号,
    2018-06-15 发布施行), 节录债权投资/其他债权投资/其他权益工具投资/交易性金融资产的填列说明
  - 核对结果: 三行的科目口径与本仓一致——债权投资 = 债权投资科目 − 债权投资减值准备,
    其他两行按各自科目余额填列
  - 该格式全文同样没有 4 位科目编号; "其他综合收益"这一**资产负债表行没有官方填列说明**,
    只有利润表明细项目要求按该科目明细分析填列
  - 三张格式的"其他综合收益"行改按 key `other_comprehensive_income` 取数, 编号之争(4003/4004/4501)
    不再影响报表
  - DESIGN §12 同步
  - 验证: PYTHONPATH=. python -m labs.sta.validate 180 项全绿
- fix[python]:其他综合收益更正为 4004, 科目表全部核实
  - 按 docs.maoyanqing.com 的科目表(带"规范文件"列): 所有者权益类里**没有 4003**,
    其他综合收益是 **4004**, 出处《企业会计准则应用指南汇编 2024》"第三章 长期股权投资"等
  - 4003 → 4004, verified 改 true, 备注写明原号错误与 2026 征求意见稿拟改 4501
  - 四张利润表格式(zhunze_2014/2017/2019_a1/a2)与所有者权益变动表(equity.py 的 COMPONENTS)
    里的 4003 一律改成 key `other_comprehensive_income`; `_balances()` 改为按 key 解析
  - 原文节录存档 docs/finance/cas/raw/maoyanqing_科目表_权益与租赁.md, 同时记下租赁类的编号差异:
    融资租赁资产是 1461(我们 1614)、未担保余值已并入应收融资租赁款明细(我们仍是 1611 单列)
  - 未核实科目清零(只剩税率一条 surtax_local_edu_pre2011)
  - 验证: PYTHONPATH=. python -m labs.sta.validate 180 项全绿
- fix[python]:整理租赁科目块——1611 改使用权资产、删重复的 1614
  - 科目表里根本没有"使用权资产"一级科目, 只有 1612 累计折旧、1613 减值准备;
    而三张格式的"使用权资产"行却映射到 ["1611","1612","1613"] —— 1611 当时是"未担保余值",
    相当于把未担保余值并进了使用权资产行
  - 按《应用指南汇编 2024》租赁一章: 未担保余值已并入"应收融资租赁款"的明细科目。
    故 1611 的 2007–2020 段保留"未担保余值", 2021 起改为"使用权资产", 与 1612/1613 成块
  - 1614 融资租赁资产与 1461 重复(1461 从 2006 附录起就是融资租赁资产), 删除 1614,
    并在 1461 备注里写明"曾另立 1614, 已删"
  - 三张格式的使用权资产行改按 key `right_of_use_asset` 取数, 不再写死 1611
  - 未核实科目仍为零(只剩税率一条)
  - 验证: PYTHONPATH=. python -m labs.sta.validate 180 项全绿
- docs[python]:钉死 1611 的旧科目去向, 记下 1615/1616 的结构性判断
  - 1611 使用权资产(2021 起)的备注写明: 原 1611 未担保余值自 2021-01-01 起不再作为一级科目,
    并入 1531 长期应收款下的"应收融资租赁款"明细——避免以后有人以为漏了旧科目
  - 1615/1616 备注记下判断依据: 2019 租赁应用指南在出租人一节把"应收融资租赁款"与
    "应收融资租赁款减值准备"独立成条(且该指南没有 4 位编号, 故 code_source), 本仓按一级科目
    处理; 等科目表支持明细层级再归到 1531 之下, 现在单列不会重复出数
  - 验证: PYTHONPATH=. python -m labs.sta.validate 180 项全绿
- feat[python]:科目按名称检索, 补 scope/keywords
  - 定位: 身份是名称, 编码是载体。政策文件只写名称与归类, 报表也只有名称; 重名靠"制度 + 生效区间"消歧
  - `Account` 增 `scope`(通用/民航/铁路/电信/施工/农业/金融)与 `keywords`(旧名、行业叫法、英文名)
  - 新增 `find_by_name()` 与 `Book.find()`: 按名称精确匹配 → key/编码/别名/关键字 → 名称子串,
    多命中时全部返回, 不替调用方挑一个
  - 首批标注: 1001 库存现金(现金/cash)、1002 银行存款、1461 融资租赁资产、1462 合同资产、
    2205 合同负债、4004 其他综合收益(OCI)、6702 信用减值损失; 5403 在民航与电信各标 scope
  - 新增 A180: 按"现金""cash""合同资产""OCI"都能检索到; 5403 在民航是"民航基础设施建设基金"、
    在电信是"共同费用", 同一个码两个意思, 只能按名称区分
  - DESIGN §9 把这条原则写清楚(姓名/身份证号 + 户籍的类比)
  - README/DESIGN 自检区间改为 A0–A180(181 项)
  - 验证: PYTHONPATH=. python -m labs.sta.validate 181 项全绿
- docs[multi]:生成 COA 本体草案(只读, 未接入 loader)
  - 按"名称是身份、编码是载体"归并 20 套制度: 1575 条科目行 → 441 个名称 → 243 条可立本体
  - 编号沿用 CAS 四位码; 1993 的三位码科目若找不到四位码对应, 单列到 pending(193 条),
    典型是"产成品"→库存商品、"产品销售收入"→主营业务收入、"专项工程支出"→在建工程这类同义名
  - 结构冲突 4 条(同名称不同类别/方向): 运输成本、内部往来、汇兑损益、未确认融资费用、工程结算
    中的四类, 已在条目里打 conflict 标记, 等人工裁决
  - 产出 `docs/finance/coa_body_draft.yaml` 与 `coa_body_pending.yaml`, 生成器 `scripts/coa_body_draft.py`
  - 只读产出, 不改 loader、不动现有 20 套科目表; 181 项自检不受影响
  - 下一步: 人工归并 193 条同义名 → 定本体; 再建"本体→各期编码"映射表并做等价回放
- docs[multi]:本体归并的不确定项全部列入 TODO
  - 新增 `scripts/coa_body_todo.py` → `docs/finance/coa_body_todo.yaml`
  - 197 条待人工决策: 193 条待定编号(1993 三位码科目) + 4 条结构冲突(同名不同类别/方向)
  - 其中 170 条给出候选(按类别/方向一致 + 名称相似度排序), 23 条无候选;
    候选只作参考, 不做自动合并——"产成品→库存商品"这种要靠人认
  - 第一轮自动部分已定: 243 条可直接立本体; 不确定的一律 status: todo/conflict, 等第一轮结束后人工裁
  - 验证: 只读产出, 不影响 181 项自检
- feat[multi]:固化 243 条本体, 回放冒烟通过 2026、1993 阻断
  - Step 1: `docs/finance/coa_body_draft.yaml` 的 243 条提升为 `labs/sta/data/coa/body.yaml`
    (本体码 + 名称 + 类别 + 方向 + scope + keywords + regimes + map), 暂不接 loader
  - TODO 清单每条加 `candidate_note` 空字段, 供人工填 合并/拆分/新建/废弃;
    23 条无候选的状态改为 `no_cas_equivalent_candidate`
  - Step 2: 新增 `scripts/coa_body_replay.py`, 用本体回放某套制度并逐条比对:
    2026 通用版 176 条 → 投影 176 条, 缺 0 多 0, 通过
    1993 工业 60 条 → 投影 50 条, 缺 15 多 5, **BLOCKED**
  - 1993 的差异集中在异体字: 原表"应收帐款/坏帐准备/预付帐款", 本体归一为"应收账款/坏账准备/预付账款";
    另有"产成品""长期投资"等尚未归并 —— 正是要人工裁的部分
  - 口径按用户要求: 覆盖不全的年份直接抛异常阻断, 不出半张表
  - 验证: 现有 181 项自检不受影响
- feat[multi]:本体映射带上各期名称写法, 回放 7 套通过 13 套阻断
  - `map` 由"只存编码"改为"存该期实际名称+编码+起始日": 1993 写"应收帐款"、2006 写"应收账款",
    同一制度内分段更名(1501 持有至到期投资→债权投资)也能各存一条
  - 回放改为按该期名称投影; 2001 通用/民航/施工/铁路/电信/农业/2026 七套**逐条 100% 一致**
  - 13 套 1993 行业表全部阻断: 缺 7–48 条不等, 金融三套(银行/非银/外企)缺得最多,
    缺的都是待归并科目(产成品、长期投资、委托资产、贴现、买入返售…)
  - 帐/账 异体字问题解决: 1993 工业从"缺 15 多 5"变成"缺 10 多 0", 剩下的都是真待归并
  - `scripts/coa_body_draft.py` 同步: 草案 map 也带名称与起始日
  - 验证: 现有 181 项自检不受影响
- feat[python]:本体投影层落地, 覆盖 2001 起、1993 显式拒绝
  - 新增 `labs/sta/coa_body.py`: `load_body()` + `project(regime, since)`, 本体路径的正式入口
    (`scripts/coa_body_replay.py` 改为调用它, 不再自己解析 YAML)
  - 划定覆盖范围 `SUPPORTED_FROM = 2001-01-01`: 企业会计制度 2001、民航/施工/铁路/电信/农业
    四套行业办法、CAS 2006+ 共 7 套; 早于此日一律抛 `UnsupportedForBody`, 不拿 2001 口径顶 1993
  - 1993 的 13 套行业表走原 COA 路径, 本体这条路暂不覆盖——那批要纸质材料佐证, 官方不提供早期文本
  - 新增 A181: 7 套制度逐条还原(投影集合 = 原科目表), 且 1993 投影必须被拒绝
  - DESIGN 补上"COA 本体与投影"一节; 自检区间改为 A0–A181(182 项)
  - 验证: PYTHONPATH=. python -m labs.sta.validate 182 项全绿
- docs[multi]:本体 YAML 按四位码排序, 顺带合并分段更名
  - body.yaml / coa_body_draft.yaml 按 code 升序(1001 → 6901), 不再按名称乱序
  - pending 按 类别 → 名称 排; todo 按 类别 → 名称 排
  - 顺带合并"同码且落在同一制度"的分段更名条目(1501 持有至到期投资→债权投资 等),
    本体 243 → 232 条, 结构冲突 4 → 3 条
  - 同码不同义(如 1132 在电信是营业款结算、在 CAS 是应收利息)不合并, 已列入 TODO 的
    duplicate_body_code, 共 25 组, 等人工裁决
  - 回放仍全绿: 7 套制度逐条一致
  - 验证: PYTHONPATH=. python -m labs.sta.validate 182 项全绿
- docs[multi]:本体改为"大类 → 编码"两层 map, 1001 只留一条
  - 结构: 第一层是大类(1 资产 98 条 / 2 负债 53 / 3 共同 8 / 4 所有者权益 8 / 5 成本 14 /
    6 损益 36), 第二层是四位码 → 科目。**用 map 不用 list, 同一大类下编码结构上不可能重复**
  - 1001 合并为一条: 标准名"库存现金", "现金"进 keywords, map 里保留各期编码与写法
    (1993 是 101/现金, 2006 起是 1001/库存现金)
  - 同码条目合并后 232 → 217 条; `load_body()` 负责把两层结构展平成 [{code, ...}]
  - 投影回放不变: 2026 通用版 176 条逐条一致
  - 验证: PYTHONPATH=. python -m labs.sta.validate 182 项全绿
- docs[multi]:本体只留一个文件, 生成器直接产出两层 map
  - 之前有两份: `docs/finance/coa_body_draft.yaml`(扁平) 与 `labs/sta/data/coa/body.yaml`(两层),
    容易看错文件; 现在删掉草案, 生成器直接写 body.yaml, 只有一处权威
  - `scripts/coa_body_draft.py` 输出: 大类 → 编码 两层 map; 撞码按"最新一段的写法"定 name,
    其余名称进 keywords, map 按制度合并 — 1001 只剩一条(库存现金, 关键词"现金",
    map 里 2001/2003/2004/2005 叫现金、2007 起叫库存现金、1993 是 101)
  - `scripts/coa_body_todo.py` 改读新结构; TODO 193 条(仅剩待归并, 结构冲突与撞码已清零)
  - 七套制度回放逐条一致: 2001(85) / 民航(91) / 施工(92) / 铁路(93) / 电信(90) / 农业(102) / 2026(176)
  - 验证: PYTHONPATH=. python -m labs.sta.validate 182 项全绿
- docs[multi]:本体第一层改为数字大类节点, 每类带"其他"兜底
  - 第一层键从 "资产/负债…" 改为数字 1–6: 大类本身也是科目节点(is_group: true), 可以挂余额
  - 每个大类下固定一个 "其他"(is_default: true) 作为兜底: 归不进具体科目的退到这里,
    报表归类不会因为找不到科目而丢金额; 大类节点上标 `fallback: 其他` 说明退路在哪
  - load_body() 只取带 map 的子节点, 大类节点与其元数据不参与投影
  - 生成器与 TODO 生成器同步适配; 七套制度回放仍逐条一致(85/91/176…)
  - 验证: PYTHONPATH=. python -m labs.sta.validate 182 项全绿
- fix[multi]:本体补回损益类别 pl_class
  - 之前生成本体时只留了 name/category/direction/scope/keywords/map, 把源表的 `pl_class`
    (损益类别: 经营/投资/筹资/所得税) 丢了 —— 6 大类 36 条损益科目全部为空
  - 生成器现在带上 pl_class, 撞码合并时保留非空值; 现有 45 条叶子有类别
    (经营 37 / 投资 4 / 所得税 2 / 筹资 2)
  - 头部说明同步; 回放 2026 通用版仍 176 条逐条一致
  - 验证: PYTHONPATH=. python -m labs.sta.validate 182 项全绿
- feat[multi]:本体补二级类别 sub_category
  - 一级大类下的**二级类别**: 流动资产/非流动资产、流动负债/非流动负债、共同类、所有者权益、
    成本、损益; 报表的流动/非流动归类靠它, 也是"这个科目到底算什么"的指引
  - 按编码段落推: 资产 1xxx 中 1505 以前为流动(持有待售 1481/1482 归流动), 1505 起非流动;
    负债 2xxx 中 2505 以前流动, 2505 起非流动; 其余大类本身就是类别
  - 分布: 流动资产 60 / 非流动资产 38 / 流动负债 43 / 非流动负债 10 / 共同 8 / 权益 8 /
    成本 14 / 损益 36, 合计 217
  - 推不准的(持有待售是否算流动、租赁负债是否全非流动)在脚本 docstring 里留了口子, 由人改
  - 回放 2026 通用版仍 176 条逐条一致; 182 项自检全绿
- docs[multi]:整理会计科目层级全景表(六类/双表映射/税会差异)
  - 新增 `docs/finance/coa_科目层级全景表.md`: 六张大表(资产/负债/共同/所有者权益/成本/损益),
    统一成"二级类别 → 三级类别 → 一级科目 → 明细科目 → 报表列示 → 准则/税会易错点"
  - 开头补七级结构说明与读法: 纵向六层落地, 横向三轨并行(会计账轨/报表轨/税会差异轨)
  - 内容按原文整理, 未增删科目; 表格改为标准 markdown(GitHub/most 渲染器可直接看)
  - 共 129 行表体, 覆盖 108 个一级科目条目
- feat[multi]:按层级全景表给科目定二级/三级类别
  - 新增 `labs/sta/data/coa/sub_categories.yaml`: 科目名称 → [二级类别, 三级类别],
    依据 docs/finance/coa_科目层级全景表.md, 共 96 条映射
  - 生成本体时套用: 85 条叶子同时有二级与三级类别(如 库存现金 → 流动资产/货币资金类,
    债权投资 → 非流动资产/债权投资类, 应付职工薪酬 → 流动负债/应付职工薪酬类)
  - 文档未覆盖的 132 条(主要是 1993 行业科目与金融类科目)保留按编码推导的二级类别,
    三级留空 —— 等文档补齐后再填, 不猜
  - 头部说明与字段同步; 回放 2026 通用版仍 176 条一致; 182 项自检全绿
- fix[multi]:二级类别按编码方案表的分类口径对齐
  - 该表的编码不用(1101 库存现金 vs 我们 1001), 只看它给科目定的**二级类别**
  - 与本体重名的 83 个科目里, 82 个二级类别本来就一致; 另有 7 个按它改:
    衍生工具→衍生工具类、套期工具→套期工具类、被套期项目→被套期项目类、
    清算资金往来/货币兑换→清算结算类(共同类下不再统一叫"共同类"), 营业外收支→
    直接计入当期利润的利得和损失
  - 该表两处不采纳并记在文件头: 库存股(它归留存收益, 实为权益减项)、
    递延所得税负债(它归非流动资产, 应为非流动负债)
  - 验证: PYTHONPATH=. python -m labs.sta.validate 182 项全绿
- docs[multi]:抽出 2006 科目表的核算内容与余额含义, 供二级类别判读
- docs[multi]:归档 2026 版会计科目和主要账务处理原文(2027-01-01 起上市公司执行)
- docs[multi]:换码按施行档位分, 2027 不是全国同日生效
- fix[multi]:按名称归并+同码扩码, 七套制度回放逐条一致
- docs[multi]:记下换码分档的待办与改法约束
- feat[python]:投影加日期闸, 换码按生效日生效, A181 改为按时点比对
- feat[python]:投影加档位闸, 非上市 2027 不提前换码
- feat[multi]:1462/2205 写 2027/2029/2030 三档别名, 回放按时点比
- docs[multi]:三档别名已落地, 文档同步
- feat[multi]:TODO 增列缺二级类别的科目, 共 150 条
- fix[multi]:生成器加护栏, 有 tier 别名段时拒绝重跑
- docs[multi]:换码别名独立成册, 分档施行不再手改 body.yaml
- docs[multi]:1993 的 COA 映射明确暂不做
- feat[multi]:补齐二级类别, 217 条中 216 条已定, 仅内部往来待判
- feat[multi]:二级类别全量补齐, 内部往来单列(双向按余额列示)
- docs[multi]:生成器标记冻结, body.yaml 为权威源
- feat[multi]:三级类别补齐, 238 条全部有二级与三级
- docs[multi]:建立 COA 计划表, 标明完成/进行中/待办/不做
- fix[multi]:二级类别改按会计分类, 修正存款误判
- fix[multi]:剩余 29 条按科目性质归入会计分类, 不再用流动性口径
- fix[multi]:修正代销与长期应付款的二级类别, 复核清单收窄到 3 条
- docs[multi]:计划表更新, 二级/三级类别复核已完成
- feat[python]:补齐证券保险报表与省级附加费口径, 解冻科目本体生成器
  - 科目本体: 242 → 259 条(保险 4 + 证券/保险中介 17); 生成器合并 code_aliases 的 tier 段,
    新增 NAME_ALIAS 把 25 个改名科目并回同一本体, sub_categories 改由 body 反向导出(A188)
  - 行业格式: 铁路 2004 披露、电信 2003 会企 01/02 与附表 2–5、保险中介 2004、保险 2023 会保险 01/02/03、
    证券 2000/2004 会证 01/02、2018 证券版会金融 01/02/03
  - 证券报表: 会证 03 两版、资产减值准备、利润分配、分部(业务/地区)、受托投资管理、
    所有者权益增减变动、会证股 6 张、会证合 01 呈现层
  - 税费: 教育费附加 1%/2%/3% 三档(A185); 地方教育附加 2011 年前 22 个地区省级政策
    (湖北 1.5%、江西 2010-07 起 2%、新疆兵团 1%), A197 钉边界日
  - 净投资折算差额: 4004 挂项目标签按比例转投资收益, 只转不伪造累计(A200)
  - 契约: 基表继承改为"取制度起始日有效的科目"(修 1611 同名撞车); 合并折算尾差 ≤0.05 记未分配利润
  - 文档: 新增 docs/finance/tax/、net_investment_u8.md、证券/保险/电信/铁路各制度原文归档;
    计划表、DESIGN 与 source_gaps 同步
  - 验证: python -m labs.sta.validate → A0–A205 全部通过(206 项)
- release version 0.1.9

## [0.1.8] - 2026-10-20
### Changed
- feat[python]:新增每股收益与股本登记
  - eps.py: 加权平均股数按天算, 股数变更登记"变更后的累计股数", 不写增量
  - 基本 EPS = 归母净利润 ÷ 加权股数; 稀释按契约 dilutive_shares, 未给则等于基本
  - data/report/shares.yaml 默认空: 演示主体都是有限责任公司, 附注直接写"不适用"
  - 附注新增第十一节; 登记日之前取股数、变更日倒序、重复登记一律拒绝
  - 新增 A117: 1000→1200 股加权 1100.82、基本 9.08、稀释 8.33; 无登记写不适用
  - 验证: python scripts/sta_check.py 通过(A0-A117 共 118 项)
- release version 0.1.8

## [0.1.7] - 2026-10-20
### Changed
- feat[python]:账面价值法偏差按折价/溢价分级
  - 折价超 10%: 发 BookValueDivergence 告警, 差额会抬进合并权益、污染合并价差
  - 溢价超 20%: 只记诊断, 不发告警, 差额进商誉、合并价差本身干净
  - worksheet 返回 diagnostics, 把每条边的方向与偏差留成结构化数据
  - A114 断言: 溢价场景零告警且诊断只有 premium; 折价场景必须报 S1->S2 -33.3%
  - DESIGN 改成两级阈值表, 并写明购买法已实现、告警建议可执行
  - 验证: python scripts/sta_check.py 通过(A0-A114 共 115 项)
- feat[python]:不再满足条件时退出持有待售
  - 新增 unclassify: 按"假定从未划分"计量, 重分类回 1601/1602 并冲销 1481
  - 持有期间未提的折旧一次性补提(折旧费用科目), 已计提减值随分类转回一并冲回
  - 三张凭证各管一件事, 不轧成一张轧差凭证; 按凭证号幂等, 已转回再转直接拒绝
  - 新增 A115: 净值等于"假定未划分"的金额, 6701 清零, 重复转回被拒
  - DESIGN 与模块说明同步, 待办里"不再满足条件转回"一项关闭
  - 验证: python scripts/sta_check.py 通过(A0-A115 共 116 项)
- feat[python]:未实现利润按期末结存比例拆分
  - eliminations 新增 ledgers 参数: 比例 = min(1, 买方期末存货 ÷ 本期内部购入净额)
  - 同一买方多笔内部采购按比例分摊; 全部售出时不冲回, 全部结存时全额冲回
  - 拿不到账套时退回旧口径(全额冲回), 不静默变成零
  - consolidated_summary / 合并利润表 / 年度比较 / A29 四处调用点补传账套
  - 新增 A116: 存一半冲 2500、全存冲 5000、全售不冲、无账套退回 5000
  - 验证: python scripts/sta_check.py 通过(A0-A116 共 117 项)
- release version 0.1.7

## [0.1.6] - 2026-10-20
### Changed
- fix[python]:合并报表不再跨主体抵消应交税费
  - consolidated 先按主体把应交税费轧差, 借方净额改记 TAX-ASSET 明细, 不与他人对冲
  - 报表层把该明细单列为「留抵税额」资产项, 应交税费按毛额列负债, 两侧同增
  - 报表 API 新增 extra_assets, 只用于外部送入的资产列项, 不参与科目映射
  - A107 收紧: 资产/负债抵销各等于内部往来 5300, 不再含税额轧差
  - 新增 A113: 上海留抵 1552.32 与北京应交 5892.56 各列一侧, 合并合计 331414.82/27192.56
  - 验证: python scripts/sta_check.py 通过(A0-A113 共 114 项)
- fix[python]:外币中间层投资按折算后金额抵销
  - worksheet 抵销改用 investment_at: 持有方为外币时, 长期投资按期末汇率折算,
    与资产负债表上那笔投资同口径; 此前用记账金额抵销, 资产与权益差一个折算差
  - translate_balances 增加 rate_day 参数, 供"取得日余额按当期汇率再折一次"使用
  - 外币多层持股的成分分列仍未放开: 增量口径把取得日净资产的折算差留在合并价差,
    注释写明, equity 侧继续显式拒绝
  - 验证: python scripts/sta_check.py 通过(A0-A113 共 114 项)
- feat[python]:成分归属改为按功能货币拆分后折算
  - 新增 attribute_components: 每个主体先取本币成分, 减取得日成分, 再按成分汇率折一次
  - 取得日净资产按取得日汇率固化, 其重折差归 OCI, 不再落进合并价差
  - 折算差额剔除被抵销内部投资自身的折算差, 避免同一笔汇率变动重复计量
  - worksheet 统一调用该函数, 删掉原"子节点成分差"递归与单币种分支
  - 单层/同币种自然退化: 折算率为 1、无可剔投资, 三层人民币用例与旧口径逐分相同
  - 新增 A114: 人民币基线逐分不变; 外币两层合并价差 = 商誉 280; 取得日留存只把汇率变动计入 OCI
  - 验证: python scripts/sta_check.py 通过(A0-A114 共 115 项)
- feat[python]:账面价值法投资偏差告警
  - 新增 check_book_value: 投资与"持股×取得日净资产"偏离超 10% 时发
    BookValueDivergence 告警, 不阻塞运行, 打出投资、应享净资产、持股与偏差百分比
  - 注释补上 OCI 的构成示例: 0.8×(50−35) + 0.56×50 = 12 + 28 = 40
  - A114 增加两条断言: 一致边只有商誉告警, 折价收购边必须报 -33.3%
  - DESIGN 写明告警阈值与"合并价差 -98"的拆解
  - 验证: python scripts/sta_check.py 通过(A0-A114 共 115 项)
- release version 0.1.6

## [0.1.5] - 2026-10-20
### Changed
- feat[python]:新增合并现金流量表附注
  - notes.consolidated_cashflow_note：折算政策、汇率来源、汇率影响行调节、
    内部收付抵消明细与 OCI 边界五项披露
  - 数字全部取自主表：流量/余额来自 statements.consolidated_cashflow，
    OCI-FX 余额来自 multi.consolidated，不另算一套口径
  - 政策随 rate_policy 变化（期间平均 / 交易发生日即期），期间标签与抵消
    范围随 period 走
  - 接口新增 /api/consolidations/<id>/cashflow-note，返回 JSON + markdown
  - A85 校验：政策与来源披露、五个金额与恒等式、抵消台账逐个列出、
    OCI 与合并试算一致、换政策/换期间后数字仍与主表一致
  - 文档验收编号同步到 A0–A85；验证 python scripts/sta_check.py，86 项全绿
- feat[python]:新增注销清算的结清检查与剩余财产分配
  - 新增 liquidation.py：outstanding 逐项列出未处置的非现金资产、未清偿负债、
    未结转的损益与成本（按试算平衡取数，旧制度科目码不会漏掉）
  - distribute_remainder 只在终止日执行：先要求上述事项全为零，再按各权益科目
    账面余额逐项冲销、现金按各现金科目转出；借贷必须自然相等，不做轧差
  - 分配凭证 LIQUIDATE-* 按筹资活动进入现金流量表；重复执行返回 None
  - 处置资产、清偿债务、清算费用仍是普通票据，系统不假设按账面价值变现，
    也不虚设处置损益；被合并主体走承接而不是注销分配
  - 新增 A86：干净账套分尽后现金与权益归零、四类拒绝路径（资产/成本/终止日前/
    被合并）、现金流量表列报为筹资活动、重复分配不重复出表
  - 文档验收编号同步到 A0–A86；验证 python scripts/sta_check.py，87 项全绿
- feat[python]:新增吸收合并的账面价值余额划转
  - 新增 merger.py：同一控制下把转出方的资产、负债、权益按账面价值逐科目搬到
    承接方，转出方归零，承接方等额承接，不确认损益、不产生新的计量基础
  - 与注销清算严格分开：注销是权益与现金对冲归零，合并是余额原样承继
  - 前置条件：合并日 = 生命周期终止日、承接方一致且可记账、双方本位币与会计
    制度一致、损益与成本已结转、内部往来已结清；任一项不满足直接拒绝
  - 权益按原科目承接，不在划转里重划注册资本；合并协议另有约定的单独出调整凭证
  - 转出/转入凭证 TRANSFER-OUT-* / TRANSFER-IN-* 成对生成；幂等，只有一侧入账
    视为数据缺陷
  - 新增 A87：转出方清零、承接方等额、辅助核算保留、凭证无损益科目、重复划转
    返回 None，以及承接方不符/内部往来/损益未结转三类拒绝
  - 文档验收编号同步到 A0–A87；验证 python scripts/sta_check.py，88 项全绿
- feat[python]:新增画像/生命周期/词表只读接口
  - GET /api/entities/<id>/profile：按 as_of 返回当日事实画像、推导出的准则口径、
    申报期限与全部版本段
  - GET /api/entities/<id>/lifecycle：返回状态区间、当日状态、能否记账、终止日与终期
  - GET /api/taxonomy?kind=&as_of=：分类词表按日过滤，不传 kind 返回四类全量
  - 三类资源只读，写方法返回 405；日期越界、未知词表种类返回 400；
    未知主体或没有画像/生命周期记录返回 404
  - 与契约解析同源：直接调用 profile / lifecycle / taxonomy，不另写判断
  - 新增 A88：画像口径与申报期限、活跃主体无终期、1990 年无增值税身份、
    2026 年两类齐全、越界与未知种类被拒、POST 被拒
  - 文档验收编号同步到 A0–A88；验证 python scripts/sta_check.py，89 项全绿
- feat[python]:新增持有待售非流动资产的重分类与减值
  - 科目表补 1481 持有待售资产 / 1482 持有待售资产减值准备，自 CAS 42
    施行日 2017-05-28 生效；编号取自财会〔2026〕11 号附录，标 verified: false
  - held_for_sale.classify：月末分类，先把账面价值从 1601/1602 转入 1481，
    再按「账面价值 vs 公允价值 − 出售费用」孰低确认 6701/1482 减值
  - 分类前必须已计提当月折旧，否则 1602 会被多冲一次，直接拒绝；
    决议/协议编号写入凭证来源
  - 折旧以账上 1481 分录的 sub=资产 id 为标记：分类当月照提，次月起跳过
  - 2019 a1/a2 与 2027 资产负债表增加「持有待售资产」行（1481 + 1482）
  - 新增 A89：重分类余额、减值金额、重复分类幂等、当月照提/次月停提、
    可收回净额高于账面不确认减值、非月末与未计提折旧被拒、1481 生效日、
    报表单列净额
  - 范围只做单项非流动资产；含负债的处置组、减值转回、转回固定资产、
    处置损益尚未接入
  - 文档验收编号同步到 A0–A89；验证 python scripts/sta_check.py，90 项全绿
- feat[python]:导出接报告期间
  - export_entity / export_all 增加 period：资产负债表日取区间结束日，
    利润表、现金流量表、增值税申报表都按该区间取数
  - 未给 period 时保持按月/按年行为；多年度比较只取报告日及以前的年份
  - 申报表走 filing.span，季度导出标题显示 2026-04-01~2026-06-30
  - CLI 增加 --period / --as-of / --out，可直接导出季度或自定义区间
  - 新增 A90：季度利润表/现金流/申报与内存报表逐字一致、资产负债表日、
    期间标注、未给 period 的月度行为、自定义区间标题
  - 文档验收编号同步到 A0–A90；验证 python scripts/sta_check.py，91 项全绿
- feat[python]:新增集团股权图与归母/少数股东分配
  - 新增 ownership.py / data/ownership.yaml：持股比例、表决权、生效区间、取得方式
    全部配置化，不预设全资或同一控制；支持虚拟节点与实体母公司两种根节点
  - 有效持股按路径相乘、多路径相加；同一对 parent/child 区间重叠与环状持股直接拒绝
  - 购买法边必须给出对价、可辨认净资产公允价值与 NCI 计量基础，缺一项加载即失败
  - consolidation.allocate：全额并表后按有效持股拆损益与权益；
    合并权益 = Σ成员权益 − Σ母公司对合并范围内子公司的长期股权投资，
    少数股东权益 = Σ(成员权益 × 少数股东比例)，归母权益为差额
  - 虚拟根与实体母公司走同一公式：80% 造数下两侧归母/少数股东结果逐分一致
  - 购买法在计算层显式拒绝，商誉与 PPA 调整留待下一阶段，不静默按账面价值
  - 新增 A91：有效持股、虚拟/实体根一致性、投资扣除、购买法缺 PPA、环状持股、
    缺席成员
  - 合并报表上的归母/少数股东行尚未接入；计算层已给出 parent/nci 四项
  - 文档验收编号同步到 A0–A91；验证 python scripts/sta_check.py，92 项全绿
- feat[python]:合并报表增加归母与少数股东行
  - consolidated_balance_sheet 增加 spec/ownership/currency：按股权图追加
    「归属于母公司所有者权益合计」「少数股东权益」，并校验两者之和 = 权益合计
  - consolidated_income_statement 追加归母净利润与少数股东损益（本期/本年累计），
    以合并净利润减去少数股东损益倒推归母，内部抵销差额归母承担
  - allocate 支持 currency 覆盖与本期/累计两栏，列报币种与报表一致
  - API 合并资产负债表/利润表传入 spec，接口输出同步带上归母/少数股东
  - 实体母公司的投资与子公司权益抵销工作底稿尚未接入，报表层显式拒绝，
    不出不平的表；虚拟根（当前部署）可直接出表
  - 新增 A92：80% 造数下归母 1920 / 少数股东 480、归母净利润 320 / 少数股东 80、
    两者与合计勾稽、未给 spec 时不出现新行、实体母公司被拒
  - 文档验收编号同步到 A0–A92；验证 python scripts/sta_check.py，93 项全绿
- feat[python]:实体母公司合并接入投资抵销
  - consolidation.equity_breakdown：按科目拆归母/少数股东权益
    虚拟根取成员权益 × 有效持股；实体母公司保留自身权益科目、子公司权益整体抵销、
    少数股东只留 NCI 份额
  - 合并资产负债表从资产侧剔除长期股权投资，按拆分结果重建所有者权益段，
    并校验 归母 + 少数股东 = 资产 − 负债
  - 利润表归母/少数股东行保持与资产负债表同源
  - 扁平股权（子公司之间不再互相持股）已跑通；多层持股与商誉/负商誉显式拒绝
  - A92 扩展：实体母公司资产 2400（已剔除 1511 投资）、归母 1920、少数股东 480，
    与虚拟根逐项一致；权益段按母公司自身科目列示
  - 文档验收编号保持 A0–A92；验证 python scripts/sta_check.py，93 项全绿
- feat[python]:合并权益改用多层工作底稿
  - consolidation.worksheet：自下而上逐层抵销
    调整后权益 = 自身权益 + Σ(持股 × 子公司调整后权益 − 投资)
    少数股东 = Σ[(1−持股) × 子公司调整后权益 + 子公司下层的少数股东]
  - allocate 的权益合计改用工作底稿；利润仍按有效持股分配
  - 合并资产负债表按工作底稿列示：扁平股权保留逐科目，多层持股列归母合计与少数股东
  - 长期股权投资按全部层级汇总从资产侧剔除；校验 归母 + 少数股东 = 资产 − 负债
  - A92 增加 A→B 80%、B→C 70% 用例：资产 150、归母 100、少数股东 20+30=50
  - 购买法商誉、负商誉与年内股权变动仍显式拒绝
  - 验证 python scripts/sta_check.py，93 项全绿
- feat[python]:购买法合并接入商誉与两种 NCI 基础
  - ownership.Edge 增加 nci_fair_value；完整商誉缺该值加载即失败
  - worksheet 支持 method=acquisition：
    母公司商誉 = 对价 − 持股 × 购买日可辨认净资产
    按份额 NCI = 少数股东比例 × 调整后权益
    完整商誉 NCI = NCI 公允价值 + 少数股东比例 × 购买后权益变动
  - 合并资产负债表把商誉计入 1711；资产 = 子公司净资产 + 商誉，权益仍平衡
  - 负商誉、期中取得、非实体母公司购买法均显式拒绝，不静默按账面价值
  - A93 验证：按份额商誉 20/少数股东 20；完整商誉 30/少数股东 30；
    资产分别为 120/130 且平衡；负商誉、期中取得、缺 nci_fair_value 被拒
  - 文档验收编号同步到 A0–A93；验证 python scripts/sta_check.py，94 项全绿
- feat[python]:期中取得按取得日并入损益
  - 利润表增加 since：本期与本年累计的起点都可被取得日截断
    reports.income_statement / profit_by_class / 分类口径同步支持
  - consolidation.acquisition_since 取成员的购买法并表起点；
    allocate 与合并利润表按取得日后的损益计算
  - 合并内部交易只纳入取得日后的单据，取得日前的内部购销不再抵销
  - 合并资产负债表仍按期末净资产与取得日商誉计量，报表保持平衡
  - A94 验证：1 月 250、8 月 300，7 月 1 日取得 80%
    合并净利润 300、归母 240、少数股东 60；资产 1550、归母 1240、少数股东 310
  - 负商誉、年内处置与丧失控制权仍显式拒绝
  - 文档验收编号同步到 A0–A94；验证 python scripts/sta_check.py，95 项全绿
- feat[python]:购买法支持负商誉
  - worksheet 对价低于应享有可辨认净资产份额时不再拒绝
    母公司商誉调整取 max(0, 对价 − 持股 × 可辨认净资产)
    差额作为负商誉收益，计入取得当期损益，不分配给少数股东
  - allocate 在取得日落在本期/本年时，把负商誉收益计入合并净利润与归母净利润
  - 合并利润表增加「其中：负商誉收益」并在净利润中包含
  - A93 验证：对价 70、应享有 80、持股 80%
    资产 130、归母 110、少数股东 20；净利润 10、归母 10、少数股东 0
  - 完整商誉下的负商誉仍显式拒绝，避免把 NCI 公允价值差额混入损益
  - 文档验收编号保持 A0–A94；验证 python scripts/sta_check.py，95 项全绿
- feat[python]:全处置子公司接入合并范围变动
  - 所有权边截止日即处置日：处置日前损益并入，处置日后资产负债表出表
  - 利润表增加 until，本期与本年累计都在处置日截断；内部交易按成员处置日过滤
  - 全处置要求 disposal_proceeds，且母公司处置分录带 sub='处置:<子公司 id>'
    合并层用合并处置损益替换母公司已确认数：
    合并处置损益 = 价款 − 应享有处置日净资产 − 商誉
  - 资产负债表剔除已处置成员，母公司长期股权投资已随处置转出
  - A95 验证：子公司处置前利润 200、处置价款 1200、投资成本 1000
    合并净利润 200、归母 200、少数股东 0；资产 1200、权益 1200
    处置价款 1300 时合并净利润 300；缺少处置标记被拒
  - 当前只支持 100% 全处置；含少数股东权益的处置、保留股权重计量、
    外币 OCI 结转仍显式拒绝
  - 文档验收编号同步到 A0–A95；验证 python scripts/sta_check.py，96 项全绿
- feat[python]:全处置支持少数股东权益
  - 处置成员仍并入处置日前的损益，少数股东按持股比例分配；期末权益不再包含该成员
  - allocate 增加 profit_participants：已处置成员按处置日持股参与损益分配，
    权益工作底稿仍只取期末在范围内的成员
  - 处置损益按持股比例计算应享有净资产与商誉，不再限定 100%
  - A95 增加 80% 全处置用例：
    子公司处置前利润 200、价款 960、投资 800
    合并净利润 200、归母 160、少数股东 40
    资产 1160、少数股东权益 0
  - 保留股权重计量、外币子公司 OCI 结转仍显式拒绝
  - 验证 python scripts/sta_check.py，96 项全绿
- feat[python]:支持保留股权的丧失控制权处置
  - 所有权边增加 retained_stake / retained_fair_value
  - 处置后不再控制但保留股权时：
    合并处置损益 = 价款 + 剩余股权公允价值 − 应享有处置日净资产 − 商誉
    剩余股权按公允价值重计量，差额计入合并权益
    母公司处置损益只按已处置部分计算，再用合并口径替换
  - 合并资产负债表把剩余股权从账面成本调到公允价值，资产与权益同步调整
  - A96 验证：原持股 100%、处置 60%、保留 40%
    子公司处置前利润 200、价款 700、剩余股权公允价值 500
    合并净利润 200、归母 200；资产 1200、权益 1200
    剩余股权重计量 100；缺公允价值与非 100% 持股的保留股权均拒绝
  - 当前只支持原持股 100% 的保留股权；非 100% 保留、外币 OCI 结转仍拒绝
  - 文档验收编号同步到 A0–A96；验证 python scripts/sta_check.py，97 项全绿
- feat[python]:保留股权处置支持非全资持股
  - 取消保留股权处置必须原持股 100% 的限制
  - 剩余股权按 retained_stake / 原持股比例取账面成本，与 retained_fair_value 比较
  - 合并处置损益按原持股比例计算应享有净资产与商誉，母公司损益按已处置部分计算
  - 处置前少数股东损益照常分配，处置后少数股东权益归零
  - A96 增加 80% 持股、处置 60%、保留 20% 用例：
    子公司处置前利润 200、价款 720、剩余股权公允价值 240
    合并净利润 200、归母 160、少数股东 40
    资产 1160、剩余股权重计量 40
  - 外币子公司 OCI 结转、商誉减值仍显式拒绝
  - 验证 python scripts/sta_check.py，97 项全绿
- fix[python]:补全投资收益在各期利润表的列报
  - zhunze_2019 / 2014 / 2017 / 2007 的利润表映射补 6111 投资收益
  - qiye_kuaiji_2001 补 5201 投资收益
  - 此前投资收益在利润表中整行缺失，非营业外收支的投资收益会直接漏出净利润
  - A97 验证：2026 年 6111、2006 年 5201 均进入利润表，
    投资收益 100、净利润 100
  - 文档验收编号同步到 A0–A97；验证 python scripts/sta_check.py，98 项全绿
- feat[python]:商誉减值接入合并报表
  - 所有权边增加 impairment / impairment_date / impairment_evidence
  - 工作底稿按累计减值同减商誉资产与归母权益，超额减值直接拒绝
  - 减值日期落在本期/本年时，损失计入合并净利润与归母净利润，并在利润表单列
    「其中：商誉减值损失」
  - A98 验证：对价 120、可辨认净资产 100、商誉 20、减值 5
    资产 115、归母权益 115、净利润 -5、减值损失单列 5
  - 完整商誉减值（nci_basis=fair_value）仍显式拒绝，避免 NCI 分摊错配
  - 文档验收编号同步到 A0–A98；验证 python scripts/sta_check.py，99 项全绿
- feat[python]:新增所有者权益变动表
  - 新增 equity.py：实收资本、资本公积、其他综合收益、盈余公积、未分配利润、合计
    六列；期初、净利润、OCI、投入/减少、提取盈余公积、对所有者的分配、其他、期末
  - 数字来自账簿权益余额与利润表；期末与权益合计逐分勾稽，未解释的变动单列「其他」
  - 损益未结转时拒绝出表，不做兜底
  - 导出增加 equity_statement.md，与内存报表同源；导出文件从 8 个变 9 个
  - A99 验证：期初 1000 + 净利润 200 − 分配 50 = 期末 1150；未结账被拒
  - 合并口径的归母/少数股东两列尚未接入
  - 文档验收编号同步到 A0–A99；验证 python scripts/sta_check.py，100 项全绿
- feat[python]:新增合并所有者权益变动表
  - equity.consolidated_statement：归母按成分、少数股东单列
    期初、本期净利润、其他、期末四段，期末与 allocate 的 parent/nci 逐分勾稽
  - 期初/期末权益取工作底稿，净利润取 allocate 的本期归母/少数股东损益
  - 扁平股权可逐成分列示；多层持股的逐成分分列尚未接入，显式拒绝
  - A100 验证 80% 持股：期初归母 1000 / 少数股东 200
    净利润 160 / 40，期末 1160 / 240，所有者权益合计 1400
  - 文档验收编号同步到 A0–A100；验证 python scripts/sta_check.py，101 项全绿
- feat[python]:新增现金流量表明细行
  - 新增 data/report/cashflow_lines.yaml：按对手科目把现金凭证归入标准行
    经营（销售/购买/职工/税费/其他）、投资（购建/处置/投资/收益/其他）、
    筹资（吸收投资/借款/偿还/分配/其他）
  - CashFlow 增加 lines，render 在三大类净额前列出明细
  - 明细行合计与经营/投资/筹资净额逐项勾稽
  - A101 验证：销售 1130、采购 -565、职工 -100、税费 -65、
    购建 -200、借款 300、分配 -50，三类明细合计与净额一致
  - 当前只做单主体；合并口径的内部收付逐行抵消尚未接入，合并表仍只列三类净额
  - 文档验收编号同步到 A0–A101；验证 python scripts/sta_check.py，102 项全绿
- feat[python]:合并现金流量表明细行逐笔抵消
  - 单体现金流明细随列报币种折算，合并口径的明细不再停留在原币
  - 合并明细先按成员汇总，再对每笔内部收付定位付款方/收款方的实际明细行
    付款方补回流出、收款方扣掉流入，两侧明细同步抵消
  - 内部收付抵消后，明细合计仍与经营/投资/筹资三类净额逐项勾稽
  - A102 验证 CN-GROUP：内部收付不再出现在「收到/支付其他与经营活动有关的现金」，
    明细合计 = 三类净额，三类明细分别落回各自净额
  - 文档验收编号同步到 A0–A102；验证 python scripts/sta_check.py，103 项全绿
- feat[python]:境外经营处置结转累计折算差额
  - translation 新增 translation_reserve, 取处置日累计折算差额的权益口径
  - 合并利润表按有效持股把该差额从其他综合收益转入合并处置损益, 只转归母份额
  - 合并工作底稿的权益分项补上子公司折算差额, 分项之和回到归母合计
  - 合并权益变动表把 OCI-FX 归入其他综合收益列, 不再落进未分配利润
  - 新增 A103 守护: 全资与 80% 处置、处置前 OCI 列示与权益勾稽
  - 验证: python scripts/sta_check.py 通过(A0-A103 共 104 项)
- feat[python]:新增关联方、或有事项与日后事项附注
  - 关联方关系从股权图推(母子/同受一方控制), 只列有账簿的实体, 虚拟节点不当母公司
  - 关联交易取合同主数据 counterparty_entity, 不解析凭证摘要; 未结算余额取内部往来科目
  - 或有事项契约: 概率三档决定确认或披露, 已确认金额勾稽预计负债余额
  - 日后事项契约: 事项日限制在(资产负债表日, 批准报出日], 调整事项须已在账上
  - 三节并入报表附注第八至十节, 与主表同源
  - 新增 A104-A106 守护, 验证: python scripts/sta_check.py 通过(A0-A106 共 107 项)
- feat[python]:新增分部报告附注与只读接口
  - 以会计主体为经营分部、注册地为地区分部, 对外收入与分部间收入分列
  - 抵销列 = 分部合计 − 合并数, 收入抵销须等于内部销售不含税额, 资产负债抵销对称
  - 接口新增 consolidations/<id>/segment-note, 返回表格数据与正文
  - multi 模块说明改回现状: 内部往来与内部交易已分别在试算层与报表层抵销
  - 新增 A107 守护; DESIGN 记录跨主体税额轧差的口径差异与待办
  - 验证: python scripts/sta_check.py 通过(A0-A107 共 108 项)
- feat[python]:完整商誉的减值分摊与负商誉
  - 完整商誉减值按持股比例在归母与少数股东之间分摊, 上限为完整商誉账面价值
  - 完整商誉下的负商誉按"对价 + NCI 公允价值 − 可辨认净资产"整体口径计量, 全部归归母
  - 工作底稿权益与损益同步调整, 少数股东权益随之减少, 报表仍平衡
  - 新增 A108 守护: 减值 10 时归母 -8、少数股东 -2; 负商誉 10 全归归母; 超额减值拒绝
  - 验证: python scripts/sta_check.py 通过(A0-A108 共 109 项)
- chore[python]:压测脚本接入落库与回读
  - sta_bench 改为 argparse, 新增 --store 与 --path
  - 落库/回读/增量落库分别计时, 回读张数与写入不符即报错
  - DESIGN 落地进度补压测一行, 待办去掉已完成的性能压测项
  - 验证: python scripts/sta_bench.py 20000 --store 全项输出正常
- docs[python]:修正过期说明并补齐能力清单
  - equity/statements/liquidation 的模块说明去掉"尚未接入"的旧表述, 指向现有实现
  - validate 里 A91 的注释改回它实际守护的规则: 购买法必须有实体母公司账套
  - README 能力清单补上境外经营处置结转、完整商誉减值、三节附注与分部报告
  - 验证: python scripts/sta_check.py 通过(A0-A108 共 109 项)
- test[python]:附注渲染接线与折算进位容差
  - A104 断言 notes.render 真的输出关联方/或有事项/日后事项三节, 不只是函数存在
  - A49 净利润折算改为 1 分钱容差, 与资产合计口径一致(逐行折算后相加 vs 合计÷汇率)
  - 验证: python scripts/sta_check.py 通过(A0-A108 共 109 项)
- feat[python]:合并口径导出四个报表与两节附注
  - export 新增 export_consolidation, 按合并口径落盘资产负债表/利润表/现金流量表/
    权益变动表/现金流附注/分部附注; CLI 逐口径导出, 成员缺席打印原因后跳过
  - 修正 consolidated 未按 day 取余额的问题: 全本币合并一直用"当前"余额,
    季末/期中合并报表的资产与权益对不上, 现按给定日期取试算
  - 新增 A109 守护: 文件清单、报表内容、2026Q3 期间导出、成员缺席拒绝
  - 验证: python scripts/sta_check.py 通过(A0-A109 共 110 项)
- feat[python]:多层持股的权益变动表按成分分列
  - 归母权益成分 = 母公司自身 + 子公司取得日之后增量 × 有效持股, 逐层递归累加
  - 取得日的成分直接从子公司账簿取, 不新增"可辨认净资产成分"契约
  - 负商誉按取得日应享有份额与对价之差计入未分配利润
  - 投资与应享有取得日净资产不等时单列"合并价差", 不平掉也不藏进未分配利润
  - 外币主体参与的多层持股仍显式拒绝: 增量里混着折算差额, 会把 OCI 记进未分配利润
  - 新增 A110: 三层持股 0.8×0.7, 归母 1056/少数 544 与合并报表勾稽; 合并价差场景 -100
  - 验证: python scripts/sta_check.py 通过(A0-A110 共 111 项)
- feat[python]:持有待售的减值转回与出售
  - 新增 holding: 按 sub 取 1481 原值与 1482 已计提减值, 不另存分类日快照
  - 新增 revalue: 公允价值回升转回减值, 上限为已计提额, 按凭证号幂等
  - 新增 sell: 冲平 1481/1482, 价款与净额差额进资产处置收益, 2007 前退回营业外收支
  - 已售出资产再出售直接拒绝, 同一天重放不重复入账
  - 新增 A111: 部分转回、转回上限、平价与亏损出售、幂等与拒绝
  - 验证: python scripts/sta_check.py 通过(A0-A111 共 112 项)
- docs[python]:更正外币多层持股的拒绝理由
  - 原文说"会把 OCI 记进未分配利润"不准确: 增量按两端各自期末汇率折算,
    取得日余额的折算差额既不在增量里也不在 OCI 里, 会整体落进合并价差
  - equity 注释与 DESIGN 同步改为该口径, 并写明接入前需先定的规则
  - 验证: python scripts/sta_check.py 通过(A0-A111 共 112 项)
- feat[python]:含负债的处置组按辅助核算归集
  - 科目表补 2245 持有待售负债(财会〔2026〕11号 附录 122 项, 2017-05-28 起)
  - 三套资产负债表映射补「持有待售负债」行, 与 1481/1482 并列流动项目
  - 处置组归属用 aux=('处置组:<id>',) 标记, sub 留给资产卡片号, 停折旧不受影响
  - group_balances 按标记归集资产与负债, 现金/损益/权益入组直接拒绝
  - classify_group: 资产转 1481、负债转 2245, 按整体净资产孰低计提组级减值
  - sell_group: 价款 + 承接负债 + 已提减值 − 组内资产 = 处置损益
  - 新增 A112: 组外存货不受影响, 报表分列, 减值与出售, 拒绝规则
  - 验证: python scripts/sta_check.py 通过(A0-A112 共 113 项)
- release version 0.1.5

## [0.1.4] - 2026-10-19
### Changed
- feat[python]:新增 labs/sta 全栈财务系统与 40 项契约自检
  - 契约层按日期解析制度/科目/税率/地方政策/票种/报表格式, 代码不写年份分支
  - 票据驱动: 导入管线、五类业务分录、四流勾对、稽查断言、哈希链操作日志
  - 账务: 期间锁、月末结转、年结、制度切换重分类、红冲、反结账重放
  - 核算: 附加税费、增值税申报表栏次、固定资产折旧与处置、印花税、所得税、外币折算
  - 报告: 资产负债表、利润表、现金流量表、附注、多年度比较、多主体合并与内部抵消
  - 持久化: SQLite 存票据/凭证/期间/外币头寸; 期初余额导入
  - 验收: python -m labs.sta.validate 的 A0-A39 全部通过
- docs[multi]:README 目录布局补 labs 与 STA 项目说明
  - README 目录树加入 labs/ 与 labs/sta
  - 说明实验室收纳完整可运行项目, 与 panshi 契约层分离
- feat[python]:新增 STA HTTP 接口层与 A40 接口自检
  - api.py: stdlib HTTP, 读接口覆盖资产负债表/利润表/试算平衡/增值税申报/现金流量表, 数字直接取自 reports/filing/cashflow, 不另设口径
  - 写接口 POST /api/entities/<id>/documents 走同一导入管线, 期间锁/查重/权限/主体一致性逐层拦截; 票据与凭证经 store.save_import 一次提交
  - 单页控制台只调接口, 不内嵌数据
  - documents.document_from 抽出供 YAML 与 JSON 共用; importer.remember 登记历史票据; 权限矩阵补 import 动作
  - 自检 A40: 接口报表与内存报表逐项一致, 401/404/409/422 各路径生效
  - 验证: python -m labs.sta.validate A0-A40 全绿
- feat[python]:STA 增加递延所得税与 A41 自检
  - deferred.py: 资产负债表债务法, 暂时性差异 = 固定资产账面价值 - 计税基础, 按 25% 确认递延所得税资产
  - assets: 卡片增加 tax_years(税法最低年限) 与 tax_accumulated; 会计 5 年 / 税法 10 年形成可抵扣差异并逐年转回
  - 科目表补 1811 递延所得税资产、2901 递延所得税负债; 2006 年无此科目, 依科目表存在性判断而非年份分支
  - period: 年末结转前补提或冲回; 所得税累计预提剔除递延凭证
  - 附注增加第六节; A38 拆分当期与递延; A24 白名单补 DEFTAX-
  - 自检 A41: 2006 不适用, 2026 差异与科目余额、报表一致
  - 验证: python -m labs.sta.validate A0-A41 全绿
- feat[python]:STA 增加 token 鉴权与账套级权限
  - auth.py: Bearer token, 用户表只存 sha256; 角色与可访问主体取自用户表, 不再信任请求头自称的身份
  - api.py: 读写接口统一校验主体范围, 主体列表按范围过滤; 未配置用户表时退回本机无鉴权模式并提示
  - 命令行建用户: python -m labs.sta.auth --user ... --role ... --entities ...
  - 用户表 labs/sta/data/auth/users.yaml 加入 .gitignore, 明文 token 不落库
  - 自检 A42: 无 token 或伪造 token 401, 跨主体 403, 审核角色越权 403, 列表按范围过滤, 用户表仅存哈希
  - 验证: python -m labs.sta.validate A0-A42 全绿
- feat[python]:STA 持久化增加 WAL 与版本号乐观锁
  - store: 开启 WAL 与 busy_timeout, 新增 ledger_state 版本表; 写账套前校验版本, 过期抛 StoreConflict
  - ledger: 增加 version 字段, 由 Store 维护, 不参与 digest
  - api: 录票前预检版本, 落库冲突返回 409 并以库为准丢弃内存改动, 避免内存与库分叉
  - store 演示入口清理 -wal/-shm 残留
  - 自检 A43: 两连接各持旧版本, 后写者被拒且不落库, 版本号递增, WAL 生效
  - 验证: python -m labs.sta.validate A0-A43 全绿
- feat[python]:STA 账簿增加记账本位币维, 支持多币种票据
  - fx: 汇率表改为多币种(USD/HKD), 以 CNY 为报价基准, 任意两币种按 CNY 套算; rate/convert 显式带币种
  - Entity 增加 currency(默认 CNY), 库表随之迁移; 建账时写入 Ledger.currency
  - importer: 原币与本位币不同才折算, 外币头寸按原币登记; 本位币业务不产生头寸
  - revalue/close_all: 按账套本位币重估; close_all 新增 until, 可把期间推进到指定年份
  - multi: 发现不同本位币的合并直接报错, 不静默相加(报表折算列入待办)
  - 自检 A44: USD 本位币实体收 CNY 10000 与 HKD 50000, 验证折算、头寸、期末重估与报表平衡
  - 验证: python -m labs.sta.validate A0-A44 全绿
- feat[python]:STA 增加合并报表折算与 A45 自检
  - translation.py: 资产/负债按期末汇率、实收资本按历史汇率、损益按期间平均汇率折成列报币种
  - 折算差额列「外币报表折算差额」(其他综合收益), 只在合并工作底稿列示, 不回写账簿
  - multi.consolidated: 混币主体先折算再相加; 内部往来因汇率产生的差额转入折算储备, 同币种仍严格轧平
  - multi.consolidated_summary: 收入/成本/利润按平均汇率、存货按期末汇率, 输出 translation_reserve
  - 自检 A45: USD 子公司折 CNY, 资本用历史汇率 6.9、差额 10200, 合并试算归零, 汇总折算储备一致
  - 验证: python -m labs.sta.validate A0-A45 全绿
- fix[python]:STA 控制台补 token 输入, 适配鉴权模式
  - 页面顶部增加 token 输入, 存 localStorage, 所有请求带 Authorization 头
  - 401 时提示输入 token 而不是静默失败; 初始化失败落到错误区
  - README 补充启用鉴权后的使用说明
  - 验证: python -m labs.sta.validate A0-A45 全绿; 页面返回并含 token 逻辑
- docs[python]:更新 STA 定位为溯源式记账引擎
  - 标题与概述改为 Source-Traceable Accounting / 溯源式记账引擎, 无源不入账, 入账必可溯
  - 补充溯源链: Document.id -> Voucher.doc_id -> Line.account -> Report.Row
  - labs 索引与根 README 目录说明同步新定位
  - 修正 README 中验收清单范围的陈旧引用(A0-A12 -> A0-A45)
- docs[python]:补充 STA 的自适应原则: 历史凭证与报表用当时制度
  - DESIGN 新增「双约束: 溯源 + 自适应」: 溯源管来源, 自适应管版本
  - 明确自适应是会计事实的还原要求, 不是兼容多版本的技术开关
  - 落法: 凭证日期决定制度/科目/税率/票种/报表格式; 无"当前版本"入口与最新版兜底; 废止封口不删除
  - README 同步一句原则说明
- docs[python]:细化自适应的定义: 当时当地的财税法规与官方指导意见
  - 自适应从"按当时制度"扩为"当时当地": 会计制度、科目、报表格式、税种税率、地方优惠、票种、征管口径
  - 时间维度由凭证日期决定, 地域维度由主体属地决定, 两者都命中才取规则
  - 补两条硬约束: 无"按最新/按全国"兜底; 地方仅在 delegated 税目内调整
  - README 与根目录说明同步
- docs[python]:把「自适应」统一为「时点适用」, 贴合会计与审计语汇
  - README 第二条原则改写: 适用业务发生时点与主体所属地的有效制度, 不以现行准则重述历史
  - 能力条目 制度自适应 -> 制度时点适用; 目录注释 按日期解析 -> 按时点解析
  - DESIGN 双约束改名, 正文与核心命题统一为"业务发生时点", 去掉"套用/自适应"的技术感
  - 代码 docstring 与接口页标题同步: asof/contracts/reports/rules/__init__/api
  - 验证: python -m labs.sta.validate A0-A45 全绿; 页面无"自适应"残留
- fix[python]:STA 修复主体隔离缺口, 资产/合同/付款/票据归属不再跨账套
  - 固定资产卡片加 org, 折旧按主体计提; 附注只列本主体卡片
  - 合同与付款加 org, 印花税、四流一致、合同闸门均按主体取数
  - 票据 entity 改为必填, 导入时校验票据主体与账套一致
  - comparison 演示不再把两主体票据混进一本账, 也不再硬编码 310000
  - A20 增加反向断言: 北京合同的印花税不得计到上海主体
  - 验证: python -m labs.sta.validate A0-A45 全绿
- feat[python]:STA 增加注册地/本币与合并列报币种
  - jurisdiction.py + data/jurisdictions.yaml: 本币按财税口径取注册地法定货币(CNY/HKD/GHS/USD), 记账本位币必须一致
  - Entity 增加 jurisdiction 与 functional_currency, 库表迁移补列
  - 合同/付款/票据必带币种; 新增 fx_rate 录入汇率, 折算时优先于汇率表; 印花税按合同币种折算
  - consolidation.py + data/consolidations.yaml: 列报币种与第二币种属于合并口径, 不挂在会计主体上; 加纳虚拟汇总配置 GHS + CNY
  - 合同与发票币种不一致由四流一致检出
  - 自检 A46/A47: 注册地与本币约束、录入汇率生效、双币合并各自归零
  - 验证: python -m labs.sta.validate A0-A47 全绿
- feat[python]:STA 会计主体支持双币口径, 法定货币记账 + 管理货币报表
  - Entity 改为 jurisdiction(决定法定货币) + management_currency(内部报表), 去掉 functional_currency
  - 账簿本位币恒为注册地法定货币(财税合规); 管理货币只用于内部报表, 不写回账簿
  - 新增 management.py: 余额表与损益的只读折算, 折算差额单列
  - store/api 同步字段, 旧库迁移补 management_currency 列
  - A46 调整: 法定货币随注册地, 管理货币可另约但必须在汇率表/注册地表内
  - A48: 账簿余额不被改写, 管理口径余额表归零, 指定回法定货币可还原
  - 验证: python -m labs.sta.validate A0-A48 全绿
- feat[python]:STA 管理币种三张报表, 纯展示层折算
  - reports: balance_sheet 支持只读余额视图与折算差额行; income_statement 支持展示汇率
  - management: 资产负债表/利润表/现金流量表按管理货币输出, 资产按期末、损益按平均、现金按各自时点
  - 折算只发生在渲染阶段, 不生成凭证、不改账簿
  - A49: 管理口径资产 = 法定口径 / 期末汇率, 报表平衡, 账簿凭证与摘要不变
  - 文档同步 A0-A49
  - 验证: python -m labs.sta.validate A0-A49 全绿
- feat[python]:STA 报表统一出口, 三张表可任意切换币种
  - statements.py: 资产负债表/利润表/现金流量表接受 currency 参数, 缺省用账簿本位币
  - 折算口径: 资产按期末、资本按历史、损益按平均、现金按各自时点
  - consolidated_balance_sheet: 合并资产负债表同样按列报币种出, 含折算差额
  - A50: 同一本账按 CNY/USD/GHS 出表, 三张表与合并报表均平衡, 账簿不变
  - 文档同步 A0-A50
  - 验证: python -m labs.sta.validate A0-A50 全绿
- feat[python]:STA 接口层统一三货币, 报表与合并接口接受 currency
  - /api/entities/<id>/{balance-sheet,income-statement,cashflow} 支持 currency, 走 statements 同一出口
  - 新增 /api/consolidations 与 /api/consolidations/<id>/balance-sheet?currency=, 按列报币种出合并表
  - 模块级 ContractError 映射为 400, 未知合并口径 404
  - A51: 接口 USD/GHS 报表与内存一致, 合并表两币种均平, 账簿不变
  - 文档同步 A0-A51
  - 验证: python -m labs.sta.validate A0-A51 全绿
- feat[python]:STA 补齐合并利润表与合并现金流量表
  - statements.consolidated_income_statement: 各主体按平均汇率折算后逐行相加, 扣内部收入成本与未实现利润
  - statements.consolidated_cashflow: 各主体按列报币种折算后相加
  - API 新增 /api/consolidations/<id>/income-statement 与 /cashflow, 支持 currency
  - A52: 合并净利润与汇总勾稽, GHS 口径折算一致, 合并现金=各主体合计, 接口可用
  - 文档同步 A0-A52
  - 验证: python -m labs.sta.validate A0-A52 全绿
- docs[multi]:登记 CAS 待补原文清单
  - 新增 docs/finance/cas/PENDING.md, 列出 2027-01-01 上市公司新列报规则及其应用指南
  - 明确现有 CAS 30 的 2006/2014 版本不能替代新规, 契约需标 verified: false
  - 补录要求: 命名、索引登记、契约状态同步
- feat[python]:STA 增加 A53 科目时点完整性检查
  - 同一制度内同一编码的生效区间不得重叠, 科目区间不得越出所属制度
  - 未来生效的科目版本合法, 不要求落在当前日期之前
  - 为 CAS 全量科目与 2027 列报新规的版本轴提供机器化护栏
  - 文档同步 A0-A53
  - 验证: python -m labs.sta.validate A0-A53 全绿
- docs[multi]:登记应用指南附录缺失, 全量科目暂不可落
  - PENDING 增加《企业会计准则——应用指南》附录(会计科目和主要账务处理)
  - 现有语料只有准则正文与解释, 无科目表附录, 按项目规则不得凭印象补录
- feat[python]:补齐企业会计制度资产类科目(批次 1)
  - 按 2006-01-01 生效的企业会计制度补资产类科目, 仅补缺失编码, 不覆盖既有记录
  - 新记录带 effective 区间与来源, 未逐字核对原文的标 verified: false
  - 科目总数增加, A0-A53 全绿
- feat[python]:补齐企业会计制度负债/权益/成本/损益科目(批次 2-5)
  - 按 2006-01-01 生效的企业会计制度补 2xxx/3xxx/4xxx/5xxx 科目, 仅补缺失编码
  - 每条带 effective 区间与来源, 未逐字核对原文的标 verified: false
  - 2211 在 2006 与 2007 含义不同(预计负债/应付职工薪酬), 本批暂不收录, 待按名称维度处理
  - 验证: python -m labs.sta.validate A0-A53 全绿
- fix[python]:A1 越界判定改为编码加名称, 恢复 2006 年 2211 预计负债
  - 编码可跨制度重名(2006 的 2211 是预计负债, 2007 的是应付职工薪酬), 仅按编码判越界会误报
  - 探针改为 (编码, 名称) 命中才判越界; 恢复 2211 收录
  - 验证: python -m labs.sta.validate A0-A53 全绿
- feat[python]:补齐 2007 准则资产类科目(批次 7)
  - 按应用指南附录补 1xxx 一般企业常用科目, 仅补缺失编码
  - effective 自 2007-01-01 起无终止日, 未逐字核对原文的标 verified: false
  - 金融/保险等特殊行业科目未纳入本批
  - 验证: python -m labs.sta.validate A0-A53 全绿
- feat[python]:补齐 2007 准则负债类科目(批次 8)
  - 补 2xxx 一般企业常用科目, 仅补缺失编码
  - 2702 未确认融资费用为负债类备抵, 方向记借
  - 未逐字核对原文的标 verified: false
  - 验证: python -m labs.sta.validate A0-A53 全绿
- feat[python]:补齐 2007 准则权益/成本/损益/共同类科目(批次 9-12)
  - 补 4xxx/5xxx/6xxx/3xxx 一般企业常用科目, 仅补缺失编码
  - 新增资本公积、盈余公积、库存股、研发支出、其他业务收支、公允价值变动、投资收益、资产减值损失等
  - 未逐字核对原文的标 verified: false; 金融保险专用科目仍不在本批
  - 验证: python -m labs.sta.validate A0-A53 全绿
- feat[python]:补充新收入准则的合同资产与合同负债(批次 13)
  - 1124 合同资产、2204 合同负债, effective 自 2021-01-01(非上市企业执行日)
  - 仅收录可确认的编码, 未逐字核对原文的标 verified: false
  - 验证: python -m labs.sta.validate A0-A53 全绿
- feat[python]:2019 报表格式补齐其他收益/信用减值损失/资产处置收益
  - 按 2019 一般企业财务报表格式增加三个行项目
  - 科目映射暂空, 编码待应用指南附录确认后回填; 不做猜测
  - A22 增加三行存在性校验
  - 验证: python -m labs.sta.validate A0-A53 全绿
- feat[python]:2014 修订报表格式, 增加其他综合收益行
  - formats 拆出 fmt_2014(2014-07-01 ~ 2018-12-31), 对应 CAS 30 2014 修订
  - 新增 zhunze_2014.yaml, 在 2007 格式基础上增加"其他综合收益的税后净额"
  - 科目映射暂空, 待应用指南确认后回填
  - A22 增加 2014/2006 格式边界断言
  - 验证: python -m labs.sta.validate A0-A53 全绿
- feat[python]:2017 修订报表格式, 增加其他收益/信用减值/资产处置收益
  - formats 增加 fmt_2017(2018 全年), 对应财会〔2017〕30 号一般企业报表格式
  - 新增 zhunze_2017.yaml, 在 2014 格式上增加三行
  - 科目映射暂空, 待应用指南确认
  - 验证: python -m labs.sta.validate A0-A53 全绿
- feat[python]:报表格式增加适用范围 scope, 按主体是否上市命中
  - Entity/Ledger 增加 listed; formats 支持 scope: listed|all
  - _format_of 按日期与适用范围筛选, 同区间优先命中 listed 专用版本
  - fmt_2017 标记 scope: listed, fmt_2014 覆盖到 2018-12-31 兜底
  - A54: 2018 年上市公司命中 2017 版, 非上市仍用 2014 版; 2019 统一
  - 验证: python -m labs.sta.validate A0-A54 全绿
- fix[python]:P0 修复 listed 未入库与合并两表接口越权
  - store.entities 增加 listed 列并做迁移, 保存/重载保留上市属性
  - 合并利润表/现金流量表接口补 Auth.scope 校验, 与合并资产负债表一致
  - 空行项目映射仍待科目编码, 不属本次修复
  - 验证: python -m labs.sta.validate A0-A54 全绿
- docs[multi]:收录应用指南附录会计科目原文(待结构化)
- feat[python]:按应用指南附录补齐 2007 全部 156 个会计科目
  - 从财会〔2006〕18 号附录 PDF 解析出 156 个科目(资产/负债/共同/权益/成本/损益)
  - 与现有科目表比对后补入 59 个缺失编码, 含金融、保险等专用科目
  - 方向按科目性质推断: 备抵记贷、未确认融资费用记借、库存股记借、收入收益记贷
  - 全部标 verified: false, 待逐条对照原文复核
  - 验证: python -m labs.sta.validate A0-A54 全绿
- docs[multi]:应用指南附录状态更新为已结构化
- feat[python]:补入新租赁准则科目, 编码采用系统自定并注明来源
  - 指南只规定科目名称与账务处理, 不规定编号; 按项目规则不冒充官方编码
  - 新增使用权资产/累计折旧/减值准备、租赁负债、融资租赁资产、应收融资租赁款等
  - effective 自 2021-01-01(非上市企业执行日), source 注明编码为本系统自定
  - 验证: python -m labs.sta.validate A0-A54 全绿
- fix[python]:修正 5402 工程结算方向为贷
  - 按应用指南“主要账务处理”核对 118 个科目的期末余额方向, 117 条一致
  - 5402 工程结算应为贷方余额, 原按成本类统一判为借, 现修正
  - 验证: python -m labs.sta.validate A0-A54 全绿
- docs[multi]:归档应用指南附录 PDF 并补充修订来源
- feat[python]:补 2014/2017 新增科目并回填报表映射
  - 其他综合收益 4003、其他收益 6117、资产处置收益 6115、信用减值损失 6702
  - 编码按项目规则由系统自定, source 注明指南未规定编号
  - 2014/2017/2019 报表中对应行项目的空映射回填为实际科目
  - 验证: python -m labs.sta.validate A0-A54 全绿
- docs[multi]:收录会计科目修订征求意见稿及起草说明
- feat[python]:新增准则巡检脚本与 cas 资料入口索引
- docs[multi]:登记 CAS 30 2026 修订及分层施行时间
- feat[python]:主体范围扩为三档, 报表格式按上市地命中
- feat[python]:属地按 ISO 3166-2 建表并支持按日期解析
- feat[python]:票据按发生日期取主体属地, 支持属地沿革
- feat[python]:结转按月取主体属地, 附加税费随属地沿革切换
- feat[python]:税率增加税务机关与国库字段, 分录增加属地留痕
- docs[multi]:收录2019年度一般企业财务报表格式两份附件
- feat[python]:主体增加新准则执行状态维度, 供2019两版格式命中
- feat[python]:按2019年两份附件拆分 a1/a2 利润表格式
- feat[python]:分录增加辅助核算维度, 研发费用与利息收支按辅助核算取数
- feat[python]:新增利息支出与研发费用事件, 分录按辅助核算打标
- test[python]:补2019年利息与研发费用票据
- fix[python]:报表其中项标记 memo, 不参与合计避免重复计算
- test[python]:增加A56辅助核算断言
- feat[python]:损益科目增加类别维度并加A57覆盖率断言
- fix[python]:补齐剩余损益科目类别, A57转绿
- feat[python]:利润表按损益类别汇总, 加A58勾稽
- feat[python]:新增分类口径利润表并加A59, 与旧格式勾稽
- feat[python]:2027三档格式接入分类利润表, 修正格式优先级
- test[python]:A60 补齐非上市2030分层断言
- feat[python]:新增2027资产负债表项目映射与渲染
- fix[python]:2027映射承接重分类规则, A61恢复合计断言
- fix[python]:留抵税额列示其他流动资产, A61收紧零未映射断言
- docs[python]:同步2027列报与A0-A61进度
- chore[python]:新增STA自检门禁脚本
- feat[python]:2019资产负债表接入项目映射, 加A62勾稽
- feat[python]:2019附件2资产负债表项目名对齐
- test[python]:增加A63合并现金流量表勾稽
- chore[python]:新增凭证量级压测脚本
- fix[python]:压测脚本补齐仓库根路径
- feat[python]:合并现金流量表增加内部收付抵消与A64校验
  - 新增 internal_receipt / internal_payment 业务与规则表, 双边各记货币资金与内部往来, 不确认损益
  - 新增 data/flows/internal_settlements.yaml 台账, 逐笔绑定 payer_doc / payee_doc, 抵消必须落到双边凭证
  - statements.consolidated_cashflow 按两侧各自分类分别扣减, CashFlow 携带 offsets 抵消明细
  - A64 校验双边凭证溯源、分类合计与期末现金不受抵消影响; A49 折算比较放行 1 分钱进位差
  - 验证: python scripts/sta_check.py 65 项全绿
- refactor[python]:删除 internal_balances 重复定义并校正设计文档现状
  - multi.py 同名函数重复两遍, 删除后者, 行为不变
  - DESIGN.md 验收清单补齐 A54–A64, 与 validate.py 的 65 项一致
  - 多主体条目去掉"未做内部往来抵消", 改述内部往来/内部交易/内部收付三类抵消
  - TODO 去掉已完成的"单法人、本币起做", 改为尚未接入的合并深度与框架维度
  - 验证: python scripts/sta_check.py 65 项全绿
- refactor[python]:A64 补分类与完整性校验并清理死代码
  - A64 按台账年份逐年验证, 不再硬编码 2026
  - A64 核对凭证实际归类与台账两侧分类是否一致, 台账不能把经营收付写成投资
  - A64 反向检查: 带内部往来的现金凭证未登记台账即失败, 漏一笔就少抵消一笔
  - cashflow._classify 更名 classify, 供校验复用
  - 删除 multi.py 无引用的 _same_currency 与未使用的 Iterable
  - README/DESIGN 验收编号统一为 A0–A64
  - 验证: python scripts/sta_check.py 65 项全绿
- refactor[python]:内部收付抵消改按原币单次折算
  - 同一张原始票据两侧原币金额必然相同, 抵消按台账原币折一次, 两侧抵消同一个数
  - 删除按各主体本位币分别折算再折列报币种的路径, 跨币种时不再折出两个金额
  - CashOffset 由 outflow/inflow 收敛为单一 amount; 两侧分类仍分别扣减
  - A64 改按原币核对: 凭证本位币金额折回台账原币再比, 并校验收付方向
  - 验证: python scripts/sta_check.py 65 项全绿
- feat[python]:现金流量表补汇率变动影响行并新增A65
  - CashFlow 增加 fx_effect, 净增加额 = 三类净额 + 汇率影响
  - 折算口径: 流量按期间汇率、现金余额按报表日官方即期(经人民币套算), 差额单列
  - 合并按凭证原币汇总, 内部收付抵消单一原币金额, 出表时才折列报币种
  - A37/A63/A64 恒等式改为含汇率影响; 本位币报表与同币种合并断言其为零
  - A65 用年中变动的即期曲线验证: 期末按收盘价、期初按期初价、差额可勾稽
  - 接口返回 fx_effect / change / internal_offsets
  - 文档验收编号统一到 A0–A65, DESIGN 待办移除已完成的汇率影响行
  - 验证: python scripts/sta_check.py 66 项全绿
- feat[python]:落地合并现金流量表折算契约并新增A66
  - 流量折算政策显式化: rate_policy 取 period_average(默认) / txn_date_spot, 随报表披露
  - txn_date_spot 逐张凭证按发生日即期折算, 大额离散项目不被期间均值抹平
  - FxRate 增 jurisdiction/mechanism/fixing_time, quote() 返回完整报价与缓存键
  - CashFlow 增 rate_policy 与 change, 渲染补汇率影响行与政策脚注
  - A66 校验: 未知政策被拒、余额不随政策变、汇率影响 = 期末−期初−流量、与 OCI 分通道
  - 接口接受并回显 rate_policy
  - DESIGN 新增 §13: 三档职责、计算契约、报价服务键、四条不变量、净投资边界
  - 文档验收编号统一到 A0–A66
  - 验证: python scripts/sta_check.py 67 项全绿
- feat[python]:净投资标记落合同主数据并按IAS21.45分流折算差
  - 合同主数据增 type / net_investment / counterparty_entity / effective_from / evidence
  - 内部收付台账必填 contract_id 并校验合同引用; 内部合同对两边主体都可见
  - 内部往来分录按合同打 aux「净投资」标记, 台账不再自填性质
  - 合并折算差分流: 净投资进 OCI, 普通往来进损益(期末结转利润分配), 现金影响行只由现金桥接决定
  - 修正内部往来轧差补偿的方向错误(旧代码只在 offset=0 的样例下通过, 从未被触发)
  - 内部合同不是对外应税凭证, 印花税计提跳过
  - A67 用跨境内部借贷造数验证两支分流与现金行隔离
  - DESIGN §13.4/13.5 同步为合同层口径
  - 验证: python scripts/sta_check.py 68 项全绿
- docs[python]:补充普通往来汇兑差额在合并利润表的列示缺口
  - DESIGN §13.5 记录: 该差额当前按已结转损益列在利润分配, 利润表未单列
  - 验证: 仅文档, 不影响 python scripts/sta_check.py 的 68 项结果
- feat[python]:合并利润表单列内部往来汇兑差额并新增A68
  - 合并利润表本年累计增行「内部往来汇兑差额」, 取数与合并资产负债表同一口径
  - 只有普通往来的折算差入表, 净投资那一支仍进 OCI, 不在利润表出现
  - 净利润按费用口径扣减该行, 汇兑收益为负
  - A68 用同一组跨境造数跑 net_investment 两支: 一支有行并入净利润, 一支无行
  - DESIGN 验收清单与 §13.5 同步, 文档编号统一到 A0–A68
  - 验证: python scripts/sta_check.py 69 项全绿
- feat[python]:报告期间参数化并让汇兑差额按期间增量列示
  - asof 增 Period 与 parse_period: 年 / 季 / 半年 / 月 / 单日 / 起..止(生命周期末段)
  - 利润表(单体与合并)接受 period: 本期按期间取数, 累计按会计年度起点取数
  - 合并利润表的内部交易、未实现利润、汇兑差额都按各自期间抵消, 不再写死本年累计
  - 汇兑差额按期间增量计算: 期末累计 − 期初前一日累计; 本期与累计各用各自区间
  - 本期净利润改由调整后的收入合计与成本费用合计勾稽
  - 接口 income-statement 与合并利润表接受 period 参数, 非法期间返回 400
  - A67-A69 共用一套跨境造数; A69 验证 Q3 本期/累计、9 月本期为零、自定义区间
  - 验证: python scripts/sta_check.py 70 项全绿
- feat[python]:现金流量表接入报告期间并新增A70
  - cashflow.build 接受 period: 期初取期间起始日前一日余额, 期末取期间结束日
  - 折算口径按期初/期末即期, 期间平均改为任意区间的月末即期均值(period_average_rate)
  - 合并现金流量表: 内部收付只抵消落在本期间的部分, 期间外不重复扣减
  - 管理币种现金流量表同步支持 period
  - 接口 cashflow 与合并现金流接受 period 并回显
  - A70 校验: 期初期末边界、折算后勾稽、相邻期间首尾相接、Q3 不再抵消 Q2 收付
  - DESIGN 清单与 §13.5、README 同步, 编号 A0–A70
  - 验证: python scripts/sta_check.py 71 项全绿
- chore[multi]:补齐 Rust 侧 labs 与 mpr 模块声明
  - lib.rs 增加 pub mod labs / pub mod mpr, 与 Python 侧同名包对齐
  - 两个 mod.rs 先留空, 模块内容属下一阶段
  - 验证: cargo check 通过
- docs[multi]:提交规范语言枚举去掉 go 并补上 rust
  - language 取值改为 python / rust / multi, 对齐本仓 python 为 spec、rust 为生产实现的现状
  - 明确 go 代码只是寄存在 mpr/scoring, 日后迁出, 不参与本仓语言标注
  - 跨语言示例统一改为 python,rust
  - 验证: 文档变更, 不影响 python scripts/sta_check.py 的 71 项结果
- chore[python]:pyproject 按优先级分组重排版
  - 分组顺序: 构建 → 项目元数据(名称/许可/作者/依赖) → 项目链接 → 可选依赖 → 工具
  - 作者段并入元数据组, [project.urls] 前移到可选依赖之前
  - 仅调整段落顺序与空行, 注释与键值一字未改
  - 验证: tomllib 解析前后完全一致, 注释行 diff 为空
- chore[python]:requires-python 移出许可与作者段
  - 运行环境要求与运行时依赖归为一组, 不再紧贴 PEP 639 许可声明
  - 仅移动位置与空行, 注释与键值未改
  - 验证: tomllib 解析与上一版完全一致, 注释行 diff 为空
- chore[python]:为 requires-python 补一行运行环境注释
  - 说明最低支持 Python 3.12, 低版本不保证可用
  - 仅新增一行注释, 键值未改
  - 验证: tomllib 解析通过
- fix[python]:持久化补回分录辅助核算与属地，A35 覆盖
  - store 写凭证时只序列化 科目/金额/辅助, 丢掉 aux 与 jurisdiction, 读回后辅助核算全空
  - 补写 aux/jurisdiction, 读回时恢复; 旧库缺字段按空值兼容
  - ledger.digest 纳入 aux/jurisdiction, A35 的存盘往返比对不再漏项
  - 反向验证: 故意丢 aux 时 A35 报"凭证内容与存盘前不一致"
  - 验证: python scripts/sta_check.py 71 项全绿
- feat[python]:期间覆盖分类与管理口径，合并成员缺席显式报错
  - reports.income_statement 增 rate_ytd: 本期与累计各用各自区间的平均汇率
  - profit_by_class / _classified_income 接受 period, 2027 分类表不再只认年度累计
  - statements.income_statement、income_statement_by_class、management.income_statement 同步支持 period
  - consolidation.members_missing + 接口: 合并范围成员不在账套时返回 409, 不再静默出空表
  - A71 验证分类三季度 = 累计差、两栏汇率分离、管理币种累计按累计区间
  - A72 验证成员缺席识别与虚拟合并显式报错
  - 文档验收编号统一到 A0–A72
  - 验证: python scripts/sta_check.py 73 项全绿
- perf[python]:内部往来差额只折算往来科目，凭证按doc_id增量写入
  - 合并利润表算期间汇兑差额时不再整本账折算三次, 改为只取内部往来余额 × 期末即期
  - multi 增 internal_fx_split 与带 as_of 的净投资余额, consolidated 与报表共用同一口径
  - store._write_ledger 改为按 doc_id 增量同步: 内容未变不重写, 只处理新增/变更/删除
  - 逐票录入时每存一次从"全表删除重插"降为"读一次 doc_id + 写一张凭证"
  - 验证: python scripts/sta_check.py 73 项全绿
- fix[python]:内部收付台账校验收付双方与合同对方一致
  - load_settlements 传入合同主数据时, 除存在性外还比对 counterparty_entity 与收付双方
  - A67 增加错配合同的反向用例: 对方主体对不上必须拒绝
  - 明确 contract_id 的职责: 溯源与对方校验; 净投资性质仍由余额侧单据所挂合同决定
  - 验证: python scripts/sta_check.py 73 项全绿
- feat[python]:新增主体画像与准则适用路径规则（A73）
  - profile.py: 法律形式/行业/规模/增值税身份按生效区间版本化, 准则口径由规则推导
  - 划型按《中小企业划型标准规定》(工信部联企业〔2011〕300号), 大型为中型上限之上
  - 准则适用路径: 中途达标次年 1 月 1 日转 CAS, 已转不回退, 金融/公开交易/集团内直接 CAS
  - 收购主体按被收购时形态作为首段画像, 不补算从小做起的历次升级
  - 个体工商户不参与划型, 走个体工商户会计制度; 小规模纳税人原则上按季申报
  - data/entity_profiles.yaml 收录 SH-01/BJ-01 当前画像
  - A73 覆盖个体户/小微/升级次年生效/不回退/收购大型银行/公开交易/非法取值
  - DESIGN 新增 §14, 文档编号统一到 A0–A73
  - 验证: python scripts/sta_check.py 74 项全绿
- feat[python]:增值税支持季度申报期与小规模优惠时点判定（A74）
  - filing 增 span/quarter: 任意申报区间按期初前一日留抵 + 区间合计计算
  - of() 改走 span, 单月与季度共用同一套聚合, 申报表销售额按区间取数
  - 新增 data/tax/vat_small.yaml: 月10万/季30万免征、3%减按1%, 2023-01-01 至 2027-12-31
  - small_scale_policy 按 as-of 解析, 优惠期外不豁免也不报错; 免征按季度销售额整体判定
  - A74 校验季度与三个月聚合一致、期初留抵衔接、应纳额恒等式、免征边界 30 万/30 万零 1 分
  - DESIGN §14 与验收清单同步, 编号 A0–A74
  - 验证: python scripts/sta_check.py 75 项全绿
- feat[python]:增值税申报接口支持季度期间（A75）
  - vat-return 接受 period: 季度/半年/自定义区间走 filing.span, 不传时仍按 year+month
  - 响应回显期间标签(2026Q2 / 2026-03), 早于账套首票的区间返回 404
  - 申报表渲染标题按区间显示, 不再固定写成月份
  - A75 校验接口与 filing.quarter 同源、按月路径保持兼容、早期区间 404
  - DESIGN 清单与 README 同步, 编号 A0–A75
  - 验证: python scripts/sta_check.py 76 项全绿
- feat[python]:新增主体生命周期状态机（A76）
  - lifecycle.py: active/migrated/deregistered/revoked/merged 按生效区间版本化
  - 迁移只换属地、账簿延续; 注销/吊销/被合并后不得记账
  - 终期取终止当年 1 月 1 日至终止日; merged 必须写承接主体, migrated 必须写新属地
  - 状态按 as-of 解析, 区间重叠或未封口直接拒绝
  - data/lifecycles.yaml 收录 SH-01/BJ-01 在营状态
  - A76 覆盖注销前后、终期边界、迁移延续与属地切换、合并终止、重叠与缺字段
  - DESIGN 新增 §15, 文档编号统一到 A0–A76
  - 验证: python scripts/sta_check.py 77 项全绿
- feat[python]:分类词表按时点版本化（A77）
  - taxonomy.py + data/taxonomy.yaml: 法律形式/增值税身份/划型标准/会计制度各自带生效区间
  - 词表只回答某日存在哪些取值; 归属判断仍由 profile 负责
  - 画像加载时校验取值在区间内存在: 1990 年的小规模纳税人、1987 年前的个体工商户直接拒绝
  - 准则口径落到当日施行的制度: 2006 小型→小企业会计制度, 2013 起→小企业会计准则;
    2006 中型→企业会计制度, 2007 起→企业会计准则
  - 个体工商户 1987-09-01 起才有法定形态, 词条注明 2011 年条例更替
  - A77 覆盖 1994/1987/1994-07/2003/2011-06 各边界与超时代码拒绝
  - DESIGN §14 增分类词表区间表, 编号 A0–A77
  - 验证: python scripts/sta_check.py 78 项全绿
- feat[python]:记账闸门接入生命周期并按准则选择科目表（A78）
  - Importer 增 lifecycle: 注销/吊销/被合并之后的新票直接拒绝, 迁移期间照常入账
  - build_ledgers 与录票接口按主体传入生命周期, 不再绕过闸门
  - Book.coa 增 accounting_regime: 准则决定取哪套科目表, 与制度时间轴正交
  - 已收录: 企业会计准则(含 2006 企业会计制度); 小企业/个体户/金融未收录时显式报错, 不回退 CAS
  - A78 校验: 2006 可取企业会计制度、2007 起禁止、未收录准则报错、注销前后与迁移当日
  - DESIGN §14/§15 与 README 同步, 编号 A0–A78
  - 验证: python scripts/sta_check.py 79 项全绿
- chore[python]:演示账套画像暂标 medium 对齐 CAS 科目表
  - SH-01 / BJ-01 的 scale 由 small 改为 medium, 与当前只收录 CAS 科目表的现实对齐
  - ProfileEra 增 note 字段, 两条画像写明"演示账套, 待小企业科目表到位后改回 small"
  - A73 改为断言演示账套走 CAS、规模为 medium 且必须带原因注解, 防止画像与账套假一致
  - DESIGN §14 记录临时口径与回退条件
  - 验证: python scripts/sta_check.py 79 项全绿
- feat[python]:收录小企业会计准则科目表并接入准则选表
  - 从财政部附录 PDF 提取 66 个科目, 编号/名称照录, 标注类别/余额方向/损益分类
  - data/coa/accounting.yaml 登记准则到科目表; Book.coa(day, small_enterprise) 2013 起可取
  - 未收录准则(个体工商户/金融)仍显式报错; 2013 年前取小企业科目表报未施行
  - A78 校验 66 个科目、关键科目名称与生效边界
  - 演示账套仍按 medium/CAS: 业务规则与报表行项目未按 5xxx 科目映射, 直接切换会产出科目表里不存在的账
  - 画像注解与 DESIGN §14 同步为"科目表已收录, 待规则与报表映射"
  - 验证: python scripts/sta_check.py 79 项全绿
- fix[python]:小企业 5403 按 2016-05-01 补更名区间（A78）
  - 5403 拆成两段: 2013-01-01~2016-04-30 营业税金及附加; 2016-05-01 起税金及附加
  - 依据财会〔2016〕22号: 科目名称调整, 房产税/土地使用税/车船税/印花税改列本科目
  - A78 增加更名前后的名称边界断言, 防止只写新名或只写旧名
  - DESIGN §2 明确原则: 规则本身必须带生效区间, 不论大小、不论是否只是更名
  - 验证: python scripts/sta_check.py 79 项全绿
- docs[multi]:重构 docs 索引并按四个来源同步准则附件
  - docs 每级目录补 README 索引: docs/、finance/、cas/、cas/attachments/
  - CAS ↔ IFRS 转换调整分录移入 cas/，索引同步
  - CAS 文档索引从 finance/README 下沉到 cas/README，同步脚本改写该处标记位
  - casc_sync 增「工作通知」栏目: 关键词筛选、征求意见稿标效力、末页 404 容错
  - 小企业准则按工作通知来源收录，附件改用财政部官方 PDF（正文 + 科目表）
  - 附件改为下载归档到 cas/attachments/，多附件逐个登记，已归档不重复下载
  - casc_watch 关键词补小企业、个体工商户、金融企业、财务报表格式
  - 已归档 106 个附件（约 27MB），正文/索引/附件链接校验 0 缺失
  - 验证: casc_sync --dry-run 156 项未变，casc_watch 正常输出
- docs[multi]:更新时间按文件时间记录，同步默认复用附件并限速
  - 更新时间优先取 HTTP Last-Modified，缺失时用本次抓取时刻，统一为 YYYY-MM-DD HH:MM:SS
  - html 页面的时间落在索引表「更新时间」列，附件落在条目的附件行
  - 同步默认复用已归档附件，只有新增或 --refresh 才重新下载
  - 条目间隔默认 0.6 秒；遇 403/429 立即停止本次抓取，避免被封 IP
  - 抓取失败不抹掉已有索引行，该行时间标「抓取失败」
  - 全量校验 156 条未变、105 个附件链接 0 缺失
- docs[multi]:为 attachments 生成文件索引并对上准则条目
  - docs/finance/cas/attachments/README.md 由脚本按各条目附件段生成: 文件 → 所属条目 → 原文 → 更新时间
  - 未归档（源站 404）单列，附所属条目与失败原因
  - 索引正则兼容附件名内含方括号的情况（如“财会[2016]22号”）
  - 105 个已归档附件全部入索引，0 个链接缺失
  - 索引随 casc_sync 每次同步重建，不手写
- feat[python]:接入小企业会计准则业务规则并守护科目映射（A79）
  - data/rules/small_enterprise 覆盖 21 类业务的 5xxx 科目映射，政策沿用基础规则
  - RuleBook 支持准则上下文：小企业账套取 5xxx 规则，其余仍走 CAS
  - Importer 按 ledger.accounting_regime(doc.issued) 选择规则；build_ledgers 挂主体画像
  - A79 校验：小企业票产出 5001、分录科目 ⊆ 小企业科目表、CAS 上下文不被污染、规则全覆盖
  - 演示账套仍为 medium/CAS：报表行项目映射尚未按 5xxx 接入
  - DESIGN/README 同步，编号 A0–A79
  - 验证：python scripts/sta_check.py 80 项全绿
- feat[python]:打通小企业准则的科目取用、报表映射与全链路（A80）
  - book.coa 的调用点改按 ledger.accounting_regime(day) 取表：报表、结转、税金、资产、折算
  - 新增小企业资产负债表/利润表行项目映射（small_balance.yaml / small_income.yaml）
  - close_all 按年度设置准则上下文，小企业不确认递延所得税
  - A80 用独立主体跑通建账→入账→结转→出表：5xxx 科目、报表平衡、净利润 7500
  - 演示主体 SH-01/BJ-01 保持 medium/CAS：已执行 CAS 按财会〔2011〕17号不得转回小企业
  - 修正 opening.validate 的签名，期初校验按账套准则取科目表
  - DESIGN/README/画像注解同步，编号 A0–A80
  - 验证：python scripts/sta_check.py 81 项全绿
- feat[python]:终止经营业务线按生效日标记并单列损益（A81）
  - Document 增 business 字段；data/discontinued.yaml 登记主体+业务线+生效日
  - posting 给该业务线的损益行打 aux「终止经营」，资产负债行不动
  - 分类利润表把带标记的损益归入「终止经营」，不重复计入经营
  - 利润表增加「其中：终止经营损益」备忘行，本期与累计各按区间汇总
  - A81 校验：生效日前不标、生效日后标、其他业务线不误标、分类与利润表金额
  - DESIGN 新增 §16，README/清单同步，编号 A0–A81
  - 验证：python scripts/sta_check.py 82 项全绿
- feat[python]:2027 附注补管理层业绩指标与调节表（A82）
  - data/report/mpm.yaml: 指标定义、来源、准则口径基础与逐项调节(科目+方向)
  - notes.management_measures 按科目区间算调节项, 输出「基础→调节→指标值」可回算表
  - 附注新增「七、管理层业绩指标」; 指标不回写报表, 只是补充口径
  - A82 校验: 基础=利润总额、调节表可回算、定义/来源非空、附注确实披露
  - DESIGN 新增 §17, README/清单同步, 编号 A0–A82
  - 验证: python scripts/sta_check.py 83 项全绿
- feat[python]:汇率报价补齐辖区/机制/定盘时点并强制法定折算（A83）
  - data/fx/rates.yaml 每条报价增加 jurisdiction / mechanism / fixing_time
  - FxBook.official_rate: only official 可用于法定折算, market_proxy 直接拒绝
  - translation.close_rate 改走 official_rate, 期间平均与期末折算一并受约束
  - GHS 定盘时点未核实, 字段留空并标注待核; 其余人民币报价记 09:15
  - A83 校验: 辖区/机制/出处齐备、rate 与 quote 一致、market_proxy 被拒
  - DESIGN §13.2 与 README 同步, 编号 A0–A83
  - 验证: python scripts/sta_check.py 84 项全绿
- feat[python]:即期汇率接入 mopr 报价并生成年度快照（A84）
  - sta.fx.quote_from_mopr: USD/HKD 走人行 PBOC, GHS 走加纳银行 BOG 并取倒数
  - 返回 rate + publish_date(定盘日) + 发布场所 + 辖区, 价与日绑定
  - FxRate 增 publish_date 字段并支持 YAML 解析
  - scripts/fx_sync.py: 按年生成汇率快照, 默认只预览, --write 才覆写; 未来日期取最新可得价
  - A84 校验: 三币种汇率/辖区/场所/机制/定盘日, 周末查询自然前溯
  - 当前 rates.yaml 仍为示例快照; 换真实快照会改变 FX 断言基线, 需单独一轮
  - DESIGN §13.2 与 README 同步, 编号 A0–A84
  - 验证: python scripts/sta_check.py 85 项全绿
- refactor[python]:明确 mopr 报价方向与直接/间接标价法口径（A84）
  - quote_from_mopr 注释写明 base 是报价币、汇率取自 base 国官方、mopr 已归一到 1 foreign = ? base
  - 返回增加 symbol 与 inverted, 记录原生报价方向(USDCNY 直接 / CNYGHS 取倒数)
  - GHS 仍以 base=GHS 单源取价后取倒数, 不跨源拼价
  - A84 增加报价符号与换算方向断言
  - DESIGN §13.2 补充直接标价法/间接标价法说明
  - 验证: python scripts/sta_check.py 85 项全绿
- refactor[python]:汇率报价按记账主体本位币选源（A84）
  - quote_from_mopr 增加 base 参数: base 就是记账主体本位币, 返回 1 外币 = ? base
  - source 按 base 自动绑定: CNY→PBOC/GHS→BOG/USD→FED/HKD→HKMA/EUR→ECB
  - 保留 BOG 以 GHS 为本币的单源回退(CNY 直连 GHS 时取倒数), 不跨源拼价
  - symbol / inverted 记录原生报价方向; 辖区随 base 走
  - A84 增加 GHS 本位币看美元(USDGHS/BOG)的用例
  - DESIGN §13.2 同步本位币与 source 映射
  - 验证: python scripts/sta_check.py 85 项全绿
- refactor[python]:A84 兼容 GHS 直连与修复前的单源回退
  - mopr 的 BOG/GHS 方向问题已确认是库 bug、正在修; 回退只作临时兼容
  - A84 改为校验语义不变量: GHS 价来自 BOG、辖区 GH、符号与换算方向一致、汇率合理
  - 直连(GHSCNY)与回退(CNYGHS 取倒数)两种路径都通过, 修复后无需改测试
  - fx.py 注释标明回退会随 mopr 修复自动失效
  - 验证: python scripts/sta_check.py 85 项全绿
- fix[python]:适配 mopr 新版汇率接口
  - mopr 0.0.102 起 exchange_rate(base, quote) 口径为 1 base = ? quote，
    as_of/source 改为关键字参数；旧调用（1 外币 = ? 本币 + 位置时间戳）已失效
  - quote_from_mopr 改按「1 外币 = ? 本位币」调用 exchange_rate(currency, base)，
    不再手工取倒数；同币种直接返回恒等报价
  - 源按币对自动路由，未挂牌时依次退到外币、本位币所属官方源，只换源不拼价；
    DataGapError 原样抛出，不退到别的源或陈旧数据
  - 带出 formation（DIRECT/INVERSE/CROSS_LOCAL/CROSS_USD）与 value_date、
    发布方；辖区跟发布方走（GHS 折 CNY 由 BOG 挂牌，辖区 GH）
  - FxRate 增加 formation 字段，fx_sync 生成快照时写入
  - A84 重写：校验币对方向、形成方式、换算方向、报价源、辖区、定盘日与同币种恒等
  - 验证：python scripts/sta_check.py，85 项全绿
- fix[python]:按 mopr 签名显式传 base/quote
  - mopr 签名为 exchange_rate(base, quote) = 1 base = ? quote，base 是表达式中
    等于 1 的一侧，quote 是折算结果
  - 本函数要「1 外币 = ? 本位币」，对应 mopr.base=外币、mopr.quote=本位币；
    两套命名里的 base 不是同一个东西，改为关键字传参并注明映射
  - A84 增加本位币 USD 的方向用例：1 CNY = ? USD 由美联储挂牌，
    与 CNY 本位币下 1 USD = ? CNY 由人行挂牌互为反向，参数写反即失败
  - 验证：python scripts/sta_check.py，85 项全绿
- feat[python]:汇率源由注册地确定并支持交叉套算
  - jurisdictions.yaml 增加 fx_source（CN→pboc、HK→hkma、GH→bog、US→fed），
    注册地成为汇率源的唯一事实源，不再让 mopr 按币对自动猜源
  - quote_from_mopr 增加 jurisdiction 参数；显式按该源取价，交叉盘由该源
    本币锚套算（CROSS_LOCAL），本币锚缺格才降美元锚（CROSS_USD）
  - 该源无腿可套时才退到币种所属官方源，以 cross_jurisdiction 留痕；
    同时返回 book_jurisdiction / source_jurisdiction / pivot / source_legs
  - 同一 EUR/USD：CN 主体经人行 CNY 锚得 1.134741（CROSS_LOCAL），
    US 主体经美联储直盘得 1.133600（DIRECT），差异可解释、可追溯
  - fx_sync 显式以 CN 主体生成快照；GHS 的辖区按发布方为 GH 而非本位币所在 CN
  - A84 重写：注册地定源、交叉盘锚点、跨辖区回退、未登记注册地直接拒绝
  - 验证：python scripts/sta_check.py，85 项全绿
- docs[python]:修正人行 GHS 与定盘路径的表述
  - 人行经 CFETS 实际公布 CNY/GHS 的中间价、参考汇率与即期价，
    此前「PBOC 无 GHS」的说法不成立；退到 BOG 是 mopr 的 PBOC 源未接该列，
    补齐后会自动回到 PBOC
  - 记录三条公布路径：中间价 / 参考汇率 09:15、即期 11:30，
    数值相同但口径与公布路径不同
  - 法定收盘价取中间价；fixing_time 不写死，mopr 的 publish_timestamp
    目前是抓取时刻而非官方定盘时刻
  - 仅改注释与设计文档，行为不变；验证 python scripts/sta_check.py，85 项全绿
- docs[python]:记录人民币参考汇率的公布路径与 GHS 样本
  - 人行经 CFETS 三条路径：中间价 09:15（主要挂牌货币）、参考汇率 11:00
    （含 GHS 等未进中间价表的货币）、即期 11:30（CFETS 口径，与中间价同值）
  - 法定收盘价取中间价；中间价未覆盖的币种取参考汇率
  - 记录样本：2026-09-30 CNY/GHS = 1.7312（参考汇率），折 1 GHS = 0.577634 CNY；
    当日 BOG 为 0.573625，相差约 0.7%，用来说明退源必须带 cross_jurisdiction
  - fixing_time 仍不写死：mopr 的 publish_timestamp 是抓取时刻，不是官方定盘时刻
  - 仅改注释与设计文档，行为不变；验证 python scripts/sta_check.py，85 项全绿
- release version 0.1.4

## [0.1.3] - 2026-10-18
### Changed
- docs[multi]:新增 docs/finance 并收录 CAS_IFRS 转换调整分录手册
  - 建立 docs/finance 目录, 按"跨品种财务口径"定位收纳财务资料
  - 收录 CAS_IFRS_转换调整分录手册.xlsx(CAS 与 IFRS 转换调整分录)
- docs[multi]:docs/finance 建文档索引并将资料改为 ASCII 文件名
  - 新增 README.md: 定位为跨品种财务口径资料, 只收原始资料与口径说明
  - 索引登记 cas_ifrs_adjusting_entries.xlsx 的主题与来源
  - 文件名由中文改为 ASCII 小写下划线, 避免脚本与跨平台工具处理麻烦
  - 改名为 git mv, 保留文件历史关系
- feat[python]:新增 casc 准则同步脚本
  - scripts/casc_sync.py 把抓取/转换/索引三件事收成单文件, 供不定期同步
  - 三个栏目(准则/解释/其他规定)配置化, 支持 --dry-run 与 --only
  - 内容未变不写盘, 末行统计新增/更新/未变/失败
  - README 索引段按 casc-index 标记重建, 标记外的手写内容不受影响
  - 附件 PDF/DOCX 转文本, 二进制只落 temp 不入库; .doc 仅登记链接
  - 站点导航与条目混排, 按导航块 URL 集合排除非条目(机构简介等)
- docs[multi]:收录企业会计准则、解释与其他规定原文及索引
  - docs/finance/cas 共 104 份 markdown: 准则 59、解释 20、其他规定 25
  - 正文取自 casc.org.cn 条目页, 章与附录提升为二级标题
  - 解释与其他规定多为印发通知, 准则正文取自附件并转成文本
  - 无法转换的 .doc 与失效附件在文末标注, 仅登记链接
  - README 新增解释与其他规定两个索引章节, 三章索引交由 casc-index 标记托管
- refactor[python,go]:把 base 与 q1x 的子目录并入 mpr
  变更概述:
  - 仓库根的 base/scoring 迁至 mpr/scoring, 根目录不再有 base/
  - q1x/base、q1x/core 迁至 mpr/base、mpr/core, q1x 包随之删除
  - python 侧绝对导入由 q1x.* 改为 mpr.*

  涉及语言与文件范围:
  - python: mpr/base 16 个文件、mpr/core 14 个文件, 其中 10 个文件的导入前缀改写
  - go: mpr/scoring 3 个源文件, 包名仍为 scoring, 无内部导入

  语义一致性:
  - 只改目录位置与导入前缀, 未触碰任何逻辑; go 侧包名、实现与测试均未改动

  验证方式:
  - python -m compileall mpr 通过
  - import mpr.base、mpr.core.waves、mpr.base.exchange 正常
  - go build ./mpr/scoring 与 go test ./mpr/scoring 通过
- chore[python]:重写 pyproject 的包清单与依赖, 清掉从 mopr 拷来的残留
  - 删除不存在的 foundations.* 包清单, packages 收敛为 mpr/mpr.base/mpr.core/panshi/panshi.data
  - 删除 package-dir 与 package-data 整段映射(包名与目录名一致, 无需映射)
  - 删除指向 mopr.tools.* 的三个入口点: mopr 是 PyPI 上的独立工具库, 入口由该包自己提供
  - 依赖按源码真实 import 重建, 补 mopr>=0.0.99(panshi.data 用其 io/config/base)
  - TA-Lib、akshare、matplotlib、tqdm 移入 optional extra full, pdfminer.six 移入 scripts
  - 验证: pip wheel 构建成功, METADATA 的 Requires-Dist 与 Provides-Extra 符合预期
- release version 0.1.3

## [0.1.2] - 2026-10-17
### Changed
- refactor[python]:日历位掩码枚举 CalendarProperty 更名 CalendarType
  - CalendarType 语义是"日历的类型"(自然日/工作日/交易日/结算日等), 原 Property 易与叠加属性混淆
  - calendar.py 内类定义、类型注解、docstring 与 MarketCalendar 全量改名
  - README 日历契约章节与示例同步为新名
  - 验证: 冒烟验证 import/select/test/latest 按位筛选与越界返回均符合预期
- feat[python]:新增 panshi 交易日历模块(规则推导 + CN 事实数据接入)
  - CalendarType 收为 WORK / EQUITY / FX 位加 WEEKEND 高位, "不在册"改用 None 表示
  - TradingCalendar 按 holidays 库清单与"名字 -> 掩码"表逐日推导, 补假按地区分
  - 新增 fact_trading_days: 读 ~/.mopr/meta/calendar 的 cn / sse 交易日序列, 历史段 EQUITY 以序列为准, 未来段仍按规则推, WORK / FX 不受影响
  - 汇市仍由规则表加 CFETS 官方休市日; 美股未接事实数据
  - 文档: holidays.md 总纲与各地区明细, holidays-chn.md 补股市口径对齐表
  - 验证: 2015 ~ 2025 年 EQUITY 与 cn 序列逐日全中(规则原本多标 2015-09-03 / 2020-01-31 / 2024-02-09 三天), 汇市逐日结果与接入前一致
- chore[python]:补充 pyright 静态检查配置
  - pyproject.toml 新增 [tool.pyright] 一节, 固定 pythonVersion 与 typeCheckingMode
  - 编辑器与本地检查按同一口径做类型分析
- release version 0.1.2

## [0.1.1] - 2026-10-16
### Changed
- feat[rust]:初始化 rust crate 于仓库根, 当前只收录 panshi
  - Cargo.toml 声明 foundations crate, [lib] path 指向仓库根的 lib.rs
  - lib.rs 只声明 pub mod panshi, 模块按同名目录展开到 panshi/mod.rs
  - .gitignore 补 Cargo.lock: 库按惯例不入库锁文件
  - 验证: cargo check 通过
- refactor[python]:日历本体改为抽象基类 Calendar, 位掩码更名 CalendarProperty
  - 新增 Calendar(ABC): mask_of/select 为抽象方法, test/latest 由其派生
  - MarketCalendar 改为 Calendar 的预计算实现, 注册表现面向 Calendar 存取
  - 原模块级 get_latest_date 删除, 查询改由日历对象自身的 latest 承担
  - 验证: py_compile 通过, 冒烟覆盖按位筛选/越界 NONE/无结果 None/ABC 不可实例化
- docs[multi]:同步 rust 布局与日历契约说明, 补写文件回读 SOP
  - README 补 Cargo.toml/lib.rs/panshi/mod.rs 布局与 cargo check 快速开始
  - README 的日历章节改写为 CalendarProperty 位掩码与 Calendar 抽象基类两层
  - AGENTS.md 增补覆写已存在文件要先删再写或回读全文的 SOP(源码被串改实例)
- docs[multi]:修正写文件 SOP 中反复复用同一路径的处理方式
  - 实测同一路径(如 .git/commit-msg.tmp)即便先删再写仍会混入上一次内容
  - 改为要求每次换新文件名, 源码覆写才用先删再写
- chore[rust]:锁定 rust 工具链版本为 1.98.1
  - rust-toolchain.toml 固定 channel 与 rustfmt/clippy 组件, profile 取 minimal
  - rustup 首次执行 cargo 命令时自动安装该版本, 保证开发/CI/生产构建一致
- feat[python]:收录跨语言标量类型契约 mpr/types
  - types.py 声明 i8/u8/../f32/f64 与 SCALAR_SPECS, 作为其它语言等价实现的唯一权威
  - 显式构造按固定位宽截断, 平台相关类型落边界统一收敛为 u64/i64
  - types.md 记录命名对齐规则、浮点饱和语义、测试清单与后续 TODO
- chore[python,rust]:统一源码版权头部为 MIT
  变更概述:
  - 三个 python 文件的 SPDX 标识由 AGPL-3.0-only 改为 MIT, 与仓库根 LICENSE 对齐
  - 两个 rust 文件补上版权与 SPDX 头部

  涉及语言与文件范围:
  - python: .githooks/commit_msg_check.py, .githooks/text_check.py, mpr/types.py
  - rust: lib.rs, panshi/mod.rs

  语义一致性:
  - 仅改动文件头部注释, 不涉及任何代码逻辑, 各语言行为不变

  验证方式:
  - python -m py_compile 三个 python 文件通过
  - cargo check 通过
- release version 0.1.1

## [0.1.0] - 2026-10-16
### Changed
- Initial commit
- feat[multi]: 暂存部分代码
- chore[multi]:新增 commit-msg 与 pre-commit 编码校验钩子
  - commit-msg 以 round-trip 反推识别 GBK/CP1252 等乱码链, 并拒绝 NUL/U+FFFD/私有区字符
  - commit-msg 追加禁止 Co-authored-by 与 Copilot/AI 署名的尾部约束
  - pre-commit 在暂存内容中拦截新混入的 BOM
  - 钩子经 core.hooksPath=.githooks 启用, Windows 下回退到 py -3 调用
- refactor[python]:重写 panshi 日历契约为基准类型加叠加属性的双枚举结构
  - CalendarKind 收窄为自然日/工作日/交易日三级互斥基准, 取值有序可比较收窄程度
  - CalendarProperty 改用 IntFlag 位掩码叠加结算日/报告日/财务日, 与基准类型正交
  - MarketCalendar 按日期升序保存与日期对齐的属性掩码, 提供 mask_of/test/select
  - 注册表键改为 (交易所代码, CalendarKind), 查询入口 get_latest_date 支持属性过滤
  - 修正原文缺失 bisect 导入、模块级调用未定义函数导致文件无法 import 的问题
  - 验证: 冒烟验证 select/test 按位筛选、越界返回 None、三级基准可比较均符合预期
- docs[multi]:新增 AGENTS.md 作业规范与 README.md 项目说明
  - AGENTS.md 约定编码前思考/简洁优先/精准修改/目标驱动执行四节作业准则
  - AGENTS.md 追加 git 提交规范: type[language]:中文摘要 主题模板与 Windows 下以 -F 传文件的约定
  - README.md 明确 python 为 spec、rust 为生产实现的双语言分工与四条一致性规则
  - README.md 声明当前仅收录 panshi(磐石), q1x/mpr/base 等为存量代码
  - README.md 记录 Rust crate 位置待定, 倾向 panshi-rs/ 与 packages 顶层并列
- refactor[python]:合并日历的类型与属性为单一 Calendar 位掩码枚举
  - CalendarKind 与 CalendarProperty 合并为 Calendar(IntFlag), 一位代表一个角色
  - 位序维持收窄关系: 自然日 < 工作日 < 交易日, 其后依次为结算日/报告日/财务日
  - 注册表维度由 (交易所, 日历类型) 收敛为按交易所单份日历, 每个日期携带角色掩码
  - get_latest_date 改以 roles 位组合过滤, select/test 同步按包含语义筛选
  - README.md 的日历章节同步为单枚举写法
  - 验证: 冒烟覆盖按位筛选/test/越界返回 NONE/无结果返回 None/位序比较, 均符合预期
- chore[python]:收录此前未跟踪的 mpr 包占位
  - mpr/__init__.py 为空占位文件, 一直未被版本管理, 补纳入仓库
  - 未在 pyproject.toml 的 packages 中登记, 暂不作为分发包
- docs[multi]:补充提交前回读临时消息文件的 SOP 与踩坑记录
  - Windows 传递约定新增第 2 步: -F 之前先 head/wc -c 回读临时文件再提交
  - 新增"临时文件必须先回读, 为什么"小节, 记录两条报文交错污染同一提交对象的实例
  - 给出污染已入库的收场三步: 重写并回读 --amend -F 后 git log 复核(仅限未 push)
  - 提交前 Checklist 追加临时文件回读核对一项
- release version 0.1.0


[Unreleased]: https://codeberg.org/quant1x/foundations/compare/v0.5.9...HEAD
[0.5.9]: https://codeberg.org/quant1x/foundations/compare/v0.5.8...v0.5.9
[0.5.8]: https://codeberg.org/quant1x/foundations/compare/v0.5.7...v0.5.8
[0.5.7]: https://codeberg.org/quant1x/foundations/compare/v0.5.6...v0.5.7
[0.5.6]: https://codeberg.org/quant1x/foundations/compare/v0.5.5...v0.5.6
[0.5.5]: https://codeberg.org/quant1x/foundations/compare/v0.5.4...v0.5.5
[0.5.4]: https://codeberg.org/quant1x/foundations/compare/v0.5.3...v0.5.4
[0.5.3]: https://codeberg.org/quant1x/foundations/compare/v0.5.2...v0.5.3
[0.5.2]: https://codeberg.org/quant1x/foundations/compare/v0.5.1...v0.5.2
[0.5.1]: https://codeberg.org/quant1x/foundations/compare/v0.5.0...v0.5.1
[0.5.0]: https://codeberg.org/quant1x/foundations/compare/v0.4.0...v0.5.0
[0.4.0]: https://codeberg.org/quant1x/foundations/compare/v0.3.1...v0.4.0
[0.3.1]: https://codeberg.org/quant1x/foundations/compare/v0.3.0...v0.3.1
[0.3.0]: https://codeberg.org/quant1x/foundations/compare/v0.2.87...v0.3.0
[0.2.87]: https://codeberg.org/quant1x/foundations/compare/v0.2.86...v0.2.87
[0.2.86]: https://codeberg.org/quant1x/foundations/compare/v0.2.85...v0.2.86
[0.2.85]: https://codeberg.org/quant1x/foundations/compare/v0.2.84...v0.2.85
[0.2.84]: https://codeberg.org/quant1x/foundations/compare/v0.2.83...v0.2.84
[0.2.83]: https://codeberg.org/quant1x/foundations/compare/v0.2.82...v0.2.83
[0.2.82]: https://codeberg.org/quant1x/foundations/compare/v0.2.81...v0.2.82
[0.2.81]: https://codeberg.org/quant1x/foundations/compare/v0.2.80...v0.2.81
[0.2.80]: https://codeberg.org/quant1x/foundations/compare/v0.2.79...v0.2.80
[0.2.79]: https://codeberg.org/quant1x/foundations/compare/v0.2.78...v0.2.79
[0.2.78]: https://codeberg.org/quant1x/foundations/compare/v0.2.77...v0.2.78
[0.2.77]: https://codeberg.org/quant1x/foundations/compare/v0.2.76...v0.2.77
[0.2.76]: https://codeberg.org/quant1x/foundations/compare/v0.2.75...v0.2.76
[0.2.75]: https://codeberg.org/quant1x/foundations/compare/v0.2.74...v0.2.75
[0.2.74]: https://codeberg.org/quant1x/foundations/compare/v0.2.73...v0.2.74
[0.2.73]: https://codeberg.org/quant1x/foundations/compare/v0.2.72...v0.2.73
[0.2.72]: https://codeberg.org/quant1x/foundations/compare/v0.2.71...v0.2.72
[0.2.71]: https://codeberg.org/quant1x/foundations/compare/v0.2.70...v0.2.71
[0.2.70]: https://codeberg.org/quant1x/foundations/compare/v0.2.69...v0.2.70
[0.2.69]: https://codeberg.org/quant1x/foundations/compare/v0.2.68...v0.2.69
[0.2.68]: https://codeberg.org/quant1x/foundations/compare/v0.2.67...v0.2.68
[0.2.67]: https://codeberg.org/quant1x/foundations/compare/v0.2.66...v0.2.67
[0.2.66]: https://codeberg.org/quant1x/foundations/compare/v0.2.65...v0.2.66
[0.2.65]: https://codeberg.org/quant1x/foundations/compare/v0.2.64...v0.2.65
[0.2.64]: https://codeberg.org/quant1x/foundations/compare/v0.2.63...v0.2.64
[0.2.63]: https://codeberg.org/quant1x/foundations/compare/v0.2.62...v0.2.63
[0.2.62]: https://codeberg.org/quant1x/foundations/compare/v0.2.61...v0.2.62
[0.2.61]: https://codeberg.org/quant1x/foundations/compare/v0.2.60...v0.2.61
[0.2.60]: https://codeberg.org/quant1x/foundations/compare/v0.2.59...v0.2.60
[0.2.59]: https://codeberg.org/quant1x/foundations/compare/v0.2.58...v0.2.59
[0.2.58]: https://codeberg.org/quant1x/foundations/compare/v0.2.57...v0.2.58
[0.2.57]: https://codeberg.org/quant1x/foundations/compare/v0.2.56...v0.2.57
[0.2.56]: https://codeberg.org/quant1x/foundations/compare/v0.2.55...v0.2.56
[0.2.55]: https://codeberg.org/quant1x/foundations/compare/v0.2.54...v0.2.55
[0.2.54]: https://codeberg.org/quant1x/foundations/compare/v0.2.53...v0.2.54
[0.2.53]: https://codeberg.org/quant1x/foundations/compare/v0.2.52...v0.2.53
[0.2.52]: https://codeberg.org/quant1x/foundations/compare/v0.2.51...v0.2.52
[0.2.51]: https://codeberg.org/quant1x/foundations/compare/v0.2.50...v0.2.51
[0.2.50]: https://codeberg.org/quant1x/foundations/compare/v0.2.49...v0.2.50
[0.2.49]: https://codeberg.org/quant1x/foundations/compare/v0.2.48...v0.2.49
[0.2.48]: https://codeberg.org/quant1x/foundations/compare/v0.2.47...v0.2.48
[0.2.47]: https://codeberg.org/quant1x/foundations/compare/v0.2.46...v0.2.47
[0.2.46]: https://codeberg.org/quant1x/foundations/compare/v0.2.45...v0.2.46
[0.2.45]: https://codeberg.org/quant1x/foundations/compare/v0.2.44...v0.2.45
[0.2.44]: https://codeberg.org/quant1x/foundations/compare/v0.2.43...v0.2.44
[0.2.43]: https://codeberg.org/quant1x/foundations/compare/v0.2.42...v0.2.43
[0.2.42]: https://codeberg.org/quant1x/foundations/compare/v0.2.41...v0.2.42
[0.2.41]: https://codeberg.org/quant1x/foundations/compare/v0.2.40...v0.2.41
[0.2.40]: https://codeberg.org/quant1x/foundations/compare/v0.2.39...v0.2.40
[0.2.39]: https://codeberg.org/quant1x/foundations/compare/v0.2.38...v0.2.39
[0.2.38]: https://codeberg.org/quant1x/foundations/compare/v0.2.37...v0.2.38
[0.2.37]: https://codeberg.org/quant1x/foundations/compare/v0.2.36...v0.2.37
[0.2.36]: https://codeberg.org/quant1x/foundations/compare/v0.2.35...v0.2.36
[0.2.35]: https://codeberg.org/quant1x/foundations/compare/v0.2.34...v0.2.35
[0.2.34]: https://codeberg.org/quant1x/foundations/compare/v0.2.33...v0.2.34
[0.2.33]: https://codeberg.org/quant1x/foundations/compare/v0.2.32...v0.2.33
[0.2.32]: https://codeberg.org/quant1x/foundations/compare/v0.2.31...v0.2.32
[0.2.31]: https://codeberg.org/quant1x/foundations/compare/v0.2.30...v0.2.31
[0.2.30]: https://codeberg.org/quant1x/foundations/compare/v0.2.29...v0.2.30
[0.2.29]: https://codeberg.org/quant1x/foundations/compare/v0.2.28...v0.2.29
[0.2.28]: https://codeberg.org/quant1x/foundations/compare/v0.2.27...v0.2.28
[0.2.27]: https://codeberg.org/quant1x/foundations/compare/v0.2.26...v0.2.27
[0.2.26]: https://codeberg.org/quant1x/foundations/compare/v0.2.25...v0.2.26
[0.2.25]: https://codeberg.org/quant1x/foundations/compare/v0.2.24...v0.2.25
[0.2.24]: https://codeberg.org/quant1x/foundations/compare/v0.2.23...v0.2.24
[0.2.23]: https://codeberg.org/quant1x/foundations/compare/v0.2.22...v0.2.23
[0.2.22]: https://codeberg.org/quant1x/foundations/compare/v0.2.21...v0.2.22
[0.2.21]: https://codeberg.org/quant1x/foundations/compare/v0.2.20...v0.2.21
[0.2.20]: https://codeberg.org/quant1x/foundations/compare/v0.2.19...v0.2.20
[0.2.19]: https://codeberg.org/quant1x/foundations/compare/v0.2.18...v0.2.19
[0.2.18]: https://codeberg.org/quant1x/foundations/compare/v0.2.17...v0.2.18
[0.2.17]: https://codeberg.org/quant1x/foundations/compare/v0.2.16...v0.2.17
[0.2.16]: https://codeberg.org/quant1x/foundations/compare/v0.2.15...v0.2.16
[0.2.15]: https://codeberg.org/quant1x/foundations/compare/v0.2.14...v0.2.15
[0.2.14]: https://codeberg.org/quant1x/foundations/compare/v0.2.13...v0.2.14
[0.2.13]: https://codeberg.org/quant1x/foundations/compare/v0.2.12...v0.2.13
[0.2.12]: https://codeberg.org/quant1x/foundations/compare/v0.2.11...v0.2.12
[0.2.11]: https://codeberg.org/quant1x/foundations/compare/v0.2.10...v0.2.11
[0.2.10]: https://codeberg.org/quant1x/foundations/compare/v0.2.9...v0.2.10
[0.2.9]: https://codeberg.org/quant1x/foundations/compare/v0.2.8...v0.2.9
[0.2.8]: https://codeberg.org/quant1x/foundations/compare/v0.2.7...v0.2.8
[0.2.7]: https://codeberg.org/quant1x/foundations/compare/v0.2.6...v0.2.7
[0.2.6]: https://codeberg.org/quant1x/foundations/compare/v0.2.5...v0.2.6
[0.2.5]: https://codeberg.org/quant1x/foundations/compare/v0.2.4...v0.2.5
[0.2.4]: https://codeberg.org/quant1x/foundations/compare/v0.2.3...v0.2.4
[0.2.3]: https://codeberg.org/quant1x/foundations/compare/v0.2.2...v0.2.3
[0.2.2]: https://codeberg.org/quant1x/foundations/compare/v0.2.1...v0.2.2
[0.2.1]: https://codeberg.org/quant1x/foundations/compare/v0.2.0...v0.2.1
[0.2.0]: https://codeberg.org/quant1x/foundations/compare/v0.1.33...v0.2.0
[0.1.33]: https://codeberg.org/quant1x/foundations/compare/v0.1.32...v0.1.33
[0.1.32]: https://codeberg.org/quant1x/foundations/compare/v0.1.31...v0.1.32
[0.1.31]: https://codeberg.org/quant1x/foundations/compare/v0.1.30...v0.1.31
[0.1.30]: https://codeberg.org/quant1x/foundations/compare/v0.1.29...v0.1.30
[0.1.29]: https://codeberg.org/quant1x/foundations/compare/v0.1.28...v0.1.29
[0.1.28]: https://codeberg.org/quant1x/foundations/compare/v0.1.27...v0.1.28
[0.1.27]: https://codeberg.org/quant1x/foundations/compare/v0.1.26...v0.1.27
[0.1.26]: https://codeberg.org/quant1x/foundations/compare/v0.1.25...v0.1.26
[0.1.25]: https://codeberg.org/quant1x/foundations/compare/v0.1.24...v0.1.25
[0.1.24]: https://codeberg.org/quant1x/foundations/compare/v0.1.23...v0.1.24
[0.1.23]: https://codeberg.org/quant1x/foundations/compare/v0.1.22...v0.1.23
[0.1.22]: https://codeberg.org/quant1x/foundations/compare/v0.1.21...v0.1.22
[0.1.21]: https://codeberg.org/quant1x/foundations/compare/v0.1.20...v0.1.21
[0.1.20]: https://codeberg.org/quant1x/foundations/compare/v0.1.19...v0.1.20
[0.1.19]: https://codeberg.org/quant1x/foundations/compare/v0.1.18...v0.1.19
[0.1.18]: https://codeberg.org/quant1x/foundations/compare/v0.1.17...v0.1.18
[0.1.17]: https://codeberg.org/quant1x/foundations/compare/v0.1.16...v0.1.17
[0.1.16]: https://codeberg.org/quant1x/foundations/compare/v0.1.15...v0.1.16
[0.1.15]: https://codeberg.org/quant1x/foundations/compare/v0.1.14...v0.1.15
[0.1.14]: https://codeberg.org/quant1x/foundations/compare/v0.1.13...v0.1.14
[0.1.13]: https://codeberg.org/quant1x/foundations/compare/v0.1.12...v0.1.13
[0.1.12]: https://codeberg.org/quant1x/foundations/compare/v0.1.11...v0.1.12
[0.1.11]: https://codeberg.org/quant1x/foundations/compare/v0.1.10...v0.1.11
[0.1.10]: https://codeberg.org/quant1x/foundations/compare/v0.1.9...v0.1.10
[0.1.9]: https://codeberg.org/quant1x/foundations/compare/v0.1.8...v0.1.9
[0.1.8]: https://codeberg.org/quant1x/foundations/compare/v0.1.7...v0.1.8
[0.1.7]: https://codeberg.org/quant1x/foundations/compare/v0.1.6...v0.1.7
[0.1.6]: https://codeberg.org/quant1x/foundations/compare/v0.1.5...v0.1.6
[0.1.5]: https://codeberg.org/quant1x/foundations/compare/v0.1.4...v0.1.5
[0.1.4]: https://codeberg.org/quant1x/foundations/compare/v0.1.3...v0.1.4
[0.1.3]: https://codeberg.org/quant1x/foundations/compare/v0.1.2...v0.1.3
[0.1.2]: https://codeberg.org/quant1x/foundations/compare/v0.1.1...v0.1.2
[0.1.1]: https://codeberg.org/quant1x/foundations/compare/v0.1.0...v0.1.1

[0.1.0]: https://codeberg.org/quant1x/foundations/releases/tag/v0.1.0
