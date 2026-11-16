// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

// Package flag 提供 Go flag 语义的命令行解析, 与 Python spec `mpr/flag/flag.py` 同口径。
//
// 解析规则: `-name` 与 `--name` 等价, 值写在 `=` 之后或紧跟下一个参数; 布尔 flag 省略取值即为真;
// 遇到第一个非 flag 参数或 `--` 即停止解析, 其余原样留给调用方。
package flag

import (
	"errors"
	"fmt"
	"io"
	"math"
	"os"
	"sort"
	"strconv"
	"strings"
)

// ErrorHandling 对应 Python 的 ErrorHandling。
type ErrorHandling int

const (
	// ContinueOnError 打印错误与 usage 后返回 error。
	ContinueOnError ErrorHandling = iota
	// ExitOnError 打印错误与 usage 后退出: 帮助为 0, 解析失败为 2。
	ExitOnError
	// PanicOnError 打印错误与 usage 后 panic。
	PanicOnError
)

// ErrHelp 是 `-h` / `-help` 请求帮助时返回的错误; usage 已打印。
var ErrHelp = errors.New("flag: help requested")

var (
	errParse = errors.New("parse error")
	errRange = errors.New("value out of range")
)

// Value 是 flag 取值的统一接口, 对应 Go 标准库的 flag.Value。
type Value interface {
	// String 返回当前值的字符串形式。
	String() string
	// Set 解析并写入取值; 非法输入返回 error。
	Set(string) error
}

// boolFlag 是布尔取值: IsBoolFlag 为真时允许省略取值。
type boolFlag interface {
	Value
	IsBoolFlag() bool
}

// zeroStringer 给出取值的零值表示, 用于判断要不要打印默认值。
type zeroStringer interface {
	zeroString() string
}

// defaultQuoter 决定默认值在帮助里要不要加引号。
type defaultQuoter interface {
	quotesDefault() bool
}

// typeNamer 给出帮助里的占位符名(如 string / int), 空串表示不占位。
type typeNamer interface {
	typeName() string
}

// zeroString 取零值表示; 取值没实现 zeroStringer 时给空串。
func zeroString(value Value) string {
	if zero, ok := value.(zeroStringer); ok {
		return zero.zeroString()
	}
	return ""
}

// quotesDefault 判断默认值是否加引号; 未实现 defaultQuoter 按不加引号处理。
func quotesDefault(value Value) bool {
	quoter, ok := value.(defaultQuoter)
	return ok && quoter.quotesDefault()
}

// typeName 取帮助里的占位符名; 未实现 typeNamer 时统一写 value。
func typeName(value Value) string {
	if namer, ok := value.(typeNamer); ok {
		return namer.typeName()
	}
	return "value"
}

// Flag 是注册到 FlagSet 的一项 flag。
type Flag struct {
	Name     string
	Usage    string
	Value    Value
	DefValue string
}

// FlagSet 是一组 flag 及其解析状态, 对应 Go 标准库的 flag.FlagSet。
type FlagSet struct {
	name          string
	errorHandling ErrorHandling
	output        io.Writer
	// Usage 打印全部 flag 的用法; 可在 Init 之后替换。
	Usage  func()
	formal map[string]*Flag
	actual map[string]*Flag
	args   []string
	parsed bool
}

// NewFlagSet 新建解析器; 默认输出到 os.Stderr。
func NewFlagSet(name string, errorHandling ErrorHandling) *FlagSet {
	set := &FlagSet{}
	set.Init(name, errorHandling)
	return set
}

// Init 重置解析器的名字与错误处理方式。
func (f *FlagSet) Init(name string, errorHandling ErrorHandling) {
	f.name = name
	f.errorHandling = errorHandling
	f.formal = make(map[string]*Flag)
	f.actual = make(map[string]*Flag)
	f.args = nil
	f.parsed = false
	f.Usage = f.defaultUsage
}

// Name 返回解析器名。
func (f *FlagSet) Name() string { return f.name }

// ErrorHandling 返回错误处理方式。
func (f *FlagSet) ErrorHandling() ErrorHandling { return f.errorHandling }

// Parsed 报告是否调用过 Parse。
func (f *FlagSet) Parsed() bool { return f.parsed }

