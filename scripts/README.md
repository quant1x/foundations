# scripts

仓库的运维与一次性工具脚本。多数脚本在仓库根目录执行，路径默认按仓库根解析。

## 会计数据同步

| 脚本 | 功能 | 常用入口 |
|---|---|---|
| `casc_sync.py` | 同步财政部会计准则委员会（casc.org.cn）的准则原文到 `docs/finance/cas/`，内容有变化才写盘 | `python scripts/casc_sync.py`（`--dry-run` 只报差异） |
| `casc_watch.py` | 扫描准则委员会栏目，列出可能影响建模的新文件，只提示不入库 | `python scripts/casc_watch.py`（`--write` 另存报告） |
| `fx_sync.py` | 从 mopr 生成即期汇率快照 `labs/sta/data/fx/rates.yaml` | `python scripts/fx_sync.py`（`--write` 覆写） |
| `liangze_ledger.py` | 把「两则两制法规资料清单台账」xlsx 转成可检索的 markdown 只读镜像 | `python scripts/liangze_ledger.py` |

## COA 本体

| 脚本 | 功能 | 常用入口 |
|---|---|---|
| `coa_body_draft.py` | COA 本体生成器：把 20 套制度的科目表归并成「科目本体 + 各期映射」，含换码别名、二三级类别与流动性属性 | `python scripts/coa_body_draft.py` |
| `coa_body_replay.py` | 用 COA 本体回放某套制度的科目表（冒烟），无映射的年份直接抛异常，不出半张表 | `python scripts/coa_body_replay.py` |
| `coa_body_todo.py` | 把待定编号的本体条目整理成 TODO 清单，给出名称相似度候选，不自动合并 | `python scripts/coa_body_todo.py` |
| `coa_descriptions.py` | 从《会计科目和主要账务处理》抽每个科目的核算内容与期末余额含义，供人工 review 二级类别 | `python scripts/coa_descriptions.py` |

## STA 校验与压测

| 脚本 | 功能 | 常用入口 |
|---|---|---|
| `sta_check.py` | 统一门禁：跑 STA 全量自检，退出码即结果，CI 里作为一步执行 | `python scripts/sta_check.py` |
| `sta_bench.py` | 凭证量级压测，只测内存台账与持久化，不触碰契约与报表语义 | `python scripts/sta_bench.py 5000`（`--store` 另测落库回读） |

## logo 流水线

从原始生成图产出 `docs/logo/` 下的整套图标。六步串联，参数集中在各脚本顶部常量，改完重跑即可。

| 脚本 | 功能 | 关键参数 |
|---|---|---|
| `logo_build.py` | 总入口，按顺序跑完 1~6 步 | `--out-dir`、`--src`、`--glyph` |
| `logo_common.py` | 公共工具：读写、预乘 alpha 缩放、开光圆环拟合、字形缩放与盖印；不单独运行 | — |
| `logo_prepare.py` | 1/6：抹掉右下角水印、裁到图案外接框、按红色强度反算 alpha，出透明镂空版 | `WATERMARK_XY`、`PAD`、`ALPHA_LO`、`ALPHA_SPAN` |
| `logo_white_disc.py` | 2/6：把镂空与圆内空隙补成不透明白色，圆外仍透明 | `EDGE_BLUR` |
| `logo_seal_glyph.py` | 3/6：拟合开光圆环、清掉原字、放入篆书「鼠」 | `FILL`、`THICKEN`、`DY`、`CENTER_HINT` |
| `logo_inner_circle.py` | 4/6：只保留内圈，补一圈均匀红边并沿其外沿裁切；字顶与红圈自动保持间隙 | `CUT`、`RING_WIDTH`、`RING_INSET`、`GAP` |
| `logo_emboss.py` | 5/6：以墨迹为高度图做法线打光，给笔画边缘加轻微浮雕 | `SIGMA`、`SLOPE`、`STRENGTH`、`DOME`、`SPEC`、`LIGHT` |
| `logo_recolor.py` | 6/6：整套红色统一映射到目标色，白底与浮雕投影的中性灰不动 | `TARGET`、`REF_PERCENTILE` |

输入只需两张图，随仓库放在 `docs/assets/`：`new-red-page-mouse.png`（原始生成图，1536×1536）与 `seal-shu.png`（篆书字形）。
中间产物写到 `--out-dir`（默认 `temp/logo`），`temp/` 被清理后重跑即可，不依赖任何临时文件。
`logo_recolor.py` 必须放在最后一步，重复运行会基于已改色的图再偏一次，调整配色要从未改色的产物重来。

## 发布

| 脚本 | 功能 | 常用入口 |
|---|---|---|
| `publish.sh` | 构建 sdist + wheel、版本查重、twine 上传 PyPI；默认取脚本所在目录为项目根（没有 `pyproject.toml` 时取父目录） | `bash scripts/publish.sh [--root <dir>]` |
| `publish.ps1` | 同上，PowerShell 版本，供未装 panshi 的 Windows 环境使用 | `powershell -ExecutionPolicy Bypass -File .\scripts\publish.ps1` |
