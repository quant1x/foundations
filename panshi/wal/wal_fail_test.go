// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package wal

import (
	"errors"
	"os"
	"path/filepath"
	"testing"
)

var errBoom = errors.New("boom")

func breakMkdirAll(t *testing.T) {
	old := osMkdirAll
	osMkdirAll = func(string, os.FileMode) error { return errBoom }
	t.Cleanup(func() { osMkdirAll = old })
}

func breakOpen(t *testing.T) {
	old := osOpen
	osOpen = func(string) (*os.File, error) { return nil, errBoom }
	t.Cleanup(func() { osOpen = old })
}

func breakOpenFile(t *testing.T) {
	old := osOpenFile
	osOpenFile = func(string, int, os.FileMode) (*os.File, error) { return nil, errBoom }
	t.Cleanup(func() { osOpenFile = old })
}

func breakReadFile(t *testing.T) {
	old := osReadFile
	osReadFile = func(string) ([]byte, error) { return nil, errBoom }
	t.Cleanup(func() { osReadFile = old })
}

func breakWriteFile(t *testing.T) {
	old := osWriteFile
	osWriteFile = func(string, []byte, os.FileMode) error { return errBoom }
	t.Cleanup(func() { osWriteFile = old })
}

func breakRemove(t *testing.T) {
	old := osRemove
	osRemove = func(string) error { return errBoom }
	t.Cleanup(func() { osRemove = old })
}

func breakStat(t *testing.T) {
	old := osStat
	osStat = func(string) (os.FileInfo, error) { return nil, errBoom }
	t.Cleanup(func() { osStat = old })
}

func breakReadDir(t *testing.T) {
	old := osReadDir
	osReadDir = func(string) ([]os.DirEntry, error) { return nil, errBoom }
	t.Cleanup(func() { osReadDir = old })
}

func breakFileRead(t *testing.T) {
	old := fileRead
	fileRead = func(*os.File, []byte) (int, error) { return 0, errBoom }
	t.Cleanup(func() { fileRead = old })
}

func breakFileReadAt(t *testing.T) {
	old := fileReadAt
	fileReadAt = func(*os.File, []byte, int64) (int, error) { return 0, errBoom }
	t.Cleanup(func() { fileReadAt = old })
}

func breakFileWrite(t *testing.T) {
	old := fileWrite
	fileWrite = func(*os.File, []byte) (int, error) { return 0, errBoom }
	t.Cleanup(func() { fileWrite = old })
}

func breakFileWriteAt(t *testing.T) {
	old := fileWriteAt
	fileWriteAt = func(*os.File, []byte, int64) (int, error) { return 0, errBoom }
	t.Cleanup(func() { fileWriteAt = old })
}

func breakFileSync(t *testing.T) {
	old := fileSync
	fileSync = func(*os.File) error { return errBoom }
	t.Cleanup(func() { fileSync = old })
}

func breakFileTruncate(t *testing.T) {
	old := fileTruncate
	fileTruncate = func(*os.File, int64) error { return errBoom }
	t.Cleanup(func() { fileTruncate = old })
}

func breakFileStat(t *testing.T) {
	old := fileStat
	fileStat = func(*os.File) (os.FileInfo, error) { return nil, errBoom }
	t.Cleanup(func() { fileStat = old })
}

func breakFileClose(t *testing.T) {
	old := fileClose
	fileClose = func(*os.File) error { return errBoom }
	t.Cleanup(func() { fileClose = old })
}

func breakRand(t *testing.T) {
	old := randRead
	randRead = func([]byte) (int, error) { return 0, errBoom }
	t.Cleanup(func() { randRead = old })
}

func TestFailOpenPaths(t *testing.T) {
	breakMkdirAll(t)
	if _, err := Open(workspace(t, "fail-mkdir"), testConfig(), nil); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
	if _, err := openWalLog(filepath.Join(workspace(t, "fail-log-mkdir"), "wal"), 512, 1<<20, [StoreIDSize]byte{}, 1); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
}

func TestFailReadDir(t *testing.T) {
	root := workspace(t, "fail-readdir")
	log := mustOpenLog(t, root)
	log.close()
	breakReadDir(t)
	if _, err := listSegments(filepath.Join(root, "wal")); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
	if _, err := Open(root, testConfig(), nil); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
}

func TestFailOpenFile(t *testing.T) {
	root := workspace(t, "fail-openfile")
	breakOpenFile(t)
	if _, err := Open(root, testConfig(), nil); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
}

