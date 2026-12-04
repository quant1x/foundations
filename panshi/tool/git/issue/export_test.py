# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""工单导出的离线用例：渲染内容、评论排序、幂等与索引刷新。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from . import export
from ._base import GitHostError, Issue


def _issue(**values) -> Issue:
    """造一张工单

    :param values: 覆盖默认字段的取值
    :return: 工单
    """
    data = {
        "number": 7,
        "title": "特性[simd]:示例",
        "state": "open",
        "url": "https://codeberg.org/quant1x/foundations/issues/7",
        "body": "## 背景\n\n正文",
        "labels": ("type/feature",),
        "milestone": "",
        "created_at": "2026-01-01T00:00:00Z",
        "closed_at": "",
    }
    data.update(values)
    return Issue(**data)


class ExportTest(unittest.TestCase):
    """导出文本的契约"""

    def test_render_includes_attributes_and_body(self):
        """**用例**: 标题、属性表与正文都在"""
        text = export.render(_issue(), [])
        self.assertIn("# #7 特性[simd]:示例", text)
        self.assertIn("| 状态 | open |", text)
        self.assertIn("| 标签 | type/feature |", text)
        self.assertIn("| 链接 | https://codeberg.org/quant1x/foundations/issues/7 |", text)
        self.assertIn("## 正文", text)
        self.assertIn("正文", text)
        self.assertIn("## 评论（0）", text)

    def test_render_sorts_comments_by_time(self):
        """**用例**: 评论按时间排序，作者与正文都带上"""
        comments = [
            {"id": 2, "created_at": "2026-01-02T00:00:00Z", "body": "后", "user": {"login": "b"}},
            {"id": 1, "created_at": "2026-01-01T00:00:00Z", "body": "先", "user": {"login": "a"}},
        ]
        text = export.render(_issue(), comments)
        self.assertIn("## 评论（2）", text)
        self.assertLess(text.index("先"), text.index("后"))
        self.assertIn("### 1. 2026-01-01T00:00:00Z · a", text)

    def test_render_carries_assignee_and_due(self):
        """**用例**: 属性表带指派与截止，缺值写 `—`"""
        text = export.render(_issue(assignees=("wangfeng",), due_date="2026-01-31T00:00:00Z"), [])
        self.assertIn("| 指派 | wangfeng |", text)
        self.assertIn("| 截止 | 2026-01-31 |", text)
        bare = export.render(_issue(), [])
        self.assertIn("| 指派 | — |", bare)
        self.assertIn("| 截止 | — |", bare)

    def test_render_is_idempotent(self):
        """**用例**: 同一份输入渲染两次字节一致"""
        comments = [{"id": 1, "created_at": "2026-01-01T00:00:00Z", "body": "x"}]
        self.assertEqual(export.render(_issue(), comments), export.render(_issue(), comments))

    def test_empty_body_and_comment_are_marked(self):
        """**用例**: 空正文与空评论不留空白段"""
        text = export.render(_issue(body=""), [{"id": 1, "body": ""}])
        self.assertIn("（空）", text)

    def test_render_strips_bom(self):
        """**用例**: 正文与评论里的 BOM 会被去掉"""
        text = export.render(_issue(body="\ufeff正文"), [{"id": 1, "body": "\ufeff评论"}])
        self.assertNotIn("\ufeff", text)

    def test_render_normalizes_crlf(self):
        """**用例**: 正文与评论里的 CRLF 归一成 LF"""
        text = export.render(_issue(body="第一行\r\n第二行"), [{"id": 1, "body": "评论\r\n第二行"}])
        self.assertNotIn("\r", text)

    def test_filename_uses_brief_title(self):
        """**用例**: 新单文件名是编号加冒号后的简要标题, 编号不补零"""
        self.assertEqual(export._filename(_issue()), "7-示例.md")
        self.assertEqual(
            export._filename(_issue(number=165, title="特性[data.zone]:补齐 tzif 读取模块")),
            "165-补齐-tzif-读取模块.md",
        )
        self.assertEqual(export._filename(_issue(number=10000, title="无前缀标题")), "10000-无前缀标题.md")
        self.assertEqual(export._filename(_issue(number="IKRKC9", title="docs: 示例")), "IKRKC9-示例.md")

    def test_filename_reuses_existing_file(self):
        """**用例**: 已有带标题文件优先沿用, 其次沿用纯编号文件"""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "7-旧标题.md").write_text("旧", encoding="utf-8", newline="\n")
            self.assertEqual(export._filename(_issue(title="特性[simd]:新标题"), root), "7-旧标题.md")
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "7.md").write_text("旧", encoding="utf-8", newline="\n")
            self.assertEqual(export._filename(_issue(), root), "7.md")

    def test_update_index_replaces_machine_section(self):
        """**用例**: 索引区被整体替换，标记外的内容不动"""
        with tempfile.TemporaryDirectory() as folder:
            readme = Path(folder) / "README.md"
            readme.write_text("# 说明\n\n" + export.INDEX_BEGIN + "\n旧\n" + export.INDEX_END + "\n\n尾部\n",
                              encoding="utf-8", newline="\n")
            export.update_index(Path(folder), [_issue(), _issue(number=8, title="第二张", state="closed")])
            text = readme.read_text(encoding="utf-8")
            self.assertNotIn("旧", text)
            self.assertIn("| [#7](7-示例.md) | 特性[simd]:示例 | open | type/feature |", text)
            self.assertIn("| [#8](8-第二张.md) | 第二张 | closed | type/feature |", text)
            self.assertTrue(text.startswith("# 说明"))
            self.assertTrue(text.endswith("尾部\n"))

    def test_index_escapes_pipe_in_title(self):
        """**用例**: 标题里的竖线被转义, 不把表格拆成两列"""
        with tempfile.TemporaryDirectory() as folder:
            readme = Path(folder) / "README.md"
            readme.write_text(export.INDEX_BEGIN + "\n" + export.INDEX_END + "\n",
                              encoding="utf-8", newline="\n")
            export.update_index(Path(folder), [_issue(title="竖线|标题")])
            self.assertIn(r"竖线\|标题", readme.read_text(encoding="utf-8"))

    def test_update_index_entry_touches_one_row(self):
        """**用例**: 单张导出只替换自己那一行, 其余行与顺序不变"""
        with tempfile.TemporaryDirectory() as folder:
            readme = Path(folder) / "README.md"
            readme.write_text(
                "# 说明\n\n" + export.INDEX_BEGIN + "\n"
                "| 工单 | 标题 | 状态 | 标签 |\n| --- | --- | --- | --- |\n"
                "| [#7](7-示例.md) | 特性[simd]:示例 | open | type/feature |\n"
                "| [#9](9-另一张.md) | 另一张 | open | type/feature |\n"
                + export.INDEX_END + "\n\n尾部\n",
                encoding="utf-8", newline="\n",
            )
            export.update_index_entry(Path(folder), _issue(state="closed"))
            text = readme.read_text(encoding="utf-8")
            self.assertIn("| [#7](7-示例.md) | 特性[simd]:示例 | closed | type/feature |", text)
            self.assertEqual(text.count("| [#7]("), 1)
            self.assertIn("| [#9](9-另一张.md) | 另一张 | open | type/feature |", text)
            self.assertTrue(text.endswith("尾部\n"))

    def test_list_all_rejects_stuck_pagination(self):
        """**用例**: 每页都返回同样 50 条时报错, 不把重复页当成取完"""
        with self.assertRaises(GitHostError):
            export.list_all(_StuckAPI, repo="owner/repo")


