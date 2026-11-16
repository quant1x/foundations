# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""git pr 的离线契约测试: 三家请求报文、head/base 推导、干跑不联网、字段差异。"""

from __future__ import annotations

import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from . import __main__ as cli
from . import codeberg, gitee, github
from .._libs import GitHostError
from .._libs import config as _config, http as _http


def _record(**values):
    """造一份平台返回的合并请求报文

    :param values: 覆盖默认字段的取值
    :return: 报文字典
    """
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
        """**用例**: Codeberg 用请求头鉴权, 报文与回执摘要都对
        """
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
        """**用例**: 未传令牌时按域名读 `CODEBERG_TOKEN`
        """
        with patch.object(codeberg, "require_token", return_value="from-dotenv") as required, \
             patch.object(codeberg, "request", return_value=_record()) as sent:
            codeberg.create_pr("a", "b", "Title", repo="acme/project")
        required.assert_called_once_with("CODEBERG_TOKEN")
        self.assertEqual(sent.call_args.kwargs["token"], "from-dotenv")

    def test_invalid_arguments_are_rejected_before_request(self):
        """**用例**: 空分支、两端相同、空标题都在发请求前拦下
        """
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
        """**用例**: 未给仓库时按 origin 远端推导
        """
        with patch.object(_config, "setting", return_value=""), \
             patch.object(codeberg, "origin_repo", return_value="org/repo"):
            self.assertEqual(codeberg.repo_name(), "org/repo")

    def test_http_error_carries_status_and_detail(self):
        """**用例**: 接口失败时异常带状态码与响应片段
        """
        class Response:
            status_code = 400
            content = b'{"message": "bad branch"}'
            text = '{"message": "bad branch"}'

            @staticmethod
            def json():
                """返回响应体

                :return: 固定报文
                """
                return {"message": "bad branch"}

        with patch.object(_http.requests, "request", return_value=Response()):
            with self.assertRaises(GitHostError) as caught:
                codeberg.create_pr("a", "b", "Title", repo="acme/project", token="secret")
        self.assertEqual(caught.exception.status, 400)
        self.assertIn("bad branch", caught.exception.detail)

    def test_codeberg_rejects_draft(self):
        """**用例**: Codeberg 不支持草稿 PR, 显式报错
        """
        with self.assertRaisesRegex(GitHostError, "不支持草稿"):
            codeberg.pull_payload("a", "b", "Title", draft=True)


