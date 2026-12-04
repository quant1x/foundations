# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""命令行入口: `labs-tool-publish`, 把一个 Python 仓库的发行版发到 PyPI。

顺序固定成九步, 每一步失败都停在这一步、不往下走:
项目根 → 项目名 → 依赖(build/twine) → 清理旧残留 → 构建 sdist+wheel → 校验 sdist 内容 →
版本查重 → 上传 → 收尾清理。
快步骤一行到底(`[n/9] 标题: 结果`), 构建与上传要接子进程输出, 先打 `[n/9] 标题`、
输出跟在下面, 结束时补一行 `[ OK ] 结果`; 失败统一是 `[FAIL] 第 n/9 步 标题: 原因`.
步骤序号固定, 因参数跳过的步骤照样占号, 便于和 README 的步骤表对照。

用法见 README.md; 关键约定:
- 项目根缺省从当前目录向上找 `pyproject.toml`, `--root` 可显式指定;
- 项目名读 `[project] name`, 构建产物名与 PyPI 名都由它来, 不看目录名;
- 子进程一律带 `PYTHONSAFEPATH=1`: 工作目录不进 `sys.path`, 仓库里的 `build/` 才不会顶替
  已安装的 `build` 包(否则 `python -m build` 报 "No module named build.__main__");
- 版本已存在 PyPI 默认拒绝(退出码 2), `--allow-existing` 才继续;
- 成功与失败都清构建残留, 工作区不留 `dist/` / `*.egg-info` / `build/` 子目录;
  `--skip-clean` 才保留, 用于复现;
- 子进程的 stdout 与 stderr 直接继承控制台: 接管的代价是子进程把 stdout 当管道、
  自己改成块缓冲, 于是输出会攒成一批才出现;
- 接终端时按宽度折行(全角按两列算, 留两列余量): 写满最后一列会触发控制台的延迟折行,
  它会改用绝对光标重绘, 终端对这种回跳的处理一旦不一致, 后面的输出就被画花;
