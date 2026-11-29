// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package base

import "testing"

// 与 Python / Rust 同一批样本逐条对齐 (mpr/base/globmatch_test.py)。

func TestEmptyAndDegenerate(t *testing.T) {
	cases := []struct {
		path, pattern string
		want          bool
	}{
		{"", "a", false},
		{"a", "", false},
		{"a", "/", false},
		{"a", "a?", false},
		{"a", "[", false},
		{"[", "[", true},
		{"]", "[]]", true},
		{"a", "[]", false},
	}
	for _, c := range cases {
		if got := Match(c.path, c.pattern); got != c.want {
			t.Errorf("Match(%q, %q) = %v, want %v", c.path, c.pattern, got, c.want)
		}
	}
}

func TestGlobstarZeroOrMoreSegments(t *testing.T) {
	cases := []struct {
		path, pattern string
		want          bool
	}{
		{"stb.h", "**/*.h", true},
		{"a/b/c.h", "**/*.h", true},
		{"a/c.h", "a/**/c.h", true},
		{"a/x/y/c.h", "a/**/c.h", true},
		{"mpr/3rd/stb.h", "mpr/3rd/**", true},
		{"mpr/3rd/a/b.h", "mpr/3rd/**", true},
	}
	for _, c := range cases {
		if got := Match(c.path, c.pattern); got != c.want {
			t.Errorf("Match(%q, %q) = %v, want %v", c.path, c.pattern, got, c.want)
		}
	}
}

func TestAnchored(t *testing.T) {
	cases := []struct {
		path, pattern string
		want          bool
	}{
		{"libs/stb.h", "libs/*.h", true},
		{"libs/sub/stb.h", "libs/*.h", false},
		{"x/libs/stb.h", "libs/*.h", false},
		{"x/mpr/3rd/a.h", "mpr/3rd/**", false},
		{"mpr/3rdish/x.h", "mpr/3rd/**", false},
		{"b/a/c.h", "a/**/c.h", false},
	}
	for _, c := range cases {
		if got := Match(c.path, c.pattern); got != c.want {
			t.Errorf("Match(%q, %q) = %v, want %v", c.path, c.pattern, got, c.want)
		}
	}
}

func TestSingleSegmentWildcards(t *testing.T) {
	cases := []struct {
		path, pattern string
		want          bool
	}{
		{"a.h", "*.h", true},
		{"a.c", "*.h", false},
		{"a1.h", "a?.h", true},
		{"a1.h", "a[0-9].h", true},
		{"a.h", "a[0-9].h", false},
		{"a5.h", "a[!0-9].h", false},
		{"ax.h", "a[!0-9].h", true},
		{"a-.h", "a[a-].h", true},
		{"az.h", "a[a-].h", false},
		{"a[b.h", "a[b.h", true},
	}
	for _, c := range cases {
		if got := Match(c.path, c.pattern); got != c.want {
			t.Errorf("Match(%q, %q) = %v, want %v", c.path, c.pattern, got, c.want)
		}
	}
}

func TestRootAbsoluteForm(t *testing.T) {
	cases := []struct {
		path, pattern string
		want          bool
	}{
		{"/mpr/3rd/a.h", "mpr/3rd/**", true},
		{"mpr/3rd/a.h", "/mpr/3rd/**", true},
		{"/mpr/3rd/a.h", "/mpr/3rd/**", true},
		{"/x/mpr/3rd/a.h", "/mpr/3rd/**", false},
		{"/a/b.h", "/**/*.h", true},
	}
	for _, c := range cases {
		if got := Match(c.path, c.pattern); got != c.want {
			t.Errorf("Match(%q, %q) = %v, want %v", c.path, c.pattern, got, c.want)
		}
	}
}

func TestDotfileAndCase(t *testing.T) {
	if !Match(".hidden.h", "*.h") {
		t.Error(`Match(".hidden.h", "*.h") = false, want true`)
	}
	if Match("A.H", "*.h") {
		t.Error(`Match("A.H", "*.h") = true, want false`)
	}
}

func TestTrailingGlobstarNeedsOneSegment(t *testing.T) {
	cases := []struct {
		path, pattern string
		want          bool
	}{
		{"a", "a/**", false},
		{"a/b", "a/**", true},
		{"a/b/c", "a/**", true},
		{"a", "**", true},
	}
	for _, c := range cases {
		if got := Match(c.path, c.pattern); got != c.want {
			t.Errorf("Match(%q, %q) = %v, want %v", c.path, c.pattern, got, c.want)
		}
	}
}

func TestEmptyInputs(t *testing.T) {
	if Match("", "**") {
		t.Error(`Match("", "**") = true, want false`)
	}
	if Match("a.h", "") {
		t.Error(`Match("a.h", "") = true, want false`)
	}
	if MatchAny("a.h", nil) {
		t.Error("MatchAny(a.h, nil) = true, want false")
	}
}

func TestMatchAny(t *testing.T) {
	if !MatchAny("libs/a.h", []string{"mpr/3rd/**", "libs/*.h"}) {
		t.Error("MatchAny hit = false, want true")
	}
	if MatchAny("libs/a.h", []string{"mpr/3rd/**", "**.c"}) {
		t.Error("MatchAny hit = true, want false")
	}
}
