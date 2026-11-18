# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""许可证全文补录下载器 (人工补录专用, 不参与自动扫描).

审计报「许可证文本缺失」时 (上游不随包分发、本机缓存也没有), 需要人工从上游取回
许可证全文落盘到 ``third_party/licenses/<lang>/<name>-<version>/``。本模块把取回
动作脚本化, 守两条补录规范:

  1. **GitHub 来源走代理**: ``github.com`` / ``raw.githubusercontent.com`` 的 URL 一律
     加前缀 ``https://v4.gh-proxy.org/`` —— 内地直连 GitHub 不稳 (超时 / 404);
  2. **文件时间对齐上游**: 取响应的 ``Last-Modified`` 头, 落盘后把文件 mtime 设为
     该时间, 使归档文件的修改时间可追溯到网络资源本身, 而不是下载那一刻。
     ``raw.githubusercontent.com`` 通常不返回 ``Last-Modified`` (代理也不透传), 此时
     退而取该文件的 **GitHub 末次提交时间** (``/commits?path=<文件>`` 的 committer 时间);
     两者都取不到才留下载时刻并告警。

用法 (仓库根执行, 与 audit 其它子命令一致)::

    python -m panshi.tool.license.audit.fetch <url> <落盘路径> [<url> <落盘路径> ...]
    python -m panshi.tool.license.audit.fetch --no-proxy <url> <落盘路径>

示例 (Rust crate 上游无许可证文件, 按 SPDX 官方 MIT 正文补录)::

    python -m panshi.tool.license.audit.fetch \
        https://raw.githubusercontent.com/spdx/license-list-data/main/text/MIT.txt \
        third_party/licenses/rust/unsafe-any-ors-1.0.0/LICENSE-MIT

