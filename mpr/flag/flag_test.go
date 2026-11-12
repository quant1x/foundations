// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package flag

import (
	"bytes"
	"errors"
	"fmt"
	"math"
	"slices"
	"strings"
	"testing"
)

func newTestSet() *FlagSet {
	return NewFlagSet("demo", ContinueOnError)
}

func parseErrorCase(args []string) (string, string) {
	fs := newTestSet()
	var output bytes.Buffer
	fs.SetOutput(&output)
	fs.Bool("v", false, "verbose")
	fs.Int("n", 0, "count")
	err := fs.Parse(args)
	if err == nil {
		return "", output.String()
	}
	return err.Error(), output.String()
}

func TestBasicForms(t *testing.T) {
	fs := newTestSet()
	verbose := fs.Bool("v", false, "verbose")
	count := fs.Int("n", 0, "count")
	name := fs.String("s", "", "name")
	if err := fs.Parse([]string{"-v", "-n", "3", "--s=x"}); err != nil {
		t.Fatalf("parse: %v", err)
	}
	if !*verbose || *count != 3 || *name != "x" {
		t.Fatalf("values: %v %d %q", *verbose, *count, *name)
	}
	if !fs.Parsed() || fs.NFlag() != 3 || fs.NArg() != 0 {
		t.Fatalf("state: parsed=%v nflag=%d narg=%d", fs.Parsed(), fs.NFlag(), fs.NArg())
	}
}

func TestRepeatedFlagTakesLast(t *testing.T) {
	fs := newTestSet()
	count := fs.Int("n", 0, "count")
	if err := fs.Parse([]string{"-n=-5", "--n=7"}); err != nil {
		t.Fatal(err)
	}
	if *count != 7 || fs.NFlag() != 1 {
		t.Fatalf("got %d nflag=%d", *count, fs.NFlag())
	}
}

func TestEqualsValue(t *testing.T) {
	fs := newTestSet()
	name := fs.String("s", "", "name")
	if err := fs.Parse([]string{"-s=a=b"}); err != nil {
		t.Fatal(err)
	}
	if *name != "a=b" {
		t.Fatalf("got %q", *name)
	}
	if err := fs.Parse([]string{"-s="}); err != nil {
		t.Fatal(err)
	}
	if *name != "" {
		t.Fatalf("got %q", *name)
	}
}

func TestBoolForms(t *testing.T) {
	fs := newTestSet()
	verbose := fs.Bool("v", false, "verbose")
	if err := fs.Parse([]string{"-v=false", "rest"}); err != nil {
		t.Fatal(err)
	}
	if *verbose || !slices.Equal(fs.Args(), []string{"rest"}) {
		t.Fatalf("got %v args=%v", *verbose, fs.Args())
	}
	if err := fs.Parse([]string{"--v=1"}); err != nil {
		t.Fatal(err)
	}
	if !*verbose {
		t.Fatal("--v=1 should be true")
	}
	if err := fs.Parse([]string{"-v", "false"}); err != nil {
		t.Fatal(err)
	}
	if !*verbose || !slices.Equal(fs.Args(), []string{"false"}) {
		t.Fatalf("got %v args=%v", *verbose, fs.Args())
	}
}

func TestNonBoolConsumesNext(t *testing.T) {
	fs := newTestSet()
	count := fs.Int("n", 0, "count")
	if err := fs.Parse([]string{"-n", "-5"}); err != nil {
		t.Fatal(err)
	}
	if *count != -5 {
		t.Fatalf("got %d", *count)
	}
}

func TestStopConditions(t *testing.T) {
	fs := newTestSet()
	verbose := fs.Bool("v", false, "verbose")
	if err := fs.Parse([]string{"run", "-v"}); err != nil {
		t.Fatal(err)
	}
	if *verbose || !slices.Equal(fs.Args(), []string{"run", "-v"}) {
		t.Fatalf("got %v args=%v", *verbose, fs.Args())
	}
	if err := fs.Parse([]string{"-v", "--", "-v"}); err != nil {
		t.Fatal(err)
	}
	if !*verbose || !slices.Equal(fs.Args(), []string{"-v"}) {
		t.Fatalf("got %v args=%v", *verbose, fs.Args())
	}
	if err := fs.Parse([]string{"--"}); err != nil {
		t.Fatal(err)
	}
	if len(fs.Args()) != 0 {
		t.Fatalf("args=%v", fs.Args())
	}
	if err := fs.Parse([]string{"-"}); err != nil {
		t.Fatal(err)
	}
	if !slices.Equal(fs.Args(), []string{"-"}) {
		t.Fatalf("args=%v", fs.Args())
	}
	if err := fs.Parse([]string{"a", "b"}); err != nil {
		t.Fatal(err)
	}
	if fs.Arg(1) != "b" || fs.NArg() != 2 {
		t.Fatalf("args=%v", fs.Args())
	}
}

