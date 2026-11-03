# scoring：加权评分（Go）

按维度累加得分，再按权重算出总分；权重缺省均分，也可逐项指定。语义冻结 —— 只修缺陷，不在这里新增语义。

| 文件 | 内容 |
| --- | --- |
| `scoring.go` | `ScoreCalculator`：`AddComponent` / `CalculateWeightedScore` / `WeightDistribution` |
| `processors.go` | `RangeProcessor` / `ThresholdProcessor`：把区间或阈值映射成分数 |
| `scoring_test.go` | 单测 |

包名 `scoring`，Go module 为 `codeberg.org/quant1x/foundations`。

```bash
go build ./panshi/mpr/scoring
go test ./panshi/mpr/scoring
```

本目录是仓库里唯一的 Go 代码，不随发行物分发。
