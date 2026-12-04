# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""Git issue host adapters' offline contract tests."""

from __future__ import annotations

import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from . import __main__ as cli
from . import _base, codeberg, gitee, github, labels
from ._base import GitHostError, Issue, Label
from .._libs import config as _config, git as _git, http as _http


def _record(**values):
    """造一份平台返回的工单报文

    :param values: 覆盖默认字段的取值
    :return: 报文字典
    """
    record = {
        "number": 7,
        "title": "Title",
        "state": "open",
        "html_url": "https://github.com/acme/project/issues/7",
        "body": "Body",
        "labels": [],
        "assignees": [],
    }
    record.update(values)
    return record


class GitHubAdapterTest(unittest.TestCase):
    def test_repository_must_be_configured(self):
        """**用例**: 三处都取不到仓库标识时显式报错
        """
        with patch.object(github, "setting", return_value=""), \
             patch.object(github, "origin_repo", return_value=""):
            with self.assertRaisesRegex(GitHostError, "仓库未指定"):
                github.repo_name()

    def test_repository_defaults_to_origin(self):
        """**用例**: 未配置时按 origin 远端推导仓库标识
        """
        with patch.object(github, "setting", return_value=""), \
             patch.object(github, "origin_repo", return_value="acme/project"):
            self.assertEqual(github.repo_name(), "acme/project")

    def test_create_issue_maps_fields(self):
        """**用例**: 建单报文按 GitHub 字段名映射, 标题去首尾空白
        """
        with patch.object(github, "_request", return_value=_record()) as call:
            issue = github.create_issue(
                " Title ", "Body", ["type/feature", "area/tooling"],
                ["alice"], milestone=3, repo="acme/project", token="secret",
            )
        self.assertEqual(issue.number, 7)
        self.assertEqual(call.call_args.args, ("POST", "/repos/acme/project/issues"))
        self.assertEqual(call.call_args.kwargs["payload"], {
            "title": "Title",
            "body": "Body",
            "labels": ["type/feature", "area/tooling"],
            "assignees": ["alice"],
            "milestone": 3,
        })

    def test_create_legacy_issue_without_type_label(self):
        """**用例**: `require_type=False` 时允许补录无类别标签的旧单
        """
        with patch.object(github, "_request", return_value=_record()) as call:
            github.create_issue("Legacy", labels=["status/todo"],
                                repo="acme/project", token="secret",
                                require_type=False)
        self.assertEqual(call.call_args.kwargs["payload"]["labels"], ["status/todo"])

    def test_create_closed_issue_requires_closing_label(self):
        """**用例**: 关闭的单缺结案标签时报错
        """
        with self.assertRaisesRegex(GitHostError, "关闭的工单必须说明状态"):
            github.create_issue("Title", closed=True, labels=["type/feature"],
                                repo="acme/project", token="secret")

    def test_create_closed_issue_maps_status(self):
        """**用例**: 建即关闭分两步: 先建后改状态
        """
        with patch.object(github, "_request",
                          side_effect=[_record(), _record(state="closed")]) as call:
            issue = github.create_issue("Title", labels=["type/feature", "status/done"],
                                        closed=True, repo="acme/project", token="secret")
        self.assertEqual(issue.state, "closed")
        self.assertEqual(call.call_count, 2)
        self.assertNotIn("state", call.call_args_list[0].kwargs["payload"])
        self.assertEqual(call.call_args_list[1].kwargs["payload"], {
            "labels": ["type/feature", "status/done"],
            "state": "closed",
        })

    def test_due_date_is_rejected(self):
        """**用例**: GitHub 无截止日期字段, 传了即报错
        """
        with self.assertRaisesRegex(GitHostError, "没有截止日期字段"):
            github.create_issue("Title", due_date="2026-11-15",
                                labels=["type/feature"], repo="acme/project")

    def test_list_filters_pull_requests(self):
        """**用例**: 列工单时剔除 PR, 每页条数上限 50
        """
        issue = _record()
        pull_request = _record(number=8, pull_request={"url": "https://api.github.com/pulls/8"})
        with patch.object(github, "_request", return_value=[issue, pull_request]) as call:
            result = github.list_issues(state="closed", limit=60, repo="acme/project")
        self.assertEqual([item.number for item in result], [7])
        self.assertEqual(call.call_args.kwargs["params"],
                         {"state": "closed", "per_page": 50, "page": 1})

    def test_query_uses_repository_issue_search(self):
        """**用例**: 带关键词时走搜索接口并拼出 scope 查询串
        """
        with patch.object(github, "_request", return_value={"items": [_record()]}) as call:
            result = github.list_issues(query="label:bug crash", repo="acme/project")
        self.assertEqual(len(result), 1)
        self.assertEqual(call.call_args.args, ("GET", "/search/issues"))
        self.assertEqual(call.call_args.kwargs["params"], {
            "q": "repo:acme/project is:issue label:bug crash state:open",
            "per_page": 30,
            "page": 1,
        })

    def test_update_labels_can_reopen_closed_issue(self):
        """**用例**: 只改标签时按新状态标签把已关闭的单重新打开
        """
        current = Issue(7, "Title", "closed", "url",
                        labels=("type/feature", "status/done"))
        with patch.object(github, "get_issue", return_value=current), \
                patch.object(github, "_request", return_value=_record()) as call:
            github.update_issue(7, labels=["type/feature", "status/deferred"],
                                repo="acme/project", token="secret")
        self.assertEqual(call.call_args.kwargs["payload"], {
            "labels": ["type/feature", "status/deferred"],
            "state": "open",
        })

    def test_milestone_title_resolves_to_number(self):
        """**用例**: 里程碑标题换成编号; 不存在的标题报错
        """
        milestone = github._milestone_of({"number": 4, "title": "Next"})
        with patch.object(github, "list_milestones",
                          side_effect=[[milestone], []]):
            self.assertEqual(github._milestone_number("Next", "acme/project", None), 4)
            with self.assertRaisesRegex(GitHostError, "正整数编号或已有标题"):
                github._milestone_number("missing", "acme/project", None)

    def test_create_milestone_formats_due_date(self):
        """**用例**: 建里程碑时把 `YYYY-MM-DD` 补成 RFC3339
        """
        record = {"number": 4, "title": "Next", "due_on": "2026-11-15T00:00:00Z"}
        with patch.object(github, "_request", return_value=record) as call:
            result = github.create_milestone(" Next ", "2026-11-15",
                                             repo="acme/project", token="secret")
        self.assertEqual(result.id, 4)
        self.assertEqual(call.call_args.kwargs["payload"], {
            "title": "Next",
            "description": "",
            "due_on": "2026-11-15T00:00:00Z",
        })

    def test_update_label_encodes_name_in_path(self):
        """**用例**: 改标签按旧名字定位, 名字里的 `/` 在路径里转义
        """
        with patch.object(github, "list_labels",
                          return_value=[Label(2, "scope/name")]), \
                patch.object(github, "_request",
                             return_value={"id": 2, "name": "scope/new"}) as call:
            result = github.update_label(2, name="scope/new", repo="acme/project",
                                         token="secret")
        self.assertEqual(result.name, "scope/new")
        self.assertEqual(call.call_args.args,
                         ("PATCH", "/repos/acme/project/labels/scope%2Fname"))
        self.assertEqual(call.call_args.kwargs["payload"], {"new_name": "scope/new"})

    def test_github_uses_bearer_auth(self):
        """**用例**: GitHub 走 Bearer 鉴权并带专用 Accept 头
        """
        class Response:
            status_code = 200
            content = b'{"ok": true}'
            text = ""

            @staticmethod
            def json():
                """返回响应体

                :return: 固定报文
                """
                return {"ok": True}

        with patch.object(_http.requests, "request", return_value=Response()) as call:
            result = _base.request("GET", "https://api.github.com", token="secret",
                                   auth="bearer")
        self.assertEqual(result, {"ok": True})
        self.assertEqual(call.call_args.kwargs["headers"]["Authorization"],
                         " ".join(("Bearer", "secret")))
        self.assertEqual(call.call_args.kwargs["headers"]["Accept"],
                         "application/vnd.github+json")

    def test_github_label_mapping_is_canonical(self):
        """**用例**: GitHub 的本体标签与平台标签同名, 映射恒等
        """
        self.assertEqual(labels.wire("github", ["type/feature", "status/done"]),
                         (["type/feature", "status/done"], []))
        self.assertEqual(labels.canonical("github", ["area/tooling"]),
                         (("area/tooling",), ()))