func TestErrors(t *testing.T) {
	cases := []struct {
		args    []string
		message string
	}{
		{[]string{"-z"}, "flag provided but not defined: -z"},
		{[]string{"---x"}, "bad flag syntax: ---x"},
		{[]string{"--=x"}, "bad flag syntax: --=x"},
		{[]string{"-=x"}, "bad flag syntax: -=x"},
		{[]string{"-n"}, "flag needs an argument: -n"},
		{[]string{"-n", "1", "-5"}, "flag provided but not defined: -5"},
		{[]string{"-v=maybe"}, `invalid boolean value "maybe" for -v: parse error`},
	}
	for _, test := range cases {
		message, _ := parseErrorCase(test.args)
		if message != test.message {
			t.Errorf("%v: got %q want %q", test.args, message, test.message)
		}
	}

	_, output := parseErrorCase([]string{"-z"})
	if !strings.HasPrefix(output, "flag provided but not defined: -z\nUsage of demo:\n") {
		t.Errorf("output=%q", output)
	}
}

func TestHelp(t *testing.T) {
	fs := newTestSet()
	var output bytes.Buffer
	fs.SetOutput(&output)
	fs.Bool("v", false, "verbose")
	err := fs.Parse([]string{"-h"})
	if !errors.Is(err, ErrHelp) {
		t.Fatalf("err=%v", err)
	}
	if output.String() != "Usage of demo:\n  -v\tverbose\n" {
		t.Fatalf("output=%q", output.String())
	}

	fs = newTestSet()
	output.Reset()
	fs.SetOutput(&output)
	if err := fs.Parse([]string{"--help"}); !errors.Is(err, ErrHelp) {
		t.Fatalf("err=%v", err)
	}
	if !strings.HasPrefix(output.String(), "Usage of demo:\n") {
		t.Fatalf("output=%q", output.String())
	}
}

func TestCustomH(t *testing.T) {
	fs := newTestSet()
	host := fs.String("h", "", "host")
	if err := fs.Parse([]string{"-h", "example"}); err != nil {
		t.Fatal(err)
	}
	if *host != "example" {
		t.Fatalf("got %q", *host)
	}
}

func TestIntForms(t *testing.T) {
	cases := []struct {
		text     string
		expected int64
	}{
		{"10", 10}, {"+10", 10}, {"-10", -10}, {"0x10", 16}, {"0X10", 16},
		{"0b101", 5}, {"0o17", 15}, {"017", 15}, {"0", 0}, {"0_7", 7},
		{"1_000", 1000}, {"0x_10", 16},
	}
	for _, test := range cases {
		fs := newTestSet()
		count := fs.Int("n", 0, "count")
		if err := fs.Parse([]string{fmt.Sprintf("-n=%s", test.text)}); err != nil {
			t.Errorf("%q: %v", test.text, err)
			continue
		}
		if *count != test.expected {
			t.Errorf("%q: got %d want %d", test.text, *count, test.expected)
		}
	}
}

func TestIntErrors(t *testing.T) {
	for _, text := range []string{"", "abc", "08", "1_", "_1", "1__0", "0x"} {
		message, _ := parseErrorCase([]string{fmt.Sprintf("-n=%s", text)})
		expected := fmt.Sprintf("invalid value %q for flag -n: parse error", text)
		if message != expected {
			t.Errorf("%q: got %q want %q", text, message, expected)
		}
	}
	for _, text := range []string{"9223372036854775808", "-9223372036854775809"} {
		message, _ := parseErrorCase([]string{fmt.Sprintf("-n=%s", text)})
		expected := fmt.Sprintf("invalid value %q for flag -n: value out of range", text)
		if message != expected {
			t.Errorf("%q: got %q want %q", text, message, expected)
		}
	}

	fs := newTestSet()
	count := fs.Int("n", 0, "count")
	if err := fs.Parse([]string{"-n=-9223372036854775808"}); err != nil {
		t.Fatal(err)
	}
	if *count != math.MinInt64 {
		t.Fatalf("got %d", *count)
	}
}

