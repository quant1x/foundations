// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package wal

import (
	"bytes"
	"encoding/binary"
	"errors"
	"io"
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
	crcPath           string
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
	checkpointMu      sync.Mutex
	syncCond          *sync.Cond
	syncing           bool
	syncErr           error
	syncs             uint64
	debugCrashAt      string
	fileLock          *FileLock
	flushStop         chan struct{}
	flushDone         chan struct{}
	flushErr          error
	checkpointErr     error
}

// Open 打开或建库；storeID 为 nil 时自动生成。
func Open(path string, config StoreConfig, storeID *[StoreIDSize]byte) (*PageStore, error) {
	return open(path, config, storeID, "")
}

// OpenWithCrash 打开或建库，并启用测试崩溃注入点。
func OpenWithCrash(path string, config StoreConfig, storeID *[StoreIDSize]byte, stage string) (*PageStore, error) {
	return open(path, config, storeID, stage)
}

func open(path string, config StoreConfig, storeID *[StoreIDSize]byte, stage string) (*PageStore, error) {
	if err := config.validate(); err != nil {
		return nil, err
	}
	if err := osMkdirAll(path, 0o755); err != nil {
		return nil, err
	}
	store := &PageStore{root: path, dataPath: filepath.Join(path, "store.data"), crcPath: filepath.Join(path, "store.crc"), walDir: filepath.Join(path, "wal"), config: config, images: make(map[uint32][]byte), debugCrashAt: stage}
	store.syncCond = sync.NewCond(&store.mu)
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
		redo = checkpointRedo(checkpoint.Payload)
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
	lock, err := AcquireLock(filepath.Join(path, "store.lock"), false, false)
	if err != nil {
		_ = pageCache.close()
		_ = log.close()
		return nil, err
	}
	store.fileLock = lock
	if config.FlushIntervalMS > 0 || config.AutoCheckpointBytes != nil {
		store.flushStop = make(chan struct{})
		store.flushDone = make(chan struct{})
		interval := config.FlushIntervalMS
		if interval <= 0 {
			interval = 100
		}
		go store.flushLoop(time.Duration(interval) * time.Millisecond)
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

// Begin 开始一个写事务；同一时刻只允许一个未提交事务。
//
// 提交者在等待 WAL 落盘期间已经释放事务位，所以另一个 goroutine 可以开始下一个事务；
// 两者的提交仍按 WAL 追加顺序串行。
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
	s.checkpointMu.Lock()
	defer s.checkpointMu.Unlock()
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.flushErr != nil {
		return CheckpointStats{}, s.flushErr
	}
	for s.syncing {
		s.syncCond.Wait()
	}
	return s.checkpointLocked(0)
}

func (s *PageStore) checkpointLocked(recycleLimit int) (CheckpointStats, error) {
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
	if err := s.maybeCrash("after_data_flush"); err != nil {
		return stats, err
	}
	redoLSN := s.log.nextLSN + uint64(align(RecordHeaderSize+CheckpointPayloadSize))
	checkpointLSN, err := s.log.append(KindCheckpoint, s.lastRecordLSN, 0, encodeCheckpointPayload(redoLSN, s.pageCount))
	if err != nil {
		return stats, err
	}
	if err := s.log.sync(); err != nil {
		return stats, err
	}
	if err := s.maybeCrash("after_checkpoint_record"); err != nil {
		return stats, err
	}
	s.images = make(map[uint32][]byte)
	s.lastRecordLSN = checkpointLSN
	s.lastCheckpointLSN = checkpointLSN
	removed, err := s.log.recycleLimited(segmentOf(redoLSN, s.config.SegmentSize), recycleLimit)
	if err != nil {
		return stats, err
	}
	return CheckpointStats{PagesWritten: pages, RedoLSN: redoLSN, SegmentsRemoved: removed}, nil
}

// Close 关闭文件。
func (s *PageStore) Close() error {
	if s.flushStop != nil {
		close(s.flushStop)
		<-s.flushDone
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	for s.syncing {
		s.syncCond.Wait()
	}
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
	if lockErr := s.fileLock.Release(); err == nil {
		err = lockErr
	}
	s.fileLock = nil
	return err
}

func (s *PageStore) maybeCrash(stage string) error {
	if s.debugCrashAt == stage {
		return errf(ErrInjected, "注入崩溃: %s", stage)
	}
	return nil
}

// awaitDurable 等待 commitLSN 落盘; 并发提交共享同一次 fsync。
func (s *PageStore) awaitDurable(commitLSN uint64) error {
	if !s.config.Sync {
		return nil
	}
	for {
		s.mu.Lock()
		if s.log.durableLSN >= commitLSN {
			s.mu.Unlock()
			return nil
		}
		if s.syncErr != nil {
			err := s.syncErr
			s.mu.Unlock()
			return err
		}
		if s.syncing {
			s.syncCond.Wait()
			s.mu.Unlock()
			continue
		}
		s.syncing = true
		target := s.log.nextLSN
		handle, err := s.log.syncHandle()
		s.mu.Unlock()
		if err != nil {
			s.mu.Lock()
			s.syncErr = err
			s.syncing = false
			s.syncCond.Broadcast()
			s.mu.Unlock()
			return err
		}
		err = fileSync(handle)
		_ = fileClose(handle)
		s.mu.Lock()
		if err != nil {
			s.syncErr = err
			s.syncing = false
			s.syncCond.Broadcast()
			s.mu.Unlock()
			return err
		}
		s.log.markDurable(target)
		s.syncs++
		s.syncing = false
		s.syncCond.Broadcast()
		s.mu.Unlock()
	}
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
			if s.config.FlushIntervalMS > 0 {
				if _, err := s.pager.flush(s.log, false); err != nil {
					s.flushErr = err
					s.mu.Unlock()
					return
				}
			}
			due := s.checkpointDueLocked()
			s.mu.Unlock()
			if !due {
				continue
			}
			s.checkpointMu.Lock()
			err := s.backgroundCheckpointTwoPhase(4)
			s.checkpointMu.Unlock()
			if err != nil {
				s.mu.Lock()
				s.checkpointErr = err
				s.mu.Unlock()
				return
			}
		}
	}
}

