// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

// Package yaml 提供 YAML 读取与保注释格式化, 语义以 `mpr/yaml/yaml.py` 为准。
//
// 读入 YAML 文本得到 [Document]: 数据是普通 Go 值 (`[]Pair` / `[]any` / 标量), 注释与空行按
// 「文件首、条目之间、条目行尾、文件尾」四种位置保留。写出时按统一版式重新排版, 注释落回原来的
// 条目, 因此「读 → 写 → 再读」数据不变、重复格式化逐字节一致。
//
// 只覆盖配置型 YAML 的常用子集: 块映射 / 块序列 (含无缩进序列)、流式映射与序列、单双引号、
// 字面与折叠块标量、跨行裸标量、锚点与别名、core 标签、多文档流, 以及 null / 布尔 / 整数 /
// 浮点数。**不**实现 `%` 指令、行内 `--- content`, 命中时返回
// [KindUnsupported]; 多行引号标量按语法错误拒绝。整数按 int64 承载, 超出范围报错;
// 其余标量语义与 Python spec 一致。规则口径见同目录 `yaml.md`。
package yaml

import (
	"errors"
	"fmt"
	"math"
	"os"
	"strconv"
	"strings"
)

// ErrorKind 与 Python 的 YamlError / YamlUnsupportedError 对应。
type ErrorKind int

const (
	// KindSyntax 语法错误。
	KindSyntax ErrorKind = iota
	// KindUnsupported 写法合法但本轮未实现。
	KindUnsupported
)

