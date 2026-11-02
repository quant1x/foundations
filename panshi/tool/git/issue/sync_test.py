# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""Offline tests for idempotent Codeberg-to-GitHub issue synchronization."""

from __future__ import annotations

import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

from . import sync
from ._base import GitHostError, Issue, Label

SOURCE_REPO = "NextAccounting/su-zhen-erp"
TARGET_REPO = "NextAccounting/su-zhen-erp"


def _source_issue(number: int = 5, **values) -> Issue:
    record = {
        "number": number,
        "issue_id": number,
        "title": "Source title",
        "state": "closed",
        "url": "https://codeberg.org/NextAccounting/su-zhen-erp/issues/5",
        "body": "Source body",
        "labels": ("type/feature", "status/done"),
        "assignees": ("alice",),
        "milestone": "",
    }
    record.update(values)
    return Issue(**record)


def _target_issue(number: int, source_number: int, **values) -> Issue:
    record = {
        "number": number,
        "title": "Source title",
        "state": "closed",
        "url": f"https://github.com/{TARGET_REPO}/issues/{number}",
        "body": sync._body_with_marker(
            "Source body", sync._issue_marker(SOURCE_REPO, source_number)
        ),
        "labels": ("type/feature", "status/done"),
        "assignees": ("alice",),
        "milestone": "",
    }
    record.update(values)
    return Issue(**record)


class SyncPaginationTest(unittest.TestCase):
    def test_issue_pagination_reads_until_short_page(self):
        class Provider:
            pages = []
            seen_pages = []

            @classmethod
            def list_issues(cls, *, page, **kwargs):
                cls.seen_pages.append(page)
                return cls.pages[page - 1]

        Provider.pages = [[_source_issue(index) for index in range(50)],
                          [_source_issue(50)]]
        result = sync._all_issues(Provider, SOURCE_REPO)
        self.assertEqual(len(result), 51)
        self.assertEqual(Provider.seen_pages, [1, 2])

    def test_comment_pagination_reads_all_pages(self):
        class Provider:
            seen_pages = []

            @classmethod
            def list_comments(cls, index, *, page, **kwargs):
                cls.seen_pages.append(page)
                return ([{"id": number} for number in range(50)] if page == 1
                        else [{"id": 50}])

        result = sync._all_comments(Provider, _source_issue(), SOURCE_REPO)
        self.assertEqual(len(result), 51)
        self.assertEqual(Provider.seen_pages, [1, 2])


