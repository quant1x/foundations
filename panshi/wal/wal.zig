// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! WAL 段与页存储的磁盘格式: 字段布局、编解码、校验和与尺寸校验。
//!
//! 语义以 `panshi/wal/format.py` 为准。所有整数小端、所有记录按 8 字节对齐,
//! 与主机字节序、指针宽度、OS 页大小都无关 —— 同一份参数下, 任一受支持主机产出的
//! 字节流必须逐字节相同。
//!
//! 段头 64 字节: magic / version / header_size / segno / generation / base_lsn /
//! segment_size / page_size / store_id[16] / crc32c / reserved。
//! 记录头 32 字节: total_len / crc32c / prev_lsn / batch_start_lsn / kind / flags /
//! reserved / payload_len。页 0 头 64 字节: magic / version / page_size / page_count /
//! free_head / free_pages / generation / segment_size / store_id[16] / crc32c。
//!
//! CRC 一律是 CRC-32C(Castagnoli): 初值 `0xFFFFFFFF`、反射、末尾异或 `0xFFFFFFFF`,
//! 标准校验值 `crc32c("123456789") == 0xE3069283`。

const std = @import("std");
const builtin = @import("builtin");

pub const FORMAT_VERSION: u16 = 3;
pub const SEGMENT_MAGIC: u32 = 0x57414C31; // "WAL1"
pub const PAGE0_MAGIC: u32 = 0x50534731; // "PSG1"

pub const SEGMENT_HEADER_SIZE: usize = 64;
pub const RECORD_HEADER_SIZE: usize = 32;
pub const PAGE0_HEADER_SIZE: usize = 64;
pub const CHECKPOINT_PAYLOAD_SIZE: usize = 12;
pub const ALIGNMENT: usize = 8;
pub const STORE_ID_SIZE: usize = 16;

pub const KIND_COMMIT: u8 = 1;
pub const KIND_PAGE: u8 = 2;
pub const KIND_CHECKPOINT: u8 = 3;
pub const KIND_PAGE_DELTA: u8 = 4;

pub const DEFAULT_PAGE_SIZE: u32 = 4096;
pub const MIN_PAGE_SIZE: u32 = 512;
pub const MAX_PAGE_SIZE: u32 = 65536;
pub const DEFAULT_SEGMENT_SIZE: u64 = 16 * 1024 * 1024;
pub const MIN_SEGMENT_SIZE: u64 = 1024 * 1024;
pub const MAX_SEGMENT_SIZE: u64 = 1024 * 1024 * 1024;
pub const DEFAULT_POOL_BYTES: i64 = 64 * 1024 * 1024;
pub const DEFAULT_AUTO_CHECKPOINT_BYTES: u64 = 64 * 1024 * 1024;
/// 刷盘时单次写调用的上限: 连续脏页合并成一段, 超过就拆开。
pub const IO_BATCH_BYTES: usize = 1024 * 1024;

/// 语义失败的分类, 与 Python 的异常类一一对应。
pub const Error = error{
    /// 磁盘格式不兼容: magic、版本、页大小、段大小或库标识与当前配置不一致。
    Format,
    /// 数据损坏: CRC 不符、长度越界、批链断裂、页号越界或数据文件缺页。
    Corrupt,
    /// 请求的 LSN 早于最旧的 WAL 段。
    Purged,
    /// 尺寸参数非法或单条记录放不进一个段。
    Size,
    /// 调用顺序错误: 事务已结束、已有未结束事务、checkpoint 与写事务并发。
    State,
    /// 测试注入的崩溃点被触发。
    Injected,
};

/// 库标识: 建库时确定, 随数据文件与段文件复制。
pub const StoreId = [STORE_ID_SIZE]u8;

/// WAL 段头的解码结果。
pub const SegmentHeader = struct {
    segno: u64,
    generation: u64,
    base_lsn: u64,
    segment_size: u64,
    page_size: u32,
    store_id: StoreId,
};

/// 一条 WAL 记录头的解码结果。
pub const RecordHeader = struct {
    total_len: u32,
    crc: u32,
    prev_lsn: u64,
    batch_start_lsn: u64,
    kind: u8,
    payload_len: u32,
};

/// 一条记录的解码结果: 头与载荷(借用调用方的缓冲区)。
pub const DecodedRecord = struct {
    header: RecordHeader,
    payload: []const u8,
};

