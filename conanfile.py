# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

# C++ 侧的 Conan 2 配方: 只负责生成 CMakeToolchain / CMakeDeps, 构建由
# CMakePresets.json 驱动。新增依赖时在此声明并同步 CMakeLists.txt 的 find_package。
#
# 依赖理由:
#   libcurl   — 取 PyPI 索引与 wheel。
#   openssl   — 校验 wheel 的 sha256。
#   rapidjson — 解析 PyPI 索引。
#   minizip   — 解 wheel(zip)。
#   xsimd     — simd 的语义锚点与 C++ 薄封装(头文件库); 版本是 pin 住 commit 的
#               快照, 需先 `conan create third_party/conan/xsimd`, 见那里的说明。

from typing import Any, cast

from conan import ConanFile

# Conan 在 __init__ 里把类属性 requires=None / settings=None 换成运行时对象,
# pyright 只能看到类体里的 None 与配方里赋的元组, 故取用时先 cast 到运行时形态。


class FoundationsRecipe(ConanFile):
    name = "foundations"
    version = "0.0.0"
    package_type = "static-library"
    settings = "os", "arch", "compiler", "build_type"
    generators = "CMakeToolchain", "CMakeDeps"

    def requirements(self):
        """依赖: 时区解析与 tzdb 引导, 以及 simd 的语义锚点。"""
        requires = cast(Any, self.requires)
        requires("libcurl/8.21.0")
        requires("openssl/3.6.4")
        requires("rapidjson/1.1.0")
        # csv2 与 csv-parser 只给 labs/bench/csv 的对照基准用, 不进生产代码。
        requires("csv2/0.2")
        requires("vincentlaucsb-csv-parser/2.3.0")
        requires("minizip/1.2.12")
        requires("xsimd/14.3.0.4ed4186e")

    def layout(self):
        """把构建目录定成 build/<build_type>-<runtime>, 生成器文件也落在其下。

        目录名与 CMakePresets.json 的 preset 一一对应, 两边指向同一处, 免得工具链
        文件与产物分家。非 MSVC 一律按 dynamic 运行时归目录。
        """
        settings = cast(Any, self.settings)
        build_type = str(settings.build_type).lower()
        if settings.compiler == "msvc":
            runtime = str(cast(Any, settings.compiler).runtime).lower()
        else:
            runtime = "dynamic"
        folder = f"build/{build_type}-{runtime}"
        self.folders.build = folder
        self.folders.generators = f"{folder}/generators"
