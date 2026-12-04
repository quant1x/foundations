# #106 特性[data.zone]:tzdb 的 Go 对等实现

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-19T08:57:12+01:00 |
| 关闭 | 2026-11-19T09:21:02+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/106 |

## 正文

## 背景

tzdb 的 Python spec 与 Rust 生产实现已落地（#105）：同一份缓存契约、同一套语义，两侧共用
`PANSHI_TZDB_DIR` / `~/.quant1x/meta/tzdb`。Go 侧目前只有 `mpr` 的基础模块，`panshi/data`
还没有对等实现。

Go 标准库自带 `net/http`、`encoding/json`、`archive/zip` 与 `time.LoadLocationFromTZData`，
这条路径不需要任何第三方依赖。

## 需求

- 新增 `panshi/data/tzdb.go` 与 `panshi/data/zone.go`，包名 `data`，导入路径
  `codeberg.org/quant1x/foundations/panshi/data`；文件名与 Python / Rust 同词干。
- 缓存契约照抄 `zone.md` §2.2：托管模式、每日探测、sha256、只落 TZif、记录 IANA 版本、
  原子换目录、失败语义、文件锁；`current` / `version` / `checked` / `iana` 同名同义。
- 公开 API 与两侧对应：`TimezoneOf`、`Load`、`OffsetAt`、`ClassifyLocal`、`ToTimestamp`、
  `IanaVersion`；`UTC` 与 `Etc/GMT±n` 直接构造，不触发下载。
- 语义：缺口取跳前偏移（Python 的 `fold=0`）、折叠取较早一次；名字规范化与两侧一致
  （折叠空段与 `.`，拒绝 `..`、绝对路径、反斜杠、冒号）。
- 与 Rust 一致：只读进程环境变量，不解析 `.env`。

## 不在本次范围

- Zig / C++ 实现。
- CI 中的真实联网用例（离线用例覆盖分类与换算；下载路径靠托管目录用例与人工验证）。
- `next_transition` 与 wheel 版本 → IANA 版本的推断。

## 验收

1. `go test ./panshi/data/` 全绿：码表、固定偏移、非法名、缺口/折叠分类、缺口取跳前偏移、
   托管目录读取（`t.Setenv` 指向临时目录，仓库不存 TZif 字节）。
2. `gofmt -l panshi/data` 无输出；`go vet ./panshi/data/` 通过。
3. 边界样本与 `zone_test.py` / `zone.rs` 同值：缺口与折叠的分类、时间戳逐秒一致。
4. `zone.md` 的路线图、功能表、测试表补 Go 列/行，未落地的 Zig/C++ 保持「未落地」。

## 评论（0）
