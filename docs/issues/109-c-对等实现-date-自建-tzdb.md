# #109 特性[data.zone]:C++ 对等实现（date + 自建 tzdb）

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-19T09:24:34+01:00 |
| 关闭 | 2026-11-19T09:38:12+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/109 |

## 正文

## 背景

Python / Rust / Go 三侧已完成 `zone` 的全量访问与业务映射拆分（#106–#108）。C++ 侧还没有
`panshi/data` 的任何实现，且标准库的 `std::chrono::tzdb` 无法指向自建目录（MSVC 走注册表、
libstdc++ 认 `TZDIR`），满足不了"三侧读同一份 tzdb"。

`date` 库的 manual 模式读的是 IANA **源码**（要 NEWS + africa/asia/…），不读 zic 产物，
接不上我们的 TZif 缓存；标准库的 `std::chrono::tzdb` 也没有"从指定目录加载"的接口。
因此 TZif 解析在本仓实现（`tzif.cpp`），tzdb 引导复用 libcurl / openssl / rapidjson / minizip。

## 需求

- `conanfile.py` 增加 `libcurl`、`openssl`、`rapidjson`、`minizip`（不引 `date`）。
- 新增 `panshi/data/tzdb.{hpp,cpp}`：与三侧同一份缓存契约（托管模式、每日探测、sha256、
  只落 TZif、IANA 版本、`zones` 清单、原子换目录、文件锁）。
- 新增 `panshi/data/tzif.{hpp,cpp}`：TZif v1/v2/v3 解析（转移表 + POSIX footer）。
- 新增 `panshi/data/zone.{hpp,cpp}`：`zones` / `contains` / `load` / `offset_at` /
  `classify_local` / `to_timestamp`；固定偏移不触盘。
- 新增 `panshi/data/region.{hpp,cpp}`：业务默认映射（表外返回 `UTC`）。
- `CMakeLists.txt` 注册 `panshi_data` 静态库与 `panshi_data_zone_test`；tests 用合成 TZif，
  仓库不存 TZif 字节，常规用例不出网。
- 文档：`zone.md` 填 C++ 列与测试行，`data/README.md` 更新；依赖理由写进 `zone.md`。

## 不在本次范围

- Zig 实现。
- C++ 的真实联网用例（下载路径靠托管目录与合成 wheel 校验？本轮只做离线用例）。
- 多时区国家的映射口径（仍由 `region` 的业务表决定）。

## 验收

1. `cmake --build --preset release-dynamic` 通过；`ctest --test-dir build/release-dynamic -C Release -R panshi_data` 通过。
2. 用例覆盖：固定偏移、非法名、缺口 / 折叠分类、缺口取跳前偏移、`zones` 有序、`contains`、
   托管目录读取。
3. `clang-format --dry-run -Werror` 针对本模块文件通过（若本机无 clang-format，改用仓库既有口径并说明）。
4. `zone.md` / `data/README.md` 与代码一致；`THIRD-PARTY-NOTICES` 经 `labs-license-audit cpp` 刷新。

## 评论（0）