func TestFloatForms(t *testing.T) {
	cases := []struct {
		text     string
		expected float64
	}{
		{"3.5", 3.5}, {"1e3", 1000}, {"-2.25", -2.25}, {".5", 0.5}, {"5.", 5},
		{"1_0.5", 10.5}, {"1e1_0", 1e10}, {"0x1p-2", 0.25}, {"0x1p0", 1},
		{"0x_1p0", 1}, {"0x1p1_0", 1024}, {"0x.8p0", 0.5}, {"0x1.p0", 1},
		{"0x1.8p3", 12}, {"Inf", math.Inf(1)}, {"+Inf", math.Inf(1)},
		{"-Infinity", math.Inf(-1)},
	}
	for _, test := range cases {
		fs := newTestSet()
		rate := fs.Float("r", 0, "rate")
		if err := fs.Parse([]string{"-r", test.text}); err != nil {
			t.Errorf("%q: %v", test.text, err)
			continue
		}
		if *rate != test.expected {
			t.Errorf("%q: got %v want %v", test.text, *rate, test.expected)
		}
	}

	fs := newTestSet()
	rate := fs.Float("r", 0, "rate")
	if err := fs.Parse([]string{"-r=NaN"}); err != nil {
		t.Fatal(err)
	}
	if !math.IsNaN(*rate) {
		t.Fatalf("got %v", *rate)
	}
}

func TestFloatErrors(t *testing.T) {
	for _, text := range []string{
		"", "1.2.3", "1e", " 1", "abc", "1_.5", "1._5", "1_e10", "_1.0", "1.0_",
		"1__0.5", "+NaN", "-NaN", "0x1.8", "0x1_p0", "0x1p_0", "0x1p", "0x.p0",
		"0x1p+", "0x1p1_",
	} {
		fs := newTestSet()
		fs.SetOutput(&bytes.Buffer{})
		fs.Float("r", 0, "rate")
		err := fs.Parse([]string{fmt.Sprintf("-r=%s", text)})
		expected := fmt.Sprintf("invalid value %q for flag -r: parse error", text)
		if err == nil || err.Error() != expected {
			t.Errorf("%q: got %v want %q", text, err, expected)
		}
	}
	for _, text := range []string{"1e400", "0x1p99999"} {
		fs := newTestSet()
		fs.SetOutput(&bytes.Buffer{})
		fs.Float("r", 0, "rate")
		err := fs.Parse([]string{fmt.Sprintf("-r=%s", text)})
		expected := fmt.Sprintf("invalid value %q for flag -r: value out of range", text)
		if err == nil || err.Error() != expected {
			t.Errorf("%q: got %v want %q", text, err, expected)
		}
	}
}

func TestUsageLayout(t *testing.T) {
	fs := newTestSet()
	fs.Bool("v", false, "verbose")
	fs.Int("count", 3, "how many")
	fs.String("name", "", "who")
	fs.Float("rate", 0.5, "rate `ratio`")
	fs.String("tag", "x", "tag")
	var output bytes.Buffer
	fs.SetOutput(&output)
	fs.PrintDefaults()
	expected := "  -count int\n" +
		"    \thow many (default 3)\n" +
		"  -name string\n" +
		"    \twho\n" +
		"  -rate ratio\n" +
		"    \trate ratio (default 0.5)\n" +
		"  -tag string\n" +
		"    \ttag (default \"x\")\n" +
		"  -v\tverbose\n"
	if output.String() != expected {
		t.Fatalf("got %q", output.String())
	}
}

func TestBoolDefault(t *testing.T) {
	fs := newTestSet()
	fs.Bool("on", true, "enabled")
	var output bytes.Buffer
	fs.SetOutput(&output)
	fs.PrintDefaults()
	if output.String() != "  -on\n    \tenabled (default true)\n" {
		t.Fatalf("got %q", output.String())
	}
}

func TestDuplicateRegistrationPanics(t *testing.T) {
	defer func() {
		if recover() == nil {
			t.Fatal("expected panic")
		}
	}()
	fs := newTestSet()
	fs.Int("n", 0, "count")
	fs.String("n", "", "name")
}

