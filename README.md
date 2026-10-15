# foundations

Quant1X 基础设施库 —— monorepo、多语言、偏数据标准化。

**Python 是 spec，Rust 是生产实现。** 任何语义都先在 Python 侧落成可读的契约与用例，再由 Rust 逐项对齐、扛生产流量。

> 当前仅收录 **panshi（磐石）**，其余目录为存量代码，尚未纳入新契约体系。

## 项目定位

金融数据的难点不在算得快，而在算得**一样**：同一份数据在不同语言、不同服务、不同批次里，如果边界语义各说各话（`T+1` 到底踩哪一天、非交易日要不要出点、缺失值填 0 还是 NaN），下游所有结论都不可复现。

foundations 的做法是把这些语义从业务代码里抽出来，做成一层可共享的基础设施：

- **数据标准化**：交易日历、证券代码、时区与时间粒度、数值精度与缺失值表示 —— 凡是需要跨服务对齐的东西，先在这层钉死定义；
- **多语言同构**：同一套语义在每种语言里有一份同名实现，跑同一批测试用例，杜绝“Python 原型是一套、生产是另一套”；
- **monorepo 收拢**：所有语言实现放在一个仓库、按模块并列，语义改动一次提交同步走完。

## 双语言角色分工

| 角色 | 语言 | 职责 | 产物 |
| --- | --- | --- | --- |
| **spec** | Python | 定义数据契约、算法语义、边界条件；以可执行用例把语义固化下来；负责人工校对与快速试错 | `panshi/**/*.py` |
| **production** | Rust | 按 spec 逐项实现，面向服务的性能与内存/类型安全；不允许自行发明语义 | crates（规划中，尚未落地） |

一致性规则（违反即视为缺陷）：

1. **语义先落地再实现**：能在 Python 侧跑出确定结果的语义，才允许进 Rust；Rust 不得引入 spec 中没有的行为分支。
2. **同一批用例两种语言都跑**：用例以数据边界（节假日、跨时区、跨粒度、缺失输入）为重点，不允许只对某一侧放宽。
3. **冲突以 spec 为准**：两侧结果不一致时，判定依据是 Python 侧的描述与用例，修正方向永远是改 Rust（除非确认 spec 描述错了，那先改 spec 再同步）。
4. **同义同名**：模块名、类型名、枚举成员名跨语言保持一致，便于按名字回溯。

> 仓库历史中存在 Go 实现（`base/scoring`）。按当前定位，新语义不再在 Go 侧扩展，语言并行轴线收拢为 Python / Rust。

## 当前收录：panshi（磐石）

磐石，数据域基础设施，承接上面说的“数据标准化”。目前只有一块：

### 日历契约 `panshi/data/calendar.py`

日历被拆成**一层基准 + 一层叠加属性**，二者正交：

- `CalendarKind`（互斥基准，回答“这一天在不在册”）：`CALENDAR` 自然日 → `BUSINESS` 工作日 → `TRADING` 交易日，三级逐级收窄，取值有序可直接比较收窄程度。
- `CalendarProperty`（`IntFlag` 叠加属性，回答“这一天还承担什么业务角色”）：`SETTLEMENT` 结算日、`REPORTING` 报告日、`FINANCIAL` 财务日，可按位组合 —— 它们是概念，不占日历类型的位置。
- `MarketCalendar` / `MarketCalendarRegistry`：注册表按 `(交易所代码, CalendarKind)` 收预计算好的日历，每个日期携带一组属性位掩码，提供 `mask_of` / `test` / `select` 查询；`get_latest_date(exchange, kind, utc_ts, properties)` 取不晚于基准时刻、且具备指定属性的最近在册日。

```python
from panshi.data.calendar import CalendarKind, CalendarProperty, get_latest_date, registry

# days 与 masks 逐项对应, masks 是 CalendarProperty 的位组合
registry.register("SSE", CalendarKind.TRADING, days, masks)

# "上交所截至此刻最近一个具备结算属性的交易日"
latest = get_latest_date("SSE", CalendarKind.TRADING, utc_ts, CalendarProperty.SETTLEMENT)
```

## 目录布局

```
foundations/
├── AGENTS.md            # 智能体作业规范(含 git 提交规范), 改动前先读
├── panshi/              # 磐石: python spec 参考实现(当前唯一实现)
│   └── data/
│       └── calendar.py  # 日历契约
├── base/scoring/        # 存量 Go 实现, 不在新语义轴线上
└── q1x/, mpr/           # 存量 python 代码, 尚未迁移到 panshi 契约
```

Rust crate 的位置待定（候选：`panshi-rs/` 与 `rust/panshi/`），决定后在此节补记 —— 建议落 `panshi-rs/`，与 Python spec 顶层并列，一眼对应。

## 快速开始

```bash
pip install -e .
python -c "from panshi.data.calendar import CalendarKind, CalendarProperty"
```

Rust 侧落地后补充 `cargo test` 入口。

## 规范

- 编码与提交规范见 [`AGENTS.md`](AGENTS.md)：作业前先看“编码前思考 / 简洁优先 / 精准修改 / 目标驱动执行”四节；
- 提交信息主题模板 `<type>[<language>]:<中文摘要>`，`<language>` 取 `python` / `rust` / `multi`；
- Windows 下提交中文信息一律写 `.git/commit-msg.tmp` 用 `git commit -F` 传，别跟 PowerShell 的转义死磕。

## License

[MIT](LICENSE)
