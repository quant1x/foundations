# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""run_module —— 给 VSCode 右上角 ▶ (Code Runner) 运行按钮准备的 Python 执行器.

设计目标:
    Code Runner 默认以 ``python <当前文件>`` 的"文件方式"运行 .py; 库模块一旦
    依赖包内相对导入 (如 ``from ..base import ...``), 文件方式会把模块当顶层脚本
    执行, 触发 ``attempted relative import beyond top-level package`` 而失败。
    本工具做一层中转: 把"文件路径"换算成"模块路径", 再以 ``python -m <模块>``
    让目标以"包成员"身份执行, 相对导入即恢复正常。

工作流程:
    1. 以目标文件所在目录向上定位 pyproject.toml, 其所在目录即项目根 (包根);
       pyproject.toml 缺失时依次退回 LICENSE / .git / 文件所在目录作为项目根标记;
    2. 包名按 pyproject.toml -> git 仓库名 -> 项目目录名 逐级降级;
    3. 由"项目根 + 包名"确定模块基准目录, 再把目标文件路径换算成模块路径
       (分隔符转点号, 去 .py/__init__);
    上述 1~3 均由 mpr/base/environment.py 的项目布局推演完成 (见
    :func:`mpr.base.environment.project_layout`);
    4. 在模块基准目录下以 ``python -m <模块>`` 执行, 附加参数原样透传。

包名解析 (与项目根目录名解耦):
    - 优先读 pyproject.toml 的 ``[project].name`` (兼容 ``[tool.poetry].name``);
      该值即真实导入包名, 与仓库目录名未必一致 (如目录 source-traceable-accounting,
      包名却是 sta);
    - pyproject.toml 不存在或未声明 name 时, 输出黄色提示"配置文件不存在", 降级
      取 git 仓库名;
    - 仍不可得时降级取项目目录名。

用法 (VSCode .vscode/settings.json):
    "code-runner.executorMap": {
        "python": "labs-run-module $fullFileName"
    }
    等价命令行 (开发期 pip install -e ., 见根 CONTRIBUTING.md §5.5):
        labs-run-module <python文件> [参数...]
        python -m panshi.tool.run_module <python文件> [参数...]
    查看版本 (输出 panshi 版本号后退出):
        labs-run-module --version        # 等价 -V
    查看帮助:
        labs-run-module --help           # 等价 -h

说明:
    - 包名优先取 pyproject.toml, 缺失时逐级降级到 git 仓库名与目录名; 修改时请保持
      路径换算语义一致。
    - ``--version`` / ``-V`` 与 ``--help`` / ``-h`` 仅在作为首个参数时识别, 不会
      吞掉透传给目标的同名参数。
    - 执行一律附加 ``-X utf8`` (UTF-8 Mode), 规避 Windows 控制台中文输出乱码;
      显式指定时不依赖 PYTHONUTF8 / 系统区域设置。