/// 数据文件第 0 页(元数据页)的解码结果。
pub const Page0Header = struct {
    page_size: u32,
    page_count: u32,
    free_head: u32,
    free_pages: u32,
    generation: u64,
    segment_size: u64,
    store_id: StoreId,
};

// ---- 字节读写: 全部小端, 与主机字节序无关 --------------------------------

pub fn readU16(data: []const u8, offset: usize) u16 {
    return std.mem.readInt(u16, data[offset..][0..2], .little);
}

pub fn readU32(data: []const u8, offset: usize) u32 {
    return std.mem.readInt(u32, data[offset..][0..4], .little);
}

pub fn readU64(data: []const u8, offset: usize) u64 {
    return std.mem.readInt(u64, data[offset..][0..8], .little);
}

pub fn writeU16(data: []u8, offset: usize, value: u16) void {
    std.mem.writeInt(u16, data[offset..][0..2], value, .little);
}

pub fn writeU32(data: []u8, offset: usize, value: u32) void {
    std.mem.writeInt(u32, data[offset..][0..4], value, .little);
}

pub fn writeU64(data: []u8, offset: usize, value: u64) void {
    std.mem.writeInt(u64, data[offset..][0..8], value, .little);
}

// ---- 格式与换算 ----------------------------------------------------------

const crc32c_table = blk: {
    @setEvalBranchQuota(20000);
    var table: [256]u32 = undefined;
    for (0..256) |index| {
        var crc: u32 = @intCast(index);
        for (0..8) |_| {
            crc = if ((crc & 1) != 0) (crc >> 1) ^ 0x82F63B78 else crc >> 1;
        }
        table[index] = crc;
    }
    break :blk table;
};

/// CRC-32C(Castagnoli), 支持分段累加: 首段 `seed` 传 0。
pub fn crc32c(data: []const u8, seed: u32) u32 {
    var crc: u32 = seed ^ 0xFFFFFFFF;
    for (data) |byte| {
        crc = crc32c_table[(crc ^ byte) & 0xFF] ^ (crc >> 8);
    }
    return crc ^ 0xFFFFFFFF;
}

/// 把长度向上对齐到 `alignment` 的整数倍。
pub fn alignUp(value: u64, alignment: u64) u64 {
    return (value + alignment - 1) / alignment * alignment;
}

/// LSN 落在哪个段。
pub fn segmentOf(lsn: u64, segment_size: u64) u64 {
    return lsn / segment_size;
}

/// 段的起始 LSN。
pub fn segmentBase(segno: u64, segment_size: u64) u64 {
    return segno * segment_size;
}

/// 段文件名: 16 位小写十六进制段号加 `.wal`。
pub fn segmentFilename(segno: u64) [20]u8 {
    const digits = "0123456789abcdef";
    var name: [20]u8 = undefined;
    var value = segno;
    var index: usize = 16;
    while (index > 0) {
        index -= 1;
        name[index] = digits[@intCast(value & 0xF)];
        value >>= 4;
    }
    @memcpy(name[16..20], ".wal");
    return name;
}

/// 解析段文件名, 不是段文件就返回 `null`。
pub fn parseSegmentFilename(name: []const u8) ?u64 {
    if (name.len != 20 or !std.mem.eql(u8, name[16..20], ".wal")) {
        return null;
    }
    var value: u64 = 0;
    for (name[0..16]) |ch| {
        const digit: u64 = switch (ch) {
            '0'...'9' => ch - '0',
            'a'...'f' => ch - 'a' + 10,
            else => return null,
        };
        value = value << 4 | digit;
    }
    return value;
}

/// 目录下的段号, 升序; 目录不存在时为空。
pub fn listSegments(io: std.Io, allocator: std.mem.Allocator, dir: std.Io.Dir) ![]u64 {
    var segments: std.ArrayList(u64) = .empty;
    errdefer segments.deinit(allocator);
    var iterator = dir.iterate();
    while (try iterator.next(io)) |entry| {
        if (entry.kind != .file) {
            continue;
        }
        if (parseSegmentFilename(entry.name)) |segno| {
            try segments.append(allocator, segno);
        }
    }
    const slice = try segments.toOwnedSlice(allocator);
    std.mem.sort(u64, slice, {}, std.sort.asc(u64));
    return slice;
}

/// 一条整页记录对齐后的字节数。
pub fn recordSize(page_size: u32) u64 {
    return alignUp(@as(u64, RECORD_HEADER_SIZE) + 8 + page_size, @as(u64, ALIGNMENT));
}

