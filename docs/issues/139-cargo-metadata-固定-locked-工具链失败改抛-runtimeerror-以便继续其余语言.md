# #139 缺陷[panshi/license]:cargo metadata 固定 --locked,工具链失败改抛 RuntimeError 以便继续其余语言

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-29T03:57:11+01:00 |
| 关闭 | 2026-11-29T04:09:10+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/139 |

## 正文

## 背景

`handlers/rust.py` 调 `cargo metadata` 时未传 `--locked`。该命令在清单与 `Cargo.lock` 不同步时会就地重写锁文件，于是审计用的是「这次新解析的闭包」，而构建用的是旧锁——声明面与构建面脱节。Go 侧 `handlers/go.py` 有 `-mod=readonly` 的同义保护，Rust 侧缺。

另有一处使失败无法被隔离的问题：`cli.py` 分派语言时是 `except Exception`，而 `go.py`、`cpp.py`、`rust.py` 的失败都抛 `SystemExit`（`BaseException` 子类，不被捕获）。任一语言失败会直接终止整轮审计，后续语言不跑、`THIRD-PARTY-TODO.md` 不落盘，与 `handlers/__init__.py` 声明的「某语言失败不影响其余」相反。

## 需求

1. `cargo_metadata()` 加 `--locked`，失败时给出让用户同步锁文件的提示；
2. 补用例盯住参数与失败文案；
3. `go.py` / `cpp.py` / `rust.py` 的失败改为 `RuntimeError`，交由 cli 的 `except Exception` 记录并继续其余语言。

## 不在本次范围

- 不改 `Cargo.lock` 是否入库的策略（当前 `.gitignore` 忽略，属库 crate 的既定选择）；
- 不改语言扫描的数据来源与归档逻辑。

## 验收

- `cargo_metadata()` 的命令含 `--locked`；失败时抛 `RuntimeError`，文案含「Cargo.lock」与「cargo update」；
- `go.py` / `cpp.py` 失败同样抛 `RuntimeError`，`cli` 的语言循环捕获后继续；
- `cargo metadata --locked` 在本仓退出码 0，重跑 `python -m panshi.tool.license.audit rust` 后 `THIRD-PARTY-NOTICES.md` 无字节变化；
- `python -m panshi.tool.license.audit.audit_test` 通过，ruff / pyright 无报错。

## 评论（1）

### 1. 2026-11-29T04:09:08+01:00 · wangfeng

已随 4f08720 落地：go.py / cpp.py 失败改抛 RuntimeError，rust 侧同口径；test_locked_failure_asks_to_sync 改断言 RuntimeError，新增 HandlerFailureTest 覆盖 go list 与 conan 失败。audit_test 101 用例通过，rust 子命令退出码 0 且声明文件无变化。--locked 本体已由 f11fb08（#140）落地。
