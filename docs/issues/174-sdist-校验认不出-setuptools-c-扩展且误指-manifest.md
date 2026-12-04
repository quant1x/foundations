# #174 缺陷[tools]:sdist 校验认不出 setuptools C 扩展且误指 MANIFEST

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | area/工具 / kind/缺陷 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-12-04T10:42:53+01:00 |
| 关闭 | 2026-12-04T12:00:03+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/174 |

## 正文

## 背景

发布 panshi 0.3.0 时第 6 步失败：

```
[FAIL] 第 6/9 步 校验 sdist 内容: sdist 里混入了其它语言的文件: mpr/base/slab.c, mpr/base/slab.h, mpr/base/slab_python.c; ...
```

本仓的 `MANIFEST.in` 早已是包含式清单（`global-exclude *` 后逐条 `include`），这三份是 C 扩展
`mpr.base.slab_python` 的构建输入。一个 wheel 只覆盖构建它的平台，其它平台 pip 安装时回落到 sdist
现场编译；去掉源码就只能退回纯 Python 实现，与「保证跨平台」相悖。真正缺的是
`[tool.labs-publish] languages` 的显式声明。

工具侧同时有两个缺口：

- `backend_hints` 只从 `build-system.requires` 里认 maturin / setuptools-rust / scikit-build /
  setuptools-zig，普通 setuptools 加 `setup.py` 的 `ext_modules` 认不出来，于是连「去 languages
  里声明」这句提示都没出现；
- 失败文案只给「改成包含式清单」一条，对已经是包含式清单、且故意收录扩展源码的仓是错的方向。

## 需求

- `pyproject.toml` 增加 `[tool.labs-publish] languages = ["c++"]`，并注释说明：C 与 C++ 当前共用
  这一组，扩展源码随 sdist 分发是为了让没有预编译 wheel 的平台现场编译。
- `panshi/tool/publish/__main__.py` 增加扩展探测：`setup.py` 里出现 `ext_modules` / `Extension(`
  调用，或 `pyproject.toml` 的 `[tool.setuptools]` 给出 `ext-modules` 时，提示声明 `c++`。
  只用于失败提示，不自动放行。
- 失败文案改为并列两条出路：从 `MANIFEST.in` 的包含式清单里去掉这些条目，或在
  `[tool.labs-publish] languages` 中声明对应语言。
- `panshi/tool/publish/README.md` 第 6 步的说明同步这一口径；`publish_test.py` 补用例：
  `setup.py` 带扩展时给提示、声明 `c++` 后 `.c` / `.h` 整组放行。

## 不在本次范围

- 把 `c` 从 `c++` 拆成独立语言键：条目到语言的映射要改成条目到语言集合，另一件事。
- 放宽 sdist 是否携带扩展源码的判定：仍要求显式声明，不允许静默放行。

## 验收

- `python -m panshi.tool.publish.publish_test` 全绿，新增用例覆盖扩展提示与已声明放行。
- 重建 sdist 后第 6 步通过；成员只有 `.py` / `.md` / `.c` / `.h` 与安装元数据，没有其它语言文件。
- 未声明语言的纯 Python 仓仍失败；`build-system` 用 maturin 的仓仍提示声明 `rust`。
- `ruff`、`pyright` 干净；改动文件 UTF-8 无 BOM、LF。

## 评论（0）
