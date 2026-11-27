# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""命令行入口: `labs-tool-publish`, 把一个 Python 仓库的发行版发到 PyPI。

顺序固定成八步, 每一步失败都停在这一步、不往下走:
项目根 → 项目名 → 依赖(build/twine) → 清理旧残留 → 构建 sdist+wheel → 版本查重 → 上传 → 收尾清理。
每一步开头打一行 `[n/8] 标题`, 结束打一行 `[ OK ]` / `[WARN]` / `[FAIL]` 并带该步耗时;
步骤序号固定, 因参数跳过的步骤照样占号, 便于和 README 的步骤表对照。

用法见 README.md; 关键约定:
- 项目根缺省从当前目录向上找 `pyproject.toml`, `--root` 可显式指定;
- 项目名读 `[project] name`, 构建产物名与 PyPI 名都由它来, 不看目录名;
- 子进程一律带 `PYTHONSAFEPATH=1`: 工作目录不进 `sys.path`, 仓库里的 `build/` 才不会顶替
  已安装的 `build` 包(否则 `python -m build` 报 "No module named build.__main__");
- 版本已存在 PyPI 默认拒绝(退出码 2), `--allow-existing` 才继续;
- 本工具的每一行都 flush: 子进程继承同一个标准输出, 不刷新时父进程的块缓冲会把
  `[n/8]` 表头挤到子进程输出之后, 重定向到文件时日志顺序颠倒。
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import requests

from mpr.base import console
from panshi import __version__

PYPI_URL = "https://pypi.org/pypi/{name}/json"
# build/ 也可能是别的工具的产物: 只删 setuptools 自己建的子目录, 目录本身不动
BUILD_LEAVES = ("lib", "bdist.win-amd64", "bdist.linux-x86_64", "bdist.macosx-*")
# 步骤总数固定: 日志里的 `[4/8]` 永远指清理旧残留, 与 README 的步骤表一一对应
TOTAL_STEPS = 8


class PublishError(RuntimeError):
    """发布流程中的可预期失败; 由 main 统一转成 [FAIL] 与退出码 1。"""


class VersionExists(PublishError):
    """目标版本已在 PyPI 上; 单独成类是为了给出退出码 2(与脚本口径一致)。"""


class Steps:
    """按步骤汇报进度: 每步一行表头, 过程行缩进, 结束一行结论并带耗时。

    表头与结论都从最左侧起, 形成 `[n/8]` 与 `[ OK ]` 两列, 扫一眼就能看到走到第几步;
    过程行缩进两格, 与状态行区分开。
    """

    def __init__(self, total: int = TOTAL_STEPS) -> None:
        self._total = total
        self._index = 0
        self._title = ""
        self._started = 0.0

    def begin(self, title: str) -> None:
        """开始一步: 打印 `[n/total] 标题` 并记下起始时刻

        :param title: 该步名称
        """
        self._index += 1
        self._title = title
        self._started = time.perf_counter()
        if self._index > 1:
            print()
        print(f"[{self._index}/{self._total}] {title}", flush=True)

    def detail(self, message: str) -> None:
        """打印该步名下的一行事实(路径、命令、产物、结果细节)

        :param message: 正文; 带换行时按行拆开, 每行都缩进
        """
        for line in message.splitlines() or [""]:
            print(f"  {line}", flush=True)

    def ok(self, message: str = "") -> None:
        """该步成功结束

        :param message: 结果摘要; 空串表示只看耗时
        """
        self._close(" OK ", message)

    def warn(self, message: str) -> None:
        """该步结束但没完全按预期走(参数跳过、查重不可用等), 流程继续

        :param message: 结果摘要
        """
        self._close("WARN", message)

    def fail(self, message: str) -> None:
        """该步失败, 流程到此为止

        :param message: 失败原因
        """
        head = f"第 {self._index}/{self._total} 步 {self._title}" if self._title else "发布"
        print(f"[FAIL] {head} 失败: {message} ({self._elapsed()})", flush=True)

    def _close(self, tag: str, message: str) -> None:
        """打印一行结论, 形如 `[ OK ] 删除 3 项 (0.2s)`

        :param tag: 状态标签( ` OK ` / WARN )
        :param message: 结果摘要; 空串时只留耗时
        """
        text = f"{message} " if message else ""
        print(f"[{tag}] {text}({self._elapsed()})", flush=True)

    def _elapsed(self) -> str:
        """本步已耗时, 一位小数

        :return: 形如 `1.2s` 的字符串
        """
        return f"{time.perf_counter() - self._started:.1f}s"


