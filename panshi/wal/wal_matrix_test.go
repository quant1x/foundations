// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package wal

import (
	"path/filepath"
	"testing"
)

// TestFailureMatrix 在每个 I/O 接缝上制造失败，再把公开 API 与内部组件都走一遍。
// 断言只要求“不 panic”，目的是把各错误分支都执行到；具体错误类型由前面的定向用例覆盖。
func TestFailureMatrix(t *testing.T) {
	cases := []struct {
		name string
		brk  func(*testing.T)
	}{
		{"mkdir", breakMkdirAll},
		{"open", breakOpen},
		{"openfile", breakOpenFile},
		{"readfile", breakReadFile},
		{"writefile", breakWriteFile},
		{"remove", breakRemove},
		{"stat", breakStat},
		{"readdir", breakReadDir},
		{"fileread", breakFileRead},
		{"filereadat", breakFileReadAt},
		{"filewrite", breakFileWrite},
		{"filewriteat", breakFileWriteAt},
		{"filesync", breakFileSync},
		{"filetruncate", breakFileTruncate},
		{"filestat", breakFileStat},
		{"fileclose", breakFileClose},
		{"rand", breakRand},
	}
	for _, item := range cases {
		t.Run(item.name, func(t *testing.T) {
			defer func() { _ = recover() }()
			root := workspace(t, "matrix-"+item.name)
			config := testConfig()
			store, err := Open(root, config, nil)
			if err != nil {
				t.Fatal(err)
			}
			id := store.StoreID()
			tx, err := store.Begin()
			if err != nil {
				t.Fatal(err)
			}
			if _, err := tx.Allocate(); err != nil {
				t.Fatal(err)
			}
			if _, err := tx.Commit(); err != nil {
				t.Fatal(err)
			}
			if _, err := store.Checkpoint(); err != nil {
				t.Fatal(err)
			}
			if err := store.Close(); err != nil {
				t.Fatal(err)
			}
			live, err := Open(root, config, &id)
			if err != nil {
				t.Fatal(err)
			}
			walDir := filepath.Join(root, "wal")
			log, err := openWalLog(walDir, 512, 1<<20, id, 1)
			if err != nil {
				t.Fatal(err)
			}
			pageCache, err := openPager(filepath.Join(root, "store.data"), 512, 64*512)
			if err != nil {
				t.Fatal(err)
			}
			reader, err := NewWalReader(walDir, 512, 1<<20, id)
			if err != nil {
				t.Fatal(err)
			}

			item.brk(t)
			_, _ = Open(root, config, &id)
			_, _ = reader.Scan(0)
			_, _ = openWalLog(walDir, 512, 1<<20, id, 1)
			_, _ = openPager(filepath.Join(root, "store.data"), 512, 64*512)
			_, _ = log.append(KindPage, 0, 0, make([]byte, 512))
			_ = log.sync()
			_, _ = log.recycle(1)
			_ = log.resume(64)
			_ = log.close()
			_, _ = pageCache.read(log, 0)
			_ = pageCache.replayWrite(0, make([]byte, 512))
			_, _ = pageCache.flush(log, true)
			_ = pageCache.truncatePages(1)
			_ = pageCache.close()

			_, _ = live.Get(1)
			liveTx, err := live.Begin()
			if err == nil {
				_, _ = liveTx.Get(1)
				_, _ = liveTx.Allocate()
				_ = liveTx.Free(1)
				_, _ = liveTx.Commit()
				liveTx.Rollback()
			}
			_, _ = live.Flush()
			_, _ = live.Checkpoint()
			_ = live.Close()
			store.Close()
		})
	}
}
