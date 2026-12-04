# #162 缺陷[panshi/data]:C++ 选 wheel 的后缀比较恒不成立

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | kind/缺陷 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-02T22:35:52+01:00 |
| 关闭 | 2026-12-04T13:22:55+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/162 |

## 正文

## 背景

`panshi/data/tzdb.cpp` 的 `pick_wheel` 用后缀判断 wheel 是不是 `none-any`：

```cpp
if (yanked || filename.size() < 14 ||
    filename.compare(filename.size() - 14, 14, "-none-any.whl") != 0) {
    continue;
}
```

`"-none-any.whl"` 只有 13 个字符（`-` + `none` + `-` + `any` + `.` + `whl`）。`basic_string::compare(pos, count, const char*)`
在比较长度 `count` 大于 C 串长度时返回正值，条件因此恒成立：索引里每个 wheel 都被跳过，`ensure()` 抛
`索引里没有可用的 tzdata wheel`，C++ 侧冷启动只要需要联网就必然失败；已有数据的机器不会走到这里，所以没暴露。

Python（`filename.endswith("-none-any.whl")`）、Rust（`ends_with`）、Go（`HasSuffix`）三处口径正确，只有 C++ 这条错。

## 需求

`pick_wheel` 的后缀判断改成 `!std::string_view{filename}.ends_with("-none-any.whl")`，与 Python spec
`_pick_wheel` 同口径；不再依赖 `compare` 的长度参数。

## 不在本次范围

- 不动 minizip 解包路径、刷新/锁口径与目录布局；
- 不为 `pick_wheel` 新增测试接缝（模块内部函数，验证走真实索引）。

## 验收

- 后缀判断与 Python `_pick_wheel` 逐值一致：`tzdata-2026.6-py2.py3-none-any.whl` 命中，`tzdata-2026.6.tar.gz` 跳过；
- 真实 PyPI 索引下 C++ `ensure()` 能选中 wheel 并完成安装（临时 home，不涉真实数据根）；
- `clang-format --dry-run -Werror` 通过。

## 评论（1）

### 1. 2026-12-02T22:37:42+01:00 · wangfeng

范围误判: 本次只在 mopr 侧修同源代码, 本仓不动, 代码已回退, 工单关闭。若本仓 C++ 侧要修, 另行开单排期。
