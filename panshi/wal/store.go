// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package wal

import (
	"bytes"
	"encoding/binary"
	"os"
	"path/filepath"
	"sync"
	"time"
)

// StoreStats 是库的运行时统计。
type StoreStats struct {
	PageCount     uint32
	FreePages     uint32
	CachedPages   int
	DirtyPages    int
	PoolHits      uint64
	PoolMisses    uint64
	OldestLSN     uint64
	NextLSN       uint64
	DurableLSN    uint64
	SegmentCount  int
	WALBytes      int64
	CheckpointLSN uint64
	Commits       uint64
}

// CheckpointStats 是一次 checkpoint 的结果。
type CheckpointStats struct {
	PagesWritten    int
	RedoLSN         uint64
	SegmentsRemoved int
}

// RecoveryReport 是打开时恢复过程的结论。
type RecoveryReport struct {
	Torn            bool
	TornAt          uint64
	Reason          string
	ReplayedBatches uint64
	ReplayedPages   uint64
	EndLSN          uint64
	CheckpointLSN   uint64
}

// PageStore 是以 WAL 为核心的页存储。
type PageStore struct {
	root              string
	dataPath          string
	walDir            string
	config            StoreConfig
	storeID           [StoreIDSize]byte
	pageCount         uint32
	freePages         uint32
	log               *walLog
	pager             *pager
	lastRecordLSN     uint64
	lastCheckpointLSN uint64
	commits           uint64
	images            map[uint32][]byte
	recovery          RecoveryReport
	txOpen            bool
	activeTx          *PageTx
	closed            bool
	mu                sync.Mutex
	lockFile          *os.File
	lockPath          string
	flushStop         chan struct{}
	flushDone         chan struct{}
	flushErr          error
}

// Open 打开或建库；storeID 为 nil 时自动生成。
func Open(path string, config StoreConfig, storeID *[StoreIDSize]byte) (*PageStore, error) {
	if err := config.validate(); err != nil {
		return nil, err
	}
	if err := osMkdirAll(path, 0o755); err != nil {
		return nil, err
	}
	store := &PageStore{root: path, dataPath: filepath.Join(path, "store.data"), walDir: filepath.Join(path, "wal"), config: config, images: make(map[uint32][]byte)}
	header, err := openData(store.dataPath, store.walDir, config, storeID)
	if err != nil {
		return nil, err
	}
	store.storeID = header.StoreID
	store.pageCount = header.PageCount
	store.freePages = header.FreePages

	reader, _ := NewWalReader(store.walDir, config.PageSize, config.SegmentSize, header.StoreID)
	scan, err := reader.Scan(0)
	if err != nil {
		return nil, err
	}
	log, err := openWalLog(store.walDir, config.PageSize, config.SegmentSize, header.StoreID, header.Generation)
	if err != nil {
		return nil, err
	}
	store.log = log
	pageCache, err := openPager(store.dataPath, config.PageSize, config.PoolBytes)
	if err != nil {
		_ = log.close()
		return nil, err
	}
	store.pager = pageCache
	if err := pageCache.ensureCrcs(header.PageCount); err != nil {
		_ = pageCache.close()
		_ = log.close()
		return nil, err
	}

	redo := uint64(0)
	if checkpoint, ok := scan.LastCheckpoint(); ok {
		redo = checkpoint.EndLSN
	}
	for _, batch := range scan.Batches {
		if batch.StartLSN < redo {
			continue
		}
		store.recovery.ReplayedBatches++
		for _, record := range batch.Records {
			if err := replayRecord(pageCache, record, config.PageSize); err != nil {
				_ = pageCache.close()
				_ = log.close()
				return nil, err
			}
			store.recovery.ReplayedPages++
		}
	}
	if _, err := pageCache.flush(log, true); err != nil {
		_ = pageCache.close()
		_ = log.close()
		return nil, err
	}
	page0, err := pageCache.read(log, 0)
	if err != nil {
		_ = pageCache.close()
		_ = log.close()
		return nil, err
	}
	refreshed, _ := decodePage0(page0)
	store.pageCount = refreshed.PageCount
	store.freePages = refreshed.FreePages
	if err := pageCache.truncatePages(refreshed.PageCount); err != nil {
		_ = pageCache.close()
		_ = log.close()
		return nil, err
	}
	if err := log.resume(scan.EndLSN); err != nil {
		_ = pageCache.close()
		_ = log.close()
		return nil, err
	}
	if err := syncDirectory(path); err != nil {
		_ = pageCache.close()
		_ = log.close()
		return nil, err
	}
	store.lastRecordLSN = scan.LastRecordLSN()
	store.recovery.Torn = scan.Torn
	store.recovery.TornAt = scan.TornAt
	store.recovery.Reason = scan.Reason
	store.recovery.EndLSN = scan.EndLSN
	if checkpoint, ok := scan.LastCheckpoint(); ok {
		store.lastCheckpointLSN = checkpoint.LSN
	}
	store.recovery.CheckpointLSN = store.lastCheckpointLSN
	store.lockPath = filepath.Join(path, "store.lock")
	lock, err := acquireWriterLock(store.lockPath)
	if err != nil {
		_ = pageCache.close()
		_ = log.close()
		return nil, err
	}
	store.lockFile = lock
	if config.FlushIntervalMS > 0 {
		store.flushStop = make(chan struct{})
		store.flushDone = make(chan struct{})
		go store.flushLoop(time.Duration(config.FlushIntervalMS) * time.Millisecond)
	}
	return store, nil
}

