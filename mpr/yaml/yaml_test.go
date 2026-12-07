// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package yaml

import (
	"math"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"testing"
)

const sample = "# 顶部说明\n" +
	"# 第二行\n" +
	"\n" +
	"service: api  # 行尾\n" +
	"ports:\n" +
	"- 80\n" +
	"- 443\n" +
	"# 分组: 数据库\n" +
	"database:\n" +
	"  host: db.local\n" +
	"  # 端口注释\n" +
	"  port: 5432\n" +
	"\n" +
	"  replicas: 2  # 副本\n" +
	"# 尾部\n"

const expected = "# 顶部说明\n" +
	"# 第二行\n" +
	"\n" +
	"service: api  # 行尾\n" +
	"ports:\n" +
	"  - 80\n" +
	"  - 443\n" +
	"# 分组: 数据库\n" +
	"database:\n" +
	"  host: db.local\n" +
	"  # 端口注释\n" +
	"  port: 5432\n" +
	"\n" +
	"  replicas: 2  # 副本\n" +
	"# 尾部\n"

func parsed(t *testing.T, text string) *Document {
	t.Helper()
	document, err := Loads(text)
	if err != nil {
		t.Fatalf("应当解析成功: %v", err)
	}
	return document
}

func lookup(t *testing.T, value any, key string) any {
	t.Helper()
	pairs, ok := value.([]Pair)
	if !ok {
		t.Fatalf("应当是映射: %T", value)
	}
	for _, pair := range pairs {
		if pair.Key == key {
			return pair.Value
		}
	}
	t.Fatalf("缺键: %s", key)
	return nil
}

func mapping(pairs ...Pair) []Pair {
	return pairs
}

func pair(key string, value any) Pair {
	return Pair{Key: key, Value: value}
}

func TestPlainTypes(t *testing.T) {
	document := parsed(t, "a: hello\nb: true\nc: off\nd: 12\ne: -3\nf: 1.5\ng: .inf\nh: ~\ni:\n"+
		"j: 0049\nk: 0x1f\nl: 0o17\nm: 0b101\nn: 1_000\no: 2004-03-31\n")
	value := document.Value()
	checks := map[string]any{
		"a": "hello", "b": true, "c": false, "d": int64(12), "e": int64(-3), "f": 1.5,
		"g": math.Inf(1), "h": nil, "i": nil, "j": "0049", "k": int64(31), "l": int64(15),
		"m": int64(5), "n": int64(1000), "o": Date{Year: 2004, Month: 3, Day: 31},
	}
	for key, want := range checks {
		if got := lookup(t, value, key); !reflect.DeepEqual(got, want) {
			t.Errorf("%s: got %#v want %#v", key, got, want)
		}
	}
}

func TestQuotedStringsKeepType(t *testing.T) {
	value := parsed(t, "a: '1001'\nb: \"true\"\nc: 'it''s'\nd: \"a\\tb\\u4e2d\"\n").Value()
	for key, want := range map[string]string{"a": "1001", "b": "true", "c": "it's", "d": "a\tb中"} {
		if got := lookup(t, value, key); got != want {
			t.Errorf("%s: got %#v want %q", key, got, want)
		}
	}
}

func TestEmptyStringIsNotNull(t *testing.T) {
	value := parsed(t, "a: ''\nb:\n").Value()
	if got := lookup(t, value, "a"); got != "" {
		t.Fatalf("a: got %#v", got)
	}
	if got := lookup(t, value, "b"); got != nil {
		t.Fatalf("b: got %#v", got)
	}
}

func TestSpecialFloatsRoundTrip(t *testing.T) {
	document := parsed(t, "a: .inf\nb: -.inf\nc: .nan\n")
	again := parsed(t, Dumps(document))
	value := again.Value()
	if got := lookup(t, value, "a"); got != math.Inf(1) {
		t.Fatalf("a: got %#v", got)
	}
	if got := lookup(t, value, "b"); got != math.Inf(-1) {
		t.Fatalf("b: got %#v", got)
	}
	if got := lookup(t, value, "c").(float64); !math.IsNaN(got) {
		t.Fatalf("c: got %#v", got)
	}
}

func TestBadQuotesAndEscapes(t *testing.T) {
	for _, text := range []string{"a: 'x\n", "a: \"x\\\"\n", "a: \"\\x1\"\n", "a: \"\\q\"\n", "a: \"\\U00110000\"\n"} {
		if _, err := Loads(text); err == nil {
			t.Errorf("%q 应当报错", text)
		}
	}
}

func TestFlowAnchorUnsupported(t *testing.T) {
	document := parsed(t, "a: [&x]\n")
	items := lookup(t, document.Value(), "a").([]any)
	if len(items) != 1 || items[0] != nil {
		t.Fatalf("got %#v", items)
	}
}

func TestQuotedKeyForms(t *testing.T) {
	value := parsed(t, "\"a\\tb\": 1\n'it''s': 2\n").Value()
	if got := lookup(t, value, "a\tb"); got != int64(1) {
		t.Fatalf("tab key: %#v", got)
	}
	if got := lookup(t, value, "it's"); got != int64(2) {
		t.Fatalf("quote key: %#v", got)
	}
}

func TestIndentlessSequenceAndNestedMapping(t *testing.T) {
	value := parsed(t, "keywords:\n- 现金\n- 存款\nnext:\n  - id: 1\n    name: 甲\n").Value()
	wantKeywords := []any{"现金", "存款"}
	if !reflect.DeepEqual(lookup(t, value, "keywords"), wantKeywords) {
		t.Fatalf("keywords: %#v", lookup(t, value, "keywords"))
	}
	wantNext := []any{mapping(pair("id", int64(1)), pair("name", "甲"))}
	if !reflect.DeepEqual(lookup(t, value, "next"), wantNext) {
		t.Fatalf("next: %#v", lookup(t, value, "next"))
	}
}

func TestSequenceSpacingSetsIndent(t *testing.T) {
	value := parsed(t, "-   a: 1\n    b: 2\n").Value()
	want := []any{mapping(pair("a", int64(1)), pair("b", int64(2)))}
	if !reflect.DeepEqual(value, want) {
		t.Fatalf("got %#v want %#v", value, want)
	}
}

func TestFlowCollectionsMultiline(t *testing.T) {
	value := parsed(t, "a: {x: 1, y: [1, 2,],}\nb: [\n  {label: 甲, accounts: [\"1001\"]},\n  {label: 乙}\n]\n").Value()
	wantA := mapping(pair("x", int64(1)), pair("y", []any{int64(1), int64(2)}))
	if !reflect.DeepEqual(lookup(t, value, "a"), wantA) {
		t.Fatalf("a: %#v", lookup(t, value, "a"))
	}
	wantB := []any{
		mapping(pair("label", "甲"), pair("accounts", []any{"1001"})),
		mapping(pair("label", "乙")),
	}
	if !reflect.DeepEqual(lookup(t, value, "b"), wantB) {
		t.Fatalf("b: %#v", lookup(t, value, "b"))
	}
}

func TestEmptyCollections(t *testing.T) {
	document := parsed(t, "a: {}\nb: []\n")
	want := mapping(pair("a", []Pair{}), pair("b", []any{}))
	if !reflect.DeepEqual(document.Value(), want) {
		t.Fatalf("got %#v", document.Value())
	}
	if got := Dumps(document); got != "a: {}\nb: []\n" {
		t.Fatalf("got %q", got)
	}
}

