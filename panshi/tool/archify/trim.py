# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""archify 裁剪构建 —— 从上游仓库拉取源码, 按保留清单裁成独立架构图 CLI.

构建配方: 锁定上游 commit 与归档 sha256 → 按 :data:`KEEP_PATHS` 原样抽取渲染资源与
许可证文件 → 放入本仓自有的薄 Node 入口、包元数据与上游来源记录 → 输出到独立目录.
不修改任何上游文件, 不把上游源码提交进本仓; 离线构建用 ``--source`` 指定本地源码目录
或已下载的归档.

只保留 ``render architecture`` 所需资源: ``renderers/architecture`` 与
``renderers/shared``、``assets``、``locales``、``brand-marks``、修复链依赖的
``explainer`` / ``scripts/check-render-output.mjs`` / ``story/vendor/html-parser.mjs``, 以及
``LICENSE`` / ``LICENSE-MIT`` / ``NOTICE`` / ``THIRD_PARTY_NOTICES.md``
(运行期声明模块会在导入时读取这四份文件). 完整技能目录里的其它子命令、
``modules/code-analysis``、示例与文档不进入产物.

产物许可证随上游为 Apache-2.0, 本模块自身随 panshi 以 MIT 授权.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import shutil
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Mapping, Sequence

from mpr.base import console
from panshi import __version__

UPSTREAM_REPOSITORY = "https://github.com/tt-a1i/archify"
"""上游 archify 仓库地址."""

UPSTREAM_VERSION = "3.3.5"
"""锁定的上游版本; 与上游 package.json 的 version 比对."""

UPSTREAM_COMMIT = "9045d28304f325409b5170198633bb653fc203b9"
"""锁定的上游 commit (v3.3.5 标签所指提交)."""

UPSTREAM_ARCHIVE_SHA256 = "f9174bd4d2555aa587f2625fb1462b1b6ea2bc816ae00b08004306a9cd938e80"
"""上游 GitHub 归档 tarball 的 sha256, 下载与缓存命中时校验."""

UPSTREAM_ARCHIVE_URL = f"https://codeload.github.com/tt-a1i/archify/tar.gz/{UPSTREAM_COMMIT}"
"""与锁定 commit 对应的归档下载地址."""

KEEP_PATHS: tuple[str, ...] = (
    "renderers/architecture",
    "renderers/shared",
    "assets",
    "locales",
    "brand-marks",
    "explainer",
    "scripts/check-render-output.mjs",
    "story/vendor/html-parser.mjs",
)
"""从上游 ``archify/`` 原样保留的目录或单文件.

``explainer`` 与 ``scripts/check-render-output.mjs`` 是架构渲染器修复链的静态依赖
(``architecture-repairs.mjs`` → ``scripts/check-render-output.mjs`` →
``explainer/check.mjs``), 不能省; ``story/vendor/html-parser.mjs`` 由
``explainer/page-bundle.mjs`` 引用.
"""

LICENSE_FILES: tuple[str, ...] = (
    "LICENSE",
    "LICENSE-MIT",
    "NOTICE",
    "THIRD_PARTY_NOTICES.md",
)
"""必须随产物分发的上游许可证与声明文件 (渲染器运行期会读取)."""

REQUIRED_FILES: tuple[str, ...] = (
    "package.json",
    "renderers/architecture/render-architecture.mjs",
    "renderers/shared/cli.mjs",
    "renderers/shared/software-notices.mjs",
    "renderers/shared/generated-validators.mjs",
    "scripts/check-render-output.mjs",
    "story/vendor/html-parser.mjs",
    "assets/template.html",
    "locales/manifest.json",
    *LICENSE_FILES,
)
"""裁剪后缺一不可的文件; 上游结构变化时在此报缺口."""

PROG = "labs-archify-trim"
DEFAULT_OUT = Path("temp") / "panshi" / "tool" / "archify" / "dist"
"""缺省产物目录, 位于仓库 temp/ 垃圾站下."""

LAUNCHER_SOURCE = Path(__file__).with_name("launcher.mjs")
"""随包分发的薄 JS 入口模板."""

