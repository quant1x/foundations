# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""`base/dotenv` 的离线回归: `.env` > 系统环境变量 > 默认值。

这套优先级与 mopr 的 spec 同口径(C++ / Rust / Go 照同一份逻辑实现), 所以这里不只验
"读得到", 还逐条钉住"谁盖谁"以及 `.env` 的查找方向。
"""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from . import dotenv, filesystem


class DotenvTest(unittest.TestCase):
    def setUp(self) -> None:
        """起临时目录, 并把 `.env` 查找起点收窄到它, 真实仓库根的 `.env` 不会漏进来
        """
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        # 查找起点收窄到临时目录: 真实仓库根的 .env 不会漏进来
        starts = patch.object(dotenv, "_starts", return_value=[self.root])
        starts.start()
        self.addCleanup(starts.stop)

    def _env_file(self, text: str) -> None:
        """在临时目录写一份 `.env`

        :param text: `.env` 全文
        """
        (self.root / ".env").write_text(text, encoding="utf-8")

    def test_dotenv_beats_os_env(self) -> None:
        """`.env` 与系统环境变量同名时以前者为准
        """
        self._env_file("PANSHI_PROBE=from-dotenv\n")
        with patch.dict(os.environ, {"PANSHI_PROBE": "from-os"}, clear=False):
            self.assertEqual("from-dotenv", dotenv.env("PANSHI_PROBE"))

    def test_os_env_used_when_dotenv_has_no_such_key(self) -> None:
        """就近的 `.env` 没有该键时退到系统环境变量
        """
        self._env_file("PANSHI_OTHER=x\n")
        with patch.dict(os.environ, {"PANSHI_PROBE": "from-os"}, clear=False):
            self.assertEqual("from-os", dotenv.env("PANSHI_PROBE"))

    def test_default_when_neither_has_it(self) -> None:
        """两处都没有该键时给默认值, 没给默认值则为空串
        """
        self._env_file("PANSHI_OTHER=x\n")
        with patch.dict(os.environ, {"PANSHI_PROBE": ""}, clear=False):
            self.assertEqual("fallback", dotenv.env("PANSHI_PROBE", "fallback"))
            self.assertEqual("", dotenv.env("PANSHI_PROBE"))

    def test_quotes_and_padding_are_stripped(self) -> None:
        """成对引号剥掉, 引号内的空白一并 trim
        """
        self._env_file('PANSHI_PROBE="  quoted  "\nPANSHI_SINGLE=\'single\'\n')
        self.assertEqual("quoted", dotenv.env("PANSHI_PROBE"))
        self.assertEqual("single", dotenv.env("PANSHI_SINGLE"))

    def test_inline_comment_export_prefix_and_bom(self) -> None:
        """BOM、`export ` 前缀与行内 `# 注释` 都要正确去掉
        """
        self._env_file("\ufeffexport PANSHI_PROBE=token  # 备注\nPANSHI_HASH=\"a#b/c\"\n")
        self.assertEqual("token", dotenv.env("PANSHI_PROBE"))
        self.assertEqual("a#b/c", dotenv.env("PANSHI_HASH"))

    def test_values_are_not_expanded(self) -> None:
        """值取字面量: `${NAME}` / `$NAME` 不换成别的变量, 键名也不做替换"""
        self._env_file("PANSHI_BASE=/srv/data\nPANSHI_PROBE=${PANSHI_BASE}/panshi\n")
        self.assertEqual("${PANSHI_BASE}/panshi", dotenv.env("PANSHI_PROBE"))

    def test_finds_dotenv_upwards_from_cwd(self) -> None:
        """起点在深目录时, 逐级向上找到项目根的 `.env`
        """
        self._env_file("PANSHI_PROBE=up\n")
        nested = self.root / "a" / "b"
        nested.mkdir(parents=True)
        with patch.object(dotenv, "_starts", return_value=[nested]):
            self.assertEqual("up", dotenv.env("PANSHI_PROBE"))

    def test_nearest_dotenv_wins(self) -> None:
        """就近者优先: 更近的 `.env` 没有该键时退环境变量, 不去翻远处的旧配置"""
        self._env_file("PANSHI_PROBE=far\n")
        nested = self.root / "a"
        nested.mkdir()
        (nested / ".env").write_text("PANSHI_OTHER=x\n", encoding="utf-8")
        with patch.object(dotenv, "_starts", return_value=[nested]), \
             patch.dict(os.environ, {"PANSHI_PROBE": "from-os"}, clear=False):
            self.assertEqual("from-os", dotenv.env("PANSHI_PROBE"))

    def test_home_dotenv_is_the_last_resort(self) -> None:
        """各起点都没有 `.env` 时才退到用户主目录的 `~/.env`
        """
        home = self.root / "home"
        home.mkdir()
        (home / ".env").write_text("PANSHI_PROBE=from-home\n", encoding="utf-8")
        empty = self.root / "nowhere"
        empty.mkdir()
        with patch.object(dotenv, "_starts", return_value=[empty]), \
             patch.object(Path, "home", return_value=home):
            self.assertEqual("from-home", dotenv.env("PANSHI_PROBE"))

    def test_blank_key_is_empty(self) -> None:
        """空键与全空白键一律给空串
        """
        self.assertEqual("", dotenv.read_dotenv(""))
        self.assertEqual("", dotenv.read_dotenv("   "))

    def test_homedir_honours_dotenv(self) -> None:
        """数据根目录由 `homedir()` 推出 —— `.env` 能改它, 测试才不必逐个 patch 路径"""
        target = str(self.root / "data-root")
        self._env_file(f"PANSHI_HOME={target}\n")
        with patch.object(filesystem, "_env", dotenv.env), \
             patch.dict(os.environ, {"PANSHI_HOME": "C:/somewhere/else"}, clear=False):
            self.assertEqual(target, filesystem.homedir())


if __name__ == "__main__":
    unittest.main()