func TestMultilinePlainScalarFolds(t *testing.T) {
	value := parsed(t, "a: 第一行\n  第二行\nb: 一\n\n  二\n").Value()
	if got := lookup(t, value, "a"); got != "第一行 第二行" {
		t.Fatalf("a: %#v", got)
	}
	if got := lookup(t, value, "b"); got != "一\n二" {
		t.Fatalf("b: %#v", got)
	}
}

func TestCommentsKeepTheirPositions(t *testing.T) {
	document := parsed(t, sample)
	if got := Dumps(document); got != expected {
		t.Fatalf("got:\n%s\nwant:\n%s", got, expected)
	}
	if got := Dumps(parsed(t, expected)); got != expected {
		t.Fatalf("二次格式化:\n%s", got)
	}
}

func TestCommentsInsideSequence(t *testing.T) {
	text := "# 列表\nitems:\n  # 首项\n  - 甲  # 行尾\n  # 次项\n  - 乙\n"
	if got := Dumps(parsed(t, text)); got != text {
		t.Fatalf("got:\n%s", got)
	}
}

func TestCommentIndentFollowsEntry(t *testing.T) {
	if got := Dumps(parsed(t, "a:\n    # 深注释\n    b: 1\n")); got != "a:\n  # 深注释\n  b: 1\n" {
		t.Fatalf("got:\n%s", got)
	}
}

func TestCommentOnlyAndEmptyDocument(t *testing.T) {
	if got := Dumps(parsed(t, "# 只有注释\n# 第二行\n")); got != "# 只有注释\n# 第二行\n" {
		t.Fatalf("got:\n%s", got)
	}
	if got := parsed(t, "").Value(); got != nil {
		t.Fatalf("空文档: %#v", got)
	}
	if got := Dumps(parsed(t, "")); got != "" {
		t.Fatalf("got %q", got)
	}
	if got := Dumps(parsed(t, "\n\n")); got != "" {
		t.Fatalf("got %q", got)
	}
}

func TestHashInsideQuotedValue(t *testing.T) {
	document := parsed(t, "a: \"x # y\"  # 真注释\n")
	if !reflect.DeepEqual(document.Value(), mapping(pair("a", "x # y"))) {
		t.Fatalf("got %#v", document.Value())
	}
	if got := Dumps(document); got != "a: \"x # y\"  # 真注释\n" {
		t.Fatalf("got %q", got)
	}
}

func TestRootSequenceAndTail(t *testing.T) {
	text := "# 头\n- a  # x\n- b\n\n# 尾\n"
	if got := Dumps(parsed(t, text)); got != text {
		t.Fatalf("got:\n%s", got)
	}
}

func TestRootFlowTrailingComment(t *testing.T) {
	document := parsed(t, "[1, 2]  # 注释\n")
	if !reflect.DeepEqual(document.Value(), []any{int64(1), int64(2)}) {
		t.Fatalf("got %#v", document.Value())
	}
	if got := Dumps(document); got != "- 1  # 注释\n- 2\n" {
		t.Fatalf("got %q", got)
	}
}

func TestRootShapes(t *testing.T) {
	if got := parsed(t, "hello\n").Value(); got != "hello" {
		t.Fatalf("got %#v", got)
	}
	if got := parsed(t, "|\n  x\n").Value(); got != "x\n" {
		t.Fatalf("got %#v", got)
	}
	if !reflect.DeepEqual(parsed(t, "{a: 1}\n").Value(), mapping(pair("a", int64(1)))) {
		t.Fatalf("got %#v", parsed(t, "{a: 1}\n").Value())
	}
}

func TestBlockScalarsAndChomping(t *testing.T) {
	value := parsed(t, "a: |\n  x\n  y\nb: |-\n  x\nc: |+\n  x\n\nd: >\n  x\n  y\n").Value()
	if got := lookup(t, value, "a"); got != "x\ny\n" {
		t.Fatalf("a: %#v", got)
	}
	if got := lookup(t, value, "b"); got != "x" {
		t.Fatalf("b: %#v", got)
	}
	if got := lookup(t, value, "c"); got != "x\n\n" {
		t.Fatalf("c: %#v", got)
	}
	if got := lookup(t, value, "d"); got != "x y\n" {
		t.Fatalf("d: %#v", got)
	}
}

func TestMultilineStringWrittenAsLiteral(t *testing.T) {
	for _, text := range []string{"a\nb", "a\nb\n", "a\n\nb"} {
		document, err := NewDocument(mapping(pair("k", text)))
		if err != nil {
			t.Fatal(err)
		}
		if got := parsed(t, Dumps(document)).Value(); !reflect.DeepEqual(got, mapping(pair("k", text))) {
			t.Fatalf("%q: got %#v", text, got)
		}
	}
}

func TestBlockScalarEdges(t *testing.T) {
	for _, text := range []string{"a: |+-\n  x\n", "a: |x\n  x\n"} {
		if _, err := Loads(text); err == nil {
			t.Errorf("%q 应当报错", text)
		}
	}
	if got := lookup(t, parsed(t, "a: |2\n  x\n").Value(), "a"); got != "x\n" {
		t.Fatalf("explicit indent: %#v", got)
	}
	blank := parsed(t, "a: |\n  x\n\nb: 1\n")
	if got := Dumps(blank); got != "a: |\n  x\n\nb: 1\n" {
		t.Fatalf("blank: %q", got)
	}
	empty := parsed(t, "a: |\nb: 1\n")
	if got := Dumps(empty); got != "a: \"\"\nb: 1\n" {
		t.Fatalf("empty: %q", got)
	}
}

func TestCanonicalForms(t *testing.T) {
	cases := map[string]string{
		"- id: 1\n  name: 甲\n- id: 2\n": "- id: 1\n  name: 甲\n- id: 2\n",
		"- [1, 2]\n":                    "-\n  - 1\n  - 2\n",
		"- - a\n  - b\n- c\n":           "-\n  - a\n  - b\n- c\n",
		"-\n":                           "- null\n",
		"- []\n- []  # c\n":             "- []\n- []  # c\n",
	}
	for input, want := range cases {
		if got := Dumps(parsed(t, input)); got != want {
			t.Errorf("%q: got %q want %q", input, got, want)
		}
	}
}

func TestSequenceItemCommentsAndBlocks(t *testing.T) {
	cases := map[string]string{
		"- {a: 1}  # c\n":             "-  # c\n  a: 1\n",
		"- {}  # c\n":                 "-  # c\n  {}\n",
		"a:\n  - |\n    l1\n    l2\n": "a:\n  - |\n    l1\n    l2\n",
	}
	for input, want := range cases {
		if got := Dumps(parsed(t, input)); got != want {
			t.Errorf("%q: got %q", input, got)
		}
	}
}

func TestStringsQuoteOnlyWhenNeeded(t *testing.T) {
	document, err := NewDocument(mapping(
		pair("a", "true"), pair("b", "1001"), pair("c", "0049"), pair("d", "hello"),
	))
	if err != nil {
		t.Fatal(err)
	}
	want := "a: \"true\"\nb: \"1001\"\nc: 0049\nd: hello\n"
	if got := Dumps(document); got != want {
		t.Fatalf("got %q want %q", got, want)
	}
	keyDocument, err := NewDocument(mapping(pair("a:b", int64(1))))
	if err != nil {
		t.Fatal(err)
	}
	if got := Dumps(keyDocument); got != "\"a:b\": 1\n" {
		t.Fatalf("got %q", got)
	}
}

