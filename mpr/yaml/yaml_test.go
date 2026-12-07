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
		"m": int64(5), "n": int64(1000), "o": "2004-03-31",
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
	_, err := Loads("a: [&x]\n")
	if err == nil {
		t.Fatal("应当报错")
	}
	if err.(*Error).Kind != KindUnsupported {
		t.Fatalf("应当为 Unsupported: %v", err)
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
	inputs := []string{"a: &x 1\nb: *x\n", "a: !!str 1\n", "---\na: 1\n", "? a\n: 1\n", "a: 1\n<<: {b: 2}\n"}
	for _, text := range inputs {
		if _, err := Loads(text); err == nil || err.(*Error).Kind != KindUnsupported {
			t.Errorf("%q: %v", text, err)
		}
	}
	if _, err := Loads("%YAML 1.2\n---\na: 1\n"); err == nil || err.(*Error).Kind != KindUnsupported {
		t.Fatalf("directive: %v", err)
	}
	if _, err := Loads("&x: 1\n"); err == nil || err.(*Error).Kind != KindUnsupported {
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
		"a:\n  - &x\n",
		"a:\n  - b: &x\n",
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
		"&x\n",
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
		"a: {&x: 1}\n",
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
