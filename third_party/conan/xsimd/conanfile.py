# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

# xsimd 快照的 Conan 配方: 版本号前缀是上游的 14.3.0, 后缀是 pin 住的 commit。
#
# 为什么不用 Conan Center 的 xsimd/14.3.0(即上游 tag): tag 之后还有两处与本模块
# 参考值相关的修复 —— 有符号整数的定长旋转(514204f7)、pow 的单位元特例(d744e7fa),
# 以及 unsigned batch 的 popcount(b40088fb)。tag 上这些行为与 mpr/simd 的其它语言
# 实现不一致, 用它生成的参考值会对不上。上游没有发布包含这些修复的 tag,
# 因此这里直接取 commit 4ed4186e 的源码快照。
#
# 生成: conan create third_party/conan/xsimd

from conan import ConanFile
from conan.tools.files import copy, get
import os


class XsimdSnapshotRecipe(ConanFile):
    name = "xsimd"
    version = "14.3.0.4ed4186e"
    license = "BSD-3-Clause"
    homepage = "https://github.com/xtensor-stack/xsimd"
    package_type = "header-library"
    no_copy_source = True

    def source(self):
        """取上游快照(去掉顶层的 xsimd-<commit> 目录)。"""
        source = self.conan_data["sources"][self.version]
        # 显式给文件名: codeload 的 URL 结尾是 commit, Conan 认不出压缩格式
        get(self, url=source["url"], sha256=source["sha256"],
            filename="xsimd-4ed4186e.tar.gz", strip_root=True)

    def package(self):
        """头文件库: 只装 include 与许可证。"""
        copy(self, "LICENSE*", self.source_folder, self.package_folder, keep_path=False)
        copy(self, "*.hpp", os.path.join(self.source_folder, "include"), os.path.join(self.package_folder, "include"))

    def package_info(self):
        """没有可执行文件与库文件, 只暴露头文件目录。"""
        self.cpp_info.bindirs = []
        self.cpp_info.libdirs = []
