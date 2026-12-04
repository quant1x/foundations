# #52 fix[python]:.env 优先于系统环境变量并统一读取口

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | kind/缺陷 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-08T15:01:11+01:00 |
| 关闭 | 2026-11-08T15:03:39+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/52 |

## 正文

现象：机器上残留同名的 CODEBERG_TOKEN / GITHUB_TOKEN 时，改了项目根 `.env` 不生效 —— 读取口先查系统环境变量，`.env` 只是兜底。

期望：`.env` 优先（项目级配置用来替代环境变量），系统环境变量只作临时覆盖。令牌进环境变量会被子进程继承，还会出现在崩溃报告、`ps e` 与 CI 日志里，属于多余的泄露面。

范围：

- `panshi/mpr/base/dotenv.py`：改为纯标准库实现，不再依赖 python-dotenv；契约不变（`.env` > 系统环境 > 默认值），按路径最短优先取最近一份 `.env`，都没有再退 `~/.env`；该份缺键即交系统环境变量；值取字面量，`${NAME}` / `$NAME` 不展开；解析容忍 BOM、`export ` 前缀、行内注释
- `panshi/tool/git/issue`：删掉自备的 `.env` 解析，`setting()` 走统一读取口；报错文案与 README 不再把「设环境变量」写成首选
- 用例：新增 `panshi/mpr/base/dotenv_test.py`，覆盖优先级、就近取值、主目录兜底、字面量、解析容错

## 评论（0）
