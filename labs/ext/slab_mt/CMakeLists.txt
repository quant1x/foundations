# slab_mt 的 CPython 扩展构建: 原生 CMake 工程, 产物直接落进 mpr/base/。
#
#   cmake -S labs/ext/slab_mt -B build/labs-ext-slab-mt -G "Visual Studio 17 2022" -A x64
#   cmake --build build/labs-ext-slab-mt --config Release
#   python -m mpr.base.slab_mt_test
cmake_minimum_required(VERSION 3.20)
project(labs_slab_mt_ext LANGUAGES C)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)

set(SLAB_MT_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../../../mpr/base")

# pyenv 之类的 shim 不是真解释器: 用它能解析出的 sys.executable 交给 FindPython3
if(NOT Python3_EXECUTABLE)
  # Windows 上 `python` 常是 .bat shim, CMake 不能直接执行, 交给 cmd /c
  if(WIN32)
    execute_process(COMMAND cmd /c python -c "import sys; print(sys.executable)"
      OUTPUT_VARIABLE SLAB_MT_PYTHON_REAL OUTPUT_STRIP_TRAILING_WHITESPACE ERROR_QUIET)
  else()
    execute_process(COMMAND python -c "import sys; print(sys.executable)"
      OUTPUT_VARIABLE SLAB_MT_PYTHON_REAL OUTPUT_STRIP_TRAILING_WHITESPACE ERROR_QUIET)
  endif()
  if(SLAB_MT_PYTHON_REAL AND EXISTS "${SLAB_MT_PYTHON_REAL}")
    set(Python3_EXECUTABLE "${SLAB_MT_PYTHON_REAL}" CACHE FILEPATH "Python interpreter" FORCE)
  endif()
endif()
find_package(Python3 REQUIRED COMPONENTS Interpreter Development.Module)

add_library(_slab_mt MODULE "${SLAB_MT_DIR}/_slab_mt.c" "${SLAB_MT_DIR}/slab_mt.c")
target_include_directories(_slab_mt PRIVATE "${SLAB_MT_DIR}")
target_link_libraries(_slab_mt PRIVATE Python3::Module)

if(MSVC)
  # MSVC 的 C11 原子需要显式打开; 源文件是无 BOM 的 UTF-8
  target_compile_options(_slab_mt PRIVATE /experimental:c11atomics /utf-8 /W4)
endif()

# 扩展名按平台: Windows 用 .pyd, 其余按 Python 的 EXT_SUFFIX 保持 .so
if(WIN32)
  set_target_properties(_slab_mt PROPERTIES PREFIX "" SUFFIX ".pyd")
else()
  set_target_properties(_slab_mt PROPERTIES PREFIX "")
endif()

# 直接产出到包目录, `from . import _slab_mt` 即可导入; 该文件不入版本控制。
# 用生成表达式表示目录, 多配置生成器才不会追加 Debug/ Release/ 子目录。
set_target_properties(_slab_mt PROPERTIES
  LIBRARY_OUTPUT_DIRECTORY "$<1:${SLAB_MT_DIR}>"
  RUNTIME_OUTPUT_DIRECTORY "$<1:${SLAB_MT_DIR}>")
