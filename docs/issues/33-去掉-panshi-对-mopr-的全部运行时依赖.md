# #33 去掉 panshi 对 mopr 的全部运行时依赖

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/数据 / kind/任务 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-01T01:06:15+01:00 |
| 关闭 | 2026-11-01T01:06:25+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/33 |

## 正文

`panshi` 里最后一处 mopr 依赖在 `holiday/_api.py`: `mopr.io` 发请求、`Region` 当键、
`Timestamp` 取当年。mopr 是 AGPL, 被 foundations 运行时依赖会传染许可证, 下游项目没法用。

- HTTP: `mopr.io.http_get` -> 标准库 `urllib.request`(带 `User-Agent` 与 30s 超时),
  `HTTPError` 转 `RuntimeError`, 口径与原来"非 200 即抛"一致
- 键: `Region` -> ISO 3166-1 alpha-2; `EU` / `UEMOA` 无国别码但上游认这两个区域码, 照原样登记
- 当年: `Timestamp.now().yyyymmdd(tz)` -> `datetime.now(ZoneInfo(timezone_of(iso)))`
- `pyproject.toml`: 删 `mopr>=0.0.99`, 依赖清单与 I001 注释同步
- `holiday/README.md` §八: 去掉 "Region 不收录就没有时区" 的说法 —— 现在 `MO` / `TW`
  也能拿到完整的 `TradingCalendar`

验证: 导入 `panshi.data` 全部模块后 `sys.modules` 里没有 mopr; 未登记地区取数返回空;
DJ 2025 ~ 2027、UEMOA 24 格、2026 名字覆盖、`workday` 探针全部通过;
`ruff`(panshi) 与 `text_check` 通过。

`labs/sta/fx.py` 仍用 mopr 取汇率, 但 `packages.find` 排除 `labs`, 不随包分发。

## 评论（0）
