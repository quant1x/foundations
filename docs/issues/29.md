# #29 清掉 weekend 模块里残留的 calendar 提法

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/数据 / kind/任务 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-01T00:37:21+01:00 |
| 关闭 | 2026-11-01T00:37:33+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/29 |

## 正文

`weekend.py` 代码上已经不依赖 calendar 侧了, 但文档串里还留着"不依赖 `calendar` /
`trading_calendar`""两者尚未合并""节假日的掩码"这类字样 —— 描述一个模块时去讲别的
模块, 本身就是关联, 也把读者的注意力引到不该管的地方。

清掉:

- `weekend.py` 模块文档串只讲"某地区一周里哪几天休息"与五种形态;
- `data/README.md` 的 weekend 行去掉"暂不与 calendar 体系合并"。

验证: `weekend.py` 全文 grep 不到 "calendar"; 单独 `import panshi.data.weekend` 时
`sys.modules` 里只有 `panshi.data`。

## 评论（0）
