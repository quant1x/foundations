// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package data

// zone 的用例: 码表、固定偏移、非法名、缺口/折叠与托管目录。
//
// 运行: go test ./panshi/data/
//
// 样本在内存里现拼 TZif, **仓库不保存任何 TZif 字节**; 用例不出网。

import (
	"bytes"
	"crypto/sha256"
	"encoding/binary"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"slices"
	"testing"
	"time"
)

// 2024-03-10T07:00Z 前拨(-5 -> -4), 2024-11-03T06:00Z 回拨(-4 -> -5)
const (
	spring = int32(1_710_054_000)
	autumn = int32(1_730_613_600)
)

type tzType struct {
	offset int32
	dst    bool
	name   string
}

type tzTransition struct {
	at   int32
	kind uint8
}

// buildTZif 拼一个 TZif v1(RFC 8536): 头 + 转移时刻 + 类型索引 + 类型记录 + 缩写。
func buildTZif(transitions []tzTransition, types []tzType) []byte {
	designations := make([]byte, 0, 16)
	index := make([]byte, len(types))
	for i, item := range types {
		index[i] = byte(len(designations))
		designations = append(designations, item.name...)
		designations = append(designations, 0)
	}

	var buffer bytes.Buffer
	buffer.WriteString("TZif\x00")
	buffer.Write(make([]byte, 15))
	counts := []uint32{0, 0, 0, uint32(len(transitions)), uint32(len(types)), uint32(len(designations))}
	for _, count := range counts {
		_ = binary.Write(&buffer, binary.BigEndian, count)
	}
	for _, transition := range transitions {
		_ = binary.Write(&buffer, binary.BigEndian, transition.at)
	}
	for _, transition := range transitions {
		buffer.WriteByte(transition.kind)
	}
	for i, item := range types {
		_ = binary.Write(&buffer, binary.BigEndian, item.offset)
		if item.dst {
			buffer.WriteByte(1)
		} else {
			buffer.WriteByte(0)
		}
		buffer.WriteByte(index[i])
	}
	buffer.Write(designations)
	return buffer.Bytes()
}

// buildTZifV2 拼一个只带 POSIX 尾部的 TZif v2: 两份头与数据块, 尾部一行规则。
func buildTZifV2(types []tzType, footer string) []byte {
	designations := make([]byte, 0, 16)
	index := make([]byte, len(types))
	for i, item := range types {
		index[i] = byte(len(designations))
		designations = append(designations, item.name...)
		designations = append(designations, 0)
	}

	var buffer bytes.Buffer
	counts := []uint32{0, 0, 0, 0, uint32(len(types)), uint32(len(designations))}
	for range 2 {
		buffer.WriteString("TZif2")
		buffer.Write(make([]byte, 15))
		for _, count := range counts {
			_ = binary.Write(&buffer, binary.BigEndian, count)
		}
		for i, item := range types {
			_ = binary.Write(&buffer, binary.BigEndian, item.offset)
			if item.dst {
				buffer.WriteByte(1)
			} else {
				buffer.WriteByte(0)
			}
			buffer.WriteByte(index[i])
		}
		buffer.Write(designations)
	}
	buffer.WriteByte('\n')
	buffer.WriteString(footer)
	buffer.WriteByte('\n')
	return buffer.Bytes()
}

func dstLocation(t *testing.T) *time.Location {
	t.Helper()
	data := buildTZif(
		[]tzTransition{{at: spring, kind: 1}, {at: autumn, kind: 0}},
		[]tzType{{offset: -5 * 3600, name: "EST"}, {offset: -4 * 3600, dst: true, name: "EDT"}},
	)
	location, err := time.LoadLocationFromTZData("Test/Dst", data)
	if err != nil {
		t.Fatalf("合成的 TZif 应可解析: %v", err)
	}
	return location
}

