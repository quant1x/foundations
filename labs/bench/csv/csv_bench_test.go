// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! `mpr.csv` 基准的 Go 侧: 同一份语料上的解析、格式化与零拷贝行构造。
//!
//! 运行: `go test -run=NONE -bench=. ./labs/bench/csv/`
//! 迭代次数由 `-bench` 自适应, 其余四侧固定重复次数取中位数; 结果只在本机同一天内可比。

package csvbench

import (
	"os"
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

func report(b *testing.B, bytes int) {
	b.Helper()
	total := b.Elapsed().Seconds()
	b.SetBytes(int64(bytes))
	b.ReportMetric(float64(bytes)*float64(b.N)/total/(1<<20), "MiB/s")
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
	report(b, len(data))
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
	report(b, len(encoded))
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
	report(b, len(data))
}
