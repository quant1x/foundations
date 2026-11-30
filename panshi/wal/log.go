// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package wal

import (
	"os"
	"path/filepath"
	"sort"
)

type walLog struct {
	root        string
	pageSize    uint32
	segmentSize uint64
	storeID     [StoreIDSize]byte
	generation  uint64
	file        *os.File
	segno       uint64
	offset      uint64
	nextLSN     uint64
	durableLSN  uint64
	oldestSegno uint64
}

func openWalLog(root string, pageSize uint32, segmentSize uint64, storeID [StoreIDSize]byte, generation uint64) (*walLog, error) {
	if err := validatePageSize(pageSize); err != nil {
		return nil, err
	}
	if err := validateSegmentSize(segmentSize, pageSize); err != nil {
		return nil, err
	}
	if err := osMkdirAll(root, 0o755); err != nil {
		return nil, err
	}
	segments, err := listSegments(root)
	if err != nil {
		return nil, err
	}
	log := &walLog{root: root, pageSize: pageSize, segmentSize: segmentSize, storeID: storeID, generation: generation}
	var segno uint64
	if len(segments) == 0 {
		if err := createSegment(root, 0, pageSize, segmentSize, storeID, generation); err != nil {
			return nil, err
		}
	} else {
		segno = segments[len(segments)-1]
		log.oldestSegno = segments[0]
	}
	path := filepath.Join(root, segmentName(segno))
	file, err := osOpenFile(path, os.O_RDWR, 0o644)
	if err != nil {
		return nil, err
	}
	info, err := fileStat(file)
	if err != nil {
		fileClose(file)
		return nil, err
	}
	if info.Size() < SegmentHeaderSize {
		fileClose(file)
		return nil, errf(ErrCorrupt, "段文件 %s 缺少段头", path)
	}
	log.file = file
	log.segno = segno
	log.offset = uint64(info.Size())
	log.nextLSN = segmentBase(segno, segmentSize) + log.offset
	log.durableLSN = log.nextLSN
	return log, nil
}

func (l *walLog) append(kind uint8, prevLSN, batchStartLSN uint64, payload []byte) (uint64, error) {
	record := encodeRecord(kind, prevLSN, batchStartLSN, payload)
	if uint64(len(record)) > l.segmentSize-SegmentHeaderSize {
		return 0, errf(ErrSize, "记录 %d 字节放不进段 %d, 上限 %d", len(record), l.segmentSize, l.segmentSize-SegmentHeaderSize)
	}
	if l.offset+uint64(len(record)) > l.segmentSize {
		if err := l.padToSegmentEnd(); err != nil {
			return 0, err
		}
		if err := l.rotate(); err != nil {
			return 0, err
		}
	}
	lsn := segmentBase(l.segno, l.segmentSize) + l.offset
	if _, err := fileWriteAt(l.file, record, int64(l.offset)); err != nil {
		return 0, err
	}
	l.offset += uint64(len(record))
	l.nextLSN = segmentBase(l.segno, l.segmentSize) + l.offset
	return lsn, nil
}

func (l *walLog) sync() error {
	target := l.nextLSN
	if err := fileSync(l.file); err != nil {
		return err
	}
	l.markDurable(target)
	return nil
}

// syncHandle 打开当前段的一个独立句柄, 供并发提交在存储锁外 fsync。
func (l *walLog) syncHandle() (*os.File, error) {
	return osOpenFile(filepath.Join(l.root, segmentName(l.segno)), os.O_RDWR, 0)
}

// markDurable 把持久点推进到 lsn, 不倒退。
func (l *walLog) markDurable(lsn uint64) {
	if lsn > l.durableLSN {
		l.durableLSN = lsn
	}
}

func (l *walLog) recycle(keepSegno uint64) (int, error) {
	return l.recycleLimited(keepSegno, 0)
}

func (l *walLog) recycleLimited(keepSegno uint64, limit int) (int, error) {
	if keepSegno > l.segno {
		return 0, errf(ErrState, "keep_segno %d 超过当前段 %d", keepSegno, l.segno)
	}
	segments, err := listSegments(l.root)
	if err != nil {
		return 0, err
	}
	removed := 0
	for _, segno := range segments {
		if segno >= keepSegno || (limit > 0 && removed >= limit) {
			break
		}
		if err := osRemove(filepath.Join(l.root, segmentName(segno))); err != nil {
			return removed, err
		}
		removed++
	}
	segments, err = listSegments(l.root)
	if err != nil {
		return removed, err
	}
	l.oldestSegno = segments[0]
	return removed, nil
}

