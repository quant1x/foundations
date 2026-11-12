# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

# C++ 侧的 Conan 2 配方: 只负责生成 CMakeToolchain / CMakeDeps, 构建由
# CMakePresets.json 驱动。当前没有第三方依赖; 新增依赖时在此声明并同步
# CMakeLists.txt 的 find_package。

from conan import ConanFile


class FoundationsRecipe(ConanFile):
    name = "foundations"
    version = "0.0.0"
    package_type = "static-library"
    settings = "os", "arch", "compiler", "build_type"
    generators = "CMakeToolchain", "CMakeDeps"

    def layout(self):
        build_type = str(self.settings.build_type).lower()
        if self.settings.compiler == "msvc":
            runtime = str(self.settings.compiler.runtime).lower()
        else:
            runtime = "dynamic"
        folder = f"build/{build_type}-{runtime}"
        self.folders.build = folder
        self.folders.generators = f"{folder}/generators"
