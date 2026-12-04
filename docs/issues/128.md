# #128 缺陷[panshi/tool/publish]:twine 上传找不到 dist 下的发行物

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-27T07:35:11+01:00 |
| 关闭 | 2026-11-27T07:36:56+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/128 |

## 正文

## 背景（为什么要有它）

在 foundations 上跑 `labs-tool-publish --root .`，第 5 步构建成功，第 7 步上传直接失败：

```text
[ OK ] panshi-0.2.73.tar.gz, panshi-0.2.73-py3-none-any.whl
[7/8] 上传到 PyPI
  $ python -u -m twine upload panshi-0.2.73.tar.gz panshi-0.2.73-py3-none-any.whl
ERROR    InvalidDistribution: Cannot find file (or expand pattern): 'panshi-0.2.73.tar.gz'
```

根因在 `upload()`（`panshi/tool/publish/__main__.py`）：`artifacts()` 返回的是 `root/dist/<文件名>`，
而 `upload()` 用 `path.name` 只把文件名交给 twine，工作目录又是 `root`；发行物在 `root/dist/` 下，
twine 自然找不到。构建本身没问题。

## 需求（要什么）

- `upload()` 交给 twine 的路径必须能在 `root` 下解析到 `dist/` 里的发行物。
- 展示的命令行与实际执行的命令一致，README 第 7 步的样例同步。
- 用用例锁住这个口径：交给 twine 的每个文件名，按 `cwd` 拼出来必须是存在的文件。

## 不在本次范围

- 不改八步顺序、退出码与清理策略；
- 不加 TestPyPI / `--repository-url` / 重试等参数；
- 不改 `artifacts()` 的识别规则（三种前缀、sdist+wheel 齐备才算）。

## 验收（怎么算做完）

- `python -m panshi.tool.publish.publish_test` 通过；旧实现（只传文件名）在同用例下失败。
- `python -m pyright panshi/tool/publish` 与 `python -m ruff check panshi/tool/publish` 零报错。
- 实跑 `labs-tool-publish --root . --skip-clean` 时，第 7 步的命令行为 `dist/<发行物>` 且能进入 twine 上传流程。

## 评论（1）

### 1. 2026-11-27T07:36:54+01:00 · wangfeng

已随 4779afc 落地：upload() 交给 twine 的路径改为 relative_to(root)，新增 publish_test.py 锁住该口径（旧实现下用例失败）；python -m panshi.tool.publish.publish_test、python -m panshi.tool.version_test 通过，pyright 与 ruff 对 panshi/tool/publish 零报错。