// StoreID 返回建库时确定的 16 字节库标识。
func (s *PageStore) StoreID() [StoreIDSize]byte { return s.storeID }

// PageCount 返回已提交的页数。
func (s *PageStore) PageCount() uint32 {
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.pageCount
}

// Get 读取一页的已提交内容。
func (s *PageStore) Get(pgno uint32) ([]byte, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	if pgno < 1 || pgno >= s.pageCount {
		return nil, errf(ErrCorrupt, "页号 %d 越界: 当前页数 %d", pgno, s.pageCount)
	}
	return s.pager.read(s.log, pgno)
}

// Stats 返回运行时统计。
func (s *PageStore) Stats() StoreStats {
	s.mu.Lock()
	defer s.mu.Unlock()
	segments, _ := listSegments(s.walDir)
	var size int64
	for _, segno := range segments {
		if info, err := osStat(filepath.Join(s.walDir, segmentName(segno))); err == nil {
			size += info.Size()
		}
	}
	return StoreStats{
		PageCount: s.pageCount, FreePages: s.freePages,
		CachedPages: s.pager.cachedPages(), DirtyPages: s.pager.dirtyPages(),
		PoolHits: s.pager.hits, PoolMisses: s.pager.misses,
		OldestLSN: s.log.oldestLSN(), NextLSN: s.log.nextLSN, DurableLSN: s.log.durableLSN,
		SegmentCount: len(segments), WALBytes: size,
		CheckpointLSN: s.lastCheckpointLSN, Commits: s.commits,
	}
}

// Recovery 返回打开时的恢复结论。
func (s *PageStore) Recovery() RecoveryReport { return s.recovery }

// Begin 开始一个写事务。
func (s *PageStore) Begin() (*PageTx, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.txOpen {
		return nil, errf(ErrState, "已有未结束的写事务")
	}
	s.txOpen = true
	s.activeTx = &PageTx{store: s, copies: make(map[uint32][]byte), newPages: make(map[uint32]bool), freed: make(map[uint32]bool)}
	return s.activeTx, nil
}

// Flush 把脏页写回数据文件（不 fsync）。
func (s *PageStore) Flush() (int, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.pager.flush(s.log, false)
}

// Checkpoint 刷盘、推进 redo 点并回收整段。
func (s *PageStore) Checkpoint() (CheckpointStats, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.checkpointLocked()
}

func (s *PageStore) checkpointLocked() (CheckpointStats, error) {
	var stats CheckpointStats
	if s.txOpen {
		return stats, errf(ErrState, "有未结束的写事务, 不能 checkpoint")
	}
	if err := s.log.sync(); err != nil {
		return stats, err
	}
	pages, err := s.pager.flush(s.log, true)
	if err != nil {
		return stats, err
	}
	checkpointLSN, err := s.log.append(KindCheckpoint, s.lastRecordLSN, 0, uint32LE(s.pageCount))
	if err != nil {
		return stats, err
	}
	if err := s.log.sync(); err != nil {
		return stats, err
	}
	s.images = make(map[uint32][]byte)
	s.lastRecordLSN = checkpointLSN
	s.lastCheckpointLSN = checkpointLSN
	removed, err := s.log.recycle(segmentOf(checkpointLSN, s.config.SegmentSize))
	if err != nil {
		return stats, err
	}
	return CheckpointStats{PagesWritten: pages, RedoLSN: checkpointLSN + uint64(align(RecordHeaderSize+4)), SegmentsRemoved: removed}, nil
}

