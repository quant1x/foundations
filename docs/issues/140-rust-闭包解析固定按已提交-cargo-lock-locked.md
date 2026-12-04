# #140 任务[license]：Rust 闭包解析固定按已提交 Cargo.lock（--locked）

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-29T03:57:33+01:00 |
| 关闭 | 2026-11-29T03:58:04+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/140 |

## 正文

## 背景

- `handlers/rust.py` 调 `cargo metadata` 时未带 `--locked`。清单与锁不同步时 cargo 会就地重写目标的 `Cargo.lock`，再按重写后的闭包输出声明，于是声明面与本次构建实际使用的闭包不再同一份，且审计顺手改了别人的入库文件。
- Go 侧已有同义保护：`handlers/go.py` 固定 `go list -mod=readonly`，依赖信息不全时命令失败而不是改写 `go.mod` / `go.sum`。

## 目标与范围

- Rust 侧改为 `cargo metadata --locked`，失败时抛 `SystemExit` 并提示先在项目内让清单与锁同步，不代改 `Cargo.lock`。
- 只动 `handlers/rust.py` 与该模块的行为说明；不改其他语言的取数口径。

## 验收标准

- `audit_test.py` 断言 `cargo metadata` 命令含 `--locked`。
- 锁与清单不同步时输出含 `Cargo.lock` 与 `--locked` 的同步提示，不再抛 `CalledProcessError` 回溯。
- `python -m pytest panshi/tool/license/audit/audit_test.py -q` 全绿；在锁已同步的项目重跑 `rust` 子命令，产物字节不变。

## 涉及语言与模块

- python：`panshi/tool/license/audit/handlers/rust.py`、`panshi/tool/license/audit/audit_test.py`。

## 风险与兼容性

- 对锁已同步的项目无行为变化；锁未同步的项目由「静默改写」变为「明确失败」，属预期收紧。

## 评论（1）

### 1. 2026-11-29T03:58:00+01:00 · wangfeng

已随 `f11fb08` 落地（分支 `0.2.x`，已推送）。

- `cargo metadata` 固定带 `--locked`，锁与清单不同步时抛 `SystemExit` 并提示先同步，不再就地重写目标的 `Cargo.lock`。
- 与 Go 侧 `go list -mod=readonly` 同一口径：审计只读，先由项目自己把清单与锁对齐。
- 验证：`panshi/tool/license/audit/audit_test.py` 99 passed（新增 2 条）；在 quant1x 重跑 `rust` 子命令退出码 0，`THIRD-PARTY-NOTICES.md` 与归档字节不变。