class CodebergAdapterTest(unittest.TestCase):
    def test_issue_maps_internal_id(self):
        """**用例**: Codeberg 工单的 `id` 落到内部 ID
        """
        issue = codeberg._issue_of({"id": 1234, "number": 7})
        self.assertEqual(issue.issue_id, 1234)

    def test_create_legacy_issue_without_type_label(self):
        """**用例**: 补录旧单时不强制类别标签
        """
        with patch.object(codeberg, "_request", return_value={"number": 7}) as call:
            codeberg.create_issue("Legacy", labels=["status/todo"], repo="acme/project",
                                  token="secret", require_type=False)
        self.assertNotIn("labels", call.call_args.kwargs["payload"])

    def test_list_issues_excludes_pull_requests(self):
        """**用例**: `pull_request` 为对象的是 PR 要剔除, 为 `null` 的仍是工单
        """
        issue = {"number": 7, "title": "Open issue", "state": "open"}
        issue_with_null_pull_request = {
            "number": 9,
            "title": "Closed issue with null PR field",
            "state": "closed",
            "pull_request": None,
        }
        pull_request = {"number": 8, "title": "PR", "state": "open",
                        "pull_request": {"url": "https://codeberg.org/api/pulls/8"}}
        with patch.object(codeberg, "_request",
                          return_value=[issue, issue_with_null_pull_request, pull_request]) as call:
            result = codeberg.list_issues(state="all", repo="owner/repo", token="secret")
        self.assertEqual([item.number for item in result], [7, 9])
        self.assertEqual([item.state for item in result], ["open", "closed"])
        self.assertEqual(call.call_args.kwargs["params"]["state"], "all")

    def test_title_edit_skips_status_check(self):
        """**用例**: 只改标题时不取当前单, 早年关闭且无结案标签的老单也能改"""
        record = _record(number=7, state="closed", labels=[{"name": "kind/缺陷"}])
        with patch.object(codeberg, "get_issue") as get_issue, \
             patch.object(codeberg, "_request", return_value=record) as request:
            codeberg.update_issue(7, title="新标题", repo="owner/repo", token="secret")
        get_issue.assert_not_called()
        self.assertEqual(request.call_args.kwargs["payload"], {"title": "新标题"})

    def test_status_label_writes_native_state(self):
        """**用例**: 只给 status/done 时 PATCH 报文里带上 state=closed, 标签挂上、单子也关"""
        current = _record(number=7, state="open", labels=[{"name": "kind/缺陷"}])
        with patch.object(codeberg, "get_issue", return_value=codeberg._issue_of(current)), \
             patch.object(codeberg, "_request", return_value=current) as request, \
             patch.object(codeberg, "set_labels", return_value=("kind/缺陷", "status/已完成")):
            codeberg.update_issue(7, labels=["type/bug", "status/done"], repo="owner/repo", token="secret")
        self.assertEqual(request.call_args.kwargs["payload"]["state"], "closed")

    def test_clear_assignees_and_milestone(self):
        """**用例**: 空指派与空里程碑写进报文, 分别用 `[]` 与 `0` 表示清除"""
        record = _record(number=7, state="open")
        with patch.object(codeberg, "_request", return_value=record) as request:
            codeberg.update_issue(7, assignees=[], milestone="", repo="owner/repo", token="secret")
        payload = request.call_args.kwargs["payload"]
        self.assertEqual(payload["assignees"], [])
        self.assertEqual(payload["milestone"], 0)