- 本工具的每一行都 flush: 输出必须即时到达终端, 攒到退出再写会撞上终端收尾的时间窗。
"""

from __future__ import annotations

import argparse
import ast
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time
import tomllib
import unicodedata
from pathlib import Path

import requests

from mpr.base import console
from panshi import __version__

PYPI_URL = "https://pypi.org/pypi/{name}/json"
# build/ 也可能是别的工具的产物: 只删 setuptools 自己建的子目录, 目录本身不动
BUILD_LEAVES = ("lib", "bdist.win-amd64", "bdist.linux-x86_64", "bdist.macosx-*")
# 步骤总数固定: 日志里的 `[4/9]` 永远指清理旧残留, 与 README 的步骤表一一对应
TOTAL_STEPS = 9

# 其它语言的源码后缀与构建清单: 每个语言一份, 后缀以点开头, 其余是构建清单文件名
RUST_SOURCES = (".rs", "Cargo.toml", "Cargo.lock", "rust-toolchain.toml")
GO_SOURCES = (".go", "go.mod", "go.sum")
CPP_SOURCES = (
    ".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp",
    "CMakeLists.txt", "CMakePresets.json", "conanfile.py", "conanfile.txt",
)
ZIG_SOURCES = (".zig", "build.zig", "build.zig.zon")
JAVA_SOURCES = (".java", "pom.xml")
KOTLIN_SOURCES = (".kt",)
CSHARP_SOURCES = (".cs",)

# 分语言清单收敛成判定用的两组集合: 以点开头的是后缀, 其余按构建清单文件名精确匹配
_FOREIGN_ITEMS = (
    RUST_SOURCES + GO_SOURCES + CPP_SOURCES + ZIG_SOURCES + JAVA_SOURCES + KOTLIN_SOURCES + CSHARP_SOURCES
)
FOREIGN_SUFFIXES = frozenset(item for item in _FOREIGN_ITEMS if item.startswith("."))
FOREIGN_MANIFESTS = frozenset(item for item in _FOREIGN_ITEMS if not item.startswith("."))

# 语言名 -> 该语言的清单: `[tool.labs-publish] languages` 的声明与逐条判定共用这一份
_LANGUAGE_SOURCES = {
    "rust": RUST_SOURCES,
    "go": GO_SOURCES,
    "c++": CPP_SOURCES,
    "zig": ZIG_SOURCES,
    "java": JAVA_SOURCES,
    "kotlin": KOTLIN_SOURCES,
    "c#": CSHARP_SOURCES,
}
# 条目 -> 语言: 判定时据此把已声明的语言整组放行
_ITEM_LANGUAGE = {
    item: language for language, items in _LANGUAGE_SOURCES.items() for item in items
}

# 扩展后端 -> 语言: 只在判定失败时用于给"要不要声明"的提示, 不自动放行
EXTENSION_BACKENDS = (
    ("maturin", "rust"),
    ("setuptools-rust", "rust"),
    ("setuptools-zig", "zig"),
    ("scikit-build-core", "c++"),
    ("scikit-build", "c++"),
    ("cmake", "c++"),
    ("pybind11", "c++"),
)


class PublishError(RuntimeError):
    """发布流程中的可预期失败; 由 main 统一转成 [FAIL] 与退出码 1。"""


class VersionExists(PublishError):
    """目标版本已在 PyPI 上; 单独成类是为了给出退出码 2(与脚本口径一致)。"""


def _cell_width(char: str) -> int:
    """一个字符占几列: 全角与宽字符占两列, 其余占一列

    :param char: 单个字符
    :return: 1 或 2
    """
    return 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1


def _limit() -> int:
    """折行宽度: 接在终端上时取终端列数减一, 重定向到文件或管道时不折

    :return: 每行最多占几列; 0 表示不折
    """
    if not sys.stdout.isatty():
        return 0
    # 留两列余量: 写满最后一列会触发控制台的延迟折行, 那时它会改用绝对光标定位
    return max(40, shutil.get_terminal_size().columns - 2)


def _wrap(text: str, limit: int) -> list[str]:
    """按显示宽度折行, 不做贪婪断词

    控制台转发超宽行时会改用"屏幕坐标 + 绝对光标"重绘, 终端对这种回跳的处理一旦与
    控制台不一致, 后面的输出就被画到别处甚至看不见; 自己先折好, 终端就只见到普通换行.

    :param text: 待折的一行
    :param limit: 每行最多占几列; 0 表示不折
    :return: 折好的若干行
    """
    if limit <= 0 or not text:
        return [text]
    lines: list[str] = []
    current = ""
    width = 0
    for char in text:
        size = _cell_width(char)
        if width + size > limit:
            lines.append(current)
            current, width = "", 0
        current += char
        width += size
    lines.append(current)
    return lines


def _emit(text: str) -> None:
    """打一行; 超过终端宽度时按显示宽度折成多行

    :param text: 正文
    """
    for part in _wrap(text, _limit()):
        print(part, flush=True)


class Steps:
    """按步骤汇报进度: 快步骤一行到底, 输出多的步骤先打表头再打结果。

    快步骤只占一行, 形如 `[n/9] 标题: 结果`; 构建与上传要接子进程输出, 先打
    `[n/9] 标题`, 输出紧随其后, 结束时补一行 `[ OK ] 结果`.
    """

    def __init__(self, total: int = TOTAL_STEPS) -> None:
        self._total = total
        self._index = 0
        self._title = ""
        self._printed = False

    def start(self, title: str) -> None:
        """登记一步, 决定这一行的形态

        :param title: 该步名称
        """
        self._index += 1
        self._title = title
        self._printed = False

    def live(self) -> None:
        """先把表头打出来: 该步后面要接子进程输出, 不能等结束才报
        """
        if self._printed:
            return
        _emit(f"[{self._index}/{self._total}] {self._title}")
        self._printed = True

    def detail(self, message: str) -> None:
        """该步名下的一行补充(命令、排查提示)

        :param message: 正文; 带换行时按行拆开, 每行都缩进
        """
        for line in message.splitlines() or [""]:
            _emit(f"  {line}")

    def ok(self, message: str = "") -> None:
        """该步结束

        :param message: 结果摘要; 空串时只留标题
        """
        if self._printed:
            _emit(f"[ OK ] {message}" if message else "[ OK ]")
            return
        text = f": {message}" if message else ""
        _emit(f"[{self._index}/{self._total}] {self._title}{text}")

    def fail(self, message: str) -> None:
        """该步失败, 流程到此为止

        :param message: 失败原因
        """
        head = f"第 {self._index}/{self._total} 步 {self._title}" if self._title else "发布"
        _emit(f"[FAIL] {head}: {message}")


def note(message: str) -> None:
    """打印一行不属于任何步骤的提示(干跑收尾等)

    :param message: 正文
    """
    _emit(f"[INFO] {message}")


def banner(message: str) -> None:
    """打印总结果, 与逐步日志区分开

    :param message: 正文
    """
    _emit(f"== {message} ==")


def drain_console() -> None:
    """退出前把最后几行交给终端

    ConPTY 是"控制台缓冲 → 异步转发 → 终端渲染"的链路, 进程退出时尚未转发完的尾部会被
    丢掉: VS Code 与 Zed 的终端实测只丢最后二十来行, Windows Terminal 直接渲染不受影响.
    停一下让转发追平; 输出被重定向到文件或管道时不需要.
    """
    if os.name != "nt" or not sys.stdout.isatty():
        return
    sys.stdout.flush()
    time.sleep(0.3)


def cleanup_on_failure(root: Path | None, project: str, skip: bool) -> None:
    """失败时也把工作区恢复干净: 构建残留一并清掉, 重试会重新构建

    :param root: 项目根; 还没解析出来时为 `None`
    :param project: 项目名; 还没读到时为空串
    :param skip: `--skip-clean` 时保留, 与正常收尾同口径
    """
    if root is None or not project or skip:
        return
    try:
        # 只读文件会让 Windows 上的删除失败, 清之前先摘掉只读位
        clear_readonly(root)
        clean_artifacts(root, project)
    except OSError:
        pass


# ---------------------------------------------------------------- 项目信息


def resolve_root(value: str) -> Path:
    """项目根: 参数优先, 否则从当前目录向上找第一个带 pyproject.toml 的目录。

    :param value: `--root` 给出的目录; 空串表示自动向上找
    :return: 项目根目录
    :raises PublishError: 指定目录没有 pyproject.toml, 或向上找不到
    """
    if value:
        root = Path(value).expanduser().resolve()
        if not (root / "pyproject.toml").is_file():
            raise PublishError(f"{root} 下没有 pyproject.toml")
        return root
    for path in (Path.cwd(), *Path.cwd().parents):
        if (path / "pyproject.toml").is_file():
            return path
    raise PublishError("当前目录及上级都没有 pyproject.toml; 用 --root 指定项目根")


def project_name(root: Path) -> str:
    """读 `[project] name` —— 产物名与 PyPI 名都从它来, 不看目录名。

    :param root: 项目根目录
    :return: 项目名
    :raises PublishError: pyproject.toml 里没有 `[project] name`
    """
    data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    name = str((data.get("project") or {}).get("name") or "").strip()
    if not name:
        raise PublishError(f"{root / 'pyproject.toml'} 里没有 [project] name")
    return name


def pypi_name(name: str) -> str:
    """PEP 503 归一: 大小写不敏感, `_` 与 `.` 都当 `-`, 连续的折算成一个。

    :param name: 项目名
    :return: 归一名
    """
    return re.sub(r"[-_.]+", "-", name).lower()


def artifact_stems(name: str) -> tuple[str, ...]:
    """构建产物用的名字前缀。

    setuptools 把项目名归一成小写下划线(`Demo_Pkg` -> `demo_pkg`), 但老版本或手写的
    pyproject 可能保留原样, 所以三种写法都试, 不能只认 `[project] name` 的字面值。

    :param name: 项目名
    :return: 依次尝试的名字前缀(去重保序)
    """
    underscored = re.sub(r"[-_.]+", "_", name).lower()
    hyphened = re.sub(r"[-_.]+", "-", name).lower()
    return tuple(dict.fromkeys((underscored, hyphened, name)))


# ---------------------------------------------------------------- 子进程与依赖


def _env() -> dict[str, str]:
    """子进程环境: 关掉工作目录进 `sys.path`, 固定 UTF-8 与非交互, 并关掉 Python 的输出缓冲

    `PYTHONUNBUFFERED` 让子进程每写一行就落到控制台: 攒在 8KB 块缓冲里等退出才写,
    那一批正好撞上终端丢弃尾部的时机.

    :return: 子进程环境变量
    """
    return {
        **os.environ,
        "PYTHONSAFEPATH": "1",
        "PYTHONIOENCODING": "utf-8",
        "PYTHONUNBUFFERED": "1",
        "TWINE_NON_INTERACTIVE": "1",
    }


def _run(report: Steps, args: list[str], cwd: Path,
         extra_env: dict[str, str] | None = None) -> int:
    """在指定目录跑一条子进程命令, 输出直接继承控制台

    不接管子进程的 stdout: 子进程的 stdout 仍是终端, 于是它按行输出、按行显示,
    不会因为"stdout 是管道不是终端"而改成块缓冲, 也不会多出一层转发.
    Python 子进程加 `-u`: 标准流缓冲为 0, 写一行落一行, 不把最后一批攒到退出.

    :param report: 进度汇报, 用于打印命令行
    :param args: 命令与参数
    :param cwd: 工作目录
    :param extra_env: 追加的环境变量
    :return: 进程退出码
    """
    argv = list(args)
    if argv and argv[0] == sys.executable:
        # 显式 -u: 子进程的 stdout/stderr 缓冲为 0, 写一行落一行
        argv = [argv[0], "-u", *argv[1:]]
    shown = ["python" if arg == sys.executable else arg for arg in argv]
    report.detail("$ " + " ".join(shown))
    code = subprocess.run(argv, cwd=cwd, env={**_env(), **(extra_env or {})},
                          bufsize=0).returncode
    # 子命令刚往同一个控制台写了东西, 回来后立刻把本进程的缓冲冲掉, 不留到退出
    sys.stdout.flush()
    return code


def has_module(python: str, module: str) -> bool:
    """按 import spec 探测: 发行名与导入名不同的包(PyYAML -> yaml)才不会漏判。

    :param python: 解释器路径
    :param module: 导入名
    :return: 能导入为真
    """
    probe = ("import importlib.util, sys; "
             f"sys.exit(0 if importlib.util.find_spec('{module}') else 1)")
    return subprocess.run([python, "-c", probe], cwd=Path.cwd(), env=_env(),
                          capture_output=True).returncode == 0


def _pip_install(report: Steps, python: str, package: str) -> None:
    """装一个依赖; 全局失败时退到 `--user` 再试

    :param report: 进度汇报
    :param python: 解释器路径
    :param package: 包名
    :raises PublishError: 两种方式都装不上
    """
    if _run(report, [python, "-m", "pip", "install", "--disable-pip-version-check", package],
            Path.cwd()) == 0:
        return
    # 系统解释器或不可写的 site-packages 会拒绝全局安装, 退到 --user
    report.detail("全局安装失败, 改用 --user 重试")
    if _run(report, [python, "-m", "pip", "install", "--disable-pip-version-check", "--user",
                     package], Path.cwd()) != 0:
        raise PublishError(f"依赖安装失败: {package}")


def ensure_deps(report: Steps, python: str, dry_run: bool) -> None:
    """缺 build / twine 才动手: 先升自己的 pip, 再按需装(老 pip 解析新依赖容易出岔子)。

    :param report: 进度汇报
    :param python: 解释器路径
    :param dry_run: 干跑时只提示缺什么, 不安装
    """
    missing = [(package, module) for package, module in (("build", "build"), ("twine", "twine"))
               if not has_module(python, module)]
    if not missing:
        report.ok("build 与 twine 都已安装")
        return
    names = ", ".join(package for package, _ in missing)
    if dry_run:
        report.ok(f"缺 {names}; 干跑不安装")
        return
    report.live()
    # 升级成功不等于"本来就是最新", 只报命令结果, 不替 pip 下结论
    if _run(report, [python, "-m", "pip", "install", "--disable-pip-version-check", "--upgrade",
                     "pip"], Path.cwd()) != 0:
        report.detail("pip 自升级失败, 用现有 pip 继续")
    for package, _ in missing:
        _pip_install(report, python, package)
    report.ok(f"已安装: {names}")


# ---------------------------------------------------------------- 清理


def _rmtree(path: Path) -> bool:
    """删目录; 不存在则什么也不做

    :param path: 待删除的目录
    :return: 真删掉了为真
    """
    if not path.is_dir():
        return False
    shutil.rmtree(path, ignore_errors=True)
    return True


def clean_residuals(root: Path, project: str) -> int:
    """清根目录里 `<项目名>-<版本>/` 这种解包残留(只认版本段以数字开头的)。

    :param root: 项目根目录
    :param project: 项目名
    :return: 删掉的目录数
    """
    removed = 0
    for stem in artifact_stems(project):
        prefix = f"{stem}-"
        for path in root.glob(f"{stem}-*"):
            tail = path.name[len(prefix):]
            if path.is_dir() and tail[:1].isdigit() and _rmtree(path):
                removed += 1
    return removed


def clean_artifacts(root: Path, project: str) -> int:
    """清构建残留: dist / .eggs / *.egg-info / build 下的 setuptools 子目录, 加上解包残留。
    清空后的 `build/` 一并删掉, 还留着别的工具产物的则不动。

    :param root: 项目根目录
    :param project: 项目名
    :return: 删掉的项数
    """
    removed = 0
    for name in ("dist", ".eggs"):
        if _rmtree(root / name):
            removed += 1
    for path in root.glob("*.egg-info"):
        if _rmtree(path):
            removed += 1
    for leaf in BUILD_LEAVES:
        for path in root.glob(f"build/{leaf}"):
            if _rmtree(path):
                removed += 1
    build_dir = root / "build"
    if build_dir.is_dir() and not any(build_dir.iterdir()) and _rmtree(build_dir):
        removed += 1
    return removed + clean_residuals(root, project)


def clear_readonly(root: Path) -> None:
    """把只读位去掉: 第三方许可文本常带只读属性, setuptools 复制进 sdist 后
    在 Windows 上删除会失败(WinError 5/145)。

    :param root: 项目根目录
    """
    for path in root.rglob("*"):
        if ".git" in path.parts:
            continue
        try:
            # 悬空符号链接的 is_file() 会跟随目标并抛 OSError(WinError 1920), 先按链接本身判掉
            if path.is_symlink() or not path.is_file():
                continue
            path.chmod(path.stat().st_mode | 0o200)
        except OSError:
            continue


# ---------------------------------------------------------------- 构建与上传


def build(report: Steps, root: Path, python: str) -> None:
    """构建 sdist 与 wheel

    :param report: 进度汇报
    :param root: 项目根目录
    :param python: 解释器路径
    :raises PublishError: 构建失败
    """
    code = _run(report, [python, "-m", "build", "--sdist", "--wheel"], root)
    if code != 0:
        raise PublishError(f"构建命令退出码 {code}; 原因见上面的 build 输出")


def artifacts(root: Path, project: str) -> tuple[Path, Path, str]:
    """从 dist/ 里认出发行物并取出这次构建的版本(sdist 与 wheel 都在才算数)。

    :param root: 项目根目录
    :param project: 项目名
    :return: `(sdist 路径, wheel 路径, 版本)`
    :raises PublishError: dist/ 里缺 sdist 或缺 wheel
    """
    dist = root / "dist"
    sdist = wheel = None
    version = ""
    for stem in artifact_stems(project):
        prefix = f"{stem}-"
        sdists = sorted(p for p in dist.glob(f"{stem}-*.tar.gz") if p.name.startswith(prefix))
        wheels = sorted(p for p in dist.glob(f"{stem}-*.whl") if p.name.startswith(prefix))
        if sdists and wheels:
            sdist, wheel = sdists[0], wheels[0]
            version = sdist.name[len(prefix):-len(".tar.gz")]
            break
    if sdist is None:
        raise PublishError(f"dist/ 里没有 {artifact_stems(project)[0]}-*.tar.gz; 无法确定版本")
    if wheel is None:
        raise PublishError("构建没有产出 wheel")
    return sdist, wheel, version


def pyproject_data(root: Path) -> dict:
    """读项目根的 pyproject.toml

    :param root: 项目根目录
    :return: 解析结果
    :raises PublishError: 读不了或 TOML 解析失败
    """
    try:
        return tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise PublishError(f"读不了 {root / 'pyproject.toml'}: {exc}") from exc


def project_languages(root: Path) -> tuple[str, ...]:
    """读 `[tool.labs-publish] languages`: 声明随 Python 发行物一起分发的其它语言源码。

    声明过的语言整组放行 (源码后缀与构建清单都不再算混入); 不声明就等于一个都不许 ——
    纯 Python 仓保持默认, 带扩展的仓按需开启。

    :param root: 项目根目录
    :return: 语言名元组; 未声明时为空元组
    :raises PublishError: 语言名不在已知清单里
    """
    section = (pyproject_data(root).get("tool") or {}).get("labs-publish") or {}
    declared = section.get("languages") or []
    if not isinstance(declared, list):
        raise PublishError("[tool.labs-publish] languages 应为语言名数组")
    languages: list[str] = []
    for name in declared:
        language = str(name).strip().lower()
        if language and language not in _LANGUAGE_SOURCES:
            raise PublishError(
                f"[tool.labs-publish] languages 里有未知语言: {language}; "
                f"可选: {', '.join(_LANGUAGE_SOURCES)}"
            )
        if language and language not in languages:
            languages.append(language)
    return tuple(languages)


def backend_hints(root: Path) -> tuple[str, ...]:
    """`[build-system] requires` 里能对上扩展后端的语言。

    只用于判定失败时的提示, 不自动放行: 后端包名不等于"这个仓真的随 sdist 分发该语言源码",
    放行与否由 `[tool.labs-publish] languages` 显式声明。

    :param root: 项目根目录
    :return: 语言名元组, 按 `EXTENSION_BACKENDS` 的顺序去重
    """
    requires = (pyproject_data(root).get("build-system") or {}).get("requires") or []
    hints: list[str] = []
    for requirement in requires:
        text = str(requirement).strip().lower()
        for backend, language in EXTENSION_BACKENDS:
            if text.startswith(backend) and language not in hints:
                hints.append(language)
    return tuple(hints)


def foreign_files(sdist: Path, allowed: tuple[str, ...] = ()) -> list[str]:
    """sdist 里属于其它语言、且所属语言未声明的文件 (相对 sdist 根的路径, 按名排序)

    Python 发行物只带 Python 源码与包数据。多语言单仓常见的成因是 sdist 由 SCM
    文件查找器生成、`MANIFEST.in` 只做了逐条排除, 于是其它语言的源码与构建清单
    一起被打进发行物。

    :param sdist: sdist 路径
    :param allowed: 已声明随包分发的语言, 这些语言的条目整组放行
    :return: 命中文件列表; 没有命中时为空列表
    :raises PublishError: 发行物读不开
    """
    try:
        with tarfile.open(sdist) as archive:
            members = [member for member in archive.getmembers() if member.isfile()]
    except (OSError, tarfile.TarError) as exc:
        raise PublishError(f"读不开发行物 {sdist.name}: {exc}") from exc
    hits = []
    for member in members:
        head, sep, rel = member.name.partition("/")
        path = Path(rel if sep else head)
        suffix = path.suffix.lower()
        if suffix in FOREIGN_SUFFIXES:
            item = suffix
        elif path.name in FOREIGN_MANIFESTS:
            item = path.name
        else:
            continue
        if _ITEM_LANGUAGE[item] in allowed:
            continue
        hits.append(path.as_posix())
    return sorted(hits)


def extension_hints(root: Path) -> tuple[str, ...]:
    """构建期会编译 C/C++ 扩展的线索。

    普通 setuptools 仓不经过 maturin / scikit-build 这类后端, `build-system` 里看不出扩展;
    线索只在构建脚本与 setuptools 配置里: `setup.py` 的 `ext_modules` / `Extension(...)`,
    或 `pyproject.toml` 的 `[tool.setuptools]` 的 `ext-modules`。

    :param root: 项目根目录
    :return: 语言名元组; 没有线索时为空元组
    """
    section = (pyproject_data(root).get("tool") or {}).get("setuptools") or {}
    if isinstance(section, dict) and section.get("ext-modules"):
        return ("c++",)
    if _setup_extensions(root / "setup.py"):
        return ("c++",)
    return ()


def _setup_extensions(script: Path) -> bool:
    """`setup.py` 是否声明了 C/C++ 扩展。

    只解析语法树, 不执行脚本; 读不了或语法不完整时按没有扩展处理 —— 文件本身有问题会在
    构建步暴露, 不该在这里抢先报错。

    :param script: `setup.py` 路径
    :return: 出现 `ext_modules` 关键字或 `Extension(...)` 调用时为真
    """
    try:
        tree = ast.parse(script.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, SyntaxError):
        return False
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if any(keyword.arg == "ext_modules" for keyword in node.keywords):
            return True
        func = node.func
        if isinstance(func, ast.Name) and func.id == "Extension":
            return True
        if isinstance(func, ast.Attribute) and func.attr == "Extension":
            return True
    return False


def check_sdist(sdist: Path, root: Path, allowed: tuple[str, ...]) -> None:
    """校验 sdist 只含 Python 源码、包数据与已声明的其它语言源码

    :param sdist: sdist 路径
    :param root: 项目根目录
    :param allowed: 已声明随包分发的语言
    :raises PublishError: 出现未声明的其它语言文件
    """
    hits = foreign_files(sdist, allowed)
    if not hits:
        return
    shown = ", ".join(hits[:10]) + (f" 等 {len(hits)} 个" if len(hits) > 10 else "")
    message = (
        f"sdist 里混入了其它语言的源码或构建清单: {shown}; Python 发行物默认只带 Python 源码与包数据, "
        "两条出路: 从 MANIFEST.in 的包含式清单里去掉这些条目, "
        "或在 pyproject.toml 的 [tool.labs-publish] languages 中声明对应语言"
    )
    hinted: list[str] = []
    for language in (*backend_hints(root), *extension_hints(root)):
        if language not in allowed and language not in hinted:
            hinted.append(language)
    if hinted:
        message += (
            f"; 本仓的构建方式会编译 {'/'.join(hinted)} 扩展"
            " (setup.py 的 ext_modules 或 build-system 里的扩展后端), "
            "若确实随 sdist 分发这些源码请在 languages 中声明"
        )
    raise PublishError(message)


def existing_version(name: str, version: str) -> bool | None:
    """PyPI 上是否已有这个版本。

    404(发行版还没建)算"没有"; 网络不通/其它状态返回 None, 由调用方提示后继续 ——
    查重失败不该挡住发布, 真正重复时 PyPI 自己也会拒。

    :param name: PyPI 归一名
    :param version: 版本
    :return: 已存在为真、不存在为假、查不到为 `None`
    """
    try:
        response = requests.get(PYPI_URL.format(name=name), timeout=5)
    except requests.RequestException:
        return None
    if response.status_code == 404:
        return False
    if response.status_code != 200:
        return None
    try:
        return version in (response.json().get("releases") or {})
    except ValueError:
        return None


def upload(report: Steps, python: str, root: Path, files: tuple[Path, ...],
           no_rich: bool) -> None:
    """twine 上传发行物

    :param report: 进度汇报
    :param python: 解释器路径
    :param root: 项目根目录, 也是 twine 的工作目录
    :param files: 待上传的发行物, 都位于 `root` 之下(通常是 `dist/`)
    :param no_rich: 是否关掉进度条
    :raises PublishError: 上传失败
    """
    extra = {"TWINE_DISABLE_PROGRESS_BAR": "1"} if no_rich else {}
    names = [path.relative_to(root).as_posix() for path in files]
    code = _run(report, [python, "-m", "twine", "upload", *names], root, extra)
    if code != 0:
        raise PublishError(f"twine upload 退出码 {code}; 原因见上面的 twine 输出")


# ---------------------------------------------------------------- 命令行


def build_parser() -> argparse.ArgumentParser:
    """构建命令行解析器

    :return: 解析器
    """
    parser = argparse.ArgumentParser(
        prog="labs-tool-publish",
        description="把当前仓库的 Python 发行版发到 PyPI(sdist + wheel)")
    parser.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--root", default="", help="项目根; 缺省从当前目录向上找 pyproject.toml")
    parser.add_argument("--skip-clean", action="store_true",
                        help="不清理构建残留(保留 dist/ 与 <项目名>-<版本>/ 目录)")
    parser.add_argument("--no-rich", action="store_true", help="关掉 twine 进度条")
    parser.add_argument("--allow-existing", action="store_true",
                        help="版本已存在 PyPI 时仍继续上传")
    parser.add_argument("--dry-run", action="store_true",
                        help="只解析项目根与项目名, 不装依赖、不构建、不上传")
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI 入口: 九步依次执行, 每步一行进度, 失败停在该步

    :param argv: 命令行参数(不含程序名); `None` 取 `sys.argv[1:]`
    :return: 退出码 —— 0 成功, 1 流程失败, 2 版本已存在
    """
    console.utf8_stdio()
    args = build_parser().parse_args(argv)
    python = sys.executable
    report = Steps()
    root: Path | None = None
    name = ""
    try:
        report.start("项目根")
        root = resolve_root(args.root)
        report.ok(str(root / "pyproject.toml"))

        report.start("项目名")
        name = project_name(root)
        report.ok(f"{name} (PyPI: {pypi_name(name)})")

        report.start("依赖")
        ensure_deps(report, python, args.dry_run)
        if args.dry_run:
            note(f"干跑结束: 第 4-{TOTAL_STEPS} 步未执行")
            return 0

        report.start("清理旧残留")
        if args.skip_clean:
            report.ok("跳过 (--skip-clean)")
        else:
            clear_readonly(root)
            removed = clean_artifacts(root, name)
            report.ok(f"删除 {removed} 项" if removed else "无残留")

        report.start("构建 sdist + wheel")
        report.live()
        build(report, root, python)
        sdist, wheel, version = artifacts(root, name)
        report.ok(f"{sdist.name}, {wheel.name}")

        report.start("校验 sdist 内容")
        declared = project_languages(root)
        check_sdist(sdist, root, declared)
        if declared:
            report.ok(f"额外放行声明的 {'、'.join(declared)} 源码")
        else:
            report.ok("只有 Python 源码与包数据")

        report.start("版本查重")
        found = existing_version(pypi_name(name), version)
        if found is None:
            report.ok("PyPI 无响应, 跳过查重")
        elif found and not args.allow_existing:
            raise VersionExists(f"{pypi_name(name)} {version} 已在 PyPI 上; "
                                f"确认要覆盖式重传请加 --allow-existing")
        elif found:
            report.ok(f"{version} 已存在, 因 --allow-existing 继续")
        else:
            report.ok(f"PyPI 上还没有 {version}")

        report.start("上传到 PyPI")
        report.live()
        upload(report, python, root, (sdist, wheel), args.no_rich)
        report.ok(f"{pypi_name(name)} {version}")

        report.start("收尾清理")
        if args.skip_clean:
            report.ok("跳过 (--skip-clean)")
        else:
            removed = clean_artifacts(root, name)
            report.ok(f"删除 {removed} 项" if removed else "无残留")

        banner(f"发布完成: {pypi_name(name)} {version} → PyPI")
        return 0
    except VersionExists as exc:
        report.fail(str(exc))
        cleanup_on_failure(root, name, args.skip_clean)
        return 2
    except PublishError as exc:
        report.fail(str(exc))
        cleanup_on_failure(root, name, args.skip_clean)
        return 1
    finally:
        # 无论成败, 都等终端把最后几行渲染完再退出
        drain_console()


if __name__ == "__main__":
    raise SystemExit(main())
