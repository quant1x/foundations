// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#include <cmath>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <limits>
#include <string>
#include <vector>

#ifdef _WIN32
#define NOMINMAX
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#endif

#include "mpr/yaml/yaml.h"

using mpr::yaml::Date;
using mpr::yaml::Document;
using mpr::yaml::dump;
using mpr::yaml::dumps;
using mpr::yaml::dumps_all;
using mpr::yaml::Error;
using mpr::yaml::ErrorKind;
using mpr::yaml::load;
using mpr::yaml::load_all;
using mpr::yaml::loads;
using mpr::yaml::loads_all;
using mpr::yaml::Mapping;
using mpr::yaml::Sequence;
using mpr::yaml::Value;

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

    void check_string(const std::string &name, const std::string &got, const std::string &want) {
        if (got == want) {
            std::cout << "ok   " << name << '\n';
        } else {
            ++failures;
            std::cout << "FAIL " << name << "\n  got:  " << got << "\n  want: " << want << '\n';
        }
    }

    Document parsed(const std::string &text) {
        try {
            return loads(text);
        } catch (const std::exception &error) {
            std::cerr << "解析失败: " << error.what() << '\n';
            std::exit(1);
        }
    }

    const Value &lookup(const Value &value, const std::string &key) {
        const auto *mapping = std::get_if<std::shared_ptr<Mapping>>(&value.data);
        if (mapping == nullptr) {
            std::cerr << "不是映射\n";
            std::exit(1);
        }
        for (const auto &entry : (*mapping)->entries) {
            if (entry.key == key) {
                return entry.value;
            }
        }
        std::cerr << "缺键: " << key << '\n';
        std::exit(1);
    }

    bool is_int(const Value &value, std::int64_t want) {
        const auto *number = std::get_if<std::int64_t>(&value.data);
        return number != nullptr && *number == want;
    }

    bool is_string(const Value &value, const std::string &want) {
        const auto *text = std::get_if<std::string>(&value.data);
        return text != nullptr && *text == want;
    }

    bool is_null(const Value &value) {
        return std::holds_alternative<std::nullptr_t>(value.data);
    }

    template <typename Callback>
    bool raises(Callback callback, ErrorKind kind) {
        try {
            callback();
        } catch (const Error &error) {
            return error.kind() == kind;
        } catch (...) {
            return false;
        }
        return false;
    }

    bool raises_any(const std::string &text) {
        try {
            (void)loads(text);
        } catch (const Error &) {
            return true;
        }
        return false;
    }

    const std::string sample = "# 顶部说明\n"
                               "# 第二行\n"
                               "\n"
                               "service: api  # 行尾\n"
                               "ports:\n"
                               "- 80\n"
                               "- 443\n"
                               "# 分组: 数据库\n"
                               "database:\n"
                               "  host: db.local\n"
                               "  # 端口注释\n"
                               "  port: 5432\n"
                               "\n"
                               "  replicas: 2  # 副本\n"
                               "# 尾部\n";

    const std::string expected = "# 顶部说明\n"
                                 "# 第二行\n"
                                 "\n"
                                 "service: api  # 行尾\n"
                                 "ports:\n"
                                 "  - 80\n"
                                 "  - 443\n"
                                 "# 分组: 数据库\n"
                                 "database:\n"
                                 "  host: db.local\n"
                                 "  # 端口注释\n"
                                 "  port: 5432\n"
                                 "\n"
                                 "  replicas: 2  # 副本\n"
                                 "# 尾部\n";

    void plain_types() {
        const Document document = parsed("a: hello\nb: true\nc: off\nd: 12\ne: -3\nf: 1.5\ng: .inf\nh: ~\ni:\n"
                                         "j: 0049\nk: 0x1f\nl: 0o17\nm: 0b101\nn: 1_000\no: 2004-03-31\n");
        const Value   &value    = *document.root;
        check("type/string", is_string(lookup(value, "a"), "hello"));
        check("type/true", std::get<bool>(lookup(value, "b").data));
        check("type/false", !std::get<bool>(lookup(value, "c").data));
        check("type/int", is_int(lookup(value, "d"), 12));
        check("type/negative", is_int(lookup(value, "e"), -3));
        check("type/float", std::get<double>(lookup(value, "f").data) == 1.5);
        check("type/inf", std::isinf(std::get<double>(lookup(value, "g").data)));
        check("type/null", is_null(lookup(value, "h")) && is_null(lookup(value, "i")));
        check("type/leading-zero", is_string(lookup(value, "j"), "0049"));
        check("type/hex", is_int(lookup(value, "k"), 31));
        check("type/octal", is_int(lookup(value, "l"), 15));
        check("type/binary", is_int(lookup(value, "m"), 5));
        check("type/underscore", is_int(lookup(value, "n"), 1000));
        check("type/date-string", std::get<Date>(lookup(value, "o").data) == Date{2004, 3, 31});
    }

    void quoted_strings() {
        const Document document = parsed("a: '1001'\nb: \"true\"\nc: 'it''s'\nd: \"a\\tb\\u4e2d\"\n");
        const Value   &value    = *document.root;
        check("quote/int-string", is_string(lookup(value, "a"), "1001"));
        check("quote/bool-string", is_string(lookup(value, "b"), "true"));
        check("quote/doubled", is_string(lookup(value, "c"), "it's"));
        check("quote/escapes", is_string(lookup(value, "d"), "a\tb中"));
    }

    void comments() {
        const Document document = parsed(sample);
        check_string("comments/layout", dumps(document), expected);
        check_string("comments/idempotent", dumps(parsed(expected)), expected);
        const std::string inside = "# 列表\nitems:\n  # 首项\n  - 甲  # 行尾\n  # 次项\n  - 乙\n";
        check_string("comments/sequence", dumps(parsed(inside)), inside);
        check_string("comments/reindent", dumps(parsed("a:\n    # 深注释\n    b: 1\n")), "a:\n  # 深注释\n  b: 1\n");
        check_string("comments/only", dumps(parsed("# 只注释\n")), "# 只注释\n");
        check("comments/empty", !parsed("").root.has_value());
        check_string("comments/empty-dump", dumps(parsed("")), "");
        check_string("comments/quoted-hash", dumps(parsed("a: \"x # y\"  # 真注释\n")), "a: \"x # y\"  # 真注释\n");
        check_string(
            "comments/root-tail", dumps(parsed("# 头\n- a  # x\n- b\n\n# 尾\n")), "# 头\n- a  # x\n- b\n\n# 尾\n");
        check_string("comments/root-flow", dumps(parsed("[1, 2]  # 注释\n")), "- 1  # 注释\n- 2\n");
    }

    void structures() {
        const Document document = parsed("keywords:\n- 现金\n- 存款\nnext:\n  - id: 1\n    name: 甲\n");
        const Value   &value    = *document.root;
        const auto    &keywords = std::get<std::shared_ptr<Sequence>>(lookup(value, "keywords").data);
        check("struct/indentless", keywords->items.size() == 2 && is_string(keywords->items[0].value, "现金"));
        const auto &next = std::get<std::shared_ptr<Sequence>>(lookup(value, "next").data);
        check("struct/compact-map", next->items.size() == 1 && is_int(lookup(next->items[0].value, "id"), 1));
        check_string(
            "struct/canonical", dumps(parsed("- id: 1\n  name: 甲\n- id: 2\n")), "- id: 1\n  name: 甲\n- id: 2\n");
        check_string("struct/flow-item", dumps(parsed("- [1, 2]\n")), "-\n  - 1\n  - 2\n");
        check_string("struct/compact-seq", dumps(parsed("- - a\n  - b\n- c\n")), "-\n  - a\n  - b\n- c\n");
        check_string("struct/dash-null", dumps(parsed("-\n")), "- null\n");
        check_string("struct/dash-sibling", dumps(parsed("a:\n  -\nb: 1\n")), "a:\n  - null\nb: 1\n");
        const Document flow = parsed(
            "a: {x: 1, y: [1, 2,],}\nb: [\n  {label: 甲, accounts: [\"1001\"]},\n  {label: 乙}\n]\n");
        const Value &flow_value    = *flow.root;
        const auto  &flow_sequence = std::get<std::shared_ptr<Sequence>>(lookup(flow_value, "b").data);
        check("struct/flow", flow_sequence->items.size() == 2);
    }

    void block_scalars() {
        const Document document = parsed("a: |\n  x\n  y\nb: |-\n  x\nc: |+\n  x\n\nd: >\n  x\n  y\n");
        const Value   &value    = *document.root;
        check("block/literal", is_string(lookup(value, "a"), "x\ny\n"));
        check("block/strip", is_string(lookup(value, "b"), "x"));
        check("block/keep", is_string(lookup(value, "c"), "x\n\n"));
        check("block/folded", is_string(lookup(value, "d"), "x y\n"));
        check_string("block/header-comment", dumps(parsed("a: |  # 说明\n  line\n")), "a: |  # 说明\n  line\n");
        check_string("block/sequence", dumps(parsed("a:\n  - |\n    l1\n    l2\n")), "a:\n  - |\n    l1\n    l2\n");
        check("block/explicit", is_string(lookup(*parsed("a: |2\n  x\n").root, "a"), "x\n"));
        const Document blank = parsed("a: |\n  x\n\nb: 1\n");
        check_string("block/blank", dumps(blank), "a: |\n  x\n\nb: 1\n");
        check_string("block/empty", dumps(parsed("a: |\nb: 1\n")), "a: \"\"\nb: 1\n");
    }

    void formatting() {
        check_string("format/bool-quote",
                     dumps(parsed("a: 'true'\nb: '1001'\nc: 0049\n")),
                     "a: \"true\"\nb: \"1001\"\nc: 0049\n");
        check_string("format/key-colon", dumps(parsed("\"a:b\": 1\n")), "\"a:b\": 1\n");
        check_string("format/float",
                     dumps(parsed("a: 50000000.00\nb: 1e5\nc: 1e20\n")),
                     "a: 50000000.0\nb: 100000.0\nc: 1e+20\n");
        check_string("format/empty-map", dumps(parsed("{}  # c\n")), "{}  # c\n");
        check_string("format/empty-seq", dumps(parsed("[]  # c\n")), "[]  # c\n");
        check_string("format/root-scalar", dumps(parsed("hello\n")), "hello\n");
        check_string("format/root-block", dumps(parsed("|\n  x\n")), "|\n  x\n");
        check_string("format/control", dumps(parsed("a: \"\\x01\"\n")), "a: \"\\u0001\"\n");
    }

    void file_io() {
        const auto path = std::filesystem::temp_directory_path() / "mpr-yaml-cpp-test.yaml";
        dump(parsed("a: 甲\n"), path);
        std::ifstream stream(path, std::ios::binary);
        std::string   payload((std::istreambuf_iterator<char>(stream)), std::istreambuf_iterator<char>());
        stream.close();
        check_string("file/payload", payload, "a: 甲\n");
        check("file/no-crlf", payload.find('\r') == std::string::npos);
        check_string("file/round-trip", dumps(load(path)), "a: 甲\n");
        std::filesystem::remove(path);
        bool raised = false;
        try {
            (void)load(std::filesystem::temp_directory_path() / "mpr-yaml-cpp-missing.yaml");
        } catch (const std::runtime_error &) {
            raised = true;
        }
        check("file/missing", raised);
        bool write_failed = false;
        try {
            dump(parsed("a: 1\n"), std::filesystem::temp_directory_path() / "mpr-yaml-cpp-nodir" / "x.yaml");
        } catch (const std::runtime_error &) {
            write_failed = true;
        }
        check("file/no-directory", write_failed);
#ifdef _WIN32
        const auto locked_path = std::filesystem::temp_directory_path() / "mpr-yaml-cpp-locked.yaml";
        {
            std::ofstream seed(locked_path, std::ios::binary);
            seed << std::string(4096, 'x');
        }
        HANDLE handle = CreateFileA(locked_path.string().c_str(),
                                    GENERIC_READ | GENERIC_WRITE,
                                    FILE_SHARE_READ | FILE_SHARE_WRITE,
                                    nullptr,
                                    OPEN_EXISTING,
                                    FILE_ATTRIBUTE_NORMAL,
                                    nullptr);
        if (handle != INVALID_HANDLE_VALUE && LockFile(handle, 0, 0, MAXDWORD, MAXDWORD) != 0) {
            bool locked_failed = false;
            try {
                dump(parsed("a: 1\n"), locked_path);
            } catch (const std::runtime_error &) {
                locked_failed = true;
            }
            UnlockFile(handle, 0, 0, MAXDWORD, MAXDWORD);
            CloseHandle(handle);
            check("file/locked", locked_failed);
        } else {
            if (handle != INVALID_HANDLE_VALUE) {
                CloseHandle(handle);
            }
            check("file/locked-setup", false);
        }
        std::filesystem::remove(locked_path);
#endif
        const auto broken = std::filesystem::temp_directory_path() / "mpr-yaml-cpp-broken.yaml";
        {
            std::ofstream out(broken, std::ios::binary);
            out << "a: [1\n";
        }
        bool prefixed = false;
        try {
            (void)load(broken);
        } catch (const Error &error) {
            prefixed = error.line() == 1 && error.raw_message().find(broken.string()) != std::string::npos;
        }
        std::filesystem::remove(broken);
        check("file/error-prefix", prefixed);
    }

    void errors() {
        for (const std::string &text : {"a:\n\tb: 1\n",
                                        "a: 1\na: 2\n",
                                        "a: \"x\n",
                                        "a: [1, 2\n",
                                        "a: 1\n  b: 2\n",
                                        "a: [1]\n  b: 2\n",
                                        "a:\n  b: \"x\"\n    c: 2\n",
                                        "a:\n  b: 1\n  - c\n",
                                        "a:\n  b: 1\n  c\n",
                                        "a: [1] x\n",
                                        "a: {a: }\n",
                                        "a: [[1] 2]\n",
                                        "a: {a: [1] b}\n",
                                        "a: {a}\n",
                                        "a: {a: 1, a: 2}\n",
                                        "a: {[1]: 2}\n",
                                        "[1]]\n",
                                        "hello\nworld\n",
                                        ": 1\n",
                                        "a: text\n  - item\n",
                                        "- \"a\"\n  - b\n",
                                        "a: |+-\n  x\n",
                                        "a: |x\n  x\n"}) {
            check("error/" + text.substr(0, 8), raises_any(text));
        }
        for (const std::string &text : {std::string("? [1]\n: x\n"),
                                        std::string("? {a: 1}\n: x\n"),
                                        std::string("?\n: 1\n"),
                                        std::string("? a: 1\n"),
                                        std::string("- ? a\n  : 1\n"),
                                        std::string("{? a: 1}\n")}) {
            check("error/unsupported-complex", raises([&text] { (void)loads(text); }, ErrorKind::unsupported));
        }
        check("error/unsupported-flow-key", raises_any("a: 1\n[1]: 2\n"));
        check("error/unsupported-brace-key", raises_any("a: 1\n{b}: 2\n"));
        check("error/unsupported-directive",
              raises([] { (void)loads("%YAML 1.2\n---\na: 1\n"); }, ErrorKind::unsupported));
        check("error/overflow", raises([] { (void)loads("a: 9223372036854775808\n"); }, ErrorKind::syntax));
        check("error/codepoint", raises([] { (void)loads("a: \"\\U00110000\"\n"); }, ErrorKind::syntax));
        // 引号在块末尾仍未闭合：流式扫描退到 end 后按语法错误处理。
        check("error/flow-quote-at-end", raises([] { (void)loads("[1','}]"); }, ErrorKind::syntax));
    }

    void round_trips() {
        check("round/idempotent", dumps(parsed(dumps(parsed(sample)))) == dumps(parsed(sample)));
        const Document document = parsed("a: |\n  x\n  y\n");
        check_string("round/block", dumps(parsed(dumps(document))), dumps(document));
    }

    void escapes() {
        const std::string text = R"yaml(a: "\0\a\b\t\n\v\f\r\e\"\\\/\ \N\_\L\P\x4a\x4A\u0042\u0085\U0001F600")yaml";
        std::string       want;
        want.push_back('\0');
        want.append("\a\b\t\n\v\f\r");
        want.push_back('\x1b');
        want.push_back('"');
        want.push_back('\\');
        want.push_back('/');
        want.push_back(' ');
        want.append("\xC2\x85\xC2\xA0\xE2\x80\xA8\xE2\x80\xA9");
        want.append("JJB");
        want.append("\xC2\x85\xF0\x9F\x98\x80");
        check("escape/table", is_string(lookup(*parsed(text).root, "a"), want));
        const std::string once = dumps(parsed(text));
        check_string("escape/dump", dumps(parsed(once)), once);
        for (const std::string &bad : {std::string(R"yaml(a: "\x1")yaml"),
                                       std::string(R"yaml(a: "\uZZZZ")yaml"),
                                       std::string(R"yaml(a: "\x/0")yaml"),
                                       std::string(R"yaml(a: "\xg0")yaml"),
                                       std::string(R"yaml(a: "\q")yaml"),
                                       std::string(R"yaml(a: "\U00110000")yaml"),
                                       std::string(R"yaml(a: "x\")yaml"),
                                       std::string(R"yaml(a: ')yaml"),
                                       std::string(R"yaml(a: ")yaml"),
                                       std::string("a: 'x")}) {
            check("escape/error", raises_any(bad));
        }
        check("escape/surrogate", raises([] { (void)loads(R"yaml(a: "\uD800")yaml"); }, ErrorKind::syntax));
        check_string("escape/single-trailing", dumps(parsed("a: 'a''\n")), "a: \"a'\"\n");
        check_string("escape/single-inner", dumps(parsed("a: 'a'b'\n")), "a: a'b\n");
        check_string("escape/del", dumps(parsed("a: \"\\x7f\"\n")), "a: \"\x7f\"\n");
        check_string("escape/padded", dumps(parsed("a: \" x \"\n")), "a: \" x \"\n");
        check_string("escape/colon-space", dumps(parsed("a: \"x: y\"\n")), "a: \"x: y\"\n");
        check_string("escape/block-two-breaks", dumps(parsed("a: |+\n  x\n\n")), "a: \"x\\n\\n\"\n");
        check_string("escape/block-tab", dumps(parsed("a: |\n  x\ty\n")), "a: |\n  x\ty\n");
    }

    void bare_edges() {
        const Document bom = parsed("\xEF\xBB\xBF"
                                    "a: 1\r\nb: 2\r\n");
        check("bare/bom", is_int(lookup(*bom.root, "b"), 2));
        check_string("bare/tab-comment", dumps(parsed("a: 1\t# c\n")), "a: 1  # c\n");
        check_string("bare/colon-tab", dumps(parsed("a:\t1\n")), "a: 1\n");
        check_string("bare/trailing-tab", dumps(parsed("a: 1\t\n")), "a: 1\n");
        check("bare/single-key", is_int(lookup(*parsed("'it''s': 1\n").root, "it's"), 1));
        const Document flow_doc = parsed("a: ['x''y']\n");
        const auto    &flow     = std::get<std::shared_ptr<Sequence>>(lookup(*flow_doc.root, "a").data);
        check("bare/flow-single", is_string(flow->items[0].value, "x'y"));
        const Document key_doc = parsed(R"yaml("a\"b": 1)yaml");
        check("bare/escaped-key", is_int(lookup(*key_doc.root, "a\"b"), 1));
        const Document escape_flow = parsed(R"yaml(a: ["a\"b"])yaml");
        const auto    &items       = std::get<std::shared_ptr<Sequence>>(lookup(*escape_flow.root, "a").data);
        check("bare/flow-escape", is_string(items->items[0].value, "a\"b"));
        const Document anchor_null = parsed("a: [&x]\n");
        const auto    &anchor_seq  = std::get<std::shared_ptr<Sequence>>(lookup(*anchor_null.root, "a").data);
        check("bare/flow-anchor", is_null(anchor_seq->items[0].value));
        check("bare/flow-alias", raises_any("a: [*x]\n"));
        check("bare/flow-tag", raises_any("a: [!x]\n"));
        check("bare/value-alias", raises_any("a: *x\n"));
        check_string("bare/trailing-space", dumps(parsed("a: 1   \n")), "a: 1\n");
        check_string("bare/flow-comment", dumps(parsed("a: [1\n# c\n]\n")), "a:\n  - 1\n");
        check_string("bare/flow-tab", dumps(parsed("a: [1,\t2]\n")), "a:\n  - 1\n  - 2\n");
        check_string("bare/hash-no-space", dumps(parsed("a: x#y\n")), "a: x#y\n");
        check_string("bare/plain-single-key", dumps(parsed("'abc': 1\n")), "abc: 1\n");
        check_string("bare/colon-no-space", dumps(parsed("a:b\n")), "a:b\n");
        check_string("bare/flow-single-simple", dumps(parsed("a: ['x']\n")), "a:\n  - x\n");
        check_string("bare/flow-single-next-line", dumps(parsed("a: ['abc'\n]\n")), "a:\n  - abc\n");
        check_string("bare/root-single", dumps(parsed("'abc'\n")), "abc\n");
        check_string("bare/mapping-null-end", dumps(parsed("a:\n")), "a: null\n");
        check_string("bare/root-folded", dumps(parsed(">\n  x\n")), "|\n  x\n");
        check_string("bare/item-folded", dumps(parsed("- >\n  x\n")), "- |\n  x\n");
        check("bare/key-amp", raises_any("&a: 1\n"));
        check("bare/key-star", raises_any("*a: 1\n"));
        check("bare/key-bang", raises_any("!a: 1\n"));
        check("bare/doc-end", loads_all("...\n").size() == 1);
        check("bare/doc-start-text", raises([] { (void)loads("--- a\n"); }, ErrorKind::unsupported));
        check("bare/block-suffix-colon", raises([] { (void)loads("a: |:\n  x\n"); }, ErrorKind::syntax));
        check("bare/block-suffix-zero", raises([] { (void)loads("a: |0\n  x\n"); }, ErrorKind::syntax));
        check("bare/flow-trailing-quote", raises([] { (void)loads("a: [1] 'x\n"); }, ErrorKind::syntax));
    }

    void number_edges() {
        const Document number_doc = parsed("a: +12\nb: 0x\nc: 0xFF\nd: -9223372036854775808\ne: 1e\nf: .5\ng: 1e+5\nh: "
                                           "1__0\ni: _1\nj: +1.5\nl: .nan\n");
        const Value   &value      = *number_doc.root;
        check("number/plus", is_int(lookup(value, "a"), 12));
        check("number/empty-hex", is_string(lookup(value, "b"), "0x"));
        check("number/upper-hex", is_int(lookup(value, "c"), 255));
        check("number/min", is_int(lookup(value, "d"), std::numeric_limits<std::int64_t>::min()));
        check("number/bad-exponent", is_string(lookup(value, "e"), "1e"));
        check("number/dot-only", std::get<double>(lookup(value, "f").data) == 0.5);
        check("number/plus-exponent", std::get<double>(lookup(value, "g").data) == 100000.0);
        check("number/double-underscore", is_string(lookup(value, "h"), "1__0"));
        check("number/leading-underscore", is_string(lookup(value, "i"), "_1"));
        check("number/signed-float", std::get<double>(lookup(value, "j").data) == 1.5);
        check("number/negative-overflow", raises([] { (void)loads("a: -9223372036854775809\n"); }, ErrorKind::syntax));
        check("number/nan", std::isnan(std::get<double>(lookup(value, "l").data)));
        const Document upper = parsed("a: 0B101\nb: 0O17\nc: 0X1F\n");
        check("number/upper-binary", is_int(lookup(*upper.root, "a"), 5));
        check("number/upper-octal", is_int(lookup(*upper.root, "b"), 15));
        check("number/upper-prefix", is_int(lookup(*upper.root, "c"), 31));
        const Document edge       = parsed("a: 1_\nb: .\nc: 1.5x\nd: 1.5:\ne: 1E5\nf: 1e-5\ng: 1e5x\nh: 1e5:\ni: +\nj: "
                                           "1.5/\nk: 1e5/\n");
        const Value   &edge_value = *edge.root;
        check("number/trailing-underscore", is_string(lookup(edge_value, "a"), "1_"));
        check("number/dot-string", is_string(lookup(edge_value, "b"), "."));
        check("number/fraction-nondigit", is_string(lookup(edge_value, "c"), "1.5x"));
        check("number/fraction-past-nine", is_string(lookup(edge_value, "d"), "1.5:"));
        check("number/upper-e", std::get<double>(lookup(edge_value, "e").data) == 100000.0);
        check("number/negative-e", std::get<double>(lookup(edge_value, "f").data) == 1e-5);
        check("number/exponent-nondigit", is_string(lookup(edge_value, "g"), "1e5x"));
        check("number/exponent-past-nine", is_string(lookup(edge_value, "h"), "1e5:"));
        check("number/plus-only", is_string(lookup(edge_value, "i"), "+"));
        check("number/fraction-below-zero", is_string(lookup(edge_value, "j"), "1.5/"));
        check("number/exponent-below-zero", is_string(lookup(edge_value, "k"), "1e5/"));
        check("number/negative-inf", std::isinf(std::get<double>(lookup(*parsed("a: -.inf\n").root, "a").data)));
        for (const std::string &text :
             {"a: 99999999999999999999999999999999999999999\n", "a: -99999999999999999999999999999999999999999\n"}) {
            check("number/overflow", raises_any(text));
        }
    }

    void emission_edges() {
        check_string("emit/empty-values", dumps(parsed("a: {}\nb: []\n")), "a: {}\nb: []\n");
        check_string("emit/item-map-comment", dumps(parsed("- {a: 1}  # c\n")), "-  # c\n  a: 1\n");
        check_string("emit/item-empty-map", dumps(parsed("- {}  # c\n")), "-  # c\n  {}\n");
        check_string("emit/item-empty-seq", dumps(parsed("- []  # c\n")), "- []  # c\n");
        check_string("emit/bool-false", dumps(parsed("false\n")), "false\n");
        check_string("emit/bool-true", dumps(parsed("true\n")), "true\n");
        check_string("emit/block-blank", dumps(parsed("a: |\n  x\n\n  y\n")), "a: |\n  x\n\n  y\n");
        check_string("emit/block-strip", dumps(parsed("a: |-\n  x\n  y\n")), "a: |-\n  x\n  y\n");
        check_string("emit/newline-only", dumps(parsed("a: \"\\n\"\n")), "a: \"\\n\"\n");
        check_string("emit/control-block", dumps(parsed("a: \"x\\n\\u0001\"\n")), "a: \"x\\n\\u0001\"\n");
        check_string("emit/tail-blank", dumps(parsed("a: 1\n\n")), "a: 1\n");
        check_string("emit/dash-child", dumps(parsed("-\n  hello\n")), "- hello\n");
        check_string("emit/nested-first", dumps(parsed("- - a  # c\n  - b\n")), "-\n  - a  # c\n  - b\n");
        check_string("emit/overflow-string",
                     dumps(parsed("a: \"999999999999999999999999\"\n")),
                     "a: \"999999999999999999999999\"\n");
        check_string("emit/hash-string", dumps(parsed("a: \"#tag\"\n")), "a: \"#tag\"\n");
        check_string("emit/comma-string", dumps(parsed("a: \"x,\"\n")), "a: \"x,\"\n");
        const Document fold_doc = parsed("a: 一\n\n  二\n");
        const Value   &folded   = *fold_doc.root;
        check("emit/fold-blank", is_string(lookup(folded, "a"), "一\n二"));
        check_string("emit/float-shapes",
                     dumps(parsed("a: -1.5\nb: 0.0001\nc: 1.234\nd: 1e15\ne: .inf\nf: .nan\n")),
                     "a: -1.5\nb: 0.0001\nc: 1.234\nd: 1000000000000000.0\ne: .inf\nf: .nan\n");
        check_string("emit/negative-inf", dumps(parsed("a: -.inf\n")), "a: -.inf\n");
        check_string("emit/small-float", dumps(parsed("a: 1e-5\nb: 1e-4\n")), "a: 1e-05\nb: 0.0001\n");
    }

    void advanced() {
        const Document anchor = parsed("a: &x 1\nb: *x\n");
        check("adv/anchor-scalar", is_int(lookup(*anchor.root, "b"), 1));
        const Document block = parsed("a: &x\n  k: 1\nb: *x\n");
        check("adv/anchor-block", is_int(lookup(lookup(*block.root, "b"), "k"), 1));
        const Document item  = parsed("- &i 1\n- *i\n");
        const auto    &items = std::get<std::shared_ptr<Sequence>>(item.root->data);
        check("adv/anchor-item", is_int(items->items[1].value, 1));
        const Document flow       = parsed("a: [&x 1, *x]\n");
        const auto    &flow_items = std::get<std::shared_ptr<Sequence>>(lookup(*flow.root, "a").data);
        check("adv/anchor-flow", is_int(flow_items->items[1].value, 1));
        const Document key = parsed("&k key: 1\nv: *k\n");
        check("adv/anchor-key", is_string(lookup(*key.root, "v"), "key"));
        const Document alias_key = parsed("a: &v x\n*v: 1\n");
        check("adv/alias-key", is_int(lookup(*alias_key.root, "x"), 1));
        const Document redef = parsed("a: &x 1\nb: &x 2\nc: *x\n");
        check("adv/anchor-redef", is_int(lookup(*redef.root, "c"), 2));

        const Document tags = parsed("a: !!str 1\nb: !!int '12'\nc: !!float 1\nd: !!bool yes\ne: !!null ~\n");
        check("adv/tag-str", is_string(lookup(*tags.root, "a"), "1"));
        check("adv/tag-int", is_int(lookup(*tags.root, "b"), 12));
        check("adv/tag-float", std::get<double>(lookup(*tags.root, "c").data) == 1.0);
        check("adv/tag-bool", std::get<bool>(lookup(*tags.root, "d").data));
        check("adv/tag-null", is_null(lookup(*tags.root, "e")));

        const auto documents = loads_all("---\na: 1\n---\nb: 2\n");
        check("adv/multi-size", documents.size() == 2);
        check_string("adv/multi-dumps", dumps_all(documents), "---\na: 1\n---\nb: 2\n");
        check("adv/multi-empty", loads_all("---\n---\n").size() == 2);
        check("adv/multi-end", loads_all("a: 1\n...\n---\nb: 2\n").size() == 2);
        check("adv/multi-loads", raises_any("a: 1\n---\nb: 2\n"));

        for (const std::string &text : {std::string(R"yaml(a: *x
)yaml"),
                                        std::string(R"yaml(a: !!int 1.5
)yaml"),
                                        std::string(R"yaml(a: !foo 1
)yaml"),
                                        std::string(R"yaml(a: !!map 1
)yaml"),
                                        std::string(R"yaml(a: !!int |
  x
)yaml"),
                                        std::string(R"yaml(a: &x 1
b: !!str *x
)yaml"),
                                        std::string(R"yaml(a: [&]
)yaml"),
                                        std::string(R"yaml(a: [!!str !!int 1]
)yaml"),
                                        std::string(R"yaml(a: [&x 1, *]
)yaml")}) {
            check("adv/error", raises_any(text));
        }
        check("adv/error-multi", raises_any("a: 1\n...\nb: 2\n"));
        check("adv/error-inline-marker", raises([] { (void)loads("--- a\n"); }, ErrorKind::unsupported));
    }

    void dates() {
        check("date/scalar", std::get<Date>(lookup(*parsed("a: 2004-03-31\n").root, "a").data) == Date{2004, 3, 31});
        check("date/quoted", is_string(lookup(*parsed("a: '2004-03-31'\n").root, "a"), "2004-03-31"));
        check("date/tag-str", is_string(lookup(*parsed("a: !!str 2004-03-31\n").root, "a"), "2004-03-31"));
        check("date/key", is_int(lookup(*parsed("2004-03-31: 1\n").root, "2004-03-31"), 1));

        for (const auto &[text, date] : {std::pair{"a: 2004-02-29\n", Date{2004, 2, 29}},
                                         std::pair{"a: 2000-02-29\n", Date{2000, 2, 29}},
                                         std::pair{"a: 2003-02-01\n", Date{2003, 2, 1}},
                                         std::pair{"a: 2004-04-30\n", Date{2004, 4, 30}},
                                         std::pair{"a: 2004-06-15\n", Date{2004, 6, 15}},
                                         std::pair{"a: 2004-07-31\n", Date{2004, 7, 31}},
                                         std::pair{"a: 2004-09-01\n", Date{2004, 9, 1}},
                                         std::pair{"a: 2004-11-01\n", Date{2004, 11, 1}}}) {
            check("date/valid", std::get<Date>(lookup(*parsed(text).root, "a").data) == date);
        }
        check("date/alias-key", is_int(lookup(*parsed("a: &d 2004-03-31\n*d: 1\n").root, "2004-03-31"), 1));

        for (const std::string &text : {std::string("a: 2004-02-31\n"),
                                        std::string("a: 2004-00-01\n"),
                                        std::string("a: 2004-01-00\n"),
                                        std::string("a: 2004-13-01\n"),
                                        std::string("a: 0000-01-01\n"),
                                        std::string("a: 1900-02-29\n"),
                                        std::string("a: 2003-02-30\n"),
                                        std::string("a: 2004-04-31\n")}) {
            check("date/invalid", raises_any(text));
        }
        check_string("date/invalid-string", dumps(parsed("a: \"2004-02-31\"\n")), "a: \"2004-02-31\"\n");

        for (const std::string &text : {std::string("a: 2004-03-3/\n"),
                                        std::string("a: 2004-03\n"),
                                        std::string("a: 2004x03-31\n"),
                                        std::string("a: 2004-03x31\n"),
                                        std::string("a: 2004-03-3x\n")}) {
            check("date/not-date", is_string(lookup(*parsed(text).root, "a"), text.substr(3, text.size() - 4)));
        }
        check("date/equal", Date{2004, 3, 31} == Date{2004, 3, 31});
        check("date/diff-year", !(Date{2004, 3, 31} == Date{2005, 3, 31}));
        check("date/diff-month", !(Date{2004, 3, 31} == Date{2004, 4, 31}));
        check("date/diff-day", !(Date{2004, 3, 31} == Date{2004, 3, 30}));
        check_string("date/dump", dumps(parsed("a: 2004-03-31\n")), "a: 2004-03-31\n");
        const Document round = parsed(dumps(parsed("a: 2004-03-31\n")));
        check("date/round", std::get<Date>(lookup(*round.root, "a").data) == Date{2004, 3, 31});
    }

    void explicit_keys() {
        const Document single = parsed("? a\n: 1\n");
        check("explicit/single", is_int(lookup(*single.root, "a"), 1));
        const Document multi = parsed("? a\n: 1\n? b\n: 2\n");
        check("explicit/multi-a", is_int(lookup(*multi.root, "a"), 1));
        check("explicit/multi-b", is_int(lookup(*multi.root, "b"), 2));
        const Document quoted = parsed("? 'a:b'\n: 1\n");
        check("explicit/quoted", is_int(lookup(*quoted.root, "a:b"), 1));

        const Document empty_eof = parsed("? a\n");
        check("explicit/empty-eof", is_null(lookup(*empty_eof.root, "a")));
        const Document empty_colon = parsed("? a\n:\n");
        check("explicit/empty-colon", is_null(lookup(*empty_colon.root, "a")));
        const Document two_keys = parsed("? a\n? b\n: 2\n");
        check("explicit/two-keys-a", is_null(lookup(*two_keys.root, "a")));
        check("explicit/two-keys-b", is_int(lookup(*two_keys.root, "b"), 2));
        const Document plain_next = parsed("? a\nb: 2\n");
        check("explicit/plain-next-a", is_null(lookup(*plain_next.root, "a")));
        check("explicit/plain-next-b", is_int(lookup(*plain_next.root, "b"), 2));

        const Document block = parsed("? a\n: |\n  x\n");
        check_string("explicit/block", std::get<std::string>(lookup(*block.root, "a").data), "x\n");
        const Document flow = parsed("? a\n: [1, 2]\n");
        check("explicit/flow", std::get<std::shared_ptr<Sequence>>(lookup(*flow.root, "a").data)->items.size() == 2);
        const Document nested_value = parsed("? a\n:\n  b: 1\n");
        check("explicit/nested-value", is_int(lookup(lookup(*nested_value.root, "a"), "b"), 1));

        const Document nested = parsed("outer:\n  ? a\n  : 1\n");
        check("explicit/nested", is_int(lookup(lookup(*nested.root, "outer"), "a"), 1));
        const Document dedent = parsed("outer:\n  ? a\nnext: 1\n");
        check("explicit/dedent-a", is_null(lookup(lookup(*dedent.root, "outer"), "a")));
        check("explicit/dedent-next", is_int(lookup(*dedent.root, "next"), 1));

        check_string("explicit/comment-head", dumps(parsed("? a  # 说明\n: 1\n")), "a: 1  # 说明\n");
        check_string("explicit/comment-value", dumps(parsed("? a\n: 1  # 后置\n")), "a: 1  # 后置\n");
        check("explicit/merge-literal", is_int(lookup(*parsed("? <<\n: 1\n").root, "<<"), 1));

        check("explicit/duplicate", raises_any("? a\n: 1\n? a\n: 2\n"));
        check("explicit/duplicate-plain", raises_any("? a\n: 1\na: 2\n"));

        for (const std::string &text :
             {std::string("? \"a\\q\"\n: 1\n"), std::string("? a\n: [1\n"), std::string("? a\n\t: 1\n")}) {
            check("explicit/error", raises_any(text));
        }

        const Document    document = parsed("? a\n: 1\n? b\n: [1]\n");
        const std::string text     = dumps(document);
        check("explicit/round-dump", text.find("? ") == std::string::npos);
        const Document round = parsed(text);
        check("explicit/round-a", is_int(lookup(*round.root, "a"), 1));
        check("explicit/round-b",
              std::get<std::shared_ptr<Sequence>>(lookup(*round.root, "b").data)->items.size() == 1);
    }

    void merge() {
        const Document block = parsed("base: &b\n  a: 1\n  b: 2\nchild:\n  <<: *b\n  b: 3\n");
        check("merge/block-base", is_int(lookup(lookup(*block.root, "base"), "b"), 2));
        const Value &child = lookup(*block.root, "child");
        check("merge/block-a", is_int(lookup(child, "a"), 1));
        check("merge/block-override", is_int(lookup(child, "b"), 3));
        check("merge/block-size", std::get<std::shared_ptr<Mapping>>(child.data)->entries.size() == 2);

        const Document order = parsed(
            "a: &a {x: 1, y: 1}\nb: &b {y: 2, z: 2}\nc:\n  <<: [*a, *b]\nd:\n  x: 9\n  <<: *a\n");
        const Value &first = lookup(*order.root, "c");
        check("merge/order-x", is_int(lookup(first, "x"), 1));
        check("merge/order-y", is_int(lookup(first, "y"), 1));
        check("merge/order-z", is_int(lookup(first, "z"), 2));
        const Value &second = lookup(*order.root, "d");
        check("merge/order-explicit", is_int(lookup(second, "x"), 9));
        check("merge/order-tail", is_int(lookup(second, "y"), 1));

        const Document position = parsed("b: &b\n  a: 1\n  c: 2\nchild:\n  <<: *b\n  a: 9\n");
        const auto    &entries  = std::get<std::shared_ptr<Mapping>>(lookup(*position.root, "child").data)->entries;
        check("merge/position-first", entries[0].key == "a");
        check("merge/position-value", is_int(entries[0].value, 9));

        check("merge/root", is_int(lookup(*parsed("<<: {a: 1}\n").root, "a"), 1));
        const Document flow = parsed("a: &b {x: 1}\nc: {<<: *b, y: 2}\n");
        check("merge/flow", is_int(lookup(lookup(*flow.root, "c"), "y"), 2));
        const Document flow_first = parsed("a: &b {x: 1}\nc: {y: 2, <<: *b}\n");
        check("merge/flow-order", is_int(lookup(lookup(*flow_first.root, "c"), "x"), 1));

        check("merge/quoted", is_int(lookup(*parsed("'<<': 1\n").root, "<<"), 1));
        check("merge/quoted-flow", is_int(lookup(*parsed("{'<<': 1}\n").root, "<<"), 1));
        check("merge/quoted-double", is_int(lookup(*parsed("{\"<<\": 1}\n").root, "<<"), 1));

        for (const std::string &text : {std::string(R"yaml(a: 1
<<: 2
)yaml"),
                                        std::string(R"yaml(a: 1
<<: [1]
)yaml"),
                                        std::string(R"yaml(a: &s 1
b:
  <<: *s
)yaml"),
                                        std::string(R"yaml(a: {<<: 1}
)yaml"),
                                        std::string(R"yaml(a: {<<: [1]}
)yaml"),
                                        std::string(R"yaml(<<: *x
)yaml")}) {
            check("merge/error", raises_any(text));
        }

        const Document    document = parsed("b: &b\n  a: 1\nc:\n  <<: *b\n  d: 2\n");
        const std::string text     = dumps(document);
        check("merge/dump-expanded", text.find("<<") == std::string::npos);
        const Document round = parsed(text);
        check("merge/round-trip", is_int(lookup(lookup(*round.root, "c"), "a"), 1));
    }

    void advanced_edges() {
        for (const std::string &text : {
                 std::string(R"yaml(&
)yaml"),
                 std::string(R"yaml(&x
	b: 1
)yaml"),
                 std::string(R"yaml(!!map
  - 1
)yaml"),
                 std::string(R"yaml(&x |x
  t
)yaml"),
                 std::string(R"yaml(*x: 1
)yaml"),
                 std::string(R"yaml(&: 1
)yaml"),
                 std::string(R"yaml(!!int x: 1
)yaml"),
                 std::string(R"yaml(- &
)yaml"),
                 std::string(R"yaml(- *x
)yaml"),
                 std::string(R"yaml(- !!map
  - 1
)yaml"),
                 std::string(R"yaml(- !!map - 1
)yaml"),
                 std::string(R"yaml(- !!seq a: 1
)yaml"),
                 std::string(R"yaml(- !!map [1]
)yaml"),
                 std::string(R"yaml([!!int x]
)yaml"),
                 std::string(R"yaml(a: [&]
)yaml"),
                 std::string(R"yaml(a: [&x &y 1]
)yaml"),
                 std::string(R"yaml(a: [!]
)yaml"),
                 std::string(R"yaml(a: [!!str !!int 1]
)yaml"),
                 std::string(R"yaml(a: [&x 1, *]
)yaml"),
                 std::string(R"yaml(a: [&x 1, !!str *x]
)yaml"),
                 std::string(R"yaml(a: [!foo 1]
)yaml"),
                 std::string(R"yaml(a: [!!map [1]]
)yaml"),
                 std::string(R"yaml(a: [!!seq {b: 1}]
)yaml"),
                 std::string(R"yaml(a: &m {k: 1}
*m: 2
)yaml"),
                 std::string(R"yaml(a: &m [1]
*m: 2
)yaml"),
                 std::string(R"yaml(a: &x 1
b:
  !!str *x
)yaml"),
                 std::string(R"yaml(a: !!null x
)yaml"),
                 std::string(R"yaml(a: !!bool 1
)yaml"),
                 std::string(R"yaml(a: !!float x
)yaml"),
                 std::string(R"yaml(a: &x b: 1
)yaml"),
                 std::string(R"yaml(a: {a: }
)yaml"),
                 std::string(R"yaml(a: {[1]: 2}
)yaml"),
                 std::string(R"yaml(a: !!str {b: 1}
)yaml"),
                 std::string(R"yaml(a: !!str [1]
)yaml"),
                 std::string(R"yaml(a: [!!str {}]
)yaml"),
                 std::string(R"yaml(a: [!!str []]
)yaml"),
                 std::string(R"yaml(a: {{a: 1}: 2}
)yaml"),
             }) {
            check("adv-edge/error", raises_any(text));
        }
        check("adv-edge/tag-coerce",
              is_int(lookup(*parsed("a: !!int 0b101\nb: !!int 0o17\nc: !!int 0x1f\n").root, "c"), 31));
        const Document bool_key = parsed("a: &x true\n*x: 1\n");
        check("adv-edge/key-bool", is_int(lookup(*bool_key.root, "true"), 1));
        const Document int_key = parsed("a: &x 1\n*x: 1\n");
        check("adv-edge/key-int", is_int(lookup(*int_key.root, "1"), 1));
        const Document float_key = parsed("a: &x 1.5\n*x: 1\n");
        check("adv-edge/key-float", is_int(lookup(*float_key.root, "1.5"), 1));
        const Document null_key = parsed("a: &x ~\n*x: 1\n");
        check("adv-edge/key-null", is_int(lookup(*null_key.root, "null"), 1));
        const Document stream = loads_all("--- # c\na: 1\n").front();
        check("adv-edge/marker-comment", stream.head.size() == 1 && stream.head.front() == "# c");
        const Document end = loads_all("a: 1\n... # c\n").front();
        check("adv-edge/end-comment", end.tail.size() == 1 && end.tail.front() == "# c");
        check("adv-edge/end-only", loads_all("...\n").size() == 1);
        check("adv-edge/pre-comment", loads_all("# pre\n---\na: 1\n").size() == 1);
        check("adv-edge/end", loads_all("a: 1\n...\n").size() == 1);
        check("adv-edge/node-map-comment", is_int(lookup(*parsed("&x  # c\n  k: 1\n").root, "k"), 1));
        check("adv-edge/node-seq-comment",
              std::get<std::shared_ptr<Sequence>>(parsed("&x  # c\n  - 1\n").root->data)->items.size() == 1);
        check("adv-edge/flow-map-comment",
              std::get<std::shared_ptr<Mapping>>(parsed("&x {a: 1}  # c\n").root->data)->entries.size() == 1);
        check("adv-edge/flow-seq-comment",
              std::get<std::shared_ptr<Sequence>>(parsed("&x [1]  # c\n").root->data)->items.size() == 1);
        const auto path = std::filesystem::temp_directory_path() / "mpr-yaml-cpp-multi.yaml";
        {
            std::ofstream out(path, std::ios::binary);
            out << "---\na: 1\n---\nb: 2\n";
        }
        check("adv-edge/load-all", load_all(path).size() == 2);
        std::filesystem::remove(path);
        bool missing = false;
        try {
            (void)load_all(std::filesystem::temp_directory_path() / "mpr-yaml-cpp-missing-multi.yaml");
        } catch (const std::runtime_error &) {
            missing = true;
        }
        check("adv-edge/load-all-missing", missing);
        check("adv-edge/node-folded",
              is_string(*parsed(R"yaml(&x >
  t
)yaml")
                             .root,
                        std::string("t") + static_cast<char>(10)));
        check("adv-edge/block-tag-str",
              is_string(lookup(*parsed(R"yaml(a: !!str |
  x
)yaml")
                                    .root,
                               "a"),
                        std::string("x") + static_cast<char>(10)));
        check("adv-edge/flow-map-ok",
              std::holds_alternative<std::shared_ptr<Mapping>>(
                  std::get<std::shared_ptr<Sequence>>(lookup(*parsed(R"yaml(a: [!!map {}]
)yaml")
                                                                  .root,
                                                             "a")
                                                          .data)
                      ->items[0]
                      .value.data));
        check("adv-edge/flow-scalar-tag",
              is_string(std::get<std::shared_ptr<Sequence>>(lookup(*parsed(R"yaml(a: [!!str 1]
)yaml")
                                                                        .root,
                                                                   "a")
                                                                .data)
                            ->items[0]
                            .value,
                        "1"));
        check("adv-edge/flow-seq-ok",
              std::holds_alternative<std::shared_ptr<Sequence>>(
                  std::get<std::shared_ptr<Sequence>>(lookup(*parsed(R"yaml(a: [!!seq []]
)yaml")
                                                                  .root,
                                                             "a")
                                                          .data)
                      ->items[0]
                      .value.data));
        check("adv-edge/flow-empty-key-anchor",
              std::get<std::shared_ptr<Mapping>>(lookup(*parsed(R"yaml(a: {&x: 1}
)yaml")
                                                             .root,
                                                        "a")
                                                     .data)
                      ->entries.size() == 1);
        check("adv-edge/marker-space",
              loads_all(R"yaml(---	
a: 1
)yaml")
                      .size() == 1);
        check("adv-edge/end-space",
              loads_all(R"yaml(...	
)yaml")
                      .size() == 1);
        check("adv-edge/end-buffer",
              loads_all(R"yaml(# c
...
)yaml")
                      .size() == 1);
        check("adv-edge/end-marker-current",
              loads_all(R"yaml(a: 1
---
b: 2
...
)yaml")
                      .size() == 2);
        const Document bool_false_key = parsed(R"yaml(a: &x false
*x: 1
)yaml");
        check("adv-edge/key-bool-false", is_int(lookup(*bool_false_key.root, "false"), 1));
        check("adv-edge/tag-map-ok",
              std::get<std::shared_ptr<Mapping>>(lookup(*parsed(R"yaml(a: !!map {b: 1}
)yaml")
                                                             .root,
                                                        "a")
                                                     .data) != nullptr);
        check("adv-edge/tag-seq-ok",
              std::get<std::shared_ptr<Sequence>>(lookup(*parsed(R"yaml(a: !!seq [1]
)yaml")
                                                              .root,
                                                         "a")
                                                      .data) != nullptr);
        check("adv-edge/node-block-scalar",
              is_string(*parsed(R"yaml(&x |
  t
)yaml")
                             .root,
                        "t\n"));
        check("adv-edge/flow-anchor-container2",
              std::get<std::shared_ptr<Sequence>>(lookup(*parsed(R"yaml(a: &x [1]
)yaml")
                                                              .root,
                                                         "a")
                                                      .data) != nullptr);
        check("adv-edge/flow-tag-no-anchor",
              is_null(std::get<std::shared_ptr<Sequence>>(lookup(*parsed(R"yaml(a: [!!str]
)yaml")
                                                                      .root,
                                                                 "a")
                                                              .data)
                          ->items[0]
                          .value));
        check("adv-edge/marker-prefix",
              loads_all(R"yaml(---x
)yaml")
                      .size() == 1);
        check("adv-edge/end-prefix",
              loads_all(R"yaml(...x
)yaml")
                      .size() == 1);
        check("adv-edge/end-comment",
              loads_all(R"yaml(a: 1
... # c
)yaml")
                      .size() == 1);
        check("adv-edge/end-blank",
              loads_all(R"yaml(a: 1
...

# c
)yaml")
                      .size() == 2);
        check("adv-edge/float-double", std::get<double>(lookup(*parsed("a: !!float 1.5\n").root, "a").data) == 1.5);
        check("adv-edge/tag-map-scalar", raises_any("a: !!map\n"));
        check("adv-edge/tag-seq-scalar", raises_any("a: !!seq\n"));
        check("adv-edge/indented-directive", raises_any("a:\n  %foo: 1\n"));
        check("adv-edge/node-scalar-comment", is_null(*parsed("&x  # c\n").root));
        const Document alias_anchor = parsed("a: &x 1\nb:\n  &y *x\n");
        check("adv-edge/alias-anchor", is_int(lookup(*alias_anchor.root, "b"), 1));
        check("adv-edge/node-block-same-line", raises_any("&x - a\n"));
        check("adv-edge/key-block", raises_any("&x [1]: 2\n"));
        check("adv-edge/value-block-same-line", raises_any("a: &x - b\n"));
        check("adv-edge/folded-tag", is_string(lookup(*parsed("a: !!str one\n  two\n").root, "a"), "one two"));
        check("adv-edge/item-alias-tag", raises_any("a: &x 1\nb:\n  - !!str *x\n"));
        const Document flow_nested       = parsed("a: [&x [1], *x]\n");
        const auto    &flow_nested_items = std::get<std::shared_ptr<Sequence>>(lookup(*flow_nested.root, "a").data);
        check("adv-edge/flow-anchor-container", flow_nested_items->items.size() == 2);
        const Document flow_alias_anchor       = parsed("a: [&x 1, &y *x]\n");
        const auto    &flow_alias_anchor_items = std::get<std::shared_ptr<Sequence>>(
            lookup(*flow_alias_anchor.root, "a").data);
        check("adv-edge/flow-anchor-alias", is_int(flow_alias_anchor_items->items[1].value, 1));
        const Document flow_quoted_anchor = parsed("a: [&x \"s\", *x]\n");
        const auto &flow_quoted_items = std::get<std::shared_ptr<Sequence>>(lookup(*flow_quoted_anchor.root, "a").data);
        check("adv-edge/flow-quoted-anchor", is_string(flow_quoted_items->items[1].value, "s"));
        check("adv-edge/alias-empty", raises_any("a: *\n"));
        check("adv-edge/alias-extra", raises_any("a: *x y\n"));
        const auto bad_path = std::filesystem::temp_directory_path() / "mpr-yaml-cpp-bad-multi.yaml";
        {
            std::ofstream out(bad_path, std::ios::binary);
            out << "---\na: 1\n---\nb: [1\n";
        }
        bool bad_multi = false;
        try {
            (void)load_all(bad_path);
        } catch (const mpr::yaml::Error &) {
            bad_multi = true;
        }
        std::filesystem::remove(bad_path);
        check("adv-edge/load-all-bad", bad_multi);
    }

}  // namespace

int main() {
    std::cout << std::unitbuf;
    plain_types();
    quoted_strings();
    comments();
    structures();
    block_scalars();
    formatting();
    file_io();
    errors();
    round_trips();
    escapes();
    bare_edges();
    number_edges();
    emission_edges();
    advanced();
    merge();
    explicit_keys();
    dates();
    advanced_edges();
    if (failures == 0) {
        std::cout << "all yaml tests passed\n";
        return 0;
    }
    std::cout << failures << " yaml tests failed\n";
    return 1;
}
