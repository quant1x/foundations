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

# 命令行解析: panshi/cli/flag.{hpp,cpp}, 语义见 panshi/cli/flag.md。
add_library(panshi_cli STATIC panshi/cli/flag.cpp)
target_include_directories(panshi_cli PUBLIC ${CMAKE_CURRENT_SOURCE_DIR})

if(FOUNDATIONS_BUILD_TESTS)
    enable_testing()
    add_executable(panshi_cli_flag_test panshi/cli/flag_test.cpp)
    target_link_libraries(panshi_cli_flag_test PRIVATE panshi_cli)
    add_test(NAME panshi_cli_flag COMMAND panshi_cli_flag_test)
endif()
