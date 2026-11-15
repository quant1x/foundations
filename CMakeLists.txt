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

# 命令行解析: labs/argparser/*.{hpp,cpp}, 语义见 labs/argparser/argparser.md。
add_library(labs_argparser STATIC
    labs/argparser/spec.cpp
    labs/argparser/error.cpp
    labs/argparser/parser.cpp
    labs/argparser/help.cpp
    labs/argparser/complete.cpp
)
target_include_directories(labs_argparser PUBLIC ${CMAKE_CURRENT_SOURCE_DIR})

if(FOUNDATIONS_BUILD_TESTS)
    enable_testing()
    add_executable(mpr_flag_test mpr/flag/flag_test.cpp)
    target_link_libraries(mpr_flag_test PRIVATE mpr_flag)
    add_test(NAME mpr_flag COMMAND mpr_flag_test)

    add_executable(labs_argparser_test labs/argparser/parser_test.cpp)
    target_link_libraries(labs_argparser_test PRIVATE labs_argparser)
    add_test(NAME labs_argparser COMMAND labs_argparser_test)

    add_executable(labs_argparser_complete_test labs/argparser/complete_test.cpp)
    target_link_libraries(labs_argparser_complete_test PRIVATE labs_argparser)
    add_test(NAME labs_argparser_complete COMMAND labs_argparser_complete_test)
endif()