func (l *walLog) resume(endLSN uint64) error {
	if endLSN == 0 {
		endLSN = SegmentHeaderSize
	}
	segno := segmentOf(endLSN, l.segmentSize)
	offset := endLSN % l.segmentSize
	if offset < SegmentHeaderSize {
		offset = SegmentHeaderSize
		endLSN = segmentBase(segno, l.segmentSize) + offset
	}
	segments, err := listSegments(l.root)
	if err != nil {
		return err
	}
	if l.file != nil {
		if err := fileClose(l.file); err != nil {
			return err
		}
		l.file = nil
	}
	for _, extra := range segments {
		if extra > segno {
			if err := osRemove(filepath.Join(l.root, segmentName(extra))); err != nil {
				return err
			}
		}
	}
	path := filepath.Join(l.root, segmentName(segno))
	if _, err := osStat(path); os.IsNotExist(err) {
		if err := createSegment(l.root, segno, l.pageSize, l.segmentSize, l.storeID, l.generation); err != nil {
			return err
		}
	}
	file, err := osOpenFile(path, os.O_RDWR, 0o644)
	if err != nil {
		return err
	}
	if err := fileTruncate(file, int64(offset)); err != nil {
		fileClose(file)
		return err
	}
	l.file = file
	l.segno = segno
	l.offset = offset
	l.nextLSN = endLSN
	l.durableLSN = endLSN
	segments, err = listSegments(l.root)
	if err != nil {
		return err
	}
	l.oldestSegno = segments[0]
	return nil
}

func (l *walLog) close() error {
	if l.file == nil {
		return nil
	}
	err := fileClose(l.file)
	l.file = nil
	return err
}

func (l *walLog) oldestLSN() uint64 { return segmentBase(l.oldestSegno, l.segmentSize) }

func (l *walLog) padToSegmentEnd() error {
	remaining := l.segmentSize - l.offset
	if remaining == 0 {
		return nil
	}
	zeros := make([]byte, ioBatchBytes)
	for remaining > 0 {
		chunk := remaining
		if chunk > uint64(len(zeros)) {
			chunk = uint64(len(zeros))
		}
		if _, err := fileWriteAt(l.file, zeros[:chunk], int64(l.offset)); err != nil {
			return err
		}
		l.offset += chunk
		remaining -= chunk
	}
	return nil
}

func (l *walLog) rotate() error {
	if err := fileSync(l.file); err != nil {
		return err
	}
	next := l.segno + 1
	if err := createSegment(l.root, next, l.pageSize, l.segmentSize, l.storeID, l.generation); err != nil {
		return err
	}
	path := filepath.Join(l.root, segmentName(next))
	file, err := osOpenFile(path, os.O_RDWR, 0o644)
	if err != nil {
		return err
	}
	if l.file != nil {
		_ = fileClose(l.file)
	}
	l.file = file
	l.segno = next
	l.offset = SegmentHeaderSize
	l.nextLSN = segmentBase(next, l.segmentSize) + l.offset
	return nil
}

func listSegments(root string) ([]uint64, error) {
	entries, err := osReadDir(root)
	if err != nil {
		if os.IsNotExist(err) {
			return nil, nil
		}
		return nil, err
	}
	segments := make([]uint64, 0, len(entries))
	for _, entry := range entries {
		if entry.IsDir() {
			continue
		}
		if segno, ok := parseSegmentName(entry.Name()); ok {
			segments = append(segments, segno)
		}
	}
	sort.Slice(segments, func(i, j int) bool { return segments[i] < segments[j] })
	return segments, nil
}

func createSegment(root string, segno uint64, pageSize uint32, segmentSize uint64, storeID [StoreIDSize]byte, generation uint64) error {
	header, err := encodeSegmentHeader(SegmentHeader{
		Segno:       segno,
		Generation:  generation,
		BaseLSN:     segmentBase(segno, segmentSize),
		SegmentSize: segmentSize,
		PageSize:    pageSize,
		StoreID:     storeID,
	})
	if err != nil {
		return err
	}
	path := filepath.Join(root, segmentName(segno))
	file, err := osOpenFile(path, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0o644)
	if err != nil {
		return err
	}
	if _, err := fileWrite(file, header); err != nil {
		fileClose(file)
		return err
	}
	if err := fileSync(file); err != nil {
		fileClose(file)
		return err
	}
	if err := fileClose(file); err != nil {
		return err
	}
	return syncDirectory(root)
}