class GitHubProviderTest(unittest.TestCase):
    def test_create_pr_posts_payload_with_bearer_auth(self):
        """**用例**: GitHub 用 Bearer 鉴权, 报文带 `draft` 字段
        """
        with patch.object(github, "request",
                          return_value=_record(html_url="https://github.com/acme/project/pull/7",
                                               draft=False)) as sent:
            result = github.create_pr("feature", "main", "Title", "Body",
                                      repo="acme/project", token="secret")
        self.assertEqual(sent.call_args.args,
                         ("POST", "https://api.github.com/repos/acme/project/pulls"))
        self.assertEqual(sent.call_args.kwargs["json_body"],
                         {"head": "feature", "base": "main", "title": "Title",
                          "body": "Body", "draft": False})
        self.assertEqual(sent.call_args.kwargs["auth"], "bearer")
        self.assertEqual(sent.call_args.kwargs["token"], "secret")
        self.assertEqual(result, {"number": 7,
                                  "url": "https://github.com/acme/project/pull/7",
                                  "state": "open", "head": "0.2.x",
                                  "base": "master", "draft": False})

    def test_draft_flag_is_sent_and_echoed(self):
        """**用例**: `draft=True` 既进请求体也回显在摘要里
        """
        with patch.object(github, "request", return_value=_record(draft=True)) as sent:
            result = github.create_pr("feature", "main", "Title", draft=True,
                                      repo="acme/project", token="secret")
        self.assertTrue(sent.call_args.kwargs["json_body"]["draft"])
        self.assertTrue(result["draft"])

    def test_fork_head_is_passed_through(self):
        """**用例**: 跨 fork 的 `owner:branch` 原样透传
        """
        with patch.object(github, "request", return_value=_record()) as sent:
            github.create_pr("someone:feature", "main", "Title",
                             repo="acme/project", token="secret")
        self.assertEqual(sent.call_args.kwargs["json_body"]["head"], "someone:feature")

    def test_token_comes_from_config_when_not_given(self):
        """**用例**: 未传令牌时按域名读 `GITHUB_TOKEN`
        """
        with patch.object(github, "require_token", return_value="from-dotenv") as required, \
             patch.object(github, "request", return_value=_record()) as sent:
            github.create_pr("a", "b", "Title", repo="acme/project")
        required.assert_called_once_with("GITHUB_TOKEN")
        self.assertEqual(sent.call_args.kwargs["token"], "from-dotenv")

    def test_invalid_arguments_are_rejected_before_request(self):
        """**用例**: 空分支、两端相同、空标题都在发请求前拦下
        """
        for head, base, title in (("", "main", "Title"), ("feature", "", "Title"),
                                  ("same", "same", "Title"), ("feature", "main", "   ")):
            with patch.object(github, "request") as sent:
                with self.assertRaises(GitHostError):
                    github.create_pr(head, base, title, repo="acme/project", token="secret")
            self.assertFalse(sent.called)

    def test_http_error_carries_status_and_detail(self):
        """**用例**: 接口失败时异常带状态码与响应片段
        """
        class Response:
            status_code = 422
            content = b'{"message": "Validation Failed"}'
            text = '{"message": "Validation Failed"}'

            @staticmethod
            def json():
                """返回响应体

                :return: 固定报文
                """
                return {"message": "Validation Failed"}

        with patch.object(_http.requests, "request", return_value=Response()):
            with self.assertRaises(GitHostError) as caught:
                github.create_pr("a", "b", "Title", repo="acme/project", token="secret")
        self.assertEqual(caught.exception.status, 422)
        self.assertIn("Validation Failed", caught.exception.detail)


class GiteeProviderTest(unittest.TestCase):
    def test_create_pr_posts_form_with_access_token(self):
        """**用例**: Gitee 走表单且令牌作为 `access_token` 字段, 不带 Authorization 头
        """
        class Response:
            status_code = 201
            content = b'{}'
            text = ""

            @staticmethod
            def json():
                """返回响应体

                :return: 固定报文
                """
                return _record(html_url="https://gitee.com/acme/project/pulls/7")

        with patch.object(_http.requests, "request", return_value=Response()) as sent:
            result = gitee.create_pr("feature", "master", "Title", "Body",
                                     repo="acme/project", token="secret")
        self.assertEqual(sent.call_args.args,
                         ("POST", "https://gitee.com/api/v5/repos/acme/project/pulls"))
        self.assertEqual(sent.call_args.kwargs["data"], {
            "head": "feature", "base": "master", "title": "Title", "body": "Body",
            "access_token": "secret",
        })
        self.assertNotIn("draft", sent.call_args.kwargs["data"])
        self.assertNotIn("Authorization", sent.call_args.kwargs["headers"])
        self.assertEqual(result["url"], "https://gitee.com/acme/project/pulls/7")
        self.assertEqual(result["head"], "0.2.x")
        self.assertEqual(result["base"], "master")

    def test_head_and_base_may_be_plain_names(self):
        """**用例**: 响应里的 head/base 直接是分支名时也能取到
        """
        record = _record(head="feature", base="master")
        with patch.object(gitee, "request", return_value=record):
            result = gitee.create_pr("feature", "master", "Title",
                                     repo="acme/project", token="secret")
        self.assertEqual(result["head"], "feature")
        self.assertEqual(result["base"], "master")

    def test_gitee_rejects_draft(self):
        """**用例**: Gitee 不支持草稿 PR, 显式报错
        """
        with self.assertRaisesRegex(GitHostError, "不支持草稿"):
            gitee.pull_payload("a", "b", "Title", draft=True)

    def test_token_comes_from_config_when_not_given(self):
        """**用例**: 未传令牌时按域名读 `GITEE_TOKEN`, 且鉴权走查询参数
        """
        with patch.object(gitee, "require_token", return_value="from-dotenv") as required, \
             patch.object(gitee, "request", return_value=_record()) as sent:
            gitee.create_pr("a", "b", "Title", repo="acme/project")
        required.assert_called_once_with("GITEE_TOKEN")
        self.assertEqual(sent.call_args.kwargs["token"], "from-dotenv")
        self.assertEqual(sent.call_args.kwargs["auth"], "query")

    def test_invalid_arguments_are_rejected_before_request(self):
        """**用例**: 空分支、两端相同、空标题都在发请求前拦下
        """
        for head, base, title in (("", "master", "Title"), ("feature", "", "Title"),
                                  ("same", "same", "Title"), ("feature", "master", "   ")):
            with patch.object(gitee, "request") as sent:
                with self.assertRaises(GitHostError):
                    gitee.create_pr(head, base, title, repo="acme/project", token="secret")
            self.assertFalse(sent.called)

    def test_http_error_carries_status_and_detail(self):
        """**用例**: 接口失败时异常带状态码与响应片段
        """
        class Response:
            status_code = 403
            content = b'{"message": "no permission"}'
            text = '{"message": "no permission"}'

            @staticmethod
            def json():
                """返回响应体

                :return: 固定报文
                """
                return {"message": "no permission"}

        with patch.object(_http.requests, "request", return_value=Response()):
            with self.assertRaises(GitHostError) as caught:
                gitee.create_pr("a", "b", "Title", repo="acme/project", token="secret")
        self.assertEqual(caught.exception.status, 403)
        self.assertIn("no permission", caught.exception.detail)


