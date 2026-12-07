// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package csv

import (
	"errors"
	"math"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"testing"
	"unsafe"
)

func TestLoadsBasic(t *testing.T) {
	rows, err := Loads("a,b\nc,d\n", ReadOptions{})
	if err != nil {
		t.Fatal(err)
	}
	if !reflect.DeepEqual(rows, Rows{{"a", "b"}, {"c", "d"}}) {
		t.Fatalf("得到 %#v", rows)
	}
}

func TestLoadsEmptyAndBlank(t *testing.T) {
	for _, text := range []string{"", "\n\r\n\r"} {
		rows, err := Loads(text, ReadOptions{})
		if err != nil || len(rows) != 0 {
			t.Fatalf("%q: %#v, %v", text, rows, err)
		}
	}
	rows, err := Loads("\n\na\n\n\nb\n\n", ReadOptions{})
	if err != nil || !reflect.DeepEqual(rows, Rows{{"a"}, {"b"}}) {
		t.Fatalf("得到 %#v, %v", rows, err)
	}
}

func TestLoadsLineEndings(t *testing.T) {
	rows, err := Loads("a\nb\r\nc\rd", ReadOptions{})
	if err != nil || !reflect.DeepEqual(rows, Rows{{"a"}, {"b"}, {"c"}, {"d"}}) {
		t.Fatalf("得到 %#v, %v", rows, err)
	}
	rows, err = Loads("a,b", ReadOptions{})
	if err != nil || !reflect.DeepEqual(rows, Rows{{"a", "b"}}) {
		t.Fatalf("得到 %#v, %v", rows, err)
	}
}

func TestLoadsBOM(t *testing.T) {
	rows, err := Loads("\uFEFFa,b\n", ReadOptions{})
	if err != nil || !reflect.DeepEqual(rows, Rows{{"a", "b"}}) {
		t.Fatalf("得到 %#v, %v", rows, err)
	}
}

func TestLoadsQuoted(t *testing.T) {
	rows, err := Loads("\"a,b\",\"c\"\"d\",\"e\nf\"\n", ReadOptions{})
	if err != nil {
		t.Fatal(err)
	}
	if !reflect.DeepEqual(rows, Rows{{"a,b", "c\"d", "e\nf"}}) {
		t.Fatalf("得到 %#v", rows)
	}
	rows, err = Loads("\"a\r\nb\",\"c\r\"", ReadOptions{})
	if err != nil || !reflect.DeepEqual(rows, Rows{{"a\r\nb", "c\r"}}) {
		t.Fatalf("得到 %#v, %v", rows, err)
	}
}

func TestLoadsEmptyFields(t *testing.T) {
	rows, err := Loads("\"\",a,\n", ReadOptions{})
	if err != nil || !reflect.DeepEqual(rows, Rows{{"", "a", ""}}) {
		t.Fatalf("得到 %#v, %v", rows, err)
	}
	rows, err = Loads(" a , b \n", ReadOptions{})
	if err != nil || !reflect.DeepEqual(rows, Rows{{" a ", " b "}}) {
		t.Fatalf("得到 %#v, %v", rows, err)
	}
}

func TestLoadsCustomDialect(t *testing.T) {
	rows, err := Loads("|a;b|;c", ReadOptions{Delimiter: ';', QuoteChar: '|'})
	if err != nil || !reflect.DeepEqual(rows, Rows{{"a;b", "c"}}) {
		t.Fatalf("得到 %#v, %v", rows, err)
	}
}

func TestLoadsErrors(t *testing.T) {
	cases := []struct {
		text string
		line int
		part string
	}{
		{"a,b\n\"c", 2, "引号未闭合"},
		{"a\n\"b\"c", 2, "多余字符"},
		{"a\"b,c\n", 1, "未加引号"},
	}
	for _, item := range cases {
		var target *Error
		if _, err := Loads(item.text, ReadOptions{}); !errors.As(err, &target) {
			t.Fatalf("%q: %v", item.text, err)
		} else if target.Line != item.line || !strings.Contains(target.Message, item.part) {
			t.Fatalf("%q: %#v", item.text, target)
		}
	}
}

