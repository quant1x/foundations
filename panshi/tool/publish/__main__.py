# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""命令行入口: `labs-tool-publish`, 把一个 Python 仓库的发行版发到 PyPI。

顺序固定, 每一步失败都停在这一步、不往下走:
项目根 → 项目名 → 依赖(build/twine) → 构建 sdist+wheel → 版本查重 → twine 上传 → 清理。

用法见 README.md; 关键约定:
- 项目根缺省从当前目录向上找 `pyproject.toml`, `--root` 可显式指定;
- 项目名读 `[project] name`, 构建产物名与 PyPI 名都由它来, 不看目录名;
- 子进程一律带 `PYTHONSAFEPATH=1`: 工作目录不进 `sys.path`, 仓库里的 `build/` 才不会顶替
  已安装的 `build` 包(否则 `python -m build` 报 "No module named build.__main__");
- 版本已存在 PyPI 默认拒绝(退出码 2), `--allow-existing` 才继续。
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import requests

from mpr.base import console
from panshi import __version__

PYPI_URL = "https://pypi.org/pypi/{name}/json"
# build/ 也可能是别的工具的产物: 只删 setuptools 自己建的子目录, 目录本身不动
BUILD_LEAVES = ("lib", "bdist.win-amd64", "bdist.linux-x86_64", "bdist.macosx-*")


class PublishError(RuntimeError):
    """发布流程中的可预期失败; 由 main 统一转成 [FAIL] 与退出码 1。"""


class VersionExists(PublishError):
    """目标版本已在 PyPI 上; 单独成类是为了给出退出码 2(与脚本口径一致)。"""


def _log(tag: str, message: str) -> None:
    """按固定列宽打印一行带标签的日志

    :param tag: 标签(INFO / OK / WARN / FAIL)
    :param message: 日志正文
    """
    print(f"[{tag:<4}] {message}")


def info(message: str) -> None:
    """打印一行 INFO 日志

    :param message: 日志正文
    """
    _log("INFO", message)


def ok(message: str) -> None:
    """打印一行 OK 日志

    :param message: 日志正文
    """
    _log(" OK ", message)


def warn(message: str) -> None:
    """打印一行 WARN 日志

    :param message: 日志正文
    """
    _log("WARN", message)


def fail(message: str) -> None:
    """打印一行 FAIL 日志

    :param message: 日志正文
    """
    _log("FAIL", message)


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


def _run(args: list[str], cwd: Path) -> int:
    """在指定目录跑一条子进程命令

    :param args: 命令与参数
    :param cwd: 工作目录
    :return: 进程退出码
    """
    return subprocess.run(args, cwd=cwd, env=_env()).returncode


def has_module(python: str, module: str) -> bool:
    """按 import spec 探测: 发行名与导入名不同的包(PyYAML -> yaml)才不会漏判。

    :param python: 解释器路径
    :param module: 导入名
    :return: 能导入为真
    """
    probe = ("import importlib.util, sys; "
             f"sys.exit(0 if importlib.util.find_spec('{module}') else 1)")
    return _run([python, "-c", probe], Path.cwd()) == 0


def _pip_install(python: str, package: str) -> None:
    """装一个依赖; 全局失败时退到 `--user` 再试

    :param python: 解释器路径
    :param package: 包名
    :raises PublishError: 两种方式都装不上
    """
    info(f"安装缺失的依赖: {package}")
    if _run([python, "-m", "pip", "install", "--disable-pip-version-check", package],
            Path.cwd()) == 0:
        ok(f"已安装: {package}")
        return
    # 系统解释器或不可写的 site-packages 会拒绝全局安装, 退到 --user
    warn(f"全局安装失败, 改用 --user 重试: {package}")
    if _run([python, "-m", "pip", "install", "--disable-pip-version-check", "--user", package],
            Path.cwd()) != 0:
        raise PublishError(f"依赖安装失败: {package}")
    ok(f"已安装: {package}")


def ensure_deps(python: str, dry_run: bool) -> None:
    """缺 build / twine 才动手: 先升自己的 pip, 再按需装(老 pip 解析新依赖容易出岔子)。

    :param python: 解释器路径
    :param dry_run: 干跑时只提示缺什么, 不安装
    """
    missing = [(package, module) for package, module in (("build", "build"), ("twine", "twine"))
               if not has_module(python, module)]
    if not missing:
        ok("依赖齐备: build, twine")
        return
    names = ", ".join(package for package, _ in missing)
    if dry_run:
        warn(f"缺依赖({names}); 干跑不安装")
        return
    if _run([python, "-m", "pip", "install", "--disable-pip-version-check", "--upgrade", "pip"],
            Path.cwd()) == 0:
        ok("pip 已是最新")
    else:
        warn("pip 自升级失败, 用现有 pip 继续")
    for package, _ in missing:
        _pip_install(python, package)


# ---------------------------------------------------------------- 清理