func (s *PageStore) checkpointDueLocked() bool {
	if s.txOpen || s.syncing || s.config.AutoCheckpointBytes == nil {
		return false
	}
	keep := segmentOf(s.lastCheckpointLSN, s.config.SegmentSize)
	backlog := s.log.oldestLSN() < keep*s.config.SegmentSize
	return s.log.nextLSN-s.lastCheckpointLSN >= *s.config.AutoCheckpointBytes || backlog
}

// backgroundCheckpointTwoPhase 锁内取快照, 锁外刷盘, 再锁内写记录与回收。
func (s *PageStore) backgroundCheckpointTwoPhase(recycleLimit int) error {
	s.mu.Lock()
	if s.txOpen || s.syncing {
		s.mu.Unlock()
		return nil
	}
	if s.flushErr != nil {
		err := s.flushErr
		s.mu.Unlock()
		return err
	}
	if err := s.log.sync(); err != nil {
		s.mu.Unlock()
		return err
	}
	targetLSN := s.log.nextLSN
	pageCount := s.pageCount
	snapshot := s.pager.snapshotDirty()
	s.mu.Unlock()

	if err := writeSnapshotPages(s.dataPath, s.crcPath, snapshot, s.config.PageSize); err != nil {
		return err
	}

	s.mu.Lock()
	lastRecord := s.lastRecordLSN
	checkpointLSN, err := s.log.append(KindCheckpoint, lastRecord, 0, encodeCheckpointPayload(targetLSN, pageCount))
	if err != nil {
		s.mu.Unlock()
		return err
	}
	if err := s.log.sync(); err != nil {
		s.mu.Unlock()
		return err
	}
	s.images = make(map[uint32][]byte)
	s.lastRecordLSN = checkpointLSN
	s.lastCheckpointLSN = checkpointLSN
	_, err = s.log.recycleLimited(segmentOf(targetLSN, s.config.SegmentSize), recycleLimit)
	s.mu.Unlock()
	return err
}