class GiteeAdapterTest(unittest.TestCase):
    def test_issue_maps_internal_id_next_to_string_number(self):
        """**用例**: Gitee 的字母数字单号与内部 ID 分别落到对应字段
        """
        issue = gitee._issue_of({"id": 34447859, "number": "IKRKC9"})
        self.assertEqual(issue.issue_id, 34447859)
        self.assertEqual(issue.number, "IKRKC9")

    def test_list_issues_passes_page(self):
        """**用例**: 列工单时透传页码, 每页条数上限 50
        """
        with patch.object(gitee, "_call", return_value=[]) as call:
            gitee.list_issues(state="all", limit=60, repo="acme/project", page=2)
        self.assertEqual(call.call_args.kwargs["params"],
                         {"state": "all", "per_page": 50, "page": 2})

    def test_list_comments_passes_page_and_path(self):
        """**用例**: 列评论的路径用字母数字单号, 页码透传
        """
        with patch.object(gitee, "_call", return_value=[{"id": 1, "body": "x"}]) as call:
            result = gitee.list_comments("IKRKC9", limit=60, page=3,
                                         repo="acme/project")
        self.assertEqual(len(result), 1)
        self.assertEqual(call.call_args.args,
                         ("GET", "/repos/acme/project/issues/IKRKC9/comments"))
        self.assertEqual(call.call_args.kwargs["params"], {"per_page": 50, "page": 3})

    def test_list_milestones_maps_description(self):
        """**用例**: 里程碑说明字段被带出, 页码透传
        """
        record = {"id": 3, "title": "0.2.0", "state": "open",
                  "due_on": "2026-11-15", "description": "Next"}
        with patch.object(gitee, "_call", return_value=[record]) as call:
            result = gitee.list_milestones("all", repo="acme/project", page=2)
        self.assertEqual(result[0].description, "Next")
        self.assertEqual(call.call_args.kwargs["params"],
                         {"state": "all", "per_page": 50, "page": 2})