def note(message: str) -> None:
    """打印一行不属于任何步骤的提示(干跑收尾等)

    :param message: 正文
    """
    print(f"[INFO] {message}", flush=True)


def banner(message: str) -> None:
    """打印总结果, 与逐步日志区分开

    :param message: 正文
    """
    print()
    print(f"== {message} ==", flush=True)


def dist_hint(report: Steps, root: Path) -> None:
    """失败后指出 dist/ 的位置: 重试与排查都靠它

    :param report: 进度汇报
    :param root: 项目根目录
    """
    if (root / "dist").is_dir():
        report.detail(f"保留 {root / 'dist'} 供排查")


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
    """子进程环境: 关掉工作目录进 `sys.path`, 并固定 UTF-8 与非交互

    :return: 子进程环境变量
    """
    return {
        **os.environ,
        "PYTHONSAFEPATH": "1",
        "PYTHONIOENCODING": "utf-8",
        "TWINE_NON_INTERACTIVE": "1",
    }


def _run(report: Steps, args: list[str], cwd: Path,
         extra_env: dict[str, str] | None = None) -> int:
    """在指定目录跑一条子进程命令: 先回显命令, 输出直接继承本进程的标准流

    :param report: 进度汇报, 用于打印命令行
    :param args: 命令与参数
    :param cwd: 工作目录
    :param extra_env: 追加的环境变量
    :return: 进程退出码
    """
    shown = ["python" if arg == sys.executable else arg for arg in args]
    report.detail("$ " + " ".join(shown))
    return subprocess.run(args, cwd=cwd, env={**_env(), **(extra_env or {})}).returncode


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
    report.detail(f"安装缺失的依赖: {package}")
    if _run(report, [python, "-m", "pip", "install", "--disable-pip-version-check", package],
            Path.cwd()) == 0:
        report.detail(f"已安装: {package}")
        return
    # 系统解释器或不可写的 site-packages 会拒绝全局安装, 退到 --user
    report.detail(f"全局安装失败, 改用 --user 重试: {package}")
    if _run(report, [python, "-m", "pip", "install", "--disable-pip-version-check", "--user",
                     package], Path.cwd()) != 0:
        raise PublishError(f"依赖安装失败: {package}")
    report.detail(f"已安装(用户目录): {package}")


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
        report.warn(f"缺 {names}; 干跑不安装")
        return
    report.detail(f"缺: {names}")
    # 升级成功不等于"本来就是最新", 只报命令结果, 不替 pip 下结论
    if _run(report, [python, "-m", "pip", "install", "--disable-pip-version-check", "--upgrade",
                     "pip"], Path.cwd()) == 0:
        report.detail("pip 自升级完成")
    else:
        report.detail("pip 自升级失败, 用现有 pip 继续")
    for package, _ in missing:
        _pip_install(report, python, package)
    report.ok(f"已就绪: {names}")


# ---------------------------------------------------------------- 清理


def _rmtree(report: Steps, root: Path, path: Path) -> bool:
    """删目录并打印相对路径; 不存在则什么也不做

    :param report: 进度汇报
    :param root: 项目根目录, 用于把路径打成相对形式
    :param path: 待删除的目录
    :return: 真删掉了为真
    """
    if not path.is_dir():
        return False
    report.detail(f"删除 {path.relative_to(root).as_posix()}")
    shutil.rmtree(path, ignore_errors=True)
    return True


def clean_residuals(report: Steps, root: Path, project: str) -> int:
    """清根目录里 `<项目名>-<版本>/` 这种解包残留(只认版本段以数字开头的)。

    :param report: 进度汇报
    :param root: 项目根目录
    :param project: 项目名
    :return: 删掉的目录数
    """
    removed = 0
    for stem in artifact_stems(project):
        prefix = f"{stem}-"
        for path in root.glob(f"{stem}-*"):
            tail = path.name[len(prefix):]
            if path.is_dir() and tail[:1].isdigit() and _rmtree(report, root, path):
                removed += 1
    return removed


def clean_artifacts(report: Steps, root: Path, project: str) -> int:
    """清构建残留: dist / .eggs / *.egg-info / build 下的 setuptools 子目录, 加上解包残留。

    :param report: 进度汇报
    :param root: 项目根目录
    :param project: 项目名
    :return: 删掉的项数
    """
    removed = 0
    for name in ("dist", ".eggs"):
        if _rmtree(report, root, root / name):
            removed += 1
    for path in root.glob("*.egg-info"):
        if _rmtree(report, root, path):
            removed += 1
    for leaf in BUILD_LEAVES:
        for path in root.glob(f"build/{leaf}"):
            if _rmtree(report, root, path):
                removed += 1
    return removed + clean_residuals(report, root, project)


