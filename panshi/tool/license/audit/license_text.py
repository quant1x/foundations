# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""许可证正文的共用解析 (各语言 handler 共用).

只做与语言无关的文本提取: 从许可证全文里取版权行, 供组件表的「版权 / 主页」
列自动填写; 取不到时返回空串, 由 notices/todo 决定是否登记待办。
"""

import re
import urllib.request
from pathlib import Path

from .fetch import proxied_url

# 上游没随包附带许可证文本时, 按 SPDX 类型取官方文本
SPDX_TEXT_URL = "https://raw.githubusercontent.com/spdx/license-list-data/main/text/{}.txt"
FETCH_TIMEOUT = 15.0
USER_AGENT = "panshi-license-audit"
_SPDX_ID = re.compile(r"^[A-Za-z0-9.+-]+$")
_SPDX_ALIAS = {
    "apache software license": "Apache-2.0",
    "Apache 2.0": "Apache-2.0",
    "mit license": "MIT",
    "bsd license": "BSD-3-Clause",
    "isc license": "ISC",
    "mozilla public license 2.0 (mpl 2.0)": "MPL-2.0",
}

# 行首的 Copyright 声明
_COPYRIGHT = re.compile(r"^\s*Copyright\b[^\n]*", re.IGNORECASE | re.MULTILINE)
# 版权声明的开头: Copyright (c) / © / 年份; 排除折行后的 "copyright notice ..."
_COPYRIGHT_START = re.compile(
    r"^copyright\s*(?:\(c\)|©|(?:\d{4}[\d-]*))\s*", re.IGNORECASE
)


def read_texts(files: list) -> list:
    """读一组许可证文件的全文

    :param files: 许可证文件路径列表
    :return: 文件全文列表
    """
    return [Path(f).read_text(encoding="utf-8", errors="replace") for f in files]


def spdx_id(license_type: str) -> str:
    """把许可证类型原文归一成 SPDX 短标识

    :param license_type: 元数据里的许可证类型原文
    :return: SPDX 标识; 不是可识别的短标识时为空串
    """
    text = (license_type or "").strip()
    if text.lower() in _SPDX_ALIAS:
        return _SPDX_ALIAS[text.lower()]
    return text if _SPDX_ID.match(text) else ""


def fetch_spdx_text(license_type: str) -> tuple:
    """按 SPDX 标识取官方许可证全文 (GitHub 来源走代理)

    :param license_type: 元数据里的许可证类型原文
    :return: `(SPDX 标识, 全文)`; 类型不可识别或下载失败时为两个空串
    """
    spdx = spdx_id(license_type)
    if not spdx:
        return "", ""
    url = proxied_url(SPDX_TEXT_URL.format(spdx))
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=FETCH_TIMEOUT) as response:
            return spdx, response.read().decode("utf-8", errors="replace")
    except OSError:
        return "", ""


def copyright_notice(texts: list) -> str:
    """从许可证正文提取版权行

    只认 ``Copyright (c)`` / © / 年份开头的行 (避免把正文折行后的
    "copyright notice ..." 与 "COPYRIGHT HOLDERS BE LIABLE ..." 误当版权声明),
    去重后最多保留两条 (分号连接); 跳过 ``Copyright [yyyy] [name of copyright owner]``
    这类模板占位行; 去掉联系邮箱等尖括号片段。

    :param texts: 许可证全文列表
    :return: 版权行; 正文没有可用版权行时为空串
    """
    found: list = []
    for text in texts:
        for line in _COPYRIGHT.findall(text):
            line = " ".join(line.split()).strip(" .;")
            line = re.sub(r"<[^>]*>", "", line).strip()  # 去掉联系邮箱等尖括号片段
            if not line or line in found:
                continue
            if "[" in line or "yyyy" in line.lower():
                continue
            if not _COPYRIGHT_START.match(line):
                continue
            rest = _COPYRIGHT_START.sub("", line)
            if not re.search(r"[A-Za-z0-9]", rest):
                continue  # 只有 "Copyright (c)" 的模板占位
            found.append(line)
    return "；".join(found[:2])
