# #151 修复[python]:清理全仓 pyright 报错

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | kind/缺陷 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-30T09:11:10+01:00 |
| 关闭 | 2026-11-30T09:11:10+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/151 |

## 正文

## 背景

全仓 `python -m pyright` 报 23 个错误：`mpr/flag/flag_test.py` 13 个（`TextIO.getvalue`、`Flag | None`）、`mpr/base/device_test.py` 5 个（Windows 上 `os.sysconf` 不可见）、`labs/sta/fx.py` 3 个（可选依赖 `mopr` 未安装）、`dotenv_test.py` 与 `hotreload_test.py` 各 1 个（`os.utime` 的 `ns` 元组长度）。

## 需求

1. 测试代码用局部 `StringIO` 引用或显式 `cast` 读取输出，不依赖 `TextIO.getvalue`。
2. `lookup()` 的返回值先断言非 `None`，再传给需要 `Flag` 的函数。
3. POSIX 专用 `os.sysconf` 的测试赋值加 `reportAttributeAccessIssue` 忽略。
4. 可选依赖 `mopr` 的导入加 `reportMissingImports` 忽略，保留运行期降级。
5. `os.utime(ns=...)` 改为显式二元组。

## 不在本次范围

- 不改 `FlagSet.output` 的生产类型与运行期行为。
- 不引入新的类型检查模式或依赖。

## 验收

`python -m pyright` 全仓 0 error / 0 warning；受影响的四个测试模块全部通过；ruff 干净。

## 评论（0）