func TestEscapingBackslashQuoteControl(t *testing.T) {
	document, err := NewDocument(mapping(pair("a", "x\\y\"z\x01")))
	if err != nil {
		t.Fatal(err)
	}
	again := parsed(t, Dumps(document)).Value()
	if !reflect.DeepEqual(again, mapping(pair("a", "x\\y\"z\x01"))) {
		t.Fatalf("got %#v", again)
	}
}

func TestPlainSafeEdges(t *testing.T) {
	for _, text := range []string{"#tag", "x,", "!x", "x:", "a # b", "  x", "", "x\ty", "a,b"} {
		document, err := NewDocument(mapping(pair("a", text)))
		if err != nil {
			t.Fatal(err)
		}
		if got := parsed(t, Dumps(document)).Value(); !reflect.DeepEqual(got, mapping(pair("a", text))) {
			t.Errorf("%q: got %#v", text, got)
		}
	}
}

func TestRoundTripPlainValues(t *testing.T) {
	value := mapping(
		pair("a", []any{int64(1), 2.5, true, nil, "甲"}),
		pair("b", mapping(pair("c", ""))),
	)
	document, err := NewDocument(value)
	if err != nil {
		t.Fatal(err)
	}
	if got := parsed(t, Dumps(document)).Value(); !reflect.DeepEqual(got, value) {
		t.Fatalf("got %#v", got)
	}
}

func TestRoundTripIdempotent(t *testing.T) {
	first := Dumps(parsed(t, sample))
	if second := Dumps(parsed(t, first)); first != second {
		t.Fatalf("not idempotent")
	}
}

func TestDocumentValueIsPlainTree(t *testing.T) {
	want := mapping(pair("a", []any{mapping(pair("b", int64(1)))}))
	if got := parsed(t, "a:\n  - b: 1\n").Value(); !reflect.DeepEqual(got, want) {
		t.Fatalf("got %#v", got)
	}
}

func TestFileDumpAndLoad(t *testing.T) {
	path := filepath.Join(t.TempDir(), "out.yaml")
	document, err := NewDocument(mapping(pair("a", "甲")))
	if err != nil {
		t.Fatal(err)
	}
	if err := Dump(document, path); err != nil {
		t.Fatal(err)
	}
	payload, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	if string(payload) != "a: 甲\n" || strings.Contains(string(payload), "\r") {
		t.Fatalf("payload %q", payload)
	}
	loaded, err := Load(path)
	if err != nil {
		t.Fatal(err)
	}
	if !reflect.DeepEqual(loaded.Value(), mapping(pair("a", "甲"))) {
		t.Fatalf("got %#v", loaded.Value())
	}
}

func TestLoadErrorNamesTheFile(t *testing.T) {
	path := filepath.Join(t.TempDir(), "bad.yaml")
	if err := os.WriteFile(path, []byte("a: [1\n"), 0o644); err != nil {
		t.Fatal(err)
	}
	if _, err := Load(path); err == nil || !strings.Contains(err.Error(), path) {
		t.Fatalf("got %v", err)
	}
}

func TestRejectedInputs(t *testing.T) {
	inputs := []string{
		"a:\n\tb: 1\n", "a: 1\na: 2\n", "a: \"x\n", "a: [1, 2\n",
		"a: 1\n  b: 2\n", "a: [1]\n  b: 2\n", "a:\n  b: \"x\"\n    c: 2\n",
		"a:\n  b: 1\n  - c\n", "a:\n  b: 1\n  c\n", "a: [1] x\n", "a: {a: }\n",
		"a: [[1] 2]\n", "a: {a: [1] b}\n", "a: {a}\n", "a: {a: 1, a: 2}\n",
		"a: {[1]: 2}\n", "[1]]\n", "hello\nworld\n", ": 1\n",
		"a: text\n  - item\n", "- \"a\"\n  - b\n",
	}
	for _, text := range inputs {
		if _, err := Loads(text); err == nil {
			t.Errorf("%q 应当报错", text)
		}
	}
}

func TestUnsupportedInputs(t *testing.T) {
	inputs := []string{
		"? [1]\n: x\n",
		"? {a: 1}\n: x\n",
		"?\n: 1\n",
		"? a: 1\n",
		"- ? a\n  : 1\n",
		"{? a: 1}\n",
	}
	for _, text := range inputs {
		if _, err := Loads(text); err == nil || err.(*Error).Kind != KindUnsupported {
			t.Errorf("%q: %v", text, err)
		}
	}
	if _, err := Loads("%YAML 1.2\n---\na: 1\n"); err == nil || err.(*Error).Kind != KindUnsupported {
		t.Fatalf("directive: %v", err)
	}
	if _, err := Loads("&x: 1\n"); err == nil || err.(*Error).Kind != KindSyntax {
		t.Fatalf("anchor key: %v", err)
	}
}

func TestIntegerOverflowIsExplicit(t *testing.T) {
	_, err := Loads("a: 9223372036854775808\n")
	if err == nil || !strings.Contains(err.Error(), "int64") {
		t.Fatalf("got %v", err)
	}
}

func TestFlowNullKeyAndQuotedScalars(t *testing.T) {
	value := parsed(t, "a: {null: 1}\nb: ['it''s', \"a\\\"b\"]\n").Value()
	if !reflect.DeepEqual(lookup(t, value, "a"), mapping(pair("null", int64(1)))) {
		t.Fatalf("a: %#v", lookup(t, value, "a"))
	}
	if !reflect.DeepEqual(lookup(t, value, "b"), []any{"it's", "a\"b"}) {
		t.Fatalf("b: %#v", lookup(t, value, "b"))
	}
}

func TestNewDocumentRejectsUnknownType(t *testing.T) {
	if _, err := NewDocument(struct{}{}); err == nil {
		t.Fatal("应当报错")
	}
}

func TestRootEmissionShapes(t *testing.T) {
	cases := map[string]string{
		"{}  # c\n":    "{}  # c\n",
		"[]  # c\n":    "[]  # c\n",
		"hello  # c\n": "hello  # c\n",
		"|\n  x\n":     "|\n  x\n",
	}
	for input, want := range cases {
		if got := Dumps(parsed(t, input)); got != want {
			t.Errorf("%q: got %q want %q", input, got, want)
		}
	}
}

func TestFlowKeyTypes(t *testing.T) {
	value := parsed(t, "a: {1: x, 1.5: y, true: z, null: n}\n").Value()
	want := mapping(
		pair("1", "x"),
		pair("1.5", "y"),
		pair("true", "z"),
		pair("null", "n"),
	)
	if !reflect.DeepEqual(lookup(t, value, "a"), want) {
		t.Fatalf("got %#v", lookup(t, value, "a"))
	}
}

func TestFloatFormatting(t *testing.T) {
	negativeZero := math.Copysign(0, -1)
	document, err := NewDocument(mapping(
		pair("a", 1e20),
		pair("b", 1e-5),
		pair("c", math.Inf(-1)),
		pair("d", math.NaN()),
		pair("e", negativeZero),
		pair("f", 1e16),
		pair("g", 0.0001),
		pair("h", 1e15),
	))
	if err != nil {
		t.Fatal(err)
	}
	want := "a: 1e+20\nb: 1e-05\nc: -.inf\nd: .nan\ne: -0.0\nf: 1e+16\ng: 0.0001\nh: 1000000000000000.0\n"
	if got := Dumps(document); got != want {
		t.Fatalf("got %q want %q", got, want)
	}
	value := parsed(t, Dumps(document)).Value()
	if got := lookup(t, value, "d").(float64); !math.IsNaN(got) {
		t.Fatalf("nan: %#v", got)
	}
}

