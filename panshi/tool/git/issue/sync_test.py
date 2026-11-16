# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""Offline tests for idempotent issue synchronization between hosts."""

from __future__ import annotations

import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

from . import sync
from ._base import GitHostError, Issue, Label

SOURCE_REPO = "NextAccounting/su-zhen-erp"
TARGET_REPO = "NextAccounting/su-zhen-erp"


def _codeberg_issue(number: int = 5, **values) -> Issue:
    """造一张 Codeberg 工单(数字单号)

    :param number: 单号
    :param values: 覆盖默认字段的取值
    :return: 工单对象
    """
    record = {
        "number": number,
        "issue_id": number,
        "title": "Source title",
        "state": "closed",
        "url": f"https://codeberg.org/{SOURCE_REPO}/issues/{number}",
        "body": "Source body",
        "labels": ("type/feature", "status/done"),
        "assignees": ("alice",),
        "milestone": "",
    }
    record.update(values)
    return Issue(**record)


def _gitee_issue(number: str = "IKRKC9", **values) -> Issue:
    """造一张 Gitee 工单(单号是字母数字串)

    :param number: 单号
    :param values: 覆盖默认字段的取值
    :return: 工单对象
    """
    record = {
        "number": number,
        "issue_id": 34447859,
        "title": "Gitee title",
        "state": "closed",
        "url": f"https://gitee.com/{SOURCE_REPO}/issues/{number}",
        "body": "Gitee body",
        "labels": ("feature", "已完成"),
        "assignees": ("wangfeng",),
        "milestone": "",
    }
    record.update(values)
    return Issue(**record)


def _target_issue(number: int, source_number, host: str = "codeberg", **values) -> Issue:
    """造一张已镜像到目标端的工单(正文带来源标记)

    :param number: 目标端单号
    :param source_number: 来源端单号
    :param host: 来源托管方
    :param values: 覆盖默认字段的取值
    :return: 工单对象
    """
    record = {
        "number": number,
        "title": "Source title",
        "state": "closed",
        "url": f"https://example.invalid/{TARGET_REPO}/issues/{number}",
        "body": sync._body_with_marker(
            "Source body", sync._issue_marker(host, SOURCE_REPO, source_number), host
        ),
        "labels": ("type/feature", "status/done"),
        "assignees": ("alice",),
        "milestone": "",
    }
    record.update(values)
    return Issue(**record)


class MarkerTest(unittest.TestCase):
    def test_marker_carries_source_host(self):
        """**用例**: 工单与评论的标记都带来源托管方与仓库
        """
        self.assertEqual(
            sync._issue_marker("gitee", SOURCE_REPO, "IKRKC9"),
            f"<!-- gitee-issue:{SOURCE_REPO}#IKRKC9 -->",
        )
        self.assertEqual(
            sync._comment_marker("codeberg", SOURCE_REPO, 5, 41),
            f"<!-- codeberg-comment:{SOURCE_REPO}#5:41 -->",
        )

    def test_gitee_marker_round_trips_with_string_number(self):
        """**用例**: Gitee 的字母数字单号能原样写入并读回
        """
        body = sync._body_with_marker("body", sync._issue_marker("gitee", SOURCE_REPO, "IKRKC9"),
                                      "gitee")
        self.assertEqual(sync._marker_number(body, "gitee", SOURCE_REPO), "IKRKC9")

    def test_legacy_codeberg_marker_is_still_recognized(self):
        """**用例**: 旧格式标记仍能识别
        """
        legacy = f"<!-- codeberg-issue:{SOURCE_REPO}#7 -->"
        self.assertEqual(sync._marker_number(legacy, "codeberg", SOURCE_REPO), "7")

    def test_replacing_marker_keeps_other_sources(self):
        """**用例**: 换标记只换本来源的, 别的来源标记保留
        """
        body = (f"body\n<!-- gitee-issue:{SOURCE_REPO}#IKRKC9 -->\n"
                f"<!-- codeberg-issue:{SOURCE_REPO}#7 -->")
        updated = sync._body_with_marker(body, sync._issue_marker("gitee", SOURCE_REPO, "IKRKC9"),
                                         "gitee")
        self.assertEqual(sync._marker_number(updated, "gitee", SOURCE_REPO), "IKRKC9")
        self.assertEqual(sync._marker_number(updated, "codeberg", SOURCE_REPO), "7")


