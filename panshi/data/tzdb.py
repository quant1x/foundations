# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""tzdb 引导: 缓存目录、每日探测、下载、校验与原子替换。

数据锚点是 PyPI 的 `tzdata` wheel —— 里面是 zic 编译好的 TZif, 本机不需要 zic。
引导只做五件事:

1. **定位**: 缓存根取 `.env` / 环境变量 `PANSHI_TZDB_DIR`, 未设则 `<homedir>/.quant1x/meta/tzdb`;
2. **探测**: 每天最多一次, 读 PyPI 的 JSON 索引取最新版本, 与 `current` 比对;
3. **下载**: 只取 `none-any` 的 wheel, 按同一次响应给出的 sha256 校验;
4. **落盘**: 解到 `<版本>.part`, 写完 `version` 哨兵后整体改名, 再原子替换 `current`;
5. **失败**: 已有可用版本时记日志继续用旧数据; 冷启动失败抛 [`TzdbError`][], 不退回系统 tzdb。

显式设置了 `PANSHI_TZDB_DIR` 时进入**托管模式**: 目录由运维提供, 本模块只读, 不探测、不下载、
不建目录。

并发用 `<根>/.lock` 抢锁, 抢不到就等; 超过 `LOCK_STALE_SECONDS` 的锁视为陈旧并清理。

实现模块, 不作为公开 API; 与 Rust `panshi::data::tzdb` 同名同职。文件名不带下划线是
刻意的: 模块路径要跨语言同构, 而 Go 会忽略 `_` 开头的目录、C++ 保留全局作用域的 `_` 前缀。
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import shutil
import time
import urllib.request
import zipfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from mpr.base.dotenv import env
from mpr.base.filesystem import homedir, write_text_atomic

__all__: list[str] = []
"""实现模块: 不导出任何名字, 调用方只经 `panshi.data.zone` 使用。"""

INDEX_URL = "https://pypi.org/pypi/tzdata/json"
"""PyPI 的 JSON 索引: 每天读几 KB, 用来判断有没有新版本。"""

TIMEOUT_SECONDS = 20
"""单次 HTTP 的超时; 超时与 5xx 一样按"这次没成功"处理, 第二天再试。"""

LOCK_TIMEOUT_SECONDS = 30
"""等锁的上限。超过就报错, 由调用方决定跳过这次刷新还是冷启动失败。"""

LOCK_STALE_SECONDS = 600
"""锁文件的存活上限: 进程崩溃留下的锁超过这个时间就被清理。"""

ZONEINFO_PREFIX = "tzdata/zoneinfo/"
"""wheel 里时区树的根; 其余条目(`__init__.py`、`*.tab`)不取。"""

ZONES_FILE = "tzdata/zones"
"""wheel 里的时区名清单: 598 行, 未排序, 作为 `zone.zones()` 的权威来源。"""

ZONES_LIST = "zones"
"""落到 `<版本>/zones` 的清单文件名。"""

CURRENT_FILE = "current"
VERSION_FILE = "version"
CHECKED_FILE = "checked"
IANA_FILE = "iana"
"""IANA 版本号(如 `2026f`): 取自 wheel 内 `tzdata.zi` 的首行, 供审计对着问。"""

_USER_AGENT = "panshi (+https://codeberg.org/quant1x/foundations)"
_LOGGER = logging.getLogger(__name__)


class TzdbError(RuntimeError):
    """tzdb 无法就绪: 冷启动下载失败、摘要不符、wheel 结构异常或等锁超时。"""


def root() -> Path:
    """缓存根: `PANSHI_TZDB_DIR` 优先, 否则取 `<homedir>/.quant1x/meta/tzdb`。

    `homedir()` 认 `PANSHI_HOME` / `HOME` / `USERPROFILE`, 与 `mpr.base` 的其余数据根同源。
    这里不直接读 `mpr.base.base.config.meta_path`: 那条路径会 import PyYAML, 而运行时
    依赖只有 `holidays` 与 `requests`。

    :return: 缓存根目录(可能尚未创建)
    """
    override = env("PANSHI_TZDB_DIR")
    if override:
        return Path(override).expanduser()
    return Path(homedir()) / ".quant1x" / "meta" / "tzdb"


