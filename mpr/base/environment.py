# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""
进程运行环境 (environment) 工具模块.

职责范围: 当前进程的运行上下文 —— 入口应用定位 (app_entry)、项目布局推演
(find_project_root / project_name / module_path_of 等, 供 panshi/tool/run_module.py 共用)、当前用户 (getuser)、环境变量读取 (env) 与项目级 .env 配置
(read_dotenv).

边界约定:
- 文件系统操作 (目录/主目录/展开 ~ 等) 归 base/filesystem.py;
- OS/CRT 平台差异的收敛层 (线程安全时间/内存对齐/休眠等) 在 C++ 侧
  base/platform.{h,cpp}, Python 无对应物, 本模块不做平台能力收敛.
"""

import functools
import os
import re
import sys
from typing import Callable, Tuple
from . import filesystem

def _runpy_module_name() -> str:
    """还原 `-m` 模块名: 在 `python -m pkg.mod` 形态下取被执行模块的全名(点分)

    为什么需要调用栈溯源: `-m` 启动时 CPython 把 `sys.argv` 置为 `['-m', ...业务参数]`(模块名被吃掉), 而 runpy 要到模块体执行之前才回填 `sys.argv[0]` 与 `__main__.__spec__`。因此凡在 import 期取入口(典型: 父包 `__init__.py` 里配置日志)的代码, 两个标准来源都还不可用 —— 实测 import 期 `sys.argv == ['-m']`、`__main__.__spec__ is None`, 只剩 runpy 调用栈里的 `mod_name` 局部变量可用。

    :return: 模块全名(如 `panshi.tool.run_module`); 非 `-m` 形态或实现不可探知时为空串, 由调用方降级
    """
    try:
        frame = sys._getframe(1)
        while frame is not None:
            # 只认 runpy 自身的帧: 按 __name__ 判定, 不依赖具体函数名
            if frame.f_globals.get('__name__') == 'runpy':
                name = frame.f_locals.get('mod_name')
                if isinstance(name, str) and name:
                    return name
            frame = frame.f_back
    except (AttributeError, ValueError):
        # 无框架对象 / 帧已失效: 静默降级, 入口定位不应因探测失败而抛错
        pass
    return ''


def _module_dir(mod_name: str, default: str) -> str:
    """取模块目录: 取模块全名对应的源码目录

    优先读已加载模块的 `__file__`(import 期目标模块可能已在 `sys.modules`), 其次 `find_spec`; 内建 / 冻结模块无源码路径, 一律回落 `default`。

    :param mod_name: 模块全名(点分)
    :param default: 源码目录取不到时的兜底目录
    :return: 源码目录的绝对路径
    """
    try:
        module = sys.modules.get(mod_name)
        origin = getattr(module, '__file__', '') or ''
        if not origin:
            import importlib.util
            spec = importlib.util.find_spec(mod_name)
            origin = getattr(spec, 'origin', '') or ''
        if origin and origin not in ('built-in', 'frozen'):
            return os.path.dirname(os.path.abspath(origin))
    except Exception:
        pass
    return default


# ============ 项目布局推演 (供 panshi/tool/run_module.py 共用) ============
#
# 入口不明 (python -c / stdin / -m 栈探测落空) 时, 应用名仍可从"所在项目"推演;
# panshi/tool/run_module.py 亦用同一套逻辑把"文件路径"换算成"模块路径"。两处语义必须
# 一致 (定位项目根 -> 降级取包名), 故只在 base/environment.py 实现一份, 供双方
# 共用 —— 任何一侧都不得另起副本。

# 项目根标记 (按此顺序定位, 第一个命中的目录即项目根)
PROJECT_MARKERS = ('pyproject.toml', 'LICENSE', '.git')
# 向上查找项目根标记的最大层数 (防 start_dir 在深层目录时一路扫到文件系统根)
MAX_UP_LEVELS = 10


@functools.lru_cache(maxsize=None)  # 进程内项目布局不变: 磁盘判定/git 子进程对每个目录只做一次
def find_upward(start_dir: str, marker: str) -> str:
    """向上定位: 从 `start_dir` 起向上找 `marker`(文件或目录) 所在目录

    最多向上 `MAX_UP_LEVELS` 层, 防深层起点一路扫到文件系统根。

    :param start_dir: 查找起点目录
    :param marker: 标记名, 文件或目录均可
    :return: 命中目录的绝对路径; 未找到时为空串
    """
    current = os.path.abspath(start_dir)
    for _ in range(MAX_UP_LEVELS):
        if os.path.exists(os.path.join(current, marker)):
            return current
        parent = os.path.dirname(current)
        if parent == current:  # 已到文件系统根
            break
        current = parent
    return ''


@functools.lru_cache(maxsize=None)
def find_project_root(start_dir: str) -> str:
    """定位项目根: 从 `start_dir` 向上按标记定位项目根

    标记优先级为 `pyproject.toml` -> `LICENSE` -> `.git`。

    :param start_dir: 查找起点目录
    :return: 项目根目录; 三个标记全未命中时为空串
    """
    for marker in PROJECT_MARKERS:
        root = find_upward(start_dir, marker)
        if root:
            return root
    return ''


def locate_project_root(start_dir: str) -> str:
    """定位项目根(必需): 同 `find_project_root`, 但保证给出确定的目录

    :param start_dir: 查找起点目录
    :return: 项目根目录; 标记全未命中时退回 `start_dir` 自身的绝对路径
    """
    return find_project_root(start_dir) or os.path.abspath(start_dir)


def _degrade(on_degrade: Callable[[str], None] | None, message: str) -> None:
    """告知降级: 把降级原因交给调用方注入的回调

    库自身不产生输出, 打印还是记日志由调用方决定。

    :param on_degrade: 回调; 传 `None` 表示不需要告知
    :param message: 降级原因
    """
    if on_degrade is not None:
        on_degrade(message)


@functools.lru_cache(maxsize=None)
def read_project_name(project_root: str) -> str:
    """读项目名: 读项目根 `pyproject.toml` 声明的包名

    取 `[project].name`, 兼容 `[tool.poetry].name`。优先标准库 `tomllib`(3.11+); 解释器较老或解析失败时退回逐行扫描, 只认这两段内的 `name` 键。

    :param project_root: 项目根目录
    :return: 声明的包名; 文件不存在或未声明时为空串
    """
    path = os.path.join(project_root, 'pyproject.toml')
    try:
        with open(path, 'rb') as handle:
            text = handle.read().decode('utf-8', errors='replace')
    except OSError:
        return ''

    try:
        import tomllib  # Python 3.11+ 标准库
        data = tomllib.loads(text)
        for keys in (('project',), ('tool', 'poetry')):
            node = data
            for key in keys:
                node = node.get(key) if isinstance(node, dict) else None
                if node is None:
                    break
            name = node.get('name') if isinstance(node, dict) else None
            if isinstance(name, str) and name.strip():
                return name.strip()
        return ''
    except Exception:
        # 无 tomllib / TOML 非法: 退回逐行扫描
        pass

    section = ''
    for line in text.splitlines():
        line = line.split('#', 1)[0].strip()
        if not line:
            continue
        if line.startswith('[') and line.endswith(']'):
            section = line[1:-1].strip()
            continue
        if section in ('project', 'tool.poetry'):
            matched = re.match(r"""name\s*=\s*["']([^"']+)["']""", line)
            if matched and matched.group(1).strip():
                return matched.group(1).strip()
    return ''


@functools.lru_cache(maxsize=None)  # 该调用会 fork git 子进程, 缓存收益最大
def git_repo_name(start_dir: str) -> str:
    """取仓库名: 取 `start_dir` 所属 git 仓库的名字

    先取仓库根目录名, 取不到再取 `origin` 远端仓库名(去掉 `.git` 后缀)。

    :param start_dir: 查找起点目录
    :return: 仓库名; 无 git / 非仓库 / 调用失败时为空串
    """
    try:
        import subprocess
        top = subprocess.check_output(
            ['git', 'rev-parse', '--show-toplevel'],
            cwd=start_dir,
            stderr=subprocess.DEVNULL,
        ).decode('utf-8', errors='replace').strip()
    except Exception:
        # 无 git / 非仓库 / 调用失败: 静默降级, 入口定位不应因此抛错
        return ''
    if top:
        return os.path.basename(os.path.normpath(top))
    try:
        url = subprocess.check_output(
            ['git', 'remote', 'get-url', 'origin'],
            cwd=start_dir,
            stderr=subprocess.DEVNULL,
        ).decode('utf-8', errors='replace').strip()
    except Exception:
        return ''
    name = os.path.basename(url.rstrip('/'))
    if name.endswith('.git'):
        name = name[:-4]
    return name


def project_package_name(
    project_root: str,
    *,
    on_degrade: Callable[[str], None] | None = None,
) -> str:
    """推演包名: 由项目根推演包名, 逐级降级

    降级链为 `pyproject.toml` 声明的包名 -> git 仓库名 -> 项目根目录名。包名与项目根目录名可以不一致(如目录 `source-traceable-accounting`, 包名 `sta`), 故以声明为准; 逐级降级时经 `on_degrade` 告知调用方。

    :param project_root: 项目根目录
    :param on_degrade: 降级回调; 传 `None` 表示不需要告知
    :return: 推演出的包名
    """
    name = read_project_name(project_root)
    if not name:
        _degrade(on_degrade, f'配置文件不存在 (pyproject.toml 未找到或未声明 name), 降级使用 git 仓库名 [{project_root}]')
        name = git_repo_name(project_root)
    if not name:
        _degrade(on_degrade, f'未检测到 git 仓库名, 降级使用项目目录名 [{project_root}]')
        name = os.path.basename(os.path.normpath(project_root))
    return name


def project_name(
    start_dir: str,
    *,
    default: str = 'app',
    on_degrade: Callable[[str], None] | None = None,
) -> str:
    """推演项目名: 从 `start_dir` 逐级降级取项目(应用)名, 全程不要求宿主配合

    降级链: 向上定位项目根 -> 由项目根定名 -> 都不成立时退回 `default`。

    :param start_dir: 查找起点目录
    :param default: 空目录 / 系统根目录时的兜底名
    :param on_degrade: 降级回调; 传 `None` 表示不需要告知
    :return: 推演出的项目名
    """
    root = find_project_root(start_dir)
    if not root:
        _degrade(on_degrade, f'未定位到项目根 (无 {" / ".join(PROJECT_MARKERS)}), 退回默认名 [{default}]')
        return default
    return project_package_name(root, on_degrade=on_degrade)


def project_layout(
    start_dir: str,
    *,
    on_degrade: Callable[[str], None] | None = None,
) -> Tuple[str, str]:
    """取布局: 一次给出 `(项目根, 包名)`

    :param start_dir: 查找起点目录
    :param on_degrade: 降级回调; 传 `None` 表示不需要告知
    :return: `(项目根, 包名)`; 项目根标记全未命中时项目根退回 `start_dir` 自身
    """
    root = locate_project_root(start_dir)
    return root, project_package_name(root, on_degrade=on_degrade)


def module_root(project_root: str, package_name: str) -> str:
    """定模块基准: 给出运行 `python -m` 时所在的目录

    项目根下有与包名同名的包目录(常规布局)时基准为项目根; 项目根目录名本身就是包名(单一顶层包)时基准为其上级; 其余情况退化为项目根。

    :param project_root: 项目根目录
    :param package_name: 包名
    :return: 模块路径基准目录
    """
    project_root = os.path.normpath(project_root)
    if os.path.isdir(os.path.join(project_root, package_name)):
        return project_root
    if os.path.basename(project_root) == package_name:
        return os.path.dirname(project_root)
    return project_root


def module_path_of(file_path: str, module_root: str) -> str:
    """算模块路径: 把文件路径换算成相对基准目录的点分模块路径

    去掉 `.py` 后缀、目录分隔符转点号; 包目录的 `__init__.py` 即包自身, 剥掉尾部 `.__init__`; 跨驱动器(Windows)无法 relpath 时退为文件名主干。

    :param file_path: 源文件路径
    :param module_root: 模块路径基准目录
    :return: 点分模块路径
    """
    try:
        rel_path = os.path.relpath(os.path.abspath(file_path), module_root)
    except ValueError:
        rel_path = os.path.basename(file_path)
    if rel_path.endswith('.py'):
        rel_path = rel_path[:-3]
    module_path = rel_path.replace('\\', '.').replace('/', '.')
    if module_path.endswith('.__init__'):
        module_path = module_path[: -len('.__init__')]
    return module_path.lstrip('.')


def app_entry() -> Tuple[str, str, str]:
    """取入口: 给出当前应用的目录、文件名与扩展名

    入口解析规则:
        - 常规脚本 / `python -m` / 打包可执行: `sys.argv[0]` 即入口文件, 取其绝对路径的目录、文件名与扩展名;
        - `python -m` 的 import 期(`argv[0] == '-m'`, 模块名不在 argv 里): 从 runpy 调用栈还原模块全名, 见 `_runpy_module_name`;
        - 入口为 `__main__.py`: 从 `__main__.__spec__` 还原真实模块名(`argv[1]` 是业务参数, 不能当模块名);
        - 无入口文件(`python -c` / 管道 / 空 argv), 以及 `-m` 栈探测落空: 按项目布局推演项目名。

    全程只做进程内推导, 既不读环境变量也不要求调用方传参: 入口名是应用自身属性, 进程级变量在同一进程多个项目共用本库时会互相覆盖。

    :return: `(目录路径, 文件名, 扩展名)`; 文件名在模块形态下是点分模块全名, 脚本形态下是文件名主干
    """
    entry = sys.argv[0] if sys.argv else ''

    # 无入口脚本: 空 argv / python -c / python - / 管道 stdin / 交互式, argv[0]
    # 为空串、'-c'、'-' 等, 一律以 '-' 开头或为空 (入口文件不可能以 '-' 开头)
    if not entry or entry.startswith('-'):
        cwd = os.getcwd()
        # 2. -m 形态的 import 期: 模块名只能从 runpy 栈还原
        if entry == '-m':
            mod_name = _runpy_module_name()
            if mod_name:
                return _module_dir(mod_name, cwd), mod_name, '.py'
        # 4. 入口不可知: 退到"所在项目"推演 (包名 -> 仓库名 -> 目录名 -> 'app')
        return cwd, project_name(cwd), '.py'

    app_path = os.path.abspath(entry)
    dir_path, full_filename = os.path.split(app_path)
    filename, ext = os.path.splitext(full_filename)

    # 入口文件名为 __main__.py 时 (python -m pkg / 直接运行), 还原真实应用名
    if filename == '__main__':
        main = sys.modules.get('__main__')
        spec = getattr(main, '__spec__', None)
        spec_name = getattr(spec, 'name', '') if spec else ''
        parts = [p for p in spec_name.split('.') if p and p != '__main__']
        if parts:
            filename = '.'.join(parts)
        else:
            # 直接运行 __main__.py 且无 __spec__: 按所在项目的布局推演
            filename = project_name(dir_path)

    return dir_path, filename, ext


def getuser() -> str:
    """取用户名: 从主目录路径的末段取当前用户名

    :return: 用户名; 主目录路径没有末段时为空串
    """
    home_dir = filesystem.homedir()
    _, username = os.path.split(home_dir)
    return username

from .dotenv import env, get_os_env, read_dotenv  # noqa: E402,F401 —— 重新导出, 既有调用方不必改
