// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <optional>
#include <span>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

namespace panshi::wal {

    /// 磁盘格式版本: 段头与页 0 各存一份, 不匹配即拒绝打开。
    inline constexpr std::uint32_t FORMAT_VERSION          = 3;
    inline constexpr std::uint32_t SEGMENT_MAGIC           = 0x57414C31;  // "WAL1"
    inline constexpr std::uint32_t PAGE0_MAGIC             = 0x50534731;  // "PSG1"
    inline constexpr std::size_t   SEGMENT_HEADER_SIZE     = 64;
    inline constexpr std::size_t   RECORD_HEADER_SIZE      = 32;
    inline constexpr std::size_t   PAGE0_HEADER_SIZE       = 64;
    inline constexpr std::size_t   CHECKPOINT_PAYLOAD_SIZE = 12;
    inline constexpr std::size_t   ALIGNMENT               = 8;
    inline constexpr std::size_t   STORE_ID_SIZE           = 16;

    /// 记录类型: 提交、整页镜像、checkpoint。
    inline constexpr std::uint8_t KIND_COMMIT     = 1;
    inline constexpr std::uint8_t KIND_PAGE       = 2;
    inline constexpr std::uint8_t KIND_CHECKPOINT = 3;
    inline constexpr std::uint8_t KIND_PAGE_DELTA = 4;

    inline constexpr std::uint32_t DEFAULT_PAGE_SIZE             = 4096;
    inline constexpr std::uint32_t MIN_PAGE_SIZE                 = 512;
    inline constexpr std::uint32_t MAX_PAGE_SIZE                 = 65536;
    inline constexpr std::uint64_t DEFAULT_SEGMENT_SIZE          = 16ULL * 1024 * 1024;
    inline constexpr std::uint64_t MIN_SEGMENT_SIZE              = 1024ULL * 1024;
    inline constexpr std::uint64_t MAX_SEGMENT_SIZE              = 1024ULL * 1024 * 1024;
    inline constexpr std::int64_t  DEFAULT_POOL_BYTES            = 64LL * 1024 * 1024;
    inline constexpr std::uint64_t DEFAULT_AUTO_CHECKPOINT_BYTES = 64ULL * 1024 * 1024;
    /// 刷盘时单次写调用的上限: 连续脏页合并成一段, 超过就拆开。
    inline constexpr std::size_t IO_BATCH_BYTES = 1024 * 1024;

    /// 库标识: 建库时确定, 随数据文件与段文件复制。
    using StoreId = std::array<std::uint8_t, STORE_ID_SIZE>;

    /// WAL/页存储的基类异常, 对应 Python 的 `WalError`。
    class WalError : public std::runtime_error {
    public:
        using std::runtime_error::runtime_error;
    };

    /// 磁盘格式不兼容: magic、版本、页大小、段大小或库标识与当前配置不一致。
    class WalFormatError : public WalError {
    public:
        using WalError::WalError;
    };

    /// 数据损坏: CRC 不符、长度越界、批链断裂、页号越界或数据文件缺页。
    class WalCorruptError : public WalError {
    public:
        using WalError::WalError;
    };

    /// 请求的 LSN 早于最旧的 WAL 段: 对应记录已被 checkpoint 回收。
    class WalPurgedError : public WalError {
    public:
        using WalError::WalError;
    };

    /// 尺寸参数非法或单条记录放不进一个段。
    class WalSizeError : public WalError {
    public:
        using WalError::WalError;
    };

    /// 调用顺序错误: 未开始事务就提交、事务已结束仍使用、checkpoint 与写事务并发。
    class WalStateError : public WalError {
    public:
        using WalError::WalError;
    };

    /// 测试注入的崩溃点被触发。
    class WalCrashInjected : public WalError {
    public:
        using WalError::WalError;
    };

    /// WAL 段头的解码结果。
    struct SegmentHeader {
        std::uint64_t segno        = 0;
        std::uint64_t generation   = 0;
        std::uint64_t base_lsn     = 0;
        std::uint64_t segment_size = 0;
        std::uint32_t page_size    = 0;
        StoreId       store_id{};
    };

    /// 一条 WAL 记录头的解码结果。
    struct RecordHeader {
        std::uint32_t total_len       = 0;
        std::uint32_t crc             = 0;
        std::uint64_t prev_lsn        = 0;
        std::uint64_t batch_start_lsn = 0;
        std::uint8_t  kind            = 0;
        std::uint32_t payload_len     = 0;
    };

    /// 一条记录的解码结果: 头与载荷。
    struct DecodedRecord {
        RecordHeader              header;
        std::vector<std::uint8_t> payload;
    };

    /// 数据文件第 0 页(元数据页)的解码结果。
    struct Page0Header {
        std::uint32_t page_size    = 0;
        std::uint32_t page_count   = 0;
        std::uint32_t free_head    = 0;
        std::uint32_t free_pages   = 0;
        std::uint64_t generation   = 0;
        std::uint64_t segment_size = 0;
        StoreId       store_id{};
    };

