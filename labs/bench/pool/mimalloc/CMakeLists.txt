# labs/bench/pool/mimalloc 的独立构建: 原生 CMake 工程, 不改仓库根 CMakeLists。
#
#   cmake -S labs/bench/pool/mimalloc -B build/labs-bench-pool-mimalloc -G "Visual Studio 17 2022" -A x64 \
#         -DMIMALLOC_DIR=d:/projects/c++/mimalloc
#   cmake --build build/labs-bench-pool-mimalloc --config Release
#   build/labs-bench-pool-mimalloc/Release/mimalloc-bench.exe
cmake_minimum_required(VERSION 3.20)
project(labs_mimalloc_bench LANGUAGES CXX)

set(MIMALLOC_DIR "" CACHE PATH "mimalloc 源码目录 (含 CMakeLists.txt)")
if(NOT MIMALLOC_DIR)
  message(FATAL_ERROR "需要 -DMIMALLOC_DIR=<mimalloc 源码目录>")
endif()

# 只要静态库, 且不覆盖 CRT 的 malloc/free: 基准里 mimalloc 与 malloc 各测各的。
set(MI_BUILD_SHARED OFF CACHE BOOL "" FORCE)
set(MI_BUILD_STATIC ON CACHE BOOL "" FORCE)
set(MI_BUILD_OBJECT OFF CACHE BOOL "" FORCE)
set(MI_BUILD_TESTS OFF CACHE BOOL "" FORCE)
set(MI_OVERRIDE OFF CACHE BOOL "" FORCE)
add_subdirectory("${MIMALLOC_DIR}" "${CMAKE_BINARY_DIR}/mimalloc" EXCLUDE_FROM_ALL)

add_executable(mimalloc-bench bench.cpp)
target_compile_features(mimalloc-bench PRIVATE cxx_std_17)
if(MSVC)
  # 源文件是无 BOM 的 UTF-8, 显式告诉 MSVC, 避免 C4819
  target_compile_options(mimalloc-bench PRIVATE /utf-8)
endif()
target_link_libraries(mimalloc-bench PRIVATE mimalloc-static)
