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

from conan import ConanFile


class FoundationsRecipe(ConanFile):
    name = "foundations"
    version = "0.0.0"
    package_type = "static-library"
    settings = "os", "arch", "compiler", "build_type"
    generators = "CMakeToolchain", "CMakeDeps"

    def requirements(self):
        """运行时依赖: 时区解析与 tzdb 引导。"""
        self.requires("libcurl/8.21.0")
        self.requires("openssl/3.6.4")
        self.requires("rapidjson/1.1.0")
        self.requires("minizip/1.2.12")

    def layout(self):
        """把构建目录定成 build/<build_type>-<runtime>, 生成器文件也落在其下。

        目录名与 CMakePresets.json 的 preset 一一对应, 两边指向同一处, 免得工具链
        文件与产物分家。非 MSVC 一律按 dynamic 运行时归目录。
        """
        build_type = str(self.settings.build_type).lower()
        if self.settings.compiler == "msvc":
            runtime = str(self.settings.compiler.runtime).lower()
        else:
            runtime = "dynamic"
        folder = f"build/{build_type}-{runtime}"
        self.folders.build = folder
        self.folders.generators = f"{folder}/generators"