class _StuckAPI:
    """每次调用都返回同一页的假接口"""

    @staticmethod
    def list_issues(**_kwargs):
        return [_issue(number=index) for index in range(1, 51)]


def _records(start: int, count: int) -> list[dict]:
    """造一页评论记录

    :param start: 起始 id
    :param count: 条数
    :return: 评论原始记录
    """
    return [{"id": start + offset, "created_at": "2026-01-01T00:00:00Z", "body": f"#{start + offset}"}
            for offset in range(count)]


class _PagingAPI:
    """按页返回评论的假接口

    页数设上限，把「分页没有收敛」变成用例失败，而不是让用例自己挂住。

    :param pages: 页码对应的记录，缺页返回空
    """

    def __init__(self, pages: dict[int, list[dict]]):
        """**构造**: 记住页码表与调用轨迹

        :param pages: 页码对应的记录，缺页返回空
        """
        self.pages = pages
        self.calls: list[int] = []

    def list_comments(self, index: int | str, limit: int = 50, page: int = 1,
                      repo: str | None = None) -> list[dict]:
        """**取一页评论**: 超过 20 页即判未收敛

        :param index: 工单号
        :param limit: 每页条数
        :param page: 页码
        :param repo: 仓库标识
        :return: 该页记录
        :raises AssertionError: 取页次数超过上限，说明分页没有收尾
        """
        self.calls.append(page)
        if len(self.calls) > 20:
            raise AssertionError("分页没有收敛")
        return self.pages.get(page, [])


class CommentsPagingTest(unittest.TestCase):
    """评论分页的收尾条件"""

    def test_repeated_last_page_stops(self):
        """**用例**: 越界页反复返回同一批 50 条时收尾，不空转"""
        full = _records(1, 50)
        api = _PagingAPI({1: list(full), 2: list(full)})
        self.assertEqual(len(export.comments_of(api, 7)), 50)
        self.assertEqual(api.calls, [1, 2])

    def test_two_pages_collects_all(self):
        """**用例**: 50 + 10 两页取满 60 条"""
        api = _PagingAPI({1: _records(1, 50), 2: _records(51, 10)})
        self.assertEqual(len(export.comments_of(api, 7)), 60)

    def test_exact_multiple_of_limit_terminates(self):
        """**用例**: 整百条时取满两页，第三页重复即停"""
        api = _PagingAPI({1: _records(1, 50), 2: _records(51, 50), 3: _records(51, 50)})
        self.assertEqual(len(export.comments_of(api, 7)), 100)


