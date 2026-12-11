cmake_minimum_required(VERSION 3.25)

# C++ 侧清单: 只收录需要 C++ 对等实现的模块。工具链为 MSVC v143 + CMake + Conan,
# 依赖与工具链生成见 conanfile.py, 预设见 CMakePresets.json。

project(foundations LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

# MSVC 并行编译时多个 CL.EXE 争用同一 .pdb, /FS 串行化写入。
if(MSVC)
    add_compile_options(/FS /W4 /utf-8)
endif()

# 单配置收敛: 默认只产 Release, 避免多配置生成器对未安装配置报错。
set(CMAKE_CONFIGURATION_TYPES Release CACHE STRING "默认仅构建 Release 单配置")
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

option(FOUNDATIONS_BUILD_TESTS "构建 C++ 单元测试" ON)

# 命令行解析: mpr/flag/flag.{hpp,cpp}, 语义见 mpr/flag/flag.md。
add_library(mpr_flag STATIC mpr/flag/flag.cpp)
target_include_directories(mpr_flag PUBLIC ${CMAKE_CURRENT_SOURCE_DIR})

# 命令行解析: mpr/argparser/*.{hpp,cpp}, 语义见 mpr/argparser/argparser.md。
add_library(mpr_argparser STATIC
    mpr/argparser/spec.cpp
    mpr/argparser/error.cpp
    mpr/argparser/parser.cpp
    mpr/argparser/help.cpp
    mpr/argparser/complete.cpp
)
target_include_directories(mpr_argparser PUBLIC ${CMAKE_CURRENT_SOURCE_DIR})

# 路径匹配: mpr/base/globmatch.{hpp,cpp}, 语义见 mpr/base/globmatch.md。
add_library(mpr_globmatch STATIC mpr/base/globmatch.cpp)
target_include_directories(mpr_globmatch PUBLIC ${CMAKE_CURRENT_SOURCE_DIR})

# 系统页大小: mpr/base/device.{h,cpp}, 语义见 mpr/base/device.md。
add_library(mpr_device STATIC mpr/base/device.cpp)
target_include_directories(mpr_device PUBLIC ${CMAKE_CURRENT_SOURCE_DIR})

# YAML 读取与保注释格式化: mpr/yaml/yaml.{h,cpp}, 语义见 mpr/yaml/yaml.md。
add_library(mpr_yaml STATIC mpr/yaml/yaml.cpp)
target_include_directories(mpr_yaml PUBLIC ${CMAKE_CURRENT_SOURCE_DIR})

# CSV 行级读写与零拷贝行构造: mpr/csv/csv.{h,cpp}, 语义见 mpr/csv/csv.md。
add_library(mpr_csv STATIC mpr/csv/csv.cpp)
target_include_directories(mpr_csv PUBLIC ${CMAKE_CURRENT_SOURCE_DIR})

# SIMD 薄封装: mpr/simd/simd_xsimd.h, 只做类型别名与转发, 语义锚点为 xsimd 14.3.0。
find_package(xsimd REQUIRED)
add_library(mpr_simd INTERFACE)
target_include_directories(mpr_simd INTERFACE ${CMAKE_CURRENT_SOURCE_DIR})
target_link_libraries(mpr_simd INTERFACE xsimd::xsimd)

# labs/bench/simd: 原生批次开销基准, 手动跑, 不进 ctest。
add_executable(mpr_simd_bench labs/bench/simd/simd_bench.cpp)
target_link_libraries(mpr_simd_bench PRIVATE mpr_simd)

# 参考值生成器: 与 xsimd 的 AVX2 + FMA 构建同口径, 并关掉隐式乘加融合
# (参考值绑定 -ffp-contract=off; MSVC 的 /fp:precise 等效)。
add_executable(mpr_simd_ref EXCLUDE_FROM_ALL mpr/simd/simd_xsimd_ref.cpp)
target_link_libraries(mpr_simd_ref PRIVATE mpr_simd)
target_compile_definitions(mpr_simd_ref PRIVATE SIMD_XSIMD_REF_BUILD)
if(MSVC)
    target_compile_options(mpr_simd_ref PRIVATE /arch:AVX2 /fp:precise)
else()
    target_compile_options(mpr_simd_ref PRIVATE -mavx2 -mfma -ffp-contract=off)
endif()

# WAL 页存储: panshi/wal/*.{h,cpp}, 语义见 panshi/wal/wal.md。只用标准库。
add_library(panshi_wal STATIC
    panshi/wal/file.cpp
    panshi/wal/wal.cpp
    panshi/wal/log.cpp
    panshi/wal/reader.cpp
    panshi/wal/pager.cpp
    panshi/wal/store.cpp
    panshi/wal/lock.cpp
)
target_include_directories(panshi_wal PUBLIC ${CMAKE_CURRENT_SOURCE_DIR})

# 时区: panshi/data/{tzdb,tzif,zone,region}.{hpp,cpp}, 语义见 panshi/data/zone.md。
# TZif 由本仓解析(标准库没有从指定目录加载的接口), libcurl / openssl / rapidjson /
# minizip 负责 tzdb 引导; 理由见 zone.md 的依赖段。
find_package(CURL REQUIRED)
find_package(OpenSSL REQUIRED)
find_package(RapidJSON REQUIRED)
find_package(minizip REQUIRED)
add_library(panshi_data STATIC
    panshi/data/tzdb.cpp
    panshi/data/tzif.cpp
    panshi/data/zone.cpp
    panshi/data/region.cpp
)
target_include_directories(panshi_data PUBLIC ${CMAKE_CURRENT_SOURCE_DIR})
target_link_libraries(panshi_data PUBLIC
    CURL::libcurl
    openssl::openssl
    rapidjson
    minizip::minizip
)

# labs/atomic: C++ / Rust / Zig 的原子操作陷阱实验, 手动跑, 不进 ctest。
add_executable(atomic_lab labs/atomic/atomic.cpp)

# labs/bench/wal: WAL 提交与 checkpoint 基准, 手动跑, 不进 ctest。
add_executable(panshi_wal_bench labs/bench/wal/wal_bench.cpp)
target_link_libraries(panshi_wal_bench PRIVATE panshi_wal)

# labs/bench/csv: CSV 解析与格式化基准, 手动跑, 不进 ctest。
# csv2 与 csv-parser 是对照用的第三方 CSV 库(都是头文件), 只被基准目标链接。
find_package(csv2 REQUIRED)
find_package(vincentlaucsb-csv-parser REQUIRED)
add_executable(mpr_csv_bench labs/bench/csv/csv_bench.cpp)
target_link_libraries(
    mpr_csv_bench
    PRIVATE mpr_csv csv2::csv2 vincentlaucsb-csv-parser::vincentlaucsb-csv-parser
)
target_include_directories(
    mpr_csv_bench
    PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/labs/bench/csv/third_party/fast-cpp-csv-parser
)
target_compile_definitions(
    mpr_csv_bench
    PRIVATE MPR_CSV_CORPUS="${CMAKE_CURRENT_SOURCE_DIR}/labs/bench/csv/corpus.csv"
            MPR_CSV_CORPUS_SINGLELINE="${CMAKE_CURRENT_SOURCE_DIR}/labs/bench/csv/corpus_singleline.csv"
)

if(FOUNDATIONS_BUILD_TESTS)
    enable_testing()
    add_executable(mpr_flag_test mpr/flag/flag_test.cpp)
    target_link_libraries(mpr_flag_test PRIVATE mpr_flag)
    add_test(NAME mpr_flag COMMAND mpr_flag_test)

    add_executable(mpr_argparser_test mpr/argparser/parser_test.cpp)
    target_link_libraries(mpr_argparser_test PRIVATE mpr_argparser)
    add_test(NAME mpr_argparser COMMAND mpr_argparser_test)

    add_executable(mpr_argparser_complete_test mpr/argparser/complete_test.cpp)
    target_link_libraries(mpr_argparser_complete_test PRIVATE mpr_argparser)
    add_test(NAME mpr_argparser_complete COMMAND mpr_argparser_complete_test)

    add_executable(mpr_globmatch_test mpr/base/globmatch_test.cpp)
    target_link_libraries(mpr_globmatch_test PRIVATE mpr_globmatch)
    add_test(NAME mpr_globmatch COMMAND mpr_globmatch_test)

    add_executable(mpr_yaml_test mpr/yaml/yaml_test.cpp)
    target_link_libraries(mpr_yaml_test PRIVATE mpr_yaml)
    add_test(NAME mpr_yaml COMMAND mpr_yaml_test)

    add_executable(mpr_csv_test mpr/csv/csv_test.cpp)
    target_link_libraries(mpr_csv_test PRIVATE mpr_csv)
    add_test(NAME mpr_csv COMMAND mpr_csv_test)

    add_executable(mpr_device_test mpr/base/device_test.cpp)
    target_link_libraries(mpr_device_test PRIVATE mpr_device)
    add_test(NAME mpr_device COMMAND mpr_device_test)

    add_executable(mpr_simd_test mpr/simd/simd_xsimd_test.cpp)
    target_link_libraries(mpr_simd_test PRIVATE mpr_simd)
    add_test(NAME mpr_simd COMMAND mpr_simd_test)

    add_executable(panshi_wal_test panshi/wal/wal_test.cpp)
    target_link_libraries(panshi_wal_test PRIVATE panshi_wal rapidjson)
    target_compile_definitions(
        panshi_wal_test
        PRIVATE PANSHI_SOURCE_DIR="${CMAKE_CURRENT_SOURCE_DIR}"
    )
    add_test(NAME panshi_wal COMMAND panshi_wal_test)

    add_executable(panshi_data_zone_test panshi/data/zone_test.cpp)
    target_link_libraries(panshi_data_zone_test PRIVATE panshi_data)
    target_compile_definitions(
        panshi_data_zone_test
        PRIVATE PANSHI_SOURCE_DIR="${CMAKE_CURRENT_SOURCE_DIR}"
    )
    add_test(NAME panshi_data_zone COMMAND panshi_data_zone_test)
endif()
