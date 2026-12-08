// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

// Package csv 提供 CSV 行级读写与零拷贝行构造, 语义以 `mpr/csv/csv.py` 为准。
//
// Loads / Load 返回 [][]string, 字段是原样的字符串; Dumps / Dump 接受 [][]Cell,
// 按最小必要加引号。LoadsInto 把字段以 string 交给泛型工厂: 无转义字段是输入字符串的
// 子串, 含 `""` 的字段只在该字段上分配一次。
//
// 读取遵循 RFC 4180 的核心规则: 引号内允许 CR / LF 并原样保留, LF / CRLF / CR 三种记录行尾
// 都接受; 开头的 UTF-8 BOM 去掉; 完全空行跳过。读方言的 Delimiter / QuoteChar 必须是单字节
// ASCII; 写方言允许任意非 CR / LF 字符。整数按 int64 承载, 浮点按 Python repr 口径输出。
// 规则口径见同目录 `csv.md`。
package csv

import (
	"fmt"
	"math"
	"os"
	"strconv"
	"strings"
	"unicode/utf8"
)

// Error 是解析或格式化失败, 带 1 起算的行号。
type Error struct {
	// Line 1 起算的行号; 方言错误等无法定位时为 0。
	Line int
	// Message 失败原因。
	Message string
}

func (e *Error) Error() string {
	if e.Line > 0 {
		return fmt.Sprintf("第 %d 行: %s", e.Line, e.Message)
	}
	return e.Message
}

// ReadOptions 是读取方言。
type ReadOptions struct {
	// Delimiter 字段分隔符; 0 表示逗号。
	Delimiter rune
	// QuoteChar 引号字符; 0 表示双引号。
	QuoteChar rune
}

// WriteOptions 是写出行方。
type WriteOptions struct {
	// Delimiter 字段分隔符; 0 表示逗号。
	Delimiter rune
	// QuoteChar 引号字符; 0 表示双引号。
	QuoteChar rune
	// LineTerminator 记录行尾; 空串表示 "\n"。
	LineTerminator string
}

// IntoOptions 是零拷贝读取选项。
type IntoOptions struct {
	// Delimiter 字段分隔符; 0 表示逗号。
	Delimiter rune
	// QuoteChar 引号字符; 0 表示双引号。
	QuoteChar rune
	// Header 为 true 时跳过第一条记录。
	Header bool
}

// Row 是一条记录: 字段是原样的字符串。
type Row = []string

// Rows 是记录表。
type Rows = [][]string

// Cell 是写出单元格: nil / bool / int / int64 / float64 / string。
type Cell = any

// CellRow 是写出记录。
type CellRow = []Cell

// CellRows 是写出记录表。
type CellRows = [][]Cell

// Loads 解析 CSV 文本。
func Loads(text string, options ReadOptions) (Rows, error) {
	into := IntoOptions{Delimiter: options.Delimiter, QuoteChar: options.QuoteChar}
	return LoadsInto(text, func(fields []string) ([]string, error) {
		return fields, nil
	}, into)
}

// Load 读取 CSV 文件, 按 UTF-8 字节解析。
func Load(path string, options ReadOptions) (Rows, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	rows, err := Loads(string(data), options)
	if err != nil {
		return nil, fmt.Errorf("%s: %w", path, err)
	}
	return rows, nil
}

// LoadsInto 零拷贝解析: 字段以 string 交给泛型工厂, 直接构造行对象。
//
// 无转义字段是输入字符串的子串; 含 `""` 的字段只在该字段上分配一次。工厂返回的错误会包成
// 带记录起始行号的 [Error]。
func LoadsInto[T any](text string, factory func(fields []string) (T, error), options IntoOptions) ([]T, error) {
	delimiter, quotechar, err := readDialect(options.Delimiter, options.QuoteChar)
	if err != nil {
		return nil, err
	}
	text = strings.TrimPrefix(text, "\uFEFF")
	var rows []T
	index := 0
	line := 1
	skipped := !options.Header
	for index < len(text) {
		if text[index] == '\r' || text[index] == '\n' {
			index = consumeNewline(text, index)
			line++
			continue
		}
		rowLine := line
		// 一条记录通常不超过 8 个字段; 预分配省掉 append 的 1→2→4→8 扩容。
		fields := make([]string, 0, 8)
		for {
			field, next, nextLine, err := parseField(text, index, line, delimiter, quotechar)
			if err != nil {
				return nil, err
			}
			fields = append(fields, field)
			index = next
			line = nextLine
			if index >= len(text) {
				break
			}
			if text[index] == delimiter {
				index++
				continue
			}
			index = consumeNewline(text, index)
			line++
			break
		}
		if !skipped {
			skipped = true
			continue
		}
		row, err := factory(fields)
		if err != nil {
			return nil, &Error{Line: rowLine, Message: "构造行对象失败: " + err.Error()}
		}
		rows = append(rows, row)
	}
	return rows, nil
}

