# #123 修复[cpp]:消除 conanfile.py 的 pyright 类型误报

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-25T00:12:36+01:00 |
| 关闭 | 2026-11-25T00:35:56+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/123 |

## 正文

## 背景

`python -m pyright conanfile.py` 报 8 条错误：4 条 `Object of type "None" cannot be called`，4 条 `settings` 上不存在 `build_type` / `compiler` / `runtime`。根因是 Conan 2.34 在 `ConanFile.__init__` 里把类属性 `requires = None`、`settings = None` 替换成运行时对象，pyright 只能看到类体里的 `None` 与配方里赋的元组。`conan inspect .` 可正常加载，运行时无问题。

## 需求

在 `conanfile.py` 中把 `self.requires` / `self.settings` 先 `cast(Any, ...)` 再使用，声明的是运行时形态；不改变任何运行时行为。

## 不在本次范围

- 不调整 Conan 依赖版本与 `layout()` 的目录规则。
- 不改 `CMakePresets.json` 或 `CMakeLists.txt`。
- 不引入对 Conan 内部模块的类型依赖。

## 验收

- `python -m pyright conanfile.py` 为 0 errors。
- `conan inspect .` 的 `settings`、`requires`、`generators` 输出与改动前一致。

## 评论（0）