/// 单条记录允许的最大字节数。
pub fn maxRecordSize(page_size: u32) u64 {
    return recordSize(page_size);
}

/// 校验页大小: 512..65536 之间的 2 的幂。
pub fn validatePageSize(page_size: u32) !void {
    if (page_size == 0 or (page_size & (page_size - 1)) != 0 or
        page_size < MIN_PAGE_SIZE or page_size > MAX_PAGE_SIZE)
    {
        return error.Size;
    }
}

/// 校验段大小: 2 的幂、1 MiB..1 GiB、且是页大小的整数倍。
pub fn validateSegmentSize(segment_size: u64, page_size: u32) !void {
    if (segment_size == 0 or (segment_size & (segment_size - 1)) != 0 or
        segment_size < MIN_SEGMENT_SIZE or segment_size > MAX_SEGMENT_SIZE)
    {
        return error.Size;
    }
    if (segment_size % page_size != 0) {
        return error.Size;
    }
}

// ---- 编解码 --------------------------------------------------------------

pub fn encodeSegmentHeader(header: SegmentHeader) ![SEGMENT_HEADER_SIZE]u8 {
    try validatePageSize(header.page_size);
    try validateSegmentSize(header.segment_size, header.page_size);
    var buf = std.mem.zeroes([SEGMENT_HEADER_SIZE]u8);
    writeU32(&buf, 0, SEGMENT_MAGIC);
    writeU16(&buf, 4, FORMAT_VERSION);
    writeU16(&buf, 6, @intCast(SEGMENT_HEADER_SIZE));
    writeU64(&buf, 8, header.segno);
    writeU64(&buf, 16, header.generation);
    writeU64(&buf, 24, header.base_lsn);
    writeU32(&buf, 32, @intCast(header.segment_size));
    writeU32(&buf, 36, header.page_size);
    @memcpy(buf[40..56], &header.store_id);
    writeU32(&buf, 56, crc32c(buf[0..56], 0));
    return buf;
}

pub fn decodeSegmentHeader(data: []const u8) !SegmentHeader {
    if (data.len < SEGMENT_HEADER_SIZE) {
        return error.Format;
    }
    const magic = readU32(data, 0);
    const version = readU16(data, 4);
    const header_size = readU16(data, 6);
    var header = SegmentHeader{
        .segno = readU64(data, 8),
        .generation = readU64(data, 16),
        .base_lsn = readU64(data, 24),
        .segment_size = readU32(data, 32),
        .page_size = readU32(data, 36),
        .store_id = undefined,
    };
    if (magic != SEGMENT_MAGIC) {
        return error.Format;
    }
    if (version != FORMAT_VERSION) {
        return error.Format;
    }
    if (header_size != @as(u16, SEGMENT_HEADER_SIZE)) {
        return error.Format;
    }
    if (header.base_lsn != segmentBase(header.segno, header.segment_size)) {
        return error.Format;
    }
    if (readU32(data, 56) != crc32c(data[0..56], 0)) {
        return error.Format;
    }
    try validatePageSize(header.page_size);
    try validateSegmentSize(header.segment_size, header.page_size);
    @memcpy(&header.store_id, data[40..56]);
    return header;
}

pub fn encodeRecord(
    allocator: std.mem.Allocator,
    kind: u8,
    prev_lsn: u64,
    batch_start_lsn: u64,
    payload: []const u8,
) ![]u8 {
    const total_len: u32 = @intCast(RECORD_HEADER_SIZE + payload.len);
    const size = alignUp(total_len, @as(u64, ALIGNMENT));
    const buf = try allocator.alloc(u8, @intCast(size));
    errdefer allocator.free(buf);
    @memset(buf, 0);
    writeU32(buf, 0, total_len);
    writeU64(buf, 8, prev_lsn);
    writeU64(buf, 16, batch_start_lsn);
    buf[24] = kind;
    writeU32(buf, 28, @intCast(payload.len));
    @memcpy(buf[RECORD_HEADER_SIZE..][0..payload.len], payload);
    writeU32(buf, 4, crc32c(buf[0..total_len], 0));
    return buf;
}