PACKAGE_NAME = "archify-architecture"
"""产物 package.json 的 name."""

USER_AGENT = "panshi-archify-trim"
"""下载上游归档时的 User-Agent."""

_DOWNLOAD_TIMEOUT_SECONDS = 120
_PACKAGE_ENTRY = "package.json"


class TrimError(RuntimeError):
    """上游读取、校验、裁剪或写出失败."""


@dataclass(frozen=True)
class BuildResult:
    """一次裁剪构建的结果摘要."""

    out: Path
    files: int
    bytes: int
    upstream_version: str


def _is_wanted(rel: str) -> bool:
    """判断上游相对路径是否属于保留集.

    :param rel: 相对上游 ``archify/`` 根的 POSIX 路径
    :return: 属于保留目录、许可证文件或 package.json 时为真
    """
    if rel == _PACKAGE_ENTRY or rel in LICENSE_FILES:
        return True
    return any(rel == keep or rel.startswith(f"{keep}/") for keep in KEEP_PATHS)


def _skill_root(path: Path) -> Path:
    """从本地源码路径定位上游 ``archify/`` 目录.

    :param path: 仓库根（含 ``archify/`` 子目录）或解压后的技能目录本身
    :return: 上游 ``archify/`` 目录
    :raises TrimError: 两种布局都不存在
    """
    if (path / "archify" / _PACKAGE_ENTRY).is_file():
        return path / "archify"
    if (path / _PACKAGE_ENTRY).is_file():
        return path
    raise TrimError(f"本地源码缺少 archify/package.json 或 package.json: {path}")


def _read_directory_source(root: Path) -> dict[str, bytes]:
    """从上游源码目录按保留清单读取文件.

    :param root: 上游 ``archify/`` 目录
    :return: 相对路径到文件字节的映射
    """
    files: dict[str, bytes] = {}
    for item in sorted(root.rglob("*")):
        if not item.is_file():
            continue
        rel = item.relative_to(root).as_posix()
        if _is_wanted(rel):
            files[rel] = item.read_bytes()
    return files


def _archive_prefix(names: Sequence[str]) -> str:
    """找出上游归档中 ``archify/`` 的路径前缀.

    :param names: 归档内全部成员路径
    :return: 前缀（以 ``/`` 结尾）, 归档根直接是技能目录时为空串
    :raises TrimError: 找不到 ``package.json``
    """
    if _PACKAGE_ENTRY in names:
        return ""
    candidates = [name for name in names if name.endswith(f"/{_PACKAGE_ENTRY}")]
    archify_candidates = [
        name for name in candidates
        if PurePosixPath(name).parent.name == "archify"
    ]
    if not archify_candidates:
        raise TrimError("上游归档缺少 archify/package.json")
    chosen = sorted(archify_candidates, key=lambda name: (name.count("/"), len(name)))[0]
    return chosen[: -len(_PACKAGE_ENTRY)]


def _read_archive_source(payload: bytes) -> dict[str, bytes]:
    """从上游归档 tarball 按保留清单读取文件.

    :param payload: tar.gz 归档字节
    :return: 相对路径到文件字节的映射
    :raises TrimError: 归档损坏、成员路径不安全或缺少 ``archify/package.json``
    """
    try:
        archive = tarfile.open(fileobj=io.BytesIO(payload), mode="r:gz")
    except (tarfile.TarError, OSError) as error:
        raise TrimError(f"上游归档不是有效的 tar.gz: {error}") from error
    with archive:
        members = archive.getmembers()
        for member in members:
            name = PurePosixPath(member.name)
            if name.is_absolute() or ".." in name.parts:
                raise TrimError(f"上游归档包含不安全路径: {member.name}")
        prefix = _archive_prefix([member.name for member in members if member.isfile()])
        files: dict[str, bytes] = {}
        for member in members:
            if not member.isfile() or not member.name.startswith(prefix):
                continue
            rel = member.name[len(prefix):]
            if not _is_wanted(rel):
                continue
            stream = archive.extractfile(member)
            assert stream is not None
            files[rel] = stream.read()
    return files


