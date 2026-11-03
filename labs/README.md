# labs

实验室：收纳**完整可运行的项目**（全栈应用），与 `panshi/`（数据标准化契约）、
`panshi/mpr/`（存量代码寄放处）分开。这里的代码可以依赖 panshi，但不反过来污染 panshi 的契约层。

| 项目 | 说明 | 状态 |
| --- | --- | --- |
| [sta](sta/) | 溯源式记账引擎（Source-Traceable Accounting）：无源不入账，入账必可溯 | 可用：票据→凭证→报表/申报全链路，A0–A102 自检全绿，HTTP 接口已开 |

> 项目代号统一用 `sta`，不使用 finance 之类的领域词做目录名。

约定：

- 一个项目一个目录，自带 `DESIGN.md` 说明设计口径，代码与契约同目录，便于整体迁出；
- 运行入口统一 `python -m labs.<项目>.<模块>`，例如 `python -m labs.sta.validate`；
- 项目内产生的数据契约（YAML）随项目走，不放进 `docs/`；`docs/` 只放外部资料原文。
