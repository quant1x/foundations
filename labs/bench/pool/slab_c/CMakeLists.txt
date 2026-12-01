# C11 slab 与 mimalloc 的独立构建: 原生 CMake 工程, 不改仓库根 CMakeLists。
#
#   cmake -S labs/bench/pool/slab_c -B build/labs-bench-pool-slab-c -G "Visual Studio 17 2022" -A x64 \
#         -DMIMALLOC_DIR=d:/projects/c++/mimalloc
#   cmake --build build/labs-bench-pool-slab-c --config Release
#   build/labs-bench-pool-slab-c/Release/slab-c-bench.exe
cmake_minimum_required(VERSION 3.20)
project(labs_slab_c_bench LANGUAGES C CXX)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

set(MIMALLOC_DIR "" CACHE PATH "mimalloc 源码目录 (含 CMakeLists.txt)")
if(NOT MIMALLOC_DIR)
  message(FATAL_ERROR "需要 -DMIMALLOC_DIR=<mimalloc 源码目录>")
endif()

set(MI_BUILD_SHARED OFF CACHE BOOL "" FORCE)
set(MI_BUILD_STATIC ON CACHE BOOL "" FORCE)
set(MI_BUILD_OBJECT OFF CACHE BOOL "" FORCE)
set(MI_BUILD_TESTS OFF CACHE BOOL "" FORCE)
set(MI_OVERRIDE OFF CACHE BOOL "" FORCE)
add_subdirectory("${MIMALLOC_DIR}" "${CMAKE_BINARY_DIR}/mimalloc" EXCLUDE_FROM_ALL)

set(SLAB_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../../../../mpr/base")
add_library(slab_c STATIC "${SLAB_DIR}/slab.c")
target_include_directories(slab_c PUBLIC "${SLAB_DIR}")

if(MSVC)
  # MSVC 的 C11 原子需要显式打开; 源文件是无 BOM 的 UTF-8
  target_compile_options(slab_c PRIVATE /experimental:c11atomics /utf-8)
endif()

set_target_properties(slab_c PROPERTIES INTERPROCEDURAL_OPTIMIZATION_RELEASE ON)

add_executable(slab-c-bench bench.cpp)
if(MSVC)
  target_compile_options(slab-c-bench PRIVATE /utf-8)
endif()
set_target_properties(slab-c-bench PROPERTIES INTERPROCEDURAL_OPTIMIZATION_RELEASE ON)
target_link_libraries(slab-c-bench PRIVATE slab_c mimalloc-static)

enable_testing()
add_executable(slab-c-test "${SLAB_DIR}/slab_test.c")
if(MSVC)
  target_compile_options(slab-c-test PRIVATE /utf-8)
endif()
target_link_libraries(slab-c-test PRIVATE slab_c)
add_test(NAME slab_c COMMAND slab-c-test)