func TestZonesAndContains(t *testing.T) {
	base := t.TempDir()
	zoneinfo := filepath.Join(base, "2026.6", "tzdata", "zoneinfo", "Test")
	if err := os.MkdirAll(zoneinfo, 0o755); err != nil {
		t.Fatalf("建临时目录: %v", err)
	}
	if err := os.WriteFile(filepath.Join(zoneinfo, "Fixed"), buildTZif(nil, []tzType{{offset: 8 * 3600, name: "CST"}}), 0o644); err != nil {
		t.Fatalf("写 TZif: %v", err)
	}
	if err := os.WriteFile(filepath.Join(base, "2026.6", "version"), []byte("2026.6\n"), 0o644); err != nil {
		t.Fatalf("写版本: %v", err)
	}
	if err := os.WriteFile(filepath.Join(base, "current"), []byte("2026.6\n"), 0o644); err != nil {
		t.Fatalf("写 current: %v", err)
	}
	if err := os.WriteFile(filepath.Join(base, "2026.6", "zones"), []byte("Test/Fixed\nTest/Dst\n"), 0o644); err != nil {
		t.Fatalf("写清单: %v", err)
	}

	t.Setenv("PANSHI_TZDB_DIR", base)
	names, err := Zones()
	if err != nil {
		t.Fatalf("Zones: %v", err)
	}
	if len(names) != 2 || names[0] != "Test/Dst" || names[1] != "Test/Fixed" {
		t.Errorf("Zones = %v, 期望 [Test/Dst Test/Fixed]", names)
	}
	if ok, err := Contains("Test/Fixed"); err != nil || !ok {
		t.Errorf("Contains(Test/Fixed) = %v, %v", ok, err)
	}
	if ok, err := Contains("Mars/Olympus"); err != nil || ok {
		t.Errorf("Contains(Mars/Olympus) = %v, %v", ok, err)
	}
	if ok, err := Contains("UTC"); err != nil || !ok {
		t.Errorf("Contains(UTC) 应直接为真, 得到 %v, %v", ok, err)
	}

	if err := os.Remove(filepath.Join(base, "2026.6", "zones")); err != nil {
		t.Fatalf("删清单: %v", err)
	}
	fallback, err := Zones()
	if err != nil {
		t.Fatalf("无清单时 Zones: %v", err)
	}
	if len(fallback) != 1 || fallback[0] != "Test/Fixed" {
		t.Errorf("无清单时退化为扫描, 得到 %v", fallback)
	}
}

func TestFixedOffsets(t *testing.T) {
	cases := map[string]int{
		"UTC":       0,
		"Etc/UTC":   0,
		"Etc/GMT+8": -8 * 3600,
		"Etc/GMT-8": 8 * 3600,
	}
	for name, expected := range cases {
		offset, err := OffsetAt(name, 0)
		if err != nil {
			t.Fatalf("%s: %v", name, err)
		}
		if offset != expected {
			t.Errorf("%s = %d, 期望 %d", name, offset, expected)
		}
	}
}

func TestInvalidNames(t *testing.T) {
	for _, name := range []string{"../etc/passwd", "/abs/path", `Asia\Shanghai`, "", "Asia/../Shanghai"} {
		if _, err := Load(name); !errors.Is(err, ErrInvalidName) {
			t.Errorf("%q 应报 ErrInvalidName, 实际 %v", name, err)
		}
	}
	if key, err := canonical("Asia//Shanghai"); err != nil || key != "Asia/Shanghai" {
		t.Errorf("重复分隔符应折叠, 得到 %q, %v", key, err)
	}
}

func TestClassifyAndResolve(t *testing.T) {
	location := dstLocation(t)
	cases := []struct {
		label string
		civil time.Time
		kind  LocalKind
	}{
		{"缺口", time.Date(2024, 3, 10, 2, 30, 0, 0, time.UTC), LocalGap},
		{"折叠", time.Date(2024, 11, 3, 1, 30, 0, 0, time.UTC), LocalFold},
		{"正常", time.Date(2024, 7, 1, 12, 0, 0, 0, time.UTC), LocalOK},
	}
	for _, item := range cases {
		if got := classify(location, item.civil); got != item.kind {
			t.Errorf("%s: classify = %q, 期望 %q", item.label, got, item.kind)
		}
	}

	gap := time.Date(2024, 3, 10, 2, 30, 0, 0, time.UTC)
	if got, want := resolve(location, gap), int64(spring)+1800; got != want {
		t.Errorf("缺口应按 EST(-5) 解释: %d, 期望 %d", got, want)
	}
	fold := time.Date(2024, 11, 3, 1, 30, 0, 0, time.UTC)
	if got, want := resolve(location, fold), int64(autumn)-1800; got != want {
		t.Errorf("折叠应取较早一次: %d, 期望 %d", got, want)
	}
}

func TestLoadPosix(t *testing.T) {
	plain, err := LoadPosix("CST-8")
	if err != nil {
		t.Fatalf("LoadPosix: %v", err)
	}
	moment := time.Unix(0, 0).In(plain)
	if name, offset := moment.Zone(); name != "CST" || offset != 8*3600 {
		t.Errorf("CST-8 = %s/%d", name, offset)
	}
	for _, bad := range []string{"", "EST", "EST5EDT", "CST-8x", "EST5EDT,M3.2.0"} {
		if _, err := LoadPosix(bad); !errors.Is(err, ErrInvalidPosix) {
			t.Errorf("LoadPosix(%q) = %v, 期望 ErrInvalidPosix", bad, err)
		}
	}
}

