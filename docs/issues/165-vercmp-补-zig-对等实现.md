# #165 特性[zig]:vercmp 补 Zig 对等实现

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-03T03:25:25+01:00 |
| 关闭 | 2026-12-04T13:22:48+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/165 |

## 正文

## 背景

`mpr/base/vercmp` 只有 Python spec；`vercmp.md` 的路线图把 Zig 标为「未落地」，§5 也把 Zig 列在待办里。七种体系的排序阶梯已由 Python 用例锁定。

## 需求

- 新增 `mpr/base/vercmp.zig`：`Version.parse` / `compare`、`compareVersions`、`sortVersions`，覆盖 SemVer / PEP 440 / Go / Debian / RPM / Maven / numeric。
- 新增 `vercmp_test.zig`，使用与 Python 用例同一批排序阶梯、等价样本、非法输入与规范形式。
- 在 `build.zig` 登记 `mpr_vercmp` 模块与离线用例；更新 `vercmp.md` 与 `base/README.md`。

## 不在本次范围

- Rust / C++ / Go 实现。
- Python 全量 55 个用例的逐条移植；Zig 先覆盖各体系的阶梯、等价、非法与排序。

## 验收

1. `zig test mpr/base/vercmp_test.zig` 全通过；`zig build test` 含 `mpr_vercmp`。
2. `zig fmt --check mpr/base/vercmp.zig mpr/base/vercmp_test.zig` 通过。
3. `vercmp.md` 路线图、功能表、测试表与 TODO 与实际一致。

## 评论（0）