func TestAllEscapes(t *testing.T) {
	text := "\\\"" + "\x00\x07\x08\t\n\x0b\x0c\r\x1b\x01"
	document, err := NewDocument(mapping(pair("a", text)))
	if err != nil {
		t.Fatal(err)
	}
	again := parsed(t, Dumps(document)).Value()
	if !reflect.DeepEqual(again, mapping(pair("a", text))) {
		t.Fatalf("got %#v", again)
	}
}

func TestBlockScalarEdgeCases(t *testing.T) {
	for _, text := range []string{"\n", "a\n\n", "a\n\x01", "plain", "a\nb"} {
		document, err := NewDocument(mapping(pair("a", text)))
		if err != nil {
			t.Fatal(err)
		}
		if got := parsed(t, Dumps(document)).Value(); !reflect.DeepEqual(got, mapping(pair("a", text))) {
			t.Errorf("%q: got %#v", text, got)
		}
	}
}

func TestNumericEdges(t *testing.T) {
	value := parsed(t, "a: +3\nb: -9223372036854775808\nc: 0xFF\nd: 1e+5\ne: 1e\nf: 1__0\ng: _1\n").Value()
	checks := map[string]any{
		"a": int64(3),
		"b": int64(math.MinInt64),
		"c": int64(255),
		"d": 100000.0,
		"e": "1e",
		"f": "1__0",
		"g": "_1",
	}
	for key, want := range checks {
		if got := lookup(t, value, key); !reflect.DeepEqual(got, want) {
			t.Errorf("%s: got %#v want %#v", key, got, want)
		}
	}
}

func TestFlowParserEofGuards(t *testing.T) {
	for _, text := range []string{"[", "{", ""} {
		if _, err := (&flowParser{text: text, line: 1}).parse(); err == nil {
			t.Errorf("%q 应当报错", text)
		}
	}
}

func TestDashOnlyNestedNode(t *testing.T) {
	document := parsed(t, "a:\n  -\n    hello\n")
	want := mapping(pair("a", []any{"hello"}))
	if !reflect.DeepEqual(document.Value(), want) {
		t.Fatalf("got %#v", document.Value())
	}
	if got := Dumps(document); got != "a:\n  - hello\n" {
		t.Fatalf("got %q", got)
	}
}

func TestNewDocumentNestedError(t *testing.T) {
	if _, err := NewDocument(mapping(pair("a", struct{}{}))); err == nil {
		t.Fatal("应当报错")
	}
}

func TestErrorWithoutLine(t *testing.T) {
	err := &Error{Message: "朴素错误"}
	if err.Error() != "朴素错误" {
		t.Fatalf("got %q", err.Error())
	}
}

func TestIntegerOverflowVariants(t *testing.T) {
	for _, text := range []string{
		"a: 9999999999999999999999999999999999999999\n",
		"a: -9999999999999999999999999999999999999999\n",
	} {
		if _, err := Loads(text); err == nil {
			t.Errorf("%q 应当报错", text)
		}
	}
}

func TestScalarOutputs(t *testing.T) {
	cases := []struct {
		value any
		want  string
	}{
		{false, "a: false\n"},
		{true, "a: true\n"},
		{"9999999999999999999999999999999999999999", "a: \"9999999999999999999999999999999999999999\"\n"},
	}
	for _, item := range cases {
		document, err := NewDocument(mapping(pair("a", item.value)))
		if err != nil {
			t.Fatal(err)
		}
		if got := Dumps(document); got != item.want {
			t.Errorf("%#v: got %q want %q", item.value, got, item.want)
		}
	}
}

func TestNestedErrors(t *testing.T) {
	inputs := []string{
		"a:\n  - b: 1\n    c: [1\n",
		"a:\n  - [1\n",
		"a:\n  - |+-\n    x\n",
		"a:\n  b:\n    c: [1\n",
		"a: {a: [1\n",
	}
	for _, text := range inputs {
		if _, err := Loads(text); err == nil {
			t.Errorf("%q 应当报错", text)
		}
	}
}

func TestBlockScalarExplicitIndentBeyondLine(t *testing.T) {
	document := parsed(t, "a: |9\n  x\n")
	value := lookup(t, document.Value(), "a")
	if got, ok := value.(string); !ok || got != "\n" {
		t.Fatalf("got %#v", value)
	}
}

type fakeNode struct{}

func (fakeNode) isNode() {}

func mustPanic(t *testing.T, name string, callback func()) {
	t.Helper()
	defer func() {
		if recover() == nil {
			t.Errorf("%s 应当 panic", name)
		}
	}()
	callback()
}

func TestInterfaceMarkersAndPanics(t *testing.T) {
	(&Scalar{}).isNode()
	(&Mapping{}).isNode()
	(&Sequence{}).isNode()
	mustPanic(t, "nodeValue", func() { nodeValue(fakeNode{}) })
	mustPanic(t, "inlineScalar", func() { inlineScalar(struct{}{}) })
}

func TestLoadMissingFile(t *testing.T) {
	if _, err := Load(filepath.Join(t.TempDir(), "missing.yaml")); err == nil {
		t.Fatal("应当报错")
	}
}

func TestMoreErrorPaths(t *testing.T) {
	inputs := []string{
		"\ta: 1\n",
		"a: [1]\n\tb: 2\n",
		"a: 1\n\tb: 2\n",
		"a: \"1\"\n\tb: 2\n",
		"a: text\n\n\tb: 1\n",
		"a: text\n\tb\n",
		"- - [1\n",
		"- a\n\tb: 1\n",
		"- \"a\"\n\tb: 1\n",
		"-\n\tx\n",
		"-\n  [1\n",
		"- [1]\n  x\n",
		"a: [\"\\q\"]\n",
		"a: -18446744073709551615\n",
	}
	for _, text := range inputs {
		if _, err := Loads(text); err == nil {
			t.Errorf("%q 应当报错", text)
		}
	}
	if _, err := NewDocument([]any{struct{}{}}); err == nil {
		t.Fatal("序列里的非法值应当报错")
	}
	for _, text := range []string{"a: 0x\n", "a: 0b\n", "a: 0o\n"} {
		value := parsed(t, text).Value()
		if got, ok := lookup(t, value, "a").(string); !ok || got != strings.TrimSpace(strings.TrimPrefix(text, "a: ")) {
			t.Errorf("%q: got %#v", text, lookup(t, value, "a"))
		}
	}
}

func stream(t *testing.T, text string) []*Document {
	t.Helper()
	documents, err := LoadsAll(text)
	if err != nil {
		t.Fatalf("应当解析成功: %v", err)
	}
	return documents
}

func expectError(t *testing.T, text string) {
	t.Helper()
	if _, err := Loads(text); err == nil {
		t.Errorf("%q 应当报错", text)
	}
}

func expectKind(t *testing.T, text string, kind ErrorKind) {
	t.Helper()
	_, err := Loads(text)
	if err == nil {
		t.Errorf("%q 应当报错", text)
		return
	}
	if err.(*Error).Kind != kind {
		t.Errorf("%q: 期望 %v, 得到 %v", text, kind, err.(*Error).Kind)
	}
}