"""

import os
import re
import subprocess
import sys
from typing import Tuple

# 项目根定位 / 包名推演 / 模块路径换算只在 mpr/base/environment.py 实现一份,
# 不要在本工具里另起副本
from mpr.base import environment

_GRAY = "\033[90m"
_YELLOW = "\033[33m"
_RESET = "\033[0m"

# 帮助与版本行显示的命令名, 与 [project.scripts] 登记的 console script 一致
prog = "labs-run-module"


def _info(message: str) -> None:
    """以灰色打印一行运行信息.

    :param message: 要打印的内容
    """
    print(f"{_GRAY}[run_module] {message}{_RESET}")


def _warn(message: str) -> None:
    """以黄色打印一行提示/警告.

    :param message: 要打印的内容
    """
    print(f"{_YELLOW}[run_module] {message}{_RESET}")


def _resolve_run_target(file_path: str) -> Tuple[str, str]:
    """把文件路径换算为 ``(模块路径, 模块基准目录)``.

    项目根定位 / 包名推演 / 模块路径换算全部委托 :mod:`mpr.base.environment`:
    - 以目标文件所在目录向上定位项目根, 与 Code Runner 的 cwd 无关, 因此以更外层
      聚合目录或更深子目录为工作区时同样可靠;
    - 包名按 pyproject.toml -> git 仓库名 -> 目录名 逐级降级 (降级提示经
      ``on_degrade`` 回传, 由本工具打印);
    - 模块基准目录由"项目根 + 包名"共同决定, 保证模块路径始终从顶层包的父目录算起。

    :param file_path: 目标 python 文件的路径
    :return: `(点分模块路径, python -m 的执行目录)`
    """
    file_path = os.path.normpath(file_path)
    file_dir = os.path.dirname(os.path.abspath(file_path))

    # 1 + 2. 定位项目根 (包根) 与包名, 降级提示由 _warn 输出
    project_root, package_name = environment.project_layout(file_dir, on_degrade=_warn)

    # 3. 确定模块路径基准目录 (python -m 的执行目录)
    module_root = environment.module_root(project_root, package_name)

    _info(f"工作目录: {os.getcwd()}")
    _info(f"项目根: {project_root}")
    _info(f"包名: {package_name}")
    _info(f"文件路径: {file_path}")

    # 4. 目标文件相对基准目录的路径 -> 点分模块路径
    try:
        _info(f"相对路径: {os.path.relpath(file_path, module_root)}")
    except ValueError:
        # 目标文件与基准目录不在同一驱动器 (如 Windows 跨盘): 无法可靠换算
        _warn("警告: 文件与项目根不在同一驱动器")

    module_path = environment.module_path_of(file_path, module_root)
    _info(f"模块路径: {module_path}")
    if module_path:
        _info(f"顶级包名: {module_path.split('.')[0]}")
    return module_path, module_root


def get_module_path(file_path: str) -> str:
    """把文件路径换算为模块路径 (兼容入口, 详见 :func:`_resolve_run_target`).

    :param file_path: 目标 python 文件的路径
    :return: 点分模块路径
    """
    return _resolve_run_target(file_path)[0]


def _repo_root() -> str:
    """本文件所在仓库根 (panshi/tool/ 的上两级).

    :return: 仓库根目录的绝对路径
    """
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _get_version() -> str:
    """获取 panshi 版本号.

    依次尝试: 已安装的发行版元数据 -> 仓库根 ``_version.py`` (setuptools_scm
    生成) -> ``git describe``; 均不可得返回 ``unknown``。

    :return: 版本号文本; 全部来源都取不到时为 `unknown`
    """
    try:
        from importlib.metadata import PackageNotFoundError, version
    except ImportError:  # 解释器过老 (Python < 3.8) 时跳过
        pass
    else:
        try:
            return version("panshi")
        except PackageNotFoundError:
            pass

    version_file = os.path.join(_repo_root(), "_version.py")
    try:
        with open(version_file, "r", encoding="utf-8") as handle:
            text = handle.read()
    except OSError:
        text = ""
    matched = re.search(r"""^__version__\s*=.*?["']([^"']+)["']""", text, re.MULTILINE)
    if matched:
        return matched.group(1)

    try:
        described = subprocess.check_output(
            ["git", "describe", "--tags", "--always"],
            cwd=_repo_root(),
            stderr=subprocess.DEVNULL,
        ).decode("utf-8", errors="replace").strip()
    except (OSError, subprocess.CalledProcessError):
        described = ""
    return described or "unknown"


def _usage() -> None:
    """打印命令行用法说明 (--help / -h 与无参数时的提示)."""
    _info(f"usage: {prog} [-V | -h] <python文件> [参数...]")
    _info("选项:")
    _info("  -V, --version  输出 panshi 版本号后退出")
    _info("  -h, --help     显示本帮助后退出")
    _info("说明: 把 <python文件> 换算为模块路径, 以 python -m <模块> 运行, 其余参数原样透传")


def main() -> None:
    """CLI 入口: 换算模块路径并以 python -m 运行 (由 console script labs-run-module 调用)."""
    args = sys.argv[1:]

    # --version / -V 与 --help / -h: 仅标识自身行为后退出 (须为首个参数, 避免吞掉透传参数)
    if args and args[0] in ("--version", "-V"):
        print(f"{prog} {_get_version()}")
        sys.exit(0)
    if args and args[0] in ("--help", "-h"):
        _usage()
        sys.exit(0)

    if not args:
        _usage()
        sys.exit(1)

    file_path = args[0]
    extra_args = args[1:]  # 透传给目标模块的附加参数

    # 换算模块路径与模块基准目录
    module_path, module_root = _resolve_run_target(file_path)
    if not module_path:
        _warn("❌ 无法确定模块路径")
        sys.exit(1)

    # 以模块形态执行: -X utf8 强制 UTF-8 Mode (Windows 控制台中文输出不再乱码),
    # -m 保证目标作为包成员运行、包内相对导入不越界; cwd 固定为模块基准目录,
    # 使 -m 在任意工作区位置都能解析出目标包
    cmd = [sys.executable, "-X", "utf8", "-m", module_path] + extra_args
    _info(f"执行命令: {' '.join(cmd)}")
    print(f"{_GRAY}{'-' * 50}{_RESET}")

    # subprocess 传参列表 (不经 shell): 免引号/特殊字符转义, 退出码按进程原样透传
    sys.exit(subprocess.call(cmd, cwd=module_root))


if __name__ == "__main__":
    main()
