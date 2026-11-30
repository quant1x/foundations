// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

// Package data 数据域: 与业务无关的数据口径。
//
// 语义以 Python spec(`panshi/data/`)为准。当前落地时区契约 [Zones] / [Contains] / [Load]
// 与数据引导 `tzdb.go`; 地区码映射是业务口径, 在 `region.go`。工作日与交易日历尚未迁入。
package data

import (
	"bytes"
	"encoding/binary"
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
	// ErrInvalidPosix POSIX TZ 字符串不完整或带多余内容。
	ErrInvalidPosix = errors.New("invalid POSIX TZ")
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

// LoadPosix 把 POSIX TZ 字符串解析成 *time.Location, 不读盘、不碰 tzdb。
//
// 结果没有转移表, 全部时刻按规则推算; 只有标准时间时不带夏令时。
func LoadPosix(spec string) (*time.Location, error) {
	if err := checkPosix(spec); err != nil {
		return nil, err
	}
	zone, err := time.LoadLocationFromTZData(spec, posixTZIF(spec))
	if err != nil {
		return nil, fmt.Errorf("%w: %q", ErrInvalidPosix, spec)
	}
	return zone, nil
}

// posixTZIF 拼一个没有转移表、只有 POSIX 尾部的 TZif v2, 交给标准库解释规则。
func posixTZIF(spec string) []byte {
	var designations bytes.Buffer
	designations.WriteString("UTC\x00")
	var out bytes.Buffer
	counts := []uint32{0, 0, 0, 0, 1, uint32(designations.Len())}
	for range 2 {
		out.WriteString("TZif2")
		out.Write(make([]byte, 15))
		for _, count := range counts {
			_ = binary.Write(&out, binary.BigEndian, count)
		}
		_ = binary.Write(&out, binary.BigEndian, int32(0))
		out.WriteByte(0)
		out.WriteByte(0)
		out.Write(designations.Bytes())
	}
	out.WriteByte('\n')
	out.WriteString(spec)
	out.WriteByte('\n')
	return out.Bytes()
}

// Transitions 返回区间 [start, end) 内规则发生变化的时刻, 升序。
//
// 规则变化指偏移或缩写不同。转移表覆盖不到的时刻由 TZif 尾部的 POSIX 规则推算;
// 固定偏移与没有转移的时区返回空切片。
func Transitions(name string, start, end int64) ([]int64, error) {
	if end <= start {
		return nil, nil
	}
	zone, err := Load(name)
	if err != nil {
		return nil, err
	}
	times := make([]int64, 0, 2)
	moment := time.Unix(start-1, 0).In(zone)
	for {
		_, boundary := moment.ZoneBounds()
		if boundary.IsZero() {
			break
		}
		at := boundary.Unix()
		if at >= end || at <= moment.Unix() {
			break
		}
		if at >= start && changedAt(zone, at) {
			times = append(times, at)
		}
		moment = boundary.In(zone)
	}
	return times, nil
}

// changedAt 判断某一秒的两侧偏移或缩写是否不同。
func changedAt(zone *time.Location, at int64) bool {
	beforeName, beforeOffset := time.Unix(at-1, 0).In(zone).Zone()
	afterName, afterOffset := time.Unix(at, 0).In(zone).Zone()
	return beforeName != afterName || beforeOffset != afterOffset
}

// checkPosix 严格校验 POSIX TZ 字符串; 标准库对残缺尾部会静默退化, 这里先挡住。
func checkPosix(spec string) error {
	text := strings.TrimSpace(spec)
	if text == "" {
		return fmt.Errorf("%w: 空串", ErrInvalidPosix)
	}
	position := 0
	if name, next := readPosixName(text, position); name != "" {
		position = next
	} else {
		return fmt.Errorf("%w: 缺少标准时区名", ErrInvalidPosix)
	}
	next, ok := readPosixOffset(text, position)
	if !ok {
		return fmt.Errorf("%w: 缺少标准偏移", ErrInvalidPosix)
	}
	position = next
	if position == len(text) {
		return nil
	}
	if name, next := readPosixName(text, position); name != "" {
		position = next
	} else {
		return fmt.Errorf("%w: 缺少夏令时名", ErrInvalidPosix)
	}
	if position < len(text) && text[position] != ',' {
		if next, ok = readPosixOffset(text, position); !ok {
			return fmt.Errorf("%w: 夏令时偏移非法", ErrInvalidPosix)
		}
		position = next
	}
	if position >= len(text) || text[position] != ',' {
		return fmt.Errorf("%w: 有夏令时名但没有换季规则", ErrInvalidPosix)
	}
	position++
	if position, ok = readPosixRule(text, position+0); !ok {
		return fmt.Errorf("%w: 起始规则非法", ErrInvalidPosix)
	}
	position = skipPosixTime(text, position)
	if position >= len(text) || text[position] != ',' {
		return fmt.Errorf("%w: 缺少结束规则", ErrInvalidPosix)
	}
	position++
	if position, ok = readPosixRule(text, position); !ok {
		return fmt.Errorf("%w: 结束规则非法", ErrInvalidPosix)
	}
	position = skipPosixTime(text, position)
	if position != len(text) {
		return fmt.Errorf("%w: 尾部有多余内容 %q", ErrInvalidPosix, text[position:])
	}
	return nil
}

// readPosixName 读 `<...>` 或连续字母。
func readPosixName(text string, position int) (string, int) {
	if position < len(text) && text[position] == '<' {
		if end := strings.IndexByte(text[position:], '>'); end >= 0 {
			return text[position+1 : position+end], position + end + 1
		}
		return "", len(text)
	}
	start := position
	for position < len(text) && ((text[position] >= 'a' && text[position] <= 'z') || (text[position] >= 'A' && text[position] <= 'Z')) {
		position++
	}
	return text[start:position], position
}

// readPosixOffset 读 `[+-]hh[:mm[:ss]]`, 返回新的位置。
func readPosixOffset(text string, position int) (int, bool) {
	if position < len(text) && (text[position] == '+' || text[position] == '-') {
		position++
	}
	next, ok := readPosixNumber(text, position)
	if !ok {
		return position, false
	}
	position = next
	if position < len(text) && text[position] == ':' {
		if position, ok = readPosixNumber(text, position+1); !ok {
			return position, false
		}
		if position < len(text) && text[position] == ':' {
			if position, ok = readPosixNumber(text, position+1); !ok {
				return position, false
			}
		}
	}
	return position, true
}

// readPosixRule 读 `Jn` / `n` / `Mm.w.d`。
func readPosixRule(text string, position int) (int, bool) {
	if position >= len(text) {
		return position, false
	}
	switch text[position] {
	case 'J':
		return readPosixNumber(text, position+1)
	case 'M':
		next, ok := readPosixNumber(text, position+1)
		if !ok {
			return position, false
		}
		if next, ok = readPosixNumber(text, next+1); !ok {
			return position, false
		}
		return readPosixNumber(text, next+1)
	default:
		return readPosixNumber(text, position)
	}
}

// skipPosixTime 跳过可选的 `/<时间>` 段。
func skipPosixTime(text string, position int) int {
	if position < len(text) && text[position] == '/' {
		if next, ok := readPosixOffset(text, position+1); ok {
			return next
		}
	}
	return position
}

// readPosixNumber 读一段十进制数字。
func readPosixNumber(text string, position int) (int, bool) {
	start := position
	for position < len(text) && text[position] >= '0' && text[position] <= '9' {
		position++
	}
	return position, position > start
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