func TestAdvancedAnchorsAndAliases(t *testing.T) {
	value := parsed(t, "a: &x 1\nb: *x\n").Value()
	if got := lookup(t, value, "b"); got != int64(1) {
		t.Fatalf("b: %#v", got)
	}
	value = parsed(t, "a: &x\n  k: 1\nb: *x\n").Value()
	if got := lookup(t, lookup(t, value, "b"), "k"); got != int64(1) {
		t.Fatalf("b.k: %#v", got)
	}
	value = parsed(t, "- &i 1\n- *i\n").Value()
	if !reflect.DeepEqual(value, []any{int64(1), int64(1)}) {
		t.Fatalf("items: %#v", value)
	}
	value = parsed(t, "a: [&x 1, *x]\n").Value()
	if !reflect.DeepEqual(lookup(t, value, "a"), []any{int64(1), int64(1)}) {
		t.Fatalf("a: %#v", lookup(t, value, "a"))
	}
	value = parsed(t, "&k key: 1\nv: *k\n").Value()
	if got := lookup(t, value, "v"); got != "key" {
		t.Fatalf("v: %#v", got)
	}
	value = parsed(t, "a: &v x\n*v: 1\n").Value()
	if got := lookup(t, value, "x"); got != int64(1) {
		t.Fatalf("x: %#v", got)
	}
	value = parsed(t, "a: &x 1\nb: &x 2\nc: *x\n").Value()
	if got := lookup(t, value, "c"); got != int64(2) {
		t.Fatalf("c: %#v", got)
	}
	value = parsed(t, "a: [&x]\n").Value()
	if !reflect.DeepEqual(lookup(t, value, "a"), []any{nil}) {
		t.Fatalf("a: %#v", lookup(t, value, "a"))
	}
	value = parsed(t, "a: &x |\n  t\nb: *x\n").Value()
	if got := lookup(t, value, "b"); got != "t\n" {
		t.Fatalf("b: %#v", got)
	}
}

func TestAdvancedAnchorErrors(t *testing.T) {
	inputs := []string{
		"a: *x\n", "&a [*a]\n", "&a\n  *a\n", "a: &\n", "a: &x &y 1\n",
		"a: !!str !!int 1\n", "a: *\n", "a: *x y\n", "a: &x 1\nb: !!str *x\n",
	}
	for _, text := range inputs {
		expectError(t, text)
	}
	expectKind(t, "a: &m {k: 1}\n*m: 2\n", KindUnsupported)
}

func TestAdvancedTags(t *testing.T) {
	value := parsed(t, "a: !!str 1\nb: !!str null\nc: !!int '12'\nd: !!float 1\ne: !!bool yes\nf: !!null ~\n").Value()
	if got := lookup(t, value, "a"); got != "1" {
		t.Fatalf("a: %#v", got)
	}
	if got := lookup(t, value, "b"); got != "null" {
		t.Fatalf("b: %#v", got)
	}
	if got := lookup(t, value, "c"); got != int64(12) {
		t.Fatalf("c: %#v", got)
	}
	if got := lookup(t, value, "d"); got != float64(1) {
		t.Fatalf("d: %#v", got)
	}
	if got := lookup(t, value, "e"); got != true {
		t.Fatalf("e: %#v", got)
	}
	if got := lookup(t, value, "f"); got != nil {
		t.Fatalf("f: %#v", got)
	}
	value = parsed(t, "a: &x !!str 1\nb: !!str &y 2\n").Value()
	if got := lookup(t, value, "a"); got != "1" {
		t.Fatalf("a: %#v", got)
	}
	if got := lookup(t, value, "b"); got != "2" {
		t.Fatalf("b: %#v", got)
	}
	value = parsed(t, "!!str 1: x\n").Value()
	if got := lookup(t, value, "1"); got != "x" {
		t.Fatalf("1: %#v", got)
	}
	value = parsed(t, "a: !!str |\n  x\n").Value()
	if got := lookup(t, value, "a"); got != "x\n" {
		t.Fatalf("a: %#v", got)
	}
	value = parsed(t, "a: !!map {b: 1}\nb: !!seq [1]\n").Value()
	if got := lookup(t, lookup(t, value, "a"), "b"); got != int64(1) {
		t.Fatalf("a.b: %#v", got)
	}
	if !reflect.DeepEqual(lookup(t, value, "b"), []any{int64(1)}) {
		t.Fatalf("b: %#v", lookup(t, value, "b"))
	}
}

func TestAdvancedTagErrors(t *testing.T) {
	inputs := []string{
		"a: !!int 1.5\n", "a: !!int 0049\n", "a: !!bool 1\n", "a: !!null x\n",
		"a: !!float x\n", "a: !!map 1\n", "a: !!map [1]\n", "a: !!seq {a: 1}\n",
		"a: !!int |\n  x\n", "a: !foo 1\n", "a: !!binary 1\n", "a: ! 1\n",
	}
	for _, text := range inputs {
		expectError(t, text)
	}
}

func TestAdvancedMultiDocument(t *testing.T) {
	documents := stream(t, "---\na: 1\n---\nb: 2\n")
	if len(documents) != 2 {
		t.Fatalf("文档数: %d", len(documents))
	}
	if got := lookup(t, documents[0].Value(), "a"); got != int64(1) {
		t.Fatalf("a: %#v", got)
	}
	if got := lookup(t, documents[1].Value(), "b"); got != int64(2) {
		t.Fatalf("b: %#v", got)
	}
	if got := DumpsAll(documents); got != "---\na: 1\n---\nb: 2\n" {
		t.Fatalf("dumps: %q", got)
	}
	documents = stream(t, "---\n---\n")
	if len(documents) != 2 {
		t.Fatalf("空文档数: %d", len(documents))
	}
	if got := DumpsAll(documents); got != "---\n---\n" {
		t.Fatalf("dumps: %q", got)
	}
	if got := len(stream(t, "a: 1\n...\n---\nb: 2\n")); got != 2 {
		t.Fatalf("结束标记后文档数: %d", got)
	}
	documents = stream(t, "a: 1\n# t\n---\n# h\nb: 2\n")
	if !reflect.DeepEqual(documents[0].Tail, []string{"# t"}) {
		t.Fatalf("tail: %#v", documents[0].Tail)
	}
	if !reflect.DeepEqual(documents[1].Head, []string{"# h"}) {
		t.Fatalf("head: %#v", documents[1].Head)
	}
	if got := len(stream(t, "\ufeff---\r\na: 1\r\n---\r\nb: 2\r\n")); got != 2 {
		t.Fatalf("BOM 文档数: %d", got)
	}
	if got := DumpsAll(nil); got != "" {
		t.Fatalf("空表: %q", got)
	}
}

func TestAdvancedMultiDocumentErrors(t *testing.T) {
	expectError(t, "a: 1\n---\nb: 2\n")
	if _, err := LoadsAll("a: 1\n...\nb: 2\n"); err == nil || err.(*Error).Kind != KindSyntax {
		t.Fatalf("结束标记后内容: %v", err)
	}
	expectKind(t, "--- a\n", KindUnsupported)
	expectKind(t, "%YAML 1.2\n---\na: 1\n", KindUnsupported)
	_, err := LoadsAll("---\na: 1\n---\nb: [1\n")
	if err == nil || err.(*Error).Line != 4 {
		t.Fatalf("行号: %v", err)
	}
}

func TestAdvancedStreamEdges(t *testing.T) {
	documents := stream(t, "--- # c\na: 1\n")
	if !reflect.DeepEqual(documents[0].Head, []string{"# c"}) {
		t.Fatalf("head: %#v", documents[0].Head)
	}
	documents = stream(t, "a: 1\n... # c\n")
	if !reflect.DeepEqual(documents[0].Tail, []string{"# c"}) {
		t.Fatalf("tail: %#v", documents[0].Tail)
	}
	for _, text := range []string{"...\n", "", "# pre\n---\na: 1\n", "a: 1\n...\n"} {
		if got := len(stream(t, text)); got != 1 {
			t.Errorf("%q 文档数: %d", text, got)
		}
	}
}

