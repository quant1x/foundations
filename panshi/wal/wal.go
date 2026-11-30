// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

// Package wal 是以 WAL 为核心的崩溃安全页存储，语义以 Python 侧 `panshi/wal/` 为 spec。
//
// 磁盘格式、提交批次、写前规则、checkpoint 与恢复行为逐项对齐 Python；同一配置与操作
// 序列必须产出同一份 WAL 段与数据文件。
package wal

import (
	"encoding/binary"
	"errors"
	"fmt"
	"hash/crc32"
	"strings"
)

// 格式常量。
const (
	FormatVersion         = 3
	SegmentMagic          = 0x57414C31
	Page0Magic            = 0x50534731
	SegmentHeaderSize     = 64
	RecordHeaderSize      = 32
	Page0HeaderSize       = 64
	CheckpointPayloadSize = 12
	Alignment             = 8
	StoreIDSize           = 16

	KindCommit     = 1
	KindPage       = 2
	KindCheckpoint = 3
	KindPageDelta  = 4

	DefaultPageSize            = 4096
	MinPageSize                = 512
	MaxPageSize                = 65536
	DefaultSegmentSize         = 16 << 20
	MinSegmentSize             = 1 << 20
	MaxSegmentSize             = 1 << 30
	DefaultPoolBytes           = 64 << 20
	DefaultAutoCheckpointBytes = 64 << 20
	ioBatchBytes               = 1 << 20
)

// 失败分类，可用 errors.Is 判断。
var (
	ErrFormat   = errors.New("wal: format")
	ErrCorrupt  = errors.New("wal: corrupt")
	ErrPurged   = errors.New("wal: purged")
	ErrSize     = errors.New("wal: size")
	ErrState    = errors.New("wal: state")
	ErrInjected = errors.New("wal: injected")
)

// Error 带分类的 WAL 错误。
type Error struct {
	Kind error
	Msg  string
}

func (e *Error) Error() string { return e.Kind.Error() + ": " + e.Msg }

// Unwrap 让 errors.Is 能匹配分类。
func (e *Error) Unwrap() error { return e.Kind }

func errf(kind error, format string, args ...any) error {
	return &Error{Kind: kind, Msg: fmt.Sprintf(format, args...)}
}

// encodeDeltaPayload 编码增量页载荷: 页号 + 起始偏移 + 长度 + 字节区间。
func encodeDeltaPayload(pgno, offset uint32, chunk []byte) ([]byte, error) {
	if len(chunk) == 0 || uint64(offset)+uint64(len(chunk)) > MaxPageSize {
		return nil, errf(ErrSize, "增量区间非法: offset=%d, len=%d", offset, len(chunk))
	}
	payload := make([]byte, 12+len(chunk))
	binary.LittleEndian.PutUint32(payload[0:], pgno)
	binary.LittleEndian.PutUint32(payload[4:], offset)
	binary.LittleEndian.PutUint32(payload[8:], uint32(len(chunk)))
	copy(payload[12:], chunk)
	return payload, nil
}

// decodeDelta 解码并校验增量页载荷。
func decodeDelta(payload []byte, pageSize uint32) (uint32, uint32, []byte, error) {
	if len(payload) < 12 {
		return 0, 0, nil, errf(ErrFormat, "增量载荷长度不足: %d", len(payload))
	}
	pgno := binary.LittleEndian.Uint32(payload[0:])
	offset := binary.LittleEndian.Uint32(payload[4:])
	length := binary.LittleEndian.Uint32(payload[8:])
	if length == 0 || len(payload) != 12+int(length) {
		return 0, 0, nil, errf(ErrFormat, "增量长度不符: length=%d, payload=%d", length, len(payload))
	}
	if uint64(offset)+uint64(length) > uint64(pageSize) {
		return 0, 0, nil, errf(ErrFormat, "增量区间越界: offset=%d, length=%d", offset, length)
	}
	if 12+int(length) >= 8+int(pageSize) {
		return 0, 0, nil, errf(ErrFormat, "增量载荷不小于整页载荷")
	}
	return pgno, offset, payload[12:], nil
}