func TestLoadsBadDialect(t *testing.T) {
	for _, options := range []ReadOptions{
		{Delimiter: '\n', QuoteChar: '"'},
		{Delimiter: ',', QuoteChar: ','},
		{Delimiter: '；', QuoteChar: '"'},
	} {
		var target *Error
		if _, err := Loads("a", options); !errors.As(err, &target) {
			t.Fatalf("%#v: %v", options, err)
		} else if target.Line != 0 || strings.HasPrefix(target.Error(), "第 ") {
			t.Fatalf("%#v: %#v", options, target)
		}
	}
}

func TestDumpsBasic(t *testing.T) {
	rows := CellRows{{"a", "b"}, {"c", "d"}}
	text, err := Dumps(rows, WriteOptions{})
	if err != nil || text != "a,b\nc,d\n" {
		t.Fatalf("得到 %q, %v", text, err)
	}
	text, err = Dumps(nil, WriteOptions{})
	if err != nil || text != "" {
		t.Fatalf("得到 %q, %v", text, err)
	}
}

func TestDumpsQuoting(t *testing.T) {
	cases := []struct {
		row  CellRow
		want string
	}{
		{CellRow{"a,b"}, "\"a,b\"\n"},
		{CellRow{"a\"b"}, "\"a\"\"b\"\n"},
		{CellRow{"a\nb"}, "\"a\nb\"\n"},
		{CellRow{"a\rb"}, "\"a\rb\"\n"},
		{CellRow{"plain"}, "plain\n"},
		{CellRow{""}, "\"\"\n"},
		{CellRow{"a", ""}, "a,\n"},
		{CellRow{"a", nil}, "a,\n"},
	}
	for _, item := range cases {
		text, err := Dumps(CellRows{item.row}, WriteOptions{})
		if err != nil || text != item.want {
			t.Fatalf("%#v: %q, %v", item.row, text, err)
		}
	}
}

func TestDumpsScalars(t *testing.T) {
	rows := CellRows{{
		true, false, 12, int64(-3), 1.5, 1.0,
		math.Inf(1), math.Inf(-1), math.NaN(),
	}}
	text, err := Dumps(rows, WriteOptions{})
	if err != nil || text != "true,false,12,-3,1.5,1.0,inf,-inf,nan\n" {
		t.Fatalf("得到 %q, %v", text, err)
	}
}

func TestDumpsFloatCases(t *testing.T) {
	cases := []struct {
		value float64
		want  string
	}{
		{1e20, "1e+20\n"},
		{1e-5, "1e-05\n"},
		{-1e20, "-1e+20\n"},
		{-1.5, "-1.5\n"},
		{0.001, "0.001\n"},
		{1e-4, "0.0001\n"},
		{1e15, "1000000000000000.0\n"},
		{math.Copysign(0, -1), "-0.0\n"},
	}
	for _, item := range cases {
		text, err := Dumps(CellRows{{item.value}}, WriteOptions{})
		if err != nil || text != item.want {
			t.Fatalf("%v: %q, %v", item.value, text, err)
		}
	}
}

func TestDumpsCustomDialect(t *testing.T) {
	text, err := Dumps(CellRows{{"a;b", "c"}}, WriteOptions{Delimiter: ';', QuoteChar: '|', LineTerminator: "\r\n"})
	if err != nil || text != "|a;b|;c\r\n" {
		t.Fatalf("得到 %q, %v", text, err)
	}
	text, err = Dumps(CellRows{{"a；b", "c"}}, WriteOptions{Delimiter: '；', QuoteChar: '”'})
	if err != nil || text != "”a；b”；c\n" {
		t.Fatalf("得到 %q, %v", text, err)
	}
	text, err = Dumps(CellRows{{"a"}, {"b"}}, WriteOptions{LineTerminator: "\r"})
	if err != nil || text != "a\rb\r" {
		t.Fatalf("得到 %q, %v", text, err)
	}
}

func TestDumpsErrors(t *testing.T) {
	if _, err := Dumps(CellRows{{}}, WriteOptions{}); err == nil {
		t.Fatal("空记录应当报错")
	}
	if _, err := Dumps(CellRows{{"a"}}, WriteOptions{Delimiter: ',', QuoteChar: ','}); err == nil {
		t.Fatal("相同方言应当报错")
	}
	if _, err := Dumps(CellRows{{"a"}}, WriteOptions{LineTerminator: "x"}); err == nil {
		t.Fatal("非法行尾应当报错")
	}
	if _, err := Dumps(CellRows{{"a"}}, WriteOptions{Delimiter: '\n'}); err == nil {
		t.Fatal("CR/LF 分隔符应当报错")
	}
	if _, err := Dumps(CellRows{{struct{}{}}}, WriteOptions{}); err == nil {
		t.Fatal("不支持的单元格应当报错")
	}
}

