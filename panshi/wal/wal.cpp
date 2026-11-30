// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#include <algorithm>
#include <array>
#include <cstdio>
#include <cstring>
#include <system_error>

#include "panshi/wal/wal.h"

namespace panshi::wal {

    namespace {

        constexpr std::uint32_t CASTAGNOLI_POLY = 0x82F63B78;

        constexpr std::array<std::uint32_t, 256> make_crc32c_table() {
            std::array<std::uint32_t, 256> table{};
            for (std::uint32_t index = 0; index < 256; ++index) {
                std::uint32_t crc = index;
                for (int bit = 0; bit < 8; ++bit) {
                    crc = (crc & 1U) != 0U ? (crc >> 1U) ^ CASTAGNOLI_POLY : crc >> 1U;
                }
                table[index] = crc;
            }
            return table;
        }

        constexpr auto CRC32C_TABLE = make_crc32c_table();

        bool is_lower_hex(char ch) {
            return (ch >= '0' && ch <= '9') || (ch >= 'a' && ch <= 'f');
        }

        std::uint8_t hex_value(char ch) {
            return ch <= '9' ? static_cast<std::uint8_t>(ch - '0') : static_cast<std::uint8_t>(ch - 'a' + 10);
        }

    }  // namespace

    std::uint16_t read_u16(std::span<const std::uint8_t> data, std::size_t offset) {
        return static_cast<std::uint16_t>(data[offset]) | static_cast<std::uint16_t>(data[offset + 1]) << 8U;
    }

    std::uint32_t read_u32(std::span<const std::uint8_t> data, std::size_t offset) {
        return static_cast<std::uint32_t>(data[offset]) | static_cast<std::uint32_t>(data[offset + 1]) << 8U |
               static_cast<std::uint32_t>(data[offset + 2]) << 16U |
               static_cast<std::uint32_t>(data[offset + 3]) << 24U;
    }

    std::uint64_t read_u64(std::span<const std::uint8_t> data, std::size_t offset) {
        std::uint64_t value = 0;
        for (std::size_t index = 0; index < 8; ++index) {
            value |= static_cast<std::uint64_t>(data[offset + index]) << (index * 8U);
        }
        return value;
    }

    void write_u16(std::span<std::uint8_t> data, std::size_t offset, std::uint16_t value) {
        data[offset]     = static_cast<std::uint8_t>(value & 0xFFU);
        data[offset + 1] = static_cast<std::uint8_t>(value >> 8U & 0xFFU);
    }

    void write_u32(std::span<std::uint8_t> data, std::size_t offset, std::uint32_t value) {
        for (std::size_t index = 0; index < 4; ++index) {
            data[offset + index] = static_cast<std::uint8_t>(value >> (index * 8U) & 0xFFU);
        }
    }

    void write_u64(std::span<std::uint8_t> data, std::size_t offset, std::uint64_t value) {
        for (std::size_t index = 0; index < 8; ++index) {
            data[offset + index] = static_cast<std::uint8_t>(value >> (index * 8U) & 0xFFU);
        }
    }

    std::uint32_t crc32c(std::span<const std::uint8_t> data, std::uint32_t seed) {
        std::uint32_t crc = seed ^ 0xFFFFFFFFU;
        for (const std::uint8_t byte : data) {
            crc = CRC32C_TABLE[(crc ^ byte) & 0xFFU] ^ (crc >> 8U);
        }
        return crc ^ 0xFFFFFFFFU;
    }

    std::uint64_t align_up(std::uint64_t value, std::uint64_t alignment) {
        return (value + alignment - 1U) / alignment * alignment;
    }

    std::uint64_t segment_of(std::uint64_t lsn, std::uint64_t segment_size) {
        return lsn / segment_size;
    }

    std::uint64_t segment_base(std::uint64_t segno, std::uint64_t segment_size) {
        return segno * segment_size;
    }

    std::string segment_filename(std::uint64_t segno) {
        static constexpr char HEX[] = "0123456789abcdef";
        std::string           name(16, '0');
        for (std::size_t index = 0; index < 16; ++index) {
            name[15 - index] = HEX[segno >> (index * 4U) & 0xFU];
        }
        name += ".wal";
        return name;
    }

