# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""git pr 的离线契约测试: 请求报文、head/base 推导、干跑不联网、未实现托管方。"""

from __future__ import annotations

import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from . import __main__ as cli
from . import codeberg
from .._libs import GitHostError
from .._libs import config as _config, http as _http


def _record(**values):
    record = {
        "number": 7,
        "html_url": "https://codeberg.org/acme/project/pulls/7",
        "state": "open",
        "head": {"ref": "0.2.x"},
        "base": {"ref": "master"},
    }
    record.update(values)
    return record


class CodebergProviderTest(unittest.TestCase):
    def test_create_pr_posts_payload_with_header_auth(self):
        with patch.object(codeberg, "request", return_value=_record()) as sent:
            result = codeberg.create_pr("0.2.x", "master", "Title", "Body",
                                        repo="acme/project", token="secret")
        self.assertEqual(sent.call_args.args,
                         ("POST", "https://codeberg.org/api/v1/repos/acme/project/pulls"))
        self.assertEqual(sent.call_args.kwargs["json_body"],
                         {"head": "0.2.x", "base": "master", "title": "Title", "body": "Body"})
        self.assertEqual(sent.call_args.kwargs["auth"], "header")
        self.assertEqual(sent.call_args.kwargs["token"], "secret")
        self.assertEqual(result, {"number": 7,
                                  "url": "https://codeberg.org/acme/project/pulls/7",
                                  "state": "open", "head": "0.2.x", "base": "master"})

    def test_token_comes_from_config_when_not_given(self):
        with patch.object(codeberg, "require_token", return_value="from-dotenv") as required, \
             patch.object(codeberg, "request", return_value=_record()) as sent:
            codeberg.create_pr("a", "b", "Title", repo="acme/project")
        required.assert_called_once_with("CODEBERG_TOKEN")
        self.assertEqual(sent.call_args.kwargs["token"], "from-dotenv")

    def test_invalid_arguments_are_rejected_before_request(self):
        cases = [
            ("", "master", "Title", "分支"),
            ("0.2.x", "", "Title", "分支"),
            ("0.2.x", "0.2.x", "Title", "相同"),
            ("0.2.x", "master", "   ", "标题"),
        ]
        for head, base, title, message in cases:
            with patch.object(codeberg, "request") as sent:
                with self.assertRaisesRegex(GitHostError, message):
                    codeberg.create_pr(head, base, title, repo="acme/project", token="secret")
            self.assertFalse(sent.called)

    def test_repo_defaults_to_origin(self):
        with patch.object(_config, "setting", return_value=""), \
             patch.object(codeberg, "origin_repo", return_value="org/repo"):
            self.assertEqual(codeberg.repo_name(), "org/repo")

    def test_http_error_carries_status_and_detail(self):
        class Response:
            status_code = 400
            content = b'{"message": "bad branch"}'
            text = '{"message": "bad branch"}'

            @staticmethod
            def json():
                return {"message": "bad branch"}

        with patch.object(_http.requests, "request", return_value=Response()):
            with self.assertRaises(GitHostError) as caught:
                codeberg.create_pr("a", "b", "Title", repo="acme/project", token="secret")
        self.assertEqual(caught.exception.status, 400)
        self.assertIn("bad branch", caught.exception.detail)


class CliTest(unittest.TestCase):
    def setUp(self) -> None:
        items = [
            patch.object(_config, "setting", return_value=""),
            patch.object(codeberg, "origin_repo", return_value="quant1x/foundations"),
            patch.object(cli, "origin_host", return_value="codeberg"),
        ]
        for item in items:
            item.start()
            self.addCleanup(item.stop)

    def test_help_lists_create(self):
        text = cli.build_parser().format_help()
        self.assertIn("labs-git-pr", text)
        self.assertIn("create", text)

    def test_dry_run_prints_payload_without_request(self):
        with patch.object(codeberg, "request") as sent, \
             patch.object(codeberg, "require_token") as required, \
             redirect_stdout(StringIO()) as out:
            code = cli.main(["create", "--title", "Title", "--head", "0.2.x",
                             "--base", "master", "--body", "Body", "--dry-run"])
        self.assertEqual(code, 0)
        self.assertFalse(sent.called)
        self.assertFalse(required.called)
        self.assertEqual(json.loads(out.getvalue()), {
            "host": "codeberg",
            "repo": "quant1x/foundations",
            "payload": {"head": "0.2.x", "base": "master", "title": "Title", "body": "Body"},
        })

    def test_head_and_base_defaults_are_local(self):
        with patch.object(cli, "current_branch", return_value="0.2.x") as branch, \
             patch.object(cli, "origin_head", return_value="master") as head, \
             redirect_stdout(StringIO()) as out:
            code = cli.main(["create", "--title", "Title", "--dry-run"])
        self.assertEqual(code, 0)
        branch.assert_called_once_with()
        head.assert_called_once_with()
        self.assertEqual(json.loads(out.getvalue())["payload"]["head"], "0.2.x")
        self.assertEqual(json.loads(out.getvalue())["payload"]["base"], "master")

    def test_detached_head_fails(self):
        with patch.object(cli, "current_branch",
                          side_effect=GitHostError("detached HEAD")), \
             redirect_stderr(StringIO()) as err:
            code = cli.main(["create", "--title", "Title", "--dry-run"])
        self.assertEqual(code, 1)
        self.assertIn("detached HEAD", err.getvalue())

    def test_missing_origin_head_fails(self):
        with patch.object(cli, "current_branch", return_value="0.2.x"), \
             patch.object(cli, "origin_head",
                          side_effect=GitHostError("没有 origin/HEAD")), \
             redirect_stderr(StringIO()) as err:
            code = cli.main(["create", "--title", "Title", "--dry-run"])
        self.assertEqual(code, 1)
        self.assertIn("没有 origin/HEAD", err.getvalue())

    def test_head_equals_base_fails(self):
        with redirect_stderr(StringIO()) as err:
            code = cli.main(["create", "--title", "Title", "--head", "same",
                             "--base", "same", "--dry-run"])
        self.assertEqual(code, 1)
        self.assertIn("相同", err.getvalue())

    def test_body_file_precedes_body(self):
        with tempfile.TemporaryDirectory() as home:
            path = Path(home) / "body.md"
            path.write_text("中文正文\n第二行\n", encoding="utf-8")
            with redirect_stdout(StringIO()) as out:
                code = cli.main(["create", "--title", "Title", "--head", "a", "--base", "b",
                                 "--body", "inline", "--body-file", str(path), "--dry-run"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.getvalue())["payload"]["body"], "中文正文\n第二行\n")

    def test_unimplemented_host_is_explicit(self):
        with self.assertRaisesRegex(NotImplementedError, "适配器未实现"):
            cli._provider_of("gitee")
        with redirect_stderr(StringIO()) as err:
            code = cli.main(["--host", "github", "create", "--title", "Title",
                             "--head", "a", "--base", "b", "--dry-run"])
        self.assertEqual(code, 1)
        self.assertIn("适配器未实现", err.getvalue())

    def test_token_never_appears_in_output(self):
        with patch.object(codeberg, "require_token", return_value="secret-token"), \
             patch.object(codeberg, "request", return_value=_record()) as sent, \
             redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()):
            code = cli.main(["create", "--title", "Title", "--head", "a", "--base", "b"])
        self.assertEqual(code, 0)
        self.assertEqual(sent.call_args.kwargs["token"], "secret-token")
        self.assertNotIn("secret-token", out.getvalue())


if __name__ == "__main__":
    unittest.main()
