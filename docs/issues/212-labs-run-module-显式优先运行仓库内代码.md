# #212 特性[panshi]:labs-run-module 显式优先运行仓库内代码

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-11T04:06:31+01:00 |
| 关闭 | 2026-12-11T04:10:36+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/212 |

## 正文

## 背景（为什么要有它）

`panshi/tool/run_module.py` 以 `python -m <模块>` 运行目标文件，仓库内代码优先目前只靠
"把子进程 cwd 设为模块基准目录"这一隐含机制：`-m` 会把 cwd 放进 `sys.path[0]`，因此本仓代码恰好
压过已安装包。该机制在以下情况失效或不明确：

- 解释器带 `-P` / 环境设了 `PYTHONSAFEPATH` 时 cwd 不再进 `sys.path`，`-m` 直接命中已安装副本；
- 文档仍写着"开发期 `pip install -e .`"，而实际已改为普通 `pip install`（非 `-e`），
  本仓继续开发时"仓内文件跑仓库代码、仓外跑安装包"这条口径没有写明，也没有用例锁定。

## 需求（要什么）

1. 子进程显式注入 `PYTHONPATH`：把模块基准目录放到最前（已在列表中则不重复插入），
   让目标文件所在仓库的代码优先于 site-packages 中的同名安装包；
2. 目标文件在仓库内 → 以仓库代码运行；`quant1x` 这类本地仓库之外的代码仍落到已安装包，
   与当前 cwd 机制结果一致，不改变既有行为；
3. 模块 docstring 写清"仓库内优先、仓库外回落安装包"，删掉"开发期必须 `pip install -e .`"的过时口径；
4. `panshi/tool/README.md` 的边界说明同步该口径。

## 不在本次范围

- 不改项目布局推演与包名降级链（`mpr/base/environment.py` 不动）；
- 不处理 `src/` 布局、命名空间包等特殊形态；
- 不改变子进程的 cwd（仍为模块基准目录）与既有的 `-X utf8`、参数透传、退出码语义；
- 不新增依赖、不加调试开关。

## 验收（怎么算做完）

1. `panshi/tool/run_module_test.py` 覆盖：
   - 临时仓库内文件 + `PYTHONPATH` 指向同名的"已安装副本"，运行输出取仓库内的版本；
   - `_child_env` 把模块基准目录放在 `PYTHONPATH` 首位，且重复调用不产生重复条目；
2. 用例以 `python -m panshi.tool.run_module_test` 跑通；
3. docstring 与 `panshi/tool/README.md` 不再出现"开发期必须 `pip install -e .`"的口径。

## 评论（1）

### 1. 2026-12-11T04:10:35+01:00 · wangfeng

已随 8d9c089 落地：run_module 重建子进程 PYTHONPATH，把目标文件所在仓库的模块基准目录置于最前，普通 pip install（非 -e .）下仓内文件跑仓库代码、仓外回落已安装包；新增 run_module_test 5 项（含 PYTHONSAFEPATH 端到端）。验证：python -m panshi.tool.run_module_test 通过，ruff / pyright 无告警。
