# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""Go 第三方模块的许可证扫描与归档.

由 panshi.tool.license.audit 统一调度 (``run(root)``):

    python -m panshi.tool.license.audit go          # 从仓库根执行

行为:
  1. 以 ``go list -mod=readonly -deps -test -json ./...`` 枚举主模块各包
     (含测试) 实际用到的包, 取所属第三方模块 (go.mod 构建列表里未被任何包
     引用的模块不计入); 该命令只读, 不改写目标项目的 go.mod / go.sum;
  2. 对每个第三方模块, 优先在模块缓存源码目录的根下收集 LICENSE / LICENCE /
     COPYING / UNLICENSE 文件, 按正文识别 SPDX 类型 (同一文件含多份许可时全部
     识别);
  3. 本地缓存缺源码或缺许可证文件时, 取 pkg.go.dev 的 licenses 页, 类型与全文
     直接采用页面结果 (模块页取不到时退到包页, 带版本取不到时退到不带版本;
     只在缺口时访问网络);
  4. 把许可证全文归档到 third_party/licenses/go/<模块路径>/, 并清理本次已不在
     构建列表中的旧归档目录;
  5. 打印 Markdown 组件行(供 THIRD-PARTY-NOTICES.md 引用)。

依赖信息不全 (缺 go.sum 条目 / go.mod 需要更新) 时 ``go list`` 直接失败并提示先自行
``go mod tidy``; 本模块不代写目标项目的模块文件。
"""

import html
import json
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from ..archive import rmtree_force
from ..license_text import copyright_notice, read_texts
from ..report import Component, Report

# 模块缓存缺源码时补取许可证的页面 (口径与 licenses 页一致)
PKG_GO_DEV = "https://pkg.go.dev"
FETCH_TIMEOUT = 10.0
USER_AGENT = "panshi-license-audit"

# 模块根目录下的许可证文件: LICENSE / LICENCE / COPYING / UNLICENSE, 允许
# 后缀区分 (LICENSE-MIT / COPYING.LESSER); NOTICE 是声明文件, 不是许可证全文
LICENSE_NAME = re.compile(r"^(licen[cs]e|copying|unlicense)([-_.].*)?$", re.IGNORECASE)

# 许可类型指纹: SPDX 标识与正文中必须同时出现的片段 (小写比较)。
# GPL 系要求出现 "Everyone is permitted to copy and distribute verbatim copies"
# (各版本前言独有), 避免把 MPL-2.0 正文里引用的 GPL 误判为双许可。
_LICENSE_RULES = (
    ("Apache-2.0", ("apache license", "version 2.0")),
    ("MIT", ("permission is hereby granted, free of charge",
             "the software is provided")),
    ("ISC", ("permission to use, copy, modify, and/or distribute this software",)),
    ("MPL-2.0", ("mozilla public license", "version 2.0")),
    ("Unlicense", ("this is free and unencumbered software released into the public domain",)),
    ("CC0-1.0", ("cc0 1.0 universal",)),
)
_GPL_PREAMBLE = "everyone is permitted to copy and distribute verbatim copies"


def _run(cmd: list, cwd: Path | None = None) -> subprocess.CompletedProcess:
    """跑一条外部命令, 统一 UTF-8 解码

    :param cmd: 命令与参数
    :param cwd: 工作目录
    :return: 完成的进程(含返回码与输出)
    """
    return subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _json_objects(stream: str) -> list:
    """解析 `go list -json` 的连续 JSON 对象流

    :param stream: 命令标准输出
    :return: 依次解析出的对象列表
    """
    decoder = json.JSONDecoder()
    objects = []
    index = 0
    while True:
        while index < len(stream) and stream[index].isspace():
            index += 1
        if index >= len(stream):
            break
        obj, index = decoder.raw_decode(stream, index)
        objects.append(obj)
    return objects


def go_modules(root: Path) -> list:
    """取主模块实际使用的包及其依赖包 (`go list -mod=readonly -deps -test -json ./...`)

    只枚举主模块各包（含测试）编译时用到的包, 因此 go.mod 构建列表里未被任何
    包引用的模块不会算作依赖。``-mod=readonly`` 显式覆盖目标项目可能设置的
    ``-mod=mod``: 依赖信息不全时命令失败而不是改写 go.mod / go.sum。

    :param root: 仓库根目录
    :return: `go list` 输出的包对象列表
    :raises RuntimeError: 命令失败 (缺 go.sum 条目或 go.mod 需要更新等)
    """
    result = _run(
        ["go", "list", "-mod=readonly", "-deps", "-test", "-json", "./..."],
        cwd=root,
    )
    if result.returncode != 0:
        if "matched no packages" in result.stderr:
            return []
        raise RuntimeError(
            "go list -mod=readonly -deps -test ./... 失败 (审计不修改 go.mod/go.sum, "
            f"请先在项目内执行 go mod tidy): {result.stderr.strip()}"
        )
    return _json_objects(result.stdout)


def third_party_modules(root: Path) -> list:
    """包依赖中的第三方模块: `[(模块路径, 版本, 源码目录或 None)]`

    从包对象取所属模块, 过滤本地主模块、标准库与无版本的本地目录替换项;
    replace 到其它模块时按替换目标的版本与源码目录审计。源码目录为 `None`
    表示模块未下载到本机缓存。

    :param root: 仓库根目录
    :return: 三元组列表, 按模块路径排序 (短路径在前, 避免归档同名父目录互相覆盖)
    :raises RuntimeError: `go list` 失败
    """
    modules = {}
    for pkg in go_modules(root):
        mod = pkg.get("Module")
        if not mod or mod.get("Main"):
            continue  # 标准库 / 主模块自身的包
        target = mod.get("Replace") or mod
        version = target.get("Version") or ""
        name = mod.get("Path") or ""
        if not name or not version:
            continue  # 本地目录替换不是第三方发布模块
        if (name, version) in modules:
            continue
        src = target.get("Dir") or ""
        modules[(name, version)] = Path(src) if src else None
    ordered = [(name, version, src) for (name, version), src in modules.items()]
    ordered.sort(key=lambda m: (m[0].count("/"), m[0]))
    return ordered


def license_types(text: str) -> list:
    """按正文识别 SPDX 许可类型 (可识别一份文件里的多份许可)

    :param text: 许可证文件全文
    :return: 去重并按字母序排列的 SPDX 标识; 无法识别时为空列表
    """
    low = text.lower()
    found = [spdx for spdx, needles in _LICENSE_RULES
             if all(n in low for n in needles)]
    if "redistribution and use in source and binary forms" in low:
        if "all advertising materials" in low:
            found.append("BSD-4-Clause")
        elif (
            "neither the name of" in low
            or "may not be used to endorse or promote" in low
        ):
            found.append("BSD-3-Clause")
        else:
            found.append("BSD-2-Clause")
    if _GPL_PREAMBLE in low:
        if "gnu affero general public license" in low:
            found.append("AGPL-3.0")
        elif "gnu lesser general public license" in low:
            found.append("LGPL-3.0" if "version 3" in low else "LGPL-2.1")
        elif "gnu general public license" in low:
            found.append("GPL-3.0" if "version 3" in low else "GPL-2.0")
    return sorted(set(found))


def license_files(src: Path) -> list:
    """模块源码目录根下的许可证文件 (文件名升序)

    :param src: 模块缓存中的源码目录
    :return: 许可证文件路径列表; 目录不存在或没有匹配文件时为空
    """
    if not src.is_dir():
        return []
    return sorted(
        f for f in src.iterdir() if f.is_file() and LICENSE_NAME.match(f.name)
    )


_PKG_SECTION = re.compile(r'<section class="License"[^>]*>(.*?)</section>', re.S)
_PKG_TYPES = re.compile(r'<div id="#lic-\d+">(.*?)</div>', re.S)
_PKG_TEXT = re.compile(r'<pre class="License-contents">(.*?)</pre>', re.S)
_PKG_SOURCE = re.compile(r'class="License-source[^"]*">Source:\s*([^<]+)</div>')
_TAG = re.compile(r"<[^>]+>")


def parse_pkg_licenses(page: str):
    """解析 pkg.go.dev licenses 页的类型与全文

    页面按许可证文件分节: 每节 `<section class="License">` 内标题给出该文件的
    许可类型 (可能多个), `<pre class="License-contents">` 是全文, 紧随其后的
    `Source:` 行给出归档文件名。

    :param page: 页面 HTML
    :return: `(类型列表, [(文件名, 全文)])`; 页面没有许可证正文时为 `None`
    """
    sources = [s.strip() for s in _PKG_SOURCE.findall(page)]
    types: list = []
    files: list = []
    for index, section in enumerate(_PKG_SECTION.findall(page)):
        body = _PKG_TEXT.search(section)
        if body is None:
            continue
        heading = _PKG_TYPES.search(section)
        if heading is not None:
            label = html.unescape(_TAG.sub("", heading.group(1)))
            types.extend(t.strip() for t in label.split(",") if t.strip())
        text = html.unescape(body.group(1)).strip()
        if not text:
            continue
        source = sources[index] if index < len(sources) else ""
        filename = source.rsplit("/", 1)[-1].strip() or "LICENSE"
        if filename in (".", ".."):
            filename = "LICENSE"
        files.append((filename, text + "\n"))
    if not files:
        return None
    return sorted(set(types)), files


def pkg_license_urls(name: str, version: str) -> list:
    """pkg.go.dev licenses 页的候选地址 (按优先级)

    模块地址优先; 仓库名带横线时再试「模块路径 + 横线后的包名」(如
    ``go-difflib`` -> ``.../go-difflib/difflib``); 带版本取不到时退到不带
    版本的模块页与包页。

    :param name: 模块路径
    :param version: 模块版本
    :return: 候选 URL 列表
    """
    quoted = urllib.parse.quote(name, safe="/")
    last = name.rsplit("/", 1)[-1]
    package = last.rsplit("-", 1)[-1] if "-" in last else ""
    urls = [f"{PKG_GO_DEV}/{quoted}@{version}?tab=licenses"]
    if package:
        urls.append(f"{PKG_GO_DEV}/{quoted}/{package}@{version}?tab=licenses")
    urls.append(f"{PKG_GO_DEV}/{quoted}?tab=licenses")
    if package:
        urls.append(f"{PKG_GO_DEV}/{quoted}/{package}?tab=licenses")
    return urls


def fetch_pkg_licenses(name: str, version: str):
    """从 pkg.go.dev 的 licenses 页取模块许可证

    依次尝试 :func:`pkg_license_urls` 的候选页, 用第一个能解析出许可证正文的
    结果; 全部失败时返回 `None`。

    :param name: 模块路径
    :param version: 模块版本
    :return: `(类型列表, [(文件名, 全文)])`; 请求失败或页面无许可证时为 `None`
    """
    for url in pkg_license_urls(name, version):
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=FETCH_TIMEOUT) as response:
                page = response.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError:
            continue  # 该候选页不存在, 试下一档
        except OSError:
            return None  # 网络不可用: 后续候选同一主机, 直接放弃
        parsed = parse_pkg_licenses(page)
        if parsed is not None:
            return parsed
    return None


def copy_licenses(files: list, target: Path) -> int:
    """把许可证文件复制到归档目录 (先清空目标, 去掉缓存带来的只读位)

    :param files: 待复制的许可证文件
    :param target: 归档目录
    :return: 复制的文件数
    """
    rmtree_force(target)
    target.mkdir(parents=True, exist_ok=True)
    for src in files:
        dst = target / src.name
        shutil.copy2(src, dst)
        try:
            dst.chmod(0o644)
        except OSError:
            pass
    return len(files)


def write_licenses(files: list, target: Path) -> int:
    """把 pkg.go.dev 取回的许可证全文写入归档目录 (先清空目标)

    :param files: `(文件名, 全文)` 列表
    :param target: 归档目录
    :return: 写入的文件数
    """
    rmtree_force(target)
    target.mkdir(parents=True, exist_ok=True)
    for name, text in files:
        dst = target / name
        dst.write_text(text, encoding="utf-8", newline="\n")
        try:
            dst.chmod(0o644)
        except OSError:
            pass
    return len(files)


def prune_archives(base: Path, keep: list) -> None:
    """删除 third_party/licenses/go/ 下本次不再使用的模块归档目录

    保留目录及其全部上级路径, 其余目录整体删除 (依赖移除后不残留旧模块的
    许可证目录); 逐层由深到浅处理, 空壳父目录一并清掉。

    :param base: `third_party/licenses/go`
    :param keep: 本次写入的归档目录
    """
    if not base.is_dir():
        return
    expected = set()
    for target in keep:
        expected.add(target)
        expected.update(p for p in target.parents if p.is_relative_to(base))
    for entry in sorted(base.rglob("*"), key=lambda p: len(p.parts), reverse=True):
        if entry.is_dir() and entry not in expected:
            rmtree_force(entry)


def run(root: Path, report=None) -> int:
    """扫描 Go 依赖: 读包依赖, 识别并归档各模块根目录的许可证全文

    :param root: 仓库根目录
    :param report: 组件记录与待办的收集器; `None` 表示不收集
    :return: 退出码, 扫描完成为 0
    :raises RuntimeError: go 工具链缺失或 `go list` 失败
    """
    if Report is not None and report is None:
        report = Report()
    modules = third_party_modules(root)
    base = root / "third_party" / "licenses" / "go"
    print("### Go（模块缓存）组件清单\n")
    if not modules:
        prune_archives(base, [])
        print("go.mod 无第三方模块依赖, 无需审计。")
        return 0

    if report is not None:
        report.declare("go", [name for name, _, _ in modules])

    keep = []
    archived = 0
    missing = []
    for name, version, src in modules:
        target = base / name
        # 声明面内的归档目录一律保留: 本次缓存缺源码时不能删掉人工补录的文本
        keep.append(target)
        files = license_files(src) if src is not None else []
        existing = (
            sorted(p for p in target.iterdir() if p.is_file())
            if target.is_dir()
            else []
        )
        has_text = bool(files or existing)
        license_type = ""
        texts: list = []
        if files:
            texts = read_texts(files)
            license_type = ", ".join(
                sorted({t for text in texts for t in license_types(text)})
            )
            archived += copy_licenses(files, target)
        elif existing:
            # 缓存没有源文件但归档已有文本 (人工补录或上次远程取回): 沿用
            texts = read_texts(existing)
            license_type = ", ".join(
                sorted({t for text in texts for t in license_types(text)})
            )
            archived += len(existing)
        else:
            remote = fetch_pkg_licenses(name, version)
            if remote is not None:
                remote_types, remote_files = remote
                license_type = ", ".join(remote_types) or ", ".join(
                    sorted(
                        {t for _, text in remote_files for t in license_types(text)}
                    )
                )
                texts = [text for _, text in remote_files]
                archived += write_licenses(remote_files, target)
                has_text = True
                print(
                    f"[i] {name}@{version} 本地无源码, 许可证取自 pkg.go.dev",
                    file=sys.stderr,
                )
            else:
                state = (
                    "本地模块缓存没有源码目录"
                    if src is None
                    else "缓存目录根下没有许可证文件"
                )
                missing.append(f"{name} {version}（{state}, pkg.go.dev 未取到）")
                if report is not None:
                    report.add_issue(
                        f"go 模块 {name} {version}：{state}，pkg.go.dev 也未取到"
                        f"许可证（网络不可用或页面无许可），请先 go mod download "
                        f"{name} 或人工补录到 third_party/licenses/go/{name}/ 后重跑"
                    )
        comp = Component(
            "go", name, version, license_type,
            archived=has_text,
            copyright=copyright_notice(texts),
            homepage=f"https://pkg.go.dev/{name}",
        )
        if report is not None:
            report.add_component(comp)
        print(f"- {name},{version},{license_type or '未识别'}")

    prune_archives(base, keep)
    print(f"\n已归档 {archived} 个许可证文件到 third_party/licenses/go/。")
    if missing:
        print("\n### 缺失/待人工补录\n")
        for item in missing:
            print(f"- {item}")
        print("\n[注意] 以上模块缺许可证全文, 发布二进制前请补齐。")
    return 0


if __name__ == "__main__":  # 单独运行: python panshi/tool/license/audit/handlers/go.py
    sys.exit(run(Path.cwd()))