func TestManagedDirectory(t *testing.T) {
	base := t.TempDir()
	zoneinfo := filepath.Join(base, "2026.6", "tzdata", "zoneinfo", "Test")
	if err := os.MkdirAll(zoneinfo, 0o755); err != nil {
		t.Fatalf("建临时目录: %v", err)
	}
	data := buildTZif(nil, []tzType{{offset: 8 * 3600, name: "CST"}})
	if err := os.WriteFile(filepath.Join(zoneinfo, "Fixed"), data, 0o644); err != nil {
		t.Fatalf("写 TZif: %v", err)
	}
	for path, content := range map[string]string{
		filepath.Join(base, "2026.6", "version"): "2026.6\n",
		filepath.Join(base, "2026.6", "iana"):    "2026f\n",
		filepath.Join(base, "current"):           "2026.6\n",
	} {
		if err := os.WriteFile(path, []byte(content), 0o644); err != nil {
			t.Fatalf("写 %s: %v", path, err)
		}
	}

	t.Setenv("PANSHI_TZDB_DIR", base)
	offset, err := OffsetAt("Test/Fixed", 0)
	if err != nil {
		t.Fatalf("托管目录读取失败: %v", err)
	}
	if offset != 8*3600 {
		t.Errorf("偏移 = %d, 期望 %d", offset, 8*3600)
	}
	if version, ok := IanaVersion(); !ok || version != "2026f" {
		t.Errorf("IANA 版本 = %q (%v), 期望 2026f", version, ok)
	}
}

// TestLiveDownload 走一遍真实的探测 / 下载 / 解压 / 换目录, 默认跳过:
// PANSHI_LIVE_TZDB=1 go test ./panshi/data/ -run TestLiveDownload
func TestLiveDownload(t *testing.T) {
	if os.Getenv("PANSHI_LIVE_TZDB") == "" {
		t.Skip("设置 PANSHI_LIVE_TZDB=1 才跑真实下载")
	}
	if os.Getenv("PANSHI_TZDB_DIR") != "" {
		t.Skip("托管模式下不涉及下载")
	}
	t.Setenv("PANSHI_HOME", t.TempDir())
	offset, err := OffsetAt("Asia/Shanghai", 0)
	if err != nil {
		t.Fatalf("下载后应能取到上海时区: %v", err)
	}
	if offset != 8*3600 {
		t.Errorf("偏移 = %d, 期望 %d", offset, 8*3600)
	}
	if version, ok := IanaVersion(); !ok || version == "" {
		t.Errorf("下载后应记录 IANA 版本, 实际 %q (%v)", version, ok)
	}
	names, err := Zones()
	if err != nil || len(names) < 500 {
		t.Errorf("下载后应能枚举全量清单: %d 项, %v", len(names), err)
	}
	if ok, err := Contains("Asia/Shanghai"); err != nil || !ok {
		t.Errorf("Contains(Asia/Shanghai) = %v, %v", ok, err)
	}
}

type pythonSamples struct {
	Zones   []string          `json:"zones"`
	Hashes  map[string]string `json:"sha256"`
	Offsets []struct {
		Zone      string `json:"zone"`
		Timestamp int64  `json:"timestamp"`
		Offset    int    `json:"offset"`
	} `json:"offsets"`
	Civils []struct {
		Zone      string `json:"zone"`
		Civil     [6]int `json:"civil"`
		Kind      string `json:"kind"`
		Timestamp int64  `json:"timestamp"`
	} `json:"civils"`
	Posix []struct {
		Spec         string `json:"spec"`
		Timestamp    int64  `json:"timestamp"`
		Offset       int    `json:"offset"`
		Abbreviation string `json:"abbreviation"`
		IsDST        bool   `json:"isdst"`
	} `json:"posix"`
	Transitions []struct {
		Zone  string  `json:"zone"`
		Start int64   `json:"start"`
		End   int64   `json:"end"`
		Times []int64 `json:"times"`
	} `json:"transitions"`
	Infos []struct {
		Zone         string `json:"zone"`
		Timestamp    int64  `json:"timestamp"`
		Offset       int    `json:"offset"`
		Abbreviation string `json:"abbreviation"`
		IsDST        bool   `json:"isdst"`
	} `json:"infos"`
}