class _RepoAPI:
    """记录 `repo` 参数的假接口

    :ivar repos: 每个接口调用收到的仓库标识，按调用顺序
    """

    def __init__(self):
        """**构造**: 清空调用轨迹

        :return: 无
        """
        self.repos: list[str | None] = []

    def list_comments(self, index: int | str, limit: int = 50, page: int = 1,
                      repo: str | None = None) -> list[dict]:
        """**取一页评论**: 记下 repo 后返回空页

        :param index: 工单号
        :param limit: 每页条数
        :param page: 页码
        :param repo: 仓库标识
        :return: 空列表，让取评论一轮收尾
        """
        self.repos.append(repo)
        return []

    def list_issues(self, state: str = "open", limit: int = 30, query: str = "",
                    repo: str | None = None, page: int = 1) -> list[Issue]:
        """**列工单**: 记下 repo 后返回空列表

        :param state: 状态筛选
        :param limit: 每页条数
        :param query: 关键词
        :param repo: 仓库标识
        :param page: 页码
        :return: 空列表，让列表一轮收尾
        """
        self.repos.append(repo)
        return []

    def get_issue(self, index: int | str, repo: str | None = None) -> Issue:
        """**取单张工单**: 记下 repo 后返回示例工单

        :param index: 工单号
        :param repo: 仓库标识
        :return: 示例工单
        """
        self.repos.append(repo)
        return _issue()


class RepoForwardTest(unittest.TestCase):
    """`repo` 往 provider 的透传"""

    def test_comments_of_forwards_repo(self):
        """**用例**: comments_of 把 repo 原样传给 list_comments"""
        api = _RepoAPI()
        export.comments_of(api, 7, repo="A/B")
        self.assertEqual(api.repos, ["A/B"])

    def test_list_all_forwards_repo(self):
        """**用例**: list_all 把 repo 原样传给 list_issues"""
        api = _RepoAPI()
        export.list_all(api, repo="A/B")
        self.assertEqual(api.repos, ["A/B"])

    def test_export_one_uses_same_repo_for_issue_and_comments(self):
        """**用例**: export_one 取工单与取评论用同一个 repo"""
        api = _RepoAPI()
        with tempfile.TemporaryDirectory() as folder:
            export.export_one(api, 7, Path(folder), repo="A/B")
        self.assertEqual(api.repos, ["A/B", "A/B"])


class _SinceAPI:
    """按 `since` 时间游标续取的假接口

    :param first: 首屏返回的记录
    :param rest: 带 `since` 时返回的记录
    :param total: 评论总数；`None` 表示不提供
    """

    def __init__(self, first: list[dict], rest: list[dict], total: int | None = None):
        """**构造**: 记住两批记录与总数

        :param first: 首屏返回的记录
        :param rest: 带 `since` 时返回的记录
        :param total: 评论总数；`None` 表示不提供
        """
        self.first = first
        self.rest = rest
        self.total = total
        self.cursors: list[str] = []

    def list_comments(self, index: int | str, limit: int = 50, page: int = 1,
                      repo: str | None = None, since: str = "") -> list[dict]:
        """**取一页评论**: 无游标给首屏，带游标给后续

        :param index: 工单号
        :param limit: 每页条数
        :param page: 页码
        :param repo: 仓库标识
        :param since: 时间游标
        :return: 该批记录
        """
        self.cursors.append(since)
        return list(self.rest) if since else list(self.first)

    def comment_total(self, index: int | str, repo: str | None = None) -> int | None:
        """**评论总数**

        :param index: 工单号
        :param repo: 仓库标识
        :return: 总数；没有时返回 `None`
        """
        return self.total


class CommentsCapTest(unittest.TestCase):
    """评论超过一页时的续取与缺口校验"""

    def test_since_cursor_collects_beyond_cap(self):
        """**用例**: 首屏 50 条后按 since 续取，重叠部分去重后取满 60 条"""
        first = _records(1, 50)
        rest = _records(45, 16)
        api = _SinceAPI(first, rest, total=60)
        self.assertEqual(len(export.comments_of(api, 7)), 60)
        self.assertEqual(api.cursors[0], "")
        self.assertTrue(api.cursors[1])

    def test_short_total_raises(self):
        """**用例**: 只取到一部分评论时报错，不写半份记录"""
        full = _records(1, 50)
        api = _SinceAPI(full, full, total=80)
        with self.assertRaises(GitHostError):
            export.comments_of(api, 7)

    def test_exact_total_is_accepted(self):
        """**用例**: 总数正好 50、也取到 50 时不算截断"""
        full = _records(1, 50)
        api = _SinceAPI(full, full, total=50)
        self.assertEqual(len(export.comments_of(api, 7)), 50)


if __name__ == "__main__":
    unittest.main()
