# #164 特性[zig]:flag 补齐自定义 Value 与 visit/visitAll

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-03T02:21:56+01:00 |
| 关闭 | 2026-12-04T13:22:38+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/164 |

## 正文

## 背景

`mpr/flag` 的 Zig 实现在 `flag.md` 里标为「部分落地（缺自定义 Value 与遍历）」：调用方无法注册自定义取值，也无法按名字遍历已注册 / 已设置的 flag。

## 需求

- Zig 侧新增 `CustomValue`（set / string / type_name / is_bool / zero_string 的 vtable）与 `varFlag` 注册入口。
- 新增 `visit` / `visitAll`，按名字升序回调；`visit` 只遍历已设置的 flag。
- 保持现有 `funcFlag` 与内建类型行为不变。

## 不在本次范围

- `duration` / `uint` / `uint64`：契约未定，各语言都不提供。
- 其它语言的实现。

## 验收

1. `zig test mpr/flag/flag_test.zig` 全通过，新增自定义取值与遍历用例。
2. `zig build test` 通过；`zig fmt --check` 通过。
3. `mpr/flag/flag.md` 的路线图、功能表与 TODO 与实际一致。

## 评论（0）