// LoadInto 零拷贝读取文件: 文件读入一个字符串, 返回的行字段共享该字符串。
func LoadInto[T any](path string, factory func(fields []string) (T, error), options IntoOptions) ([]T, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	rows, err := LoadsInto(string(data), factory, options)
	if err != nil {
		return nil, fmt.Errorf("%s: %w", path, err)
	}
	return rows, nil
}

// Dumps 格式化 CSV 文本。
func Dumps(rows CellRows, options WriteOptions) (string, error) {
	dialect, lineTerminator, err := writeDialect(options)
	if err != nil {
		return "", err
	}
	var out strings.Builder
	// 语料平均每行约 48 字节, 预留容量只是省掉扩容, 不影响输出。
	out.Grow(len(rows) * 48)
	for _, row := range rows {
		if len(row) == 0 {
			return "", &Error{Message: "空记录无法表示; 请至少给一个字段"}
		}
		single := len(row) == 1
		for index, cell := range row {
			if index > 0 {
				if dialect.ascii {
					out.WriteByte(byte(dialect.delimiter))
				} else {
					out.WriteRune(dialect.delimiter)
				}
			}
			if err := appendCell(&out, cell, dialect, single); err != nil {
				return "", err
			}
		}
		out.WriteString(lineTerminator)
	}
	return out.String(), nil
}

// Dump 写出 CSV 文件: UTF-8、无 BOM, 行尾由 LineTerminator 决定。
func Dump(rows CellRows, path string, options WriteOptions) error {
	text, err := Dumps(rows, options)
	if err != nil {
		return fmt.Errorf("%s: %w", path, err)
	}
	if err := os.WriteFile(path, []byte(text), 0o644); err != nil {
		return err
	}
	return nil
}

func readDialect(delimiter, quotechar rune) (byte, byte, error) {
	delimiter, quotechar, err := normalizeDialect(delimiter, quotechar)
	if err != nil {
		return 0, 0, err
	}
	if delimiter > utf8.RuneSelf-1 || quotechar > utf8.RuneSelf-1 {
		return 0, 0, &Error{Message: "delimiter / quotechar 必须是单字节 ASCII 字符"}
	}
	return byte(delimiter), byte(quotechar), nil
}

// writerDialect 是写出行方的预计算形式: 引号判定走字节, 转义按字节写或整串替换。
type writerDialect struct {
	// delimiter 字段分隔符。
	delimiter rune
	// quotechar 引号字符。
	quotechar rune
	// quoteText 引号字符的字符串形式。
	quoteText string
	// doubled 两个引号字符, 用于转义与单字段空值。
	doubled string
	// ascii 方言是否都是单字节 ASCII, 决定走字节还是 rune 比较。
	ascii bool
}

func writeDialect(options WriteOptions) (writerDialect, string, error) {
	delimiter, quotechar, err := normalizeDialect(options.Delimiter, options.QuoteChar)
	if err != nil {
		return writerDialect{}, "", err
	}
	lineTerminator := options.LineTerminator
	if lineTerminator == "" {
		lineTerminator = "\n"
	}
	if lineTerminator != "\n" && lineTerminator != "\r\n" && lineTerminator != "\r" {
		return writerDialect{}, "", &Error{Message: "lineterminator 只能是 \\n / \\r\\n / \\r"}
	}
	quoteText := string(quotechar)
	return writerDialect{
		delimiter: delimiter,
		quotechar: quotechar,
		quoteText: quoteText,
		doubled:   quoteText + quoteText,
		ascii:     delimiter < utf8.RuneSelf && quotechar < utf8.RuneSelf,
	}, lineTerminator, nil
}

func normalizeDialect(delimiter, quotechar rune) (rune, rune, error) {
	if delimiter == 0 {
		delimiter = ','
	}
	if quotechar == 0 {
		quotechar = '"'
	}
	if delimiter == '\r' || delimiter == '\n' || quotechar == '\r' || quotechar == '\n' {
		return 0, 0, &Error{Message: "delimiter / quotechar 不能是 CR 或 LF"}
	}
	if delimiter == quotechar {
		return 0, 0, &Error{Message: "delimiter 与 quotechar 不能相同"}
	}
	return delimiter, quotechar, nil
}

func consumeNewline(text string, index int) int {
	if text[index] == '\r' && index+1 < len(text) && text[index+1] == '\n' {
		return index + 2
	}
	return index + 1
}