pub fn decodeRecord(data: []const u8) !DecodedRecord {
    if (data.len < RECORD_HEADER_SIZE) {
        return error.Format;
    }
    const header = RecordHeader{
        .total_len = readU32(data, 0),
        .crc = readU32(data, 4),
        .prev_lsn = readU64(data, 8),
        .batch_start_lsn = readU64(data, 16),
        .kind = data[24],
        .payload_len = readU32(data, 28),
    };
    if (header.total_len < RECORD_HEADER_SIZE or header.total_len > data.len) {
        return error.Format;
    }
    if (header.payload_len != header.total_len - RECORD_HEADER_SIZE) {
        return error.Format;
    }
    var crc: u32 = 0xFFFFFFFF;
    var index: usize = 0;
    while (index < header.total_len) : (index += 1) {
        const byte: u32 = if (index >= 4 and index < 8) 0 else data[index];
        crc = crc32c_table[(crc ^ byte) & 0xFF] ^ (crc >> 8);
    }
    crc ^= 0xFFFFFFFF;
    if (header.crc != crc) {
        return error.Format;
    }
    return .{ .header = header, .payload = data[RECORD_HEADER_SIZE..header.total_len] };
}

/// 编码增量页载荷: 页号 + 起始偏移 + 长度 + 字节区间。
pub fn encodeDeltaPayload(allocator: std.mem.Allocator, pgno: u32, offset: u32, chunk: []const u8) ![]u8 {
    if (chunk.len == 0 or @as(u64, offset) + chunk.len > MAX_PAGE_SIZE) {
        return error.Size;
    }
    const payload = try allocator.alloc(u8, 12 + chunk.len);
    errdefer allocator.free(payload);
    writeU32(payload, 0, pgno);
    writeU32(payload, 4, offset);
    writeU32(payload, 8, @intCast(chunk.len));
    @memcpy(payload[12..], chunk);
    return payload;
}

/// 增量页载荷的解码结果; `chunk` 借用调用方的缓冲区。
pub const DecodedDelta = struct {
    pgno: u32,
    offset: u32,
    chunk: []const u8,
};

/// 解码并校验增量页载荷。
pub fn decodeDelta(payload: []const u8, page_size: u32) !DecodedDelta {
    if (payload.len < 12) {
        return error.Format;
    }
    const pgno = readU32(payload, 0);
    const offset = readU32(payload, 4);
    const length = readU32(payload, 8);
    if (length == 0 or payload.len != 12 + length) {
        return error.Format;
    }
    if (@as(u64, offset) + length > page_size) {
        return error.Format;
    }
    if (12 + @as(usize, length) >= 8 + @as(usize, page_size)) {
        return error.Format;
    }
    return .{ .pgno = pgno, .offset = offset, .chunk = payload[12..] };
}

pub const CheckpointPayload = struct { redo_lsn: u64, page_count: u32 };

/// 编码 checkpoint 载荷: `redo_lsn` 后跟页数。
pub fn encodeCheckpointPayload(redo_lsn: u64, page_count: u32) [CHECKPOINT_PAYLOAD_SIZE]u8 {
    var buf: [CHECKPOINT_PAYLOAD_SIZE]u8 = undefined;
    writeU64(&buf, 0, redo_lsn);
    writeU32(&buf, 8, page_count);
    return buf;
}

/// 解码 checkpoint 载荷。
pub fn decodeCheckpointPayload(payload: []const u8) !CheckpointPayload {
    if (payload.len != CHECKPOINT_PAYLOAD_SIZE) {
        return error.Format;
    }
    return .{ .redo_lsn = readU64(payload, 0), .page_count = readU32(payload, 8) };
}

pub fn encodePage0(header: Page0Header) ![PAGE0_HEADER_SIZE]u8 {
    try validatePageSize(header.page_size);
    try validateSegmentSize(header.segment_size, header.page_size);
    var buf = std.mem.zeroes([PAGE0_HEADER_SIZE]u8);
    writeU32(&buf, 0, PAGE0_MAGIC);
    writeU16(&buf, 4, FORMAT_VERSION);
    writeU32(&buf, 8, header.page_size);
    writeU32(&buf, 12, header.page_count);
    writeU32(&buf, 16, header.free_head);
    writeU32(&buf, 20, header.free_pages);
    writeU64(&buf, 24, header.generation);
    writeU64(&buf, 32, header.segment_size);
    @memcpy(buf[40..56], &header.store_id);
    writeU32(&buf, 56, crc32c(buf[0..56], 0));
    return buf;
}

