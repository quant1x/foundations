// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#pragma once

#include <filesystem>
#include <stdexcept>
#include <string>
#include <vector>

namespace panshi::data::detail {

    /// tzdb 无法就绪: 冷启动下载失败、摘要不符、wheel 结构异常或等锁超时。
    class TzdbError : public std::runtime_error {
    public:
        explicit TzdbError(const std::string &message);
    };

    /// 缓存根: PANSHI_TZDB_DIR 优先, 否则 <home>/.quant1x/meta/tzdb。
    [[nodiscard]] std::filesystem::path root();

    /// 是否运维托管: 显式设置了 PANSHI_TZDB_DIR 即为是。
    [[nodiscard]] bool managed();

    /// 保证有一份可用数据, 返回版本目录。
    std::filesystem::path ensure();

    /// TZif 目录: <根>/<版本>/tzdata/zoneinfo。
    std::filesystem::path zoneinfo_dir();

    /// 当前版本的 IANA 版本号(如 2026f); 未记录时为空串。
    [[nodiscard]] std::string iana_version();

    /// 版本目录里的 zones 清单; 文件不存在时返回空。
    [[nodiscard]] std::vector<std::string> listing(const std::filesystem::path &version_dir);

}  // namespace panshi::data::detail