class TokenConfigTest(unittest.TestCase):
    """令牌键由仓库地址域名第一段推出, 值默认取项目根或 ~/.env。"""

    def test_host_of_repo_urls(self):
        """**用例**: 各种仓库地址写法都归到域名第一段
        """
        cases = {
            "https://codeberg.org/quant1x/foundations.git": "codeberg",
            "https://github.com/owner/repo": "github",
            "git@gitee.com:owner/repo.git": "gitee",
            "ssh://git@gitee.com/owner/repo.git": "gitee",
            "git@x.y.z:owner/repo.git": "x",
            "x.y": "x",
            "x.y.z": "x",
            "https://x.y:8443/owner/repo.git": "x",
            "": "",
        }
        for url, expected in cases.items():
            self.assertEqual(_base.host_of(url), expected, url)

    def test_token_env_from_domain(self):
        """**用例**: 令牌键由域名第一段大写加 `_TOKEN` 推出, 连字符换下划线
        """
        self.assertEqual(_base.token_env("codeberg.org"), "CODEBERG_TOKEN")
        self.assertEqual(_base.token_env("github.com"), "GITHUB_TOKEN")
        self.assertEqual(_base.token_env("gitee.com"), "GITEE_TOKEN")
        self.assertEqual(_base.token_env("x.y.z"), "X_TOKEN")
        self.assertEqual(_base.token_env("my-git.example.com"), "MY_GIT_TOKEN")

    def test_providers_use_derived_key(self):
        """**用例**: 三家适配器的令牌键都来自域名推导
        """
        self.assertEqual(codeberg.TOKEN_ENV, "CODEBERG_TOKEN")
        self.assertEqual(gitee.TOKEN_ENV, "GITEE_TOKEN")
        self.assertEqual(github.TOKEN_ENV, "GITHUB_TOKEN")

    def test_providers_use_derived_repo_key(self):
        """**用例**: 三家适配器的仓库键都来自域名推导
        """
        self.assertEqual(codeberg.REPO_ENV, "CODEBERG_REPO")
        self.assertEqual(gitee.REPO_ENV, "GITEE_REPO")
        self.assertEqual(github.REPO_ENV, "GITHUB_REPO")

    def test_legacy_aliases_are_not_read(self):
        """**用例**: 旧别名(`GH_TOKEN` / `LABS_GIT_*`)不再被读取
        """
        with patch.dict(os.environ, {"GH_TOKEN": "gh", "LABS_GIT_TOKEN": "labs"}), \
             patch.object(_config, "env", return_value=""):
            for provider in (github, gitee):
                with self.assertRaisesRegex(GitHostError, "缺少访问令牌"):
                    provider._token()
        with patch.dict(os.environ, {"LABS_GIT_REPO": "legacy/repo"}), \
             patch.object(_config, "env", return_value=""), \
             patch.object(github, "origin_repo", return_value=""):
            with self.assertRaisesRegex(GitHostError, "仓库未指定"):
                github.repo_name()

    def test_origin_repo_from_remote_url(self):
        """**用例**: 从 origin 地址取 `owner/name`; 形态不认识的返回空串
        """
        cases = {
            "https://codeberg.org/quant1x/foundations.git": "quant1x/foundations",
            "ssh://git@codeberg.org:22/quant1x/foundations.git": "quant1x/foundations",
            "git@gitee.com:quant1x/su-zhen-erp.git": "quant1x/su-zhen-erp",
            "https://github.com/acme/project": "acme/project",
            "https://host/owner/repo/extra.git": "",
            "/local/path/to/repo": "",
            "": "",
        }
        for url, expected in cases.items():
            with patch.object(_git, "origin_url", return_value=url):
                self.assertEqual(_base.origin_repo(), expected, url)

    def test_setting_reads_dotenv_first(self):
        """**用例**: `.env` 优先于环境变量
        """
        with patch.object(_config, "env", return_value="dotenv-token"):
            self.assertEqual(_base.require_token("GITHUB_TOKEN"), "dotenv-token")
            self.assertEqual(_base.setting("GITHUB_TOKEN"), "dotenv-token")

    def test_project_root_follows_cwd(self):
        """**用例**: 项目根按工作目录向上找, 不按模块位置
        """
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            (root / "pyproject.toml").write_text("[project]\nname = 'demo'\n",
                                                 encoding="utf-8")
            nested = root / "a" / "b"
            nested.mkdir(parents=True)
            with patch.object(Path, "cwd", return_value=nested):
                self.assertEqual(_base.project_root(), root)

    def test_origin_host_and_cli_default(self):
        """**用例**: origin 域名推出托管方; CLI 未指定时按它选适配器
        """
        with patch.object(_git.subprocess, "check_output",
                          return_value="https://gitee.com/quant1x/su-zhen-erp.git\n"):
            self.assertEqual(_base.origin_host(), "gitee")
            self.assertEqual(_base.origin_repo(), "quant1x/su-zhen-erp")
        with patch.object(cli, "origin_host", return_value="github"), \
             patch.dict(os.environ, {}, clear=True), \
             patch.object(github, "list_issues", return_value=[]) as listed:
            with redirect_stdout(StringIO()):
                code = cli.main(["--repo", "owner/repo", "list"])
            self.assertEqual(code, 0)
            self.assertTrue(listed.called)

    def test_unknown_origin_host_requires_explicit_host(self):
        """**用例**: origin 是自建域名时报错, 不静默换成 codeberg"""
        buffer = StringIO()
        with patch.object(cli, "origin_host", return_value="gitea.example.com"), \
             redirect_stderr(buffer):
            code = cli.main(["list"])
        self.assertEqual(code, 1)
        self.assertIn("--host", buffer.getvalue())