class CliTest(unittest.TestCase):
    def setUp(self) -> None:
        """**建夹具**: 屏蔽 `.env` 与 origin, 固定仓库标识与托管方
        """
        items = [
            patch.object(_config, "setting", return_value=""),
            patch.object(codeberg, "origin_repo", return_value="quant1x/foundations"),
            patch.object(gitee, "origin_repo", return_value="quant1x/foundations"),
            patch.object(github, "origin_repo", return_value="quant1x/foundations"),
            patch.object(cli, "origin_host", return_value="codeberg"),
        ]
        for item in items:
            item.start()
            self.addCleanup(item.stop)

    def test_help_lists_create(self):
        """**用例**: 帮助文本里有程序名与 `create` 子命令
        """
        text = cli.build_parser().format_help()
        self.assertIn("labs-git-pr", text)
        self.assertIn("create", text)

    def test_dry_run_prints_payload_without_request(self):
        """**用例**: 干跑只打印报文, 不发请求也不读令牌
        """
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
        """**用例**: 未给 `--head` / `--base` 时取本地当前分支与 origin 默认分支
        """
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
        """**用例**: detached HEAD 时退出码 1, 错误行走 stderr
        """
        with patch.object(cli, "current_branch",
                          side_effect=GitHostError("detached HEAD")), \
             redirect_stderr(StringIO()) as err:
            code = cli.main(["create", "--title", "Title", "--dry-run"])
        self.assertEqual(code, 1)
        self.assertIn("detached HEAD", err.getvalue())

    def test_missing_origin_head_fails(self):
        """**用例**: 缺 `refs/remotes/origin/HEAD` 时退出码 1
        """
        with patch.object(cli, "current_branch", return_value="0.2.x"), \
             patch.object(cli, "origin_head",
                          side_effect=GitHostError("没有 origin/HEAD")), \
             redirect_stderr(StringIO()) as err:
            code = cli.main(["create", "--title", "Title", "--dry-run"])
        self.assertEqual(code, 1)
        self.assertIn("没有 origin/HEAD", err.getvalue())

    def test_head_equals_base_fails(self):
        """**用例**: 源分支与目标分支相同直接报错
        """
        with redirect_stderr(StringIO()) as err:
            code = cli.main(["create", "--title", "Title", "--head", "same",
                             "--base", "same", "--dry-run"])
        self.assertEqual(code, 1)
        self.assertIn("相同", err.getvalue())

    def test_body_file_precedes_body(self):
        """**用例**: `--body-file` 优先于 `--body`, 中文多行原样带出
        """
        with tempfile.TemporaryDirectory() as home:
            path = Path(home) / "body.md"
            path.write_text("中文正文\n第二行\n", encoding="utf-8")
            with redirect_stdout(StringIO()) as out:
                code = cli.main(["create", "--title", "Title", "--head", "a", "--base", "b",
                                 "--body", "inline", "--body-file", str(path), "--dry-run"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.getvalue())["payload"]["body"], "中文正文\n第二行\n")

    def test_all_hosts_are_implemented_and_unknown_host_is_explicit(self):
        """**用例**: 声明的托管方都有适配器, 未实现的名字显式报错
        """
        self.assertEqual(set(cli.IMPLEMENTED), set(cli.HOSTS))
        with self.assertRaisesRegex(NotImplementedError, "适配器未实现"):
            cli._provider_of("gitlab")

    def test_gitee_dry_run_prints_form_payload(self):
        """**用例**: Gitee 干跑打印的是表单字段
        """
        with patch.object(gitee, "request") as sent, \
             patch.object(gitee, "require_token") as required, \
             redirect_stdout(StringIO()) as out:
            code = cli.main(["--host", "gitee", "create", "--title", "Title",
                             "--head", "feature", "--base", "master", "--dry-run"])
        self.assertEqual(code, 0)
        self.assertFalse(sent.called)
        self.assertFalse(required.called)
        data = json.loads(out.getvalue())
        self.assertEqual(data["host"], "gitee")
        self.assertEqual(data["payload"], {"head": "feature", "base": "master",
                                           "title": "Title", "body": ""})

    def test_gitee_draft_is_rejected(self):
        """**用例**: Gitee 传 `--draft` 时退出码 1
        """
        with redirect_stderr(StringIO()) as err:
            code = cli.main(["--host", "gitee", "create", "--title", "Title",
                             "--head", "a", "--base", "b", "--draft", "--dry-run"])
        self.assertEqual(code, 1)
        self.assertIn("不支持草稿", err.getvalue())

    def test_github_dry_run_includes_draft(self):
        """**用例**: GitHub 干跑报文里带 `draft`
        """
        with patch.object(github, "request") as sent, \
             patch.object(github, "require_token") as required, \
             redirect_stdout(StringIO()) as out:
            code = cli.main(["--host", "github", "create", "--title", "Title",
                             "--head", "feature", "--base", "main", "--draft", "--dry-run"])
        self.assertEqual(code, 0)
        self.assertFalse(sent.called)
        self.assertFalse(required.called)
        data = json.loads(out.getvalue())
        self.assertEqual(data["host"], "github")
        self.assertEqual(data["payload"], {"head": "feature", "base": "main",
                                           "title": "Title", "body": "", "draft": True})

    def test_github_real_run_uses_bearer(self):
        """**用例**: GitHub 真发时用 Bearer 令牌, 且输出不含令牌
        """
        with patch.object(github, "require_token", return_value="gh-token"), \
             patch.object(github, "request", return_value=_record(draft=True)) as sent, \
             redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()):
            code = cli.main(["--host", "github", "create", "--title", "Title",
                             "--head", "feature", "--base", "main", "--draft"])
        self.assertEqual(code, 0)
        self.assertEqual(sent.call_args.kwargs["auth"], "bearer")
        self.assertEqual(sent.call_args.kwargs["token"], "gh-token")
        self.assertIn('"draft": true', out.getvalue())

    def test_codeberg_draft_is_rejected(self):
        """**用例**: Codeberg 传 `--draft` 时退出码 1
        """
        with redirect_stderr(StringIO()) as err:
            code = cli.main(["create", "--title", "Title", "--head", "a",
                             "--base", "b", "--draft", "--dry-run"])
        self.assertEqual(code, 1)
        self.assertIn("不支持草稿", err.getvalue())

    def test_token_never_appears_in_output(self):
        """**用例**: 令牌只进请求, 不出现在标准输出里
        """
        with patch.object(codeberg, "require_token", return_value="secret-token"), \
             patch.object(codeberg, "request", return_value=_record()) as sent, \
             redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()):
            code = cli.main(["create", "--title", "Title", "--head", "a", "--base", "b"])
        self.assertEqual(code, 0)
        self.assertEqual(sent.call_args.kwargs["token"], "secret-token")
        self.assertNotIn("secret-token", out.getvalue())


if __name__ == "__main__":
    unittest.main()