class IssueSyncTest(unittest.TestCase):
    def setUp(self):
        self.source = _source_issue()
        self.source_comments = [{"id": 41, "body": "A source comment"}]
        self.target_issues = []
        self.target_comments = {}
        self.created = []
        self.updated = []
        self.target_labels = [Label(1, "type/feature"), Label(2, "status/done")]
        self.created_labels = []

        self.patches = [
            patch.object(sync.codeberg, "repo_name", side_effect=lambda repo: repo),
            patch.object(sync.github, "repo_name", side_effect=lambda repo: repo),
            patch.object(sync.codeberg, "list_issues", return_value=[self.source]),
            patch.object(sync.github, "list_issues",
                         side_effect=lambda **kwargs: list(self.target_issues)),
            patch.object(sync.codeberg, "list_labels", return_value=[
                Label(1, "type/feature", color="123456", description="Feature"),
                Label(2, "status/done", color="654321", description="Done"),
            ]),
            patch.object(sync.codeberg, "list_milestones", return_value=[]),
            patch.object(sync.github, "list_milestones", return_value=[]),
            patch.object(sync.github, "list_labels",
                         side_effect=lambda **kwargs: list(self.target_labels)),
            patch.object(sync.github, "create_label", side_effect=self._create_label),
            patch.object(sync.codeberg, "list_comments",
                         side_effect=lambda *args, **kwargs: list(self.source_comments)),
            patch.object(sync.github, "list_comments",
                         side_effect=self._list_target_comments),
            patch.object(sync.github, "create_issue", side_effect=self._create_issue),
            patch.object(sync.github, "update_issue", side_effect=self._update_issue),
            patch.object(sync.github, "add_comment", side_effect=self._add_comment),
        ]
        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)

    def _create_issue(self, title, body, labels, assignees, **kwargs):
        self.assertTrue(set(labels).issubset({label.name for label in self.target_labels}))
        number = 101 + len(self.created)
        issue = Issue(
            number=number,
            title=title,
            state="closed" if kwargs.get("closed") else "open",
            url=f"https://github.com/NextAccounting/su-zhen-erp/issues/{number}",
            body=body,
            labels=tuple(labels),
            assignees=tuple(assignees),
        )
        self.created.append(issue)
        self.target_issues.append(issue)
        return issue

    def _create_label(self, name, color, description, **kwargs):
        label = Label(len(self.target_labels) + 1, name, color, description)
        self.created_labels.append(label)
        self.target_labels.append(label)
        return label

    def _update_issue(self, number, **kwargs):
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
        return list(self.target_comments.get(index, []))

    def _add_comment(self, index, body, **kwargs):
        self.target_comments.setdefault(index, []).append({"id": len(self.target_comments) + 1,
                                                            "body": body})

    def test_open_deferred_source_issue_maps_to_open_github_issue(self):
        source = _source_issue(
            state="open",
            labels=("type/feature", "status/deferred"),
        )
        self.assertEqual(sync._github_state(source, SOURCE_REPO), "open")

    def test_repeated_sync_creates_once_and_copies_comment_once(self):
        first = sync.sync_issues(SOURCE_REPO, TARGET_REPO)
        second = sync.sync_issues(SOURCE_REPO, TARGET_REPO)
        self.assertEqual((first.created, first.updated, first.comments_added), (1, 0, 1))
        self.assertEqual((second.created, second.updated, second.unchanged,
                          second.comments_added), (0, 0, 1, 0))
        self.assertEqual(len(self.created), 1)
        self.assertIn(sync._issue_marker(SOURCE_REPO, 5), self.created[0].body)
        self.assertIn(
            sync._comment_marker(SOURCE_REPO, 5, 41),
            self.target_comments[101][0]["body"],
        )

    def test_issues_are_processed_in_ascending_number_order_and_report_progress(self):
        issues = [
            _source_issue(20, issue_id=10, title="Issue 20"),
            _source_issue(5, issue_id=30, title="Issue 5"),
            _source_issue(12, issue_id=20, title="Issue 12"),
        ]
        sync.codeberg.list_issues.return_value = issues
        sync.codeberg.list_comments.side_effect = None
        sync.codeberg.list_comments.return_value = []
        output = StringIO()

        with redirect_stdout(output):
            result = sync.sync_issues(SOURCE_REPO, TARGET_REPO)

        self.assertEqual(result.created, 3)
        self.assertEqual([issue.title for issue in self.created],
                         ["Issue 20", "Issue 12", "Issue 5"])
        self.assertIn("按内部 ID 升序处理", output.getvalue())
        self.assertIn("[1/3] 处理 Codeberg #20 (ID 10): Issue 20", output.getvalue())
        self.assertIn("已创建 GitHub #101；新增评论 0 条", output.getvalue())
        self.assertIn("同步完成: 新建 3", output.getvalue())

    def test_updates_existing_issue_fields(self):
        self.target_issues.append(_target_issue(101, 5, title="Stale title"))
        result = sync.sync_issues(SOURCE_REPO, TARGET_REPO)
        self.assertEqual((result.created, result.updated), (0, 1))
        self.assertEqual(len(self.updated), 1)
        self.assertEqual(self.updated[0]["title"], "Source title")
        self.assertEqual(self.updated[0]["state"], "closed")

    def test_preserves_and_reports_github_only_issue(self):
        extra = Issue(202, "GitHub only", "open", "https://github.com/example/202")
        self.target_issues.append(extra)
        result = sync.sync_issues(SOURCE_REPO, TARGET_REPO)
        self.assertEqual(result.github_only, (extra,))
        self.assertEqual(self.target_issues[0], extra)

    def test_missing_github_labels_are_created_before_issue(self):
        self.target_labels = []
        result = sync.sync_issues(SOURCE_REPO, TARGET_REPO)
        self.assertEqual(result.created, 1)
        self.assertEqual([label.name for label in self.created_labels],
                         ["status/done", "type/feature"])
        self.assertEqual(self.created_labels[0].color, "654321")

    def test_duplicate_source_markers_fail_before_writes(self):
        self.target_issues.extend([_target_issue(101, 5), _target_issue(102, 5)])
        with self.assertRaisesRegex(GitHostError, "多个 Issue"):
            sync.sync_issues(SOURCE_REPO, TARGET_REPO)
        self.assertEqual(self.created, [])

    def test_missing_source_issue_id_fails_before_writes(self):
        sync.codeberg.list_issues.return_value = [_source_issue(issue_id=None)]
        with self.assertRaisesRegex(GitHostError, "缺少有效的内部 ID"):
            sync.sync_issues(SOURCE_REPO, TARGET_REPO)
        self.assertEqual(self.created, [])

    def test_missing_source_comment_id_fails_explicitly(self):
        sync.codeberg.list_comments.side_effect = None
        sync.codeberg.list_comments.return_value = [{"body": "no identifier"}]
        with self.assertRaisesRegex(GitHostError, "缺少 ID"):
            sync.sync_issues(SOURCE_REPO, TARGET_REPO)


if __name__ == "__main__":
    unittest.main()
