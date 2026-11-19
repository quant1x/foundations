// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

package data

// tzdb 引导: 缓存目录、每日探测、下载、校验与原子替换。
//
// 与 Python `panshi/data/tzdb.py`、Rust `panshi/data/tzdb.rs` 同一份契约:
//
//  1. 定位: PANSHI_TZDB_DIR, 未设则 <home>/.quant1x/meta/tzdb;
//  2. 探测: 每天最多一次, 读 PyPI 索引取最新版本, 与 current 比对;
//  3. 下载: 只取 none-any 的 wheel, 按同一次响应给出的 sha256 校验;
//  4. 落盘: 解到 <版本>.part, 写完 version 哨兵后整体改名, 再切换 current;
//  5. 失败: 已有版本时沿用旧数据; 冷启动失败返回错误, 不退回系统 tzdb。
//
// 显式设置了 PANSHI_TZDB_DIR 即托管模式: 只读, 不探测、不下载、不建目录。
// 与 Rust 一致, 只读进程环境变量, 不解析 .env。

import (
	"archive/zip"
	"bytes"
	"crypto/sha256"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"time"
)

const (
	indexURL       = "https://pypi.org/pypi/tzdata/json"
	requestTimeout = 20 * time.Second
	lockTimeout    = 30 * time.Second
	lockStale      = 10 * time.Minute
	zoneinfoPrefix = "tzdata/zoneinfo/"
	zonesFile      = "tzdata/zones"
	zonesList      = "zones"
	currentFile    = "current"
	versionFile    = "version"
	checkedFile    = "checked"
	ianaFile       = "iana"
	userAgent      = "panshi (+https://codeberg.org/quant1x/foundations)"
)

// ErrTzdb 是 tzdb 无法就绪的哨兵错误: 冷启动下载失败、摘要不符、wheel 结构异常或等锁超时。
var ErrTzdb = errors.New("tzdb")

// pypiIndex 只取判断更新需要的字段。
type pypiIndex struct {
	Info struct {
		Version string `json:"version"`
	} `json:"info"`
	URLs []struct {
		Filename string `json:"filename"`
		URL      string `json:"url"`
		Yanked   bool   `json:"yanked"`
		Digests  struct {
			SHA256 string `json:"sha256"`
		} `json:"digests"`
	} `json:"urls"`
}

// tzdbRoot 取缓存根: PANSHI_TZDB_DIR 优先, 否则 <home>/.quant1x/meta/tzdb。
func tzdbRoot() string {
	if dir := envValue("PANSHI_TZDB_DIR"); dir != "" {
		return dir
	}
	return filepath.Join(homeDir(), ".quant1x", "meta", "tzdb")
}

// tzdbManaged 报告是否运维托管: 显式设置了 PANSHI_TZDB_DIR 即为是。
func tzdbManaged() bool {
	return envValue("PANSHI_TZDB_DIR") != ""
}

func envValue(key string) string {
	return strings.TrimSpace(os.Getenv(key))
}

func homeDir() string {
	for _, key := range []string{"PANSHI_HOME", "HOME", "USERPROFILE"} {
		if value := envValue(key); value != "" {
			return value
		}
	}
	return os.TempDir()
}

// ensureTZDB 保证有一份可用数据, 返回版本目录。
func ensureTZDB() (string, error) {
	base := tzdbRoot()
	if tzdbManaged() {
		version, ok := currentVersion(base)
		if !ok {
			return "", fmt.Errorf("%w: %s 是运维托管的目录, 但没有可用版本", ErrTzdb, base)
		}
		return filepath.Join(base, version), nil
	}

	if err := os.MkdirAll(base, 0o755); err != nil {
		return "", fmt.Errorf("%w: 创建缓存目录 %s 失败: %v", ErrTzdb, base, err)
	}

	// 冷启动不看 checked: 本机没有数据时每次调用都尝试下载
	if _, ok := currentVersion(base); !ok {
		if err := refresh(base); err != nil {
			if version, ready := currentVersion(base); ready {
				return filepath.Join(base, version), nil
			}
			return "", fmt.Errorf("%w: tzdb 尚未初始化, 且下载失败: %v", ErrTzdb, err)
		}
		return versionDir(base)
	}

	if !checkedToday(base) {
		// 已有数据: 刷新失败只沿用旧数据
		_ = refresh(base)
	}
	return versionDir(base)
}