func parseField(text string, index, line int, delimiter, quotechar byte) (string, int, int, error) {
	length := len(text)
	if index >= length || text[index] != quotechar {
		start := index
		for index < length && text[index] != delimiter && text[index] != '\r' && text[index] != '\n' {
			if text[index] == quotechar {
				return "", 0, 0, &Error{Line: line, Message: "未加引号的字段里出现引号"}
			}
			index++
		}
		return text[start:index], index, line, nil
	}

	index++
	start := index
	segment := start
	var builder strings.Builder
	escaped := false
	for {
		if index >= length {
			return "", 0, 0, &Error{Line: line, Message: "引号未闭合"}
		}
		current := text[index]
		if current == quotechar {
			if index+1 < length && text[index+1] == quotechar {
				if !escaped {
					escaped = true
				}
				builder.WriteString(text[segment:index])
				builder.WriteByte(quotechar)
				index += 2
				segment = index
				continue
			}
			index++
			break
		}
		if current == '\r' {
			if index+1 < length && text[index+1] == '\n' {
				index += 2
			} else {
				index++
			}
			line++
			continue
		}
		if current == '\n' {
			index++
			line++
			continue
		}
		index++
	}
	if index < length && text[index] != delimiter && text[index] != '\r' && text[index] != '\n' {
		return "", 0, 0, &Error{Line: line, Message: "引号闭合后有多余字符"}
	}
	end := index - 1
	if !escaped {
		return text[start:end], index, line, nil
	}
	builder.WriteString(text[segment:end])
	return builder.String(), index, line, nil
}

func appendCell(out *strings.Builder, cell Cell, dialect writerDialect, single bool) error {
	text, err := cellText(cell)
	if err != nil {
		return err
	}
	appendText(out, text, dialect, single)
	return nil
}

func appendText(out *strings.Builder, text string, dialect writerDialect, single bool) {
	if text == "" && single {
		out.WriteString(dialect.doubled)
		return
	}
	if !dialect.needsQuote(text) {
		out.WriteString(text)
		return
	}
	out.WriteString(dialect.quoteText)
	if dialect.ascii {
		quotechar := byte(dialect.quotechar)
		start := 0
		for index := 0; index < len(text); index++ {
			if text[index] == quotechar {
				out.WriteString(text[start:index])
				out.WriteString(dialect.doubled)
				start = index + 1
			}
		}
		out.WriteString(text[start:])
	} else {
		out.WriteString(strings.ReplaceAll(text, dialect.quoteText, dialect.doubled))
	}
	out.WriteString(dialect.quoteText)
}

// needsQuote 判断字段是否必须加引号: 含分隔符、引号或 CR / LF 之一。
func (d writerDialect) needsQuote(text string) bool {
	if !d.ascii {
		return strings.ContainsRune(text, d.delimiter) || strings.ContainsRune(text, d.quotechar) ||
			strings.ContainsRune(text, '\r') || strings.ContainsRune(text, '\n')
	}
	delimiter := byte(d.delimiter)
	quotechar := byte(d.quotechar)
	for index := 0; index < len(text); index++ {
		character := text[index]
		if character == delimiter || character == quotechar || character == '\r' || character == '\n' {
			return true
		}
	}
	return false
}

func cellText(cell Cell) (string, error) {
	switch value := cell.(type) {
	case nil:
		return "", nil
	case bool:
		if value {
			return "true", nil
		}
		return "false", nil
	case int:
		return strconv.Itoa(value), nil
	case int64:
		return strconv.FormatInt(value, 10), nil
	case float64:
		return formatFloat(value), nil
	case string:
		return value, nil
	default:
		return "", fmt.Errorf("无法写成 CSV 的单元格类型: %T", cell)
	}
}

func formatFloat(value float64) string {
	if math.IsNaN(value) {
		return "nan"
	}
	if math.IsInf(value, 0) {
		if math.Signbit(value) {
			return "-inf"
		}
		return "inf"
	}
	scientific := strconv.FormatFloat(value, 'e', -1, 64)
	exponentAt := strings.IndexByte(scientific, 'e')
	exponent, _ := strconv.Atoi(scientific[exponentAt+1:])
	if exponent < -4 || exponent >= 16 {
		return scientific
	}
	mantissa := scientific[:exponentAt]
	negative := strings.HasPrefix(mantissa, "-")
	if negative {
		mantissa = mantissa[1:]
	}
	digits := strings.ReplaceAll(mantissa, ".", "")
	decimal := exponent + 1
	var fixed string
	switch {
	case decimal <= 0:
		fixed = "0." + strings.Repeat("0", -decimal) + digits
	case decimal >= len(digits):
		fixed = digits + strings.Repeat("0", decimal-len(digits))
	default:
		fixed = digits[:decimal] + "." + digits[decimal:]
	}
	if !strings.ContainsRune(fixed, '.') {
		fixed += ".0"
	}
	if negative {
		return "-" + fixed
	}
	return fixed
}
