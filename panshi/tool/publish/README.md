# 发布工具

把当前仓库的 Python 发行版发到 PyPI：读 `pyproject.toml` 认项目名 → 备 `build` / `twine` →
清理旧残留 → 构建 sdist + wheel → 版本查重 → `twine upload` → 收尾清理。

一处实现、两个平台共用，也能被其它 Python 代码直接 import。

## 用法

```bash
labs-tool-publish                      # 在仓库里任意位置都能跑, 向上找 pyproject.toml
labs-tool-publish --root ../another-project   # 指定别的项目
labs-tool-publish --dry-run            # 只解析项目根与项目名, 不装依赖/不构建/不上传
labs-tool-publish --skip-clean         # 保留 dist/ 与 <项目名>-<版本>/ 以便复现
labs-tool-publish --allow-existing     # 版本已存在 PyPI 时仍上传
labs-tool-publish --no-rich            # 关掉 twine 进度条
```

模块形态参数一致：`python -m panshi.tool.publish --help`。

## 八步与失败口径

| 步骤 | 做什么 | 失败 / 跳过时 |
| --- | --- | --- |
| 1 项目根 | `--root` → 当前目录向上找 `pyproject.toml` | 退出码 1，不动任何文件 |
| 2 项目名 | 读 `[project] name`；产物名与 PyPI 名都由它推 | 同上 |
| 3 依赖 | 缺 `build` / `twine` 才装，装之前先升 pip | 退出码 1；`--dry-run` 下只报缺什么 |
| 4 清理旧残留 | 去只读位，删 `dist/` / `.eggs` / `*.egg-info` / setuptools 子目录 / 解包残留 | 退出码 1；`--skip-clean` 跳过 |
| 5 构建 | `python -m build --sdist --wheel`，再从 `dist/` 认出发行物 | 保留 `dist/` 供排查，退出码 1 |
| 6 查重 | 查 PyPI 上是否已有同版本 | 有则退出码 2（`--allow-existing` 放行）；PyPI 无响应则跳过 |
| 7 上传 | `python -m twine upload` | 保留 `dist/`，退出码 1 |
| 8 收尾清理 | 再清一次本次构建残留 | 退出码 1；`--skip-clean` 跳过 |

## 终端输出

每一步先打一行 `[n/8] 标题`，结束打一行 `[ OK ]` / `[WARN]` / `[FAIL]` 并带该步耗时；
序号固定，被参数跳过的步骤照样占号，所以日志里的 `[4/8]` 永远指清理旧残留。
子进程的命令以 `$ ` 回显，输出紧随其后；所有行逐行 flush，重定向到文件时顺序与终端一致。

```text
[4/8] 清理旧残留
  去掉只读位, 大仓库需要几秒
  只读位: 处理 23817 个文件
  删除 dist
[ OK ] 删除 1 项 (7.9s)

[5/8] 构建 sdist + wheel
  $ python -m build --sdist --wheel
* Creating isolated environment: venv+pip...
* Building sdist...
  sdist: panshi-0.2.71.tar.gz
  wheel: panshi-0.2.71-py3-none-any.whl
  版本: 0.2.71
[ OK ] (12.4s)

== 发布完成: panshi 0.2.71 → PyPI, 总耗时 42.1s ==
```

某一步失败时停在该步，退出码与表格一致：

```text
[6/8] 版本查重
  查询 PyPI: panshi
[FAIL] 第 6/8 步 版本查重 失败: panshi 0.2.71 已在 PyPI 上; 确认要覆盖式重传请加 --allow-existing (0.4s)
  保留 D:\projects\quant1x\foundations\dist 供排查
```

## 三条实现约定

- **子进程带 `PYTHONSAFEPATH=1`**：工作目录不进 `sys.path`。仓库里若有 `build/`，否则
  `python -m build` 会被它顶替，报 `No module named build.__main__`。
- **产物名按归一后的名字认**：`[project] name` 是 `Demo_Pkg` 时 setuptools 产出
  `demo_pkg-1.2.3.tar.gz`，所以下划线、连字符、原始写法三种前缀都会试。
- **`build/` 只清 setuptools 自己的子目录**（`lib`、`bdist.*`）：它也可能是别的工具的输出树
  （例如 CMake），整目录删掉会误伤。

## 边界

- 不做签名（`twine --sign`）与 TestPyPI（`--repository-url`）—— 需要时再加参数，不预置；
- 不判断“该不该发布”：版本号来自 git tag / setuptools-scm，普通提交不碰版本号（见
  [CONTRIBUTING.md](../../../CONTRIBUTING.md) §9）；
- 不并发、不重试上传：PyPI 的失败原因基本都是不可重试的（凭据、包名冲突），原样抛给人看。