def zoneinfo_dir() -> Path:
    """时区树目录: 形如 `<根>/<版本>/tzdata/zoneinfo`, 首次调用可能触发下载。

    :return: TZif 目录
    :raises TzdbError: 冷启动且下载失败
    """
    return ensure() / "tzdata" / "zoneinfo"


def managed() -> bool:
    """是否运维托管: 显式设置了 `PANSHI_TZDB_DIR` 即为是。

    托管目录由运维预置, 本模块只读: 不探测、不下载、不建目录。这条规则让离线部署与
    "生产环境不得直连外网"的合规要求可同时成立, 不需要额外的开关。

    :return: 托管为真
    """
    return bool(env("PANSHI_TZDB_DIR"))


def ensure() -> Path:
    """保证有一份可用数据, 返回版本目录。

    有两种路径:

    - 托管模式: 只读 `PANSHI_TZDB_DIR`, 不探测、不下载; 缺数据直接抛错;
    - 没有版本: **每次调用都尝试下载**, 不受 `checked` 约束 —— 探测标记只证明"试过一天",
      不能代替数据; 下载失败抛 [`TzdbError`][], 不返回 `UTC` 把"没数据"伪装成"该地区就是 UTC";
    - 已有版本: 今天没检查过就尽力刷新一次; **刷新失败只记日志**, 照常返回旧数据。

    :return: 版本目录, 形如 `<根>/2026.6`
    :raises TzdbError: 冷启动失败
    """
    base = root()
    if managed():
        version = _current(base)
        if version is None:
            raise TzdbError(
                f"{base} 是运维托管的目录, 但没有可用版本: "
                f"需要 {CURRENT_FILE} 与 <版本>/{VERSION_FILE}"
            )
        return base / version

    base.mkdir(parents=True, exist_ok=True)

    # 冷启动不看 `checked`: 本机没有数据时, 每次调用都必须尝试下载 —— 上一轮的探测标记
    # 只能证明"试过", 不能代替数据。只有拿到数据才会写 `checked`。
    if _current(base) is None:
        try:
            _refresh(base)
        except Exception as error:
            # 等锁超时或下载失败时, 另一个进程可能刚把数据装好, 再确认一次
            version = _current(base)
            if version is not None:
                return base / version
            raise TzdbError(
                f"tzdb 尚未初始化, 且下载失败: {error}; "
                f"离线环境可把解压好的 zoneinfo 放到 {base}, 并用 {CURRENT_FILE} 指向它"
            ) from error
        return _version_dir()

    if not _checked_today(base):
        try:
            _refresh(base)
        except Exception as error:
            _LOGGER.warning("tzdb 刷新失败, 继续使用 %s: %s", _current(base), error)
            _mark_checked(base)
    return _version_dir()


def iana_version() -> str:
    """当前版本的 IANA 版本号(如 `2026f`); 未记录或尚未就绪时为空串。

    与 wheel 版本(`2026.6`)不是一回事: 前者是数据集自身的版本, 后者是 PyPI 包版本。

    :return: IANA 版本号; 没有可用版本时为空串
    """
    base = root()
    version = _current(base)
    if version is None:
        return ""
    return _read_text(base / version / IANA_FILE).strip()


def _version_dir() -> Path:
    """取当前版本目录; 没有可用版本时抛错。

    :return: `<根>/<版本>`
    :raises TzdbError: `current` 缺失或指向的目录不完整
    """
    base = root()
    version = _current(base)
    if version is None:
        raise TzdbError(f"tzdb 尚未就绪: {base}")
    return base / version


def _current(base: Path) -> str | None:
    """读 `current` 指向的版本; 目录不完整时视为没有。

    只有 `<版本>/version` 的内容与版本名一致才算装好 —— `version` 是最后写入的哨兵,
    少了它就说明上次解压中途失败。

    :param base: 缓存根
    :return: 版本名; 没有可用版本时为 `None`
    """
    text = _read_text(base / CURRENT_FILE)
    if not text:
        return None
    version = text.splitlines()[0].strip()
    if not version or "/" in version or "\\" in version or version in (".", ".."):
        return None
    if _read_text(base / version / VERSION_FILE).strip() != version:
        return None
    return version


