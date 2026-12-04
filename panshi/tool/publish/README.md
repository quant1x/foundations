# 发布工具

把当前仓库的 Python 发行版发到 PyPI：读 `pyproject.toml` 认项目名 → 备 `build` / `twine` →
清理旧残留 → 构建 sdist + wheel → 校验 sdist 内容 → 版本查重 → `twine upload` → 收尾清理。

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

## 九步与失败口径

| 步骤 | 做什么 | 失败 / 跳过时 |
| --- | --- | --- |
| 1 项目根 | `--root` → 当前目录向上找 `pyproject.toml` | 退出码 1，不动任何文件 |
| 2 项目名 | 读 `[project] name`；产物名与 PyPI 名都由它推 | 同上 |
| 3 依赖 | 缺 `build` / `twine` 才装，装之前先升 pip | 退出码 1；`--dry-run` 下只报缺什么 |
| 4 清理旧残留 | 去只读位，删 `dist/` / `.eggs` / `*.egg-info` / setuptools 子目录 / 解包残留 | 退出码 1；`--skip-clean` 跳过 |
| 5 构建 | `python -m build --sdist --wheel`，再从 `dist/` 认出发行物 | 失败后一并清掉构建残留，退出码 1 |
| 6 校验 sdist 内容 | 扫 sdist 成员：出现其它语言的源码后缀（`.rs` / `.go` / `.zig` / `.c` / `.cpp` / `.h` 等）或其它语言的构建清单（`Cargo.toml`、`conanfile.py`、`CMakeLists.txt`、`build.zig` 等）即失败；`pyproject.toml` 声明过的语言整组放行 | 退出码 1，列出命中文件并清构建残留 |
| 7 查重 | 查 PyPI 上是否已有同版本 | 有则退出码 2（`--allow-existing` 放行）；PyPI 无响应则跳过 |
| 8 上传 | `python -m twine upload` | 失败后一并清掉构建残留，退出码 1 |
| 9 收尾清理 | 再清一次本次构建残留 | 退出码 1；`--skip-clean` 跳过 |

第 6 步的口径：Python 发行物默认只带 Python 源码与包数据。多语言单仓里 sdist 常由 SCM 文件查找器生成，
若 `MANIFEST.in` 只做逐条排除，其它语言的源码与构建清单会被一起打进去；该步堵的就是这条路。
两条出路：改成包含式清单（先清空再按清单加入），或在项目里显式声明该语言。

带扩展的项目 sdist 本来就要带对应语言的源码：`build-system` 用 maturin / setuptools-rust /
scikit-build / setuptools-zig 的，或普通 setuptools 在 `setup.py` / `[tool.setuptools]` 里声明了
`ext_modules` 的，都可声明后整组放行：

```toml
[tool.labs-publish]
languages = ["rust"]   # 可选 rust / go / c++ / zig / java / kotlin / c#
```

不声明等于一个都不许。声明未知语言名直接报错并列出可选值；`[build-system] requires` 里出现已知扩展
后端、或构建脚本与配置里声明了扩展时，失败信息会补一句提示去声明对应语言，但不会自动放行——构建方式
会编译扩展，不等于这个仓真的随 sdist 分发该语言源码。C 与 C++ 当前同组，C 扩展声明 `c++`。

## 终端输出

九步各占一行，形如 `[n/9] 标题: 结果`。构建与上传要接子进程输出，先打 `[n/9] 标题`、
输出紧跟其后，结束时补一行 `[ OK ] 结果`；失败是 `[FAIL] 第 n/9 步 标题: 原因`。
序号固定，被参数跳过的步骤照样占号，所以 `[4/9]` 永远指清理旧残留。
`build` / `twine` / `pip` 的 stdout 与 stderr 直接继承控制台，不经工具转发：接管的代价是
子进程把 stdout 当管道、自己改成块缓冲，输出会攒成一批才出现。子进程一律带 `PYTHONUNBUFFERED=1`，
写一行就落一行，不会攒到退出；工具自己的行同样逐行 flush，重定向到文件时顺序与终端一致。
接在终端上时按终端宽度折行（全角按两列算，留两列余量）：写满最后一列会让控制台改用绝对光标重绘，
终端对这种回跳处理不一致时，后面的输出会被画花甚至看不见。
此外，输出接在终端上时会在退出前停 0.3 秒：ConPTY 是异步转发，进程立刻退出会丢掉最后二十来行。

```text
[1/9] 项目根: D:\projects\quant1x\mpb\pyproject.toml
[2/9] 项目名: quant1x-mpb (PyPI: quant1x-mpb)
[3/9] 依赖: build 与 twine 都已安装
[4/9] 清理旧残留: 删除 4 项
[5/9] 构建 sdist + wheel
  $ python -m build --sdist --wheel
...（build 原始输出）
[ OK ] quant1x_mpb-0.2.3.tar.gz, quant1x_mpb-0.2.3-py3-none-any.whl
[6/9] 校验 sdist 内容: 只有 Python 源码与包数据
[7/9] 版本查重: PyPI 上还没有 0.2.3
[8/9] 上传到 PyPI
  $ python -m twine upload dist/quant1x_mpb-0.2.3.tar.gz dist/quant1x_mpb-0.2.3-py3-none-any.whl
...（twine 原始输出）
[ OK ] quant1x-mpb 0.2.3
[9/9] 收尾清理: 删除 2 项
== 发布完成: quant1x-mpb 0.2.3 → PyPI ==
```

某一步失败时停在该步，退出码与表格一致；失败后同样清理构建残留，工作区恢复干净（`--skip-clean` 时保留）：

```text
[FAIL] 第 7/9 步 版本查重: quant1x-mpb 0.2.3 已在 PyPI 上; 确认要覆盖式重传请加 --allow-existing
```

## 三条实现约定

- **子进程带 `PYTHONSAFEPATH=1`**：工作目录不进 `sys.path`。仓库里若有 `build/`，否则
  `python -m build` 会被它顶替，报 `No module named build.__main__`。
- **产物名按归一后的名字认**：`[project] name` 是 `Demo_Pkg` 时 setuptools 产出
  `demo_pkg-1.2.3.tar.gz`，所以下划线、连字符、原始写法三种前缀都会试。
- **`build/` 只清 setuptools 自己的子目录**（`lib`、`bdist.*`）：它也可能是别的工具的输出树
  （例如 CMake），整目录删掉会误伤；清空之后目录本身才删。

## 边界

- 不做签名（`twine --sign`）与 TestPyPI（`--repository-url`）—— 需要时再加参数，不预置；
- 不判断“该不该发布”：版本号来自 git tag / setuptools-scm，普通提交不碰版本号（见
  [CONTRIBUTING.md](../../../CONTRIBUTING.md) §9）；
- 不并发、不重试上传：PyPI 的失败原因基本都是不可重试的（凭据、包名冲突），原样抛给人看。
