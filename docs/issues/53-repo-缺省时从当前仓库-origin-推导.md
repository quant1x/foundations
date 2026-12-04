# #53 feat[python]:--repo 缺省时从当前仓库 origin 推导

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | kind/特性 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-08T23:23:44+01:00 |
| 关闭 | 2026-11-08T23:27:58+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/53 |

## 正文

现象：`labs-git-issue` 省略 `--repo` 时，codeberg / gitee 落到硬编码的 `quant1x/foundations`，github 直接报错要求配置 `GITHUB_REPO`；`.env` 里还得专门写一行 `<HOST>_REPO`。

期望：`--repo` 不填时，从工具运行所在 git 仓库的 `origin` 远端地址推出 `owner/name`（https、ssh://、scp 风格都能解析，去掉 `.git` 后缀），`--host` 缺省本来就按 origin 域名推导，两者口径对齐；`<HOST>_REPO` 仍可覆盖。

范围：

- `_base.py`: 抽出 `origin_url()`，新增 `origin_repo()` 解析远端地址里的 `owner/name`
- 三个 provider: 仓库标识的兜底顺序改为 参数 → `<HOST>_REPO` → 当前仓库 origin → 内置默认值；github 不再在能读到 origin 时报「仓库未指定」
- 用例: 覆盖三种远端地址写法、非 git 仓库返回空串、github 免配置可用
- 文档: issue/README.md 与 `--repo` 帮助文本同步，说明 `<HOST>_REPO` 可以不填

## 评论（0）
