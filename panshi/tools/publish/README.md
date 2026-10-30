# 发布工具

把当前仓库的 Python 发行版发到 PyPI：读 `pyproject.toml` 认项目名 → 备 `build` / `twine` →
构建 sdist + wheel → 版本查重 → `twine upload` → 清残留。

原地替代了早先的 `scripts/publish.ps1` / `publish.sh`：那两份各带一套相同逻辑、只能靠对应 shell 跑；
收成 panshi 的工具后一处实现、两个平台共用，也能被别的 Python 代码直接 import。

## 用法

```bash
labs-tools-publish                      # 在仓库里任意位置都能跑, 向上找 pyproject.toml
labs-tools-publish --root ../mopr       # 指定别的项目
labs-tools-publish --dry-run            # 只解析项目根与项目名, 不装依赖/不构建/不上传
labs-tools-publish --skip-clean         # 保留 dist/ 与 <项目名>-<版本>/ 以便复现
labs-tools-publish --allow-existing     # 版本已存在 PyPI 时仍上传
labs-tools-publish --no-rich            # 关掉 twine 进度条
```

模块形态参数一致：`python -m panshi.tools.publish --help`。

## 五步与失败口径

| 步骤 | 做什么 | 失败时 |
| --- | --- | --- |
| 1 项目根 | `--root` → 当前目录向上找 `pyproject.toml` | 退出码 1，不动任何文件 |
| 2 项目名 | 读 `[project] name`；产物名与 PyPI 名都由它推 | 同上 |
| 3 依赖 | 缺 `build` / `twine` 才装，装之前先升 pip | 退出码 1 |
| 4 构建 | `python -m build --sdist --wheel` | 保留 `dist/` 供排查，只清解包残留，退出码 1 |
| 5 查重/上传 | PyPI 有同版本则拒绝（`--allow-existing` 放行）；`python -m twine upload` | 版本已存在退出码 2，上传失败退出码 1 |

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