func TestFailCreateSegmentWrite(t *testing.T) {
	root := workspace(t, "fail-write")
	breakFileWrite(t)
	if err := os.MkdirAll(filepath.Join(root, "wal"), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := createSegment(filepath.Join(root, "wal"), 0, 512, 1<<20, [StoreIDSize]byte{}, 1); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
}

func TestFailSync(t *testing.T) {
	root := workspace(t, "fail-sync")
	log := mustOpenLog(t, root)
	breakFileSync(t)
	if err := log.sync(); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
	if _, err := log.append(KindPage, 0, 0, make([]byte, 1<<20-96)); err != nil {
		t.Fatal(err)
	}
	if _, err := log.append(KindPage, 0, 0, []byte{1}); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
}

func TestFailClosePaths(t *testing.T) {
	root := workspace(t, "fail-close")
	log := mustOpenLog(t, root)
	breakFileClose(t)
	if err := log.close(); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
	log.file = nil
	if err := log.close(); err != nil {
		t.Fatal(err)
	}
}

func TestFailTruncate(t *testing.T) {
	root := workspace(t, "fail-truncate")
	log := mustOpenLog(t, root)
	if _, err := log.append(KindPage, 0, 0, make([]byte, 64)); err != nil {
		t.Fatal(err)
	}
	breakFileTruncate(t)
	if err := log.resume(64); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
}

func TestFailRemove(t *testing.T) {
	root := workspace(t, "fail-remove")
	log := mustOpenLog(t, root)
	if _, err := log.append(KindPage, 0, 0, make([]byte, 1<<20-96)); err != nil {
		t.Fatal(err)
	}
	if _, err := log.append(KindPage, 0, 0, []byte{1}); err != nil {
		t.Fatal(err)
	}
	if err := log.close(); err != nil {
		t.Fatal(err)
	}
	breakRemove(t)
	if _, err := log.recycle(1); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
	if err := log.resume(64); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
}

func TestFailReaderReadFile(t *testing.T) {
	walDir := emptyWAL(t, "fail-reader")
	breakReadFile(t)
	if _, err := readerScan(t, walDir, 0, [StoreIDSize]byte{}); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
}

func TestFailDataRead(t *testing.T) {
	root := workspace(t, "fail-dataread")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	store.Close()
	breakOpen(t)
	if _, err := Open(root, testConfig(), nil); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
}

func TestFailDataReadBody(t *testing.T) {
	root := workspace(t, "fail-databody")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	store.Close()
	breakFileRead(t)
	if _, err := Open(root, testConfig(), nil); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
}

func TestFailDataWrite(t *testing.T) {
	root := workspace(t, "fail-datawrite")
	breakWriteFile(t)
	if _, err := Open(root, testConfig(), nil); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
}

func TestFailRandomID(t *testing.T) {
	root := workspace(t, "fail-rand")
	breakRand(t)
	if _, err := Open(root, testConfig(), nil); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
}

func TestFailPagerOpen(t *testing.T) {
	root := workspace(t, "fail-pager-open")
	breakOpenFile(t)
	if _, err := openPager(filepath.Join(root, "missing"), 512, 1<<20); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
}

func TestFailPagerReadAt(t *testing.T) {
	root := workspace(t, "fail-pager-readat")
	dataPath := filepath.Join(root, "store.data")
	if err := os.WriteFile(dataPath, make([]byte, 512), 0o644); err != nil {
		t.Fatal(err)
	}
	log := mustOpenLog(t, root)
	p, err := openPager(dataPath, 512, 1<<20)
	if err != nil {
		t.Fatal(err)
	}
	breakFileReadAt(t)
	if _, err := p.read(log, 0); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
	p.close()
	log.close()
}

func TestFailPagerWriteAt(t *testing.T) {
	root := workspace(t, "fail-pager-writeat")
	dataPath := filepath.Join(root, "store.data")
	if err := os.WriteFile(dataPath, make([]byte, 512), 0o644); err != nil {
		t.Fatal(err)
	}
	log := mustOpenLog(t, root)
	p, err := openPager(dataPath, 512, 1<<20)
	if err != nil {
		t.Fatal(err)
	}
	if err := p.write(log, 0, make([]byte, 512), 0); err != nil {
		t.Fatal(err)
	}
	breakFileWriteAt(t)
	if _, err := p.flush(log, false); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
	p.close()
	log.close()
}

func TestFailPagerSync(t *testing.T) {
	root := workspace(t, "fail-pager-sync")
	dataPath := filepath.Join(root, "store.data")
	if err := os.WriteFile(dataPath, make([]byte, 512), 0o644); err != nil {
		t.Fatal(err)
	}
	log := mustOpenLog(t, root)
	p, err := openPager(dataPath, 512, 1<<20)
	if err != nil {
		t.Fatal(err)
	}
	breakFileSync(t)
	if _, err := p.flush(log, true); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
	p.close()
	log.close()
}

func TestFailCommitWrite(t *testing.T) {
	root := workspace(t, "fail-commit")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	tx, _ := store.Begin()
	if _, err := tx.Allocate(); err != nil {
		t.Fatal(err)
	}
	breakFileWriteAt(t)
	if _, err := tx.Commit(); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
}

func TestFailCheckpoint(t *testing.T) {
	root := workspace(t, "fail-checkpoint")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	breakFileWriteAt(t)
	if _, err := store.Checkpoint(); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
}

func TestFailResumeCreate(t *testing.T) {
	root := workspace(t, "fail-resume-create")
	log := mustOpenLog(t, root)
	breakOpenFile(t)
	if err := log.resume(1 << 20); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
}

func TestFailOpenStat(t *testing.T) {
	root := workspace(t, "fail-stat")
	store, err := Open(root, testConfig(), nil)
	if err != nil {
		t.Fatal(err)
	}
	store.Close()
	breakStat(t)
	if _, err := Open(root, testConfig(), nil); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
}

func TestFailLogStat(t *testing.T) {
	root := workspace(t, "fail-logstat")
	log := mustOpenLog(t, root)
	log.close()
	breakFileStat(t)
	if _, err := openWalLog(filepath.Join(root, "wal"), 512, 1<<20, [StoreIDSize]byte{}, 1); !errors.Is(err, errBoom) {
		t.Fatal(err)
	}
}