class PaginationTest(unittest.TestCase):
    def test_issue_pagination_reads_until_short_page(self):
        """**用例**: 工单分页读到不满一页即停
        """
        class Provider:
            pages = []
            seen_pages = []

            @classmethod
            def list_issues(cls, *, page, **kwargs):
                """替身: 按页返回固定工单

                :param page: 页码
                :param kwargs: 其余参数
                :return: 该页工单
                """
                cls.seen_pages.append(page)
                return cls.pages[page - 1]

        Provider.pages = [[_codeberg_issue(index) for index in range(50)],
                          [_codeberg_issue(50)]]
        result = sync._all_issues(Provider, SOURCE_REPO)
        self.assertEqual(len(result), 51)
        self.assertEqual(Provider.seen_pages, [1, 2])

    def test_comment_pagination_reads_all_pages(self):
        """**用例**: 评论分页读满所有页
        """
        class Provider:
            seen_pages = []

            @classmethod
            def list_comments(cls, index, *, page, **kwargs):
                """替身: 按页返回固定评论

                :param index: 工单号
                :param page: 页码
                :param kwargs: 其余参数
                :return: 该页评论
                """
                cls.seen_pages.append(page)
                return ([{"id": number} for number in range(50)] if page == 1
                        else [{"id": 50}])

        result = sync._all_comments(Provider, _codeberg_issue(), SOURCE_REPO)
        self.assertEqual(len(result), 51)
        self.assertEqual(Provider.seen_pages, [1, 2])

    def test_milestone_pagination_stops_when_provider_ignores_page(self):
        """**用例**: 平台忽略 page 参数时按"本页无新 ID"停机，不死循环
        """
        class Provider:
            calls = 0

            @classmethod
            def list_milestones(cls, state, *, repo, limit, page):
                """替身: 每次都返回同一页里程碑

                :param state: 状态筛选
                :param repo: 仓库标识
                :param limit: 每页条数
                :param page: 页码
                :return: 固定里程碑列表
                """
                cls.calls += 1
                return [_milestone(number, "0.2.0") for number in range(50)]

        result = sync._all_milestones(Provider, SOURCE_REPO)
        self.assertEqual(len(result), 50)
        self.assertEqual(Provider.calls, 2)


def _milestone(number: int, title: str):
    """造一个里程碑

    :param number: 编号
    :param title: 标题
    :return: 里程碑对象
    """
    from ._base import Milestone
    return Milestone(id=number, title=title)