// Close 关闭文件。
func (s *PageStore) Close() error {
	if s.flushStop != nil {
		close(s.flushStop)
		<-s.flushDone
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.closed {
		return nil
	}
	s.closed = true
	if s.activeTx != nil {
		s.activeTx.done = true
		s.activeTx = nil
	}
	s.txOpen = false
	err := s.pager.close()
	if logErr := s.log.close(); err == nil {
		err = logErr
	}
	if lockErr := releaseWriterLock(s.lockPath, s.lockFile); err == nil {
		err = lockErr
	}
	s.lockFile = nil
	return err
}

func (s *PageStore) autoCheckpoint() error {
	if s.config.AutoCheckpointBytes == nil {
		return nil
	}
	if s.log.nextLSN-s.lastCheckpointLSN >= *s.config.AutoCheckpointBytes {
		_, err := s.checkpointLocked()
		return err
	}
	return nil
}

func (s *PageStore) flushLoop(interval time.Duration) {
	defer close(s.flushDone)
	ticker := time.NewTicker(interval)
	defer ticker.Stop()
	for {
		select {
		case <-s.flushStop:
			return
		case <-ticker.C:
			s.mu.Lock()
			if _, err := s.pager.flush(s.log, false); err != nil {
				s.flushErr = err
				s.mu.Unlock()
				return
			}
			s.mu.Unlock()
		}
	}
}

// PageTx 是单写者事务。
type PageTx struct {
	store    *PageStore
	copies   map[uint32][]byte
	newPages map[uint32]bool
	freed    map[uint32]bool
	done     bool
}

// PageCount 返回事务视图下的页数。
func (t *PageTx) PageCount() uint32 {
	t.store.mu.Lock()
	defer t.store.mu.Unlock()
	return t.pageCountLocked()
}

func (t *PageTx) pageCountLocked() uint32 {
	if page0, ok := t.copies[0]; ok {
		header, err := decodePage0(page0)
		if err == nil {
			return header.PageCount
		}
	}
	return t.store.pageCount
}

// Get 取一页的私有副本。
func (t *PageTx) Get(pgno uint32) ([]byte, error) {
	t.store.mu.Lock()
	defer t.store.mu.Unlock()
	if t.done {
		return nil, errf(ErrState, "事务已结束")
	}
	limit := t.pageCountLocked()
	if pgno < 1 || pgno >= limit {
		return nil, errf(ErrCorrupt, "页号 %d 越界: 当前页数 %d", pgno, limit)
	}
	if t.freed[pgno] {
		return nil, errf(ErrState, "页 %d 已在本次事务中释放", pgno)
	}
	if _, ok := t.copies[pgno]; !ok {
		data, err := t.store.pager.read(t.store.log, pgno)
		if err != nil {
			return nil, err
		}
		t.copies[pgno] = data
	}
	return t.copies[pgno], nil
}

// Allocate 分配一页。
func (t *PageTx) Allocate() (uint32, error) {
	t.store.mu.Lock()
	defer t.store.mu.Unlock()
	if t.done {
		return 0, errf(ErrState, "事务已结束")
	}
	if err := t.ensurePage0(); err != nil {
		return 0, err
	}
	header, _ := decodePage0(t.copies[0])
	var pgno uint32
	if header.FreeHead != 0 {
		pgno = header.FreeHead
		if pgno < 1 || pgno >= header.PageCount {
			return 0, errf(ErrCorrupt, "空闲页链表指向非法页号 %d", pgno)
		}
		if _, ok := t.copies[pgno]; !ok {
			data, err := t.store.pager.read(t.store.log, pgno)
			if err != nil {
				return 0, err
			}
			t.copies[pgno] = data
		}
		next := binary.LittleEndian.Uint32(t.copies[pgno][:4])
		header.FreeHead = next
		header.FreePages--
		t.copies[pgno] = make([]byte, t.store.config.PageSize)
		t.newPages[pgno] = true
		delete(t.freed, pgno)
	} else {
		pgno = header.PageCount
		header.PageCount++
		t.copies[pgno] = make([]byte, t.store.config.PageSize)
		t.newPages[pgno] = true
	}
	t.storePage0(header)
	return pgno, nil
}

// Free 释放一页。
func (t *PageTx) Free(pgno uint32) error {
	t.store.mu.Lock()
	defer t.store.mu.Unlock()
	if t.done {
		return errf(ErrState, "事务已结束")
	}
	limit := t.pageCountLocked()
	if pgno < 1 || pgno >= limit {
		return errf(ErrCorrupt, "页号 %d 越界: 当前页数 %d", pgno, limit)
	}
	if t.freed[pgno] {
		return errf(ErrState, "页 %d 已释放", pgno)
	}
	if err := t.ensurePage0(); err != nil {
		return err
	}
	header, _ := decodePage0(t.copies[0])
	if _, ok := t.copies[pgno]; !ok {
		data, err := t.store.pager.read(t.store.log, pgno)
		if err != nil {
			return err
		}
		t.copies[pgno] = data
	}
	page := t.copies[pgno]
	for index := range page {
		page[index] = 0
	}
	binary.LittleEndian.PutUint32(page[:4], header.FreeHead)
	header.FreeHead = pgno
	header.FreePages++
	t.storePage0(header)
	t.freed[pgno] = true
	return nil
}

// Commit 提交事务。
func (t *PageTx) Commit() (uint64, error) {
	t.store.mu.Lock()
	defer t.store.mu.Unlock()
	if t.done {
		return 0, errf(ErrState, "事务已结束")
	}
	store := t.store
	var changed []uint32
	for pgno, data := range t.copies {
		if t.newPages[pgno] {
			changed = append(changed, pgno)
			continue
		}
		base, err := store.pager.read(store.log, pgno)
		if err != nil {
			return 0, err
		}
		if !bytes.Equal(data, base) {
			changed = append(changed, pgno)
		}
	}
	sortUint32(changed)
	pageCount := t.pageCountLocked()
	if len(changed) == 0 {
		t.done = true
		store.txOpen = false
		store.activeTx = nil
		return store.log.nextLSN, nil
	}
	batchStart := store.log.nextLSN
	prev := store.lastRecordLSN
	written := 0
	for _, pgno := range changed {
		page := t.copies[pgno]
		var err error
		if base, ok := store.images[pgno]; ok {
			offset, chunk := diffSpan(base, page)
			if chunk == nil {
				continue
			}
			if 12+len(chunk) < 8+int(store.config.PageSize) {
				payload, _ := encodeDeltaPayload(pgno, offset, chunk)
				prev, err = store.log.append(KindPageDelta, prev, batchStart, payload)
			} else {
				prev, err = appendFullPage(store.log, pgno, page, prev, batchStart, store.config.PageSize)
			}
		} else {
			prev, err = appendFullPage(store.log, pgno, page, prev, batchStart, store.config.PageSize)
		}
		if err != nil {
			return 0, err
		}
		store.images[pgno] = page
		written++
	}
	if written == 0 {
		t.done = true
		store.txOpen = false
		store.activeTx = nil
		return store.log.nextLSN, nil
	}
	commitLSN, err := store.log.append(KindCommit, prev, batchStart, uint32LE(pageCount))
	if err != nil {
		return 0, err
	}
	if store.config.Sync {
		if err := store.log.sync(); err != nil {
			return 0, err
		}
	}
	for _, pgno := range changed {
		if err := store.pager.write(store.log, pgno, t.copies[pgno], commitLSN); err != nil {
			return 0, err
		}
	}
	if page0, ok := t.copies[0]; ok {
		header, _ := decodePage0(page0)
		store.pageCount = header.PageCount
		store.freePages = header.FreePages
	}
	store.lastRecordLSN = commitLSN
	store.commits++
	t.done = true
	store.txOpen = false
	store.activeTx = nil
	if err := store.autoCheckpoint(); err != nil {
		return 0, err
	}
	return commitLSN, nil
}

// Rollback 回滚事务。
func (t *PageTx) Rollback() {
	t.store.mu.Lock()
	defer t.store.mu.Unlock()
	t.copies = nil
	t.newPages = nil
	t.freed = nil
	t.done = true
	t.store.txOpen = false
	t.store.activeTx = nil
}

func (t *PageTx) ensurePage0() error {
	if _, ok := t.copies[0]; ok {
		return nil
	}
	data, err := t.store.pager.read(t.store.log, 0)
	if err != nil {
		return err
	}
	t.copies[0] = data
	return nil
}

func (t *PageTx) storePage0(header Page0Header) {
	raw, _ := encodePage0(header)
	copy(t.copies[0][:Page0HeaderSize], raw)
}

func openData(dataPath, walDir string, config StoreConfig, storeID *[StoreIDSize]byte) (Page0Header, error) {
	var header Page0Header
	info, err := osStat(dataPath)
	size := int64(0)
	if err == nil {
		size = info.Size()
	} else if !os.IsNotExist(err) {
		return header, err
	}
	if size > 0 {
		if size < Page0HeaderSize {
			return header, errf(ErrCorrupt, "数据文件只有 %d 字节, 不足页 0 头", size)
		}
		handle, err := osOpen(dataPath)
		if err != nil {
			return header, err
		}
		head := make([]byte, Page0HeaderSize)
		_, readErr := fileRead(handle, head)
		handle.Close()
		if readErr != nil {
			return header, readErr
		}
		header, err = decodePage0(head)
		if err != nil {
			return header, err
		}
		if header.PageSize != config.PageSize {
			return header, errf(ErrFormat, "page_size 不一致: 库是 %d, 配置是 %d", header.PageSize, config.PageSize)
		}
		if header.SegmentSize != config.SegmentSize {
			return header, errf(ErrFormat, "segment_size 不一致: 库是 %d, 配置是 %d", header.SegmentSize, config.SegmentSize)
		}
		if size < int64(header.PageSize) {
			return header, errf(ErrCorrupt, "数据文件只有 %d 字节, 不足一页", size)
		}
		if storeID != nil && header.StoreID != *storeID {
			return header, errf(ErrFormat, "store_id 与已有库不一致")
		}
		return header, nil
	}
	segments, err := listSegments(walDir)
	if err != nil {
		return header, err
	}
	if len(segments) > 0 {
		return header, errf(ErrCorrupt, "数据文件缺失但 WAL 段存在, 拒绝建库")
	}
	identifier := [StoreIDSize]byte{}
	if storeID != nil {
		identifier = *storeID
	} else if _, err := randRead(identifier[:]); err != nil {
		return header, err
	}
	header = Page0Header{
		PageSize: config.PageSize, PageCount: 1, Generation: 1,
		SegmentSize: config.SegmentSize, StoreID: identifier,
	}
	raw, _ := encodePage0(header)
	buf := make([]byte, config.PageSize)
	copy(buf, raw)
	if err := osWriteFile(dataPath, buf, 0o644); err != nil {
		return header, err
	}
	file, err := osOpenFile(dataPath, os.O_RDWR, 0o644)
	if err != nil {
		return header, err
	}
	err = fileSync(file)
	fileClose(file)
	if err != nil {
		return header, err
	}
	return header, syncDirectory(filepath.Dir(dataPath))
}

func replayRecord(pageCache *pager, record WalRecord, pageSize uint32) error {
	if record.Kind == KindPageDelta {
		pgno, offset, chunk, _ := decodeDelta(record.Payload, pageSize)
		return pageCache.replayPatch(pgno, offset, chunk)
	}
	pgno := binary.LittleEndian.Uint32(record.Payload[:4])
	return pageCache.replayWrite(pgno, record.Payload[8:])
}

func diffSpan(base, page []byte) (uint32, []byte) {
	start := 0
	for start < len(page) && base[start] == page[start] {
		start++
	}
	if start == len(page) {
		return 0, nil
	}
	end := len(page) - 1
	for base[end] == page[end] {
		end--
	}
	return uint32(start), page[start : end+1]
}

func appendFullPage(log *walLog, pgno uint32, page []byte, prev, batchStart uint64, pageSize uint32) (uint64, error) {
	payload := make([]byte, 8+int(pageSize))
	binary.LittleEndian.PutUint32(payload[:4], pgno)
	copy(payload[8:], page)
	return log.append(KindPage, prev, batchStart, payload)
}

func uint32LE(value uint32) []byte {
	buf := make([]byte, 4)
	binary.LittleEndian.PutUint32(buf, value)
	return buf
}