退出码: 全部下载成功为 0, 任一失败为 1 (已成功的落盘不回滚, 便于断点续补)。
"""

from __future__ import annotations

import argparse
import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Sequence, Tuple
from urllib.parse import quote

from panshi import __version__

# 内地访问 GitHub 的加速代理前缀 (仅对 GitHub 域名生效, 且只加一层)
GH_PROXY = "https://v4.gh-proxy.org/"

# 命中这些主机才加代理前缀
GH_HOSTS = (
    "github.com",
    "www.github.com",
    "raw.githubusercontent.com",
    "gist.githubusercontent.com",
)

USER_AGENT = "panshi-license-audit"

# 默认超时 (秒): 代理链路偶发抖动, 太短会误判为上游缺失
DEFAULT_TIMEOUT = 30.0


def proxied_url(url: str) -> str:
    """GitHub 来源的 URL 加上 ``GH_PROXY`` 前缀; 其余与非 GitHub 来源原样返回。

    已带前缀的 URL 不再叠加, 避免 ``代理/代理/https://...`` 的双重包裹。

    :param url: 原始地址
    :return: 可能要加前缀的地址
    """
    if url.startswith(GH_PROXY):
        return url
    host = url.split("//", 1)[-1].split("/", 1)[0].split(":")[0].lower()
    if host in GH_HOSTS:
        return GH_PROXY + url
    return url


def last_modified(headers) -> datetime | None:
    """从响应头取 ``Last-Modified``; 缺失或无法解析时返回 ``None``。

    :param headers: 响应头
    :return: UTC 时刻; 取不到时为 `None`
    """
    raw = headers.get("Last-Modified") if headers else None
    if not raw:
        return None
    try:
        stamp = parsedate_to_datetime(raw)
    except (TypeError, ValueError):
        return None
    if stamp is None:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp.astimezone(timezone.utc)


def _github_target(url: str) -> Tuple[str, str, str] | None:
    """从 GitHub raw / blob URL 解析 ``(owner, repo, 文件路径)``; 非 GitHub 返回 ``None``。

    :param url: 文件地址
    :return: `(owner, repo, 文件路径)`; 非 GitHub 或形态不识别时为 `None`
    """
    parts = [p for p in url.split("//", 1)[-1].split("/") if p]
    if not parts:
        return None
    host = parts[0].split(":")[0].lower()
    if host == "raw.githubusercontent.com" and len(parts) >= 5:
        return parts[1], parts[2], "/".join(parts[4:])
    if host in ("github.com", "www.github.com") and len(parts) >= 6 and parts[3] in ("blob", "raw"):
        return parts[1], parts[2], "/".join(parts[5:])
    return None


def github_file_mtime(url: str, timeout: float = DEFAULT_TIMEOUT) -> datetime | None:
    """取该文件在 GitHub 上的末次提交时间 (committer 时间), 取不到返回 ``None``。

    ``raw.githubusercontent.com`` 不返回 ``Last-Modified``, 末次提交时间是该文件
    「最后一次被改到什么时刻」的等价口径, 比下载时刻更能代表网络资源本身。

    :param url: 文件地址
    :param timeout: 单次请求超时秒数
    :return: UTC 时刻; 非 GitHub、取不到提交或解析失败时为 `None`
    """
    target = _github_target(url)
    if target is None:
        return None
    owner, repo, path = target
    api = f"https://api.github.com/repos/{owner}/{repo}/commits?path={quote(path)}&per_page=1"
    request = urllib.request.Request(
        proxied_url(api),
        headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, ValueError):
        return None
    if not payload:
        return None
    commit = payload[0].get("commit") or {}
    for role in ("committer", "author"):
        raw = (commit.get(role) or {}).get("date")
        if not raw:
            continue
        try:
            return datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(timezone.utc)
        except ValueError:
            continue
    return None


def fetch(
    url: str,
    dest: Path,
    use_proxy: bool = True,
    timeout: float = DEFAULT_TIMEOUT,
) -> bool:
    """下载 ``url`` 到 ``dest`` 并把文件 mtime 对齐到上游 ``Last-Modified``。

    返回是否成功。失败只打印原因不抛异常, 便于批量补录时继续处理其余条目。

    :param url: 下载地址
    :param dest: 落盘路径
    :param use_proxy: 是否为 GitHub 来源加代理前缀
    :param timeout: 单次请求超时秒数
    :return: 下载成功为真
    """
    target = proxied_url(url) if use_proxy else url
    request = urllib.request.Request(target, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = response.read()
            stamp = last_modified(response.headers)
            origin = "Last-Modified"
    except (urllib.error.URLError, OSError) as exc:
        print(f"[error] 下载失败 {target}: {exc}")
        return False

    if stamp is None:
        # raw.githubusercontent.com 不透传 Last-Modified: 退取 GitHub 末次提交时间
        stamp = github_file_mtime(url, timeout=timeout)
        origin = "GitHub 末次提交时间"

    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(payload)

    if stamp is None:
        print(f"[warn] {dest} ← {target} ({len(payload)} 字节) 无 Last-Modified 且 "
              f"无法取末次提交时间, 文件时间取下载时刻")
        return True
    moment = stamp.timestamp()
    os.utime(dest, (moment, moment))
    print(f"[ok] {dest} ← {target} ({len(payload)} 字节) · "
          f"文件时间已对齐 {origin} {stamp:%Y-%m-%d %H:%M:%S} UTC")
    return True


def main(argv: Sequence[str] | None = None) -> int:
    """CLI 入口: 按成对的「地址 落盘路径」逐个下载

    :param argv: 命令行参数(不含程序名); `None` 取 `sys.argv[1:]`
    :return: 退出码 —— 全部成功为 0, 任一失败为 1
    """
    parser = argparse.ArgumentParser(
        prog="python -m panshi.tool.license.audit.fetch",
        description="许可证全文补录下载器: GitHub 来源走 gh-proxy 前缀, 落盘后按 "
                    "响应的 Last-Modified 对齐文件时间",
    )
    parser.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "pairs",
        nargs="+",
        metavar="URL DEST",
        help="成对给出的下载地址与落盘路径 (可多对)",
    )
    parser.add_argument(
        "--no-proxy",
        action="store_true",
        help="不使用 gh-proxy 前缀 (仅当来源不在 GitHub 或代理不可用时)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT,
        help=f"单次下载超时秒数 (缺省 {DEFAULT_TIMEOUT:g})",
    )
    args = parser.parse_args(argv)

    if len(args.pairs) % 2 != 0:
        parser.error("URL 与落盘路径必须成对给出")

    ok = True
    for idx in range(0, len(args.pairs), 2):
        ok = fetch(
            args.pairs[idx],
            Path(args.pairs[idx + 1]),
            use_proxy=not args.no_proxy,
            timeout=args.timeout,
        ) and ok
    return 0 if ok else 1


__all__ = [
    "GH_PROXY",
    "GH_HOSTS",
    "proxied_url",
    "last_modified",
    "github_file_mtime",
    "fetch",
    "main",
]


if __name__ == "__main__":
    raise SystemExit(main())