def _read_text(path: Path) -> str:
    """读 UTF-8 文本; 文件不存在或读不到时返回空串。

    :param path: 目标文件
    :return: 文件内容; 失败时为空串
    """
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def _checked_today(base: Path) -> bool:
    """今天是否已经探测过(成功或失败都算)。

    :param base: 缓存根
    :return: `checked` 里的日期等于今天(UTC)为真
    """
    text = _read_text(base / CHECKED_FILE).strip()
    return text == datetime.now(timezone.utc).date().isoformat()


def _mark_checked(base: Path) -> None:
    """记下"今天已探测过", 失败与成功都写, 避免每次调用都重试。

    :param base: 缓存根
    """
    try:
        write_text_atomic(str(base / CHECKED_FILE), datetime.now(timezone.utc).date().isoformat() + "\n")
    except OSError as error:
        _LOGGER.warning("写入 tzdb 探测标记失败: %s", error)


@contextmanager
def _lock(base: Path) -> Iterator[None]:
    """抢 `<根>/.lock`; 抢不到就等, 陈旧锁直接清理。

    :param base: 缓存根
    :return: 上下文管理器
    :raises TzdbError: 等待超过 `LOCK_TIMEOUT_SECONDS`
    """
    path = base / ".lock"
    deadline = time.monotonic() + LOCK_TIMEOUT_SECONDS
    handle = -1
    while True:
        try:
            handle = os.open(path, os.O_CREAT | os.O_EXCL | os.O_RDWR)
            break
        except FileExistsError:
            if _lock_is_stale(path):
                _unlink(path)
                continue
            if time.monotonic() >= deadline:
                raise TzdbError(f"等待 tzdb 锁超时: {path}")
            time.sleep(0.1)
    try:
        yield
    finally:
        os.close(handle)
        _unlink(path)


def _lock_is_stale(path: Path) -> bool:
    """锁文件是否已过期。

    :param path: 锁文件
    :return: 存在时间超过 `LOCK_STALE_SECONDS` 为真
    """
    try:
        return time.time() - path.stat().st_mtime > LOCK_STALE_SECONDS
    except OSError:
        return False


def _unlink(path: Path) -> None:
    """删文件, 不存在或删不掉都忽略。

    :param path: 目标文件
    """
    try:
        path.unlink()
    except OSError:
        pass


def _refresh(base: Path) -> None:
    """在锁内完成"探测 → 下载 → 校验 → 换目录"。

    加锁后重新读一次 `current` 与探测标记: 别的进程可能刚刚装好。

    :param base: 缓存根
    """
    with _lock(base):
        current = _current(base)
        if current is not None and _checked_today(base):
            return
        index = _fetch_index()
        version = str(index["info"]["version"]).strip()
        if not version:
            raise TzdbError("PyPI 索引里没有版本号")
        if current == version:
            _mark_checked(base)
            return
        url, digest = _pick_wheel(index)
        blob = _download(url)
        actual = hashlib.sha256(blob).hexdigest()
        if actual != digest:
            raise TzdbError(f"wheel 摘要不符: 期望 {digest}, 实际 {actual}")
        _install(base, version, blob)
        _mark_checked(base)


def _fetch_index() -> dict[str, Any]:
    """读 PyPI 的 JSON 索引。

    :return: 解析后的索引
    :raises TzdbError: 响应不是合法 JSON 或缺少必要字段
    """
    raw = _download(INDEX_URL)
    try:
        index = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise TzdbError(f"索引不是合法 JSON: {error}") from error
    if not isinstance(index, dict) or "info" not in index or "urls" not in index:
        raise TzdbError("索引缺少 info / urls")
    return index