class _SyncCase(unittest.TestCase):
    source_host = ""
    target_host = ""
    source_issue = staticmethod(_codeberg_issue)

    def setUp(self):
        """**建夹具**: 把两端适配器的方法全部换成替身, 记录写入动作
        """
        self.target_issues = []
        self.target_comments = {}
        self.created = []
        self.updated = []
        self.created_labels = []
        self.target_labels = [Label(1, "type/feature"), Label(2, "status/done")]
        self.source_comments = [{"id": 41, "body": "A source comment"}]
        self.target_labels_created_with = []
        self.source = sync.provider_of(self.source_host)
        self.target = sync.provider_of(self.target_host)
        self.issue = self.source_issue()
        self.patches = [
            patch.object(self.source, "repo_name", side_effect=lambda repo: repo),
            patch.object(self.target, "repo_name", side_effect=lambda repo: repo),
            patch.object(self.source, "list_issues", side_effect=lambda **kw: [self.issue]),
            patch.object(self.target, "list_issues",
                         side_effect=lambda **kw: list(self.target_issues)),
            patch.object(self.source, "list_labels", side_effect=lambda **kw: []),
            patch.object(self.source, "list_milestones", side_effect=lambda *a, **kw: []),
            patch.object(self.target, "list_milestones", side_effect=lambda *a, **kw: []),
            patch.object(self.target, "list_labels",
                         side_effect=lambda **kw: list(self.target_labels)),
            patch.object(self.target, "create_label", side_effect=self._create_label),
            patch.object(self.source, "list_comments",
                         side_effect=lambda *a, **kw: list(self.source_comments)),
            patch.object(self.target, "list_comments",
                         side_effect=self._list_target_comments),
            patch.object(self.target, "create_issue", side_effect=self._create_issue),
            patch.object(self.target, "update_issue", side_effect=self._update_issue),
            patch.object(self.target, "add_comment", side_effect=self._add_comment),
        ]
        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)

    def _run(self, **kwargs):
        """跑一次同步并截获标准输出

        :param kwargs: 透传给 `sync_issues`
        :return: `(同步结果, 标准输出文本)`
        """
        output = StringIO()
        with redirect_stdout(output):
            result = sync.sync_issues(self.source_host, SOURCE_REPO,
                                      self.target_host, TARGET_REPO, **kwargs)
        return result, output.getvalue()

    def _create_issue(self, title, body, labels, assignees, **kwargs):
        """替身: 记下建单动作并回一张工单

        :param title: 标题
        :param body: 正文
        :param labels: 标签
        :param assignees: 指派
        :param kwargs: 其余参数
        :return: 新建的工单
        """
        self.assertTrue(set(labels).issubset({label.name for label in self.target_labels}))
        number = 101 + len(self.created)
        issue = Issue(
            number=number,
            title=title,
            state="closed" if kwargs.get("closed") else "open",
            url=f"https://example.invalid/{TARGET_REPO}/issues/{number}",
            body=body,
            labels=tuple(labels),
            assignees=tuple(assignees),
        )
        self.created.append(issue)
        self.target_issues.append(issue)
        return issue

    def _create_label(self, name, color, description, **kwargs):
        """替身: 记下建标签动作

        :param name: 标签名
        :param color: 颜色
        :param description: 说明
        :param kwargs: 其余参数
        :return: 新建的标签
        """
        label = Label(len(self.target_labels) + 1, name, color, description)
        self.created_labels.append(label)
        self.target_labels.append(label)
        return label

    def _update_issue(self, number, **kwargs):
        """替身: 记下改单参数并返回改后的工单

        :param number: 目标端单号
        :param kwargs: 要改的字段
        :return: 更新后的工单
        """
        current = next(issue for issue in self.target_issues if issue.number == number)
        updated = Issue(
            number=current.number,
            title=kwargs.get("title", current.title),
            state=kwargs.get("state", current.state),
            url=current.url,
            body=kwargs.get("body", current.body),
            labels=tuple(kwargs.get("labels", current.labels)),
            assignees=tuple(kwargs.get("assignees", current.assignees)),
            milestone="",
        )
        self.updated.append(kwargs)
        self.target_issues[self.target_issues.index(current)] = updated
        return updated

    def _list_target_comments(self, index, **kwargs):
        """替身: 返回目标工单已有评论

        :param index: 工单号
        :param kwargs: 其余参数
        :return: 评论列表
        """
        return list(self.target_comments.get(index, []))

    def _add_comment(self, index, body, **kwargs):
        """替身: 记下追加的评论

        :param index: 工单号
        :param body: 评论正文
        :param kwargs: 其余参数
        """
        self.target_comments.setdefault(index, []).append({"id": len(self.target_comments) + 1,
                                                           "body": body})


