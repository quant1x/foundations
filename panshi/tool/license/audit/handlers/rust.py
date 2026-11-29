# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""Rust (cargo) 第三方依赖闭包的许可证扫描与归档.

由 panshi.tool.license.audit 统一调度 (``run(root)``), 等价旧脚本
python/gen_third_party.py (仓库根执行):

    python -m panshi.tool.license.audit rust        # 从仓库根执行

行为:
  1. 读取 cargo metadata --locked（基于 Cargo.lock 的完整解析闭包，含传递依赖;
     清单与锁不同步时失败并提示同步, 不改写目标的 Cargo.lock）;
  2. 按许可证字段分组, 以 Markdown 打印组件清单(用于 THIRD-PARTY-NOTICES.md 的
     Rust 闭包小节);
  3. 从本地 cargo registry 缓存复制各组件的 LICENSE/COPYING/NOTICE 文件到
   third_party/licenses/rust/<crate>-<version>/; 本地无缓存时下载 .crate
   (校验 Cargo.lock 的 sha256) 取其中的许可证文件, 仍未取到则按 cargo 声明的
   许可类型取 SPDX 官方文本;
  4. 以上都取不到的组件才列入"缺失/待人工补录"清单。

说明: workspace 自身包(panshi)与 git/path 依赖不在 registry 缓存中, 不参与归档;
dev-dependencies 一并列出(可能仅测试使用, 发布二进制时可再剔除)。
"""

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tomllib
import urllib.request
from pathlib import Path, PurePosixPath

from ..license_text import fetch_spdx_text
from ..report import Component, DEV, DIRECT, Report, latest_components

LICENSE_NAME = re.compile(
    r"^(license|licence|copying|notice)([-_.].*)?$", re.IGNORECASE
)
REGISTRY_HINT = "registry+https://github.com/rust-lang/crates.io-index"
CRATE_URL = "https://static.crates.io/crates/{name}/{name}-{version}.crate"
FETCH_TIMEOUT = 30.0
USER_AGENT = "panshi-license-audit"
_SPDX_TOKEN = re.compile(r"[A-Za-z0-9.+-]+")


def cargo_metadata(root: Path) -> dict:
    """取 Cargo.lock 解析出的完整依赖闭包(cargo metadata JSON)

    ``--locked`` 让解析严格落在仓库现有的 ``Cargo.lock`` 上: 清单与锁不同步时命令失败,
    不会就地重写锁文件, 声明面因此始终等于本次构建所用的闭包。

    :param root: 仓库根目录, 读其 Cargo.toml
    :return: `cargo metadata` 的解析结果
    :raises RuntimeError: cargo 执行失败 (锁文件与清单不同步等)
    """
    try:
        result = subprocess.run(
            [
                "cargo",
                "metadata",
                "--locked",
                "--format-version",
                "1",
                "--manifest-path",
                str(root / "Cargo.toml"),
            ],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except subprocess.CalledProcessError as error:
        raise RuntimeError(
            "cargo metadata --locked 失败 (审计不修改 Cargo.lock, 请先在项目内让清单与"
            f"锁文件同步, 如 cargo update / cargo build): {error.stderr.strip()}"
        ) from error
    return json.loads(result.stdout)


def registry_src_dirs() -> list:
    """本地 cargo registry 的源码缓存目录(可能多个源)

    :return: 升序的缓存目录列表; 没有缓存时为空列表
    """
    cargo_home = Path(os.environ.get("CARGO_HOME") or Path.home() / ".cargo")
    src_root = cargo_home / "registry" / "src"
    if not src_root.is_dir():
        return []
    return sorted(src_root.glob("index.crates.io-*"))


def find_license_files(pkg: dict, src_dirs: list):
    """在本地 registry 缓存里定位 <crate>-<version> 目录并返回其许可证文件列表。

    :param pkg: 组件(name / version 两项)
    :param src_dirs: 本地 registry 源码缓存目录
    :return: `(缓存目录, 许可证文件列表)`; 未找到时为 `None` 与空列表
    """
    want = f"{pkg['name']}-{pkg['version']}"
    for src_dir in src_dirs:
        hit = src_dir / want
        if hit.is_dir():
            files = sorted(
                f for f in hit.iterdir() if f.is_file() and LICENSE_NAME.match(f.name)
            )
            if files:
                return hit, files
    return None, []


def _download_crate_licenses(pkg: dict, checksum: str) -> list:
    """下载 .crate 并取根目录的许可证文件

    下载物先按 Cargo.lock 的 sha256 校验, 不符则不采用; 只取归档包根
    (``<crate>-<version>/``) 下的 LICENSE / LICENCE / COPYING / NOTICE。

    :param pkg: 组件(name / version 两项)
    :param checksum: Cargo.lock 记录的 .crate sha256; 空串表示无校验基线
    :return: `(文件名, 全文)` 列表; 下载或解包失败时为空列表
    """
    url = CRATE_URL.format(name=pkg["name"], version=pkg["version"])
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=FETCH_TIMEOUT) as response:
            data = response.read()
    except OSError:
        return []
    if checksum and hashlib.sha256(data).hexdigest() != checksum:
        return []
    found = []
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
            for member in tar.getmembers():
                if not member.isfile():
                    continue
                parts = PurePosixPath(member.name).parts
                if len(parts) != 2 or not LICENSE_NAME.match(parts[1]):
                    continue
                fh = tar.extractfile(member)
                if fh is not None:
                    found.append((parts[1], fh.read().decode("utf-8", errors="replace")))
    except (tarfile.TarError, OSError):
        return []
    return sorted(found)


def _spdx_license_files(expr: str) -> list:
    """按许可表达式里的 SPDX 标识取官方文本

    :param expr: cargo 元数据的许可证表达式 (如 ``MIT OR Apache-2.0``)
    :return: `(文件名, 全文)` 列表; 取不到时为空列表
    """
    found = {}
    for token in _SPDX_TOKEN.findall(expr or ""):
        if token in ("OR", "AND", "WITH"):
            continue
        spdx, text = fetch_spdx_text(token)
        if text:
            found[f"SPDX-{spdx}.txt"] = text
    return sorted(found.items())


def _write_licenses(files: list, target: Path) -> int:
    """把远程取回的许可证文本写入归档目录

    :param files: `(文件名, 全文)` 列表
    :param target: 归档目录
    :return: 写入的文件数
    """
    target.mkdir(parents=True, exist_ok=True)
    for name, text in files:
        (target / name).write_text(text, encoding="utf-8", newline="\n")
    return len(files)


def _direct_roles(meta: dict) -> dict:
    """workspace 成员包的直接依赖名 -> 角色 (dev / direct)。

    :param meta: `cargo metadata` 的结果
    :return: 依赖名到角色的映射
    """
    members = set(meta.get("workspace_members") or [])
    roles: dict = {}
    for pkg in meta.get("packages", []):
        if pkg.get("id") not in members:
            continue
        for dep in pkg.get("dependencies", []):
            name = dep.get("name")
            kind = dep.get("kind")
            if not name:
                continue
            roles[name] = DEV if kind == "dev" else DIRECT
    return roles


def lock_checksums(root: Path) -> dict:
    """解析根 Cargo.lock 的 [[package]] checksum 表: {(name, version): sha256}。

    checksum 为 cargo v4 lockfile 中 registry 依赖自带的完整性哈希
    (crates.io 发布的 sha256), 供 SBOM purl/digest 溯源; path/git 依赖
    无 checksum, 不参与 registry 归档与声明。

    :param root: 仓库根目录
    :return: `(组件名, 版本)` 到 sha256 的映射; 无 lock 或解析失败时为空字典
    """
    lock = root / "Cargo.lock"
    if not lock.is_file():
        return {}
    try:
        data = tomllib.loads(lock.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return {}
    out = {}
    for pkg in data.get("package", []):
        name = pkg.get("name")
        version = pkg.get("version")
        checksum = pkg.get("checksum")
        if name and version and checksum:
            out[(name, version)] = checksum
    return out


def run(root: Path, report=None) -> int:
    """扫描 Rust 闭包: 分组打印组件清单, 并把许可证文本归档到 third_party/licenses/rust/

    :param root: 仓库根目录
    :param report: 组件记录与待办的收集器; `None` 表示不收集
    :return: 退出码, 扫描完成为 0
    """
    if Report is not None and report is None:
        report = Report()
    meta = cargo_metadata(root)
    checksums = lock_checksums(root)
    src_dirs = registry_src_dirs()
    if not src_dirs:
        print("[warn] 未找到 cargo registry 源码缓存, 仅输出分组清单, 不执行归档。", file=sys.stderr)

    direct_roles = _direct_roles(meta)
    closure = []
    for pkg in meta["packages"]:
        source = pkg.get("source") or ""
        if REGISTRY_HINT not in source:
            continue  # workspace 自身 / path / git 依赖
        name = pkg["name"]
        role = direct_roles.get(name, "")
        comp = Component(
            "rust",
            name,
            pkg["version"],
            (pkg.get("license") or "").strip(),
            role,
            True,
            checksums.get((name, pkg["version"]), ""),
        )
        closure.append(comp)
        if report is not None:
            report.add_component(comp)
    # 声明面: 锁定闭包里的 crate 名 (归档收敛按它判定依赖是否还在)
    if report is not None:
        report.declare("rust", [c.name for c in closure])
    # 同一 crate 的多个版本只留最新: 闭包表、归档与待办按同一份清单收敛
    closure = latest_components(closure)
    closure.sort(
        key=lambda c: (
            (c.license or "见该组件许可文件").lower(),
            c.name.lower(),
            c.version,
        )
    )

    groups: dict = {}
    for comp in closure:
        key = comp.license or "见该组件许可文件"
        groups.setdefault(key, []).append(comp)

    print("### 分组清单（name version）\n")
    for license_field, comps in groups.items():
        print(f"**{license_field}**\n")
        for comp in comps:
            print(f"- {comp.name} {comp.version}")
        print()

    print("\n---\n")
    print("### 归档情况（third_party/licenses/rust/）\n")
    missing = []
    archived = 0
    manual = 0
    for comp in closure:
        pkg = {"name": comp.name, "version": comp.version}
        target = root / "third_party" / "licenses" / "rust" / f"{comp.name}-{comp.version}"
        _hit_dir, files = find_license_files(pkg, src_dirs)
        if not files:
            # 本地缓存没有源文件, 但归档目录已存在(可能为人工补录/占位子 crate)
            existing = sorted(p for p in target.glob("*") if p.is_file()) if target.is_dir() else []
            if existing:
                archived += len(existing)
                manual += 1
                continue
            remote = _download_crate_licenses(
                pkg, checksums.get((comp.name, comp.version), "")
            ) or _spdx_license_files(comp.license)
            if remote:
                archived += _write_licenses(remote, target)
                print(
                    f"[i] {comp.name} {comp.version} 本地无缓存, "
                    f"许可证取自 crates.io/SPDX",
                    file=sys.stderr,
                )
                continue
            comp.archived = False
            missing.append(f"{comp.name} {comp.version}（{comp.license or 'license 未标注'}）")
            if report is not None:
                report.add_issue(
                    f"rust 组件 {comp.name} {comp.version}（license 声明："
                    f"{comp.license or '未标注'}）：本地 cargo registry 缓存、crates.io "
                    f"下载与 SPDX 官方文本均未取到许可证，请人工补录到 "
                    f"third_party/licenses/rust/{comp.name}-{comp.version}/ 后重跑"
                )
            continue
        target.mkdir(parents=True, exist_ok=True)
        for f in files:
            dst = target / f.name
            shutil.copy2(f, dst)
            if not dst.exists():
                missing.append(f"{comp.name} {comp.version}: 复制失败 {f.name}")
                if report is not None:
                    report.add_issue(f"rust 组件 {comp.name} {comp.version}: 复制许可证文件失败 {f.name}")
            else:
                archived += 1
    if manual:
        print(f"其中 {manual} 个组件为人工补录（本地缓存无源文件）。")
    print(f"已归档 {archived} 个许可证文件。")
    if missing:
        print("\n### 缺失/待人工补录\n")
        for item in missing:
            print(f"- {item}")
        print("\n[注意] 以上组件本地缓存缺许可证文件, 发布二进制前请补录。")
    # 缺失项只进待办: 已确定组件照常入表, 不能因个别组件缺文本就把整段表格作废
    return 0


if __name__ == "__main__":  # 单独运行: python panshi/tool/license/audit/handlers/rust.py
    sys.exit(run(Path.cwd()))
