# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""tzdb 引导与时区换算的用例: 固定偏移、缺口/折叠、每日探测与失败降级。

运行: python -m panshi.data.zone_test

样本由 `_tzif()` 在内存里现拼: 一个固定 +8 的时区与一个带两次 DST 转换的时区, 覆盖
缺口与折叠。**仓库不保存任何 TZif 字节** —— 二进制数据一旦入库就会与下载到的版本互相
打架。用例不出网: 探测与下载一律 patch 掉。
"""

import hashlib
import io
import json
import struct
import sys
import tempfile
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from panshi.data import tzdb, tzif, zone
from panshi.data.tzdb import TzdbError

_VERSION = "2026.6"

_SAMPLES = Path(__file__).with_name("zone_samples.json")

# 2024-03-10T07:00Z 前拨(-5 -> -4), 2024-11-03T06:00Z 回拨(-4 -> -5)
_SPRING = 1710054000
_AUTUMN = 1730613600

_EAST8 = (8 * 3600, False, "CST")
_EST = (-5 * 3600, False, "EST")
_EDT = (-4 * 3600, True, "EDT")

_failures = []


def check(name: str, condition: bool, detail: str = "") -> None:
    """记一条断言结果: 通过打印 `ok`, 失败登记并打印失败详情。

    :param name: 用例名
    :param condition: 断言结果
    :param detail: 失败时附带的说明
    """
    if condition:
        print(f"ok   {name}")
    else:
        _failures.append(name)
        print(f"FAIL {name}" + (f" | {detail}" if detail else ""))


def _tzif(
    transitions: list[tuple[int, int]],
    types: list[tuple[int, bool, str]],
    footer: str | None = None,
) -> bytes:
    """拼一个 TZif: 头 + 转移时刻 + 类型索引 + 类型记录 + 缩写。

    不带 `footer` 时是 v1, 只有 32 位块; 带 `footer` 时是 v2, 先放一份 32 位块给旧读者,
    再放 64 位块与尾部 POSIX TZ 字符串。

    :param transitions: `(Unix 时间戳, 类型下标)` 列表, 按时间升序
    :param types: `(UTC 偏移秒, 是否夏令时, 缩写)` 列表
    :param footer: POSIX TZ 字符串; `None` 表示不带尾部
    :return: TZif 字节
    """
    designations = bytearray()
    indices = []
    for _, _, name in types:
        indices.append(len(designations))
        designations += name.encode("ascii") + b"\x00"
    counts = struct.pack(">6I", 0, 0, 0, len(transitions), len(types), len(designations))

    def block(width: int) -> bytes:
        """按给定宽度拼一个数据块。"""
        body = bytearray()
        for moment, _ in transitions:
            body += struct.pack(">i" if width == 4 else ">q", moment)
        for _, kind in transitions:
            body += bytes([kind])
        for (offset, is_dst, _), index in zip(types, indices):
            body += struct.pack(">iBB", offset, 1 if is_dst else 0, index)
        body += designations
        return bytes(body)

    version = b"\x00" if footer is None else b"2"
    out = bytearray(b"TZif" + version + b"\x00" * 15 + counts + block(4))
    if footer is not None:
        out += b"TZif2" + b"\x00" * 15 + counts + block(8) + b"\n" + footer.encode("ascii") + b"\n"
    return bytes(out)


def _wheel(files: dict[str, bytes]) -> bytes:
    """在内存里拼一个 wheel(zip), 只放用例需要的条目。

    :param files: 条目名 -> 字节
    :return: zip 字节
    """
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def _synthetic_zones() -> dict[str, bytes]:
    """三个合成时区: 一个固定 +8, 一个带春季前拨与秋季回拨, 一个只有 POSIX 尾部。

    `Test/Posix` 没有转移表, 全靠尾部的 `EST5EDT,M3.2.0,M11.1.0` 决定偏移与缩写。

    :return: 时区名 -> TZif 字节
    """
    return {
        "Test/Fixed": _tzif([], [_EAST8]),
        "Test/Dst": _tzif([(_SPRING, 1), (_AUTUMN, 0)], [_EST, _EDT]),
        "Test/Posix": _tzif([], [_EST, _EDT], footer="EST5EDT,M3.2.0,M11.1.0"),
    }


def _build_root(checked: bool = True) -> Path:
    """在临时目录里铺一份"已装好"的 tzdb, 时区由 `_tzif()` 现拼。

    :param checked: 是否写入"今天已探测"的标记
    :return: 缓存根
    """
    root = Path(tempfile.mkdtemp(prefix="panshi-tzdb-"))
    zoneinfo = root / _VERSION / "tzdata" / "zoneinfo"
    zones = _synthetic_zones()
    for name, data in zones.items():
        target = zoneinfo / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    (root / _VERSION / "version").write_text(_VERSION + "\n", encoding="utf-8")
    (root / "current").write_text(_VERSION + "\n", encoding="utf-8")
    (root / _VERSION / "zones").write_text("Test/Dst\nTest/Fixed\nTest/Posix\n", encoding="utf-8")
    if checked:
        (root / "checked").write_text(datetime.now(timezone.utc).date().isoformat() + "\n", encoding="utf-8")
    return root


def _index(version: str, url: str, digest: str) -> dict:
    """拼一份最小可用的 PyPI 索引。

    :param version: 版本号
    :param url: wheel 地址
    :param digest: sha256
    :return: 索引字典
    """
    return {
        "info": {"version": version},
        "urls": [{
            "filename": f"tzdata-{version}-py2.py3-none-any.whl",
            "url": url,
            "digests": {"sha256": digest},
            "yanked": False,
        }],
    }


def _use_root(root: Path) -> None:
    """把 `tzdb.root` 指到临时目录, 并清掉 `load` 的进程内缓存。

    :param root: 缓存根
    """
    tzdb.root = lambda: root
    zone.load.cache_clear()


_ORIGINAL_ROOT = tzdb.root


def _restore() -> None:
    """恢复被替换的 `root`, 并清缓存。"""
    tzdb.root = _ORIGINAL_ROOT
    zone.load.cache_clear()


def case_zones() -> None:
    """全量入口: 清单有序、存在判断覆盖固定偏移, 缺清单时退化为扫描。"""
    root = _build_root()
    try:
        _use_root(root)
        names = zone.zones()
        check("zones 有序", list(names) == sorted(names))
        check("zones 含全部区", "Test/Fixed" in names and "Test/Dst" in names)
        check("contains 已知", zone.contains("Test/Fixed"))
        check("contains 未知", not zone.contains("Mars/Olympus"))
        check("contains 固定偏移", zone.contains("UTC") and zone.contains("Etc/GMT+8"))
        (root / _VERSION / "zones").unlink()
        check("无清单时退化扫描", "Test/Fixed" in zone.zones())
    finally:
        _restore()


def case_fixed_offset() -> None:
    """固定偏移: 不读盘, 符号按 POSIX 反着来。"""
    check("UTC 偏移为 0", zone.offset_at("UTC", 0) == 0)
    check("Etc/GMT+8 是 UTC-8", zone.offset_at("Etc/GMT+8", 0) == -8 * 3600)
    check("Etc/GMT-8 是 UTC+8", zone.offset_at("Etc/GMT-8", 0) == 8 * 3600)


def case_load() -> None:
    """从 tzdb 读取: 偏移、未知键与非法名。"""
    root = _build_root()
    try:
        _use_root(root)
        moment = datetime(2024, 7, 1, tzinfo=timezone.utc).timestamp()
        check("固定 +8", zone.offset_at("Test/Fixed", moment) == 28800)
        check("DST 夏季 -4", zone.offset_at("Test/Dst", moment) == -4 * 3600)
        try:
            zone.load("Mars/Olympus")
            check("未知键抛错", False)
        except Exception as error:  # noqa: BLE001 —— 只关心类型
            check("未知键抛错", isinstance(error, KeyError))
        for bad in ["../etc/passwd", "/abs/path", "Test\\Dst", "", "Test/../Dst"]:
            try:
                zone.load(bad)
                check(f"非法名被拒 {bad!r}", False)
            except ValueError:
                check(f"非法名被拒 {bad!r}", True)
    finally:
        _restore()


def case_classify() -> None:
    """墙钟类型: 缺口、折叠与正常。"""
    root = _build_root()
    try:
        _use_root(root)
        check("春季缺口", zone.classify_local("Test/Dst", datetime(2024, 3, 10, 2, 30)) == "gap")
        check("秋季折叠", zone.classify_local("Test/Dst", datetime(2024, 11, 3, 1, 30)) == "fold")
        check("正常时刻", zone.classify_local("Test/Dst", datetime(2024, 7, 1, 12, 0)) == "ok")
    finally:
        _restore()


def case_to_timestamp() -> None:
    """墙钟转时间戳: 缺口取跳前偏移, 普通值逐秒对齐。"""
    root = _build_root()
    try:
        _use_root(root)
        gap = zone.to_timestamp("Test/Dst", datetime(2024, 3, 10, 2, 30))
        check("缺口按 EST(-5) 解释", gap == _SPRING + 1800)
        wall = zone.to_timestamp("Test/Fixed", datetime(2024, 7, 1, 0, 0))
        check("固定 +8 当日零点", wall == datetime(2024, 6, 30, 16, 0, tzinfo=timezone.utc).timestamp())
        try:
            zone.to_timestamp("Test/Fixed", datetime.now(timezone.utc))
            check("带时区的入参被拒", False)
        except ValueError:
            check("带时区的入参被拒", True)
    finally:
        _restore()


def case_daily_skip() -> None:
    """今天已探测: 不再访问索引。"""
    root = _build_root()
    try:
        _use_root(root)
        with mock.patch.object(tzdb, "_fetch_index", side_effect=AssertionError("不该探测")) as probe:
            tzdb.ensure()
            tzdb.ensure()
        check("当天只探测零次", probe.call_count == 0)
    finally:
        _restore()


def case_refresh_failure_keeps_data() -> None:
    """刷新失败: 记日志继续用旧数据, 并把今天标记成已探测。"""
    root = _build_root(checked=False)
    try:
        _use_root(root)
        with mock.patch.object(tzdb, "_fetch_index", side_effect=TzdbError("索引 500")):
            version = tzdb.ensure()
        check("失败仍返回旧版本", version.name == _VERSION)
        check("失败也写探测标记", (root / "checked").is_file())
    finally:
        _restore()


def case_cold_start_failure() -> None:
    """冷启动失败: 抛错, 不静默降级。"""
    root = Path(tempfile.mkdtemp(prefix="panshi-tzdb-"))
    try:
        _use_root(root)
        with mock.patch.object(tzdb, "_fetch_index", side_effect=TzdbError("断网")):
            try:
                tzdb.ensure()
                check("冷启动失败抛错", False)
            except TzdbError:
                check("冷启动失败抛错", True)
        check("冷启动失败不写 current", not (root / "current").exists())
        check("冷启动失败不写 checked", not (root / "checked").exists())
    finally:
        _restore()


def case_cold_start_ignores_checked() -> None:
    """没有数据时, 哪怕今天已经写过探测标记, 也要尝试下载。"""
    root = Path(tempfile.mkdtemp(prefix="panshi-tzdb-"))
    (root / "checked").write_text(datetime.now(timezone.utc).date().isoformat() + "\n", encoding="utf-8")
    blob = _wheel({"tzdata/zoneinfo/Test/Fixed": _tzif([], [_EAST8])})
    digest = hashlib.sha256(blob).hexdigest()
    try:
        _use_root(root)
        with mock.patch.object(tzdb, "_fetch_index",
                               return_value=_index("2027.1", "https://example/a.whl", digest)) as probe:
            with mock.patch.object(tzdb, "_download", return_value=blob):
                version = tzdb.ensure()
        check("有标记但无数据仍下载", probe.call_count == 1)
        check("下载后可用", version.name == "2027.1")
    finally:
        _restore()


def case_load_triggers_download() -> None:
    """首次 `zone.load` 自己把数据拉下来, 不需要调用方先 ensure。"""
    root = Path(tempfile.mkdtemp(prefix="panshi-tzdb-"))
    blob = _wheel({"tzdata/zoneinfo/Test/Fixed": _tzif([], [_EAST8])})
    digest = hashlib.sha256(blob).hexdigest()
    try:
        _use_root(root)
        with mock.patch.object(tzdb, "_fetch_index",
                               return_value=_index("2027.1", "https://example/a.whl", digest)):
            with mock.patch.object(tzdb, "_download", return_value=blob):
                moment = datetime(2024, 7, 1, tzinfo=timezone.utc).timestamp()
                check("load 触发下载", zone.offset_at("Test/Fixed", moment) == 28800)
        check("load 后 current 就绪", (root / "current").read_text(encoding="utf-8").strip() == "2027.1")
    finally:
        _restore()


def case_managed_mode() -> None:
    """显式 `PANSHI_TZDB_DIR`: 只读, 不探测、不下载、不建目录。"""
    root = _build_root()
    try:
        _use_root(root)
        with mock.patch.object(tzdb, "managed", return_value=True):
            with mock.patch.object(tzdb, "_fetch_index", side_effect=AssertionError("托管模式不该探测")):
                version = tzdb.ensure()
        check("托管模式读现成数据", version.name == _VERSION)

        empty = Path(tempfile.mkdtemp(prefix="panshi-tzdb-"))
        _use_root(empty)
        with mock.patch.object(tzdb, "managed", return_value=True):
            with mock.patch.object(tzdb, "_fetch_index", side_effect=AssertionError("托管模式不该探测")):
                try:
                    tzdb.ensure()
                    check("托管模式缺数据报错", False)
                except TzdbError:
                    check("托管模式缺数据报错", True)
        check("托管模式不写标记", not (empty / "checked").exists() and not (empty / ".lock").exists())
    finally:
        _restore()


def case_upgrade() -> None:
    """版本更新: 校验通过后切 `current` 并保留旧目录。"""
    root = _build_root()
    blob = _wheel({
        "tzdata/zoneinfo/Test/Fixed": _tzif([], [_EAST8]),
        "tzdata/zoneinfo/README.txt": b"not a zone",
        "tzdata/zoneinfo/tzdata.zi": b"# version 2027b\n# public domain\n",
    })
    digest = hashlib.sha256(blob).hexdigest()
    try:
        _use_root(root)
        (root / "checked").unlink()
        with mock.patch.object(tzdb, "_fetch_index",
                               return_value=_index("2027.1", "https://example/a.whl", digest)):
            with mock.patch.object(tzdb, "_download", return_value=blob):
                version = tzdb.ensure()
        check("切到新版本", version.name == "2027.1")
        check("旧版本保留", (root / _VERSION / "version").is_file())
        check("current 指向新版本", (root / "current").read_text(encoding="utf-8").strip() == "2027.1")
        tree = root / "2027.1" / "tzdata" / "zoneinfo"
        check("区文件落盘", (tree / "Test" / "Fixed").is_file())
        check("非 TZif 条目跳过", not (tree / "README.txt").exists())
        check("IANA 版本落盘", (root / "2027.1" / "iana").read_text(encoding="utf-8").strip() == "2027b")
        check("iana_version 可读", tzdb.iana_version() == "2027b")
    finally:
        _restore()


def case_digest_mismatch() -> None:
    """摘要不符: 不落盘, 旧版本原样保留。"""
    root = _build_root()
    blob = _wheel({"tzdata/zoneinfo/Test/Fixed": _tzif([], [_EAST8])})
    try:
        _use_root(root)
        (root / "checked").unlink()
        with mock.patch.object(tzdb, "_fetch_index",
                               return_value=_index("2027.1", "https://example/a.whl", "0" * 64)):
            with mock.patch.object(tzdb, "_download", return_value=blob):
                version = tzdb.ensure()
        check("摘要不符保留旧版本", version.name == _VERSION)
        check("摘要不符不落新目录", not (root / "2027.1").exists())
    finally:
        _restore()


def case_zip_slip() -> None:
    """zip 条目越界: 抛错, 不留半截目录。"""
    root = Path(tempfile.mkdtemp(prefix="panshi-tzdb-"))
    blob = _wheel({
        "tzdata/zoneinfo/Test/Fixed": _tzif([], [_EAST8]),
        "tzdata/zoneinfo/../../evil.txt": b"boom",
    })
    digest = hashlib.sha256(blob).hexdigest()
    try:
        _use_root(root)
        with mock.patch.object(tzdb, "_fetch_index",
                               return_value=_index("2027.1", "https://example/a.whl", digest)):
            with mock.patch.object(tzdb, "_download", return_value=blob):
                try:
                    tzdb.ensure()
                    check("越界条目被拒", False)
                except TzdbError:
                    check("越界条目被拒", True)
        check("越界不留半截目录", not (root / "2027.1.part").exists())
        check("越界不写 current", not (root / "current").exists())
    finally:
        _restore()


def case_offset_seconds() -> None:
    """偏移一律返回整秒, 不返回 timedelta。"""
    root = _build_root()
    try:
        _use_root(root)
        moment = datetime(2024, 1, 15, tzinfo=timezone.utc).timestamp()
        value = zone.offset_at("Test/Dst", moment)
        check("冬季 -5 小时", value == -5 * 3600 and isinstance(value, int))
        check("时间戳不漂移", zone.to_timestamp("Test/Fixed", datetime(2024, 1, 1)) == 1704038400)
    finally:
        _restore()


def case_offset_info() -> None:
    """偏移、缩写与 DST 标志: 类型记录、转移点两侧与 POSIX 尾部。"""
    root = _build_root()
    try:
        _use_root(root)
        fixed = zone.offset_info("Test/Fixed", 0)
        check("固定偏移的缩写", fixed == tzif.OffsetInfo(28800, "CST", False), str(fixed))
        winter = zone.offset_info("Test/Dst", 1704038400)
        check("冬季缩写", winter == tzif.OffsetInfo(-5 * 3600, "EST", False), str(winter))
        summer = zone.offset_info("Test/Dst", 1720000000)
        check("夏季缩写与 DST", summer == tzif.OffsetInfo(-4 * 3600, "EDT", True), str(summer))
        before = zone.offset_info("Test/Dst", _SPRING - 1)
        check("前拨前一刻", before == tzif.OffsetInfo(-5 * 3600, "EST", False), str(before))
        at = zone.offset_info("Test/Dst", _SPRING)
        check("前拨当刻", at == tzif.OffsetInfo(-4 * 3600, "EDT", True), str(at))
        early = zone.offset_info("Test/Dst", 0)
        check("首条转移之前取标准记录", early == tzif.OffsetInfo(-5 * 3600, "EST", False), str(early))

        footer_winter = zone.offset_info("Test/Posix", 1710000000)
        check("尾部规则冬季", footer_winter == tzif.OffsetInfo(-5 * 3600, "EST", False), str(footer_winter))
        footer_summer = zone.offset_info("Test/Posix", 1720000000)
        check("尾部规则夏季", footer_summer == tzif.OffsetInfo(-4 * 3600, "EDT", True), str(footer_summer))
        footer_end = zone.offset_info("Test/Posix", 1730613599)
        check("尾部规则回拨前一刻", footer_end == tzif.OffsetInfo(-4 * 3600, "EDT", True), str(footer_end))
        footer_after = zone.offset_info("Test/Posix", 1730613600)
        check("尾部规则回拨当刻", footer_after == tzif.OffsetInfo(-5 * 3600, "EST", False), str(footer_after))

        check("UTC 缩写", zone.offset_info("UTC", 0) == tzif.OffsetInfo(0, "UTC", False))
        check("Etc/GMT+8 缩写", zone.offset_info("Etc/GMT+8", 0) == tzif.OffsetInfo(-8 * 3600, "-08", False))
        check("Etc/GMT-8 缩写", zone.offset_info("Etc/GMT-8", 0) == tzif.OffsetInfo(8 * 3600, "+08", False))

        moment = datetime(2024, 7, 1, 12, 0, tzinfo=zone.load("Test/Posix"))
        check("tzinfo 缩写", moment.tzname() == "EDT" and moment.dst() == timedelta(hours=1))
        check("tzinfo 偏移", zone.offset_at("Test/Posix", 1720000000) == -4 * 3600)
    finally:
        _restore()


def case_tzif_errors() -> None:
    """畸形字节必须报错, 不返回半截结果。"""
    data = _tzif([(_SPRING, 1), (_AUTUMN, 0)], [_EST, _EDT])
    cases = {
        "太短": data[:20],
        "魔数不符": b"TZIX" + data[4:],
        "头部截断": data[:44],
        "类型数越界": data[:40] + struct.pack(">I", 0) + data[44:],
        "缩写下标越界": data[:-1] + b"\xff",
    }
    for label, blob in cases.items():
        try:
            zone.tzif.Tzif.parse("Bad", blob)
            check(f"畸形 TZif 被拒 {label}", False)
        except ValueError:
            check(f"畸形 TZif 被拒 {label}", True)


def case_load_posix() -> None:
    """POSIX TZ 字符串: 固定偏移、换季规则、方括号名与非法输入。"""
    check("POSIX 固定偏移", zone.load_posix("CST-8").offset_info(0) == tzif.OffsetInfo(28800, "CST", False))
    rule = zone.load_posix("EST5EDT,M3.2.0,M11.1.0")
    check("POSIX 夏季", rule.offset_info(1720000000) == tzif.OffsetInfo(-4 * 3600, "EDT", True))
    check("POSIX 冬季", rule.offset_info(1710000000) == tzif.OffsetInfo(-5 * 3600, "EST", False))
    angled = zone.load_posix("<+0330>-3:30")
    check("POSIX 方括号名", angled.offset_info(0) == tzif.OffsetInfo(12600, "+0330", False))
    moment = datetime(2024, 7, 1, 12, 0, tzinfo=rule)
    check("POSIX 可交给 datetime", moment.utcoffset() == timedelta(hours=-4) and moment.tzname() == "EDT")
    for bad in ["", "EST", "EST5EDT", "CST-8x", "EST5EDT,M3.2.0"]:
        try:
            zone.load_posix(bad)
            check(f"非法 POSIX 被拒 {bad!r}", False)
        except ValueError:
            check(f"非法 POSIX 被拒 {bad!r}", True)


def case_transitions() -> None:
    """规则变化的时刻: 转移表、尾部规则、固定偏移与区间边界。"""
    root = _build_root()
    try:
        _use_root(root)
        year = (1704067200, 1735689600)
        check("转移表区间", zone.transitions("Test/Dst", *year) == (_SPRING, _AUTUMN))
        check("尾部规则区间", zone.transitions("Test/Posix", *year) == (_SPRING, _AUTUMN))
        check("固定偏移无转移", zone.transitions("Test/Fixed", 0, 4102444800) == ())
        check("空区间", zone.transitions("Test/Dst", _SPRING, _SPRING) == ())
        check("起点含", zone.transitions("Test/Dst", _SPRING, _AUTUMN) == (_SPRING,))
        check("起点后不含", zone.transitions("Test/Dst", _SPRING + 1, _AUTUMN + 1) == (_AUTUMN,))
    finally:
        _restore()


def case_samples(write: bool = False) -> None:
    """跨语言对拍样本: 期望值只由本模块生成, 其它语言读同一份 JSON。

    :param write: 为真时把样本写入 `zone_samples.json`
    """
    samples = _sample_data()
    if write:
        _SAMPLES.write_text(
            json.dumps(samples, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
        )
        check("样本已写入", True)
        return
    if not _SAMPLES.is_file():
        check("样本文件存在", False, "先运行 python -m panshi.data.zone_test --write-samples")
        return
    expected = json.loads(_SAMPLES.read_text(encoding="utf-8"))
    check("样本与当前实现一致", samples == expected)


def _sample_data() -> dict:
    """按当前实现算出对拍样本。

    :return: 时区名、TZif 摘要、偏移、墙钟与缩写用例
    """
    zones = _synthetic_zones()
    root = _build_root()
    try:
        _use_root(root)
        offsets = [
            {"zone": name, "timestamp": moment, "offset": zone.offset_at(name, moment)}
            for name, moment in [
                ("Test/Fixed", 0),
                ("Test/Fixed", 1704038400),
                ("Test/Dst", 0),
                ("Test/Dst", 1720000000),
                ("Test/Dst", 1730613600),
            ]
        ]
        civils = []
        for name, civil in [
            ("Test/Dst", datetime(2024, 3, 10, 2, 30)),
            ("Test/Dst", datetime(2024, 11, 3, 1, 30)),
            ("Test/Dst", datetime(2024, 7, 1, 12, 0)),
        ]:
            civils.append({
                "zone": name,
                "civil": [civil.year, civil.month, civil.day, civil.hour, civil.minute, civil.second],
                "kind": zone.classify_local(name, civil),
                "timestamp": zone.to_timestamp(name, civil),
            })
        infos = []
        for name, moment in [
            ("Test/Fixed", 0),
            ("Test/Dst", 0),
            ("Test/Dst", 1704038400),
            ("Test/Dst", 1720000000),
            ("Test/Dst", _SPRING - 1),
            ("Test/Dst", _SPRING),
            ("Test/Dst", _AUTUMN - 1),
            ("Test/Dst", _AUTUMN),
            ("Test/Posix", 1710000000),
            ("Test/Posix", 1720000000),
            ("Test/Posix", _AUTUMN - 1),
            ("Test/Posix", _AUTUMN),
            ("Test/Posix", 4102444800),
            ("UTC", 0),
            ("Etc/GMT+8", 0),
            ("Etc/GMT-8", 0),
        ]:
            info = zone.offset_info(name, moment)
            infos.append({
                "zone": name,
                "timestamp": moment,
                "offset": info.offset,
                "abbreviation": info.abbreviation,
                "isdst": info.isdst,
            })
        posix = []
        for spec, moment in [
            ("CST-8", 0),
            ("EST5EDT,M3.2.0,M11.1.0", 1710000000),
            ("EST5EDT,M3.2.0,M11.1.0", 1720000000),
            ("<+0330>-3:30", 0),
        ]:
            info = zone.load_posix(spec).offset_info(moment)
            posix.append({
                "spec": spec,
                "timestamp": moment,
                "offset": info.offset,
                "abbreviation": info.abbreviation,
                "isdst": info.isdst,
            })
        transitions = []
        for name, start, end in [
            ("Test/Dst", 1704067200, 1735689600),
            ("Test/Posix", 1704067200, 1735689600),
            ("Test/Fixed", 0, 4102444800),
        ]:
            transitions.append({
                "zone": name,
                "start": start,
                "end": end,
                "times": list(zone.transitions(name, start, end)),
            })
        return {
            "zones": sorted(zones),
            "sha256": {name: hashlib.sha256(data).hexdigest() for name, data in zones.items()},
            "offsets": offsets,
            "civils": civils,
            "infos": infos,
            "posix": posix,
            "transitions": transitions,
        }
    finally:
        _restore()


def main() -> int:
    """跑全部用例。

    :return: 全过为 0, 有失败为 1
    """
    if "--write-samples" in sys.argv:
        case_samples(write=True)
        return 0
    case_zones()
    case_fixed_offset()
    case_load()
    case_classify()
    case_to_timestamp()
    case_daily_skip()
    case_refresh_failure_keeps_data()
    case_cold_start_failure()
    case_cold_start_ignores_checked()
    case_load_triggers_download()
    case_managed_mode()
    case_upgrade()
    case_digest_mismatch()
    case_zip_slip()
    case_offset_seconds()
    case_offset_info()
    case_tzif_errors()
    case_load_posix()
    case_transitions()
    case_samples()
    print()
    if _failures:
        print(f"FAILED: {len(_failures)} 项 -> {', '.join(_failures)}")
        return 1
    print("all passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