    std::optional<std::uint64_t> parse_segment_filename(std::string_view name) {
        if (name.size() != 20 || name.substr(16) != ".wal") {
            return std::nullopt;
        }
        std::uint64_t segno = 0;
        for (std::size_t index = 0; index < 16; ++index) {
            if (!is_lower_hex(name[index])) {
                return std::nullopt;
            }
            segno = segno << 4U | hex_value(name[index]);
        }
        return segno;
    }

    std::vector<std::uint64_t> list_segments(const std::filesystem::path &root) {
        std::vector<std::uint64_t> segments;
        std::error_code            error;
        if (!std::filesystem::is_directory(root, error)) {
            return segments;
        }
        for (const auto &entry : std::filesystem::directory_iterator(root, error)) {
            std::error_code type_error;
            if (!entry.is_regular_file(type_error)) {
                continue;
            }
            if (const auto segno = parse_segment_filename(entry.path().filename().string())) {
                segments.push_back(*segno);
            }
        }
        std::sort(segments.begin(), segments.end());
        return segments;
    }

    std::uint64_t record_size(std::uint32_t page_size) {
        return align_up(static_cast<std::uint64_t>(RECORD_HEADER_SIZE) + 8U + page_size);
    }

    std::uint64_t max_record_size(std::uint32_t page_size) {
        return record_size(page_size);
    }

    void validate_page_size(std::uint32_t page_size) {
        if ((page_size & (page_size - 1U)) != 0U || page_size < MIN_PAGE_SIZE || page_size > MAX_PAGE_SIZE) {
            throw WalSizeError("page_size 必须是 512..65536 之间的 2 的幂, 收到 " + std::to_string(page_size));
        }
    }

    void validate_segment_size(std::uint64_t segment_size, std::uint32_t page_size) {
        if ((segment_size & (segment_size - 1U)) != 0U || segment_size < MIN_SEGMENT_SIZE ||
            segment_size > MAX_SEGMENT_SIZE) {
            throw WalSizeError("segment_size 必须是 1048576..1073741824 之间的 2 的幂, 收到 " +
                               std::to_string(segment_size));
        }
        if (segment_size % page_size != 0U) {
            throw WalSizeError("segment_size " + std::to_string(segment_size) + " 不是 page_size " +
                               std::to_string(page_size) + " 的整数倍");
        }
    }

    std::array<std::uint8_t, SEGMENT_HEADER_SIZE> encode_segment_header(const SegmentHeader &header) {
        validate_page_size(header.page_size);
        validate_segment_size(header.segment_size, header.page_size);
        std::array<std::uint8_t, SEGMENT_HEADER_SIZE> buf{};
        write_u32(buf, 0, SEGMENT_MAGIC);
        write_u16(buf, 4, FORMAT_VERSION);
        write_u16(buf, 6, static_cast<std::uint16_t>(SEGMENT_HEADER_SIZE));
        write_u64(buf, 8, header.segno);
        write_u64(buf, 16, header.generation);
        write_u64(buf, 24, header.base_lsn);
        write_u32(buf, 32, static_cast<std::uint32_t>(header.segment_size));
        write_u32(buf, 36, header.page_size);
        std::copy(header.store_id.begin(), header.store_id.end(), buf.begin() + 40);
        write_u32(buf, 56, crc32c(std::span<const std::uint8_t>(buf).first(56)));
        return buf;
    }

