// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#include <iostream>
#include <string>
#include <vector>

#include "mpr/base/globmatch.hpp"

using mpr::base::globmatch::matches;
using mpr::base::globmatch::matches_any;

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

    // 与 Python / Rust / Go / Zig 同一批样本逐条对齐 (mpr/base/globmatch_test.py)
    void globstar_zero_or_more_segments() {
        check("globstar/stb.h", matches("stb.h", "**/*.h"));
        check("globstar/deep", matches("a/b/c.h", "**/*.h"));
        check("globstar/middle-zero", matches("a/c.h", "a/**/c.h"));
        check("globstar/middle-many", matches("a/x/y/c.h", "a/**/c.h"));
        check("globstar/trailing-dir", matches("mpr/3rd/stb.h", "mpr/3rd/**"));
        check("globstar/trailing-deep", matches("mpr/3rd/a/b.h", "mpr/3rd/**"));
    }

    void anchored() {
        check("anchored/hit", matches("libs/stb.h", "libs/*.h"));
        check("anchored/no-deep", !matches("libs/sub/stb.h", "libs/*.h"));
        check("anchored/no-prefix", !matches("x/libs/stb.h", "libs/*.h"));
        check("anchored/no-other-root", !matches("x/mpr/3rd/a.h", "mpr/3rd/**"));
        check("anchored/no-sibling", !matches("mpr/3rdish/x.h", "mpr/3rd/**"));
        check("anchored/no-suffix-root", !matches("b/a/c.h", "a/**/c.h"));
    }

    void single_segment_wildcards() {
        check("segment/star", matches("a.h", "*.h"));
        check("segment/star-miss", !matches("a.c", "*.h"));
        check("segment/question", matches("a1.h", "a?.h"));
        check("segment/class-range", matches("a1.h", "a[0-9].h"));
        check("segment/class-miss", !matches("a.h", "a[0-9].h"));
        check("segment/class-negated-miss", !matches("a5.h", "a[!0-9].h"));
        check("segment/class-negated-hit", matches("ax.h", "a[!0-9].h"));
        check("segment/class-trailing-hyphen", matches("a-.h", "a[a-].h"));
        check("segment/class-trailing-hyphen-miss", !matches("az.h", "a[a-].h"));
        check("segment/unclosed-class", matches("a[b.h", "a[b.h"));
    }

    void root_absolute_form() {
        check("root-abs/path", matches("/mpr/3rd/a.h", "mpr/3rd/**"));
        check("root-abs/pattern", matches("mpr/3rd/a.h", "/mpr/3rd/**"));
        check("root-abs/both", matches("/mpr/3rd/a.h", "/mpr/3rd/**"));
        check("root-abs/no-prefix", !matches("/x/mpr/3rd/a.h", "/mpr/3rd/**"));
        check("root-abs/globstar", matches("/a/b.h", "/**/*.h"));
    }

    void dotfile_and_case() {
        check("dotfile", matches(".hidden.h", "*.h"));
        check("case-sensitive", !matches("A.H", "*.h"));
    }

    void trailing_globstar_needs_one_segment() {
        check("trailing/alone", !matches("a", "a/**"));
        check("trailing/one", matches("a/b", "a/**"));
        check("trailing/many", matches("a/b/c", "a/**"));
        check("trailing/bare-globstar", matches("a", "**"));
    }

    void empty_inputs() {
        check("empty/path", !matches("", "**"));
        check("empty/pattern", !matches("a.h", ""));
        check("empty/any", !matches_any("a.h", {}));
    }

    void any_case() {
        const std::vector<std::string_view> hit{"mpr/3rd/**", "libs/*.h"};
        const std::vector<std::string_view> miss{"mpr/3rd/**", "**.c"};
        check("any/hit", matches_any("libs/a.h", hit));
        check("any/miss", !matches_any("libs/a.h", miss));
    }

}// namespace

int main() {
    globstar_zero_or_more_segments();
    anchored();
    single_segment_wildcards();
    root_absolute_form();
    dotfile_and_case();
    trailing_globstar_needs_one_segment();
    empty_inputs();
    any_case();

    if (failures != 0) {
        std::cout << failures << " failed\n";
        return 1;
    }
    std::cout << "all passed\n";
    return 0;
}