// Error 是解析或格式化失败, 带 1 起算的行号。
type Error struct {
	// Kind 错误类别。
	Kind ErrorKind
	// Line 1 起算的行号; 无法定位时为 0。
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

// Date 是 `YYYY-MM-DD` 标量, 与 Python 的 `datetime.date` 对应。
type Date struct {
	// Year 年 (1–9999)。
	Year int
	// Month 月 (1–12)。
	Month int
	// Day 日 (1–31)。
	Day int
}

// String 按 `YYYY-MM-DD` 输出。
func (d Date) String() string {
	return fmt.Sprintf("%04d-%02d-%02d", d.Year, d.Month, d.Day)
}

// Pair 是保持插入顺序的映射条目。
type Pair struct {
	// Key 键。
	Key string
	// Value 值。
	Value any
}

// Scalar 是标量节点: 值为 nil / bool / int64 / float64 / string。
type Scalar struct {
	// Value 标量值。
	Value any
	// Trailing 根节点首行的行尾注释 (含 `#`)。
	Trailing string
}

// MappingEntry 是映射条目: 键、值与绑定的注释。
type MappingEntry struct {
	// Key 键。
	Key string
	// Value 值节点。
	Value Node
	// Head 条目之前的独立注释与空行 (`""` 为空行)。
	Head []string
	// Trailing 该条目首行的行尾注释。
	Trailing string
}

// Mapping 是按插入顺序保存的映射节点。
type Mapping struct {
	// Entries 条目表, 键不重复。
	Entries []MappingEntry
	// Trailing 根节点首行的行尾注释。
	Trailing string
}

// SequenceItem 是序列项: 值与绑定的注释。
type SequenceItem struct {
	// Value 值节点。
	Value Node
	// Head 该项之前的独立注释与空行。
	Head []string
	// Trailing 该项首行的行尾注释。
	Trailing string
}

// Sequence 是有序序列节点。
type Sequence struct {
	// Items 项表。
	Items []SequenceItem
	// Trailing 根节点首行的行尾注释。
	Trailing string
}

// Node 是标量、映射或序列节点。
type Node interface {
	isNode()
}

func (*Scalar) isNode()   {}
func (*Mapping) isNode()  {}
func (*Sequence) isNode() {}

// Document 是一份 YAML 文档: 根节点加上文件首尾的注释。
type Document struct {
	// Root 根节点; 空文档为 nil。
	Root Node
	// Head 根节点之前的注释与空行 (`""` 为空行)。
	Head []string
	// Tail 根节点之后的注释与空行。
	Tail []string
}

// Value 取普通 Go 值: 映射转 `[]Pair`, 序列转 `[]any`。
func (d *Document) Value() any {
	if d.Root == nil {
		return nil
	}
	return nodeValue(d.Root)
}

// NewDocument 由普通值构造文档 (注释为空)。
func NewDocument(value any) (*Document, error) {
	root, err := nodeFromValue(value)
	if err != nil {
		return nil, err
	}
	return &Document{Root: root}, nil
}

func nodeValue(node Node) any {
	switch value := node.(type) {
	case *Scalar:
		return value.Value
	case *Mapping:
		pairs := make([]Pair, 0, len(value.Entries))
		for _, entry := range value.Entries {
			pairs = append(pairs, Pair{Key: entry.Key, Value: nodeValue(entry.Value)})
		}
		return pairs
	case *Sequence:
		items := make([]any, 0, len(value.Items))
		for _, item := range value.Items {
			items = append(items, nodeValue(item.Value))
		}
		return items
	default:
		panic("unknown node")
	}
}

func nodeFromValue(value any) (Node, error) {
	switch typed := value.(type) {
	case []Pair:
		entries := make([]MappingEntry, 0, len(typed))
		for _, pair := range typed {
			item, err := nodeFromValue(pair.Value)
			if err != nil {
				return nil, err
			}
			entries = append(entries, MappingEntry{Key: pair.Key, Value: item})
		}
		return &Mapping{Entries: entries}, nil
	case []any:
		items := make([]SequenceItem, 0, len(typed))
		for _, item := range typed {
			value, err := nodeFromValue(item)
			if err != nil {
				return nil, err
			}
			items = append(items, SequenceItem{Value: value})
		}
		return &Sequence{Items: items}, nil
	case nil, bool, int64, float64, string, Date:
		return &Scalar{Value: typed}, nil
	default:
		return nil, fmt.Errorf("无法写出的类型: %T", value)
	}
}

// segment 是一段单文档文本及其在原文中的起始行偏移。
type segment struct {
	// lines 该段的行 (不含 `---` / `...` 标记行)。
	lines []string
	// base 段首行之前的原文行数, 用于把段内行号还原成绝对行号。
	base int
	// marker 该段 `---` / `...` 标记的 1 起算行号; 无标记时为 0。
	marker int
}

// documentMarker 识别第 0 列的文档标记。
func documentMarker(line string) (string, string, bool) {
	if strings.HasPrefix(line, "---") && (len(line) == 3 || line[3] == ' ' || line[3] == '\t') {
		return "start", strings.TrimSpace(line[3:]), true
	}
	if strings.HasPrefix(line, "...") && (len(line) == 3 || line[3] == ' ' || line[3] == '\t') {
		return "end", strings.TrimSpace(line[3:]), true
	}
	return "", "", false
}

// splitStream 按第 0 列 `---` / `...` 把原文切成单文档段。
func splitStream(lines []string) ([]segment, error) {
	segments := []segment{}
	buffer := []string{}
	bufferStart := 0
	docOpen := false
	ended := false
	for index := 0; index < len(lines); index++ {
		line := lines[index]
		kind, rest, marked := documentMarker(line)
		if marked {
			if rest != "" && !strings.HasPrefix(rest, "#") {
				return nil, &Error{Kind: KindUnsupported, Line: index + 1, Message: "文档标记后请换行"}
			}
			if kind == "start" {
				if docOpen {
					segments = append(segments, segment{lines: buffer, base: bufferStart, marker: index + 1})
					buffer = []string{}
					bufferStart = index + 1
				} else if len(buffer) == 0 {
					bufferStart = index + 1
				}
				docOpen = true
				ended = false
				if rest != "" {
					buffer = append(buffer, rest)
				}
			} else {
				if rest != "" {
					buffer = append(buffer, rest)
				}
				if docOpen || len(buffer) > 0 {
					segments = append(segments, segment{lines: buffer, base: bufferStart, marker: index + 1})
				} else {
					segments = append(segments, segment{lines: []string{}, base: index + 1, marker: index + 1})
				}
				buffer = []string{}
				bufferStart = index + 1
				docOpen = false
				ended = true
			}
			continue
		}
		if strings.HasPrefix(line, "%") {
			return nil, &Error{Kind: KindUnsupported, Line: index + 1, Message: "指令未实现"}
		}
		if ended && !isBlank(line) && !isComment(line) {
			return nil, &Error{Kind: KindSyntax, Line: index + 1, Message: "文档结束标记之后出现内容"}
		}
		buffer = append(buffer, line)
		if !isBlank(line) && !isComment(line) {
			docOpen = true
		}
	}
	if docOpen || len(buffer) > 0 || len(segments) == 0 {
		segments = append(segments, segment{lines: buffer, base: bufferStart})
	}
	return segments, nil
}

// parseStream 把整段文本解析成多份文档, 并把错误行号还原成原文行号。
func parseStream(text string) ([]*Document, []segment, error) {
	segments, err := splitStream(splitLines(text))
	if err != nil {
		return nil, nil, err
	}
	documents := make([]*Document, 0, len(segments))
	for _, part := range segments {
		document, err := newParser(part.lines).parse()
		if err != nil {
			var failure *Error
			if errors.As(err, &failure) {
				failure.Line += part.base
			}
			return nil, nil, err
		}
		documents = append(documents, document)
	}
	return documents, segments, nil
}

// LoadsAll 解析 YAML 文本流, 支持 `---` / `...` 分隔的多份文档。
func LoadsAll(text string) ([]*Document, error) {
	documents, _, err := parseStream(text)
	if err != nil {
		return nil, err
	}
	return documents, nil
}

// Loads 解析单份 YAML 文档, 保留注释与空行位置。
func Loads(text string) (*Document, error) {
	documents, segments, err := parseStream(text)
	if err != nil {
		return nil, err
	}
	if len(documents) != 1 {
		line := 1
		if len(segments) > 1 && segments[1].marker > 0 {
			line = segments[1].marker
		}
		return nil, &Error{Kind: KindSyntax, Line: line, Message: "存在多份文档, 请用 LoadsAll"}
	}
	return documents[0], nil
}

// Load 读取 YAML 文件, 按 UTF-8 解码后解析。
func Load(path string) (*Document, error) {
	content, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	document, err := Loads(string(content))
	if err != nil {
		return nil, fmt.Errorf("%s: %w", path, err)
	}
	return document, nil
}

// LoadAll 读取多份 YAML 文档。
func LoadAll(path string) ([]*Document, error) {
	content, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	documents, err := LoadsAll(string(content))
	if err != nil {
		return nil, fmt.Errorf("%s: %w", path, err)
	}
	return documents, nil
}

// Dumps 格式化输出, 注释按原结构落回条目。
func Dumps(document *Document) string {
	lines := append([]string{}, document.Head...)
	if document.Root != nil {
		emitRoot(document.Root, &lines)
	}
	lines = append(lines, document.Tail...)
	for len(lines) > 0 && lines[len(lines)-1] == "" {
		lines = lines[:len(lines)-1]
	}
	if len(lines) == 0 {
		return ""
	}
	return strings.Join(lines, "\n") + "\n"
}

// Dump 写出 YAML 文件: UTF-8、LF、末尾一个换行。
func Dump(document *Document, path string) error {
	return os.WriteFile(path, []byte(Dumps(document)), 0o644)
}

// DumpsAll 格式化多份文档, 每份文档前写 `---`。
func DumpsAll(documents []*Document) string {
	var builder strings.Builder
	for _, document := range documents {
		builder.WriteString("---\n")
		builder.WriteString(Dumps(document))
	}
	return builder.String()
}

const inlineStart = "-?:,[]{}#&*!|>'\"%@`"

var (
	nullValues     = []string{"", "~", "null", "Null", "NULL"}
	trueValues     = []string{"true", "True", "TRUE", "yes", "Yes", "YES", "on", "On", "ON"}
	falseValues    = []string{"false", "False", "FALSE", "no", "No", "NO", "off", "Off", "OFF"}
	specialFloats  = []string{".inf", ".Inf", ".INF", "+.inf", "+.Inf", "+.INF", "-.inf", "-.Inf", "-.INF", ".nan", ".NaN", ".NAN"}
	trailingQuotes = ":,[]{}#&*!|>'\"%@`"
)

func contains(values []string, text string) bool {
	for _, value := range values {
		if value == text {
			return true
		}
	}
	return false
}

func splitLines(text string) []string {
	text = strings.TrimPrefix(text, "\ufeff")
	text = strings.ReplaceAll(text, "\r\n", "\n")
	text = strings.ReplaceAll(text, "\r", "\n")
	lines := strings.Split(text, "\n")
	if len(lines) > 0 && lines[len(lines)-1] == "" {
		lines = lines[:len(lines)-1]
	}
	return lines
}

type intResult struct {
	kind  int
	value int64
}

const (
	intNot int = iota
	intOK
	intOverflow
)

func stripUnderscores(text string) (string, bool) {
	if strings.HasPrefix(text, "_") || strings.HasSuffix(text, "_") || strings.Contains(text, "__") {
		return "", false
	}
	return strings.ReplaceAll(text, "_", ""), true
}

func parseInt(text string) intResult {
	cleaned, ok := stripUnderscores(text)
	if !ok {
		return intResult{kind: intNot}
	}
	sign := int64(1)
	body := cleaned
	if strings.HasPrefix(body, "-") {
		sign = -1
		body = body[1:]
	} else if strings.HasPrefix(body, "+") {
		body = body[1:]
	}
	radix := 10
	digits := body
	switch {
	case strings.HasPrefix(body, "0b"), strings.HasPrefix(body, "0B"):
		radix, digits = 2, body[2:]
	case strings.HasPrefix(body, "0o"), strings.HasPrefix(body, "0O"):
		radix, digits = 8, body[2:]
	case strings.HasPrefix(body, "0x"), strings.HasPrefix(body, "0X"):
		radix, digits = 16, body[2:]
	}
	if digits == "" {
		return intResult{kind: intNot}
	}
	for _, char := range digits {
		if !isDigit(char, radix) {
			return intResult{kind: intNot}
		}
	}
	if radix == 10 && len(digits) > 1 && digits[0] == '0' {
		return intResult{kind: intNot}
	}
	magnitude, err := strconv.ParseUint(digits, radix, 64)
	if err != nil {
		return intResult{kind: intOverflow}
	}
	if sign < 0 {
		switch {
		case magnitude > uint64(1)<<63:
			return intResult{kind: intOverflow}
		case magnitude == uint64(1)<<63:
			return intResult{kind: intOK, value: math.MinInt64}
		default:
			return intResult{kind: intOK, value: -int64(magnitude)}
		}
	}
	if magnitude > uint64(math.MaxInt64) {
		return intResult{kind: intOverflow}
	}
	return intResult{kind: intOK, value: int64(magnitude)}
}

func isDigit(char rune, radix int) bool {
	switch {
	case char >= '0' && char <= '9':
		return int(char-'0') < radix
	case char >= 'a' && char <= 'f':
		return radix == 16
	case char >= 'A' && char <= 'F':
		return radix == 16
	default:
		return false
	}
}

func floatSyntax(text string) bool {
	bytes := []byte(text)
	index := 0
	if len(bytes) > 0 && (bytes[0] == '+' || bytes[0] == '-') {
		index++
	}
	integerStart := index
	for index < len(bytes) && bytes[index] >= '0' && bytes[index] <= '9' {
		index++
	}
	integerDigits := index - integerStart
	fractionDigits := 0
	hasDot := false
	if index < len(bytes) && bytes[index] == '.' {
		hasDot = true
		index++
		start := index
		for index < len(bytes) && bytes[index] >= '0' && bytes[index] <= '9' {
			index++
		}
		fractionDigits = index - start
	}
	hasExponent := false
	if index < len(bytes) && (bytes[index] == 'e' || bytes[index] == 'E') {
		hasExponent = true
		index++
		if index < len(bytes) && (bytes[index] == '+' || bytes[index] == '-') {
			index++
		}
		start := index
		for index < len(bytes) && bytes[index] >= '0' && bytes[index] <= '9' {
			index++
		}
		if index == start {
			return false
		}
	}
	return index == len(bytes) && (hasDot || hasExponent) && (integerDigits > 0 || fractionDigits > 0)
}

func resolvePlain(text string, line int) (any, error) {
	if contains(nullValues, text) {
		return nil, nil
	}
	if contains(trueValues, text) {
		return true, nil
	}
	if contains(falseValues, text) {
		return false, nil
	}
	if contains(specialFloats, text) {
		lowered := strings.ToLower(text)
		switch {
		case strings.HasSuffix(lowered, "nan"):
			return math.NaN(), nil
		case strings.HasPrefix(lowered, "-"):
			return math.Inf(-1), nil
		default:
			return math.Inf(1), nil
		}
	}
	switch result := parseInt(text); result.kind {
	case intOK:
		return result.value, nil
	case intOverflow:
		return nil, &Error{Kind: KindSyntax, Line: line, Message: "整数超出 int64 范围"}
	}
	if cleaned, ok := stripUnderscores(text); ok && floatSyntax(cleaned) {
		if number, err := strconv.ParseFloat(cleaned, 64); err == nil {
			return number, nil
		}
	}
	if dateSyntax(text) {
		return parseDate(text, line)
	}
	return text, nil
}

func dateSyntax(text string) bool {
	if len(text) != 10 || text[4] != '-' || text[7] != '-' {
		return false
	}
	for _, index := range [...]int{0, 1, 2, 3, 5, 6, 8, 9} {
		if text[index] < '0' || text[index] > '9' {
			return false
		}
	}
	return true
}

func validDate(year, month, day int) bool {
	if year < 1 || month < 1 || month > 12 || day == 0 {
		return false
	}
	leap := (year%4 == 0 && year%100 != 0) || year%400 == 0
	last := 31
	switch month {
	case 2:
		if leap {
			last = 29
		} else {
			last = 28
		}
	case 4, 6, 9, 11:
		last = 30
	}
	return day <= last
}

func parseDate(text string, line int) (any, error) {
	year, _ := strconv.Atoi(text[0:4])
	month, _ := strconv.Atoi(text[5:7])
	day, _ := strconv.Atoi(text[8:10])
	if !validDate(year, month, day) {
		return nil, &Error{Kind: KindSyntax, Line: line, Message: "日期 " + text + " 不合法"}
	}
	return Date{Year: year, Month: month, Day: day}, nil
}

func splitComment(text string) (string, string) {
	bytes := []byte(text)
	quote := byte(0)
	index := 0
	for index < len(bytes) {
		char := bytes[index]
		if quote == '\'' {
			if char == '\'' {
				if index+1 < len(bytes) && bytes[index+1] == '\'' {
					index += 2
					continue
				}
				quote = 0
			}
		} else if quote == '"' {
			if char == '\\' {
				index += 2
				continue
			}
			if char == '"' {
				quote = 0
			}
		} else if char == '\'' || char == '"' {
			quote = char
		} else if char == '#' && (index == 0 || bytes[index-1] == ' ' || bytes[index-1] == '\t') {
			return strings.TrimRight(text[:index], " \t"), strings.TrimRight(text[index:], " \t")
		}
		index++
	}
	return strings.TrimRight(text, " \t"), ""
}

func splitKey(text string) (string, string, bool) {
	bytes := []byte(text)
	quote := byte(0)
	depth := 0
	index := 0
	for index < len(bytes) {
		char := bytes[index]
		if quote == '\'' {
			if char == '\'' {
				if index+1 < len(bytes) && bytes[index+1] == '\'' {
					index += 2
					continue
				}
				quote = 0
			}
		} else if quote == '"' {
			if char == '\\' {
				index += 2
				continue
			}
			if char == '"' {
				quote = 0
			}
		} else if char == '\'' || char == '"' {
			quote = char
		} else if char == '[' || char == '{' {
			depth++
		} else if char == ']' || char == '}' {
			depth--
		} else if char == ':' && depth == 0 && (index+1 == len(bytes) || bytes[index+1] == ' ' || bytes[index+1] == '\t') {
			return strings.TrimRight(text[:index], " \t"), strings.TrimSpace(text[index+1:]), true
		}
		index++
	}
	return "", "", false
}

func isExplicitKey(text string) bool {
	return text == "?" || strings.HasPrefix(text, "? ")
}

func isValueIndicator(text string) bool {
	return text == ":" || strings.HasPrefix(text, ": ")
}

func isSequenceLine(text string) bool {
	return text == "-" || strings.HasPrefix(text, "- ")
}

func leadingSpaces(text string, line int) (int, error) {
	count := 0
	for count < len(text) && text[count] == ' ' {
		count++
	}
	if count < len(text) && text[count] == '\t' {
		return 0, &Error{Kind: KindSyntax, Line: line, Message: "缩进不能用 Tab"}
	}
	return count, nil
}

func isBlank(text string) bool {
	return strings.TrimSpace(text) == ""
}

func isComment(text string) bool {
	return strings.HasPrefix(strings.TrimLeft(text, " "), "#")
}

func flowBalanced(text string) bool {
	bytes := []byte(text)
	depth := 0
	quote := byte(0)
	index := 0
	for index < len(bytes) {
		char := bytes[index]
		if quote == '\'' {
			if char == '\'' {
				if index+1 < len(bytes) && bytes[index+1] == '\'' {
					index++
				} else {
					quote = 0
				}
			}
		} else if quote == '"' {
			if char == '\\' {
				index++
			} else if char == '"' {
				quote = 0
			}
		} else if char == '\'' || char == '"' {
			quote = char
		} else if char == '[' || char == '{' {
			depth++
		} else if char == ']' || char == '}' {
			depth--
			if depth < 0 {
				return true
			}
		}
		index++
	}
	return depth == 0 && quote == 0
}

var doubleEscapes = map[byte]string{
	'0': "\x00", 'a': "\x07", 'b': "\x08", 't': "\t", 'n': "\n", 'v': "\x0b",
	'f': "\x0c", 'r': "\r", 'e': "\x1b", '"': "\"", '\\': "\\", '/': "/",
	' ': " ", 'N': "\u0085", '_': "\u00a0", 'L': "\u2028", 'P': "\u2029",
}

func unquoteSingle(text string, line int) (string, error) {
	if len(text) < 2 || !strings.HasSuffix(text, "'") {
		return "", &Error{Kind: KindSyntax, Line: line, Message: "单引号未闭合"}
	}
	return strings.ReplaceAll(text[1:len(text)-1], "''", "'"), nil
}

func unquoteDouble(text string, line int) (string, error) {
	if len(text) < 2 || !strings.HasSuffix(text, "\"") {
		return "", &Error{Kind: KindSyntax, Line: line, Message: "双引号未闭合"}
	}
	body := text[1 : len(text)-1]
	var out strings.Builder
	index := 0
	for index < len(body) {
		char := body[index]
		if char != '\\' {
			out.WriteByte(char)
			index++
			continue
		}
		index++
		if index >= len(body) {
			return "", &Error{Kind: KindSyntax, Line: line, Message: "双引号转义不完整"}
		}
		marker := body[index]
		if escaped, ok := doubleEscapes[marker]; ok {
			out.WriteString(escaped)
			index++
			continue
		}
		if marker == 'x' || marker == 'u' || marker == 'U' {
			width := map[byte]int{'x': 2, 'u': 4, 'U': 8}[marker]
			start := index + 1
			end := start + width
			if end > len(body) {
				return "", &Error{Kind: KindSyntax, Line: line, Message: fmt.Sprintf("双引号转义 \\%c 缺十六进制位", marker)}
			}
			digits := body[start:end]
			code, err := strconv.ParseUint(digits, 16, 32)
			if err != nil || !validRune(rune(code)) {
				return "", &Error{Kind: KindSyntax, Line: line, Message: fmt.Sprintf("双引号转义 \\%c 码点非法", marker)}
			}
			out.WriteRune(rune(code))
			index = end
			continue
		}
		return "", &Error{Kind: KindSyntax, Line: line, Message: fmt.Sprintf("双引号转义 \\%c 不认识", marker)}
	}
	return out.String(), nil
}

func validRune(value rune) bool {
	return value <= 0x10ffff && (value < 0xd800 || value > 0xdfff)
}

// coreTags 是可识别的 core 标签。
var coreTags = map[string]bool{
	"!!str": true, "!!int": true, "!!float": true, "!!bool": true,
	"!!null": true, "!!map": true, "!!seq": true,
}

// coerceText 按 core 标签解释标量文本。
func coerceText(tag, text string, line int) (any, error) {
	if tag == "!!str" {
		return text, nil
	}
	resolved, err := resolvePlain(text, line)
	if err != nil {
		return nil, err
	}
	switch tag {
	case "!!null":
		if resolved == nil {
			return resolved, nil
		}
	case "!!bool":
		if _, ok := resolved.(bool); ok {
			return resolved, nil
		}
	case "!!int":
		if _, ok := resolved.(int64); ok {
			return resolved, nil
		}
	case "!!float":
		switch number := resolved.(type) {
		case float64:
			return number, nil
		case int64:
			return float64(number), nil
		}
	}
	return nil, &Error{Kind: KindSyntax, Line: line, Message: "标签 " + tag + " 与标量 `" + text + "` 不匹配"}
}

// readProperties 读取节点前的 `&anchor` / `!tag` 属性。
func readProperties(text string, line int) (string, string, string, error) {
	anchor, tag := "", ""
	rest := strings.TrimLeft(text, " \t")
	for len(rest) > 0 && (rest[0] == '&' || rest[0] == '!') {
		terminators := " \t[]{},:"
		if rest[0] == '!' {
			terminators = " \t[]{},"
		}
		end := strings.IndexAny(rest[1:], terminators)
		if end < 0 {
			end = len(rest) - 1
		}
		if rest[0] == '&' {
			token := rest[1 : 1+end]
			if token == "" {
				return "", "", "", &Error{Kind: KindSyntax, Line: line, Message: "锚点名不能为空"}
			}
			if anchor != "" {
				return "", "", "", &Error{Kind: KindSyntax, Line: line, Message: "重复的锚点"}
			}
			anchor = token
		} else {
			token := rest[:1+end]
			if token == "!" {
				return "", "", "", &Error{Kind: KindSyntax, Line: line, Message: "标签不能为空"}
			}
			if tag != "" {
				return "", "", "", &Error{Kind: KindSyntax, Line: line, Message: "重复的标签"}
			}
			if !coreTags[token] {
				return "", "", "", &Error{Kind: KindUnsupported, Line: line, Message: "标签 " + token + " 未实现"}
			}
			tag = token
		}
		rest = strings.TrimLeft(rest[1+end:], " \t")
	}
	return anchor, tag, rest, nil
}

// scalarFromText 解析一个已经独立的标量文本。
func scalarFromText(text string, line int, tag string) (any, error) {
	text = strings.TrimSpace(text)
	quoted := strings.HasPrefix(text, "'") || strings.HasPrefix(text, "\"")
	var raw string
	var err error
	switch {
	case strings.HasPrefix(text, "'"):
		raw, err = unquoteSingle(text, line)
	case strings.HasPrefix(text, "\""):
		raw, err = unquoteDouble(text, line)
	default:
		raw = text
	}
	if err != nil {
		return nil, err
	}
	if tag != "" {
		return coerceText(tag, raw, line)
	}
	if quoted {
		return raw, nil
	}
	return resolvePlain(raw, line)
}

// setTrailing 把行尾注释挂到节点上。
func setTrailing(node Node, text string) {
	switch typed := node.(type) {
	case *Scalar:
		typed.Trailing = text
	case *Mapping:
		typed.Trailing = text
	case *Sequence:
		typed.Trailing = text
	}
}

type firstItem struct {
	text     string
	index    int
	trailing string
}

type parser struct {
	lines   []string
	pos     int
	anchors map[string]Node
}

func newParser(lines []string) *parser {
	return &parser{lines: lines, anchors: map[string]Node{}}
}

// resolveAlias 解析 `*alias` 并取回先前登记的锚点节点。
func (p *parser) resolveAlias(text string, line int) (Node, error) {
	trimmed := strings.TrimSpace(text)
	if !strings.HasPrefix(trimmed, "*") || len(trimmed) == 1 || strings.ContainsAny(trimmed[1:], " \t[]{}:,") {
		return nil, &Error{Kind: KindSyntax, Line: line, Message: "别名之后还有内容"}
	}
	name := trimmed[1:]
	node, ok := p.anchors[name]
	if !ok {
		return nil, &Error{Kind: KindSyntax, Line: line, Message: "未知别名: " + name}
	}
	return node, nil
}

// finish 校验容器标签并登记锚点。
func (p *parser) finish(node Node, anchor, tag string, line int) (Node, error) {
	if tag != "" {
		switch node.(type) {
		case *Mapping:
			if tag != "!!map" {
				return nil, &Error{Kind: KindSyntax, Line: line, Message: "标签 " + tag + " 与节点形状不符"}
			}
		case *Sequence:
			if tag != "!!seq" {
				return nil, &Error{Kind: KindSyntax, Line: line, Message: "标签 " + tag + " 与节点形状不符"}
			}
		default:
			if tag == "!!map" || tag == "!!seq" {
				return nil, &Error{Kind: KindSyntax, Line: line, Message: "标签 " + tag + " 不能用于标量"}
			}
		}
	}
	p.bind(anchor, node)
	return node, nil
}

// bind 登记锚点; 空锚点不登记。
func (p *parser) bind(anchor string, node Node) {
	if anchor != "" {
		p.anchors[anchor] = node
	}
}

// hasKey 判断文本是否含块映射的 `: `。
func hasKey(text string) bool {
	_, _, ok := splitKey(text)
	return ok
}

func (p *parser) parse() (*Document, error) {
	first := p.peekContent()
	if first < 0 {
		return &Document{Head: p.takePending(len(p.lines))}, nil
	}
	indent, err := leadingSpaces(p.lines[first], first+1)
	if err != nil {
		return nil, err
	}
	head := p.takePending(first)
	root, err := p.parseNode(indent, first)
	if err != nil {
		return nil, err
	}
	var tail []string
	for p.pos < len(p.lines) {
		line := p.lines[p.pos]
		if isBlank(line) {
			tail = append(tail, "")
		} else if isComment(line) {
			tail = append(tail, strings.TrimRight(strings.TrimLeft(line, " "), " \t"))
		} else {
			return nil, &Error{Kind: KindSyntax, Line: p.pos + 1, Message: "文档内容之后还有多余的行"}
		}
		p.pos++
	}
	return &Document{Root: root, Head: head, Tail: tail}, nil
}

func (p *parser) peekContent() int {
	for index := p.pos; index < len(p.lines); index++ {
		if !isBlank(p.lines[index]) && !isComment(p.lines[index]) {
			return index
		}
	}
	return -1
}

func (p *parser) takePending(index int) []string {
	pending := []string{}
	for p.pos < index {
		line := p.lines[p.pos]
		if isBlank(line) {
			pending = append(pending, "")
		} else {
			pending = append(pending, strings.TrimRight(strings.TrimLeft(line, " "), " \t"))
		}
		p.pos++
	}
	return pending
}

func (p *parser) parseNode(indent, index int) (Node, error) {
	text := strings.TrimSpace(p.lines[index])
	content, trailing := splitComment(text)
	if strings.HasPrefix(content, "%") {
		return nil, &Error{Kind: KindUnsupported, Line: index + 1, Message: "指令未实现"}
	}
	if isExplicitKey(content) {
		return p.parseMapping(indent, nil)
	}
	if isSequenceLine(content) {
		return p.parseSequence(indent, nil)
	}
	if strings.HasPrefix(content, "[") || strings.HasPrefix(content, "{") {
		node, err := p.parseFlowAt(content, index)
		if err != nil {
			return nil, err
		}
		setTrailing(node, trailing)
		return node, nil
	}
	if strings.HasPrefix(content, "|") || strings.HasPrefix(content, ">") {
		return p.parseBlockScalar(content, indent, index, "")
	}
	if _, _, ok := splitKey(content); ok {
		return p.parseMapping(indent, nil)
	}
	anchor, tag, rest, err := readProperties(content, index+1)
	if err != nil {
		return nil, err
	}
	line := index + 1
	if rest == "" {
		p.pos = index + 1
		var node Node = &Scalar{}
		if following := p.peekContent(); following >= 0 {
			column, err := leadingSpaces(p.lines[following], following+1)
			if err != nil {
				return nil, err
			}
			if column > indent {
				nested, err := p.parseNode(column, following)
				if err != nil {
					return nil, err
				}
				node = nested
			}
		}
		if trailing != "" {
			setTrailing(node, trailing)
		}
		return p.finish(node, anchor, tag, line)
	}
	if strings.HasPrefix(rest, "*") {
		if tag != "" {
			return nil, &Error{Kind: KindSyntax, Line: line, Message: "别名不能带标签"}
		}
		p.pos = index + 1
		aliased, err := p.resolveAlias(rest, line)
		if err != nil {
			return nil, err
		}
		return p.finish(aliased, anchor, tag, line)
	}
	if strings.HasPrefix(rest, "[") || strings.HasPrefix(rest, "{") {
		node, err := p.parseFlowAt(rest, index)
		if err != nil {
			return nil, err
		}
		setTrailing(node, trailing)
		return p.finish(node, anchor, tag, line)
	}
	if strings.HasPrefix(rest, "|") || strings.HasPrefix(rest, ">") {
		node, err := p.parseBlockScalar(rest, indent, index, tag)
		if err != nil {
			return nil, err
		}
		return p.finish(node, anchor, tag, line)
	}
	if isSequenceLine(rest) || hasKey(rest) {
		return nil, &Error{Kind: KindUnsupported, Line: line, Message: "锚点 / 标签后的块集合请换行"}
	}
	node, err := p.parsePlain(rest, indent, index, tag)
	if err != nil {
		return nil, err
	}
	setTrailing(node, trailing)
	return p.finish(node, anchor, tag, line)
}

func (p *parser) rejectContinuation(indent, line int) error {
	index := p.peekContent()
	if index < 0 {
		return nil
	}
	column, err := leadingSpaces(p.lines[index], index+1)
	if err != nil {
		return err
	}
	if column > indent {
		return &Error{Kind: KindSyntax, Line: line, Message: "值之后出现更深缩进的行"}
	}
	return nil
}

type firstEntry struct {
	rawKey   string
	rest     string
	index    int
	trailing string
}

// mergeSources 把合并键的值拆成若干映射。
func mergeSources(node Node, line int) ([]*Mapping, error) {
	switch typed := node.(type) {
	case *Mapping:
		return []*Mapping{typed}, nil
	case *Sequence:
		sources := make([]*Mapping, 0, len(typed.Items))
		for _, item := range typed.Items {
			mapping, ok := item.Value.(*Mapping)
			if !ok {
				return nil, &Error{Kind: KindSyntax, Line: line, Message: "合并键的值必须是映射或映射序列"}
			}
			sources = append(sources, mapping)
		}
		return sources, nil
	default:
		return nil, &Error{Kind: KindSyntax, Line: line, Message: "合并键的值必须是映射或映射序列"}
	}
}

// mergeInto 把若干映射的条目并进目标映射, 先到的优先。
func mergeInto(mapping *Mapping, sources []*Mapping, explicit map[string]bool, merged map[string]int) {
	for _, source := range sources {
		for _, item := range source.Entries {
			if explicit[item.Key] {
				continue
			}
			if _, ok := merged[item.Key]; ok {
				continue
			}
			merged[item.Key] = len(mapping.Entries)
			mapping.Entries = append(mapping.Entries, MappingEntry{Key: item.Key, Value: item.Value})
		}
	}
}

// placeEntry 放一个显式条目: 同名时覆盖已合并的值并保留位置。
func placeEntry(mapping *Mapping, entry MappingEntry, explicit map[string]bool, merged map[string]int, line int) error {
	if explicit[entry.Key] {
		return &Error{Kind: KindSyntax, Line: line, Message: "键重复: " + entry.Key}
	}
	explicit[entry.Key] = true
	if position, ok := merged[entry.Key]; ok {
		mapping.Entries[position] = entry
		return nil
	}
	mapping.Entries = append(mapping.Entries, entry)
	return nil
}

func (p *parser) parseMapping(indent int, first *firstEntry) (*Mapping, error) {
	mapping := &Mapping{}
	explicit := map[string]bool{}
	merged := map[string]int{}
	if first != nil {
		if err := p.addEntry(mapping, first.rawKey, first.rest, indent, first.index, first.trailing, nil, explicit, merged); err != nil {
			return nil, err
		}
	}
	for {
		index := p.peekContent()
		if index < 0 {
			break
		}
		line := p.lines[index]
		column, err := leadingSpaces(line, index+1)
		if err != nil {
			return nil, err
		}
		if column < indent {
			break
		}
		if column > indent {
			return nil, &Error{Kind: KindSyntax, Line: index + 1, Message: "缩进不一致"}
		}
		text := strings.TrimSpace(line)
		if isSequenceLine(text) {
			return nil, &Error{Kind: KindSyntax, Line: index + 1, Message: "此处应为映射键, 却读到序列项"}
		}
		content, inlineComment := splitComment(text)
		if isExplicitKey(content) {
			head := p.takePending(index)
			if err := p.addExplicit(mapping, content, indent, index, inlineComment, head, explicit, merged); err != nil {
				return nil, err
			}
			continue
		}
		rawKey, rest, ok := splitKey(content)
		if !ok {
			return nil, &Error{Kind: KindSyntax, Line: index + 1, Message: "此处应为映射键"}
		}
		head := p.takePending(index)
		if err := p.addEntry(mapping, rawKey, rest, indent, index, inlineComment, head, explicit, merged); err != nil {
			return nil, err
		}
	}
	return mapping, nil
}

func (p *parser) addExplicit(mapping *Mapping, content string, indent, index int, trailing string,
	head []string, explicit map[string]bool, merged map[string]int) error {
	rest := strings.TrimSpace(content[1:])
	if rest == "" || strings.HasPrefix(rest, "[") || strings.HasPrefix(rest, "{") {
		return &Error{Kind: KindUnsupported, Line: index + 1, Message: "非标量键未实现"}
	}
	if _, _, ok := splitKey(rest); ok {
		return &Error{Kind: KindUnsupported, Line: index + 1, Message: "复杂键的值请另起一行"}
	}
	key, err := p.parseKey(rest, index+1)
	if err != nil {
		return err
	}
	p.pos = index + 1
	value, comment, err := p.parseExplicitValue(indent)
	if err != nil {
		return err
	}
	if trailing == "" {
		trailing = comment
	}
	return placeEntry(mapping, MappingEntry{Key: key, Value: value, Head: head, Trailing: trailing}, explicit, merged, index+1)
}

func (p *parser) parseExplicitValue(indent int) (Node, string, error) {
	following := p.peekContent()
	if following < 0 {
		return &Scalar{}, "", nil
	}
	line := p.lines[following]
	column, err := leadingSpaces(line, following+1)
	if err != nil {
		return nil, "", err
	}
	if column != indent {
		return &Scalar{}, "", nil
	}
	content, comment := splitComment(strings.TrimSpace(line))
	if !isValueIndicator(content) {
		return &Scalar{}, "", nil
	}
	p.pos = following + 1
	value, err := p.parseValue(strings.TrimSpace(content[1:]), indent, following)
	if err != nil {
		return nil, "", err
	}
	return value, comment, nil
}

func (p *parser) addEntry(mapping *Mapping, rawKey, rest string, indent, index int, trailing string,
	head []string, explicit map[string]bool, merged map[string]int) error {
	if rawKey == "<<" {
		p.pos = index + 1
		value, err := p.parseValue(rest, indent, index)
		if err != nil {
			return err
		}
		sources, err := mergeSources(value, index+1)
		if err != nil {
			return err
		}
		mergeInto(mapping, sources, explicit, merged)
		return nil
	}
	entry, err := p.parseEntry(rawKey, rest, indent, index, trailing)
	if err != nil {
		return err
	}
	entry.Head = head
	return placeEntry(mapping, *entry, explicit, merged, index+1)
}

func (p *parser) parseEntry(rawKey, rest string, indent, index int, trailing string) (*MappingEntry, error) {
	key, err := p.parseKey(rawKey, index+1)
	if err != nil {
		return nil, err
	}
	p.pos = index + 1
	value, err := p.parseValue(rest, indent, index)
	if err != nil {
		return nil, err
	}
	return &MappingEntry{Key: key, Value: value, Trailing: trailing}, nil
}

func (p *parser) parseKey(text string, line int) (string, error) {
	if text == "" {
		return "", &Error{Kind: KindSyntax, Line: line, Message: "键不能为空"}
	}
	if strings.HasPrefix(text, "'") || strings.HasPrefix(text, "\"") {
		value, err := scalarFromText(text, line, "")
		if err != nil {
			return "", err
		}
		return scalarKey(value), nil
	}
	if strings.HasPrefix(text, "*") {
		node, err := p.resolveAlias(text, line)
		if err != nil {
			return "", err
		}
		scalar, ok := node.(*Scalar)
		if !ok {
			return "", &Error{Kind: KindUnsupported, Line: line, Message: "非标量键未实现"}
		}
		return scalarKey(scalar.Value), nil
	}
	anchor, tag, rest, err := readProperties(text, line)
	if err != nil {
		return "", err
	}
	if rest == "" {
		return "", &Error{Kind: KindSyntax, Line: line, Message: "键不能为空"}
	}
	if strings.HasPrefix(rest, "[") || strings.HasPrefix(rest, "{") {
		return "", &Error{Kind: KindUnsupported, Line: line, Message: "非标量键未实现"}
	}
	if anchor == "" && tag == "" {
		return rest, nil
	}
	value, err := scalarFromText(rest, line, tag)
	if err != nil {
		return "", err
	}
	if anchor != "" {
		p.anchors[anchor] = &Scalar{Value: value}
	}
	return scalarKey(value), nil
}

func (p *parser) parseValue(rest string, indent, index int) (Node, error) {
	line := index + 1
	anchor, tag, body, err := readProperties(rest, line)
	if err != nil {
		return nil, err
	}
	if anchor == "" && tag == "" {
		body = rest
	}
	if body == "" {
		following := p.peekContent()
		if following >= 0 {
			column, err := leadingSpaces(p.lines[following], following+1)
			if err != nil {
				return nil, err
			}
			if column > indent {
				node, err := p.parseNode(column, following)
				if err != nil {
					return nil, err
				}
				return p.finish(node, anchor, tag, line)
			}
			if column == indent && isSequenceLine(strings.TrimSpace(p.lines[following])) {
				node, err := p.parseSequence(indent, nil)
				if err != nil {
					return nil, err
				}
				return p.finish(node, anchor, tag, line)
			}
		}
		return p.finish(&Scalar{}, anchor, tag, line)
	}
	if strings.HasPrefix(body, "*") {
		if tag != "" {
			return nil, &Error{Kind: KindSyntax, Line: line, Message: "别名不能带标签"}
		}
		aliased, err := p.resolveAlias(body, line)
		if err != nil {
			return nil, err
		}
		return p.finish(aliased, anchor, tag, line)
	}
	if strings.HasPrefix(body, "|") || strings.HasPrefix(body, ">") {
		node, err := p.parseBlockScalar(body, indent, index, tag)
		if err != nil {
			return nil, err
		}
		return p.finish(node, anchor, tag, line)
	}
	if strings.HasPrefix(body, "[") || strings.HasPrefix(body, "{") {
		node, err := p.parseFlowAt(body, index)
		if err != nil {
			return nil, err
		}
		if err := p.rejectContinuation(indent, line); err != nil {
			return nil, err
		}
		return p.finish(node, anchor, tag, line)
	}
	if anchor != "" || tag != "" {
		if isSequenceLine(body) || hasKey(body) {
			return nil, &Error{Kind: KindUnsupported, Line: line, Message: "锚点 / 标签后的块集合请换行"}
		}
	}
	node, err := p.parsePlain(body, indent, index, tag)
	if err != nil {
		return nil, err
	}
	return p.finish(node, anchor, tag, line)
}

func (p *parser) parsePlain(text string, parent, index int, tag string) (Node, error) {
	if strings.HasPrefix(text, "'") || strings.HasPrefix(text, "\"") {
		p.pos = index + 1
		value, err := scalarFromText(text, index+1, tag)
		if err != nil {
			return nil, err
		}
		return &Scalar{Value: value}, nil
	}
	pieces := []string{text}
	cursor := index + 1
	for cursor < len(p.lines) {
		line := p.lines[cursor]
		if isComment(line) {
			break
		}
		if isBlank(line) {
			look := cursor
			for look < len(p.lines) && isBlank(p.lines[look]) {
				look++
			}
			if look >= len(p.lines) || isComment(p.lines[look]) {
				break
			}
			column, err := leadingSpaces(p.lines[look], look+1)
			if err != nil {
				return nil, err
			}
			if column <= parent {
				break
			}
			for filled := cursor; filled < look; filled++ {
				pieces = append(pieces, "")
			}
			cursor = look
			continue
		}
		column, err := leadingSpaces(line, cursor+1)
		if err != nil {
			return nil, err
		}
		if column <= parent {
			break
		}
		content, _ := splitComment(strings.TrimSpace(line))
		if _, _, ok := splitKey(content); ok {
			return nil, &Error{Kind: KindSyntax, Line: cursor + 1, Message: "标量续行不能含 `: `"}
		}
		if isSequenceLine(content) {
			return nil, &Error{Kind: KindSyntax, Line: cursor + 1, Message: "标量续行不能以 `- ` 开头"}
		}
		pieces = append(pieces, strings.TrimSpace(content))
		cursor++
	}
	if len(pieces) == 1 {
		p.pos = index + 1
		value, err := scalarFromText(text, index+1, tag)
		if err != nil {
			return nil, err
		}
		return &Scalar{Value: value}, nil
	}
	p.pos = cursor
	folded := strings.TrimRight(fold(pieces), "\n")
	if tag != "" {
		value, err := coerceText(tag, folded, index+1)
		if err != nil {
			return nil, err
		}
		return &Scalar{Value: value}, nil
	}
	return &Scalar{Value: folded}, nil
}

func (p *parser) parseSequence(indent int, first *firstItem) (*Sequence, error) {
	sequence := &Sequence{}
	if first != nil {
		item, err := p.parseItem(first.text, indent, first.index, first.trailing, 0)
		if err != nil {
			return nil, err
		}
		sequence.Items = append(sequence.Items, *item)
	}
	for {
		index := p.peekContent()
		if index < 0 {
			break
		}
		line := p.lines[index]
		column, err := leadingSpaces(line, index+1)
		if err != nil {
			return nil, err
		}
		if column < indent {
			break
		}
		if column > indent {
			return nil, &Error{Kind: KindSyntax, Line: index + 1, Message: "缩进不一致"}
		}
		text := strings.TrimSpace(line)
		if !isSequenceLine(text) {
			break
		}
		head := p.takePending(index)
		body := text[1:]
		child := indent + 1 + len(body) - len(strings.TrimLeft(body, " "))
		item, err := p.parseItem(strings.TrimLeft(body, " "), indent, index, "", child)
		if err != nil {
			return nil, err
		}
		item.Head = head
		sequence.Items = append(sequence.Items, *item)
	}
	return sequence, nil
}

func (p *parser) parseItem(text string, indent, index int, trailing string, child int) (*SequenceItem, error) {
	if child == 0 {
		child = indent + 2
	}
	content, inlineComment := splitComment(text)
	comment := trailing
	if comment == "" {
		comment = inlineComment
	}
	line := index + 1
	anchor, tag, body, err := readProperties(content, line)
	if err != nil {
		return nil, err
	}
	if anchor == "" && tag == "" {
		body = content
	}
	if body == "" {
		p.pos = index + 1
		var node Node = &Scalar{}
		if following := p.peekContent(); following >= 0 {
			column, err := leadingSpaces(p.lines[following], following+1)
			if err != nil {
				return nil, err
			}
			if column > indent {
				nested, err := p.parseNode(column, following)
				if err != nil {
					return nil, err
				}
				node = nested
			}
		}
		finished, err := p.finish(node, anchor, tag, line)
		if err != nil {
			return nil, err
		}
		return &SequenceItem{Value: finished, Trailing: comment}, nil
	}
	if strings.HasPrefix(body, "*") {
		if tag != "" {
			return nil, &Error{Kind: KindSyntax, Line: line, Message: "别名不能带标签"}
		}
		p.pos = index + 1
		aliased, err := p.resolveAlias(body, line)
		if err != nil {
			return nil, err
		}
		p.bind(anchor, aliased)
		return &SequenceItem{Value: aliased, Trailing: comment}, nil
	}
	if isExplicitKey(body) {
		return nil, &Error{Kind: KindUnsupported, Line: line, Message: "序列项里的复杂键请换行"}
	}
	if isSequenceLine(body) {
		p.pos = index
		nested, err := p.parseSequence(child, &firstItem{strings.TrimLeft(body[1:], " "), index, comment})
		if err != nil {
			return nil, err
		}
		finished, err := p.finish(nested, anchor, tag, line)
		if err != nil {
			return nil, err
		}
		return &SequenceItem{Value: finished}, nil
	}
	if rawKey, rest, ok := splitKey(body); ok {
		p.pos = index
		compact, err := p.parseMapping(child, &firstEntry{rawKey, rest, index, comment})
		if err != nil {
			return nil, err
		}
		finished, err := p.finish(compact, anchor, tag, line)
		if err != nil {
			return nil, err
		}
		return &SequenceItem{Value: finished}, nil
	}
	if strings.HasPrefix(body, "|") || strings.HasPrefix(body, ">") {
		node, err := p.parseBlockScalar(body, indent, index, tag)
		if err != nil {
			return nil, err
		}
		p.bind(anchor, node)
		return &SequenceItem{Value: node, Trailing: comment}, nil
	}
	if strings.HasPrefix(body, "[") || strings.HasPrefix(body, "{") {
		node, err := p.parseFlowAt(body, index)
		if err != nil {
			return nil, err
		}
		if err := p.rejectContinuation(indent, line); err != nil {
			return nil, err
		}
		finished, err := p.finish(node, anchor, tag, line)
		if err != nil {
			return nil, err
		}
		return &SequenceItem{Value: finished, Trailing: comment}, nil
	}
	node, err := p.parsePlain(body, indent, index, tag)
	if err != nil {
		return nil, err
	}
	p.bind(anchor, node)
	return &SequenceItem{Value: node, Trailing: comment}, nil
}

func (p *parser) parseFlowAt(text string, index int) (Node, error) {
	chunk := text
	cursor := index
	for !flowBalanced(chunk) {
		cursor++
		if cursor >= len(p.lines) {
			return nil, &Error{Kind: KindSyntax, Line: index + 1, Message: "流式集合未闭合"}
		}
		part, _ := splitComment(strings.TrimSpace(p.lines[cursor]))
		chunk += " " + part
	}
	parser := &flowParser{text: chunk, line: index + 1, anchors: p.anchors}
	node, err := parser.parse()
	if err != nil {
		return nil, err
	}
	if parser.pos != len(chunk) {
		return nil, &Error{Kind: KindSyntax, Line: index + 1, Message: "流式集合之后还有多余内容"}
	}
	p.pos = cursor + 1
	return node, nil
}

func (p *parser) parseBlockScalar(header string, parent, index int, tag string) (Node, error) {
	if tag != "" && tag != "!!str" {
		return nil, &Error{Kind: KindSyntax, Line: index + 1, Message: "标签 " + tag + " 不能用于块标量"}
	}
	style := header[0]
	suffix := strings.TrimSpace(header[1:])
	chomp := byte(0)
	explicit := 0
	for _, char := range suffix {
		switch {
		case char == '+' || char == '-':
			if chomp != 0 {
				return nil, &Error{Kind: KindSyntax, Line: index + 1, Message: "块标量只能有一个截断指示符"}
			}
			chomp = byte(char)
		case char >= '1' && char <= '9':
			explicit = int(char - '0')
		default:
			return nil, &Error{Kind: KindSyntax, Line: index + 1, Message: fmt.Sprintf("块标量指示符 `%s` 不合法", suffix)}
		}
	}
	cursor := index + 1
	var collected []string
	for cursor < len(p.lines) {
		line := p.lines[cursor]
		if isBlank(line) {
			collected = append(collected, "")
			cursor++
			continue
		}
		column := len(line) - len(strings.TrimLeft(line, " "))
		if column <= parent {
			break
		}
		collected = append(collected, line)
		cursor++
	}
	if chomp != '+' {
		trimmed := 0
		for len(collected) > 0 && collected[len(collected)-1] == "" {
			collected = collected[:len(collected)-1]
			trimmed++
		}
		cursor -= trimmed
	}
	hasContent := false
	for _, line := range collected {
		if strings.TrimSpace(line) != "" {
			hasContent = true
			break
		}
	}
	if !hasContent {
		p.pos = index + 1
		return &Scalar{Value: ""}, nil
	}
	contentIndent := parent + explicit
	if explicit == 0 {
		contentIndent = -1
		for _, line := range collected {
			if strings.TrimSpace(line) == "" {
				continue
			}
			column := len(line) - len(strings.TrimLeft(line, " "))
			if contentIndent < 0 || column < contentIndent {
				contentIndent = column
			}
		}
	}
	body := make([]string, 0, len(collected))
	for _, line := range collected {
		if line == "" {
			body = append(body, "")
		} else {
			cut := contentIndent
			if cut > len(line) {
				cut = len(line)
			}
			body = append(body, line[cut:])
		}
	}
	text := strings.Join(body, "\n")
	if style == '>' {
		text = fold(body)
	}
	p.pos = cursor
	return &Scalar{Value: chompValue(text, chomp)}, nil
}

func chompValue(text string, chomp byte) string {
	body := strings.TrimRight(text, "\n")
	switch chomp {
	case '-':
		return body
	case '+':
		return text + "\n"
	default:
		return body + "\n"
	}
}

func fold(lines []string) string {
	var builder strings.Builder
	previous := ""
	for _, line := range lines {
		if line == "" {
			builder.WriteString("\n")
		} else if previous == "" {
			builder.WriteString(line)
		} else {
			builder.WriteString(" ")
			builder.WriteString(line)
		}
		previous = line
	}
	return builder.String()
}

type flowParser struct {
	text    string
	line    int
	pos     int
	anchors map[string]Node
}

func (p *flowParser) parse() (Node, error) {
	return p.value(false)
}

func (p *flowParser) skip() {
	for p.pos < len(p.text) && (p.text[p.pos] == ' ' || p.text[p.pos] == '\t') {
		p.pos++
	}
}

// readPropertiesFlow 读取流式值前的 `&anchor` / `!tag`。
func (p *flowParser) readPropertiesFlow() (string, string, error) {
	anchor, tag := "", ""
	p.skip()
	for p.pos < len(p.text) && (p.text[p.pos] == '&' || p.text[p.pos] == '!') {
		terminators := " \t[]{},:"
		if p.text[p.pos] == '!' {
			terminators = " \t[]{},"
		}
		tail := p.text[p.pos+1:]
		end := len(tail)
		if index := strings.IndexAny(tail, terminators); index >= 0 {
			end = index
		}
		if p.text[p.pos] == '&' {
			token := p.text[p.pos+1 : p.pos+1+end]
			if token == "" {
				return "", "", &Error{Kind: KindSyntax, Line: p.line, Message: "锚点名不能为空"}
			}
			if anchor != "" {
				return "", "", &Error{Kind: KindSyntax, Line: p.line, Message: "重复的锚点"}
			}
			anchor = token
		} else {
			token := p.text[p.pos : p.pos+1+end]
			if token == "!" {
				return "", "", &Error{Kind: KindSyntax, Line: p.line, Message: "标签不能为空"}
			}
			if tag != "" {
				return "", "", &Error{Kind: KindSyntax, Line: p.line, Message: "重复的标签"}
			}
			if !coreTags[token] {
				return "", "", &Error{Kind: KindUnsupported, Line: p.line, Message: "标签 " + token + " 未实现"}
			}
			tag = token
		}
		p.pos += 1 + end
		p.skip()
	}
	return anchor, tag, nil
}

// finishFlow 校验流式容器标签并登记锚点。
func (p *flowParser) finishFlow(node Node, anchor, tag string) (Node, error) {
	if tag != "" {
		if _, ok := node.(*Mapping); ok && tag != "!!map" {
			return nil, &Error{Kind: KindSyntax, Line: p.line, Message: "标签 " + tag + " 与节点形状不符"}
		}
		if _, ok := node.(*Sequence); ok && tag != "!!seq" {
			return nil, &Error{Kind: KindSyntax, Line: p.line, Message: "标签 " + tag + " 与节点形状不符"}
		}
	}
	if anchor != "" {
		p.anchors[anchor] = node
	}
	return node, nil
}

func (p *flowParser) value(key bool) (Node, error) {
	p.skip()
	anchor, tag, err := p.readPropertiesFlow()
	if err != nil {
		return nil, err
	}
	p.skip()
	if p.pos >= len(p.text) {
		return nil, &Error{Kind: KindSyntax, Line: p.line, Message: "流式集合意外结束"}
	}
	char := p.text[p.pos]
	if (char == ',' || char == ']' || char == '}' || (key && char == ':')) && (anchor != "" || tag != "") {
		node := &Scalar{}
		if anchor != "" {
			p.anchors[anchor] = node
		}
		return node, nil
	}
	if char == '*' {
		tail := p.text[p.pos+1:]
		end := len(tail)
		if index := strings.IndexAny(tail, " \t[]{},:"); index >= 0 {
			end = index
		}
		name := p.text[p.pos+1 : p.pos+1+end]
		if name == "" {
			return nil, &Error{Kind: KindSyntax, Line: p.line, Message: "别名之后还有内容"}
		}
		if tag != "" {
			return nil, &Error{Kind: KindSyntax, Line: p.line, Message: "别名不能带标签"}
		}
		node, ok := p.anchors[name]
		if !ok {
			return nil, &Error{Kind: KindSyntax, Line: p.line, Message: "未知别名: " + name}
		}
		if anchor != "" {
			p.anchors[anchor] = node
		}
		p.pos += 1 + end
		return node, nil
	}
	if char == '[' {
		sequence, err := p.sequence()
		if err != nil {
			return nil, err
		}
		return p.finishFlow(sequence, anchor, tag)
	}
	if char == '{' {
		mapping, err := p.mapping()
		if err != nil {
			return nil, err
		}
		return p.finishFlow(mapping, anchor, tag)
	}
	if char == '\'' || char == '"' {
		start := p.pos
		p.pos++
		for p.pos < len(p.text) {
			current := p.text[p.pos]
			if char == '\'' && current == '\'' {
				if p.pos+1 < len(p.text) && p.text[p.pos+1] == '\'' {
					p.pos += 2
					continue
				}
				p.pos++
				break
			}
			if char == '"' && current == '\\' {
				p.pos += 2
				continue
			}
			if char == '"' && current == '"' {
				p.pos++
				break
			}
			p.pos++
		}
		value, err := scalarFromText(p.text[start:p.pos], p.line, tag)
		if err != nil {
			return nil, err
		}
		node := &Scalar{Value: value}
		if anchor != "" {
			p.anchors[anchor] = node
		}
		return node, nil
	}
	start := p.pos
	for p.pos < len(p.text) {
		current := p.text[p.pos]
		if current == ',' || current == ']' || current == '}' || (key && current == ':') {
			break
		}
		p.pos++
	}
	raw := strings.TrimSpace(p.text[start:p.pos])
	if raw == "" {
		return nil, &Error{Kind: KindSyntax, Line: p.line, Message: "流式集合里的标量为空"}
	}
	value, err := scalarFromText(raw, p.line, tag)
	if err != nil {
		return nil, err
	}
	node := &Scalar{Value: value}
	if anchor != "" {
		p.anchors[anchor] = node
	}
	return node, nil
}

func (p *flowParser) sequence() (*Sequence, error) {
	p.pos++
	sequence := &Sequence{}
	for {
		p.skip()
		if p.pos >= len(p.text) {
			return nil, &Error{Kind: KindSyntax, Line: p.line, Message: "流式序列未闭合"}
		}
		if p.text[p.pos] == ']' {
			p.pos++
			return sequence, nil
		}
		item, err := p.value(false)
		if err != nil {
			return nil, err
		}
		sequence.Items = append(sequence.Items, SequenceItem{Value: item})
		p.skip()
		if p.pos < len(p.text) && p.text[p.pos] == ',' {
			p.pos++
			p.skip()
			if p.pos < len(p.text) && p.text[p.pos] == ']' {
				p.pos++
				return sequence, nil
			}
		} else if p.pos < len(p.text) && p.text[p.pos] == ']' {
			p.pos++
			return sequence, nil
		} else {
			return nil, &Error{Kind: KindSyntax, Line: p.line, Message: "流式序列缺 `,` 或 `]`"}
		}
	}
}

func (p *flowParser) mapping() (*Mapping, error) {
	p.pos++
	mapping := &Mapping{}
	explicit := map[string]bool{}
	merged := map[string]int{}
	for {
		p.skip()
		if p.pos >= len(p.text) {
			return nil, &Error{Kind: KindSyntax, Line: p.line, Message: "流式映射未闭合"}
		}
		if p.text[p.pos] == '}' {
			p.pos++
			return mapping, nil
		}
		quoted := p.text[p.pos] == '\'' || p.text[p.pos] == '"'
		keyNode, err := p.value(true)
		if err != nil {
			return nil, err
		}
		scalar, ok := keyNode.(*Scalar)
		if !ok {
			return nil, &Error{Kind: KindUnsupported, Line: p.line, Message: "非标量键未实现"}
		}
		key := scalarKey(scalar.Value)
		if !quoted && isExplicitKey(key) {
			return nil, &Error{Kind: KindUnsupported, Line: p.line, Message: "流式复杂键未实现"}
		}
		p.skip()
		if p.pos >= len(p.text) || p.text[p.pos] != ':' {
			return nil, &Error{Kind: KindSyntax, Line: p.line, Message: "流式映射缺 `:`"}
		}
		p.pos++
		value, err := p.value(false)
		if err != nil {
			return nil, err
		}
		if key == "<<" && !quoted {
			sources, err := mergeSources(value, p.line)
			if err != nil {
				return nil, err
			}
			mergeInto(mapping, sources, explicit, merged)
		} else if err := placeEntry(mapping, MappingEntry{Key: key, Value: value}, explicit, merged, p.line); err != nil {
			return nil, err
		}
		p.skip()
		if p.pos < len(p.text) && p.text[p.pos] == ',' {
			p.pos++
			p.skip()
			if p.pos < len(p.text) && p.text[p.pos] == '}' {
				p.pos++
				return mapping, nil
			}
		} else if p.pos < len(p.text) && p.text[p.pos] == '}' {
			p.pos++
			return mapping, nil
		} else {
			return nil, &Error{Kind: KindSyntax, Line: p.line, Message: "流式映射缺 `,` 或 `}`"}
		}
	}
}

func scalarKey(value any) string {
	switch typed := value.(type) {
	case nil:
		return "null"
	case string:
		return typed
	default:
		return inlineScalar(value)
	}
}

func emitRoot(root Node, lines *[]string) {
	switch node := root.(type) {
	case *Mapping:
		if len(node.Entries) == 0 {
			*lines = append(*lines, "{}"+trailingText(node.Trailing))
			return
		}
		emitMapping(node, 0, lines, "", -1, node.Trailing)
	case *Sequence:
		if len(node.Items) == 0 {
			*lines = append(*lines, "[]"+trailingText(node.Trailing))
			return
		}
		emitSequence(node, 0, lines, node.Trailing)
	case *Scalar:
		if text, ok := blockScalarText(node.Value); ok {
			emitBlockScalar(text, "", trailingText(node.Trailing), lines, 2)
			return
		}
		*lines = append(*lines, inlineScalar(node.Value)+trailingText(node.Trailing))
	}
}

func emitMapping(mapping *Mapping, indent int, lines *[]string, firstPrefix string, headIndent int, firstTrailing string) {
	indentText := strings.Repeat(" ", indent)
	for position, entry := range mapping.Entries {
		compact := position == 0 && firstPrefix != ""
		base := indentText
		if compact {
			base = firstPrefix
		}
		commentsIndent := indent
		if compact && headIndent >= 0 {
			commentsIndent = headIndent
		}
		emitComments(entry.Head, commentsIndent, lines)
		key := formatKey(entry.Key)
		comment := entry.Trailing
		if position == 0 && comment == "" {
			comment = firstTrailing
		}
		suffix := trailingText(comment)
		switch value := entry.Value.(type) {
		case *Scalar:
			if text, ok := blockScalarText(value.Value); ok {
				emitBlockScalar(text, base+key+": ", suffix, lines, indent+2)
			} else {
				*lines = append(*lines, base+key+": "+inlineScalar(value.Value)+suffix)
			}
		case *Mapping:
			if len(value.Entries) == 0 {
				*lines = append(*lines, base+key+": {}"+suffix)
				continue
			}
			*lines = append(*lines, base+key+":"+suffix)
			emitMapping(value, indent+2, lines, "", -1, "")
		case *Sequence:
			if len(value.Items) == 0 {
				*lines = append(*lines, base+key+": []"+suffix)
				continue
			}
			*lines = append(*lines, base+key+":"+suffix)
			emitSequence(value, indent+2, lines, "")
		}
	}
}

func emitSequence(sequence *Sequence, indent int, lines *[]string, firstTrailing string) {
	prefix := strings.Repeat(" ", indent)
	for position, item := range sequence.Items {
		emitComments(item.Head, indent, lines)
		comment := item.Trailing
		if position == 0 && comment == "" {
			comment = firstTrailing
		}
		suffix := trailingText(comment)
		switch value := item.Value.(type) {
		case *Mapping:
			if len(value.Entries) > 0 && comment == "" {
				emitMapping(value, indent+2, lines, prefix+"- ", indent, "")
				continue
			}
			*lines = append(*lines, prefix+"-"+suffix)
			if len(value.Entries) == 0 {
				*lines = append(*lines, strings.Repeat(" ", indent+2)+"{}")
			} else {
				emitMapping(value, indent+2, lines, "", -1, "")
			}
		case *Sequence:
			if len(value.Items) == 0 {
				*lines = append(*lines, prefix+"- []"+suffix)
				continue
			}
			*lines = append(*lines, prefix+"-"+suffix)
			emitSequence(value, indent+2, lines, "")
		case *Scalar:
			if text, ok := blockScalarText(value.Value); ok {
				emitBlockScalar(text, prefix+"- ", suffix, lines, indent+2)
			} else {
				*lines = append(*lines, prefix+"- "+inlineScalar(value.Value)+suffix)
			}
		}
	}
}

func emitComments(comments []string, indent int, lines *[]string) {
	prefix := strings.Repeat(" ", indent)
	for _, comment := range comments {
		if comment == "" {
			*lines = append(*lines, "")
		} else {
			*lines = append(*lines, prefix+comment)
		}
	}
}

func trailingText(comment string) string {
	if comment == "" {
		return ""
	}
	return "  " + comment
}

func blockScalarText(value any) (string, bool) {
	text, ok := value.(string)
	if !ok || !strings.Contains(text, "\n") || strings.HasSuffix(text, "\n\n") || strings.Trim(text, "\n") == "" {
		return "", false
	}
	for _, char := range text {
		if char != '\n' && char != '\t' && char < ' ' {
			return "", false
		}
	}
	return text, true
}

func emitBlockScalar(value, prefix, suffix string, lines *[]string, contentIndent int) {
	body := strings.TrimRight(value, "\n")
	indicator := "|-"
	if len(value)-len(body) == 1 {
		indicator = "|"
	}
	*lines = append(*lines, prefix+indicator+suffix)
	contentPrefix := strings.Repeat(" ", contentIndent)
	for _, part := range strings.Split(body, "\n") {
		if part == "" {
			*lines = append(*lines, "")
		} else {
			*lines = append(*lines, contentPrefix+part)
		}
	}
}

func inlineScalar(value any) string {
	switch typed := value.(type) {
	case nil:
		return "null"
	case bool:
		if typed {
			return "true"
		}
		return "false"
	case int64:
		return strconv.FormatInt(typed, 10)
	case float64:
		return formatFloat(typed)
	case Date:
		return typed.String()
	case string:
		return formatString(typed, false)
	default:
		panic(fmt.Sprintf("无法写出的类型: %T", value))
	}
}

func formatFloat(value float64) string {
	switch {
	case math.IsNaN(value):
		return ".nan"
	case math.IsInf(value, 1):
		return ".inf"
	case math.IsInf(value, -1):
		return "-.inf"
	}
	// 与 Python repr(float) 同口径: 十进制指数在 [-4, 16) 用定点, 其余用科学计数法。
	// `e` 格式必定带指数, 故此处直接切分; Atoi 的失败分支不会发生。
	text := strconv.FormatFloat(value, 'e', -1, 64)
	exponentAt := strings.IndexByte(text, 'e')
	mantissa := text[:exponentAt]
	exponent, _ := strconv.Atoi(text[exponentAt+1:])
	if exponent < -4 || exponent >= 16 {
		return text
	}
	sign := ""
	if strings.HasPrefix(mantissa, "-") {
		sign = "-"
		mantissa = mantissa[1:]
	}
	digits := strings.Replace(mantissa, ".", "", 1)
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
	if !strings.Contains(fixed, ".") {
		fixed += ".0"
	}
	return sign + fixed
}

func formatKey(key string) string {
	return formatString(key, true)
}

func formatString(text string, key bool) string {
	if plainSafe(text, key) {
		return text
	}
	var out strings.Builder
	out.WriteByte('"')
	for _, char := range text {
		switch char {
		case '\\':
			out.WriteString("\\\\")
		case '"':
			out.WriteString("\\\"")
		case '\x00':
			out.WriteString("\\0")
		case '\x07':
			out.WriteString("\\a")
		case '\x08':
			out.WriteString("\\b")
		case '\t':
			out.WriteString("\\t")
		case '\n':
			out.WriteString("\\n")
		case '\x0b':
			out.WriteString("\\v")
		case '\x0c':
			out.WriteString("\\f")
		case '\r':
			out.WriteString("\\r")
		case '\x1b':
			out.WriteString("\\e")
		default:
			if char < ' ' {
				out.WriteString(fmt.Sprintf("\\u%04x", char))
			} else {
				out.WriteRune(char)
			}
		}
	}
	out.WriteByte('"')
	return out.String()
}

func plainSafe(text string, key bool) bool {
	if text == "" || text != strings.TrimSpace(text) {
		return false
	}
	for _, char := range text {
		if char < ' ' || char == 0x7f {
			return false
		}
	}
	if _, err := resolvePlain(text, 0); err != nil {
		return false
	}
	if value, _ := resolvePlain(text, 0); value != text {
		return false
	}
	first := text[0]
	if strings.ContainsRune(inlineStart, rune(first)) {
		return false
	}
	last := text[len(text)-1]
	if strings.ContainsRune(trailingQuotes, rune(last)) {
		return false
	}
	if strings.Contains(text, ": ") || strings.Contains(text, " #") {
		return false
	}
	if key && strings.Contains(text, ":") {
		return false
	}
	return true
}