class CodebergToGitHubTest(_SyncCase):
    source_host = "codeberg"
    target_host = "github"

    def test_deferred_source_issue_maps_to_open_target_issue(self):
        """**用例**: 来源端搁置的单在目标端是开着的, 并带搁置状态标签
        """
        source = _codeberg_issue(state="open", labels=("type/feature", "status/deferred"))
        labels, state = sync._target_issue(source, "codeberg", SOURCE_REPO, "github", TARGET_REPO)
        self.assertEqual(state, "open")
        self.assertIn("status/deferred", labels)

    def test_repeated_sync_creates_once_and_copies_comment_once(self):
        """**用例**: 重复同步只建一次单、只补一次评论(幂等)
        """
        first, _ = self._run()
        second, _ = self._run()
        self.assertEqual((first.created, first.updated, first.comments_added), (1, 0, 1))
        self.assertEqual((second.created, second.updated, second.unchanged,
                          second.comments_added), (0, 0, 1, 0))
        self.assertEqual(len(self.created), 1)
        self.assertIn(sync._issue_marker("codeberg", SOURCE_REPO, 5), self.created[0].body)
        self.assertIn(
            sync._comment_marker("codeberg", SOURCE_REPO, 5, 41),
            self.target_comments[101][0]["body"],
        )

    def test_issues_are_processed_in_ascending_number_order_and_report_progress(self):
        """**用例**: 按内部 ID 升序处理并逐张打印进度
        """
        self.source.list_issues.side_effect = lambda **kw: [
            _codeberg_issue(20, issue_id=10, title="Issue 20"),
            _codeberg_issue(5, issue_id=30, title="Issue 5"),
            _codeberg_issue(12, issue_id=20, title="Issue 12"),
        ]
        self.source.list_comments.side_effect = lambda *a, **kw: []
        result, output = self._run()
        self.assertEqual(result.created, 3)
        self.assertEqual([issue.title for issue in self.created],
                         ["Issue 20", "Issue 12", "Issue 5"])
        self.assertIn("按内部 ID 升序处理", output)
        self.assertIn("[1/3] 处理 Codeberg #20 (ID 10): Issue 20", output)
        self.assertIn("已创建 GitHub #101；新增评论 0 条", output)
        self.assertIn("同步完成: 新建 3", output)

    def test_updates_existing_issue_fields(self):
        """**用例**: 已镜像的单按来源更新标题与状态
        """
        self.target_issues.append(_target_issue(101, 5, title="Stale title"))
        result, _ = self._run()
        self.assertEqual((result.created, result.updated), (0, 1))
        self.assertEqual(len(self.updated), 1)
        self.assertEqual(self.updated[0]["title"], "Source title")
        self.assertEqual(self.updated[0]["state"], "closed")

    def test_preserves_and_reports_target_only_issue(self):
        """**用例**: 目标端独有的单不删不改, 只在结果里列出
        """
        extra = Issue(202, "GitHub only", "open", "https://example.invalid/202")
        self.target_issues.append(extra)
        result, _ = self._run()
        self.assertEqual(result.target_only, (extra,))
        self.assertEqual(self.target_issues[0], extra)

    def test_missing_target_labels_are_created_before_issue(self):
        """**用例**: 目标端缺标签时先建标签再建单
        """
        self.target_labels = []
        result, _ = self._run()
        self.assertEqual(result.created, 1)
        self.assertEqual([label.name for label in self.created_labels],
                         ["status/done", "type/feature"])

    def test_duplicate_source_markers_fail_before_writes(self):
        """**用例**: 目标端有多张同来源镜像时在写入前报错
        """
        self.target_issues.extend([_target_issue(101, 5, "codeberg"),
                                   _target_issue(102, 5, "codeberg")])
        with self.assertRaisesRegex(GitHostError, "多个 Issue"):
            self._run()
        self.assertEqual(self.created, [])

    def test_missing_source_issue_id_fails_before_writes(self):
        """**用例**: 来源单缺内部 ID 时在写入前报错
        """
        self.source.list_issues.side_effect = lambda **kw: [_codeberg_issue(issue_id=None)]
        with self.assertRaisesRegex(GitHostError, "缺少有效的内部 ID"):
            self._run()
        self.assertEqual(self.created, [])

    def test_missing_source_comment_id_fails_explicitly(self):
        """**用例**: 来源评论缺 ID 时显式报错, 不做模糊去重
        """
        self.source.list_comments.side_effect = None
        self.source.list_comments.return_value = [{"body": "no identifier"}]
        with self.assertRaisesRegex(GitHostError, "缺少 ID"):
            self._run()


