# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""发布工具上传步的用例."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from panshi.tool.publish.__main__ import upload


class PublishUploadTest(unittest.TestCase):
    """上传步交给 twine 的发行物路径必须能在工作目录下解析."""

    def test_upload_passes_dist_relative_paths(self):
        """**用例**: 交给 twine 的是相对项目根的路径, 与 cwd 拼起来就是 dist/ 里那两个文件"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dist = root / "dist"
            dist.mkdir()
            sdist = dist / "demo-1.0.0.tar.gz"
            wheel = dist / "demo-1.0.0-py3-none-any.whl"
            sdist.write_bytes(b"")
            wheel.write_bytes(b"")

            with mock.patch("panshi.tool.publish.__main__._run", return_value=0) as run:
                upload(mock.MagicMock(), sys.executable, root, (sdist, wheel), no_rich=True)

            report, argv, cwd, extra = run.call_args.args
            self.assertEqual(cwd, root)
            self.assertEqual(argv[2:4], ["twine", "upload"])
            self.assertEqual(argv[4:], ["dist/demo-1.0.0.tar.gz", "dist/demo-1.0.0-py3-none-any.whl"])
            for name in argv[4:]:
                self.assertTrue((cwd / name).is_file(), name)
            self.assertEqual(extra, {"TWINE_DISABLE_PROGRESS_BAR": "1"})


if __name__ == "__main__":
    unittest.main()
