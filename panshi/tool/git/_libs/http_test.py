# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""HTTP 出口的异常归一口径: 传输失败与坏 JSON 都要变成 `GitHostError`."""

from __future__ import annotations

import unittest
from unittest import mock

import requests

from panshi.tool.git._libs import http
from panshi.tool.git._libs.http import GitHostError


class RequestErrorTest(unittest.TestCase):
    """网络层异常不裸奔到 CLI"""

    def test_transport_error_becomes_git_host_error(self):
        """**用例**: 超时/连接失败包成 GitHostError, 不再抛 requests 的异常"""
        with mock.patch.object(http.requests, "request", side_effect=requests.Timeout("超时")):
            with self.assertRaises(GitHostError) as raised:
                http.request("GET", "https://example.invalid/x")
        self.assertIn("请求失败", str(raised.exception))

    def test_non_json_body_becomes_git_host_error(self):
        """**用例**: 200 但响应体不是 JSON 时也走 GitHostError, 带上状态码与片段"""
        response = mock.MagicMock(status_code=200, content=b"<html>oops</html>", headers={})
        response.json.side_effect = ValueError("Expecting value")
        with mock.patch.object(http.requests, "request", return_value=response):
            with self.assertRaises(GitHostError) as raised:
                http.request("GET", "https://example.invalid/x")
        self.assertEqual(raised.exception.status, 200)
        self.assertIn("不是 JSON", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