func TestVisitAndSet(t *testing.T) {
	fs := newTestSet()
	count := fs.Int("n", 0, "count")
	fs.Bool("v", false, "verbose")
	if err := fs.Parse([]string{"-v"}); err != nil {
		t.Fatal(err)
	}
	var visited []string
	fs.Visit(func(flag *Flag) { visited = append(visited, flag.Name) })
	if !slices.Equal(visited, []string{"v"}) {
		t.Fatalf("visited=%v", visited)
	}
	var all []string
	fs.VisitAll(func(flag *Flag) { all = append(all, flag.Name) })
	if !slices.Equal(all, []string{"n", "v"}) {
		t.Fatalf("all=%v", all)
	}
	if err := fs.Set("n", "7"); err != nil {
		t.Fatal(err)
	}
	if *count != 7 || fs.NFlag() != 2 {
		t.Fatalf("count=%d nflag=%d", *count, fs.NFlag())
	}
	if err := fs.Set("x", "1"); err == nil || err.Error() != "no such flag -x" {
		t.Fatalf("err=%v", err)
	}
}

type csvValue struct {
	items []string
}

func (c *csvValue) String() string { return strings.Join(c.items, ",") }

func (c *csvValue) Set(text string) error {
	c.items = strings.Split(text, ",")
	return nil
}

func TestCustomValue(t *testing.T) {
	fs := newTestSet()
	csv := &csvValue{}
	fs.Var(csv, "csv", "comma separated")
	if err := fs.Parse([]string{"-csv", "a,b", "-csv=c"}); err != nil {
		t.Fatal(err)
	}
	if !slices.Equal(csv.items, []string{"c"}) {
		t.Fatalf("items=%v", csv.items)
	}
}

func TestFunc(t *testing.T) {
	fs := newTestSet()
	var seen []string
	fs.Func("f", "callback", func(text string) error {
		seen = append(seen, text)
		return nil
	})
	if err := fs.Parse([]string{"-f", "a", "-f=b"}); err != nil {
		t.Fatal(err)
	}
	if !slices.Equal(seen, []string{"a", "b"}) {
		t.Fatalf("seen=%v", seen)
	}

	fs = newTestSet()
	fs.SetOutput(&bytes.Buffer{})
	fs.Func("f", "callback", func(string) error { return errors.New("nope") })
	err := fs.Parse([]string{"-f", "x"})
	if err == nil || err.Error() != `invalid value "x" for flag -f: nope` {
		t.Fatalf("err=%v", err)
	}
}

func TestDefaultSnapshot(t *testing.T) {
	fs := newTestSet()
	count := fs.Int("n", 0, "count")
	if err := fs.Parse([]string{"-n", "3"}); err != nil {
		t.Fatal(err)
	}
	flag := fs.Lookup("n")
	if flag.DefValue != "0" || *count != 3 || flag.Value.String() != "3" {
		t.Fatalf("def=%q count=%d string=%q", flag.DefValue, *count, flag.Value.String())
	}
}

func TestUnquoteUsage(t *testing.T) {
	fs := newTestSet()
	fs.String("file", "", "read `path` now")
	placeholder, usage := UnquoteUsage(fs.Lookup("file"))
	if placeholder != "path" || usage != "read path now" {
		t.Fatalf("placeholder=%q usage=%q", placeholder, usage)
	}
	fs = newTestSet()
	fs.String("file", "", "read `path now")
	placeholder, usage = UnquoteUsage(fs.Lookup("file"))
	if placeholder != "string" || usage != "read `path now" {
		t.Fatalf("placeholder=%q usage=%q", placeholder, usage)
	}
}

func TestFloatFormat(t *testing.T) {
	cases := []struct {
		value    float64
		expected string
	}{
		{3, "3"}, {0.5, "0.5"}, {1e20, "1e+20"}, {1e-5, "1e-05"},
		{math.Copysign(0, -1), "-0"}, {math.Inf(1), "+Inf"}, {math.Inf(-1), "-Inf"},
	}
	for _, test := range cases {
		if got := formatFloat(test.value); got != test.expected {
			t.Errorf("%v: got %q want %q", test.value, got, test.expected)
		}
	}
	if got := formatFloat(math.NaN()); got != "NaN" {
		t.Errorf("NaN: got %q", got)
	}
}