// NFlag 返回本次解析实际设置过的 flag 数。
func (f *FlagSet) NFlag() int { return len(f.actual) }

// NArg 返回解析停止后剩余的参数个数。
func (f *FlagSet) NArg() int { return len(f.args) }

// Arg 返回第 i 个剩余参数; 越界时 panic(与标准库一致)。
func (f *FlagSet) Arg(i int) string { return f.args[i] }

// Args 返回解析停止后剩余的参数。
func (f *FlagSet) Args() []string { return f.args }

// Output 返回错误与 usage 的输出去向。
func (f *FlagSet) Output() io.Writer {
	if f.output == nil {
		return os.Stderr
	}
	return f.output
}

// SetOutput 替换错误与 usage 的输出去向。
func (f *FlagSet) SetOutput(output io.Writer) { f.output = output }

// Lookup 按名字取已注册的 flag; 不存在时返回 nil。
func (f *FlagSet) Lookup(name string) *Flag { return f.formal[name] }

// Var 注册自定义取值; 重名时 panic(与标准库一致)。
func (f *FlagSet) Var(value Value, name string, usage string) {
	if _, exists := f.formal[name]; exists {
		message := fmt.Sprintf("flag redefined: %s", name)
		if f.name != "" {
			message = fmt.Sprintf("%s flag redefined: %s", f.name, name)
		}
		fmt.Fprintln(f.Output(), message)
		panic(message)
	}
	f.formal[name] = &Flag{Name: name, Usage: usage, Value: value, DefValue: value.String()}
}

// BoolVar 注册布尔 flag 并绑定到 p。
func (f *FlagSet) BoolVar(p *bool, name string, value bool, usage string) {
	*p = value
	f.Var((*boolValue)(p), name, usage)
}

// Bool 注册布尔 flag, 返回取值指针。
func (f *FlagSet) Bool(name string, value bool, usage string) *bool {
	p := new(bool)
	f.BoolVar(p, name, value, usage)
	return p
}

// StringVar 注册字符串 flag 并绑定到 p。
func (f *FlagSet) StringVar(p *string, name string, value string, usage string) {
	*p = value
	f.Var((*stringValue)(p), name, usage)
}

// String 注册字符串 flag, 返回取值指针。
func (f *FlagSet) String(name string, value string, usage string) *string {
	p := new(string)
	f.StringVar(p, name, value, usage)
	return p
}

// IntVar 注册整数 flag(int64 口径)并绑定到 p。
func (f *FlagSet) IntVar(p *int64, name string, value int64, usage string) {
	*p = value
	f.Var((*int64Value)(p), name, usage)
}

// Int 注册整数 flag(int64 口径), 返回取值指针。
func (f *FlagSet) Int(name string, value int64, usage string) *int64 {
	p := new(int64)
	f.IntVar(p, name, value, usage)
	return p
}

// FloatVar 注册浮点 flag(float64 口径)并绑定到 p。
func (f *FlagSet) FloatVar(p *float64, name string, value float64, usage string) {
	*p = value
	f.Var((*float64Value)(p), name, usage)
}

// Float 注册浮点 flag(float64 口径), 返回取值指针。
func (f *FlagSet) Float(name string, value float64, usage string) *float64 {
	p := new(float64)
	f.FloatVar(p, name, value, usage)
	return p
}

// Func 注册回调 flag; 回调返回 error 表示取值非法。
func (f *FlagSet) Func(name string, usage string, fn func(string) error) {
	f.Var((*funcValue)(&fn), name, usage)
}

// Set 按名字设置取值, 不经过命令行参数。
func (f *FlagSet) Set(name string, value string) error {
	flag, ok := f.formal[name]
	if !ok {
		return fmt.Errorf("no such flag -%s", name)
	}
	if err := flag.Value.Set(value); err != nil {
		return err
	}
	if f.actual == nil {
		f.actual = make(map[string]*Flag)
	}
	f.actual[name] = flag
	return nil
}

// VisitAll 按名字升序遍历全部已注册 flag。
func (f *FlagSet) VisitAll(visit func(*Flag)) {
	names := make([]string, 0, len(f.formal))
	for name := range f.formal {
		names = append(names, name)
	}
	sort.Strings(names)
	for _, name := range names {
		visit(f.formal[name])
	}
}

