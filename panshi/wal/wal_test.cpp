// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#include <rapidjson/document.h>

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <optional>
#include <set>
#include <span>
#include <string>
#include <thread>
#include <vector>

#ifdef _WIN32
#include <process.h>
#else
#include <sys/wait.h>
#include <unistd.h>
#endif

#include "panshi/wal/file.h"
#include "panshi/wal/lock.h"
#include "panshi/wal/log.h"
#include "panshi/wal/reader.h"
#include "panshi/wal/store.h"
#include "panshi/wal/wal.h"

namespace {

    namespace fs = std::filesystem;
    using namespace panshi::wal;

    int failures = 0;

    void check(const std::string &name, bool condition) {
        if (condition) {
            std::cout << "ok   " << name << '\n' << std::flush;
        } else {
            ++failures;
            std::cout << "FAIL " << name << '\n' << std::flush;
        }
    }

    template <typename Error, typename Fn>
    void check_throws(const std::string &name, Fn &&fn) {
        try {
            fn();
        } catch (const Error &) {
            check(name, true);
            return;
        } catch (const std::exception &error) {
            check(name + " (异常类型不符: " + error.what() + ")", false);
            return;
        }
        check(name + " (未抛异常)", false);
    }

    fs::path workspace(const std::string &name) {
        const fs::path  root = fs::path(PANSHI_SOURCE_DIR) / "temp" / "wal" / ("cpp-" + name);
        std::error_code error;
        fs::remove_all(root, error);
        fs::create_directories(root);
        return root;
    }

    void truncate_wal(const fs::path &root, std::uint64_t durable, std::uint64_t segment_size) {
        for (const auto &entry : fs::directory_iterator(root / "wal")) {
            const auto segno = parse_segment_filename(entry.path().filename().string());
            if (!segno.has_value()) {
                continue;
            }
            const std::uint64_t base = *segno * segment_size;
            if (base >= durable) {
                fs::remove(entry.path());
            } else {
                fs::resize_file(entry.path(), durable - base);
            }
        }
    }

    StoreConfig test_config() {
        StoreConfig config;
        config.page_size    = 512;
        config.segment_size = 1024 * 1024;
        config.pool_bytes   = 64 * 512;
        config.sync         = true;
        return config;
    }

    StoreId test_store_id() {
        StoreId id{};
        id[0] = 1;
        id[1] = 2;
        id[2] = 3;
        return id;
    }

    std::vector<std::uint8_t> bytes_of(std::string_view text) {
        return {text.begin(), text.end()};
    }

    std::vector<std::uint8_t> page_payload(std::uint32_t pgno, std::uint8_t fill, std::uint32_t page_size) {
        std::vector<std::uint8_t> payload(8 + page_size, 0);
        write_u32(payload, 0, pgno);
        std::fill(payload.begin() + 8, payload.end(), fill);
        return payload;
    }

    void fill_page(std::span<std::uint8_t> page, std::uint8_t value) {
        std::fill(page.begin(), page.end(), value);
    }

    std::vector<std::uint8_t> read_bytes(const fs::path &path) {
        std::ifstream input(path, std::ios::binary);
        return {std::istreambuf_iterator<char>(input), std::istreambuf_iterator<char>()};
    }

    void write_bytes(const fs::path &path, std::span<const std::uint8_t> data) {
        std::ofstream output(path, std::ios::binary | std::ios::trunc);
        if (!data.empty()) {
            output.write(reinterpret_cast<const char *>(data.data()), static_cast<std::streamsize>(data.size()));
        }
    }

    std::string to_hex(std::span<const std::uint8_t> data) {
        static constexpr char HEX[] = "0123456789abcdef";
        std::string           text;
        text.reserve(data.size() * 2);
        for (const std::uint8_t byte : data) {
            text.push_back(HEX[byte >> 4U]);
            text.push_back(HEX[byte & 0x0FU]);
        }
        return text;
    }

    // ---- SHA-256: 只用于比对金样本, 与模块语义无关 ------------------------

    constexpr std::uint32_t rotr(std::uint32_t value, std::uint32_t bits) {
        return (value >> bits) | (value << (32U - bits));
    }

    std::string sha256_hex(std::span<const std::uint8_t> data) {
        static constexpr std::uint32_t K[64] = {
            0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
            0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
            0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
            0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
            0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
            0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
            0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
            0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
        };
        std::uint32_t h[8] = {
            0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19};
        std::vector<std::uint8_t> message(data.begin(), data.end());
        const std::uint64_t       bit_length = static_cast<std::uint64_t>(data.size()) * 8U;
        message.push_back(0x80);
        while (message.size() % 64 != 56) {
            message.push_back(0);
        }
        for (int shift = 7; shift >= 0; --shift) {
            message.push_back(static_cast<std::uint8_t>(bit_length >> (shift * 8) & 0xFFU));
        }
        for (std::size_t offset = 0; offset < message.size(); offset += 64) {
            std::uint32_t w[64]{};
            for (int index = 0; index < 16; ++index) {
                const std::size_t base = offset + static_cast<std::size_t>(index) * 4;
                w[index]               = static_cast<std::uint32_t>(message[base]) << 24U |
                                         static_cast<std::uint32_t>(message[base + 1]) << 16U |
                                         static_cast<std::uint32_t>(message[base + 2]) << 8U |
                                         static_cast<std::uint32_t>(message[base + 3]);
            }
            for (int index = 16; index < 64; ++index) {
                const std::uint32_t s0 = rotr(w[index - 15], 7) ^ rotr(w[index - 15], 18) ^ (w[index - 15] >> 3U);
                const std::uint32_t s1 = rotr(w[index - 2], 17) ^ rotr(w[index - 2], 19) ^ (w[index - 2] >> 10U);
                w[index]               = w[index - 16] + s0 + w[index - 7] + s1;
            }
            std::uint32_t a = h[0];
            std::uint32_t b = h[1];
            std::uint32_t c = h[2];
            std::uint32_t d = h[3];
            std::uint32_t e = h[4];
            std::uint32_t f = h[5];
            std::uint32_t g = h[6];
            std::uint32_t i = h[7];
            for (int index = 0; index < 64; ++index) {
                const std::uint32_t s1    = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
                const std::uint32_t ch    = (e & f) ^ (~e & g);
                const std::uint32_t temp1 = i + s1 + ch + K[index] + w[index];
                const std::uint32_t s0    = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
                const std::uint32_t maj   = (a & b) ^ (a & c) ^ (b & c);
                const std::uint32_t temp2 = s0 + maj;
                i                         = g;
                g                         = f;
                f                         = e;
                e                         = d + temp1;
                d                         = c;
                c                         = b;
                b                         = a;
                a                         = temp1 + temp2;
            }
            h[0] += a;
            h[1] += b;
            h[2] += c;
            h[3] += d;
            h[4] += e;
            h[5] += f;
            h[6] += g;
            h[7] += i;
        }
        std::vector<std::uint8_t> digest(32);
        for (int index = 0; index < 8; ++index) {
            for (int byte = 0; byte < 4; ++byte) {
                digest[static_cast<std::size_t>(index) * 4 + byte] = static_cast<std::uint8_t>(
                    h[index] >> ((3 - byte) * 8) & 0xFFU);
            }
        }
        return to_hex(digest);
    }

    std::optional<std::vector<std::uint8_t>> from_hex(std::string_view text) {
        if (text.size() % 2 != 0) {
            return std::nullopt;
        }
        auto hex_digit = [](char ch) -> int {
            if (ch >= '0' && ch <= '9') {
                return ch - '0';
            }
            if (ch >= 'a' && ch <= 'f') {
                return ch - 'a' + 10;
            }
            return -1;
        };
        std::vector<std::uint8_t> data;
        for (std::size_t index = 0; index < text.size(); index += 2) {
            const int high = hex_digit(text[index]);
            const int low  = hex_digit(text[index + 1]);
            if (high < 0 || low < 0) {
                return std::nullopt;
            }
            data.push_back(static_cast<std::uint8_t>(high << 4 | low));
        }
        return data;
    }

    // ---- 格式与编解码 -----------------------------------------------------