    // ---- 字节读写: 全部小端, 与主机字节序无关 -----------------------------

    std::uint16_t read_u16(std::span<const std::uint8_t> data, std::size_t offset);
    std::uint32_t read_u32(std::span<const std::uint8_t> data, std::size_t offset);
    std::uint64_t read_u64(std::span<const std::uint8_t> data, std::size_t offset);
    void          write_u16(std::span<std::uint8_t> data, std::size_t offset, std::uint16_t value);
    void          write_u32(std::span<std::uint8_t> data, std::size_t offset, std::uint32_t value);
    void          write_u64(std::span<std::uint8_t> data, std::size_t offset, std::uint64_t value);

    // ---- 格式与换算 -------------------------------------------------------

    /// CRC-32C(Castagnoli), 支持分段累加: 首段 `seed` 传 0。
    std::uint32_t crc32c(std::span<const std::uint8_t> data, std::uint32_t seed = 0);

    /// 把长度向上对齐到 `alignment` 的整数倍。
    std::uint64_t align_up(std::uint64_t value, std::uint64_t alignment = ALIGNMENT);

    /// LSN 落在哪个段。
    std::uint64_t segment_of(std::uint64_t lsn, std::uint64_t segment_size);

    /// 段的起始 LSN。
    std::uint64_t segment_base(std::uint64_t segno, std::uint64_t segment_size);

    /// 段文件名: 16 位小写十六进制段号加 `.wal`。
    std::string segment_filename(std::uint64_t segno);

    /// 解析段文件名, 不是段文件就返回 `std::nullopt`。
    std::optional<std::uint64_t> parse_segment_filename(std::string_view name);

    /// 目录下的段号, 升序; 目录不存在时为空。
    std::vector<std::uint64_t> list_segments(const std::filesystem::path &root);

    /// 一条整页记录对齐后的字节数。
    std::uint64_t record_size(std::uint32_t page_size);

    /// 单条记录允许的最大字节数。
    std::uint64_t max_record_size(std::uint32_t page_size);

    /// 校验页大小: 512..65536 之间的 2 的幂。
    ///
    /// @throws WalSizeError 不是 2 的幂或越界
    void validate_page_size(std::uint32_t page_size);

    /// 校验段大小: 2 的幂、1 MiB..1 GiB、且是页大小的整数倍。
    ///
    /// @throws WalSizeError 任一条件不满足
    void validate_segment_size(std::uint64_t segment_size, std::uint32_t page_size);

    // ---- 编解码 -----------------------------------------------------------

    std::array<std::uint8_t, SEGMENT_HEADER_SIZE> encode_segment_header(const SegmentHeader &header);

    /// 解码并校验段头。
    ///
    /// @throws WalFormatError 长度不足、magic/版本/段长/页大小/CRC 不符
    SegmentHeader decode_segment_header(std::span<const std::uint8_t> data);

    std::vector<std::uint8_t> encode_record(std::uint8_t                  kind,
                                            std::uint64_t                 prev_lsn,
                                            std::uint64_t                 batch_start_lsn,
                                            std::span<const std::uint8_t> payload);

    /// 解码并校验一条记录(不含对齐填充的部分)。
    ///
    /// @throws WalFormatError 长度越界或 CRC 不符
    DecodedRecord decode_record(std::span<const std::uint8_t> data);

    /// 编码增量页载荷: 页号 + 起始偏移 + 长度 + 字节区间。
    std::vector<std::uint8_t>
    encode_delta_payload(std::uint32_t pgno, std::uint32_t offset, std::span<const std::uint8_t> chunk);

    /// 增量页载荷的解码结果; `chunk` 借用调用方的缓冲区。
    struct DecodedDelta {
        std::uint32_t                 pgno   = 0;
        std::uint32_t                 offset = 0;
        std::span<const std::uint8_t> chunk;
    };

    /// 解码并校验增量页载荷。
    ///
    /// @throws WalFormatError 长度、区间或尺寸不符
    DecodedDelta decode_delta(std::span<const std::uint8_t> payload, std::uint32_t page_size);

    /// 编码 checkpoint 载荷: `redo_lsn` 后跟页数。
    std::array<std::uint8_t, CHECKPOINT_PAYLOAD_SIZE> encode_checkpoint_payload(std::uint64_t redo_lsn,
                                                                                std::uint32_t page_count);

    /// checkpoint 载荷的解码结果。
    struct DecodedCheckpoint {
        std::uint64_t redo_lsn   = 0;
        std::uint32_t page_count = 0;
    };

    /// 解码并校验 checkpoint 载荷。
    ///
    /// @throws WalFormatError 长度不等于 12 字节
    DecodedCheckpoint decode_checkpoint_payload(std::span<const std::uint8_t> payload);

    std::array<std::uint8_t, PAGE0_HEADER_SIZE> encode_page0(const Page0Header &header);

    /// 解码并校验数据文件第 0 页。
    ///
    /// @throws WalFormatError 长度不足、magic/版本/CRC 不符
    Page0Header decode_page0(std::span<const std::uint8_t> page);

}  // namespace panshi::wal