// Visit 按名字升序遍历本次实际设置过的 flag。
func (f *FlagSet) Visit(visit func(*Flag)) {
	names := make([]string, 0, len(f.actual))
	for name := range f.actual {
		names = append(names, name)
	}
	sort.Strings(names)
	for _, name := range names {
		visit(f.actual[name])
	}
}

// PrintDefaults 打印全部 flag 的用法, 版式与 Go 标准库一致。
func (f *FlagSet) PrintDefaults() {
	names := make([]string, 0, len(f.formal))
	for name := range f.formal {
		names = append(names, name)
	}
	sort.Strings(names)
	for _, name := range names {
		flag := f.formal[name]
		var line strings.Builder
		fmt.Fprintf(&line, "  -%s", flag.Name)
		placeholder, usage := UnquoteUsage(flag)
		if placeholder != "" {
			line.WriteString(" ")
			line.WriteString(placeholder)
		}
		if line.Len() <= 4 {
			line.WriteString("\t")
		} else {
			line.WriteString("\n    \t")
		}
		line.WriteString(strings.ReplaceAll(usage, "\n", "\n    \t"))
		if flag.DefValue != zeroString(flag.Value) {
			if quotesDefault(flag.Value) {
				fmt.Fprintf(&line, " (default %s)", quote(flag.DefValue))
			} else {
				fmt.Fprintf(&line, " (default %s)", flag.DefValue)
			}
		}
		fmt.Fprintln(f.Output(), line.String())
	}
}

// UnquoteUsage 取出 usage 里反引号包住的占位名。
func UnquoteUsage(flag *Flag) (name string, usage string) {
	usage = flag.Usage
	for i := 0; i < len(usage); i++ {
		if usage[i] != '`' {
			continue
		}
		for j := i + 1; j < len(usage); j++ {
			if usage[j] == '`' {
				name = usage[i+1 : j]
				return name, usage[:i] + name + usage[j+1:]
			}
		}
		break
	}
	return typeName(flag.Value), usage
}

// Parse 解析参数。
func (f *FlagSet) Parse(arguments []string) error {
	f.parsed = true
	f.args = arguments
	for {
		seen, err := f.parseOne()
		if seen {
			continue
		}
		if err == nil {
			return nil
		}
		switch f.errorHandling {
		case ContinueOnError:
			return err
		case ExitOnError:
			if errors.Is(err, ErrHelp) {
				os.Exit(0)
			}
			os.Exit(2)
		case PanicOnError:
			panic(err)
		}
		return err
	}
}

// defaultUsage 打印 "Usage of <name>:" 与全部默认值。
func (f *FlagSet) defaultUsage() {
	if f.name == "" {
		fmt.Fprintln(f.Output(), "Usage:")
	} else {
		fmt.Fprintf(f.Output(), "Usage of %s:\n", f.name)
	}
	f.PrintDefaults()
}

// failf 打印错误与用法后返回该错误; 是否退出由 ErrorHandling 决定。
func (f *FlagSet) failf(format string, args ...any) error {
	err := fmt.Errorf(format, args...)
	fmt.Fprintln(f.Output(), err)
	f.Usage()
	return err
}

// parseOne 解析一个选项: 拆出名字与内联值, 按类型写入; 返回 false 表示本词不是选项。
func (f *FlagSet) parseOne() (bool, error) {
	if len(f.args) == 0 {
		return false, nil
	}
	text := f.args[0]
	if len(text) < 2 || text[0] != '-' {
		return false, nil
	}

	minuses := 1
	if text[1] == '-' {
		minuses++
		if len(text) == 2 { // "--" 终止 flag 解析
			f.args = f.args[1:]
			return false, nil
		}
	}

	name := text[minuses:]
	if len(name) == 0 || name[0] == '-' || name[0] == '=' {
		return false, f.failf("bad flag syntax: %s", text)
	}
	f.args = f.args[1:]

	hasValue := false
	value := ""
	for i := 1; i < len(name); i++ { // 等号不能是首字符
		if name[i] == '=' {
			value = name[i+1:]
			hasValue = true
			name = name[:i]
			break
		}
	}

	flag, ok := f.formal[name]
	if !ok {
		if name == "help" || name == "h" {
			f.Usage()
			return false, ErrHelp
		}
		return false, f.failf("flag provided but not defined: -%s", name)
	}

	if boolValue, ok := flag.Value.(boolFlag); ok && boolValue.IsBoolFlag() {
		if hasValue {
			if err := boolValue.Set(value); err != nil {
				return false, f.failf("invalid boolean value %s for -%s: %v", quote(value), name, err)
			}
		} else {
			if err := boolValue.Set("true"); err != nil {
				return false, f.failf("invalid boolean flag %s: %v", name, err)
			}
		}
	} else {
		if !hasValue && len(f.args) > 0 {
			value = f.args[0]
			f.args = f.args[1:]
			hasValue = true
		}
		if !hasValue {
			return false, f.failf("flag needs an argument: -%s", name)
		}
		if err := flag.Value.Set(value); err != nil {
			return false, f.failf("invalid value %s for flag -%s: %v", quote(value), name, err)
		}
	}

	if f.actual == nil {
		f.actual = make(map[string]*Flag)
	}
	f.actual[name] = flag
	return true, nil
}