func writeSnapshotPages(dataPath, crcPath string, pages []pageSnapshot, pageSize uint32) error {
	data, err := osOpenFile(dataPath, os.O_WRONLY, 0o644)
	if err != nil {
		return err
	}
	defer func() { _ = fileClose(data) }()
	crcFile, err := osOpenFile(crcPath, os.O_WRONLY, 0o644)
	if err != nil {
		return err
	}
	defer func() { _ = fileClose(crcFile) }()
	for _, page := range pages {
		_, dataErr := fileWriteAt(data, page.data, int64(page.pgno)*int64(pageSize))
		_, crcErr := fileWriteAt(crcFile, uint32LE(crc32c(page.data)), int64(page.pgno)*4)
		if err := errors.Join(dataErr, crcErr); err != nil {
			return err
		}
	}
	return errors.Join(fileSync(data), fileSync(crcFile))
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

// Commit 提交事务: 追加 WAL 后释放事务位, 等本批落盘后返回。
func (t *PageTx) Commit() (uint64, error) {
	commitLSN, wrote, err := t.commitAppend()
	if err != nil || !wrote {
		return commitLSN, err
	}
	if err := t.store.awaitDurable(commitLSN); err != nil {
		return 0, err
	}
	if err := t.store.maybeCrash("after_wal_sync"); err != nil {
		return 0, err
	}
	if err := t.store.maybeCrash("after_pool_apply"); err != nil {
		return 0, err
	}
	return commitLSN, nil
}

func (t *PageTx) commitAppend() (uint64, bool, error) {
	store := t.store
	store.mu.Lock()
	defer store.mu.Unlock()
	if t.done {
		return 0, false, errf(ErrState, "事务已结束")
	}
	if store.syncErr != nil {
		return 0, false, store.syncErr
	}
	if store.checkpointErr != nil {
		return 0, false, store.checkpointErr
	}
	if store.flushErr != nil {
		return 0, false, store.flushErr
	}
	var changed []uint32
	for pgno, data := range t.copies {
		if t.newPages[pgno] {
			changed = append(changed, pgno)
			continue
		}
		base, err := store.pager.read(store.log, pgno)
		if err != nil {
			return 0, false, err
		}
		if !bytes.Equal(data, base) {
			changed = append(changed, pgno)
		}
	}
	sortUint32(changed)
	pageCount := t.pageCountLocked()
	if len(changed) == 0 {
		t.finishLocked()
		return store.log.nextLSN, false, nil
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
			return 0, false, err
		}
		store.images[pgno] = page
		written++
	}
	if written == 0 {
		t.finishLocked()
		return store.log.nextLSN, false, nil
	}
	commitLSN, err := store.log.append(KindCommit, prev, batchStart, uint32LE(pageCount))
	if err != nil {
		return 0, false, err
	}
	if err := store.maybeCrash("after_wal_append"); err != nil {
		return 0, false, err
	}
	for _, pgno := range changed {
		if err := store.pager.write(store.log, pgno, t.copies[pgno], commitLSN); err != nil {
			return 0, false, err
		}
	}
	if page0, ok := t.copies[0]; ok {
		header, _ := decodePage0(page0)
		store.pageCount = header.PageCount
		store.freePages = header.FreePages
	}
	store.lastRecordLSN = commitLSN
	store.commits++
	t.finishLocked()
	return commitLSN, true, nil
}

