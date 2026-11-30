// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

// Package data 数据域: 与业务无关的数据口径。
//
// 语义以 Python spec(`panshi/data/`)为准。当前落地时区契约 [Zones] / [Contains] / [Load]
// 与数据引导 `tzdb.go`; 地区码映射是业务口径, 在 `region.go`。工作日与交易日历尚未迁入。
package data

import (
	"errors"
	"fmt"
	"io/fs"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
	"time"
)

// LocalKind 是墙钟时刻在该时区的类型。
type LocalKind string

const (
	// LocalOK 唯一对应。
	LocalOK LocalKind = "ok"
	// LocalGap 夏令时前跳跳过的钟点, 现实中不存在。
	LocalGap LocalKind = "gap"
	// LocalFold 回拨后重复出现的钟点, 有两个对应时刻。
	LocalFold LocalKind = "fold"
)

var (
	// ErrInvalidName 名字为空、绝对路径、含反斜杠 / 冒号, 或带 . / .. 段。
	ErrInvalidName = errors.New("invalid zone name")
	// ErrUnknownZone 名字合法但 tzdb 里没有。
	ErrUnknownZone = errors.New("unknown zone")
)

// OffsetInfo 是某时刻在该时区的偏移、缩写与 DST 标志。
type OffsetInfo struct {
	// Offset 是 UTC 偏移, 单位秒。
	Offset int
	// Abbreviation 是时区缩写, 如 CST / EDT。
	Abbreviation string
	// IsDST 表示该时刻是否处于夏令时。
	IsDST bool
}

// TimezoneOf 返回某地区的 IANA 时区; 未登记的返回 UTC。
// Zones 返回当前 tzdb 的全部时区名, 去重后排序。
//
// 来源是 wheel 自带的 tzdata/zones 清单(安装时落到 <版本>/zones); 老缓存没有这份清单时,
// 退化为遍历 tzdata/zoneinfo/。
func Zones() ([]string, error) {
	versionDir, err := ensureTZDB()
	if err != nil {
		return nil, err
	}
	if listed := readListing(versionDir); len(listed) > 0 {
		return listed, nil
	}
	root := filepath.Join(versionDir, "tzdata", "zoneinfo")
	names, err := collectZoneNames(root)
	if err != nil {
		return nil, fmt.Errorf("%w: 遍历 %s 失败: %v", ErrTzdb, root, err)
	}
	sort.Strings(names)
	return names, nil
}

// Contains 报告某个时区名是否可用。
//
// 固定偏移(UTC / Etc/UTC / Etc/GMT±n)直接为真, 不触盘; 其余名字查全量清单。
func Contains(name string) (bool, error) {
	key, err := canonical(name)
	if err != nil {
		return false, err
	}
	if _, ok := fixedOffset(key); ok {
		return true, nil
	}
	names, err := Zones()
	if err != nil {
		return false, err
	}
	for _, zone := range names {
		if zone == key {
			return true, nil
		}
	}
	return false, nil
}

func readListing(versionDir string) []string {
	raw, err := os.ReadFile(filepath.Join(versionDir, zonesList))
	if err != nil {
		return nil
	}
	seen := make(map[string]struct{})
	for _, line := range strings.Split(string(raw), "\n") {
		line = strings.TrimSpace(line)
		if line == "" || strings.HasPrefix(line, "#") {
			continue
		}
		seen[line] = struct{}{}
	}
	names := make([]string, 0, len(seen))
	for name := range seen {
		names = append(names, name)
	}
	sort.Strings(names)
	return names
}

func collectZoneNames(root string) ([]string, error) {
	var names []string
	err := filepath.WalkDir(root, func(path string, entry fs.DirEntry, err error) error {
		if err != nil {
			return err
		}
		if entry.IsDir() {
			return nil
		}
		file, err := os.Open(path)
		if err != nil {
			return err
		}
		magic := make([]byte, 4)
		count, _ := file.Read(magic)
		_ = file.Close()
		if count < 4 || string(magic) != "TZif" {
			return nil
		}
		relative, err := filepath.Rel(root, path)
		if err != nil {
			return err
		}
		names = append(names, filepath.ToSlash(relative))
		return nil
	})
	if err != nil {
		return nil, err
	}
	return names, nil
}

// Load 按时区名取 *time.Location, 数据来自 tzdb 缓存。
//
// 固定偏移(UTC / Etc/UTC / Etc/GMT±n)直接构造, 不触发下载。
func Load(name string) (*time.Location, error) {
	key, err := canonical(name)
	if err != nil {
		return nil, err
	}
	if zone, ok := fixedOffset(key); ok {
		return zone, nil
	}
	directory, err := zoneinfoDir()
	if err != nil {
		return nil, err
	}
	data, err := os.ReadFile(filepath.Join(directory, filepath.FromSlash(key)))
	if err != nil {
		return nil, fmt.Errorf("%w: %s", ErrUnknownZone, key)
	}
	zone, err := Parse(key, data)
	if err != nil {
		return nil, fmt.Errorf("解析 TZif 失败 %s: %w", key, err)
	}
	return zone, nil
}

// OffsetAt 返回某时刻在该时区的 UTC 偏移, 单位秒(东八区为 28800)。
func OffsetAt(name string, timestamp int64) (int, error) {
	info, err := OffsetInfoOf(name, timestamp)
	return info.Offset, err
}