class CliShowTest(unittest.TestCase):
    def test_show_prints_body_after_metadata(self):
        """**用例**: `show` 在属性之后把正文原文带出来
        """
        issue = Issue(number=7, title="Title", state="open",
                      url="https://github.com/acme/project/issues/7", body="## 背景\n\n正文")
        with patch.object(cli, "origin_host", return_value="github"), \
             patch.object(github, "repo_name", return_value="acme/project"), \
             patch.object(github, "get_issue", return_value=issue),              patch.object(github, "list_comments", return_value=[]):
            buffer = StringIO()
            with redirect_stdout(buffer):
                code = cli.main(["--repo", "acme/project", "show", "--index", "7"])
        self.assertEqual(code, 0)
        text = buffer.getvalue()
        self.assertIn("## 背景", text)
        self.assertIn("正文", text)

    def test_show_skips_empty_body(self):
        """**用例**: 正文为空时只留占位, 输出止于评论区
        """
        issue = Issue(number=7, title="Title", state="open",
                      url="https://github.com/acme/project/issues/7", body=" \n")
        with patch.object(cli, "origin_host", return_value="github"), \
             patch.object(github, "repo_name", return_value="acme/project"), \
             patch.object(github, "get_issue", return_value=issue),              patch.object(github, "list_comments", return_value=[]):
            buffer = StringIO()
            with redirect_stdout(buffer):
                cli.main(["--repo", "acme/project", "show", "--index", "7"])
        text = buffer.getvalue()
        self.assertIn("（空）", text)
        self.assertTrue(text.rstrip().endswith("## 评论（0）"))


    def test_show_prints_comments(self):
        """**用例**: `show` 把评论连同时间与作者一起带出来
        """
        issue = Issue(number=7, title="Title", state="open",
                      url="https://github.com/acme/project/issues/7", body="正文")
        comments = [
            {"id": 1, "created_at": "2026-01-01T00:00:00Z", "body": "先",
             "user": {"login": "alice"}},
            {"id": 2, "created_at": "2026-01-02T00:00:00Z", "body": "后",
             "user": {"login": "bob"}},
        ]
        with patch.object(cli, "origin_host", return_value="github"),              patch.object(github, "repo_name", return_value="acme/project"),              patch.object(github, "get_issue", return_value=issue),              patch.object(github, "list_comments", return_value=comments):
            buffer = StringIO()
            with redirect_stdout(buffer):
                cli.main(["--repo", "acme/project", "show", "--index", "7"])
        text = buffer.getvalue()
        self.assertIn("评论（2）", text)
        self.assertIn("### 1. 2026-01-01T00:00:00Z · alice", text)
        self.assertIn("先", text)
        self.assertIn("### 2. 2026-01-02T00:00:00Z · bob", text)


