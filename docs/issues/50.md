# #50 fix[python]:labs 与 scripts 的类型与校验修正

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | kind/缺陷 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-08T01:43:28+01:00 |
| 关闭 | 2026-11-08T15:17:53+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/50 |

## 正文

`pyright` 全仓此前 91 处错误, 分布在 labs/sta (65) 与 scripts (26)。逐项处理, 一部分是类型标注, 一部分是代码本身缺校验。

## 缺校验/写法有隐患

- `sta/fx.py`: 候选汇率源全部为空时 `raise failure` 的 failure 是 None, 运行时只会得到 TypeError; 改为抛 ContractError;
- `sta/cashflow.py`、`sta/management.py`、`sta/statements.py`: 四处在 `period is None` 时直接用 `date(year, 1, 1)`, 而 year 可空 —— 补「期间与年份至少给一个」的显式校验;
- `sta/consolidation.py`: 母公司账套不在 ledgers 里时 `_equity_code` 会拿到 None; 改为显式 ValueError; 减值区间过滤在二次筛选时丢了 `impairment_date is not None` 的收窄;
- `sta/multi.py`: 期初明细有行却缺 as_of 时补显式报错; 折算取余额收进 `balances_of`;
- `sta/period.py`: 留存利润科目原本在分支外取, 取不到会是 None; 改为进 special 分支内取;
- `sta/validate.py`: A13/A74 缺申报记录、A79 入账失败改用 isinstance 判定 (原来用 hasattr 兜, 类型上收不窄);
- `sta/opening.py`: 没有期初文件时显式返回, 不再拿 None 当日期;
- `scripts/logo_recolor.py`: imread 可能返回 None; `scripts/logo_prepare.py`: warpAffine 的 dsize 传 numpy 整数;
- `scripts/logo_seal_glyph.py`: 删掉未用的 cv2 导入 (ruff 报 F401)。

## 类型标注

- `sta/api.py`: `Service.route` 的响应体是 JSON 或 HTML, 标注为 `Any`; handler 的 service 判空;
- `sta/asof.py`: 默认区间取值从 `lambda r: r.span` 改为 `_span_of`;
- 各处 `date = None` / `dict = None` / `Matrix = None` 改 Optional;
- `sta/ledger.py`: `profile_eras` 标注为 tuple (空元组被推成 tuple[()], 导致后续赋值报错);
- `sta/reports.py`: `_merge_reports` 返回 `(合并, 顺序)` 二元组, 声明同步;
- `scripts/logo_common.py`: `fit_circle` 的 r_lo/r_hi 实参是 float, 标注改为 float。

## 配置

- `pyproject.toml`: `[tool.pyright] extraPaths = ["labs"]` —— scripts 下的同步脚本运行时把 labs 挂到 sys.path 再 import sta.*, 这里照同一口径, 否则三处 import 无法解析。

## 验收

- `python -m pyright` 全仓 0 errors 0 warnings; `python -m ruff check .` 通过;
- `python -m labs.sta.validate` 全部 OK (0 FAIL);
- panshi.tool 五组用例 (vendored / license_header / license_audit / issue / sync) 全过。

## 评论（0）
