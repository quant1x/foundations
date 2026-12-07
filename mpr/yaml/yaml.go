// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

// Package yaml 提供 YAML 读取与保注释格式化, 语义以 `mpr/yaml/yaml.py` 为准。
//
// 读入 YAML 文本得到 [Document]: 数据是普通 Go 值 (`[]Pair` / `[]any` / 标量), 注释与空行按
// 「文件首、条目之间、条目行尾、文件尾」四种位置保留。写出时按统一版式重新排版, 注释落回原来的
// 条目, 因此「读 → 写 → 再读」数据不变、重复格式化逐字节一致。
//
// 只覆盖配置型 YAML 的常用子集: 块映射 / 块序列 (含无缩进序列)、流式映射与序列、单双引号、
// 字面与折叠块标量、跨行裸标量, 以及 null / 布尔 / 整数 / 浮点数。**不**实现锚点与别名、标签、
// 多文档、复杂键, 命中时返回 [KindUnsupported]; 多行引号标量按语法错误拒绝。整数按 int64 承载,
// 超出范围报错; 其余标量语义与 Python spec 一致。规则口径见同目录 `yaml.md`。
package yaml

import (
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
	case nil, bool, int64, float64, string:
		return &Scalar{Value: typed}, nil
	default:
		return nil, fmt.Errorf("无法写出的类型: %T", value)
	}
}

