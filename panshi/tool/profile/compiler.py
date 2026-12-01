# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""从可执行文件猜编译器家族.

只做启发式扫描, 不解析完整 ELF/PE/Mach-O:

- ELF/PE 里的 `.comment`、调试字符串常带 `GCC: (` 或 `clang version`;
- MSVC 的 PE 有 `Rich` 头、`VC\\Tools\\MSVC` 的 PDB 路径与 `Microsoft` 链接器字符串;
- Go 有 build id, Rust 有 `rustc` / `rust_eh_personality` 字样.

结论带置信度; 多个家族同时命中时按"更具体优先"(MSVC → Rust/Go → clang → GCC)并降级.
二进制判断只作提示, PGO 的最终依据仍是编译命令与 profile 格式.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from .errors import ProfileError

_MARKERS = (
    ("rust", (b"rustc", b"rust_eh_personality")),
    ("go", (b"Go build ID:", b".note.go.buildid")),
    ("msvc", (b"VC\\Tools\\MSVC", b"Microsoft (R) Optimizing Compiler", b"Microsoft Linker")),
    ("clang", (b"clang version", b"clang-cl")),
    ("gcc", (b"GCC: (",)),
)


@dataclass(frozen=True, slots=True)
class CompilerReport:
    """一次二进制扫描的结果.

    :param format: `elf` / `pe` / `macho` / `unknown`
    :param family: `clang` / `gcc` / `msvc` / `rust` / `go` / `unknown`
    :param confidence: `high` / `medium` / `low` / `none`
    :param evidence: 命中的可读字符串, 最多 5 条
    """

    format: str
    family: str
    confidence: str
    evidence: tuple[str, ...]

    def as_dict(self) -> dict[str, object]:
        """转成可 JSON 序列化的字典.

        :return: 字段与构造参数同名
        """
        return {
            "format": self.format,
            "family": self.family,
            "confidence": self.confidence,
            "evidence": list(self.evidence),
        }


def detect_format(data: bytes) -> str:
    """按魔数判断可执行文件格式.

    :param data: 文件字节
    :return: `elf` / `pe` / `macho` / `unknown`
    """
    if data[:4] == b"\x7fELF":
        return "elf"
    if data[:2] == b"MZ":
        offset = int.from_bytes(data[0x3C:0x40], "little") if len(data) >= 0x40 else 0
        if data[offset : offset + 4] == b"PE\x00\x00":
            return "pe"
        return "mz"
    if data[:4] in {
        b"\xfe\xed\xfa\xce",
        b"\xce\xfa\xed\xfe",
        b"\xfe\xed\xfa\xcf",
        b"\xcf\xfa\xed\xfe",
        b"\xca\xfe\xba\xbe",
        b"\xbe\xba\xfe\xca",
    }:
        return "macho"
    return "unknown"


def _string_at(data: bytes, index: int, marker: bytes) -> str:
    """取命中位置所在的可读片段.

    :param data: 文件字节
    :param index: 命中偏移
    :param marker: 命中的标记
    :return: 去首尾空白的可读字符串
    """
    window = data[max(0, index - 160) : index + 240]
    for part in window.split(b"\x00"):
        if marker in part:
            text = part.decode("utf-8", errors="replace")
            text = "".join(char for char in text if 0x20 <= ord(char) < 0x7F).strip()
            if text:
                return text[:300]
    return marker.decode("ascii", errors="replace")


def _evidence(data: bytes, markers: tuple[bytes, ...]) -> list[str]:
    """收集一族标记的可读证据.

    :param data: 文件字节
    :param markers: 该家族的标记
    :return: 去重后的证据列表
    """
    found: list[str] = []
    for marker in markers:
        index = data.find(marker)
        if index >= 0:
            text = _string_at(data, index, marker)
            if text not in found:
                found.append(text)
    return found


def _pe_linker_version(data: bytes) -> int | None:
    """读 PE Optional Header 的 Linker Version 主版本.

    :param data: 文件字节
    :return: 主版本; 不是 PE 或读不到时为 `None`
    """
    if detect_format(data) != "pe":
        return None
    try:
        offset = int.from_bytes(data[0x3C:0x40], "little")
        optional = offset + 24
        return data[optional + 2]
    except (IndexError, ValueError):
        return None


def _rich_header(data: bytes) -> bool:
    """PE 的 DOS stub 与 PE 头之间是否有 MSVC 的 `Rich` 签名.

    :param data: 文件字节
    :return: 有 `Rich` 且位置在 PE 头之前为真
    """
    if detect_format(data) != "pe":
        return False
    offset = int.from_bytes(data[0x3C:0x40], "little")
    return data.find(b"Rich", 0, offset) >= 0


def detect_bytes(data: bytes) -> CompilerReport:
    """从字节扫描编译器家族.

    :param data: 可执行文件字节
    :return: 扫描结果
    """
    file_format = detect_format(data)
    hits: dict[str, list[str]] = {}
    for family, markers in _MARKERS:
        evidence = _evidence(data, markers)
        if evidence:
            hits[family] = evidence
    if _rich_header(data):
        hits.setdefault("msvc", []).append("PE Rich header")
    linker = _pe_linker_version(data)
    if linker is not None and linker >= 14 and "msvc" in hits:
        hits["msvc"].append(f"PE linker version {linker}")

    family = "unknown"
    for candidate in ("rust", "go", "msvc", "clang", "gcc"):
        if candidate in hits:
            family = candidate
            break
    if family == "unknown":
        return CompilerReport(file_format, "unknown", "none", ())
    evidence = []
    for item in hits[family]:
        if item not in evidence:
            evidence.append(item)
    others = [name for name in hits if name != family]
    confidence = "high"
    if family == "msvc" and not any("VC\\Tools\\MSVC" in item or "Microsoft" in item for item in evidence):
        confidence = "medium"
    if family == "gcc" and "clang" in hits:
        confidence = "medium"
    if others and family in {"gcc", "clang"}:
        confidence = "medium"
    return CompilerReport(file_format, family, confidence, tuple(evidence[:5]))


def detect(path: str | os.PathLike[str]) -> CompilerReport:
    """读取文件并扫描编译器家族.

    :param path: 可执行文件路径
    :return: 扫描结果
    :raises ProfileError: 文件读不到或为空
    """
    target = Path(path)
    try:
        data = target.read_bytes()
    except OSError as error:
        raise ProfileError(f"无法读取二进制 {path}: {error}") from error
    if not data:
        raise ProfileError(f"二进制为空: {path}")
    return detect_bytes(data)
