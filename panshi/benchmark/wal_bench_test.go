// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! WAL 提交基准: 固定页数/批次的提交吞吐、`fsync` 成本与页大小影响。
//!
//! 运行: `go test -run=NONE -bench=. ./panshi/benchmark/`
//! 每个场景新建临时库; 结果只在本机同一天内可比。

package benchmark

import (
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"runtime"
	"sync"
	"testing"
	"time"

	wal "codeberg.org/quant1x/foundations/panshi/wal"
)

const (
	segmentSize     = 16 << 20
	poolBytes       = 64 << 20
	pagesPerCommit  = 8
	commitsPerRound = 64
	groupThreads    = 4
)

func testConfig(pageSize uint32, syncMode bool) wal.StoreConfig {
	return wal.StoreConfig{
		PageSize:            pageSize,
		SegmentSize:         segmentSize,
		PoolBytes:           poolBytes,
		AutoCheckpointBytes: nil,
		Sync:                syncMode,
	}
}

func fillPages(b *testing.B, store *wal.PageStore, count int) []uint32 {
	b.Helper()
	tx, err := store.Begin()
	if err != nil {
		b.Fatal(err)
	}
	pages := make([]uint32, count)
	for index := range pages {
		pages[index], err = tx.Allocate()
		if err != nil {
			b.Fatal(err)
		}
	}
	for index, page := range pages {
		data, err := tx.Get(page)
		if err != nil {
			b.Fatal(err)
		}
		data[0] = byte(index)
	}
	if _, err := tx.Commit(); err != nil {
		b.Fatal(err)
	}
	return pages
}

func commitRound(store *wal.PageStore, pages []uint32, round int) error {
	var tx *wal.PageTx
	for {
		var err error
		tx, err = store.Begin()
		if err == nil {
			break
		}
		if !errors.Is(err, wal.ErrState) {
			return err
		}
		runtime.Gosched()
	}
	for index, page := range pages {
		data, err := tx.Get(page)
		if err != nil {
			return err
		}
		data[0] = byte(round + index)
	}
	_, err := tx.Commit()
	return err
}

func runCommit(b *testing.B, pageSize uint32, syncMode bool) {
	store, err := wal.Open(b.TempDir(), testConfig(pageSize, syncMode), nil)
	if err != nil {
		b.Fatal(err)
	}
	defer func() { _ = store.Close() }()
	pages := fillPages(b, store, pagesPerCommit)
	b.ResetTimer()
	for round := 0; round < b.N; round++ {
		if err := commitRound(store, pages, round); err != nil {
			b.Fatal(err)
		}
	}
	total := b.N
	elapsed := b.Elapsed().Seconds()
	b.ReportMetric(float64(total)/elapsed, "commits/s")
	b.ReportMetric(elapsed*1000/float64(total), "ms/commit")
}

func runGroup(b *testing.B, threads int) {
	store, err := wal.Open(b.TempDir(), testConfig(4096, true), nil)
	if err != nil {
		b.Fatal(err)
	}
	defer func() { _ = store.Close() }()
	pages := fillPages(b, store, threads*pagesPerCommit)
	b.ResetTimer()
	var wait sync.WaitGroup
	errs := make(chan error, threads)
	for thread := 0; thread < threads; thread++ {
		wait.Add(1)
		go func(index int) {
			defer wait.Done()
			slice := pages[index*pagesPerCommit : (index+1)*pagesPerCommit]
			for round := 0; round < b.N; round++ {
				if err := commitRound(store, slice, round); err != nil {
					errs <- err
					return
				}
			}
		}(thread)
	}
	wait.Wait()
	close(errs)
	for err := range errs {
		if err != nil {
			b.Fatal(err)
		}
	}
	elapsed := b.Elapsed().Seconds()
	total := b.N * threads
	b.ReportMetric(float64(total)/elapsed, "commits/s")
	b.ReportMetric(elapsed*1000/float64(total), "ms/commit")
}

func BenchmarkCommit(b *testing.B) {
	for _, pageSize := range []uint32{512, 4096, 16384} {
		for _, syncMode := range []bool{true, false} {
			b.Run(fmt.Sprintf("page=%d/sync=%t", pageSize, syncMode), func(b *testing.B) {
				runCommit(b, pageSize, syncMode)
			})
		}
	}
}

func BenchmarkCheckpoint(b *testing.B) {
	const pages = 256
	for _, pageSize := range []uint32{4096, 16384} {
		b.Run(fmt.Sprintf("page=%d", pageSize), func(b *testing.B) {
			cfg := testConfig(pageSize, true)
			cfg.SegmentSize = 1 << 20
			var elapsed time.Duration
			var written int
			for index := 0; index < b.N; index++ {
				b.StopTimer()
				root := filepath.Join(b.TempDir(), fmt.Sprintf("checkpoint-%d", index))
				store, err := wal.Open(root, cfg, nil)
				if err != nil {
					b.Fatal(err)
				}
				tx, err := store.Begin()
				if err != nil {
					b.Fatal(err)
				}
				for pageIndex := 0; pageIndex < pages; pageIndex++ {
					page, err := tx.Allocate()
					if err != nil {
						b.Fatal(err)
					}
					data, err := tx.Get(page)
					if err != nil {
						b.Fatal(err)
					}
					data[0] = byte(pageIndex)
				}
				if _, err := tx.Commit(); err != nil {
					b.Fatal(err)
				}
				b.StartTimer()
				start := time.Now()
				stats, err := store.Checkpoint()
				elapsed += time.Since(start)
				if err != nil {
					b.Fatal(err)
				}
				written = stats.PagesWritten
				b.StopTimer()
				if err := store.Close(); err != nil {
					b.Fatal(err)
				}
				if err := os.RemoveAll(root); err != nil {
					b.Fatal(err)
				}
				b.StartTimer()
			}
			b.ReportMetric(float64(elapsed.Microseconds())/1000/float64(b.N), "ms/checkpoint")
			b.ReportMetric(float64(written)*float64(pageSize)*float64(b.N)/elapsed.Seconds()/(1<<20), "MiB/s")
		})
	}
}

func BenchmarkGroupCommit(b *testing.B) {
	b.Run(fmt.Sprintf("threads=%d", groupThreads), func(b *testing.B) {
		runGroup(b, groupThreads)
	})
}