class CliExportTest(unittest.TestCase):
    """单张导出只碰自己的文件与索引行"""

    def test_export_one_does_not_list_all(self):
        """**用例**: `export --index` 不拉全量工单, 只更新一行索引"""
        issue = Issue(number=7, title="Title", state="open", url="", body="")
        with patch.object(cli, "origin_host", return_value="github"), \
             patch.object(github, "repo_name", return_value="acme/project"), \
             patch.object(github, "get_issue", return_value=issue), \
             patch.object(cli._export, "write_issue",
                          return_value=Path("docs/issues/7-Title.md")) as write, \
             patch.object(cli._export, "update_index_entry") as entry, \
             patch.object(cli._export, "list_all") as listing:
            code = cli.main(["--repo", "acme/project", "export", "--index", "7",
                             "--out", "temp/export-check"])
        self.assertEqual(code, 0)
        write.assert_called_once()
        entry.assert_called_once()
        listing.assert_not_called()


class CliHelpTest(unittest.TestCase):
    """`--help` 必须能直接回答 host/repo/token 的默认值。"""

    def test_help_lists_defaults(self):
        """**用例**: 帮助里列出三种令牌键、仓库配置键与 .env 位置"""
        text = cli.build_parser().format_help()
        for needle in (
            "CODEBERG_TOKEN",
            "GITEE_TOKEN",
            "GITHUB_TOKEN",
            "CODEBERG_REPO",
            "GITEE_REPO",
            "GITHUB_REPO",
            "origin",
            "~/.env",
            "全局参数",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_global_options_before_subcommand(self):
        """**用例**: --host / --repo 只认子命令之前的位置"""
        parser = cli.build_parser()
        args = parser.parse_args(["--host", "github", "list"])
        self.assertEqual(args.host, "github")
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as ctx:
            parser.parse_args(["list", "--host", "github"])
        self.assertEqual(ctx.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