def _archive_cache_path(cache_dir: Path) -> Path:
    """计算上游归档缓存文件路径.

    :param cache_dir: 缓存目录
    :return: 按锁定 commit 命名的归档路径
    """
    return cache_dir / f"archify-{UPSTREAM_COMMIT}.tar.gz"


def _download_archive(archive_path: Path) -> bytes:
    """下载上游归档并校验 sha256, 写入缓存.

    :param archive_path: 缓存文件路径
    :return: 校验通过的归档字节
    :raises TrimError: 下载失败或 sha256 与锁定值不符
    """
    request = urllib.request.Request(UPSTREAM_ARCHIVE_URL, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=_DOWNLOAD_TIMEOUT_SECONDS) as response:
            payload = response.read()
    except (urllib.error.URLError, OSError) as error:
        raise TrimError(
            f"下载上游归档失败: {UPSTREAM_ARCHIVE_URL} ({error}); 离线构建可用 --source 指定本地源码目录或归档"
        ) from error
    digest = hashlib.sha256(payload).hexdigest()
    if digest != UPSTREAM_ARCHIVE_SHA256:
        raise TrimError(
            f"上游归档 sha256 不符: 期望 {UPSTREAM_ARCHIVE_SHA256}, 实际 {digest}; 拒绝使用该归档"
        )
    archive_path.parent.mkdir(parents=True, exist_ok=True)
    archive_path.write_bytes(payload)
    return payload


def _load_archive_bytes(cache_dir: Path) -> bytes:
    """读取或下载上游归档, 两种情况都校验锁定 sha256.

    :param cache_dir: 归档缓存目录
    :return: 校验通过的归档字节
    :raises TrimError: 缓存内容不符或下载失败
    """
    archive_path = _archive_cache_path(cache_dir)
    if archive_path.is_file():
        payload = archive_path.read_bytes()
        digest = hashlib.sha256(payload).hexdigest()
        if digest != UPSTREAM_ARCHIVE_SHA256:
            raise TrimError(
                f"缓存归档 sha256 不符: {archive_path} (实际 {digest}); 删除该文件后重试或使用 --source"
            )
        return payload
    return _download_archive(archive_path)


def load_upstream(
    source: str | os.PathLike[str] | None = None,
    cache_dir: Path | None = None,
) -> dict[str, bytes]:
    """读取上游保留文件集（不做版本与必备文件校验）.

    :param source: 本地上游源码目录或 tar.gz 归档; `None` 时按锁定 commit 从缓存/远端读取
    :param cache_dir: 下载归档缓存目录; 仅 `source` 为 `None` 时使用
    :return: 相对上游 ``archify/`` 根的文件字节映射（含 ``package.json`` 与许可证）
    :raises TrimError: 源不可读、归档损坏或 sha256 不符
    """
    if source is not None:
        path = Path(source)
        if not path.exists():
            raise TrimError(f"本地上游源不存在: {path}")
        if path.is_dir():
            return _read_directory_source(_skill_root(path))
        return _read_archive_source(path.read_bytes())
    if cache_dir is None:
        raise TrimError("缺少归档缓存目录")
    return _read_archive_source(_load_archive_bytes(cache_dir))