// StoreConfig 是业务侧传入的库配置。
type StoreConfig struct {
	PageSize            uint32
	SegmentSize         uint64
	PoolBytes           int
	AutoCheckpointBytes *uint64
	FlushIntervalMS     int
	Sync                bool
}

// DefaultConfig 返回可移植的默认配置。
func DefaultConfig() StoreConfig {
	auto := uint64(DefaultAutoCheckpointBytes)
	return StoreConfig{
		PageSize:            DefaultPageSize,
		SegmentSize:         DefaultSegmentSize,
		PoolBytes:           DefaultPoolBytes,
		AutoCheckpointBytes: &auto,
		Sync:                true,
	}
}

func (c StoreConfig) validate() error {
	if err := validatePageSize(c.PageSize); err != nil {
		return err
	}
	if err := validateSegmentSize(c.SegmentSize, c.PageSize); err != nil {
		return err
	}
	if c.PoolBytes <= 0 {
		return errf(ErrSize, "pool_bytes 必须为正, 收到 %d", c.PoolBytes)
	}
	if c.AutoCheckpointBytes != nil && *c.AutoCheckpointBytes == 0 {
		return errf(ErrSize, "auto_checkpoint_bytes 必须为正或 nil")
	}
	if c.FlushIntervalMS < 0 {
		return errf(ErrSize, "flush_interval_ms 不能为负")
	}
	return nil
}

func validatePageSize(size uint32) error {
	if size&(size-1) != 0 || size < MinPageSize || size > MaxPageSize {
		return errf(ErrSize, "page_size 必须是 %d..%d 之间的 2 的幂, 收到 %d", MinPageSize, MaxPageSize, size)
	}
	return nil
}

func validateSegmentSize(size uint64, pageSize uint32) error {
	if size&(size-1) != 0 || size < MinSegmentSize || size > MaxSegmentSize {
		return errf(ErrSize, "segment_size 必须是 %d..%d 之间的 2 的幂, 收到 %d", MinSegmentSize, MaxSegmentSize, size)
	}
	if size%uint64(pageSize) != 0 {
		return errf(ErrSize, "segment_size %d 不是 page_size %d 的整数倍", size, pageSize)
	}
	return nil
}

func align(n int) int { return (n + Alignment - 1) / Alignment * Alignment }

func encodeCheckpointPayload(redoLSN uint64, pageCount uint32) []byte {
	buf := make([]byte, CheckpointPayloadSize)
	binary.LittleEndian.PutUint64(buf[0:8], redoLSN)
	binary.LittleEndian.PutUint32(buf[8:12], pageCount)
	return buf
}

func checkpointRedo(payload []byte) uint64 {
	if len(payload) != CheckpointPayloadSize {
		return 0
	}
	return binary.LittleEndian.Uint64(payload[0:8])
}

func segmentOf(lsn, segmentSize uint64) uint64 { return lsn / segmentSize }

func segmentBase(segno, segmentSize uint64) uint64 { return segno * segmentSize }

func segmentName(segno uint64) string { return fmt.Sprintf("%016x.wal", segno) }

func parseSegmentName(name string) (uint64, bool) {
	if len(name) != 20 || !strings.HasSuffix(name, ".wal") {
		return 0, false
	}
	var value uint64
	for index := 0; index < 16; index++ {
		ch := name[index]
		switch {
		case ch >= '0' && ch <= '9':
			value = value<<4 | uint64(ch-'0')
		case ch >= 'a' && ch <= 'f':
			value = value<<4 | uint64(ch-'a'+10)
		default:
			return 0, false
		}
	}
	return value, true
}

var castagnoli = crc32.MakeTable(crc32.Castagnoli)

func crc32c(data []byte) uint32 { return crc32.Checksum(data, castagnoli) }

// SegmentHeader 是 WAL 段头。
type SegmentHeader struct {
	Segno       uint64
	Generation  uint64
	BaseLSN     uint64
	SegmentSize uint64
	PageSize    uint32
	StoreID     [StoreIDSize]byte
}