def _rmtree(path: Path) -> None:
    """删目录; 不存在则什么也不做

    :param path: 待删除的目录
    """
    if path.is_dir():
        info(f"清理: {path}")
        shutil.rmtree(path, ignore_errors=True)


def clean_residuals(root: Path, project: str) -> None:
    """清根目录里 `<项目名>-<版本>/` 这种解包残留(只认版本段以数字开头的)。

    :param root: 项目根目录
    :param project: 项目名
    """
    for stem in artifact_stems(project):
        prefix = f"{stem}-"
        for path in root.glob(f"{stem}-*"):
            tail = path.name[len(prefix):]
            if path.is_dir() and tail[:1].isdigit():
                _rmtree(path)


def clean_artifacts(root: Path, project: str) -> None:
    """清构建残留: dist / .eggs / *.egg-info / build 下的 setuptools 子目录, 加上解包残留。

    :param root: 项目根目录
    :param project: 项目名
    """
    for name in ("dist", ".eggs"):
        _rmtree(root / name)
    for path in root.glob("*.egg-info"):
        _rmtree(path)
    for leaf in BUILD_LEAVES:
        for path in root.glob(f"build/{leaf}"):
            _rmtree(path)
    clean_residuals(root, project)


def clear_readonly(root: Path) -> None:
    """把只读位去掉: 第三方许可文本常带只读属性, setuptools 复制进 sdist 后
    在 Windows 上删除会失败(WinError 5/145)。

    :param root: 项目根目录
    """
    for path in root.rglob("*"):
        if ".git" in path.parts or not path.is_file():
            continue
        try:
            path.chmod(path.stat().st_mode | 0o200)
        except OSError:
            continue


# ---------------------------------------------------------------- 构建与上传


def build(root: Path, python: str) -> None:
    """构建 sdist 与 wheel

    :param root: 项目根目录
    :param python: 解释器路径
    :raises PublishError: 构建失败
    """
    info("构建 sdist + wheel...")
    if _run([python, "-m", "build", "--sdist", "--wheel"], root) != 0:
        raise PublishError("构建失败; 详见 build 的输出")
    ok("构建完成")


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


def upload(python: str, root: Path, files: tuple[Path, ...], no_rich: bool) -> None:
    """twine 上传发行物

    :param python: 解释器路径
    :param root: 项目根目录
    :param files: 待上传的发行物
    :param no_rich: 是否关掉进度条
    :raises PublishError: 上传失败
    """
    env_extra = {"TWINE_DISABLE_PROGRESS_BAR": "1"} if no_rich else {}
    info("上传到 PyPI...")
    result = subprocess.run([python, "-m", "twine", "upload", *map(str, files)],
                            cwd=root, env={**_env(), **env_extra})
    if result.returncode != 0:
        raise PublishError(f"上传失败(退出码 {result.returncode})")
    ok("上传完成")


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
    """CLI 入口: 项目根 → 项目名 → 依赖 → 构建 → 查重 → 上传 → 清理

    :param argv: 命令行参数(不含程序名); `None` 取 `sys.argv[1:]`
    :return: 退出码 —— 0 成功, 1 流程失败, 2 版本已存在
    """
    console.utf8_stdio()
    args = build_parser().parse_args(argv)
    python = sys.executable
    root: Path | None = None
    name = ""
    try:
        root = resolve_root(args.root)
        name = project_name(root)
        ok(f"项目根: {root}")
        ok(f"解释器: {python}")
        info(f"项目名: {name}(PyPI: {pypi_name(name)})")

        ensure_deps(python, args.dry_run)
        if args.dry_run:
            warn("干跑: 跳过清理/构建/上传")
            return 0

        if args.skip_clean:
            info("跳过清理构建残留")
        else:
            clean_artifacts(root, name)
        clear_readonly(root)

        build(root, python)
        sdist, wheel, version = artifacts(root, name)
        ok(f"发行物: {sdist.name}, {wheel.name}")
        info(f"版本: {version}")

        found = existing_version(pypi_name(name), version)
        if found is None:
            warn("版本查重跳过(PyPI 无响应)")
        elif found and not args.allow_existing:
            raise VersionExists(f"{pypi_name(name)} {version} 已存在于 PyPI; "
                                f"确认要覆盖式重传请加 --allow-existing")
        elif found:
            warn(f"版本 {version} 已存在, 因 --allow-existing 继续")

        upload(python, root, (sdist, wheel), args.no_rich)

        if not args.skip_clean:
            clean_artifacts(root, name)
            ok("构建残留已清理(其它工具的构建目录未触碰)")
        return 0
    except VersionExists as exc:
        fail(f"发布失败: {exc}")
        return 2
    except PublishError as exc:
        fail(f"发布失败: {exc}")
        if root and name and not args.skip_clean:
            # 只清解包残留, dist/ 留着复现与重试
            try:
                clean_residuals(root, name)
            except OSError:
                pass
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