func TestAdvancedLoadAllFile(t *testing.T) {
	directory := t.TempDir()
	good := filepath.Join(directory, "multi.yaml")
	if err := os.WriteFile(good, []byte("---\na: 1\n---\nb: 2\n"), 0o644); err != nil {
		t.Fatal(err)
	}
	documents, err := LoadAll(good)
	if err != nil || len(documents) != 2 {
		t.Fatalf("documents: %v %d", err, len(documents))
	}
	bad := filepath.Join(directory, "bad.yaml")
	if err := os.WriteFile(bad, []byte("---\na: 1\n---\nb: [1\n"), 0o644); err != nil {
		t.Fatal(err)
	}
	if _, err := LoadAll(bad); err == nil || !strings.Contains(err.Error(), "bad.yaml") {
		t.Fatalf("应当带上路径: %v", err)
	}
}

func TestAdvancedTagCoercions(t *testing.T) {
	value := parsed(t, "a: !!bool no\nb: !!int 0b101\nc: !!int 0o17\nd: !!int 0x1f\n"+
		"e: !!float .inf\nf: !!float 1.5\ng: !!float -0.5\n").Value()
	if got := lookup(t, value, "a"); got != false {
		t.Fatalf("a: %#v", got)
	}
	if got := lookup(t, value, "b"); got != int64(5) {
		t.Fatalf("b: %#v", got)
	}
	if got := lookup(t, value, "c"); got != int64(15) {
		t.Fatalf("c: %#v", got)
	}
	if got := lookup(t, value, "d"); got != int64(31) {
		t.Fatalf("d: %#v", got)
	}
	if got := lookup(t, value, "e"); !math.IsInf(got.(float64), 1) {
		t.Fatalf("e: %#v", got)
	}
	if got := lookup(t, value, "f"); got != 1.5 {
		t.Fatalf("f: %#v", got)
	}
	if got := lookup(t, value, "g"); got != -0.5 {
		t.Fatalf("g: %#v", got)
	}
}

func TestAdvancedKeyText(t *testing.T) {
	value := parsed(t, "a: &x true\n*x: 1\n").Value()
	if got := lookup(t, value, "true"); got != int64(1) {
		t.Fatalf("true: %#v", got)
	}
	value = parsed(t, "a: &v 12\n*v: 1\n").Value()
	if got := lookup(t, value, "12"); got != int64(1) {
		t.Fatalf("12: %#v", got)
	}
	value = parsed(t, "a: &v 1.5\n*v: 1\n").Value()
	if got := lookup(t, value, "1.5"); got != int64(1) {
		t.Fatalf("1.5: %#v", got)
	}
	value = parsed(t, "a: &v ~\n*v: 1\n").Value()
	if got := lookup(t, value, "null"); got != int64(1) {
		t.Fatalf("null: %#v", got)
	}
}

func TestAdvancedFinishScalarTag(t *testing.T) {
	expectError(t, "a: !!map\n")
	expectError(t, "a: !!seq\n")
	value := parsed(t, "a: !!map\n  b: 1\n").Value()
	if got := lookup(t, lookup(t, value, "a"), "b"); got != int64(1) {
		t.Fatalf("a.b: %#v", got)
	}
}

func TestAdvancedNodePropertyEdges(t *testing.T) {
	if parsed(t, "&x  # c\n").Root == nil {
		t.Fatal("根节点应当非空")
	}
	expectError(t, "&x\nb: 1\n")
	value := parsed(t, "&x [1, 2]\n").Value()
	if !reflect.DeepEqual(value, []any{int64(1), int64(2)}) {
		t.Fatalf("root: %#v", value)
	}
	if got := parsed(t, "&x |\n  t\n").Value(); got != "t\n" {
		t.Fatalf("root: %#v", got)
	}
	expectKind(t, "&x - a\n", KindUnsupported)
	expectError(t, "a: &x 1\nb:\n  !!str *x\n")
	expectKind(t, "a: &x - b\n", KindUnsupported)
	expectKind(t, "&x [1]: 2\n", KindUnsupported)
	value = parsed(t, "a: !!str one\n  two\n").Value()
	if got := lookup(t, value, "a"); got != "one two" {
		t.Fatalf("a: %#v", got)
	}
	expectError(t, "a: &x 1\nb:\n  - !!str *x\n")
}

func TestAdvancedFlowPropertyEdges(t *testing.T) {
	inputs := []string{
		"a: [&]\n", "a: [&x &y 1]\n", "a: [!]\n", "a: [!!str !!int 1]\n",
		"a: [&x 1, *]\n", "a: [&x 1, !!str *x]\n",
	}
	for _, text := range inputs {
		expectError(t, text)
	}
	expectKind(t, "a: [!foo 1]\n", KindUnsupported)
	value := parsed(t, "a: [&x 1, &y *x]\n").Value()
	if !reflect.DeepEqual(lookup(t, value, "a"), []any{int64(1), int64(1)}) {
		t.Fatalf("a: %#v", lookup(t, value, "a"))
	}
	value = parsed(t, "a: [&x \"s\", *x]\n").Value()
	if !reflect.DeepEqual(lookup(t, value, "a"), []any{"s", "s"}) {
		t.Fatalf("a: %#v", lookup(t, value, "a"))
	}
	expectError(t, "a: [!!map [1]]\n")
	expectError(t, "a: [!!seq {b: 1}]\n")
	value = parsed(t, "a: [&x [1], *x]\n").Value()
	if !reflect.DeepEqual(lookup(t, value, "a"), []any{[]any{int64(1)}, []any{int64(1)}}) {
		t.Fatalf("a: %#v", lookup(t, value, "a"))
	}
	value = parsed(t, "a: [!!map {}]\n").Value()
	if !reflect.DeepEqual(lookup(t, value, "a"), []any{[]Pair{}}) {
		t.Fatalf("a: %#v", lookup(t, value, "a"))
	}
	value = parsed(t, "a: [!!seq []]\n").Value()
	if !reflect.DeepEqual(lookup(t, value, "a"), []any{[]any{}}) {
		t.Fatalf("a: %#v", lookup(t, value, "a"))
	}
	value = parsed(t, "a: [!!str]\n").Value()
	if !reflect.DeepEqual(lookup(t, value, "a"), []any{nil}) {
		t.Fatalf("a: %#v", lookup(t, value, "a"))
	}
	expectKind(t, "a:\n  %foo: 1\n", KindUnsupported)
}

func TestAdvancedRemainingEdges(t *testing.T) {
	if _, err := LoadAll(filepath.Join(t.TempDir(), "missing.yaml")); err == nil {
		t.Fatal("缺文件应当报错")
	}
	value := parsed(t, "a: !!float -.inf\nb: !!float .nan\n").Value()
	if got := lookup(t, value, "a"); !math.IsInf(got.(float64), -1) {
		t.Fatalf("a: %#v", got)
	}
	if got := lookup(t, value, "b").(float64); !math.IsNaN(got) {
		t.Fatalf("b: %#v", got)
	}
	value = parsed(t, "&x  # c\n  k: 1\n").Value()
	if got := lookup(t, value, "k"); got != int64(1) {
		t.Fatalf("k: %#v", got)
	}
	value = parsed(t, "&x  # c\n  - 1\n").Value()
	if !reflect.DeepEqual(value, []any{int64(1)}) {
		t.Fatalf("root: %#v", value)
	}
	value = parsed(t, "a: &x 1\nb:\n  &y *x\n").Value()
	if got := lookup(t, value, "b"); got != int64(1) {
		t.Fatalf("b: %#v", got)
	}
	value = parsed(t, "&x [1]  # c\n").Value()
	if !reflect.DeepEqual(value, []any{int64(1)}) {
		t.Fatalf("root: %#v", value)
	}
	value = parsed(t, "&x {a: 1}  # c\n").Value()
	if got := lookup(t, value, "a"); got != int64(1) {
		t.Fatalf("a: %#v", got)
	}
}