// OffsetInfoOf 返回某时刻在该时区的偏移、缩写与 DST 标志。
//
// 缩写来自 TZif 的类型记录或尾部的 POSIX TZ 字符串; 固定偏移(UTC / Etc/GMT±n)不触盘,
// 缩写与 tzdata 一致(UTC 与 -08 / +08)。
func OffsetInfoOf(name string, timestamp int64) (OffsetInfo, error) {
	zone, err := Load(name)
	if err != nil {
		return OffsetInfo{}, err
	}
	moment := time.Unix(timestamp, 0).In(zone)
	abbreviation, offset := moment.Zone()
	return OffsetInfo{Offset: offset, Abbreviation: abbreviation, IsDST: moment.IsDST()}, nil
}

// ClassifyLocal 返回墙钟时刻在该时区的类型。
//
// civil 只取年月日时分秒, 时区信息忽略; 缺口与折叠的判定与 Python / Rust 一致。
func ClassifyLocal(name string, civil time.Time) (LocalKind, error) {
	zone, err := Load(name)
	if err != nil {
		return "", err
	}
	return classify(zone, civil), nil
}

// ToTimestamp 把墙钟时刻换算成 Unix 时间戳, 单位秒。
//
// 歧义按跳前偏移解释: 缺口取跳前偏移, 折叠取较早的那一次 —— 与 Python 的 fold=0 一致。
func ToTimestamp(name string, civil time.Time) (int64, error) {
	zone, err := Load(name)
	if err != nil {
		return 0, err
	}
	return resolve(zone, civil), nil
}

// IanaVersion 返回当前版本的 IANA 版本号(如 2026f); 未就绪或未记录时第二返回值为 false。
func IanaVersion() (string, bool) {
	return ianaVersion()
}

// classify 数一数同一个墙钟对应几个真实时刻: 0 是缺口, 1 是正常, 2 是折叠。
func classify(zone *time.Location, civil time.Time) LocalKind {
	switch len(candidates(zone, civil)) {
	case 0:
		return LocalGap
	case 1:
		return LocalOK
	default:
		return LocalFold
	}
}

// resolve 按 fold=0 取值: 折叠取较早一次; 缺口用跳前偏移推出一个"名义时刻"。
func resolve(zone *time.Location, civil time.Time) int64 {
	instants := candidates(zone, civil)
	if len(instants) > 0 {
		return instants[0]
	}
	wall := asWall(civil)
	_, before := wall.Add(-24 * time.Hour).In(zone).Zone()
	return wall.Add(-time.Duration(before) * time.Second).Unix()
}

// candidates 列出所有映射回同一墙钟的时刻(升序)。
//
// 采样 ±24 小时内的两个偏移即可覆盖转换点两侧; 常识上不会有两次转换间隔不足一天。
func candidates(zone *time.Location, civil time.Time) []int64 {
	wall := asWall(civil)
	offsets := make(map[int]struct{}, 3)
	for _, probe := range []time.Time{wall.Add(-24 * time.Hour), wall, wall.Add(24 * time.Hour)} {
		_, offset := probe.In(zone).Zone()
		offsets[offset] = struct{}{}
	}
	instants := make([]int64, 0, 2)
	for offset := range offsets {
		instant := wall.Add(-time.Duration(offset) * time.Second).Unix()
		if asWall(time.Unix(instant, 0).In(zone)) == wall {
			instants = append(instants, instant)
		}
	}
	sort.Slice(instants, func(i, j int) bool { return instants[i] < instants[j] })
	return instants
}

// asWall 把时刻的日历字段按 UTC 重新组装, 便于与墙钟逐字段比较。
func asWall(moment time.Time) time.Time {
	return time.Date(moment.Year(), moment.Month(), moment.Day(),
		moment.Hour(), moment.Minute(), moment.Second(), 0, time.UTC)
}

func fixedOffset(name string) (*time.Location, bool) {
	if name == "UTC" || name == "Etc/UTC" {
		return time.UTC, true
	}
	rest, ok := strings.CutPrefix(name, "Etc/GMT")
	if !ok {
		return nil, false
	}
	sign := byte('+')
	if strings.HasPrefix(rest, "-") {
		sign = '-'
		rest = rest[1:]
	} else if strings.HasPrefix(rest, "+") {
		rest = rest[1:]
	} else {
		return nil, false
	}
	if len(rest) == 0 || len(rest) > 2 {
		return nil, false
	}
	hours, err := strconv.Atoi(rest)
	if err != nil || hours > 14 {
		return nil, false
	}
	// POSIX 写法与直觉相反: Etc/GMT+8 是 UTC-8
	if sign == '+' {
		hours = -hours
	}
	mark := "+"
	if sign == '+' {
		mark = "-"
	}
	value := hours
	if value < 0 {
		value = -value
	}
	return time.FixedZone(fmt.Sprintf("%s%02d", mark, value), hours*3600), true
}

func canonical(name string) (string, error) {
	text := strings.TrimSpace(name)
	if text == "" || strings.HasPrefix(text, "/") || strings.ContainsAny(text, `\:`) {
		return "", fmt.Errorf("%w: %q", ErrInvalidName, name)
	}
	segments := make([]string, 0, 2)
	for _, segment := range strings.Split(text, "/") {
		switch segment {
		case "", ".":
			continue
		case "..":
			return "", fmt.Errorf("%w: %q", ErrInvalidName, name)
		default:
			segments = append(segments, segment)
		}
	}
	if len(segments) == 0 {
		return "", fmt.Errorf("%w: %q", ErrInvalidName, name)
	}
	return strings.Join(segments, "/"), nil
}