// Loads 解析 YAML 文本, 保留注释与空行位置。
func Loads(text string) (*Document, error) {
	parser := &parser{lines: splitLines(text)}
	return parser.parse()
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
	return text, nil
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

func scalarFromText(text string, line int) (any, error) {
	text = strings.TrimSpace(text)
	if strings.HasPrefix(text, "&") || strings.HasPrefix(text, "*") || strings.HasPrefix(text, "!") {
		return nil, &Error{Kind: KindUnsupported, Line: line, Message: text[:1] + " 开头的锚点 / 别名 / 标签未实现"}
	}
	if strings.HasPrefix(text, "'") {
		return unquoteSingle(text, line)
	}
	if strings.HasPrefix(text, "\"") {
		return unquoteDouble(text, line)
	}
	return resolvePlain(text, line)
}

type firstItem struct {
	text     string
	index    int
	trailing string
}

type parser struct {
	lines []string
	pos   int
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
	if content == "---" || content == "..." || strings.HasPrefix(content, "--- ") {
		return nil, &Error{Kind: KindUnsupported, Line: index + 1, Message: "多文档未实现"}
	}
	if strings.HasPrefix(content, "%") {
		return nil, &Error{Kind: KindUnsupported, Line: index + 1, Message: "指令未实现"}
	}
	if strings.HasPrefix(content, "? ") {
		return nil, &Error{Kind: KindUnsupported, Line: index + 1, Message: "复杂键未实现"}
	}
	if isSequenceLine(content) {
		return p.parseSequence(indent, nil)
	}
	if strings.HasPrefix(content, "[") || strings.HasPrefix(content, "{") {
		node, err := p.parseFlowAt(content, index)
		if err != nil {
			return nil, err
		}
		switch typed := node.(type) {
		case *Mapping:
			typed.Trailing = trailing
		case *Sequence:
			typed.Trailing = trailing
		}
		return node, nil
	}
	if strings.HasPrefix(content, "|") || strings.HasPrefix(content, ">") {
		return p.parseBlockScalar(content, indent, index)
	}
	if _, _, ok := splitKey(content); ok {
		return p.parseMapping(indent, nil)
	}
	value, err := p.parsePlain(content, indent, index)
	if err != nil {
		return nil, err
	}
	return &Scalar{Value: value, Trailing: trailing}, nil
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

func (p *parser) parseMapping(indent int, first *firstEntry) (*Mapping, error) {
	mapping := &Mapping{}
	seen := map[string]bool{}
	if first != nil {
		entry, err := p.parseEntry(first.rawKey, first.rest, indent, first.index, first.trailing)
		if err != nil {
			return nil, err
		}
		seen[entry.Key] = true
		mapping.Entries = append(mapping.Entries, *entry)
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
		rawKey, rest, ok := splitKey(content)
		if !ok {
			return nil, &Error{Kind: KindSyntax, Line: index + 1, Message: "此处应为映射键"}
		}
		head := p.takePending(index)
		entry, err := p.parseEntry(rawKey, rest, indent, index, inlineComment)
		if err != nil {
			return nil, err
		}
		if seen[entry.Key] {
			return nil, &Error{Kind: KindSyntax, Line: index + 1, Message: "键重复: " + entry.Key}
		}
		seen[entry.Key] = true
		entry.Head = head
		mapping.Entries = append(mapping.Entries, *entry)
	}
	return mapping, nil
}

func (p *parser) parseEntry(rawKey, rest string, indent, index int, trailing string) (*MappingEntry, error) {
	key, err := p.parseKey(rawKey, index+1)
	if err != nil {
		return nil, err
	}
	if key == "<<" {
		return nil, &Error{Kind: KindUnsupported, Line: index + 1, Message: "合并键 `<<` 未实现"}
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
	if strings.HasPrefix(text, "'") {
		return unquoteSingle(text, line)
	}
	if strings.HasPrefix(text, "\"") {
		return unquoteDouble(text, line)
	}
	if strings.HasPrefix(text, "&") || strings.HasPrefix(text, "*") || strings.HasPrefix(text, "!") ||
		strings.HasPrefix(text, "[") || strings.HasPrefix(text, "{") {
		return "", &Error{Kind: KindUnsupported, Line: line, Message: "非标量键未实现"}
	}
	return text, nil
}

func (p *parser) parseValue(rest string, indent, index int) (Node, error) {
	line := index + 1
	if rest == "" {
		following := p.peekContent()
		if following >= 0 {
			column, err := leadingSpaces(p.lines[following], following+1)
			if err != nil {
				return nil, err
			}
			if column > indent {
				return p.parseNode(column, following)
			}
			if column == indent && isSequenceLine(strings.TrimSpace(p.lines[following])) {
				return p.parseSequence(indent, nil)
			}
		}
		return &Scalar{}, nil
	}
	if strings.HasPrefix(rest, "|") || strings.HasPrefix(rest, ">") {
		return p.parseBlockScalar(rest, indent, index)
	}
	if strings.HasPrefix(rest, "[") || strings.HasPrefix(rest, "{") {
		node, err := p.parseFlowAt(rest, index)
		if err != nil {
			return nil, err
		}
		if err := p.rejectContinuation(indent, line); err != nil {
			return nil, err
		}
		return node, nil
	}
	value, err := p.parsePlain(rest, indent, index)
	if err != nil {
		return nil, err
	}
	return &Scalar{Value: value}, nil
}

func (p *parser) parsePlain(text string, parent, index int) (any, error) {
	if strings.HasPrefix(text, "'") || strings.HasPrefix(text, "\"") {
		p.pos = index + 1
		return scalarFromText(text, index+1)
	}
	if strings.HasPrefix(text, "&") || strings.HasPrefix(text, "*") || strings.HasPrefix(text, "!") {
		return nil, &Error{Kind: KindUnsupported, Line: index + 1, Message: text[:1] + " 开头的锚点 / 别名 / 标签未实现"}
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
		return resolvePlain(text, index+1)
	}
	p.pos = cursor
	return strings.TrimRight(fold(pieces), "\n"), nil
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
	if content == "" {
		p.pos = index + 1
		var value Node = &Scalar{}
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
				value = nested
			}
		}
		return &SequenceItem{Value: value, Trailing: comment}, nil
	}
	if isSequenceLine(content) {
		p.pos = index
		nested, err := p.parseSequence(child, &firstItem{strings.TrimLeft(content[1:], " "), index, comment})
		if err != nil {
			return nil, err
		}
		return &SequenceItem{Value: nested}, nil
	}
	if rawKey, rest, ok := splitKey(content); ok {
		p.pos = index
		compact, err := p.parseMapping(child, &firstEntry{rawKey, rest, index, comment})
		if err != nil {
			return nil, err
		}
		return &SequenceItem{Value: compact}, nil
	}
	if strings.HasPrefix(content, "|") || strings.HasPrefix(content, ">") {
		scalar, err := p.parseBlockScalar(content, indent, index)
		if err != nil {
			return nil, err
		}
		return &SequenceItem{Value: scalar, Trailing: comment}, nil
	}
	if strings.HasPrefix(content, "[") || strings.HasPrefix(content, "{") {
		node, err := p.parseFlowAt(content, index)
		if err != nil {
			return nil, err
		}
		if err := p.rejectContinuation(indent, index+1); err != nil {
			return nil, err
		}
		return &SequenceItem{Value: node, Trailing: comment}, nil
	}
	value, err := p.parsePlain(content, indent, index)
	if err != nil {
		return nil, err
	}
	return &SequenceItem{Value: &Scalar{Value: value}, Trailing: comment}, nil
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
	parser := &flowParser{text: chunk, line: index + 1}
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

func (p *parser) parseBlockScalar(header string, parent, index int) (Node, error) {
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
	text string
	line int
	pos  int
}

func (p *flowParser) parse() (Node, error) {
	return p.value(false)
}

func (p *flowParser) skip() {
	for p.pos < len(p.text) && (p.text[p.pos] == ' ' || p.text[p.pos] == '\t') {
		p.pos++
	}
}

func (p *flowParser) value(key bool) (Node, error) {
	p.skip()
	if p.pos >= len(p.text) {
		return nil, &Error{Kind: KindSyntax, Line: p.line, Message: "流式集合意外结束"}
	}
	char := p.text[p.pos]
	if char == '[' {
		return p.sequence()
	}
	if char == '{' {
		return p.mapping()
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
		value, err := scalarFromText(p.text[start:p.pos], p.line)
		if err != nil {
			return nil, err
		}
		return &Scalar{Value: value}, nil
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
	value, err := scalarFromText(raw, p.line)
	if err != nil {
		return nil, err
	}
	return &Scalar{Value: value}, nil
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
	seen := map[string]bool{}
	for {
		p.skip()
		if p.pos >= len(p.text) {
			return nil, &Error{Kind: KindSyntax, Line: p.line, Message: "流式映射未闭合"}
		}
		if p.text[p.pos] == '}' {
			p.pos++
			return mapping, nil
		}
		keyNode, err := p.value(true)
		if err != nil {
			return nil, err
		}
		scalar, ok := keyNode.(*Scalar)
		if !ok {
			return nil, &Error{Kind: KindUnsupported, Line: p.line, Message: "非标量键未实现"}
		}
		key := scalarKey(scalar.Value)
		if seen[key] {
			return nil, &Error{Kind: KindSyntax, Line: p.line, Message: "键重复: " + key}
		}
		seen[key] = true
		p.skip()
		if p.pos >= len(p.text) || p.text[p.pos] != ':' {
			return nil, &Error{Kind: KindSyntax, Line: p.line, Message: "流式映射缺 `:`"}
		}
		p.pos++
		value, err := p.value(false)
		if err != nil {
			return nil, err
		}
		mapping.Entries = append(mapping.Entries, MappingEntry{Key: key, Value: value})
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
	case int:
		return strconv.Itoa(typed)
	case float64:
		return formatFloat(typed)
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
	text := strconv.FormatFloat(value, 'e', -1, 64)
	parts := strings.SplitN(text, "e", 2)
	if len(parts) != 2 {
		return text
	}
	exponent, err := strconv.Atoi(parts[1])
	if err != nil || exponent < -4 || exponent >= 16 {
		return text
	}
	mantissa := parts[0]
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