func TestAdvancedErrorRegions(t *testing.T) {
	inputs := []string{
		"&\n", "&x\n\tb: 1\n", "!!map\n  - 1\n", "&x |x\n  t\n", "*x: 1\n",
		"&: 1\n", "!!int x: 1\n", "- &\n", "- *x\n", "- !!map\n  - 1\n",
		"- !!map - 1\n", "- !!seq a: 1\n", "- !!map [1]\n", "[!!int x]\n",
	}
	for _, text := range inputs {
		expectError(t, text)
	}
}

func TestAdvancedBranchEdges(t *testing.T) {
	// 第二份文档带标记时, 多文档错误定位到该标记行。
	if _, err := Loads("a: 1\n---\nb: 2\n---\nc: 3\n"); err == nil || err.(*Error).Line != 4 {
		t.Fatalf("多文档行号: %v", err)
	}
	// 标签下的整数溢出由 resolvePlain 报错。
	expectError(t, "a: !!int 9223372036854775808\n")
	// 标签作用在跨行裸标量上时按折叠结果校验。
	expectError(t, "a: !!int 1\n  2\n")
	// 紧凑映射的首条目失败。
	expectError(t, "- a: !!int x\n")
	// 键带标签且标量不匹配。
	expectError(t, "!!int 'x': 1\n")
	// 值落在与键同列的序列上, 序列本身失败。
	expectError(t, "a:\n- [1\n")
	// 标签后的紧凑映射要求换行。
	expectKind(t, "a: &x b: 1\n", KindUnsupported)
	// 序列项上的容器标签落在标量上。
	expectError(t, "- !!map 1\n")
	// 流式映射的键解析失败。
	expectError(t, "a: {*x: 1}\n")
	// 根节点带属性时裸标量本身失败。
	expectError(t, "&x 'a\n")
	// 带引号的键转义不认识。
	expectError(t, "\"a\\q\": 1\n")
}

func TestMergeKey(t *testing.T) {
	value := parsed(t, "base: &b\n  a: 1\n  b: 2\nchild:\n  <<: *b\n  b: 3\n").Value()
	if got := lookup(t, lookup(t, value, "base"), "b"); got != int64(2) {
		t.Fatalf("base.b: %#v", got)
	}
	child := lookup(t, value, "child")
	if got := lookup(t, child, "a"); got != int64(1) {
		t.Fatalf("child.a: %#v", got)
	}
	if got := lookup(t, child, "b"); got != int64(3) {
		t.Fatalf("child.b: %#v", got)
	}
	if len(child.([]Pair)) != 2 {
		t.Fatalf("child: %#v", child)
	}
}

func TestMergeOrder(t *testing.T) {
	value := parsed(t, "a: &a {x: 1, y: 1}\nb: &b {y: 2, z: 2}\nc:\n  <<: [*a, *b]\nd:\n  x: 9\n  <<: *a\n").Value()
	if got := lookup(t, lookup(t, value, "c"), "y"); got != int64(1) {
		t.Fatalf("c.y: %#v", got)
	}
	if got := lookup(t, lookup(t, value, "c"), "z"); got != int64(2) {
		t.Fatalf("c.z: %#v", got)
	}
	if got := lookup(t, lookup(t, value, "d"), "x"); got != int64(9) {
		t.Fatalf("d.x: %#v", got)
	}
	if got := lookup(t, lookup(t, value, "d"), "y"); got != int64(1) {
		t.Fatalf("d.y: %#v", got)
	}
}

func TestMergeKeepsPosition(t *testing.T) {
	child := lookup(t, parsed(t, "b: &b\n  a: 1\n  c: 2\nchild:\n  <<: *b\n  a: 9\n").Value(), "child")
	pairs := child.([]Pair)
	if len(pairs) != 2 || pairs[0].Key != "a" || pairs[1].Key != "c" {
		t.Fatalf("child: %#v", pairs)
	}
	if pairs[0].Value != int64(9) {
		t.Fatalf("child.a: %#v", pairs[0].Value)
	}
}

func TestMergeForms(t *testing.T) {
	if got := lookup(t, parsed(t, "<<: {a: 1}\n").Value(), "a"); got != int64(1) {
		t.Fatalf("root: %#v", got)
	}
	value := parsed(t, "a: &b {x: 1}\nc: {<<: *b, y: 2}\n").Value()
	if got := lookup(t, lookup(t, value, "c"), "y"); got != int64(2) {
		t.Fatalf("c.y: %#v", got)
	}
	value = parsed(t, "a: &b {x: 1}\nc: {y: 2, <<: *b}\n").Value()
	pairs := lookup(t, value, "c").([]Pair)
	if len(pairs) != 2 || pairs[0].Key != "y" || pairs[1].Key != "x" {
		t.Fatalf("c: %#v", pairs)
	}
}

func TestMergeQuotedKeyIsLiteral(t *testing.T) {
	for _, text := range []string{"'<<': 1\n", "{'<<': 1}\n", "{\"<<\": 1}\n"} {
		if got := lookup(t, parsed(t, text).Value(), "<<"); got != int64(1) {
			t.Errorf("%q: %#v", text, got)
		}
	}
}

func TestMergeErrors(t *testing.T) {
	inputs := []string{
		"a: 1\n<<: 2\n",
		"a: 1\n<<: [1]\n",
		"a: &s 1\nb:\n  <<: *s\n",
		"a: {<<: 1}\n",
		"a: {<<: [1]}\n",
		"a: &s 1\nb: {<<: *s}\n",
		"<<: *x\n",
	}
	for _, text := range inputs {
		expectError(t, text)
	}
}

func TestMergeRoundTrip(t *testing.T) {
	document := parsed(t, "b: &b\n  a: 1\nc:\n  <<: *b\n  d: 2\n")
	text := Dumps(document)
	if strings.Contains(text, "<<") {
		t.Fatalf("写出不应保留合并键: %q", text)
	}
	value := parsed(t, text).Value()
	if got := lookup(t, lookup(t, value, "c"), "a"); got != int64(1) {
		t.Fatalf("c.a: %#v", got)
	}
}

func TestExplicitKey(t *testing.T) {
	if got := lookup(t, parsed(t, "? a\n: 1\n").Value(), "a"); got != int64(1) {
		t.Fatalf("single: %#v", got)
	}
	value := parsed(t, "? a\n: 1\n? b\n: 2\n").Value()
	if got := lookup(t, value, "b"); got != int64(2) {
		t.Fatalf("b: %#v", got)
	}
	if got := lookup(t, parsed(t, "? 'a:b'\n: 1\n").Value(), "a:b"); got != int64(1) {
		t.Fatalf("quoted: %#v", got)
	}
}