pub fn decodePage0(page: []const u8) !Page0Header {
    if (page.len < PAGE0_HEADER_SIZE) {
        return error.Format;
    }
    const magic = readU32(page, 0);
    const version = readU16(page, 4);
    if (magic != PAGE0_MAGIC) {
        return error.Format;
    }
    if (version != FORMAT_VERSION) {
        return error.Format;
    }
    if (readU32(page, 56) != crc32c(page[0..56], 0)) {
        return error.Format;
    }
    var header = Page0Header{
        .page_size = readU32(page, 8),
        .page_count = readU32(page, 12),
        .free_head = readU32(page, 16),
        .free_pages = readU32(page, 20),
        .generation = readU64(page, 24),
        .segment_size = readU64(page, 32),
        .store_id = undefined,
    };
    @memcpy(&header.store_id, page[40..56]);
    try validatePageSize(header.page_size);
    try validateSegmentSize(header.segment_size, header.page_size);
    return header;
}

// ---- 文件读写 ------------------------------------------------------------

/// 数据文件与段文件的统一读写口: 按偏移读写、截断、`sync`。
///
/// Zig 侧只支持单写者; 所有偏移由调用方保证不越过文件长度(读)或按页对齐(写)。
pub const File = struct {
    io: std.Io,
    handle: ?std.Io.File,

    /// 在目录句柄下打开已有文件做读写。
    pub fn openAt(io: std.Io, dir: std.Io.Dir, name: []const u8) !File {
        return .{
            .io = io,
            .handle = try dir.openFile(io, name, .{ .mode = .read_write }),
        };
    }

    /// 在目录句柄下创建新文件; 已存在即失败。
    pub fn createAt(io: std.Io, dir: std.Io.Dir, name: []const u8) !File {
        return .{
            .io = io,
            .handle = try dir.createFile(io, name, .{ .exclusive = true, .truncate = false }),
        };
    }

    /// 在目录句柄下创建或截断文件; 句柄可读写。
    pub fn createTruncateAt(io: std.Io, dir: std.Io.Dir, name: []const u8) !File {
        return .{
            .io = io,
            .handle = try dir.createFile(io, name, .{ .read = true }),
        };
    }

    /// 按路径打开已有文件做读写。
    pub fn open(io: std.Io, path: []const u8) !File {
        return openAt(io, .cwd(), path);
    }

    /// 按路径创建新文件; 已存在即失败。
    pub fn create(io: std.Io, path: []const u8) !File {
        return createAt(io, .cwd(), path);
    }

    /// 按路径创建或截断文件。
    pub fn createTruncate(io: std.Io, path: []const u8) !File {
        return createTruncateAt(io, .cwd(), path);
    }

    /// 关闭文件; 重复调用无副作用。
    pub fn close(self: *File) void {
        if (self.handle) |*handle| {
            handle.close(self.io);
            self.handle = null;
        }
    }

    pub fn size(self: *const File) !u64 {
        return try self.handle.?.length(self.io);
    }

    /// 从偏移读, 返回实际读到的字节数; 不把短读当错误。
    pub fn readAt(self: *const File, offset: u64, out: []u8) !usize {
        return try self.handle.?.readPositionalAll(self.io, out, offset);
    }

    /// 从偏移读满 `out.len` 字节。
    pub fn readExact(self: *const File, offset: u64, out: []u8) !void {
        const count = try self.readAt(offset, out);
        if (count != out.len) {
            return error.Corrupt;
        }
    }

    pub fn readAll(self: *const File, allocator: std.mem.Allocator) ![]u8 {
        const length = try self.size();
        const data = try allocator.alloc(u8, @intCast(length));
        errdefer allocator.free(data);
        if (data.len > 0) {
            try self.readExact(0, data);
        }
        return data;
    }

    pub fn writeAt(self: *const File, offset: u64, data: []const u8) !void {
        try self.handle.?.writePositionalAll(self.io, data, offset);
    }

    pub fn truncate(self: *const File, length: u64) !void {
        try self.handle.?.setLength(self.io, length);
    }

    pub fn sync(self: *const File) !void {
        try self.handle.?.sync(self.io);
    }
};

/// POSIX 上把目录项刷盘; Windows 没有等价操作, 依赖文件系统元数据日志。
pub fn fsyncDir(io: std.Io, path: []const u8) !void {
    if (builtin.os.tag == .windows or builtin.os.tag == .wasi) {
        return;
    }
    const dir = try std.Io.Dir.cwd().openDir(io, path, .{});
    defer dir.close(io);
    // std.posix.fsync 只在部分平台导出; Darwin 上没有, 直接走 libc。
    if (std.c.fsync(dir.handle) != 0) {
        return error.Unexpected;
    }
}