// TestPythonSamples 读 Python 生成的样本: 先比对 TZif 摘要, 再逐条断言。
func TestPythonSamples(t *testing.T) {
	raw, err := os.ReadFile("zone_samples.json")
	if err != nil {
		t.Fatalf("读取对拍样本: %v", err)
	}
	var samples pythonSamples
	if err := json.Unmarshal(raw, &samples); err != nil {
		t.Fatalf("解析对拍样本: %v", err)
	}

	base := t.TempDir()
	zoneinfo := filepath.Join(base, "2026.6", "tzdata", "zoneinfo", "Test")
	if err := os.MkdirAll(zoneinfo, 0o755); err != nil {
		t.Fatalf("建临时目录: %v", err)
	}
	fixed := buildTZif(nil, []tzType{{offset: 8 * 3600, name: "CST"}})
	dst := buildTZif(
		[]tzTransition{{at: spring, kind: 1}, {at: autumn, kind: 0}},
		[]tzType{{offset: -5 * 3600, name: "EST"}, {offset: -4 * 3600, dst: true, name: "EDT"}},
	)
	posix := buildTZifV2(
		[]tzType{{offset: -5 * 3600, name: "EST"}, {offset: -4 * 3600, dst: true, name: "EDT"}},
		"EST5EDT,M3.2.0,M11.1.0",
	)
	for name, data := range map[string][]byte{"Fixed": fixed, "Dst": dst, "Posix": posix} {
		if err := os.WriteFile(filepath.Join(zoneinfo, name), data, 0o644); err != nil {
			t.Fatalf("写 TZif: %v", err)
		}
	}
	for path, content := range map[string]string{
		filepath.Join(base, "2026.6", "version"): "2026.6\n",
		filepath.Join(base, "current"):           "2026.6\n",
		filepath.Join(base, "2026.6", "zones"):   "Test/Dst\nTest/Fixed\nTest/Posix\n",
	} {
		if err := os.WriteFile(path, []byte(content), 0o644); err != nil {
			t.Fatalf("写 %s: %v", path, err)
		}
	}
	t.Setenv("PANSHI_TZDB_DIR", base)

	for name, data := range map[string][]byte{"Test/Fixed": fixed, "Test/Dst": dst, "Test/Posix": posix} {
		digest := fmt.Sprintf("%x", sha256.Sum256(data))
		if samples.Hashes[name] != digest {
			t.Errorf("%s 的 TZif 摘要不一致: %s != %s", name, digest, samples.Hashes[name])
		}
	}

	names, err := Zones()
	if err != nil {
		t.Fatalf("Zones: %v", err)
	}
	if !slices.Equal(names, samples.Zones) {
		t.Errorf("清单 = %v, 期望 %v", names, samples.Zones)
	}
	for _, item := range samples.Offsets {
		offset, err := OffsetAt(item.Zone, item.Timestamp)
		if err != nil || offset != item.Offset {
			t.Errorf("%s@%d = %d (%v), 期望 %d", item.Zone, item.Timestamp, offset, err, item.Offset)
		}
	}
	for _, item := range samples.Posix {
		zone, err := LoadPosix(item.Spec)
		if err != nil {
			t.Errorf("LoadPosix(%q): %v", item.Spec, err)
			continue
		}
		moment := time.Unix(item.Timestamp, 0).In(zone)
		name, offset := moment.Zone()
		if offset != item.Offset || name != item.Abbreviation || moment.IsDST() != item.IsDST {
			t.Errorf("%q@%d = %s/%d/%v, 期望 %s/%d/%v", item.Spec, item.Timestamp, name, offset, moment.IsDST(), item.Abbreviation, item.Offset, item.IsDST)
		}
	}
	for _, item := range samples.Transitions {
		times, err := Transitions(item.Zone, item.Start, item.End)
		if err != nil || !slices.Equal(times, item.Times) {
			t.Errorf("%s [%d,%d) = %v (%v), 期望 %v", item.Zone, item.Start, item.End, times, err, item.Times)
		}
	}
	for _, item := range samples.Infos {
		info, err := OffsetInfoOf(item.Zone, item.Timestamp)
		if err != nil || info.Offset != item.Offset || info.Abbreviation != item.Abbreviation || info.IsDST != item.IsDST {
			t.Errorf("%s@%d = %+v (%v), 期望 offset=%d abbr=%q isdst=%v", item.Zone, item.Timestamp, info, err, item.Offset, item.Abbreviation, item.IsDST)
		}
	}
	for _, item := range samples.Civils {
		civil := time.Date(item.Civil[0], time.Month(item.Civil[1]), item.Civil[2], item.Civil[3], item.Civil[4], item.Civil[5], 0, time.UTC)
		kind, err := ClassifyLocal(item.Zone, civil)
		if err != nil || string(kind) != item.Kind {
			t.Errorf("%s %v 分类 = %q (%v), 期望 %q", item.Zone, item.Civil, kind, err, item.Kind)
		}
		stamp, err := ToTimestamp(item.Zone, civil)
		if err != nil || stamp != item.Timestamp {
			t.Errorf("%s %v 时间戳 = %d (%v), 期望 %d", item.Zone, item.Civil, stamp, err, item.Timestamp)
		}
	}
}