    void format_and_codec() {
        check("sha256/标准向量",
              sha256_hex(bytes_of("abc")) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
        check("crc32c/标准向量", crc32c(bytes_of("123456789")) == 0xE3069283U);
        const auto text = bytes_of("123456789");
        const auto head = std::span<const std::uint8_t>(text).first(4);
        const auto tail = std::span<const std::uint8_t>(text).subspan(4);
        check("crc32c/分段累加", crc32c(tail, crc32c(head)) == crc32c(text));

        check("align/1", align_up(1) == 8);
        check("align/8", align_up(8) == 8);
        check("align/33", align_up(33) == 40);
        check("segment/of", segment_of(0, 1U << 20U) == 0 && segment_of(1U << 20U, 1U << 20U) == 1);
        check("segment/base", segment_base(2, 1U << 20U) == 2U << 20U);
        check("record_size/512", record_size(512) == 552);
        check("max_record_size/4096", max_record_size(4096) == 4136);

        check("文件名/生成", segment_filename(0) == "0000000000000000.wal");
        check("文件名/解析", parse_segment_filename(segment_filename(0x1234)) == 0x1234U);
        check("文件名/大小写敏感", !parse_segment_filename("000000000000000A.wal").has_value());
        check("文件名/后缀", !parse_segment_filename("0000000000000000.walx").has_value());
        check("文件名/非十六进制", !parse_segment_filename("000000000000000g.wal").has_value());
        check("文件名/长度", !parse_segment_filename("1.wal").has_value());

        check("校验页大小/512", [] {
            validate_page_size(512);
            return true;
        }());
        check_throws<WalSizeError>("校验页大小/非 2 的幂", [] { validate_page_size(1000); });
        check_throws<WalSizeError>("校验页大小/过小", [] { validate_page_size(256); });
        check_throws<WalSizeError>("校验页大小/过大", [] { validate_page_size(131072); });
        check("校验段大小/1MiB", [] {
            validate_segment_size(1U << 20U, 4096);
            return true;
        }());
        check_throws<WalSizeError>("校验段大小/非 2 的幂", [] { validate_segment_size(3U << 20U, 4096); });
        check_throws<WalSizeError>("校验段大小/不是页大小的整数倍", [] { validate_segment_size(1U << 20U, 3000); });

        SegmentHeader header;
        header.segno        = 3;
        header.generation   = 2;
        header.base_lsn     = segment_base(3, 1U << 20U);
        header.segment_size = 1U << 20U;
        header.page_size    = 512;
        header.store_id     = test_store_id();
        const auto encoded  = encode_segment_header(header);
        check("段头/长度", encoded.size() == SEGMENT_HEADER_SIZE);
        const SegmentHeader decoded = decode_segment_header(encoded);
        check("段头/往返",
              decoded.segno == header.segno && decoded.generation == header.generation &&
                  decoded.base_lsn == header.base_lsn && decoded.segment_size == header.segment_size &&
                  decoded.page_size == header.page_size && decoded.store_id == header.store_id);
        check_throws<WalFormatError>("段头/长度不足",
                                     [&] { decode_segment_header(std::span<const std::uint8_t>(encoded).first(10)); });

        auto tampered = std::vector<std::uint8_t>(encoded.begin(), encoded.end());
        tampered[0] ^= 0xFFU;
        check_throws<WalFormatError>("段头/magic", [&] { decode_segment_header(tampered); });
        tampered    = std::vector<std::uint8_t>(encoded.begin(), encoded.end());
        tampered[4] = static_cast<std::uint8_t>(FORMAT_VERSION + 1);
        check_throws<WalFormatError>("段头/版本", [&] { decode_segment_header(tampered); });
        tampered    = std::vector<std::uint8_t>(encoded.begin(), encoded.end());
        tampered[6] = 32;
        check_throws<WalFormatError>("段头/头长字段", [&] { decode_segment_header(tampered); });
        tampered = std::vector<std::uint8_t>(encoded.begin(), encoded.end());
        tampered[24] ^= 0x01U;
        check_throws<WalFormatError>("段头/base_lsn", [&] { decode_segment_header(tampered); });
        tampered = std::vector<std::uint8_t>(encoded.begin(), encoded.end());
        tampered[56] ^= 0xFFU;
        check_throws<WalFormatError>("段头/CRC", [&] { decode_segment_header(tampered); });

        const auto payload      = bytes_of("abcd");
        const auto record_bytes = encode_record(KIND_PAGE, 40, 40, payload);
        check("记录/长度含填充", record_bytes.size() == 40);
        const DecodedRecord record = decode_record(record_bytes);
        check("记录/往返",
              record.header.total_len == 36 && record.header.payload_len == 4 && record.header.kind == KIND_PAGE &&
                  record.header.prev_lsn == 40 && record.header.batch_start_lsn == 40 && record.payload == payload);

        auto broken = record_bytes;
        broken[32] ^= 0xFFU;
        check_throws<WalFormatError>("记录/载荷 CRC", [&] { decode_record(broken); });
        broken = record_bytes;
        write_u32(broken, 0, 0);
        check_throws<WalFormatError>("记录/total_len 过小", [&] { decode_record(broken); });
        broken = record_bytes;
        write_u32(broken, 0, 4096);
        check_throws<WalFormatError>("记录/total_len 过大", [&] { decode_record(broken); });
        broken = record_bytes;
        write_u32(broken, 28, 3);
        check_throws<WalFormatError>("记录/载荷长度不符", [&] { decode_record(broken); });
        check_throws<WalFormatError>("记录/长度不足",
                                     [&] { decode_record(std::span<const std::uint8_t>(record_bytes).first(10)); });

        Page0Header page0;
        page0.page_size          = 512;
        page0.page_count         = 3;
        page0.free_head          = 2;
        page0.free_pages         = 1;
        page0.generation         = 1;
        page0.segment_size       = 1U << 20U;
        page0.store_id           = test_store_id();
        const auto encoded_page0 = encode_page0(page0);
        check("页 0/长度", encoded_page0.size() == PAGE0_HEADER_SIZE);
        const Page0Header decoded_page0 = decode_page0(encoded_page0);
        check("页 0/往返",
              decoded_page0.page_size == page0.page_size && decoded_page0.page_count == page0.page_count &&
                  decoded_page0.free_head == page0.free_head && decoded_page0.free_pages == page0.free_pages &&
                  decoded_page0.segment_size == page0.segment_size && decoded_page0.store_id == page0.store_id);
        auto broken_page0 = std::vector<std::uint8_t>(encoded_page0.begin(), encoded_page0.end());
        broken_page0[0] ^= 0xFFU;
        check_throws<WalFormatError>("页 0/magic", [&] { decode_page0(broken_page0); });
        broken_page0    = std::vector<std::uint8_t>(encoded_page0.begin(), encoded_page0.end());
        broken_page0[4] = static_cast<std::uint8_t>(FORMAT_VERSION + 1);
        check_throws<WalFormatError>("页 0/版本", [&] { decode_page0(broken_page0); });
        broken_page0 = std::vector<std::uint8_t>(encoded_page0.begin(), encoded_page0.end());
        broken_page0[56] ^= 0xFFU;
        check_throws<WalFormatError>("页 0/CRC", [&] { decode_page0(broken_page0); });
        check_throws<WalFormatError>("页 0/长度不足",
                                     [&] { decode_page0(std::span<const std::uint8_t>(encoded_page0).first(10)); });
    }

    // ---- 金样本 -----------------------------------------------------------

    void golden() {
        const fs::path fixture = fs::path(PANSHI_SOURCE_DIR) / "panshi" / "wal" / "fixtures" / "golden.json";
        std::ifstream  input(fixture, std::ios::binary);
        check("金样本/可读", input.good());
        if (!input.good()) {
            return;
        }
        const std::string   text{std::istreambuf_iterator<char>(input), std::istreambuf_iterator<char>()};
        rapidjson::Document document;
        document.Parse(text.c_str());
        check("金样本/JSON 解析", !document.HasParseError());
        if (document.HasParseError()) {
            return;
        }

        StoreConfig config;
        config.page_size    = document["page_size"].GetUint();
        config.segment_size = document["segment_size"].GetUint64();
        config.pool_bytes   = document["pool_bytes"].GetInt64();
        config.sync         = true;
        auto store_id_bytes = from_hex(document["store_id"].GetString());
        check("金样本/store_id", store_id_bytes && store_id_bytes->size() == STORE_ID_SIZE);
        if (!store_id_bytes || store_id_bytes->size() != STORE_ID_SIZE) {
            return;
        }
        StoreId store_id{};
        std::copy(store_id_bytes->begin(), store_id_bytes->end(), store_id.begin());

        const fs::path root = workspace("golden");
        {
            PageStore  store(root, config, store_id);
            const auto commit_allocate = [&store](std::uint8_t fill) {
                auto tx   = store.begin();
                auto pgno = tx->allocate();
                fill_page(tx->get(pgno), fill);
                tx->commit();
            };
            commit_allocate(0x11);
            commit_allocate(0x22);
            commit_allocate(0x33);
            {
                auto tx = store.begin();
                tx->free(2);
                tx->commit();
            }
            {
                auto tx = store.begin();
                fill_page(tx->get(1), 0x44);
                tx->commit();
            }
            {
                auto tx       = store.begin();
                tx->get(1)[0] = 0x45;
                tx->commit();
            }
            store.checkpoint();
        }

        const auto data = read_bytes(root / "store.data");
        check("金样本/数据文件长度", data.size() == document["data_size"].GetUint64());
        check("金样本/数据文件摘要 (" + sha256_hex(data) + ")",
              sha256_hex(data) == document["data_sha256"].GetString());

        const auto &segments = document["segments"];
        for (rapidjson::SizeType index = 0; index < segments.Size(); ++index) {
            const std::string name  = segments[index]["name"].GetString();
            const auto        bytes = read_bytes(root / "wal" / name);
            check("金样本/段 " + name + " (" + sha256_hex(bytes) + ")",
                  sha256_hex(bytes) == segments[index]["sha256"].GetString());
            if (index == 0) {
                check("金样本/段头样本",
                      to_hex(std::span<const std::uint8_t>(bytes).first(120)) ==
                          document["wal_header_sample"].GetString());
            }
        }
    }

    // ---- 组合金样本: 增量 + checkpoint + 段轮转 + 撕裂尾部 ----------------

    void golden_matrix() {
        const fs::path fixture = fs::path(PANSHI_SOURCE_DIR) / "panshi" / "wal" / "fixtures" / "golden_matrix.json";
        std::ifstream  input(fixture, std::ios::binary);
        check("组合金样本/可读", input.good());
        if (!input.good()) {
            return;
        }
        const std::string   text{std::istreambuf_iterator<char>(input), std::istreambuf_iterator<char>()};
        rapidjson::Document document;
        document.Parse(text.c_str());
        check("组合金样本/JSON 解析", !document.HasParseError());
        if (document.HasParseError()) {
            return;
        }

        StoreConfig config;
        config.page_size    = document["page_size"].GetUint();
        config.segment_size = document["segment_size"].GetUint64();
        config.pool_bytes   = document["pool_bytes"].GetInt64();
        config.sync         = true;
        auto store_id_bytes = from_hex(document["store_id"].GetString());
        check("组合金样本/store_id", store_id_bytes && store_id_bytes->size() == STORE_ID_SIZE);
        if (!store_id_bytes || store_id_bytes->size() != STORE_ID_SIZE) {
            return;
        }
        StoreId store_id{};
        std::copy(store_id_bytes->begin(), store_id_bytes->end(), store_id.begin());

        const fs::path root = workspace("golden-matrix");
        {
            PageStore store(root, config, store_id);
            for (const std::uint8_t fill : {std::uint8_t{0x11}, std::uint8_t{0x22}, std::uint8_t{0x33}}) {
                auto tx = store.begin();
                for (int index = 0; index < 700; ++index) {
                    const auto page = tx->allocate();
                    fill_page(tx->get(page), fill);
                }
                tx->commit();
            }
            {
                auto tx = store.begin();
                for (const std::uint32_t page : {1U, 10U, 700U}) {
                    tx->get(page)[0] = 0x44;
                }
                tx->commit();
            }
            store.checkpoint();
            {
                auto tx          = store.begin();
                tx->get(1)[1]    = 0x55;
                const auto extra = tx->allocate();
                fill_page(tx->get(extra), 0x66);
                tx->commit();
            }
            store.close();
        }

        const auto data_path = root / "store.data";
        check("组合金样本/数据摘要", sha256_hex(read_bytes(data_path)) == document["data_sha256"].GetString());
        const auto &segments = document["segments"];
        for (rapidjson::SizeType index = 0; index < segments.Size(); ++index) {
            const std::string name = segments[index]["name"].GetString();
            check("组合金样本/段 " + name,
                  sha256_hex(read_bytes(root / "wal" / name)) == segments[index]["sha256"].GetString());
        }
        const std::string last_name = segments[segments.Size() - 1]["name"].GetString();
        fs::resize_file(root / "wal" / last_name, document["crash_keep_bytes"].GetUint64());

        {
            PageStore store(root, config, store_id);
            check("组合金样本/恢复页数", store.page_count() == document["recovered_page_count"].GetUint());
            const auto  prefix          = store.get(1);
            const auto &expected_prefix = document["recovered_page_1_prefix"];
            bool        prefix_ok       = true;
            for (rapidjson::SizeType index = 0; index < expected_prefix.Size(); ++index) {
                prefix_ok = prefix_ok && prefix[index] == expected_prefix[index].GetUint();
            }
            check("组合金样本/恢复首页", prefix_ok);
            store.close();
        }
        check("组合金样本/恢复数据摘要",
              sha256_hex(read_bytes(data_path)) == document["recovered_data_sha256"].GetString());
    }

    // ---- 事务 -------------------------------------------------------------

    void transaction() {
        const fs::path root = workspace("transaction");
        const StoreId  id   = test_store_id();
        PageStore      store(root, test_config(), id);
        check("事务/新库页数", store.page_count() == 1);
        check("事务/库标识", store.store_id() == id);

        {
            auto tx  = store.begin();
            auto one = tx->allocate();
            auto two = tx->allocate();
            check("事务/分配页号", one == 1 && two == 2);
            fill_page(tx->get(one), 0x11);
            fill_page(tx->get(two), 0x22);
            check_throws<WalStateError>("事务/同时两个写事务", [&] { store.begin(); });
            tx->commit();
        }
        check("事务/提交后页数", store.page_count() == 3);
        check("事务/读回第一页", store.get(1)[0] == 0x11);
        check("事务/读回第二页", store.get(2)[0] == 0x22);
        check_throws<WalCorruptError>("事务/读页 0", [&] { store.get(0); });
        check_throws<WalCorruptError>("事务/读越界", [&] { store.get(3); });

        {
            auto tx = store.begin();
            fill_page(tx->get(1), 0x33);
            const auto before = store.stats().wal_bytes;
            const auto lsn    = tx->commit();
            check("事务/提交返回末条 LSN", lsn > 0);
            check("事务/提交增长 WAL", store.stats().wal_bytes >= before);
        }
        check("事务/再次提交读到新值", store.get(1)[0] == 0x33);

        {
            auto tx   = store.begin();
            auto page = tx->allocate();
            fill_page(tx->get(page), 0x44);
            tx->rollback();
            check("事务/回滚不改变页数", store.page_count() == 3);
            check("事务/回滚后仍可开新事务", [&] {
                auto next = store.begin();
                next->rollback();
                return true;
            }());
        }

        {
            auto tx = store.begin();
            tx->free(1);
            tx->commit();
        }
        {
            auto tx   = store.begin();
            auto page = tx->allocate();
            check("事务/复用空闲页", page == 1);
            tx->rollback();
        }

        {
            auto tx = store.begin();
            check_throws<WalCorruptError>("事务/释放页 0", [&] { tx->free(0); });
            check_throws<WalCorruptError>("事务/释放越界", [&] { tx->free(99); });
            tx->rollback();
        }
        {
            auto tx = store.begin();
            tx->free(2);
            check_throws<WalStateError>("事务/重复释放", [&] { tx->free(2); });
            check_throws<WalStateError>("事务/读已释放页", [&] { tx->get(2); });
            tx->rollback();
        }

        {
            auto       tx       = store.begin();
            const auto lsn      = tx->commit();
            const auto snapshot = store.stats();
            check("事务/空提交返回当前末尾", lsn == snapshot.next_lsn);
            check_throws<WalStateError>("事务/提交后再用", [&] { tx->allocate(); });
            check_throws<WalStateError>("事务/结束再提交", [&] { tx->commit(); });
        }

        {
            auto tx   = store.begin();
            auto page = tx->allocate();
            fill_page(tx->get(page), 0x55);
            tx->commit();
        }
        const fs::path data_path = root / "store.data";
        store.close();

        PageStore reopened(root, test_config(), id);
        check("事务/重开页数", reopened.page_count() == 3);
        check("事务/重开内容", reopened.get(1)[0] == 0x55 && reopened.get(2)[0] == 0x22);
        check("事务/重开恢复报告", reopened.recovery().replayed_batches >= 1);
        reopened.close();

        check("事务/数据文件存在", fs::exists(data_path));
    }

    // ---- checkpoint 与恢复 ------------------------------------------------

    void checkpoint_and_recovery() {
        const fs::path root = workspace("checkpoint");
        const StoreId  id   = test_store_id();
        {
            PageStore store(root, test_config(), id);
            auto      tx   = store.begin();
            auto      page = tx->allocate();
            fill_page(tx->get(page), 0x66);
            tx->commit();
            check("checkpoint/提交后脏页", store.stats().dirty_pages > 0);
            check_throws<WalStateError>("checkpoint/有事务时拒绝", [&] {
                auto open = store.begin();
                try {
                    store.checkpoint();
                } catch (...) {
                    open->rollback();
                    throw;
                }
            });
            const CheckpointStats stats = store.checkpoint();
            check("checkpoint/写回页数", stats.pages_written >= 1);
            check("checkpoint/推进 redo", stats.redo_lsn > 0);
            check("checkpoint/脏页清零", store.stats().dirty_pages == 0);
            check("checkpoint/记录 LSN", store.stats().checkpoint_lsn > 0);
        }
        {
            PageStore store(root, test_config(), id);
            check("checkpoint/重开内容", store.get(1)[0] == 0x66);
            check("checkpoint/重开 checkpoint 点", store.recovery().checkpoint_lsn > 0);
        }

        const fs::path auto_root        = workspace("auto-checkpoint");
        StoreConfig    auto_conf        = test_config();
        auto_conf.auto_checkpoint_bytes = 1;
        {
            PageStore store(auto_root, auto_conf, id);
            auto      tx   = store.begin();
            auto      page = tx->allocate();
            fill_page(tx->get(page), 0x77);
            tx->commit();
            for (int attempt = 0; attempt < 200 && store.stats().checkpoint_lsn == 0; ++attempt) {
                std::this_thread::sleep_for(std::chrono::milliseconds(10));
            }
            check("自动 checkpoint/已触发", store.stats().checkpoint_lsn > 0);
            check("自动 checkpoint/段数", store.stats().segment_count == 1);
        }
        {
            PageStore store(auto_root, auto_conf, id);
            check("自动 checkpoint/重开内容", store.get(1)[0] == 0x77);
        }

        const fs::path stable_root = workspace("stable");
        {
            PageStore store(stable_root, test_config(), id);
            auto      tx   = store.begin();
            auto      page = tx->allocate();
            fill_page(tx->get(page), 0x88);
            tx->commit();
        }
        {
            PageStore store(stable_root, test_config(), id);
        }
        const auto data_before = read_bytes(stable_root / "store.data");
        const auto wal_before  = read_bytes(stable_root / "wal" / segment_filename(0));
        {
            PageStore store(stable_root, test_config(), id);
        }
        check("恢复/数据文件幂等", read_bytes(stable_root / "store.data") == data_before);
        check("恢复/WAL 幂等", read_bytes(stable_root / "wal" / segment_filename(0)) == wal_before);

        const fs::path torn_root = workspace("torn");
        {
            PageStore store(torn_root, test_config(), id);
            for (const std::uint8_t fill : {std::uint8_t{0x11}, std::uint8_t{0x22}}) {
                auto tx   = store.begin();
                auto page = tx->allocate();
                fill_page(tx->get(page), fill);
                tx->commit();
            }
        }
        {
            const fs::path segment = torn_root / "wal" / segment_filename(0);
            File           file    = File::open(segment);
            file.truncate_to(file.size() - 5);
            file.close();
        }
        {
            PageStore store(torn_root, test_config(), id);
            check("恢复/撕裂尾部有记录", store.recovery().torn_at.has_value());
            check("恢复/撕裂前数据保留", store.get(1)[0] == 0x11);
            check("恢复/撕裂后的提交丢弃", store.page_count() == 2);
        }

        const fs::path orphan_root = workspace("orphan");
        {
            PageStore store(orphan_root, test_config(), id);
        }
        fs::remove(orphan_root / "store.data");
        check_throws<WalCorruptError>("恢复/有 WAL 无数据文件",
                                      [&] { PageStore store(orphan_root, test_config(), id); });

        const fs::path truncated_root = workspace("truncated");
        {
            PageStore store(truncated_root, test_config(), id);
        }
        fs::resize_file(truncated_root / "store.data", 100);
        check_throws<WalCorruptError>("恢复/数据文件不足一页",
                                      [&] { PageStore store(truncated_root, test_config(), id); });
    }

    // ---- 写者锁 -----------------------------------------------------------

    void writer_lock() {
        const fs::path root = workspace("writer-lock");
        const StoreId  id   = test_store_id();
        PageStore      store(root, test_config(), id);
        check_throws<WalStateError>("写者锁/第二个写者被拒", [&] { PageStore second(root, test_config(), id); });
        store.close();
        PageStore again(root, test_config(), id);
        check("写者锁/释放后可重开", again.page_count() == 1);
    }

    // ---- 文件锁 -----------------------------------------------------------

    /// 在子进程里持锁, 直到停止标记文件出现; 用于验证跨进程互斥。
    void hold_lock_in_child(const fs::path &self, const fs::path &path, const fs::path &ready, const fs::path &stop) {
#ifdef _WIN32
        const std::string exe        = self.string();
        const std::string lock_path  = path.string();
        const std::string ready_path = ready.string();
        const std::string stop_path  = stop.string();
        const char *const args[]     = {
            exe.c_str(), "--hold-lock", lock_path.c_str(), ready_path.c_str(), stop_path.c_str(), nullptr};
        const intptr_t pid = ::_spawnv(_P_NOWAIT, exe.c_str(), args);
        if (pid == -1) {
            return;
        }
        int status = 0;
        ::_cwait(&status, pid, 0);
#else
        const pid_t pid = ::fork();
        if (pid == 0) {
            ::execl(self.c_str(),
                    self.c_str(),
                    "--hold-lock",
                    path.c_str(),
                    ready.c_str(),
                    stop.c_str(),
                    static_cast<char *>(nullptr));
            ::_exit(127);
        }
        if (pid < 0) {
            return;
        }
        int status = 0;
        ::waitpid(pid, &status, 0);
#endif
    }

    void file_lock(const fs::path &self) {
        const fs::path root = workspace("file-lock");
        const fs::path path = root / "store.lock";

        {
            FileLock writer = acquire_lock(path);
            check("文件锁/排它锁可获取", writer.is_open());
            check_throws<WalStateError>("文件锁/第二个写者被拒", [&] { (void)acquire_lock(path); });
            check_throws<WalStateError>("文件锁/写者期间读者被拒", [&] { (void)acquire_lock(path, true); });
        }
        {
            FileLock reader = acquire_lock(path, true);
            check("文件锁/读者可获取", reader.is_open());
            FileLock second = acquire_lock(path, true);
            check("文件锁/读者可并存", second.is_open());
            check_throws<WalStateError>("文件锁/读者期间写者被拒", [&] { (void)acquire_lock(path); });
            second.release();
            check("文件锁/内层读者释放", !second.is_open());
        }
        {
            FileLock writer = acquire_lock(path);
            check("文件锁/读者退出后写者可用", writer.is_open());
        }

        const fs::path ready = root / "child-ready";
        const fs::path stop  = root / "child-stop";
        std::thread    child([&] { hold_lock_in_child(self, path, ready, stop); });
        for (int attempt = 0; attempt < 200 && !fs::exists(ready); ++attempt) {
            std::this_thread::sleep_for(std::chrono::milliseconds(10));
        }
        check("文件锁/子进程持锁", fs::exists(ready));
        check_throws<WalStateError>("文件锁/跨进程写者被拒", [&] { (void)acquire_lock(path, false, false); });
        check_throws<WalStateError>("文件锁/跨进程读者被拒", [&] { (void)acquire_lock(path, true, false); });
        std::ofstream(stop).put('1');
        child.join();
        {
            FileLock lock = acquire_lock(path);
            check("文件锁/子进程释放后可获取", lock.is_open());
        }

        check_throws<std::system_error>("文件锁/目录不存在报错",
                                        [&] { (void)acquire_lock(root / "missing" / "store.lock"); });
        fs::create_directories(root / "missing");
        {
            FileLock lock = acquire_lock(root / "missing" / "store.lock");
            check("文件锁/失败未占登记", lock.is_open());
        }
        check_throws<std::system_error>("文件锁/锁到目录报错", [&] { (void)acquire_lock(root); });
    }

    // ---- 后台刷脏 ---------------------------------------------------------

    void background_flush() {
        const fs::path root      = workspace("flush-thread");
        const StoreId  id        = test_store_id();
        StoreConfig    config    = test_config();
        config.flush_interval_ms = 1;
        std::uint32_t page       = 0;
        {
            PageStore store(root, config, id);
            auto      tx = store.begin();
            page         = tx->allocate();
            fill_page(tx->get(page), 0x5A);
            tx->commit();
            const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(2);
            while (store.stats().dirty_pages > 0 && std::chrono::steady_clock::now() < deadline) {
                std::this_thread::sleep_for(std::chrono::milliseconds(5));
            }
            check("后台刷脏清空脏页", store.stats().dirty_pages == 0);
        }
        {
            PageStore  store(root, test_config(), id);
            const auto data = store.get(page);
            check("后台刷脏内容", data[0] == 0x5A);
        }
    }

    // ---- 只读视图 ---------------------------------------------------------

    void store_reader() {
        const fs::path root = workspace("store-reader");
        const StoreId  id   = test_store_id();
        std::uint32_t  page = 0;
        PageStore      store(root, test_config(), id);
        {
            auto tx = store.begin();
            page    = tx->allocate();
            fill_page(tx->get(page), 0x31);
            tx->commit();
        }
        {
            StoreReader reader(root);
            check("只读视图/页数", reader.page_count() == store.page_count());
            check("只读视图/已提交页", reader.get(page)[0] == 0x31);
        }
        {
            auto tx   = store.begin();
            auto view = tx->get(page);
            view[0]   = 0x11;
            view[1]   = 0x22;
            view[2]   = 0x33;
            view[3]   = 0x44;
            tx->commit();
        }
        {
            StoreReader reader(root);
            const auto  data = reader.get(page);
            const bool  head = data[0] == 0x11 && data[1] == 0x22 && data[2] == 0x33 && data[3] == 0x44 &&
                               data[4] == 0x31;
            check("只读视图/增量重放", head);
            check_throws<WalCorruptError>("只读视图/页号越界", [&] { (void)reader.get(0); });
            check_throws<WalCorruptError>("只读视图/未分配页", [&] { (void)reader.get(99); });
        }
        store.checkpoint();
        {
            StoreReader reader(root);
            check("只读视图/数据文件页", reader.get(page)[0] == 0x11);
        }
        store.close();

        const fs::path missing = workspace("store-reader-missing");
        check_throws<std::system_error>("只读视图/缺数据文件", [&] { StoreReader reader(missing); });

        const fs::path short_root = workspace("store-reader-short");
        {
            std::ofstream out(short_root / "store.data", std::ios::binary);
            out << "0123456789";
        }
        check_throws<WalFormatError>("只读视图/页 0 头不足", [&] { StoreReader reader(short_root); });

        const fs::path header_only = workspace("store-reader-header-only");
        {
            Page0Header header;
            header.page_size    = 512;
            header.page_count   = 2;
            header.generation   = 1;
            header.segment_size = 1U << 20U;
            header.store_id     = id;
            const auto    bytes = encode_page0(header);
            std::ofstream out(header_only / "store.data", std::ios::binary);
            out.write(reinterpret_cast<const char *>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
        }
        check_throws<WalCorruptError>("只读视图/页 0 不足一页", [&] { StoreReader reader(header_only); });

        const fs::path cut    = workspace("store-reader-truncated");
        std::uint32_t  second = 0;
        {
            PageStore  store2(cut, test_config(), id);
            auto       tx    = store2.begin();
            const auto first = tx->allocate();
            second           = tx->allocate();
            fill_page(tx->get(first), 0x61);
            fill_page(tx->get(second), 0x62);
            tx->commit();
            store2.checkpoint();
        }
        fs::resize_file(cut / "store.data", 2 * 512);
        {
            StoreReader reader(cut);
            check_throws<WalCorruptError>("只读视图/缺页", [&] { (void)reader.get(second); });
        }
    }

    // ---- 组提交 -----------------------------------------------------------

    void group_commit() {
        const fs::path             root = workspace("store-group");
        PageStore                  store(root, test_config(), test_store_id());
        std::vector<std::uint32_t> pages;
        {
            auto tx = store.begin();
            for (int index = 0; index < 4; ++index) {
                pages.push_back(tx->allocate());
            }
            tx->commit();
        }
        std::vector<std::thread> workers;
        for (std::size_t index = 0; index < pages.size(); ++index) {
            workers.emplace_back([&store, &pages, index] {
                for (std::uint8_t round = 0; round < 3; ++round) {
                    std::unique_ptr<PageTx> tx;
                    while (!tx) {
                        try {
                            tx = store.begin();
                        } catch (const WalStateError &) {
                            std::this_thread::yield();
                        }
                    }
                    tx->get(pages[index])[0] = static_cast<std::uint8_t>((index + 1) * 10 + round);
                    tx->commit();
                }
            });
        }
        for (auto &worker : workers) {
            worker.join();
        }
        for (std::size_t index = 0; index < pages.size(); ++index) {
            const auto data = store.get(pages[index]);
            check("组提交/并发提交结果", data[0] == static_cast<std::uint8_t>((index + 1) * 10 + 2));
        }
        store.close();
    }

    // ---- 只读视图跟随与页校验 ---------------------------------------------

    void reader_follow_crc() {
        const fs::path root = workspace("store-reader-follow");
        const StoreId  id   = test_store_id();
        std::uint32_t  page = 0;
        PageStore      store(root, test_config(), id);
        {
            auto tx = store.begin();
            page    = tx->allocate();
            fill_page(tx->get(page), 0x41);
            tx->commit();
        }
        StoreReader reader(root);
        const auto  first_end = reader.end_lsn();
        check("跟随/初始水位", first_end > 0);
        check("跟随/初始内容", reader.get(page)[0] == 0x41);
        {
            auto tx          = store.begin();
            tx->get(page)[0] = 0x42;
            tx->commit();
        }
        check("跟随/刷新前旧视图", reader.get(page)[0] == 0x41);
        check("跟随/刷新返回记录", reader.refresh() >= 1);
        check("跟随/水位前进", reader.end_lsn() > first_end);
        check("跟随/刷新后内容", reader.get(page)[0] == 0x42);
        check("跟随/等待到达", reader.wait_for_lsn(reader.end_lsn(), std::chrono::milliseconds(100)));
        check("跟随/等待超时", !reader.wait_for_lsn(UINT64_MAX, std::chrono::milliseconds(20)));
        store.checkpoint();
        store.close();

        const fs::path data_path = root / "store.data";
        auto           bytes     = read_bytes(data_path);
        bytes[512] ^= 0xFF;
        std::ofstream output(data_path, std::ios::binary);
        output.write(reinterpret_cast<const char *>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
        output.close();
        StoreReader broken(root);
        check_throws<WalCorruptError>("跟随/页 CRC 不符", [&] { (void)broken.get(page); });

        const fs::path missing = workspace("store-reader-crc-missing");
        {
            PageStore  store2(missing, test_config(), id);
            auto       tx   = store2.begin();
            const auto pgno = tx->allocate();
            fill_page(tx->get(pgno), 0x43);
            tx->commit();
            store2.checkpoint();
        }
        fs::remove(missing / "store.crc");
        StoreReader absent(missing);
        check_throws<WalCorruptError>("跟随/缺校验表", [&] { (void)absent.get(1); });
    }

    // ---- 并发压力: 多线程提交 + 后台刷脏 + 读者 ---------------------------

    void reader_commit_stress() {
        const fs::path root      = workspace("store-stress");
        StoreConfig    config    = test_config();
        config.pool_bytes        = 4096 * 512;
        config.flush_interval_ms = 1;
        PageStore                  store(root, config, test_store_id());
        std::vector<std::uint32_t> pages;
        {
            auto tx = store.begin();
            for (int index = 0; index < 32; ++index) {
                pages.push_back(tx->allocate());
            }
            tx->commit();
        }

        std::atomic<bool> stop{false};
        std::atomic<bool> failed{false};
        std::thread       reader([&] {
            try {
                StoreReader reader(root);
                while (!stop.load()) {
                    reader.refresh();
                    for (std::uint32_t page = 1; page <= 32; ++page) {
                        if (page >= reader.page_count()) {
                            continue;
                        }
                        if (reader.get(page)[0] > 4) {
                            failed.store(true);
                            return;
                        }
                    }
                    std::this_thread::sleep_for(std::chrono::milliseconds(2));
                }
                reader.refresh();
            } catch (...) {
                failed.store(true);
            }
        });

        std::vector<std::thread> writers;
        for (std::size_t thread = 0; thread < 4; ++thread) {
            writers.emplace_back([&store, &pages, &failed, thread] {
                try {
                    for (std::size_t round = 0; round < 40; ++round) {
                        std::unique_ptr<PageTx> tx;
                        while (!tx) {
                            try {
                                tx = store.begin();
                            } catch (const WalStateError &) {
                                std::this_thread::yield();
                            }
                        }
                        for (std::size_t index = thread * 8; index < (thread + 1) * 8; ++index) {
                            tx->get(pages[index])[0] = static_cast<std::uint8_t>(thread + 1);
                            tx->get(pages[index])[1] = static_cast<std::uint8_t>(round);
                        }
                        tx->commit();
                        std::this_thread::sleep_for(std::chrono::milliseconds(1));
                    }
                } catch (...) {
                    failed.store(true);
                }
            });
        }
        for (auto &writer : writers) {
            writer.join();
        }
        stop.store(true);
        reader.join();
        check("压力/无异常", !failed.load());
        for (std::uint32_t page : pages) {
            const auto data = store.get(page);
            check("压力/终值", data[0] == static_cast<std::uint8_t>((page - 1) / 8 + 1) && data[1] == 39);
        }
        store.close();
    }

    /// 在子进程里运行只读视图循环, 直到停止标记出现; 返回子进程退出码。
    int spawn_reader_child(const fs::path &self,
                           const fs::path &root,
                           const fs::path &ready,
                           const fs::path &stop,
                           const fs::path &end_file) {
#ifdef _WIN32
        const std::string exe       = self.string();
        const std::string root_str  = root.string();
        const std::string ready_str = ready.string();
        const std::string stop_str  = stop.string();
        const std::string end_str   = end_file.string();
        const char *const args[]    = {exe.c_str(),
                                       "--reader-helper",
                                       root_str.c_str(),
                                       ready_str.c_str(),
                                       stop_str.c_str(),
                                       end_str.c_str(),
                                       nullptr};
        const intptr_t    pid       = ::_spawnv(_P_NOWAIT, exe.c_str(), args);
        if (pid == -1) {
            return -1;
        }
        int status = 0;
        ::_cwait(&status, pid, 0);
        return status;
#else
        const pid_t pid = ::fork();
        if (pid == 0) {
            ::execl(self.c_str(),
                    self.c_str(),
                    "--reader-helper",
                    root.c_str(),
                    ready.c_str(),
                    stop.c_str(),
                    end_file.c_str(),
                    static_cast<char *>(nullptr));
            ::_exit(127);
        }
        if (pid < 0) {
            return -1;
        }
        int status = 0;
        ::waitpid(pid, &status, 0);
        return WIFEXITED(status) ? WEXITSTATUS(status) : -1;
#endif
    }

    void reader_process_stress(const fs::path &self) {
        const fs::path root      = workspace("store-reader-process");
        StoreConfig    config    = test_config();
        config.pool_bytes        = 4096 * 512;
        config.flush_interval_ms = 1;
        PageStore                  store(root, config, test_store_id());
        std::vector<std::uint32_t> pages;
        {
            auto tx = store.begin();
            for (int index = 0; index < 32; ++index) {
                pages.push_back(tx->allocate());
            }
            tx->commit();
        }
        std::uint64_t initial_end = 0;
        {
            StoreReader probe(root);
            initial_end = probe.end_lsn();
        }

        const fs::path ready    = root / "reader.ready";
        const fs::path stop     = root / "reader.stop";
        const fs::path end_file = root / "reader.end";
        int            status   = -1;
        std::thread    watcher([&] { status = spawn_reader_child(self, root, ready, stop, end_file); });
        for (int attempt = 0; attempt < 500 && !fs::exists(ready); ++attempt) {
            std::this_thread::sleep_for(std::chrono::milliseconds(10));
        }
        check("跨进程读者/就绪", fs::exists(ready));

        std::atomic<bool>        failed{false};
        std::vector<std::thread> writers;
        for (std::size_t thread = 0; thread < 4; ++thread) {
            writers.emplace_back([&store, &pages, &failed, thread] {
                try {
                    for (std::size_t round = 0; round < 40; ++round) {
                        std::unique_ptr<PageTx> tx;
                        while (!tx) {
                            try {
                                tx = store.begin();
                            } catch (const WalStateError &) {
                                std::this_thread::yield();
                            }
                        }
                        for (std::size_t index = thread * 8; index < (thread + 1) * 8; ++index) {
                            tx->get(pages[index])[0] = static_cast<std::uint8_t>(thread + 1);
                            tx->get(pages[index])[1] = static_cast<std::uint8_t>(round);
                        }
                        tx->commit();
                        std::this_thread::sleep_for(std::chrono::milliseconds(1));
                    }
                } catch (...) {
                    failed.store(true);
                }
            });
        }
        for (auto &writer : writers) {
            writer.join();
        }
        std::ofstream(stop).put('1');
        watcher.join();
        check("跨进程读者/无异常", !failed.load());
        check("跨进程读者/退出", status == 0);
        std::uint64_t reported = 0;
        {
            std::ifstream in(end_file);
            in >> reported;
        }
        check("跨进程读者/水位推进", reported > initial_end);
        for (const std::uint32_t page : pages) {
            const auto data = store.get(page);
            check("跨进程读者/终值", data[0] == static_cast<std::uint8_t>((page - 1) / 8 + 1) && data[1] == 39);
        }
        store.close();
    }

    // ---- 崩溃矩阵 ---------------------------------------------------------

    void crash_matrix() {
        const StoreId id   = test_store_id();
        std::uint32_t page = 0;
        for (const auto &[stage, expected] : std::initializer_list<std::pair<std::string, std::uint8_t>>{
                 {"after_wal_append", 0x11}, {"after_wal_sync", 0x22}, {"after_pool_apply", 0x22}}) {
            const fs::path root = workspace("crash-" + stage);
            {
                PageStore store(root, test_config(), id);
                auto      tx = store.begin();
                page         = tx->allocate();
                fill_page(tx->get(page), 0x11);
                tx->commit();
                store.checkpoint();
            }
            std::uint64_t durable = 0;
            {
                PageStore store(root, test_config(), id, stage);
                auto      tx = store.begin();
                fill_page(tx->get(page), 0x22);
                bool injected = false;
                try {
                    tx->commit();
                } catch (const WalCrashInjected &) {
                    injected = true;
                }
                check("崩溃/" + stage, injected);
                durable = store.stats().durable_lsn;
                store.close();
            }
            truncate_wal(root, durable, test_config().segment_size);
            {
                PageStore store(root, test_config(), id);
                check("崩溃后内容/" + stage, store.get(page)[0] == expected);
                check("崩溃后页数/" + stage, store.page_count() == 2);
            }
        }

        for (const std::string stage : {"after_data_flush", "after_checkpoint_record"}) {
            const fs::path root = workspace("crash-" + stage);
            {
                PageStore store(root, test_config(), id);
                auto      tx = store.begin();
                page         = tx->allocate();
                fill_page(tx->get(page), 0x11);
                tx->commit();
                store.checkpoint();
                auto tx2 = store.begin();
                fill_page(tx2->get(page), 0x22);
                tx2->commit();
            }
            {
                PageStore store(root, test_config(), id, stage);
                bool      injected = false;
                try {
                    store.checkpoint();
                } catch (const WalCrashInjected &) {
                    injected = true;
                }
                check("崩溃/" + stage, injected);
            }
            {
                PageStore store(root, test_config(), id);
                check("崩溃后内容/" + stage, store.get(page)[0] == 0x22);
                check("崩溃后可再 checkpoint", store.checkpoint().redo_lsn > 0);
            }
        }
    }

    // ---- 撕裂尾部穷举 -----------------------------------------------------

    void torn_tail_every_offset() {
        const StoreId  id   = test_store_id();
        const fs::path base = workspace("tear-base");
        {
            PageStore store(base, test_config(), id);
            {
                auto tx = store.begin();
                fill_page(tx->get(tx->allocate()), 0x11);
                tx->commit();
            }
            {
                auto tx       = store.begin();
                tx->get(1)[5] = 0x12;
                tx->commit();
            }
            {
                auto tx = store.begin();
                fill_page(tx->get(tx->allocate()), 0x22);
                tx->commit();
            }
            store.close();
        }

        fs::path segment;
        for (const auto &entry : fs::directory_iterator(base / "wal")) {
            if (segment.empty() || entry.path().filename() > segment.filename()) {
                segment = entry.path();
            }
        }
        const auto blob = read_bytes(segment);
        const auto data = read_bytes(base / "store.data");
        const auto crc  = read_bytes(base / "store.crc");

        const fs::path work = workspace("tear-work");
        fs::create_directories(work / "wal");
        std::uint32_t          last_count = 1;
        std::set<std::uint8_t> visible;
        for (std::size_t cut = 0; cut <= blob.size(); ++cut) {
            write_bytes(work / "store.data", data);
            write_bytes(work / "store.crc", crc);
            write_bytes(work / "wal" / segment.filename(), std::span<const std::uint8_t>(blob.data(), cut));
            try {
                PageStore  store(work, test_config(), id);
                const auto count = store.page_count();
                if (count < last_count) {
                    check("撕裂穷举/页数回退", false);
                    return;
                }
                last_count = count;
                for (std::uint32_t page = 1; page < count; ++page) {
                    if (store.get(page).size() != test_config().page_size) {
                        check("撕裂穷举/页长", false);
                        return;
                    }
                }
                if (count > 1) {
                    visible.insert(store.get(1)[5]);
                }
                if (cut == blob.size() && count != 3) {
                    check("撕裂穷举/完整段页数", false);
                    return;
                }
                store.close();
            } catch (const WalFormatError &) {
                continue;
            } catch (const WalCorruptError &) {
                continue;
            } catch (const std::exception &error) {
                check(std::string("撕裂穷举/未预期异常: ") + error.what(), false);
                return;
            }
        }
        check("撕裂穷举/可见值", visible.size() == 2 && visible.count(0x11) == 1 && visible.count(0x12) == 1);
    }

    // ---- 页校验 -----------------------------------------------------------

    void page_checksum() {
        const fs::path root = workspace("crc");
        const StoreId  id   = test_store_id();
        {
            PageStore store(root, test_config(), id);
            auto      tx   = store.begin();
            auto      page = tx->allocate();
            fill_page(tx->get(page), 0x99);
            tx->commit();
            store.checkpoint();
            check("校验/表长度",
                  fs::file_size(root / "store.crc") == static_cast<std::uintmax_t>(store.page_count()) * 4);
        }
        fs::remove(root / "store.crc");
        {
            PageStore  store(root, test_config(), id);
            const auto data = store.get(1);
            check("校验/缺表重建", data[0] == 0x99);
        }
        {
            const fs::path data_path = root / "store.data";
            auto           bytes     = read_bytes(data_path);
            bytes[512] ^= 0xFF;
            std::ofstream output(data_path, std::ios::binary);
            output.write(reinterpret_cast<const char *>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
        }
        {
            PageStore store(root, test_config(), id);
            check_throws<WalCorruptError>("校验/数据页 CRC 不符", [&] { (void)store.get(1); });
        }
    }

    // ---- 配置身份 ---------------------------------------------------------

    void identity() {
        const fs::path root = workspace("identity");
        const StoreId  id   = test_store_id();
        {
            PageStore store(root, test_config(), id);
        }
        StoreConfig wrong_page = test_config();
        wrong_page.page_size   = 1024;
        check_throws<WalFormatError>("身份/page_size 不一致", [&] { PageStore store(root, wrong_page, id); });

        StoreConfig wrong_segment  = test_config();
        wrong_segment.segment_size = 2U << 20U;
        check_throws<WalFormatError>("身份/segment_size 不一致", [&] { PageStore store(root, wrong_segment, id); });

        StoreId other = id;
        other[0]      = 9;
        check_throws<WalFormatError>("身份/store_id 不一致", [&] { PageStore store(root, test_config(), other); });

        StoreConfig bad_pool = test_config();
        bad_pool.pool_bytes  = 0;
        check_throws<WalSizeError>("身份/pool_bytes 非正",
                                   [&] { PageStore store(workspace("bad-pool"), bad_pool, id); });
        StoreConfig bad_auto           = test_config();
        bad_auto.auto_checkpoint_bytes = 0;
        check_throws<WalSizeError>("身份/auto_checkpoint 为零",
                                   [&] { PageStore store(workspace("bad-auto"), bad_auto, id); });
    }

    // ---- 日志与扫描 -------------------------------------------------------

    void log_and_reader() {
        const StoreId id = test_store_id();

        const fs::path empty_root = workspace("reader-empty");
        {
            WalReader  reader(empty_root, 512, 1U << 20U, id);
            const auto scan = reader.scan();
            check("扫描/空目录", scan.batches.empty() && scan.records.empty() && scan.end_lsn == 0);
            check("扫描/空目录无 checkpoint", scan.last_checkpoint() == nullptr);
        }

        const fs::path write_root = workspace("reader-write");
        {
            WalLog log(write_root, 512, 1U << 20U, id);
            check("日志/新目录段数", log.segment_count() == 1);
            check("日志/新目录起始 LSN", log.next_lsn() == SEGMENT_HEADER_SIZE);
            const std::uint64_t start = log.next_lsn();
            const auto          first = log.append(KIND_PAGE, 0, start, page_payload(1, 0x11, 512));
            const auto          last  = log.append(KIND_COMMIT, first, start, std::vector<std::uint8_t>{2, 0, 0, 0});
            log.sync();
            check("日志/LSN 推进", log.next_lsn() == last + 40);
            check("日志/durable 与 next 一致", log.durable_lsn() == log.next_lsn());

            WalReader  reader(write_root, 512, 1U << 20U, id);
            const auto scan = reader.scan();
            check("扫描/一条批次", scan.batches.size() == 1);
            check("扫描/物理记录数", scan.records.size() == 2);
            check("扫描/批次页数", scan.batches[0].page_count == 2);
            check("扫描/批次页记录", scan.batches[0].records.size() == 1);
            check("扫描/最后记录 LSN", scan.last_record_lsn() == last);
            check("扫描/无撕裂", !scan.torn_at.has_value());
            check("扫描/末尾 LSN", scan.end_lsn == last + 40);

            const auto middle = reader.scan(last + 1);
            check("扫描/批次中点保留整批", middle.batches.size() == 1);
            const auto filtered = reader.scan(scan.end_lsn);
            check("扫描/按 LSN 过滤", filtered.batches.empty() && filtered.records.empty());

            const auto uncommitted_start = log.next_lsn();
            const auto orphan            = log.append(KIND_PAGE, last, uncommitted_start, page_payload(2, 0x22, 512));
            log.sync();
            const auto pending = reader.scan();
            check("扫描/未提交尾部不可见", pending.batches.size() == 1 && pending.records.size() == 3);

            const auto checkpoint_lsn = log.next_lsn();
            log.append(KIND_CHECKPOINT, orphan, 0, encode_checkpoint_payload(0, 2));
            log.sync();
            const auto with_checkpoint = reader.scan();
            check("扫描/独立 checkpoint", with_checkpoint.checkpoints.size() == 1);
            check("扫描/最后 checkpoint",
                  with_checkpoint.last_checkpoint() != nullptr &&
                      with_checkpoint.last_checkpoint()->lsn == checkpoint_lsn);
        }

        const fs::path checkpoint_root = workspace("reader-checkpoint");
        {
            WalLog log(checkpoint_root, 512, 1U << 20U, id);
            log.append(KIND_CHECKPOINT, 0, 64, encode_checkpoint_payload(0, 1));
            log.sync();
        }
        WalReader checkpoint_reader(checkpoint_root, 512, 1U << 20U, id);
        {
            const auto scan = checkpoint_reader.scan();
            check("扫描/checkpoint 非独立记录", scan.torn_at.has_value() && scan.records.empty());
            check("扫描/checkpoint 撕裂原因", scan.reason.find("checkpoint 不是独立记录") != std::string::npos);
        }

        constexpr std::uint64_t SEGMENT  = 1U << 20U;
        const auto append_until_rotation = [](WalLog &log, std::uint64_t prev, std::uint8_t fill, std::size_t &count) {
            const std::uint64_t before = segment_of(log.next_lsn(), 1U << 20U);
            std::uint64_t       last   = prev;
            while (segment_of(log.next_lsn(), 1U << 20U) == before) {
                last = log.append(KIND_PAGE, last, SEGMENT_HEADER_SIZE, page_payload(1, fill, 512));
                ++count;
            }
            return last;
        };

        const fs::path rotate_root = workspace("reader-rotate");
        {
            WalLog      log(rotate_root, 512, SEGMENT, id);
            std::size_t count = 0;
            const auto  last  = append_until_rotation(log, 0, 0xAB, count);
            const auto  extra = log.append(KIND_PAGE, last, SEGMENT_HEADER_SIZE, page_payload(2, 0x22, 512));
            log.sync();
            check("日志/轮转到新段", log.segment_count() == 2);
            check("日志/轮转后段号", segment_of(extra, SEGMENT) == 1);

            WalReader  reader(rotate_root, 512, SEGMENT, id);
            const auto scan = reader.scan();
            check("扫描/跨段记录", scan.records.size() == count + 1 && !scan.torn_at.has_value());

            const auto removed = log.recycle(1);
            check("日志/整段回收", removed == 1 && log.segment_count() == 1);
            check("日志/回收后最旧 LSN", log.oldest_lsn() == SEGMENT);
            check_throws<WalPurgedError>("扫描/回收后请求更早 LSN", [&] { (void)reader.scan(64); });

            const std::uint64_t resume_point = log.next_lsn();
            log.resume(resume_point);
            check("日志/复位写指针", log.next_lsn() == resume_point);
        }

        const fs::path gap_root = workspace("reader-gap");
        {
            WalLog        log(gap_root, 512, SEGMENT, id);
            std::size_t   count = 0;
            std::uint64_t prev  = append_until_rotation(log, 0, 0xCD, count);
            prev                = append_until_rotation(log, prev, 0xCE, count);
            log.sync();
            check("扫描/造出三段", log.segment_count() == 3);
        }
        fs::remove(gap_root / segment_filename(1));
        WalReader gap_reader(gap_root, 512, SEGMENT, id);
        check_throws<WalCorruptError>("扫描/段号不连续", [&] { (void)gap_reader.scan(); });

        const fs::path torn_root = workspace("reader-torn");
        {
            WalLog log(torn_root, 512, 1U << 20U, id);
            log.append(KIND_PAGE, 0, 64, page_payload(1, 0x44, 512));
            log.sync();
        }
        {
            const fs::path            segment = torn_root / segment_filename(0);
            File                      file    = File::open(segment);
            const auto                size    = file.size();
            std::vector<std::uint8_t> garbage(32, 0);
            write_u32(garbage, 0, 999999);
            file.write_at(size, garbage);
            file.close();
        }
        WalReader torn_reader(torn_root, 512, 1U << 20U, id);
        {
            const auto scan = torn_reader.scan();
            check("扫描/长度越界撕裂", scan.torn_at.has_value() && scan.records.size() == 1);
            check("扫描/撕裂原因", scan.reason.find("记录长度越界") != std::string::npos);
        }

        const fs::path commit_root = workspace("reader-commit");
        {
            WalLog log(commit_root, 512, 1U << 20U, id);
            log.append(KIND_COMMIT, 0, 64, std::vector<std::uint8_t>{1, 0, 0, 0});
            log.sync();
        }
        WalReader commit_reader(commit_root, 512, 1U << 20U, id);
        check_throws<WalCorruptError>("扫描/孤立提交", [&] { (void)commit_reader.scan(); });

        const fs::path identity_root = workspace("reader-identity");
        {
            WalLog log(identity_root, 512, 1U << 20U, id);
            log.sync();
        }
        StoreId other = id;
        other[3]      = 9;
        WalReader other_reader(identity_root, 512, 1U << 20U, other);
        check_throws<WalFormatError>("扫描/store_id 不一致", [&] { (void)other_reader.scan(); });
    }

}  // namespace

int main(int argc, char **argv) {
    if (argc == 5 && std::string(argv[1]) == "--hold-lock") {
        try {
            FileLock lock = acquire_lock(argv[2]);
            std::ofstream(argv[3]).put('1');
            while (!std::filesystem::exists(argv[4])) {
                std::this_thread::sleep_for(std::chrono::milliseconds(10));
            }
        } catch (const std::exception &error) {
            std::cerr << error.what() << std::endl;
            return 1;
        }
        return 0;
    }

    if (argc == 6 && std::string(argv[1]) == "--reader-helper") {
        try {
            StoreReader reader(argv[2]);
            std::ofstream(argv[3]).put('1');
            std::uint64_t last = 0;
            while (!std::filesystem::exists(argv[4])) {
                reader.refresh();
                const auto current = reader.end_lsn();
                if (current < last) {
                    return 3;
                }
                last = current;
                for (const std::uint32_t pgno : {1U, 9U, 17U, 25U}) {
                    if (reader.get(pgno)[0] > 4) {
                        return 4;
                    }
                }
                std::this_thread::sleep_for(std::chrono::milliseconds(2));
            }
            reader.refresh();
            std::ofstream(argv[5]) << last;
        } catch (const std::exception &error) {
            std::cerr << error.what() << std::endl;
            return 5;
        }
        return 0;
    }

    try {
        format_and_codec();
        golden();
        golden_matrix();
        transaction();
        checkpoint_and_recovery();
        identity();
        writer_lock();
        file_lock(argv[0]);
        background_flush();
        store_reader();
        group_commit();
        reader_follow_crc();
        reader_commit_stress();
        reader_process_stress(argv[0]);
        crash_matrix();
        torn_tail_every_offset();
        page_checksum();
        log_and_reader();
    } catch (const std::exception &error) {
        std::cout << "FAIL 未捕获异常: " << error.what() << std::endl;
        return 1;
    }

    if (failures != 0) {
        std::cout << failures << " failed\n";
        return 1;
    }
    std::cout << "all passed\n";
    return 0;
}