func (t *PageTx) finishLocked() {
	t.done = true
	t.store.txOpen = false
	t.store.activeTx = nil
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

// StoreReader 只读视图: 读页 0 与 WAL, 把最后一个 checkpoint 之后的已提交批次重放到内存。
//
// 打开时建立一次快照；Refresh 从自己的 EndLSN 继续扫描，把新提交的批次叠到内存页上。
// 写者独占 store.lock 不影响本类型: 数据文件只会被刷脏写到脏页, 而有 WAL 记录的页在重放里
// 会被整页镜像或增量覆盖。
type StoreReader struct {
	dataPath  string
	walDir    string
	crcPath   string
	header    Page0Header
	pages     map[uint32][]byte
	pageCount uint32
	endLSN    uint64
}

// OpenReader 打开库目录建立只读视图。
func OpenReader(path string) (*StoreReader, error) {
	reader := &StoreReader{
		dataPath: filepath.Join(path, "store.data"),
		walDir:   filepath.Join(path, "wal"),
		crcPath:  filepath.Join(path, "store.crc"),
		pages:    make(map[uint32][]byte),
	}
	if _, err := reader.reload(); err != nil {
		return nil, err
	}
	return reader, nil
}

// EndLSN 返回已重放到的提交末尾 LSN；没有已提交批次时等于重放起点。
func (r *StoreReader) EndLSN() uint64 { return r.endLSN }

// Refresh 追到当前 WAL 可见的末尾，返回本次重放的记录数。
//
// WAL 段已被 checkpoint 回收时从数据文件与最新 checkpoint 重新建立快照。
func (r *StoreReader) Refresh() (int, error) {
	scan, err := r.scan(r.endLSN)
	if errors.Is(err, ErrPurged) {
		return r.reload()
	}
	if err != nil {
		return 0, err
	}
	return r.apply(scan, r.endLSN)
}

// WaitForLSN 轮询到 EndLSN() >= lsn；timeout 为 0 表示一直等。
func (r *StoreReader) WaitForLSN(lsn uint64, timeout time.Duration) (bool, error) {
	if r.endLSN >= lsn {
		return true, nil
	}
	var deadline time.Time
	if timeout > 0 {
		deadline = time.Now().Add(timeout)
	}
	for {
		if _, err := r.Refresh(); err != nil {
			return false, err
		}
		if r.endLSN >= lsn {
			return true, nil
		}
		if !deadline.IsZero() && !time.Now().Before(deadline) {
			return false, nil
		}
		time.Sleep(10 * time.Millisecond)
	}
}

// PageCount 返回已提交的页数(含页 0), 跟随重放后的页 0。
func (r *StoreReader) PageCount() uint32 { return r.pageCount }

// Get 读取一页的已提交内容。
func (r *StoreReader) Get(pgno uint32) ([]byte, error) {
	if pgno < 1 || pgno >= r.pageCount {
		return nil, errf(ErrCorrupt, "页号 %d 越界: 当前页数 %d", pgno, r.pageCount)
	}
	if page, ok := r.pages[pgno]; ok {
		out := make([]byte, len(page))
		copy(out, page)
		return out, nil
	}
	return r.readFile(pgno)
}

// Close 释放重放页; 只读视图没有文件句柄要关。
func (r *StoreReader) Close() { r.pages = nil }

func (r *StoreReader) reload() (int, error) {
	file, err := osOpen(r.dataPath)
	if err != nil {
		return 0, err
	}
	head := make([]byte, Page0HeaderSize)
	count, readErr := fileReadAt(file, head, 0)
	_ = fileClose(file)
	if readErr != nil && !errors.Is(readErr, io.EOF) {
		return 0, readErr
	}
	header, err := decodePage0(head[:count])
	if err != nil {
		return 0, err
	}
	info, err := osStat(r.dataPath)
	if err != nil {
		return 0, err
	}
	if info.Size() < int64(header.PageSize) {
		return 0, errf(ErrCorrupt, "数据文件只有 %d 字节, 不足一页", info.Size())
	}
	r.header = header
	r.pages = make(map[uint32][]byte)
	r.pageCount = header.PageCount
	scan, err := r.scan(0)
	if err != nil {
		return 0, err
	}
	redo := uint64(0)
	if checkpoint, ok := scan.LastCheckpoint(); ok {
		redo = checkpointRedo(checkpoint.Payload)
	}
	r.endLSN = redo
	return r.apply(scan, redo)
}

func (r *StoreReader) scan(fromLSN uint64) (WalScan, error) {
	scanner, _ := NewWalReader(r.walDir, r.header.PageSize, r.header.SegmentSize, r.header.StoreID)
	return scanner.Scan(fromLSN)
}

func (r *StoreReader) readFile(pgno uint32) ([]byte, error) {
	file, err := osOpen(r.dataPath)
	if err != nil {
		return nil, err
	}
	defer func() { _ = fileClose(file) }()
	data := make([]byte, r.header.PageSize)
	count, readErr := fileReadAt(file, data, int64(pgno)*int64(r.header.PageSize))
	if readErr != nil && !errors.Is(readErr, io.EOF) {
		return nil, readErr
	}
	if count != len(data) {
		return nil, errf(ErrCorrupt, "数据文件缺页 %d: 只读到 %d 字节", pgno, count)
	}
	crcFile, crcErr := osOpen(r.crcPath)
	if crcErr != nil {
		return nil, errf(ErrCorrupt, "页 %d 缺少校验表: %v", pgno, crcErr)
	}
	raw := make([]byte, 4)
	crcCount, crcReadErr := fileReadAt(crcFile, raw, int64(pgno)*4)
	_ = fileClose(crcFile)
	if crcReadErr != nil && !errors.Is(crcReadErr, io.EOF) {
		return nil, crcReadErr
	}
	if crcCount != 4 {
		return nil, errf(ErrCorrupt, "页 %d 缺少校验值", pgno)
	}
	if crc32c(data) != binary.LittleEndian.Uint32(raw) {
		return nil, errf(ErrCorrupt, "页 %d CRC 不符", pgno)
	}
	return data, nil
}

func (r *StoreReader) apply(scan WalScan, fromLSN uint64) (int, error) {
	applied := 0
	for _, batch := range scan.Batches {
		if batch.EndLSN <= fromLSN {
			continue
		}
		for _, record := range batch.Records {
			if record.Kind == KindPageDelta {
				// 扫描阶段已经校验过增量载荷, 这里不会再失败。
				pgno, offset, chunk, _ := decodeDelta(record.Payload, r.header.PageSize)
				page, ok := r.pages[pgno]
				if !ok {
					loaded, err := r.readFile(pgno)
					if err != nil {
						return 0, err
					}
					page = loaded
				}
				patched := make([]byte, len(page))
				copy(patched, page)
				copy(patched[offset:], chunk)
				r.pages[pgno] = patched
			} else {
				pgno := binary.LittleEndian.Uint32(record.Payload[0:4])
				page := make([]byte, len(record.Payload)-8)
				copy(page, record.Payload[8:])
				r.pages[pgno] = page
			}
			applied++
		}
		r.endLSN = batch.EndLSN
	}
	if page0, ok := r.pages[0]; ok {
		header, _ := decodePage0(page0)
		r.pageCount = header.PageCount
	}
	return applied, nil
}