func encodeSegmentHeader(header SegmentHeader) ([]byte, error) {
	if err := validatePageSize(header.PageSize); err != nil {
		return nil, err
	}
	if err := validateSegmentSize(header.SegmentSize, header.PageSize); err != nil {
		return nil, err
	}
	buf := make([]byte, SegmentHeaderSize)
	binary.LittleEndian.PutUint32(buf[0:], SegmentMagic)
	binary.LittleEndian.PutUint16(buf[4:], FormatVersion)
	binary.LittleEndian.PutUint16(buf[6:], SegmentHeaderSize)
	binary.LittleEndian.PutUint64(buf[8:], header.Segno)
	binary.LittleEndian.PutUint64(buf[16:], header.Generation)
	binary.LittleEndian.PutUint64(buf[24:], header.BaseLSN)
	binary.LittleEndian.PutUint32(buf[32:], uint32(header.SegmentSize))
	binary.LittleEndian.PutUint32(buf[36:], header.PageSize)
	copy(buf[40:56], header.StoreID[:])
	binary.LittleEndian.PutUint32(buf[56:], crc32c(buf[:56]))
	return buf, nil
}

func decodeSegmentHeader(data []byte) (SegmentHeader, error) {
	var header SegmentHeader
	if len(data) < SegmentHeaderSize {
		return header, errf(ErrFormat, "段头长度不足: %d", len(data))
	}
	magic := binary.LittleEndian.Uint32(data[0:])
	version := binary.LittleEndian.Uint16(data[4:])
	headerSize := binary.LittleEndian.Uint16(data[6:])
	header.Segno = binary.LittleEndian.Uint64(data[8:])
	header.Generation = binary.LittleEndian.Uint64(data[16:])
	header.BaseLSN = binary.LittleEndian.Uint64(data[24:])
	header.SegmentSize = uint64(binary.LittleEndian.Uint32(data[32:]))
	header.PageSize = binary.LittleEndian.Uint32(data[36:])
	if magic != SegmentMagic {
		return header, errf(ErrFormat, "段头 magic 不符: 0x%08X", magic)
	}
	if version != FormatVersion {
		return header, errf(ErrFormat, "段格式版本不支持: %d, 当前 %d", version, FormatVersion)
	}
	if int(headerSize) != SegmentHeaderSize {
		return header, errf(ErrFormat, "段头长度字段不符: %d", headerSize)
	}
	if header.BaseLSN != segmentBase(header.Segno, header.SegmentSize) {
		return header, errf(ErrFormat, "段头 base_lsn %d 与段号 %d / 段长 %d 不符", header.BaseLSN, header.Segno, header.SegmentSize)
	}
	if binary.LittleEndian.Uint32(data[56:]) != crc32c(data[:56]) {
		return header, errf(ErrFormat, "段头 CRC 不符")
	}
	if err := validatePageSize(header.PageSize); err != nil {
		return header, err
	}
	if err := validateSegmentSize(header.SegmentSize, header.PageSize); err != nil {
		return header, err
	}
	copy(header.StoreID[:], data[40:56])
	return header, nil
}

// RecordHeader 是一条记录的头部。
type RecordHeader struct {
	TotalLen      uint32
	CRC           uint32
	PrevLSN       uint64
	BatchStartLSN uint64
	Kind          uint8
	PayloadLen    uint32
}

func encodeRecord(kind uint8, prevLSN, batchStartLSN uint64, payload []byte) []byte {
	total := RecordHeaderSize + len(payload)
	buf := make([]byte, align(total))
	binary.LittleEndian.PutUint32(buf[0:], uint32(total))
	binary.LittleEndian.PutUint64(buf[8:], prevLSN)
	binary.LittleEndian.PutUint64(buf[16:], batchStartLSN)
	buf[24] = kind
	binary.LittleEndian.PutUint32(buf[28:], uint32(len(payload)))
	copy(buf[RecordHeaderSize:total], payload)
	binary.LittleEndian.PutUint32(buf[4:], crc32c(buf[:total]))
	return buf
}

