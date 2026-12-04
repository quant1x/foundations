# #49 fix[python]:清理 panshi 下 mpr 的类型检查错误

| 属性 | 值 |
| --- | --- |
| 状态 | closed |
| 标签 | kind/缺陷 / status/已完成 |
| 指派 | — |
| 截止 | — |
| 里程碑 | — |
| 创建 | 2026-11-08T01:24:03+01:00 |
| 关闭 | 2026-11-08T15:17:49+01:00 |
| 链接 | https://codeberg.org/quant1x/foundations/issues/49 |

## 正文

`pyright panshi/` 此前 33 处诊断 (32 error + 1 warning), 集中在 panshi/mpr 的存量代码。逐条列出处理方式, 其中三处是真实缺陷而非纯类型标注问题。

## 真实缺陷

- `mpr/types.py`: `from . import strings` 指向不存在的模块, 整个 types.py 无法 import (实测 ImportError); `get_field_names` 依赖的 `to_snake_case` 在本仓从未落地, 就地补上该转换;
- `mpr/base/filesystem.py`: `homedir()` 声明返回 str 却漏了 docstring 承诺的「系统临时目录」兜底, 取不到任何 home 时返回 None;
- `mpr/base/version.py`: 轻量标签没有 tag 对象, 取打标人时未判空。

## 类型标注

- `cache.py`: 两处 `date: str = None` 改 `str | None`; `to_dict()` 的 Hashable 键按列名为字符串 cast;
- `config.py`: `DictToClass.to_object` 动态建类, 标注为 `dict[str, Any] -> Any`;
- `exchange.py`: 三处 `base_date: str = None`; 删掉 `isinstance(idx, np.ndarray)` / `hasattr(idx, "__iter__")` 死分支 (searchsorted 对标量入参返回标量下标), 顺带去掉 numpy 依赖;
- 绘图: `plt.Line2D` 改从 `matplotlib.lines` 导入; `plt.legend(loc=...)` 改走 `plt.gca().legend`; `Axes.patch` 不在 stub 里, 改用 `set_facecolor("none")`; `fill_between` 传 ndarray;
- `mpr/base/__init__.py`: `__all__` 由 `_api.EXPORTS` 动态生成, 关掉 reportUnsupportedDunderAll;
- `mpr/core/test-snapshot-premarket.py`: akshare 属可选依赖 [full], 手工探针脚本按行忽略 reportMissingImports。

## 验收

- `python -m pyright panshi/` → 0 errors, 0 warnings;
- `python -m ruff check panshi/` 通过; 改动文件 compileall 通过, 相关模块 import 冒烟通过。

## 评论（0）
