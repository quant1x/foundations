# #35 缺陷[panshi]:edit 单给 --label status/done 无法关单

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/缺陷 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-02T03:38:36+01:00 |
| 关闭 | 2026-11-02T03:39:29+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/35 |

## 正文

## 背景

`labs-git-issue edit` 的 `--state` 帮助写的是「原生状态; 一般改用 `--label status/...` 表达, 这里只作兜底」，
实测单给 `--label status/done` 会失败：

```
失败: status/done 表示关单, 但 state=open 不是关闭态
```

必须 `--state closed --label status/done` 同给才生效。即文档承诺的用法做不到，而帮助里称为"兜底"的写法
反倒是必须项。这条会稳定误导使用者，且报错没点出"还要同时给 state"。

## 根因

- `labels.check` 的语义是 state 缺省时由状态标签推出原生状态（`labels.py` 的 `native = state or native_state(...)`）；
- `codeberg.update_issue` 在调用前先用**当前状态**补了缺失的 state，推导分支永远走不到；
- 同功能的 `gitee.update_issue` 走的是 `state or ""`，行为与帮助一致 —— 说明 codeberg 侧是异类，帮助文本才对。

附带一处：即便校验通过，`codeberg.update_issue` 也只在 `state is not None` 时才写 payload，
所以光让校验放过还不够，推导出的原生状态要回填，否则标签挂上了、单子没关。

顺带记一笔（与本缺陷同源的用户体验）：`edit` 的 `--label` 只认重复传参，help 没写"可多次传"
（`create` 的写了），使用者只能靠试错发现逗号/空格都不认。

## 需求

1. `edit` 只给 `--label status/done` 时能把单关掉，并挂上对应状态标签；推导出的原生状态要进 payload。
2. `--label` 帮助补"可多次传"；`--state` 帮助改成与实现一致的表述（可省略、由状态标签推出）。
3. 状态矛盾报错补一句"或同时给 `--state closed`"，别让人猜。

## 不在本次范围

- 不支持逗号/空格分隔：`action="append"` 是既有契约，一次给全即可，不改解析。

## 验收

- 只 `edit --index N --label status/done`，`show --index N` 为 `closed` 且带 `status/已完成`；
- `edit --index N --label status/done --state open` 仍报状态矛盾；
- 关掉的单上 `edit --index N --label type/bug`（摘掉结案标签却不重开）仍被拦。

## 评论（0）