class GiteeToCodebergTest(_SyncCase):
    source_host = "gitee"
    target_host = "codeberg"
    source_issue = staticmethod(_gitee_issue)

    def test_string_number_is_used_for_marker_and_dedup(self):
        """**用例**: 字母数字单号用于标记与去重
        """
        self.issue = _gitee_issue(number="IKRKC9")
        first, _ = self._run()
        second, _ = self._run()
        self.assertEqual((first.created, second.created, second.unchanged), (1, 0, 1))
        self.assertIn("<!-- gitee-issue:NextAccounting/su-zhen-erp#IKRKC9 -->",
                      self.created[0].body)
        self.assertIn("<!-- gitee-comment:NextAccounting/su-zhen-erp#IKRKC9:41 -->",
                      self.target_comments[101][0]["body"])

    def test_gitee_labels_are_translated_through_canonical_names(self):
        """**用例**: Gitee 标签经本体名翻译成目标端标签
        """
        labels, state = sync._target_issue(_gitee_issue(), "gitee", SOURCE_REPO,
                                           "codeberg", TARGET_REPO)
        self.assertEqual(state, "closed")
        self.assertEqual(set(labels), {"type/feature", "status/done"})

    def test_rejected_issue_lands_closed_with_closing_label(self):
        """**用例**: 已拒绝的单在目标端关闭并带结案标签
        """
        source = _gitee_issue(state="rejected", labels=("bug",))
        labels, state = sync._target_issue(source, "gitee", SOURCE_REPO,
                                           "codeberg", TARGET_REPO)
        self.assertEqual(state, "closed")
        self.assertIn("status/obsolete", labels)

    def test_rejected_issue_is_created_closed(self):
        """**用例**: 已拒绝的单直接建成关闭状态
        """
        self.issue = _gitee_issue(state="rejected", labels=("bug",))
        result, _ = self._run()
        self.assertEqual(result.created, 1)
        self.assertEqual(self.created[0].state, "closed")
        self.assertIn("status/obsolete", self.created[0].labels)

    def test_skip_assignees_drops_cross_platform_user(self):
        """**用例**: `--skip-assignees` 时不带指派并给出提示
        """
        result, output = self._run(skip_assignees=True)
        self.assertEqual(result.created, 1)
        self.assertEqual(self.created[0].assignees, ())
        self.assertIn("已跳过指派", output)

    def test_limit_processes_only_first_issues_by_internal_id(self):
        """**用例**: `--limit` 只处理内部 ID 最小的前 N 条
        """
        self.source.list_issues.side_effect = lambda **kw: [
            _gitee_issue("IKB", issue_id=30, title="Third"),
            _gitee_issue("IKA", issue_id=10, title="First"),
            _gitee_issue("IKC", issue_id=20, title="Second"),
        ]
        self.source.list_comments.side_effect = lambda *a, **kw: []
        result, output = self._run(limit=2)
        self.assertEqual(result.created, 2)
        self.assertEqual([issue.title for issue in self.created], ["First", "Second"])
        self.assertIn("试跑模式", output)

    def test_legacy_mirror_with_codeberg_marker_is_not_matched(self):
        """**用例**: 别的来源标记的旧镜像不被认成本来源, 列为目标端独有
        """
        legacy = Issue(303, "Old mirror", "closed", "https://example.invalid/303",
                       body=f"body\n<!-- codeberg-issue:{SOURCE_REPO}#7 -->")
        self.target_issues.append(legacy)
        result, _ = self._run()
        self.assertEqual(result.created, 1)
        self.assertIn(legacy, result.target_only)


if __name__ == "__main__":
    unittest.main()
