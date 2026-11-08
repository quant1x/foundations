# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""托管平台 HTTP 请求的唯一出口: 错误类型、鉴权形态、超时与状态码处理。"""

from __future__ import annotations

from typing import Any

import requests

TIMEOUT = 30


class GitHostError(RuntimeError):
    """接口调用失败: 带状态码与响应片段, 让调用方知道是鉴权、参数还是路径问题。"""

    def __init__(self, message: str, status: int | None = None, detail: str = ""):
        self.status = status
        self.detail = detail
        super().__init__(message if not detail else f"{message}: {detail}")


# 兼容旧名(Codeberg 时代的调用方与文档)
CodebergError = GitHostError


def request(method: str, url: str, *, token: str = "", auth: str = "header",
            params: dict | None = None, data: dict | None = None,
            json_body: dict | None = None) -> Any:
    """发一次请求; 4xx/5xx 一律抛 `GitHostError`, 不返回半成品。

    `auth="header"`: Gitea 的 `Authorization: token <TOKEN>`;
    `auth="bearer"`: GitHub authorization-header authentication;
    `auth="query"` : Gitee 的 `access_token` 参数(查询串或表单, 按请求体形态自动选)。
    """
    headers = {"Accept": "application/json"}
    if auth == "bearer":
        headers["Accept"] = "application/vnd.github+json"
        headers["X-GitHub-Api-Version"] = "2022-11-28"
    query = dict(params or {})
    form = dict(data or {})
    if token:
        if auth == "header":
            headers["Authorization"] = f"token {token}"
        elif auth == "bearer":
            headers["Authorization"] = " ".join(("Bearer", token))
        elif json_body is not None:
            json_body = {**json_body, "access_token": token}
        elif form:
            form["access_token"] = token
        else:
            query["access_token"] = token
    response = requests.request(method, url, headers=headers, params=query or None,
                                data=form or None, json=json_body, timeout=TIMEOUT)
    if response.status_code >= 400:
        raise GitHostError(f"{method} {url} 失败(HTTP {response.status_code})",
                           status=response.status_code, detail=response.text.strip()[:300])
    if not response.content:
        return None
    return response.json()
