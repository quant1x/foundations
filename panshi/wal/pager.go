// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package wal

import (
	"container/list"
	"encoding/binary"
	"errors"
	"io"
	"os"
	"path/filepath"
	"sort"
	"strings"
)

type frame struct {
	data    []byte
	pageLSN uint64
	dirty   bool
}

type pager struct {
	file     *os.File
	crc      *os.File
	pageSize int
	maxPages int
	frames   map[uint32]*frame
	order    *list.List
	hits     uint64
	misses   uint64
}

func openPager(path string, pageSize uint32, poolBytes int) (*pager, error) {
	if poolBytes <= 0 {
		return nil, errf(ErrSize, "pool_bytes 必须为正")
	}
	file, err := osOpenFile(path, os.O_RDWR, 0o644)
	if err != nil {
		return nil, err
	}
	crcPath := strings.TrimSuffix(path, filepath.Ext(path)) + ".crc"
	crc, err := osOpenFile(crcPath, os.O_RDWR|os.O_CREATE, 0o644)
	if err != nil {
		_ = fileClose(file)
		return nil, err
	}
	maxPages := poolBytes / int(pageSize)
	if maxPages < 64 {
		maxPages = 64
	}
	return &pager{
		file: file, crc: crc, pageSize: int(pageSize), maxPages: maxPages,
		frames: make(map[uint32]*frame), order: list.New(),
	}, nil
}

func (p *pager) touch(pgno uint32) {
	for element := p.order.Front(); element != nil; element = element.Next() {
		if element.Value.(uint32) == pgno {
			p.order.MoveToBack(element)
			return
		}
	}
}

func (p *pager) read(log *walLog, pgno uint32) ([]byte, error) {
	if item, ok := p.frames[pgno]; ok {
		p.touch(pgno)
		p.hits++
		return append([]byte(nil), item.data...), nil
	}
	p.misses++
	data, err := p.readDisk(pgno)
	if err != nil {
		return nil, err
	}
	p.frames[pgno] = &frame{data: append([]byte(nil), data...)}
	p.order.PushBack(pgno)
	if err := p.evict(log); err != nil {
		return nil, err
	}
	return data, nil
}

func (p *pager) write(log *walLog, pgno uint32, data []byte, pageLSN uint64) error {
	if len(data) != p.pageSize {
		return errf(ErrSize, "页 %d 长度 %d 不等于 %d", pgno, len(data), p.pageSize)
	}
	if item, ok := p.frames[pgno]; ok {
		copy(item.data, data)
		item.pageLSN = pageLSN
		item.dirty = true
	} else {
		p.frames[pgno] = &frame{data: append([]byte(nil), data...), pageLSN: pageLSN, dirty: true}
		p.order.PushBack(pgno)
	}
	p.touch(pgno)
	return p.evict(log)
}

func (p *pager) replayWrite(pgno uint32, data []byte) error {
	if len(data) != p.pageSize {
		return errf(ErrSize, "页 %d 长度 %d 不等于 %d", pgno, len(data), p.pageSize)
	}
	delete(p.frames, pgno)
	for element := p.order.Front(); element != nil; element = element.Next() {
		if element.Value.(uint32) == pgno {
			p.order.Remove(element)
			break
		}
	}
	if _, err := fileWriteAt(p.file, data, int64(pgno)*int64(p.pageSize)); err != nil {
		return err
	}
	return p.writeCrc(pgno, data)
}

func (p *pager) readCrc(pgno uint32) (uint32, bool, error) {
	raw := make([]byte, 4)
	if _, err := fileReadAt(p.crc, raw, int64(pgno)*4); err != nil {
		if errors.Is(err, io.EOF) {
			return 0, false, nil
		}
		return 0, false, err
	}
	return binary.LittleEndian.Uint32(raw), true, nil
}

func (p *pager) writeCrc(pgno uint32, data []byte) error {
	raw := make([]byte, 4)
	binary.LittleEndian.PutUint32(raw, crc32c(data))
	_, err := fileWriteAt(p.crc, raw, int64(pgno)*4)
	return err
}

func (p *pager) ensureCrcs(pageCount uint32) error {
	info, err := fileStat(p.file)
	if err != nil {
		return err
	}
	crcInfo, err := fileStat(p.crc)
	if err != nil {
		return err
	}
	limit := uint32(info.Size() / int64(p.pageSize))
	if pageCount < limit {
		limit = pageCount
	}
	page := make([]byte, p.pageSize)
	for pgno := uint32(0); pgno < limit; pgno++ {
		if int64(pgno)*4+4 <= crcInfo.Size() {
			continue
		}
		if _, err := fileReadAt(p.file, page, int64(pgno)*int64(p.pageSize)); err != nil {
			return err
		}
		if err := p.writeCrc(pgno, page); err != nil {
			return err
		}
	}
	if crcInfo.Size() > int64(pageCount)*4 {
		return fileTruncate(p.crc, int64(pageCount)*4)
	}
	return nil
}