func decodeRecord(data []byte) (RecordHeader, []byte, error) {
	var header RecordHeader
	if len(data) < RecordHeaderSize {
		return header, nil, errf(ErrFormat, "记录头长度不足: %d", len(data))
	}
	header.TotalLen = binary.LittleEndian.Uint32(data[0:])
	header.CRC = binary.LittleEndian.Uint32(data[4:])
	header.PrevLSN = binary.LittleEndian.Uint64(data[8:])
	header.BatchStartLSN = binary.LittleEndian.Uint64(data[16:])
	header.Kind = data[24]
	header.PayloadLen = binary.LittleEndian.Uint32(data[28:])
	if header.TotalLen < RecordHeaderSize || int(header.TotalLen) > len(data) {
		return header, nil, errf(ErrFormat, "记录长度越界: total_len=%d, 可用 %d", header.TotalLen, len(data))
	}
	if header.PayloadLen != header.TotalLen-RecordHeaderSize {
		return header, nil, errf(ErrFormat, "载荷长度不符: payload_len=%d, total_len=%d", header.PayloadLen, header.TotalLen)
	}
	body := append([]byte(nil), data[:header.TotalLen]...)
	binary.LittleEndian.PutUint32(body[4:], 0)
	if header.CRC != crc32c(body) {
		return header, nil, errf(ErrFormat, "记录 CRC 不符")
	}
	return header, data[RecordHeaderSize:header.TotalLen], nil
}

// Page0Header 是数据文件第 0 页的元数据。
type Page0Header struct {
	PageSize    uint32
	PageCount   uint32
	FreeHead    uint32
	FreePages   uint32
	Generation  uint64
	SegmentSize uint64
	StoreID     [StoreIDSize]byte
}

func encodePage0(header Page0Header) ([]byte, error) {
	if err := validatePageSize(header.PageSize); err != nil {
		return nil, err
	}
	if err := validateSegmentSize(header.SegmentSize, header.PageSize); err != nil {
		return nil, err
	}
	buf := make([]byte, Page0HeaderSize)
	binary.LittleEndian.PutUint32(buf[0:], Page0Magic)
	binary.LittleEndian.PutUint16(buf[4:], FormatVersion)
	binary.LittleEndian.PutUint32(buf[8:], header.PageSize)
	binary.LittleEndian.PutUint32(buf[12:], header.PageCount)
	binary.LittleEndian.PutUint32(buf[16:], header.FreeHead)
	binary.LittleEndian.PutUint32(buf[20:], header.FreePages)
	binary.LittleEndian.PutUint64(buf[24:], header.Generation)
	binary.LittleEndian.PutUint64(buf[32:], header.SegmentSize)
	copy(buf[40:56], header.StoreID[:])
	binary.LittleEndian.PutUint32(buf[56:], crc32c(buf[:56]))
	return buf, nil
}

func decodePage0(page []byte) (Page0Header, error) {
	var header Page0Header
	if len(page) < Page0HeaderSize {
		return header, errf(ErrFormat, "页 0 长度不足: %d", len(page))
	}
	magic := binary.LittleEndian.Uint32(page[0:])
	version := binary.LittleEndian.Uint16(page[4:])
	if magic != Page0Magic {
		return header, errf(ErrFormat, "页 0 magic 不符: 0x%08X", magic)
	}
	if version != FormatVersion {
		return header, errf(ErrFormat, "库格式版本不支持: %d, 当前 %d", version, FormatVersion)
	}
	if binary.LittleEndian.Uint32(page[56:]) != crc32c(page[:56]) {
		return header, errf(ErrFormat, "页 0 CRC 不符")
	}
	header.PageSize = binary.LittleEndian.Uint32(page[8:])
	header.PageCount = binary.LittleEndian.Uint32(page[12:])
	header.FreeHead = binary.LittleEndian.Uint32(page[16:])
	header.FreePages = binary.LittleEndian.Uint32(page[20:])
	header.Generation = binary.LittleEndian.Uint64(page[24:])
	header.SegmentSize = binary.LittleEndian.Uint64(page[32:])
	copy(header.StoreID[:], page[40:56])
	if err := validatePageSize(header.PageSize); err != nil {
		return header, err
	}
	if err := validateSegmentSize(header.SegmentSize, header.PageSize); err != nil {
		return header, err
	}
	return header, nil
}
