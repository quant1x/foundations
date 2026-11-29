// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#include <cstddef>
#include <iostream>
#include <string>

#include "mpr/base/device.h"

namespace {

    int failures = 0;

    void check(const std::string &name, bool condition) {
        if (condition) {
            std::cout << "ok   " << name << '\n';
        } else {
            ++failures;
            std::cout << "FAIL " << name << '\n';
        }
    }

}// namespace

int main() {
    const std::size_t size = mpr::base::device::os_page_size();
    check("正整数", size > 0);
    check("2 的幂", (size & (size - 1)) == 0);
    check("不小于 512", size >= 512);
    std::cout << "page_size=" << size << '\n';
    if (failures != 0) {
        std::cout << "FAILED: " << failures << '\n';
        return 1;
    }
    std::cout << "all checks passed\n";
    return 0;
}
