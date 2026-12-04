# #122 特性[mpr]:新增版本号比较模块 vercmp

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-24T11:50:42+01:00 |
| 关闭 | 2026-11-25T00:35:53+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/122 |

## 正文

## 背景

仓库内没有可复用的版本比较能力：`mpr/base/version.py` 只从 git tag 取版本，遇预发布后缀直接抛 `ValueError`；`panshi/tool/license/audit/report.py` 的 `version_key()` 只覆盖简单数字段与后缀，无法处理 SemVer 预发布优先级、PEP 440 的 epoch/post/dev/local、Go 工具链、Debian `~`、RPM release 与 Maven 限定符。

## 需求

在 `mpr/base` 新增纯标准库模块 `vercmp`，提供统一的解析、规范化、比较与排序入口：

- 体系：`semver`、`pep440`、`go`（工具链）、`debian`、`rpm`、`maven`、`numeric`（多段数字）。
- API：`Version.parse(text, scheme)`、`parse_version`、`compare_versions`、`sort_versions`；`Version` 支持 `==` / `<` / `hash` / `str`。
- 跨体系比较按约定拒绝；非法输入抛 `VersionError`（`ValueError` 子类）。
- 同批交付 `vercmp_test.py`、`vercmp.md`、`mpr/base/README.md` 与 `_api.py` 登记。

## 不在本次范围

- Rust / C++ / Go / Zig 对等实现，仅在 `vercmp.md` 登记 TODO。
- 不改动 `panshi/tool/license/audit/report.py` 的既有比较器。
- 不做版本自动识别（`1.2.3` 同时属于多个体系，必须显式传 scheme）。

## 验收

- 七个体系的排序阶梯全部有序；等价对（如 `1.0` 与 `1.0.0`）哈希一致。
- 非法样本全部抛 `VersionError`；跨体系 `<` 抛 `TypeError`、`==` 为假。
- `python -m mpr.base.vercmp_test` 通过；ruff 与 pyright 对新增文件零报错。
- `vercmp.md` 五节齐全，五语言列与行不缺失；Rust 侧标「未落地」并在 TODO 有对应项。

## 评论（0）
