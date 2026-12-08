// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! `mpr.csv` 基准的 Go 侧: 同一份语料上与标准库 `encoding/csv` 对比。
//!
//! 运行: `go test -run=NONE -bench=. ./labs/bench/csv/`
//! 迭代次数由 `-bench` 自适应, 其余四侧固定重复次数取中位数; 结果只在本机同一天内可比。
//! `loads_into` 无对应实现, 只测本仓。

package csvbench

import (
	"bytes"
	stdcsv "encoding/csv"
	"os"
	"strings"
	"testing"

	"github.com/quant1x/foundations/mpr/csv"
)

const (
	corpusPath = "corpus.csv"
	wantRows   = 5000
	wantFields = 6
)

func readCorpus(b *testing.B) []byte {
	b.Helper()
	data, err := os.ReadFile(corpusPath)
	if err != nil {
		b.Fatal(err)
	}
	return data
}

func checkShape(b *testing.B, rows csv.Rows) {
	b.Helper()
	if len(rows) != wantRows || len(rows[0]) != wantFields {
		b.Fatalf("语料形状变了: rows=%d fields=%d", len(rows), len(rows[0]))
	}
}

func toCells(rows csv.Rows) csv.CellRows {
	cells := make(csv.CellRows, len(rows))
	for index, row := range rows {
		line := make(csv.CellRow, len(row))
		for column, field := range row {
			line[column] = field
		}
		cells[index] = line
	}
	return cells
}

func report(b *testing.B, scene string, lib string, size int) {
	b.Helper()
	total := b.Elapsed().Seconds()
	b.SetBytes(int64(size))
	b.ReportMetric(float64(size)*float64(b.N)/total/(1<<20), "MiB/s")
	b.ReportMetric(total*1e9/(float64(wantRows)*float64(b.N)), "ns/row")
}

func BenchmarkLoads(b *testing.B) {
	data := readCorpus(b)
	text := string(data)
	rows, err := csv.Loads(text, csv.ReadOptions{})
	if err != nil {
		b.Fatal(err)
	}
	checkShape(b, rows)
	b.ReportAllocs()
	for index := 0; index < b.N; index++ {
		table, err := csv.Loads(text, csv.ReadOptions{})
		if err != nil {
			b.Fatal(err)
		}
		if len(table) != wantRows {
			b.Fatalf("记录数变了: %d", len(table))
		}
	}
	report(b, "loads", "mpr", len(data))
}

func BenchmarkLoadsStdlib(b *testing.B) {
	data := readCorpus(b)
	text := string(data)
	b.ReportAllocs()
	for index := 0; index < b.N; index++ {
		records, err := stdcsv.NewReader(strings.NewReader(text)).ReadAll()
		if err != nil {
			b.Fatal(err)
		}
		if len(records) != wantRows {
			b.Fatalf("记录数变了: %d", len(records))
		}
	}
	report(b, "loads", "csv", len(data))
}

func BenchmarkDumps(b *testing.B) {
	data := readCorpus(b)
	text := string(data)
	rows, err := csv.Loads(text, csv.ReadOptions{})
	if err != nil {
		b.Fatal(err)
	}
	cells := toCells(rows)
	encoded, err := csv.Dumps(cells, csv.WriteOptions{})
	if err != nil {
		b.Fatal(err)
	}
	b.ReportAllocs()
	for index := 0; index < b.N; index++ {
		out, err := csv.Dumps(cells, csv.WriteOptions{})
		if err != nil {
			b.Fatal(err)
		}
		if len(out) != len(encoded) {
			b.Fatalf("输出长度变了: %d", len(out))
		}
	}
	report(b, "dumps", "mpr", len(encoded))
}

func BenchmarkDumpsStdlib(b *testing.B) {
	data := readCorpus(b)
	text := string(data)
	rows, err := csv.Loads(text, csv.ReadOptions{})
	if err != nil {
		b.Fatal(err)
	}
	var buffer bytes.Buffer
	writer := stdcsv.NewWriter(&buffer)
	if err := writer.WriteAll(rows); err != nil {
		b.Fatal(err)
	}
	writer.Flush()
	encoded := buffer.Len()
	b.ReportAllocs()
	for index := 0; index < b.N; index++ {
		buffer.Reset()
		writer := stdcsv.NewWriter(&buffer)
		if err := writer.WriteAll(rows); err != nil {
			b.Fatal(err)
		}
		writer.Flush()
		if buffer.Len() != encoded {
			b.Fatalf("输出长度变了: %d", buffer.Len())
		}
	}
	report(b, "dumps", "csv", encoded)
}

func BenchmarkLoadsInto(b *testing.B) {
	data := readCorpus(b)
	text := string(data)
	b.ReportAllocs()
	for index := 0; index < b.N; index++ {
		rows, err := csv.LoadsInto(text, func(fields []string) (string, error) {
			return fields[0], nil
		}, csv.IntoOptions{})
		if err != nil {
			b.Fatal(err)
		}
		if len(rows) != wantRows {
			b.Fatalf("记录数变了: %d", len(rows))
		}
	}
	report(b, "loads_into", "mpr", len(data))
}