def _pick_wheel(index: dict[str, Any]) -> tuple[str, str]:
    """从索引里挑一个 wheel, 返回地址与 sha256。

    只认 `none-any` 的纯 Python wheel, 跳过 yanked。

    :param index: PyPI 索引
    :return: `(url, sha256)`
    :raises TzdbError: 没有可用的 wheel
    """
    for item in index.get("urls") or []:
        filename = str(item.get("filename", ""))
        if not filename.endswith("-none-any.whl") or item.get("yanked"):
            continue
        url = str(item.get("url", ""))
        digest = str((item.get("digests") or {}).get("sha256", "")).lower()
        if url and digest:
            return url, digest
    raise TzdbError("索引里没有可用的 tzdata wheel")


def _download(url: str) -> bytes:
    """取一个 URL 的全部字节。

    :param url: 目标地址
    :return: 响应体
    :raises TzdbError: 传输失败
    """
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return response.read()
    except OSError as error:
        raise TzdbError(f"下载失败 {url}: {error}") from error


def _install(base: Path, version: str, blob: bytes) -> None:
    """把 wheel 解到 `<版本>.part`, 原子改名, 再切换 `current`。

    同版本目录已存在时不再覆盖: 内容按版本名唯一, 重复解压只会打断正在读的进程。

    :param base: 缓存根
    :param version: wheel 版本
    :param blob: wheel 字节
    :raises TzdbError: wheel 结构异常或条目越过 `tzdata/zoneinfo/`
    """
    final = base / version
    if (final / VERSION_FILE).is_file():
        write_text_atomic(str(base / CURRENT_FILE), version + "\n")
        return

    part = base / f"{version}.part"
    shutil.rmtree(part, ignore_errors=True)
    zoneinfo = part / "tzdata" / "zoneinfo"
    zoneinfo.mkdir(parents=True, exist_ok=True)
    iana = ""
    listed: list[str] = []
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as archive:
            for entry in archive.infolist():
                if entry.is_dir():
                    continue
                if entry.filename == ZONES_FILE:
                    with archive.open(entry) as source:
                        listed = _zones_of(source.read())
                    continue
                if not entry.filename.startswith(ZONEINFO_PREFIX):
                    continue
                relative = entry.filename[len(ZONEINFO_PREFIX):]
                _guard(relative)
                with archive.open(entry) as source:
                    data = source.read()
                if relative == "tzdata.zi":
                    iana = _iana_of(data)
                    continue
                # 只落 TZif: 树里还混着 `__init__.py`、`*.tab` 与 `leapseconds` 等辅助文件
                if not data.startswith(b"TZif"):
                    continue
                target = zoneinfo.joinpath(*relative.split("/"))
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
        if iana:
            write_text_atomic(str(part / IANA_FILE), iana + "\n")
        if listed:
            write_text_atomic(str(part / ZONES_LIST), "\n".join(listed) + "\n")
        write_text_atomic(str(part / VERSION_FILE), version + "\n")
        os.replace(part, final)
    except BaseException:
        shutil.rmtree(part, ignore_errors=True)
        raise
    write_text_atomic(str(base / CURRENT_FILE), version + "\n")


def _iana_of(source: bytes) -> str:
    """从 `tzdata.zi` 里取 IANA 版本号。

    :param source: `tzdata.zi` 的内容
    :return: 版本号; 认不出时为空串
    """
    for line in source.decode("utf-8", errors="replace").splitlines():
        if line.startswith("# version "):
            return line[len("# version "):].strip()
    return ""


def _zones_of(source: bytes) -> list[str]:
    """从 wheel 的 `tzdata/zones` 清单取时区名: 去空行与注释, 去重后排序。

    :param source: 清单内容
    :return: 排序后的时区名
    """
    names = {
        line.strip()
        for line in source.decode("utf-8", errors="replace").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }
    return sorted(names)


def _guard(relative: str) -> None:
    """校验 wheel 内的相对路径, 拒绝越界与跨盘符。

    :param relative: 去掉 `tzdata/zoneinfo/` 前缀之后的条目名
    :raises TzdbError: 空、绝对路径、含反斜杠 / 冒号, 或带 `.` / `..` 段
    """
    if not relative or relative.startswith("/") or "\\" in relative or ":" in relative:
        raise TzdbError(f"wheel 条目越界: {relative!r}")
    if any(part in ("", ".", "..") for part in relative.split("/")):
        raise TzdbError(f"wheel 条目越界: {relative!r}")