// quote 给取值加引号, 并转义反斜杠与引号。
func quote(text string) string {
	var builder strings.Builder
	builder.WriteByte('"')
	for _, ch := range text {
		if ch == '\\' || ch == '"' {
			builder.WriteByte('\\')
		}
		builder.WriteRune(ch)
	}
	builder.WriteByte('"')
	return builder.String()
}

// numError 把 strconv 的语法错误与越界错误映射成 errParse / errRange。
func numError(err error) error {
	var numberError *strconv.NumError
	if errors.As(err, &numberError) {
		switch numberError.Err {
		case strconv.ErrSyntax:
			return errParse
		case strconv.ErrRange:
			return errRange
		}
	}
	return err
}

// formatFloat 按 Python repr 口径输出浮点: 特殊值直写, 绝对值过大过小走科学计数。
func formatFloat(value float64) string {
	if math.IsNaN(value) {
		return "NaN"
	}
	if math.IsInf(value, 1) {
		return "+Inf"
	}
	if math.IsInf(value, -1) {
		return "-Inf"
	}
	magnitude := math.Abs(value)
	if magnitude != 0 && (magnitude < 1e-4 || magnitude >= 1e16) {
		return strconv.FormatFloat(value, 'e', -1, 64)
	}
	return strconv.FormatFloat(value, 'f', -1, 64)
}

// boolValue 是 bool 取值的 Value 实现。
type boolValue bool

func (b *boolValue) Set(text string) error {
	value, err := strconv.ParseBool(text)
	if err != nil {
		return errParse
	}
	*b = boolValue(value)
	return nil
}

func (b *boolValue) String() string     { return strconv.FormatBool(bool(*b)) }
func (b *boolValue) IsBoolFlag() bool   { return true }
func (b *boolValue) zeroString() string { return "false" }
func (b *boolValue) typeName() string   { return "" }

// stringValue 是 string 取值的 Value 实现。
type stringValue string

func (s *stringValue) Set(text string) error { *s = stringValue(text); return nil }
func (s *stringValue) String() string        { return string(*s) }
func (s *stringValue) typeName() string      { return "string" }
func (s *stringValue) quotesDefault() bool   { return true }

// int64Value 是 int 取值的 Value 实现(int64 口径)。
type int64Value int64

func (i *int64Value) Set(text string) error {
	value, err := strconv.ParseInt(text, 0, 64)
	if err != nil {
		return numError(err)
	}
	*i = int64Value(value)
	return nil
}

func (i *int64Value) String() string     { return strconv.FormatInt(int64(*i), 10) }
func (i *int64Value) zeroString() string { return "0" }
func (i *int64Value) typeName() string   { return "int" }

// float64Value 是 float 取值的 Value 实现。
type float64Value float64

func (f *float64Value) Set(text string) error {
	value, err := strconv.ParseFloat(text, 64)
	if err != nil {
		return numError(err)
	}
	*f = float64Value(value)
	return nil
}

func (f *float64Value) String() string     { return formatFloat(float64(*f)) }
func (f *float64Value) zeroString() string { return "0" }
func (f *float64Value) typeName() string   { return "float" }

// funcValue 把取值交给自定义函数处理。
type funcValue func(string) error

func (f *funcValue) Set(text string) error { return (*f)(text) }
func (f *funcValue) String() string        { return "" }