func TestDumpsRoundTrip(t *testing.T) {
	rows := CellRows{
		{"a", "b"},
		{"c,d", "e\"f"},
		{"line\nbreak", ""},
		{""},
	}
	text, err := Dumps(rows, WriteOptions{})
	if err != nil {
		t.Fatal(err)
	}
	decoded, err := Loads(text, ReadOptions{})
	if err != nil {
		t.Fatal(err)
	}
	want := Rows{{"a", "b"}, {"c,d", "e\"f"}, {"line\nbreak", ""}, {""}}
	if !reflect.DeepEqual(decoded, want) {
		t.Fatalf("得到 %#v", decoded)
	}
}

func TestFileRoundTrip(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "sample.csv")
	rows := CellRows{{"code", "name"}, {"sh600000", "浦发银行"}}
	if err := Dump(rows, path, WriteOptions{}); err != nil {
		t.Fatal(err)
	}
	decoded, err := Load(path, ReadOptions{})
	if err != nil {
		t.Fatal(err)
	}
	if !reflect.DeepEqual(decoded, Rows{{"code", "name"}, {"sh600000", "浦发银行"}}) {
		t.Fatalf("得到 %#v", decoded)
	}
	data, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	if string(data) != "code,name\nsh600000,浦发银行\n" {
		t.Fatalf("得到 %q", data)
	}
}

func TestFileBOM(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "bom.csv")
	if err := os.WriteFile(path, []byte("\uFEFFa,b\n"), 0o644); err != nil {
		t.Fatal(err)
	}
	rows, err := Load(path, ReadOptions{})
	if err != nil || !reflect.DeepEqual(rows, Rows{{"a", "b"}}) {
		t.Fatalf("得到 %#v, %v", rows, err)
	}
}

func TestFileErrors(t *testing.T) {
	if _, err := Load(filepath.Join(t.TempDir(), "missing.csv"), ReadOptions{}); err == nil {
		t.Fatal("缺文件应当报错")
	}
	dir := t.TempDir()
	path := filepath.Join(dir, "bad.csv")
	if err := os.WriteFile(path, []byte("a,b\n\"c"), 0o644); err != nil {
		t.Fatal(err)
	}
	var target *Error
	if _, err := Load(path, ReadOptions{}); !errors.As(err, &target) {
		t.Fatalf("得到 %v", err)
	} else if target.Line != 2 || !strings.Contains(err.Error(), path) {
		t.Fatalf("得到 %#v / %v", target, err)
	}
}

func TestDumpErrors(t *testing.T) {
	path := filepath.Join(t.TempDir(), "missing", "out.csv")
	if err := Dump(CellRows{{"a"}}, path, WriteOptions{}); err == nil {
		t.Fatal("目录不存在应当报错")
	}
	path = filepath.Join(t.TempDir(), "empty.csv")
	if err := Dump(CellRows{{}}, path, WriteOptions{}); err == nil {
		t.Fatal("空记录应当报错")
	}
	if _, err := os.Stat(path); !os.IsNotExist(err) {
		t.Fatal("空记录不应写文件")
	}
}

func TestLoadsIntoZeroCopy(t *testing.T) {
	data := "a,b\nc,d\n"
	rows, err := LoadsInto(data, func(fields []string) ([]string, error) {
		return fields, nil
	}, IntoOptions{})
	if err != nil || len(rows) != 2 {
		t.Fatalf("得到 %#v, %v", rows, err)
	}
	start := uintptr(unsafe.Pointer(unsafe.StringData(data)))
	end := start + uintptr(len(data))
	field := uintptr(unsafe.Pointer(unsafe.StringData(rows[0][0])))
	if field < start || field >= end {
		t.Fatal("无转义字段应当指向输入")
	}
}