func (p *pager) replayPatch(pgno, offset uint32, chunk []byte) error {
	info, err := fileStat(p.file)
	if err != nil {
		return err
	}
	start := int64(pgno) * int64(p.pageSize)
	data := make([]byte, p.pageSize)
	if start < info.Size() {
		take := int(info.Size() - start)
		if take > p.pageSize {
			take = p.pageSize
		}
		if _, err := fileReadAt(p.file, data[:take], start); err != nil {
			return err
		}
	}
	copy(data[offset:], chunk)
	delete(p.frames, pgno)
	for element := p.order.Front(); element != nil; element = element.Next() {
		if element.Value.(uint32) == pgno {
			p.order.Remove(element)
			break
		}
	}
	if _, err := fileWriteAt(p.file, data, start); err != nil {
		return err
	}
	return p.writeCrc(pgno, data)
}

func (p *pager) flush(log *walLog, sync bool) (int, error) {
	dirty := make([]uint32, 0)
	for pgno, item := range p.frames {
		if item.dirty {
			dirty = append(dirty, pgno)
		}
	}
	sortUint32(dirty)
	if len(dirty) == 0 {
		if sync {
			if err := fileSync(p.file); err != nil {
				return 0, err
			}
			return 0, fileSync(p.crc)
		}
		return 0, nil
	}
	for _, run := range p.runs(dirty) {
		if err := p.persistRun(log, run); err != nil {
			return 0, err
		}
	}
	if sync {
		if err := fileSync(p.file); err != nil {
			return 0, err
		}
		if err := fileSync(p.crc); err != nil {
			return 0, err
		}
	}
	return len(dirty), nil
}

func (p *pager) truncatePages(pageCount uint32) error {
	if err := fileTruncate(p.file, int64(pageCount)*int64(p.pageSize)); err != nil {
		return err
	}
	return fileTruncate(p.crc, int64(pageCount)*4)
}

func (p *pager) close() error {
	err := fileClose(p.file)
	if crcErr := fileClose(p.crc); err == nil {
		err = crcErr
	}
	return err
}

func (p *pager) cachedPages() int { return len(p.frames) }

type pageSnapshot struct {
	pgno uint32
	data []byte
}

// snapshotDirty 取脏页快照并清脏标记; 之后的修改会重新标脏。
func (p *pager) snapshotDirty() []pageSnapshot {
	pages := make([]pageSnapshot, 0)
	for pgno, frame := range p.frames {
		if !frame.dirty {
			continue
		}
		pages = append(pages, pageSnapshot{pgno: pgno, data: append([]byte(nil), frame.data...)})
		frame.dirty = false
	}
	sort.Slice(pages, func(i, j int) bool { return pages[i].pgno < pages[j].pgno })
	return pages
}

func (p *pager) dirtyPages() int {
	count := 0
	for _, item := range p.frames {
		if item.dirty {
			count++
		}
	}
	return count
}

func (p *pager) readDisk(pgno uint32) ([]byte, error) {
	info, err := fileStat(p.file)
	if err != nil {
		return nil, err
	}
	offset := int64(pgno) * int64(p.pageSize)
	if offset+int64(p.pageSize) > info.Size() {
		return nil, errf(ErrCorrupt, "页 %d 超出数据文件长度", pgno)
	}
	data := make([]byte, p.pageSize)
	if _, err := fileReadAt(p.file, data, offset); err != nil {
		return nil, err
	}
	expected, ok, err := p.readCrc(pgno)
	if err != nil {
		return nil, err
	}
	if !ok {
		return nil, errf(ErrCorrupt, "页 %d 缺少校验值", pgno)
	}
	if crc32c(data) != expected {
		return nil, errf(ErrCorrupt, "页 %d CRC 不符", pgno)
	}
	return data, nil
}

func (p *pager) runs(dirty []uint32) [][]uint32 {
	var runs [][]uint32
	var current []uint32
	for _, pgno := range dirty {
		if len(current) > 0 {
			if pgno != current[len(current)-1]+1 || (len(current)+1)*p.pageSize > ioBatchBytes {
				runs = append(runs, current)
				current = nil
			}
		}
		current = append(current, pgno)
	}
	if len(current) > 0 {
		runs = append(runs, current)
	}
	return runs
}

func (p *pager) persistRun(log *walLog, run []uint32) error {
	var maxLSN uint64
	blob := make([]byte, 0, len(run)*p.pageSize)
	for _, pgno := range run {
		if item, ok := p.frames[pgno]; ok {
			if item.pageLSN > maxLSN {
				maxLSN = item.pageLSN
			}
			blob = append(blob, item.data...)
		}
	}
	if log.durableLSN < maxLSN {
		if err := log.sync(); err != nil {
			return err
		}
	}
	if _, err := fileWriteAt(p.file, blob, int64(run[0])*int64(p.pageSize)); err != nil {
		return err
	}
	for _, pgno := range run {
		if item, ok := p.frames[pgno]; ok {
			if err := p.writeCrc(pgno, item.data); err != nil {
				return err
			}
			item.dirty = false
		}
	}
	return nil
}

func (p *pager) evict(log *walLog) error {
	for len(p.frames) > p.maxPages {
		front := p.order.Front()
		pgno := front.Value.(uint32)
		if item, ok := p.frames[pgno]; ok && item.dirty {
			if err := p.persistRun(log, []uint32{pgno}); err != nil {
				return err
			}
		}
		delete(p.frames, pgno)
		p.order.Remove(front)
	}
	return nil
}

func sortUint32(values []uint32) {
	for i := 1; i < len(values); i++ {
		for j := i; j > 0 && values[j] < values[j-1]; j-- {
			values[j], values[j-1] = values[j-1], values[j]
		}
	}
}