func TestExplicitEmptyValue(t *testing.T) {
	for _, text := range []string{"? a\n", "? a\n:\n"} {
		if got := lookup(t, parsed(t, text).Value(), "a"); got != nil {
			t.Errorf("%q: %#v", text, got)
		}
	}
	value := parsed(t, "? a\n? b\n: 2\n").Value()
	if got := lookup(t, value, "a"); got != nil {
		t.Fatalf("first: %#v", got)
	}
	if got := lookup(t, value, "b"); got != int64(2) {
		t.Fatalf("second: %#v", got)
	}
	value = parsed(t, "? a\nb: 2\n").Value()
	if got := lookup(t, value, "a"); got != nil {
		t.Fatalf("plain-a: %#v", got)
	}
	if got := lookup(t, value, "b"); got != int64(2) {
		t.Fatalf("plain-b: %#v", got)
	}
}

func TestExplicitBlockValue(t *testing.T) {
	if got := lookup(t, parsed(t, "? a\n: |\n  x\n").Value(), "a"); got != "x\n" {
		t.Fatalf("block: %#v", got)
	}
	if got := lookup(t, parsed(t, "? a\n: [1, 2]\n").Value(), "a"); !reflect.DeepEqual(got, []any{int64(1), int64(2)}) {
		t.Fatalf("flow: %#v", got)
	}
	if got := lookup(t, parsed(t, "? a\n:\n  b: 1\n").Value(), "a"); !reflect.DeepEqual(got, []Pair{{Key: "b", Value: int64(1)}}) {
		t.Fatalf("nested: %#v", got)
	}
}

func TestExplicitNested(t *testing.T) {
	if got := lookup(t, lookup(t, parsed(t, "outer:\n  ? a\n  : 1\n").Value(), "outer"), "a"); got != int64(1) {
		t.Fatalf("outer.a: %#v", got)
	}
	value := parsed(t, "outer:\n  ? a\nnext: 1\n").Value()
	if got := lookup(t, lookup(t, value, "outer"), "a"); got != nil {
		t.Fatalf("dedent outer.a: %#v", got)
	}
	if got := lookup(t, value, "next"); got != int64(1) {
		t.Fatalf("dedent next: %#v", got)
	}
}

func TestExplicitComment(t *testing.T) {
	if got := Dumps(parsed(t, "? a  # 说明\n: 1\n")); got != "a: 1  # 说明\n" {
		t.Fatalf("head comment: %q", got)
	}
	if got := Dumps(parsed(t, "? a\n: 1  # 后置\n")); got != "a: 1  # 后置\n" {
		t.Fatalf("value comment: %q", got)
	}
}

func TestExplicitMergeIsLiteral(t *testing.T) {
	if got := lookup(t, parsed(t, "? <<\n: 1\n").Value(), "<<"); got != int64(1) {
		t.Fatalf("literal: %#v", got)
	}
}

func TestExplicitDuplicate(t *testing.T) {
	expectError(t, "? a\n: 1\n? a\n: 2\n")
	expectError(t, "? a\n: 1\na: 2\n")
	inputs := []string{
		"? \"a\\q\"\n: 1\n",
		"? a\n: [1\n",
		"? a\n\t: 1\n",
	}
	for _, text := range inputs {
		expectError(t, text)
	}
}

func TestExplicitRoundTrip(t *testing.T) {
	document := parsed(t, "? a\n: 1\n? b\n: [1]\n")
	text := Dumps(document)
	if strings.Contains(text, "? ") {
		t.Fatalf("写出不应保留 `?`: %q", text)
	}
	value := parsed(t, text).Value()
	if got := lookup(t, value, "a"); got != int64(1) {
		t.Fatalf("a: %#v", got)
	}
	if got := lookup(t, value, "b"); !reflect.DeepEqual(got, []any{int64(1)}) {
		t.Fatalf("b: %#v", got)
	}
}

func TestDateScalar(t *testing.T) {
	value := parsed(t, "a: 2004-03-31\n").Value()
	if got := lookup(t, value, "a"); got != (Date{Year: 2004, Month: 3, Day: 31}) {
		t.Fatalf("a: %#v", got)
	}
	if got := lookup(t, parsed(t, "a: '2004-03-31'\n").Value(), "a"); got != "2004-03-31" {
		t.Fatalf("quoted: %#v", got)
	}
	if got := lookup(t, parsed(t, "a: !!str 2004-03-31\n").Value(), "a"); got != "2004-03-31" {
		t.Fatalf("tag: %#v", got)
	}
	// 映射键一律按字符串处理
	if got := lookup(t, parsed(t, "2004-03-31: 1\n").Value(), "2004-03-31"); got != int64(1) {
		t.Fatalf("key: %#v", got)
	}
	valid := map[string]Date{
		"a: 2004-02-29\n": {Year: 2004, Month: 2, Day: 29},
		"a: 2000-02-29\n": {Year: 2000, Month: 2, Day: 29},
		"a: 2003-02-01\n": {Year: 2003, Month: 2, Day: 1},
		"a: 2004-04-30\n": {Year: 2004, Month: 4, Day: 30},
		"a: 2004-06-15\n": {Year: 2004, Month: 6, Day: 15},
		"a: 2004-09-01\n": {Year: 2004, Month: 9, Day: 1},
		"a: 2004-11-01\n": {Year: 2004, Month: 11, Day: 1},
		"a: 2004-12-31\n": {Year: 2004, Month: 12, Day: 31},
	}
	for text, want := range valid {
		if got := lookup(t, parsed(t, text).Value(), "a"); got != want {
			t.Errorf("%q: %#v", text, got)
		}
	}
	if got := lookup(t, parsed(t, "a: &d 2004-03-31\n*d: 1\n").Value(), "2004-03-31"); got != int64(1) {
		t.Fatalf("alias key: %#v", got)
	}
}

func TestDateInvalid(t *testing.T) {
	inputs := []string{
		"a: 2004-02-31\n",
		"a: 2004-00-01\n",
		"a: 2004-01-00\n",
		"a: 2004-13-01\n",
		"a: 0000-01-01\n",
		"a: 1900-02-29\n",
		"a: 2003-02-30\n",
		"a: 2004-04-31\n",
	}
	for _, text := range inputs {
		expectError(t, text)
	}
	document, err := NewDocument([]Pair{{Key: "a", Value: "2004-02-31"}})
	if err != nil {
		t.Fatal(err)
	}
	if got := Dumps(document); got != "a: \"2004-02-31\"\n" {
		t.Fatalf("invalid string: %q", got)
	}
	for _, text := range []string{"a: 2004-03-3/\n", "a: 2004-03\n", "a: 2004x03-31\n", "a: 2004-03x31\n", "a: 2004-03-3x\n"} {
		if got := lookup(t, parsed(t, text).Value(), "a"); got == nil {
			t.Errorf("%q: %#v", text, got)
		}
	}
}

func TestDateEmit(t *testing.T) {
	if got := Dumps(parsed(t, "a: 2004-03-31\n")); got != "a: 2004-03-31\n" {
		t.Fatalf("dump: %q", got)
	}
	document, err := NewDocument([]Pair{{Key: "a", Value: Date{Year: 2004, Month: 3, Day: 31}}})
	if err != nil {
		t.Fatal(err)
	}
	if got := Dumps(document); got != "a: 2004-03-31\n" {
		t.Fatalf("from value: %q", got)
	}
	round := parsed(t, Dumps(parsed(t, "a: 2004-03-31\n"))).Value()
	if got := lookup(t, round, "a"); got != (Date{Year: 2004, Month: 3, Day: 31}) {
		t.Fatalf("round: %#v", got)
	}
}