// zoneinfoDir 取 TZif 目录: <根>/<版本>/tzdata/zoneinfo。
func zoneinfoDir() (string, error) {
	dir, err := ensureTZDB()
	if err != nil {
		return "", err
	}
	return filepath.Join(dir, "tzdata", "zoneinfo"), nil
}

// ianaVersion 取当前版本的 IANA 版本号(如 2026f); 未就绪或未记录时返回空串。
func ianaVersion() (string, bool) {
	base := tzdbRoot()
	version, ok := currentVersion(base)
	if !ok {
		return "", false
	}
	raw, err := os.ReadFile(filepath.Join(base, version, ianaFile))
	if err != nil {
		return "", false
	}
	text := strings.TrimSpace(string(raw))
	return text, text != ""
}

func versionDir(base string) (string, error) {
	version, ok := currentVersion(base)
	if !ok {
		return "", fmt.Errorf("%w: tzdb 尚未就绪: %s", ErrTzdb, base)
	}
	return filepath.Join(base, version), nil
}

// currentVersion 读 current 指向的版本; 目录不完整(缺 version 哨兵)时视为没有。
//
// 切换 current 不是原子的, 读不到时重试几次, 避免把"正在切换"误判成"没有数据"。
func currentVersion(base string) (string, bool) {
	for attempt := 0; attempt < 3; attempt++ {
		raw, err := os.ReadFile(filepath.Join(base, currentFile))
		if err != nil {
			if attempt < 2 {
				time.Sleep(20 * time.Millisecond)
				continue
			}
			return "", false
		}
		version := strings.TrimSpace(strings.SplitN(string(raw), "\n", 2)[0])
		if version == "" || strings.ContainsAny(version, `/\`) || version == "." || version == ".." {
			return "", false
		}
		sentinel, err := os.ReadFile(filepath.Join(base, version, versionFile))
		if err != nil || strings.TrimSpace(string(sentinel)) != version {
			return "", false
		}
		return version, true
	}
	return "", false
}

func today() string {
	return time.Now().UTC().Format("2006-01-02")
}

func checkedToday(base string) bool {
	raw, err := os.ReadFile(filepath.Join(base, checkedFile))
	return err == nil && strings.TrimSpace(string(raw)) == today()
}

func markChecked(base string) {
	_ = writeAtomic(filepath.Join(base, checkedFile), today()+"\n")
}

func refresh(base string) error {
	lock, err := acquireLock(base)
	if err != nil {
		return err
	}
	defer lock.release()

	current, hasCurrent := currentVersion(base)
	if hasCurrent && checkedToday(base) {
		return nil
	}
	index, err := fetchIndex()
	if err != nil {
		return err
	}
	version := strings.TrimSpace(index.Info.Version)
	if version == "" {
		return fmt.Errorf("%w: 索引里没有版本号", ErrTzdb)
	}
	if hasCurrent && current == version {
		markChecked(base)
		return nil
	}
	url, expected, err := pickWheel(index)
	if err != nil {
		return err
	}
	blob, err := download(url)
	if err != nil {
		return err
	}
	actual := fmt.Sprintf("%x", sha256.Sum256(blob))
	if actual != expected {
		return fmt.Errorf("%w: wheel 摘要不符: 期望 %s, 实际 %s", ErrTzdb, expected, actual)
	}
	if err := install(base, version, blob); err != nil {
		return err
	}
	markChecked(base)
	return nil
}

type fileLock struct {
	path string
}

func acquireLock(base string) (*fileLock, error) {
	path := filepath.Join(base, ".lock")
	deadline := time.Now().Add(lockTimeout)
	for {
		file, err := os.OpenFile(path, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0o644)
		if err == nil {
			_ = file.Close()
			return &fileLock{path: path}, nil
		}
		if !os.IsExist(err) {
			return nil, fmt.Errorf("%w: 创建锁 %s 失败: %v", ErrTzdb, path, err)
		}
		if lockIsStale(path) {
			_ = os.Remove(path)
			continue
		}
		if time.Now().After(deadline) {
			return nil, fmt.Errorf("%w: 等待 tzdb 锁超时: %s", ErrTzdb, path)
		}
		time.Sleep(100 * time.Millisecond)
	}
}

func (l *fileLock) release() {
	_ = os.Remove(l.path)
}

func lockIsStale(path string) bool {
	info, err := os.Stat(path)
	return err == nil && time.Since(info.ModTime()) > lockStale
}

func fetchIndex() (*pypiIndex, error) {
	raw, err := download(indexURL)
	if err != nil {
		return nil, err
	}
	var index pypiIndex
	if err := json.Unmarshal(raw, &index); err != nil {
		return nil, fmt.Errorf("%w: 索引不是合法 JSON: %v", ErrTzdb, err)
	}
	if index.Info.Version == "" || index.URLs == nil {
		return nil, fmt.Errorf("%w: 索引缺少 info / urls", ErrTzdb)
	}
	return &index, nil
}

func pickWheel(index *pypiIndex) (string, string, error) {
	for _, item := range index.URLs {
		if !strings.HasSuffix(item.Filename, "-none-any.whl") || item.Yanked {
			continue
		}
		digest := strings.ToLower(strings.TrimSpace(item.Digests.SHA256))
		if item.URL != "" && digest != "" {
			return item.URL, digest, nil
		}
	}
	return "", "", fmt.Errorf("%w: 索引里没有可用的 tzdata wheel", ErrTzdb)
}

func download(url string) ([]byte, error) {
	request, err := http.NewRequest(http.MethodGet, url, nil)
	if err != nil {
		return nil, fmt.Errorf("%w: 构造请求失败 %s: %v", ErrTzdb, url, err)
	}
	request.Header.Set("User-Agent", userAgent)
	client := &http.Client{Timeout: requestTimeout}
	response, err := client.Do(request)
	if err != nil {
		return nil, fmt.Errorf("%w: 下载失败 %s: %v", ErrTzdb, url, err)
	}
	defer func() { _ = response.Body.Close() }()
	if response.StatusCode != http.StatusOK {
		return nil, fmt.Errorf("%w: 下载失败 %s: HTTP %d", ErrTzdb, url, response.StatusCode)
	}
	raw, err := io.ReadAll(io.LimitReader(response.Body, 8<<20))
	if err != nil {
		return nil, fmt.Errorf("%w: 读取响应失败 %s: %v", ErrTzdb, url, err)
	}
	return raw, nil
}

func install(base, version string, blob []byte) error {
	finalDir := filepath.Join(base, version)
	if _, err := os.Stat(filepath.Join(finalDir, versionFile)); err == nil {
		return writeAtomic(filepath.Join(base, currentFile), version+"\n")
	}

	part := filepath.Join(base, version+".part")
	_ = os.RemoveAll(part)
	if err := unpack(part, version, blob); err != nil {
		_ = os.RemoveAll(part)
		return err
	}
	if err := os.Rename(part, finalDir); err != nil {
		_ = os.RemoveAll(part)
		return fmt.Errorf("%w: 改名 %s 失败: %v", ErrTzdb, finalDir, err)
	}
	return writeAtomic(filepath.Join(base, currentFile), version+"\n")
}

func unpack(part, version string, blob []byte) error {
	zoneinfo := filepath.Join(part, "tzdata", "zoneinfo")
	if err := os.MkdirAll(zoneinfo, 0o755); err != nil {
		return fmt.Errorf("%w: 创建 %s 失败: %v", ErrTzdb, zoneinfo, err)
	}

	archive, err := zip.NewReader(bytes.NewReader(blob), int64(len(blob)))
	if err != nil {
		return fmt.Errorf("%w: wheel 不是合法 zip: %v", ErrTzdb, err)
	}
	iana := ""
	listed := []string{}
	for _, entry := range archive.File {
		if entry.FileInfo().IsDir() {
			continue
		}
		if entry.Name == zonesFile {
			reader, err := entry.Open()
			if err != nil {
				return fmt.Errorf("%w: 解压 %s 失败: %v", ErrTzdb, zonesFile, err)
			}
			payload, err := io.ReadAll(reader)
			_ = reader.Close()
			if err != nil {
				return fmt.Errorf("%w: 解压 %s 失败: %v", ErrTzdb, zonesFile, err)
			}
			listed = zonesOf(payload)
			continue
		}
		relative, ok := strings.CutPrefix(entry.Name, zoneinfoPrefix)
		if !ok {
			continue
		}
		if err := guard(relative); err != nil {
			return err
		}
		reader, err := entry.Open()
		if err != nil {
			return fmt.Errorf("%w: 解压 %s 失败: %v", ErrTzdb, relative, err)
		}
		payload, err := io.ReadAll(reader)
		_ = reader.Close()
		if err != nil {
			return fmt.Errorf("%w: 解压 %s 失败: %v", ErrTzdb, relative, err)
		}
		if relative == "tzdata.zi" {
			iana = ianaOf(payload)
			continue
		}
		// 只落 TZif: 树里还混着 __init__.py、*.tab 与 leapseconds 等辅助文件
		if !bytes.HasPrefix(payload, []byte("TZif")) {
			continue
		}
		target := filepath.Join(zoneinfo, filepath.FromSlash(relative))
		if err := os.MkdirAll(filepath.Dir(target), 0o755); err != nil {
			return fmt.Errorf("%w: 创建 %s 失败: %v", ErrTzdb, filepath.Dir(target), err)
		}
		if err := os.WriteFile(target, payload, 0o644); err != nil {
			return fmt.Errorf("%w: 写入 %s 失败: %v", ErrTzdb, target, err)
		}
	}
	if iana != "" {
		if err := writeAtomic(filepath.Join(part, ianaFile), iana+"\n"); err != nil {
			return err
		}
	}
	if len(listed) > 0 {
		if err := writeAtomic(filepath.Join(part, zonesList), strings.Join(listed, "\n")+"\n"); err != nil {
			return err
		}
	}
	return writeAtomic(filepath.Join(part, versionFile), version+"\n")
}

func ianaOf(source []byte) string {
	for _, line := range strings.Split(string(source), "\n") {
		if version, ok := strings.CutPrefix(line, "# version "); ok {
			return strings.TrimSpace(version)
		}
	}
	return ""
}

// zonesOf 从 wheel 的 tzdata/zones 清单取时区名: 去空行与注释, 去重后排序。
func zonesOf(source []byte) []string {
	seen := make(map[string]struct{})
	for _, line := range strings.Split(string(source), "\n") {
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

func guard(relative string) error {
	if relative == "" || strings.HasPrefix(relative, "/") || strings.ContainsAny(relative, `\:`) {
		return fmt.Errorf("%w: wheel 条目越界: %q", ErrTzdb, relative)
	}
	for _, segment := range strings.Split(relative, "/") {
		if segment == "" || segment == "." || segment == ".." {
			return fmt.Errorf("%w: wheel 条目越界: %q", ErrTzdb, relative)
		}
	}
	return nil
}

func writeAtomic(path, text string) error {
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		return fmt.Errorf("%w: 创建 %s 失败: %v", ErrTzdb, filepath.Dir(path), err)
	}
	temporary := path + ".tmp"
	if err := os.WriteFile(temporary, []byte(text), 0o644); err != nil {
		return fmt.Errorf("%w: 写入 %s 失败: %v", ErrTzdb, temporary, err)
	}
	if err := os.Rename(temporary, path); err != nil {
		return fmt.Errorf("%w: 改名 %s 失败: %v", ErrTzdb, path, err)
	}
	return nil
}