    SegmentHeader decode_segment_header(std::span<const std::uint8_t> data) {
        if (data.size() < SEGMENT_HEADER_SIZE) {
            throw WalFormatError("段头长度不足: " + std::to_string(data.size()));
        }
        const std::uint32_t magic       = read_u32(data, 0);
        const std::uint16_t version     = read_u16(data, 4);
        const std::uint16_t header_size = read_u16(data, 6);
        SegmentHeader       header;
        header.segno        = read_u64(data, 8);
        header.generation   = read_u64(data, 16);
        header.base_lsn     = read_u64(data, 24);
        header.segment_size = read_u32(data, 32);
        header.page_size    = read_u32(data, 36);
        if (magic != SEGMENT_MAGIC) {
            throw WalFormatError("段头 magic 不符: 0x" + std::to_string(magic));
        }
        if (version != FORMAT_VERSION) {
            throw WalFormatError("段格式版本不支持: " + std::to_string(version));
        }
        if (header_size != SEGMENT_HEADER_SIZE) {
            throw WalFormatError("段头长度字段不符: " + std::to_string(header_size));
        }
        if (header.base_lsn != segment_base(header.segno, header.segment_size)) {
            throw WalFormatError("段头 base_lsn " + std::to_string(header.base_lsn) + " 与段号 " +
                                 std::to_string(header.segno) + " / 段长 " + std::to_string(header.segment_size) +
                                 " 不符");
        }
        if (read_u32(data, 56) != crc32c(data.first(56))) {
            throw WalFormatError("段头 CRC 不符");
        }
        validate_page_size(header.page_size);
        validate_segment_size(header.segment_size, header.page_size);
        std::copy(data.begin() + 40, data.begin() + 56, header.store_id.begin());
        return header;
    }

    std::vector<std::uint8_t> encode_record(std::uint8_t                  kind,
                                            std::uint64_t                 prev_lsn,
                                            std::uint64_t                 batch_start_lsn,
                                            std::span<const std::uint8_t> payload) {
        const auto                total = static_cast<std::uint32_t>(RECORD_HEADER_SIZE + payload.size());
        std::vector<std::uint8_t> buf(align_up(total), 0);
        write_u32(buf, 0, total);
        write_u64(buf, 8, prev_lsn);
        write_u64(buf, 16, batch_start_lsn);
        buf[24] = kind;
        write_u32(buf, 28, static_cast<std::uint32_t>(payload.size()));
        std::copy(payload.begin(), payload.end(), buf.begin() + RECORD_HEADER_SIZE);
        write_u32(buf, 4, crc32c(std::span<const std::uint8_t>(buf).first(total)));
        return buf;
    }

    DecodedRecord decode_record(std::span<const std::uint8_t> data) {
        if (data.size() < RECORD_HEADER_SIZE) {
            throw WalFormatError("记录头长度不足: " + std::to_string(data.size()));
        }
        DecodedRecord record;
        record.header.total_len       = read_u32(data, 0);
        record.header.crc             = read_u32(data, 4);
        record.header.prev_lsn        = read_u64(data, 8);
        record.header.batch_start_lsn = read_u64(data, 16);
        record.header.kind            = data[24];
        record.header.payload_len     = read_u32(data, 28);
        if (record.header.total_len < RECORD_HEADER_SIZE || record.header.total_len > data.size()) {
            throw WalFormatError("记录长度越界: total_len=" + std::to_string(record.header.total_len) + ", 可用 " +
                                 std::to_string(data.size()));
        }
        if (record.header.payload_len != record.header.total_len - RECORD_HEADER_SIZE) {
            throw WalFormatError("载荷长度不符: payload_len=" + std::to_string(record.header.payload_len) +
                                 ", total_len=" + std::to_string(record.header.total_len));
        }
        std::vector<std::uint8_t> body(data.begin(), data.begin() + record.header.total_len);
        write_u32(body, 4, 0);
        if (record.header.crc != crc32c(body)) {
            throw WalFormatError("记录 CRC 不符");
        }
        record.payload.assign(data.begin() + RECORD_HEADER_SIZE, data.begin() + record.header.total_len);
        return record;
    }

    std::vector<std::uint8_t>
    encode_delta_payload(std::uint32_t pgno, std::uint32_t offset, std::span<const std::uint8_t> chunk) {
        if (chunk.empty() || static_cast<std::uint64_t>(offset) + chunk.size() > MAX_PAGE_SIZE) {
            throw WalSizeError("增量区间非法: offset=" + std::to_string(offset) +
                               ", len=" + std::to_string(chunk.size()));
        }
        std::vector<std::uint8_t> payload(12 + chunk.size(), 0);
        write_u32(payload, 0, pgno);
        write_u32(payload, 4, offset);
        write_u32(payload, 8, static_cast<std::uint32_t>(chunk.size()));
        std::copy(chunk.begin(), chunk.end(), payload.begin() + 12);
        return payload;
    }