def _validate_upstream(files: Mapping[str, bytes]) -> str:
    """校验上游保留集的版本与必备文件.

    :param files: 上游保留文件映射
    :return: 上游 package.json 的 version
    :raises TrimError: 版本不符或缺少必要文件/目录
    """
    raw_package = files.get(_PACKAGE_ENTRY)
    if raw_package is None:  # pragma: no cover - 源定位阶段已要求 package.json
        raise TrimError("上游源码缺少 archify/package.json")
    try:
        package = json.loads(raw_package.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise TrimError(f"上游 package.json 无法解析: {error}") from error
    version = package.get("version") if isinstance(package, dict) else None
    if version != UPSTREAM_VERSION:
        raise TrimError(f"上游版本不符: 期望 {UPSTREAM_VERSION}, 实际 {version!r}; 请更新锁定或检查 --source")

    missing = [rel for rel in REQUIRED_FILES if rel not in files]
    missing.extend(
        keep for keep in KEEP_PATHS
        if not any(rel == keep or rel.startswith(f"{keep}/") for rel in files)
    )
    if missing:
        raise TrimError("上游裁剪保留集缺少必需路径: " + ", ".join(missing))
    return version


def _launcher_source() -> str:
    """读取薄 Node 入口模板.

    :return: `launcher.mjs` 的 UTF-8 文本
    :raises TrimError: 模板缺失（安装包未带上 package data）
    """
    try:
        return LAUNCHER_SOURCE.read_text(encoding="utf-8")
    except OSError as error:
        raise TrimError(f"缺少薄入口模板: {LAUNCHER_SOURCE} ({error})") from error


def _package_manifest(version: str) -> str:
    """生成产物 package.json 文本.

    :param version: 上游版本号
    :return: 缩进 2 空格、末尾带换行的 JSON 文本
    """
    package = {
        "name": PACKAGE_NAME,
        "version": version,
        "type": "module",
        "description": "Architecture-only standalone build trimmed from archify",
        "license": "Apache-2.0",
        "bin": {"archify": "./bin/archify.mjs"},
        "engines": {"node": ">=18"},
    }
    return json.dumps(package, ensure_ascii=False, indent=2) + "\n"


def _upstream_manifest() -> str:
    """生成产物 UPSTREAM.json 文本, 记录来源与裁剪口径.

    :return: 缩进 2 空格、末尾带换行的 JSON 文本
    """
    manifest = {
        "generated_by": "panshi.tool.archify.trim",
        "upstream": {
            "repository": UPSTREAM_REPOSITORY,
            "version": UPSTREAM_VERSION,
            "commit": UPSTREAM_COMMIT,
            "archive_url": UPSTREAM_ARCHIVE_URL,
            "archive_sha256": UPSTREAM_ARCHIVE_SHA256,
        },
        "keep": list(KEEP_PATHS),
        "license_files": list(LICENSE_FILES),
    }
    return json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"


def _dist_readme() -> str:
    """生成产物 README.md 文本.

    :return: 产物说明 Markdown
    """
    return (
        f"# {PACKAGE_NAME} {UPSTREAM_VERSION}\n\n"
        f"Trimmed architecture-only standalone build of [archify]({UPSTREAM_REPOSITORY}) "
        f"at commit `{UPSTREAM_COMMIT}`.\n\n"
        "- CLI: `archify render architecture <input.json> [output.html] "
        "[--quality standard|showcase] [--repo-root path]`\n"
        "- Requires Node.js >= 18; no npm dependencies; no network access at runtime.\n"
        "- Upstream files under the retained paths are copied unmodified; `bin/archify.mjs`, "
        "`package.json`, `UPSTREAM.json` and this README are added by the trim build.\n"
        "- Licensed under Apache-2.0; see `LICENSE`, `NOTICE`, `THIRD_PARTY_NOTICES.md` and `LICENSE-MIT`.\n"
        "- Built by `panshi.tool.archify.trim`; do not edit generated files by hand.\n"
    )


def _write_file(path: Path, content: bytes, *, mode: int | None = None) -> None:
    """写出一个文件并创建父目录.

    :param path: 目标文件路径
    :param content: 文件字节
    :param mode: 可选 POSIX 权限位
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    if mode is not None:
        os.chmod(path, mode)


def _populate(staging: Path, files: Mapping[str, bytes], launcher: str) -> tuple[int, int]:
    """把保留文件、薄入口与生成的元数据写入暂存目录.

    :param staging: 暂存目录
    :param files: 上游保留文件映射
    :param launcher: 薄 Node 入口文本
    :return: (文件数, 总字节数)
    """
    for rel, content in sorted(files.items()):
        if rel == _PACKAGE_ENTRY:
            continue
        _write_file(staging / rel, content)
    _write_file(staging / "bin" / "archify.mjs", launcher.encode("utf-8"), mode=0o755)
    _write_file(staging / "package.json", _package_manifest(UPSTREAM_VERSION).encode("utf-8"))
    _write_file(staging / "UPSTREAM.json", _upstream_manifest().encode("utf-8"))
    _write_file(staging / "README.md", _dist_readme().encode("utf-8"))

    count = 0
    total = 0
    for item in staging.rglob("*"):
        if item.is_file():
            count += 1
            total += item.stat().st_size
    return count, total


def _ensure_replaceable(out: Path, force: bool) -> None:
    """检查输出路径是否可被本次构建替换.

    :param out: 目标输出目录
    :param force: 是否允许替换非空且非本工具产出的目录
    :raises TrimError: 输出路径是文件, 或非空且不是本工具产物
    """
    if not out.exists():
        return
    if not out.is_dir():
        raise TrimError(f"输出路径已存在且不是目录: {out}")
    has_entries = any(out.iterdir())
    if has_entries and not (out / "UPSTREAM.json").is_file() and not force:
        raise TrimError(f"输出目录非空且不是本工具产物: {out}; 确认后加 --force 覆盖")


def build_distribution(
    out: Path | os.PathLike[str] = DEFAULT_OUT,
    *,
    source: str | os.PathLike[str] | None = None,
    force: bool = False,
    cache_dir: Path | None = None,
) -> BuildResult:
    """从上游保留集裁出独立架构图 CLI 目录.

    :param out: 输出目录; 已存在时仅空目录或本工具产物可被替换（或 `force=True`）
    :param source: 本地上游源码目录或 tar.gz 归档; `None` 时用缓存/远端锁定归档
    :param force: 允许替换非本工具产出的非空输出目录
    :param cache_dir: 上游归档缓存目录; 缺省为输出目录旁的 `upstream-cache`
    :return: 构建结果摘要
    :raises TrimError: 上游校验失败或输出/写入出错
    """
    out_path = Path(out)
    _ensure_replaceable(out_path, force)
    archive_dir = cache_dir if cache_dir is not None else out_path.parent / "upstream-cache"
    files = load_upstream(source=source, cache_dir=archive_dir)
    version = _validate_upstream(files)
    launcher = _launcher_source()

    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(prefix=f".{out_path.name}.staging-", dir=out_path.parent))
    except OSError as error:
        raise TrimError(f"无法创建输出暂存目录: {error}") from error
    try:
        count, total = _populate(staging, files, launcher)
        if out_path.exists():
            shutil.rmtree(out_path)
        os.replace(staging, out_path)
    except OSError as error:
        shutil.rmtree(staging, ignore_errors=True)
        raise TrimError(f"写出产物失败: {error}") from error
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return BuildResult(out=out_path, files=count, bytes=total, upstream_version=version)


def build_parser() -> argparse.ArgumentParser:
    """构造裁剪构建命令的参数解析器.

    :return: 已注册全部选项的 parser
    """
    parser = argparse.ArgumentParser(
        prog=PROG,
        description="按锁定上游与保留清单裁剪出独立的 archify architecture CLI",
    )
    parser.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--out", default=str(DEFAULT_OUT), help=f"输出目录（默认 {DEFAULT_OUT.as_posix()}）")
    parser.add_argument("--source", metavar="PATH", help="本地上游源码目录或 tar.gz 归档；缺省按锁定 commit 下载/缓存")
    parser.add_argument("--force", action="store_true", help="允许覆盖非空且非本工具产出的输出目录")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI 入口: 执行裁剪构建.

    :param argv: 命令行参数（不含程序名）; `None` 取 `sys.argv[1:]`
    :return: 退出码 —— 0 成功, 1 构建失败
    """
    console.utf8_stdio()
    args = build_parser().parse_args(argv)
    try:
        result = build_distribution(args.out, source=args.source, force=args.force)
    except TrimError as error:
        print(f"[FAIL] {error}", file=sys.stderr)
        return 1
    print(f"[OK] {result.out} （{result.files} 个文件, {result.bytes} 字节, 上游 {result.upstream_version}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
