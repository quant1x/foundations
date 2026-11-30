// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package wal

import (
	"bufio"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strconv"
	"strings"
	"sync"
	"testing"
	"time"
)

// TestCrossProcessReaderStress 让独立进程的只读视图跟随写者。
//
// 子进程通过 WAL_READER_HELPER=1 复用本用例：持续 Refresh 并读页，只允许看到已提交值。
func TestCrossProcessReaderStress(t *testing.T) {
	if os.Getenv("WAL_READER_HELPER") == "1" {
		runReaderProcessHelper(t)
		return
	}
	root := workspace(t, "reader-process-stress")
	cfg := testConfig()
	cfg.PoolBytes = 4096 * 512
	cfg.FlushIntervalMS = 1
	store, err := Open(root, cfg, nil)
	if err != nil {
		t.Fatal(err)
	}
	defer func() { _ = store.Close() }()
	tx, err := store.Begin()
	if err != nil {
		t.Fatal(err)
	}
	pages := make([]uint32, 32)
	for index := range pages {
		if pages[index], err = tx.Allocate(); err != nil {
			t.Fatal(err)
		}
	}
	if _, err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	initial, err := OpenReader(root)
	if err != nil {
		t.Fatal(err)
	}
	initialEnd := initial.EndLSN()
	initial.Close()

	stopPath := filepath.Join(root, "reader.stop")
	cmd, reader := startReaderHelper(t, root, stopPath)
	line, err := reader.ReadString('\n')
	if err != nil || strings.TrimSpace(line) != "ready" {
		_ = cmd.Process.Kill()
		_ = cmd.Wait()
		t.Fatalf("子进程未就绪: %v %q", err, line)
	}

	var wait sync.WaitGroup
	writerErrs := make(chan error, 4)
	for thread := 0; thread < 4; thread++ {
		wait.Add(1)
		go func(index int) {
			defer wait.Done()
			for round := 0; round < 40; round++ {
				var pageTx *PageTx
				for {
					var beginErr error
					pageTx, beginErr = store.Begin()
					if beginErr == nil {
						break
					}
					if !errors.Is(beginErr, ErrState) {
						writerErrs <- beginErr
						return
					}
					runtime.Gosched()
				}
				for _, page := range pages[index*8 : (index+1)*8] {
					data, getErr := pageTx.Get(page)
					if getErr != nil {
						writerErrs <- getErr
						return
					}
					data[0] = byte(index + 1)
					data[1] = byte(round)
				}
				if _, commitErr := pageTx.Commit(); commitErr != nil {
					writerErrs <- commitErr
					return
				}
				time.Sleep(time.Millisecond)
			}
		}(thread)
	}
	wait.Wait()
	close(writerErrs)
	for err := range writerErrs {
		if err != nil {
			t.Fatal(err)
		}
	}

	if err := os.WriteFile(stopPath, []byte("stop"), 0o644); err != nil {
		t.Fatal(err)
	}
	rest, err := reader.ReadString('\n')
	if err != nil {
		t.Fatalf("子进程输出不足: %v", err)
	}
	if err := cmd.Wait(); err != nil {
		t.Fatalf("子进程退出: %v", err)
	}
	fields := strings.Fields(rest)
	if len(fields) != 2 || fields[0] != "done" {
		t.Fatalf("子进程结果 = %q", rest)
	}
	endLSN, err := strconv.ParseUint(fields[1], 10, 64)
	if err != nil || endLSN <= initialEnd {
		t.Fatalf("子进程水位 = %q, 起始 = %d: %v", fields[1], initialEnd, err)
	}

	for _, page := range pages {
		data, getErr := store.Get(page)
		if getErr != nil {
			t.Fatal(getErr)
		}
		if data[0] != byte((page-1)/8+1) || data[1] != 39 {
			t.Fatalf("页 %d 终值 = %v", page, data[:2])
		}
	}
}

func runReaderProcessHelper(t *testing.T) {
	t.Helper()
	root := os.Getenv("WAL_READER_ROOT")
	stopPath := os.Getenv("WAL_READER_STOP")
	view, err := OpenReader(root)
	if err != nil {
		t.Fatal(err)
	}
	defer view.Close()
	fmt.Println("ready")
	last := uint64(0)
	for {
		if _, statErr := os.Stat(stopPath); statErr == nil {
			break
		}
		if _, refreshErr := view.Refresh(); refreshErr != nil {
			t.Fatal(refreshErr)
		}
		current := view.EndLSN()
		if current < last {
			t.Fatalf("水位倒退: %d -> %d", last, current)
		}
		last = current
		for _, page := range []uint32{1, 9, 17, 25} {
			data, getErr := view.Get(page)
			if getErr != nil {
				t.Fatal(getErr)
			}
			if data[0] > 4 {
				t.Fatalf("读者看到未提交值 %d", data[0])
			}
		}
		time.Sleep(2 * time.Millisecond)
	}
	if _, err := view.Refresh(); err != nil {
		t.Fatal(err)
	}
	fmt.Printf("done %d\n", view.EndLSN())
}

func startReaderHelper(t *testing.T, root, stopPath string) (*exec.Cmd, *bufio.Reader) {
	t.Helper()
	cmd := exec.Command(os.Args[0], "-test.run=TestCrossProcessReaderStress")
	cmd.Env = append(os.Environ(),
		"WAL_READER_HELPER=1",
		"WAL_READER_ROOT="+root,
		"WAL_READER_STOP="+stopPath,
	)
	stdout, err := cmd.StdoutPipe()
	if err != nil {
		t.Fatal(err)
	}
	cmd.Stderr = os.Stderr
	if err := cmd.Start(); err != nil {
		t.Fatal(err)
	}
	return cmd, bufio.NewReader(stdout)
}
