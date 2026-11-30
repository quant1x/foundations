// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package wal

import (
	"encoding/binary"
	"path/filepath"
)

// WalRecord 是一条通过校验的 WAL 记录。
type WalRecord struct {
	LSN           uint64
	Kind          uint8
	Payload       []byte
	PrevLSN       uint64
	BatchStartLSN uint64
	EndLSN        uint64
}

// TotalLen 返回含填充的记录字节数。
func (r WalRecord) TotalLen() uint64 { return r.EndLSN - r.LSN }

// WalBatch 是一个已提交批次。
type WalBatch struct {
	StartLSN  uint64
	CommitLSN uint64
	PageCount uint32
	Records   []WalRecord
	EndLSN    uint64
}

// WalScan 是一次完整扫描的结果。
type WalScan struct {
	Batches     []WalBatch
	Checkpoints []WalRecord
	Records     []WalRecord
	EndLSN      uint64
	Torn        bool
	TornAt      uint64
	Reason      string
	OldestLSN   uint64
}

// LastCheckpoint 返回最后一条 checkpoint 记录。
func (s WalScan) LastCheckpoint() (WalRecord, bool) {
	if len(s.Checkpoints) == 0 {
		return WalRecord{}, false
	}
	return s.Checkpoints[len(s.Checkpoints)-1], true
}

// LastRecordLSN 返回最后一条有效记录的起始 LSN。
func (s WalScan) LastRecordLSN() uint64 {
	if len(s.Records) == 0 {
		return 0
	}
	return s.Records[len(s.Records)-1].LSN
}

// WalReader 扫描一个 WAL 目录下的所有段。
type WalReader struct {
	root        string
	pageSize    uint32
	segmentSize uint64
	storeID     [StoreIDSize]byte
}

// NewWalReader 创建扫描器。
func NewWalReader(root string, pageSize uint32, segmentSize uint64, storeID [StoreIDSize]byte) (*WalReader, error) {
	if err := validatePageSize(pageSize); err != nil {
		return nil, err
	}
	if err := validateSegmentSize(segmentSize, pageSize); err != nil {
		return nil, err
	}
	return &WalReader{root: root, pageSize: pageSize, segmentSize: segmentSize, storeID: storeID}, nil
}

// Scan 从最旧段开始扫描；fromLSN 只保留提交末尾晚于该值的批次，checkpoint 与记录按
// 自身起始 LSN 过滤；fromLSN 为 0 表示全部。
func (r *WalReader) Scan(fromLSN uint64) (WalScan, error) {
	var scan WalScan
	segments, err := listSegments(r.root)
	if err != nil {
		return scan, err
	}
	if len(segments) == 0 {
		return scan, nil
	}
	scan.OldestLSN = segmentBase(segments[0], r.segmentSize)
	if fromLSN != 0 && fromLSN < scan.OldestLSN {
		return scan, errf(ErrPurged, "LSN %d 早于最旧段起点 %d", fromLSN, scan.OldestLSN)
	}
	for index := 1; index < len(segments); index++ {
		if segments[index] != segments[index-1]+1 {
			return scan, errf(ErrCorrupt, "WAL 段号不连续: %d 之后是 %d", segments[index-1], segments[index])
		}
	}

	var expectedPrev uint64
	hasExpected := false
	lastEnd := scan.OldestLSN + SegmentHeaderSize
	for index, segno := range segments {
		segBase := segmentBase(segno, r.segmentSize)
		path := filepath.Join(r.root, segmentName(segno))
		data, err := osReadFile(path)
		if err != nil {
			return scan, err
		}
		if len(data) < SegmentHeaderSize {
			scan.Torn, scan.TornAt, scan.Reason = true, segBase, "段头不完整"
			break
		}
		if err := r.checkIdentity(data[:SegmentHeaderSize], segno); err != nil {
			return scan, err
		}
		offset := SegmentHeaderSize
		countBefore := len(scan.Records)
		for offset+RecordHeaderSize <= len(data) {
			totalLen := int(binary.LittleEndian.Uint32(data[offset:]))
			if totalLen == 0 {
				break
			}
			limit := RecordHeaderSize + 8 + int(r.pageSize)
			if totalLen < RecordHeaderSize || totalLen > limit || offset+totalLen > len(data) {
				scan.Torn, scan.TornAt = true, segBase+uint64(offset)
				scan.Reason = "记录长度越界或未写完整"
				break
			}
			header, payload, err := decodeRecord(data[offset : offset+totalLen])
			if err != nil {
				scan.Torn, scan.TornAt, scan.Reason = true, segBase+uint64(offset), err.Error()
				break
			}
			if !r.kindOK(header) {
				scan.Torn, scan.TornAt = true, segBase+uint64(offset)
				scan.Reason = "记录类型与载荷长度不符"
				break
			}
			if header.Kind == KindPageDelta {
				if _, _, _, err := decodeDelta(payload, r.pageSize); err != nil {
					scan.Torn, scan.TornAt, scan.Reason = true, segBase+uint64(offset), err.Error()
					break
				}
			}
			lsn := segBase + uint64(offset)
			if header.BatchStartLSN > lsn {
				scan.Torn, scan.TornAt, scan.Reason = true, lsn, "批次起点晚于记录"
				break
			}
			if header.Kind == KindCheckpoint && header.BatchStartLSN != 0 {
				scan.Torn, scan.TornAt, scan.Reason = true, lsn, "checkpoint 不是独立记录"
				break
			}
			if hasExpected && header.PrevLSN != expectedPrev {
				scan.Torn, scan.TornAt = true, lsn
				scan.Reason = "记录链断裂"
				break
			}
			end := lsn + uint64(align(int(header.TotalLen)))
			scan.Records = append(scan.Records, WalRecord{
				LSN: lsn, Kind: header.Kind, Payload: append([]byte(nil), payload...),
				PrevLSN: header.PrevLSN, BatchStartLSN: header.BatchStartLSN, EndLSN: end,
			})
			expectedPrev, hasExpected = lsn, true
			lastEnd = end
			offset = int(end - segBase)
		}
		if scan.Torn {
			break
		}
		if len(scan.Records) == countBefore && index != len(segments)-1 {
			scan.Torn, scan.TornAt, scan.Reason = true, segBase, "空段之后还有段"
			break
		}
	}
	if !scan.Torn && len(scan.Records) > 0 {
		lastEnd = scan.Records[len(scan.Records)-1].EndLSN
	}
	scan.EndLSN = lastEnd

	if err := aggregate(&scan); err != nil {
		return scan, err
	}
	if fromLSN != 0 {
		batches := scan.Batches[:0]
		for _, batch := range scan.Batches {
			if batch.EndLSN > fromLSN {
				batches = append(batches, batch)
			}
		}
		scan.Batches = batches
		checkpoints := scan.Checkpoints[:0]
		for _, item := range scan.Checkpoints {
			if item.LSN >= fromLSN {
				checkpoints = append(checkpoints, item)
			}
		}
		scan.Checkpoints = checkpoints
		records := scan.Records[:0]
		for _, item := range scan.Records {
			if item.LSN >= fromLSN {
				records = append(records, item)
			}
		}
		scan.Records = records
	}
	return scan, nil
}