    DecodedDelta decode_delta(std::span<const std::uint8_t> payload, std::uint32_t page_size) {
        if (payload.size() < 12) {
            throw WalFormatError("增量载荷长度不足: " + std::to_string(payload.size()));
        }
        DecodedDelta delta;
        delta.pgno                 = read_u32(payload, 0);
        delta.offset               = read_u32(payload, 4);
        const std::uint32_t length = read_u32(payload, 8);
        if (length == 0 || payload.size() != 12 + length) {
            throw WalFormatError("增量长度不符: length=" + std::to_string(length) +
                                 ", payload=" + std::to_string(payload.size()));
        }
        if (static_cast<std::uint64_t>(delta.offset) + length > page_size) {
            throw WalFormatError("增量区间越界: offset=" + std::to_string(delta.offset) +
                                 ", length=" + std::to_string(length));
        }
        if (12 + length >= 8 + page_size) {
            throw WalFormatError("增量载荷不小于整页载荷");
        }
        delta.chunk = payload.subspan(12);
        return delta;
    }

    std::array<std::uint8_t, CHECKPOINT_PAYLOAD_SIZE> encode_checkpoint_payload(std::uint64_t redo_lsn,
                                                                                std::uint32_t page_count) {
        std::array<std::uint8_t, CHECKPOINT_PAYLOAD_SIZE> buf{};
        write_u64(buf, 0, redo_lsn);
        write_u32(buf, 8, page_count);
        return buf;
    }

    DecodedCheckpoint decode_checkpoint_payload(std::span<const std::uint8_t> payload) {
        if (payload.size() != CHECKPOINT_PAYLOAD_SIZE) {
            throw WalFormatError("checkpoint 载荷长度 " + std::to_string(payload.size()) + " 不等于 " +
                                 std::to_string(CHECKPOINT_PAYLOAD_SIZE));
        }
        DecodedCheckpoint decoded;
        decoded.redo_lsn   = read_u64(payload, 0);
        decoded.page_count = read_u32(payload, 8);
        return decoded;
    }

    std::array<std::uint8_t, PAGE0_HEADER_SIZE> encode_page0(const Page0Header &header) {
        validate_page_size(header.page_size);
        validate_segment_size(header.segment_size, header.page_size);
        std::array<std::uint8_t, PAGE0_HEADER_SIZE> buf{};
        write_u32(buf, 0, PAGE0_MAGIC);
        write_u16(buf, 4, FORMAT_VERSION);
        write_u32(buf, 8, header.page_size);
        write_u32(buf, 12, header.page_count);
        write_u32(buf, 16, header.free_head);
        write_u32(buf, 20, header.free_pages);
        write_u64(buf, 24, header.generation);
        write_u64(buf, 32, header.segment_size);
        std::copy(header.store_id.begin(), header.store_id.end(), buf.begin() + 40);
        write_u32(buf, 56, crc32c(std::span<const std::uint8_t>(buf).first(56)));
        return buf;
    }

    Page0Header decode_page0(std::span<const std::uint8_t> page) {
        if (page.size() < PAGE0_HEADER_SIZE) {
            throw WalFormatError("页 0 长度不足: " + std::to_string(page.size()));
        }
        const std::uint32_t magic   = read_u32(page, 0);
        const std::uint16_t version = read_u16(page, 4);
        if (magic != PAGE0_MAGIC) {
            throw WalFormatError("页 0 magic 不符: 0x" + std::to_string(magic));
        }
        if (version != FORMAT_VERSION) {
            throw WalFormatError("库格式版本不支持: " + std::to_string(version));
        }
        if (read_u32(page, 56) != crc32c(page.first(56))) {
            throw WalFormatError("页 0 CRC 不符");
        }
        Page0Header header;
        header.page_size    = read_u32(page, 8);
        header.page_count   = read_u32(page, 12);
        header.free_head    = read_u32(page, 16);
        header.free_pages   = read_u32(page, 20);
        header.generation   = read_u64(page, 24);
        header.segment_size = read_u64(page, 32);
        std::copy(page.begin() + 40, page.begin() + 56, header.store_id.begin());
        validate_page_size(header.page_size);
        validate_segment_size(header.segment_size, header.page_size);
        return header;
    }

}  // namespace panshi::wal