func TestLoadsIntoEscaped(t *testing.T) {
	data := "\"a\"\"b\",c\n"
	rows, err := LoadsInto(data, func(fields []string) (string, error) {
		return fields[0], nil
	}, IntoOptions{})
	if err != nil || rows[0] != "a\"b" {
		t.Fatalf("得到 %#v, %v", rows, err)
	}
	start := uintptr(unsafe.Pointer(unsafe.StringData(data)))
	end := start + uintptr(len(data))
	field := uintptr(unsafe.Pointer(unsafe.StringData(rows[0])))
	if field >= start && field < end {
		t.Fatal("转义字段不应指向输入")
	}
}

func TestLoadsIntoHeaderAndBOM(t *testing.T) {
	data := "\uFEFFcode,price\nsh,1.5\n"
	rows, err := LoadsInto(data, func(fields []string) (string, error) {
		return fields[0], nil
	}, IntoOptions{Header: true})
	if err != nil || !reflect.DeepEqual(rows, []string{"sh"}) {
		t.Fatalf("得到 %#v, %v", rows, err)
	}
}

func TestLoadsIntoEmptyAndHeaderOnly(t *testing.T) {
	rows, err := LoadsInto("", func(fields []string) (int, error) { return len(fields), nil }, IntoOptions{})
	if err != nil || len(rows) != 0 {
		t.Fatalf("得到 %#v, %v", rows, err)
	}
	rows, err = LoadsInto("a,b\n", func(fields []string) (int, error) { return len(fields), nil }, IntoOptions{Header: true})
	if err != nil || len(rows) != 0 {
		t.Fatalf("得到 %#v, %v", rows, err)
	}
}

func TestLoadsIntoErrors(t *testing.T) {
	var target *Error
	if _, err := LoadsInto("a,b\n\"c", func(fields []string) (int, error) { return 1, nil }, IntoOptions{}); !errors.As(err, &target) {
		t.Fatalf("得到 %v", err)
	} else if target.Line != 2 {
		t.Fatalf("得到 %#v", target)
	}
	if _, err := LoadsInto("a\nb\n", func(fields []string) (int, error) { return 0, errors.New("bad") }, IntoOptions{Header: true}); !errors.As(err, &target) {
		t.Fatalf("得到 %v", err)
	} else if target.Line != 2 || !strings.Contains(target.Message, "构造行对象失败") {
		t.Fatalf("得到 %#v", target)
	}
	if _, err := LoadsInto("a", func(fields []string) (int, error) { return 1, nil }, IntoOptions{Delimiter: '；'}); !errors.As(err, &target) {
		t.Fatalf("得到 %v", err)
	}
}

func TestLoadIntoFile(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "rows.csv")
	if err := os.WriteFile(path, []byte("a,b\nc,d\n"), 0o644); err != nil {
		t.Fatal(err)
	}
	rows, err := LoadInto(path, func(fields []string) (string, error) {
		return fields[0], nil
	}, IntoOptions{})
	if err != nil || !reflect.DeepEqual(rows, []string{"a", "c"}) {
		t.Fatalf("得到 %#v, %v", rows, err)
	}
}

func TestLoadIntoErrors(t *testing.T) {
	if _, err := LoadInto(filepath.Join(t.TempDir(), "missing.csv"), func(fields []string) (int, error) { return 1, nil }, IntoOptions{}); err == nil {
		t.Fatal("缺文件应当报错")
	}
	dir := t.TempDir()
	path := filepath.Join(dir, "bad.csv")
	if err := os.WriteFile(path, []byte("a,b\n\"c"), 0o644); err != nil {
		t.Fatal(err)
	}
	var target *Error
	if _, err := LoadInto(path, func(fields []string) (int, error) { return 1, nil }, IntoOptions{}); !errors.As(err, &target) {
		t.Fatalf("得到 %v", err)
	} else if target.Line != 2 || !strings.Contains(err.Error(), path) {
		t.Fatalf("得到 %#v / %v", target, err)
	}
}

func TestErrorDisplay(t *testing.T) {
	if got := (&Error{Line: 3, Message: "坏值"}).Error(); got != "第 3 行: 坏值" {
		t.Fatalf("得到 %q", got)
	}
	if got := (&Error{Message: "坏值"}).Error(); got != "坏值" {
		t.Fatalf("得到 %q", got)
	}
}