func aggregate(scan *WalScan) error {
	var pending []WalRecord
	var pendingStart uint64
	hasPending := false
	for _, record := range scan.Records {
		switch record.Kind {
		case KindCheckpoint:
			hasPending, pending = false, nil
			scan.Checkpoints = append(scan.Checkpoints, record)
		case KindPage, KindPageDelta:
			if !hasPending || pendingStart != record.BatchStartLSN {
				pendingStart, hasPending, pending = record.BatchStartLSN, true, nil
			}
			pending = append(pending, record)
		default:
			if !hasPending || pendingStart != record.BatchStartLSN {
				return errf(ErrCorrupt, "提交记录 LSN %d 找不到对应的数据记录(批次起点 %d)", record.LSN, record.BatchStartLSN)
			}
			pageCount := binary.LittleEndian.Uint32(record.Payload)
			scan.Batches = append(scan.Batches, WalBatch{
				StartLSN: pendingStart, CommitLSN: record.LSN, PageCount: pageCount,
				Records: append([]WalRecord(nil), pending...), EndLSN: record.EndLSN,
			})
			hasPending, pending = false, nil
		}
	}
	return nil
}

func (r *WalReader) checkIdentity(head []byte, segno uint64) error {
	magic := binary.LittleEndian.Uint32(head[0:])
	version := binary.LittleEndian.Uint16(head[4:])
	if magic != SegmentMagic {
		return errf(ErrFormat, "段 %d 的 magic 不符: 0x%08X", segno, magic)
	}
	if version != FormatVersion {
		return errf(ErrFormat, "段 %d 的格式版本 %d 不支持", segno, version)
	}
	if binary.LittleEndian.Uint64(head[8:]) != segno {
		return errf(ErrCorrupt, "段文件名 %d 与段头段号不符", segno)
	}
	segmentSize := uint64(binary.LittleEndian.Uint32(head[32:]))
	pageSize := binary.LittleEndian.Uint32(head[36:])
	if pageSize != r.pageSize {
		return errf(ErrFormat, "page_size 不一致: 段 %d 是 %d, 当前配置 %d", segno, pageSize, r.pageSize)
	}
	if segmentSize != r.segmentSize {
		return errf(ErrFormat, "segment_size 不一致: 段 %d 是 %d, 当前配置 %d", segno, segmentSize, r.segmentSize)
	}
	var storeID [StoreIDSize]byte
	copy(storeID[:], head[40:56])
	if storeID != r.storeID {
		return errf(ErrFormat, "store_id 不一致: 段 %d 不属于当前库", segno)
	}
	_, err := decodeSegmentHeader(head)
	return err
}

func (r *WalReader) kindOK(header RecordHeader) bool {
	switch header.Kind {
	case KindPage:
		return header.PayloadLen == 8+r.pageSize
	case KindPageDelta:
		return header.PayloadLen >= 12 && header.PayloadLen < 8+r.pageSize
	case KindCommit:
		return header.PayloadLen == 4
	case KindCheckpoint:
		return header.PayloadLen == CheckpointPayloadSize
	default:
		return false
	}
}