def clear_readonly(report: Steps, root: Path) -> int:
    """把只读位去掉: 第三方许可文本常带只读属性, setuptools 复制进 sdist 后
    在 Windows 上删除会失败(WinError 5/145)。

    :param report: 进度汇报
    :param root: 项目根目录
    :return: 处理过的文件数
    """
    count = 0
    for path in root.rglob("*"):
        if ".git" in path.parts or not path.is_file():
            continue
        count += 1
        try:
            path.chmod(path.stat().st_mode | 0o200)
        except OSError:
            continue
    return count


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
    :param root: 项目根目录, 也是 twine 的工作目录(所以传相对文件名)
    :param files: 待上传的发行物
    :param no_rich: 是否关掉进度条
    :raises PublishError: 上传失败
    """
    extra = {"TWINE_DISABLE_PROGRESS_BAR": "1"} if no_rich else {}
    code = _run(report, [python, "-m", "twine", "upload", *(path.name for path in files)],
                root, extra)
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
    """CLI 入口: 八步依次执行, 每步打印 `[n/8]` 进度与 `[ OK ]` / `[FAIL]` 结论

    :param argv: 命令行参数(不含程序名); `None` 取 `sys.argv[1:]`
    :return: 退出码 —— 0 成功, 1 流程失败, 2 版本已存在
    """
    console.utf8_stdio()
    args = build_parser().parse_args(argv)
    python = sys.executable
    report = Steps()
    started = time.perf_counter()
    root: Path | None = None
    name = ""
    # 构建一开始 dist/ 就可能留下产物, 之后的失败才值得提示它的位置
    building = False
    try:
        report.begin("项目根")
        root = resolve_root(args.root)
        report.detail(str(root / "pyproject.toml"))
        report.ok()

        report.begin("项目名")
        name = project_name(root)
        report.detail(f"[project] name: {name}")
        report.detail(f"PyPI 名: {pypi_name(name)}")
        report.ok()

        report.begin("依赖")
        ensure_deps(report, python, args.dry_run)
        if args.dry_run:
            note(f"干跑结束: 第 4-{TOTAL_STEPS} 步(清理/构建/查重/上传/收尾)未执行")
            return 0

        report.begin("清理旧残留")
        if args.skip_clean:
            report.warn("跳过 (--skip-clean)")
        else:
            report.detail("去掉只读位, 大仓库需要几秒")
            count = clear_readonly(report, root)
            report.detail(f"只读位: 处理 {count} 个文件")
            removed = clean_artifacts(report, root, name)
            report.ok(f"删除 {removed} 项" if removed else "无残留")

        building = True
        report.begin("构建 sdist + wheel")
        build(report, root, python)
        sdist, wheel, version = artifacts(root, name)
        report.detail(f"sdist: {sdist.name}")
        report.detail(f"wheel: {wheel.name}")
        report.detail(f"版本: {version}")
        report.ok()

        report.begin("版本查重")
        report.detail(f"查询 PyPI: {pypi_name(name)}")
        found = existing_version(pypi_name(name), version)
        if found is None:
            report.warn("PyPI 无响应, 跳过查重(真重复时 PyPI 会拒绝)")
        elif found and not args.allow_existing:
            raise VersionExists(f"{pypi_name(name)} {version} 已在 PyPI 上; "
                                f"确认要覆盖式重传请加 --allow-existing")
        elif found:
            report.warn(f"{version} 已存在, 因 --allow-existing 继续")
        else:
            report.ok(f"PyPI 上还没有 {version}")

        report.begin("上传到 PyPI")
        upload(report, python, root, (sdist, wheel), args.no_rich)
        report.ok(f"{pypi_name(name)} {version}")

        report.begin("收尾清理")
        if args.skip_clean:
            report.warn("跳过 (--skip-clean)")
        else:
            removed = clean_artifacts(report, root, name)
            report.ok(f"删除 {removed} 项" if removed else "无残留")

        banner(f"发布完成: {pypi_name(name)} {version} → PyPI, "
               f"总耗时 {time.perf_counter() - started:.1f}s")
        return 0
    except VersionExists as exc:
        report.fail(str(exc))
        if root is not None and building:
            dist_hint(report, root)
        return 2
    except PublishError as exc:
        report.fail(str(exc))
        if root is not None and name and not args.skip_clean:
            # 只清解包残留, dist/ 留着复现与重试
            try:
                clean_residuals(report, root, name)
            except OSError:
                pass
        if root is not None and building:
            dist_hint(report, root)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
