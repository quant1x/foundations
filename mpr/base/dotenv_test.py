# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""`base/dotenv` 的离线回归: 项目根 `.env` > 主目录 `.env` > 系统环境变量 > 默认值。

这套优先级与 mopr 的 spec 同口径(C++ / Rust / Go 照同一份逻辑实现), 所以这里不只验
"读得到", 还逐条钉住"谁盖谁"、两份 `.env` 的逐键合并、变量展开以及进程内缓存。
"""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from . import dotenv, filesystem


class DotenvTest(unittest.TestCase):
    def setUp(self) -> None:
        """起临时目录当项目根, 主目录放它下面, 并清空进程内缓存
        """
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        # 项目根标记: `_project_root` 靠它把临时目录认成项目根
        (self.root / "pyproject.toml").write_text("", encoding="utf-8")
        self.home = self.root / "home"
        self.home.mkdir()
        for patcher in (
            patch.object(dotenv, "_starts", return_value=[self.root]),
            patch.object(Path, "home", return_value=self.home),
            patch.object(dotenv, "_cache", None),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def _env_file(self, text: str) -> None:
        """在项目根写一份 `.env`

        :param text: `.env` 全文
        """
        (self.root / ".env").write_text(text, encoding="utf-8")

    def _home_env_file(self, text: str) -> None:
        """在用户主目录写一份 `.env`

        :param text: `.env` 全文
        """
        (self.home / ".env").write_text(text, encoding="utf-8")

    def test_dotenv_beats_os_env(self) -> None:
        """`.env` 与系统环境变量同名时以前者为准
        """
        self._env_file("PANSHI_PROBE=from-dotenv\n")
        with patch.dict(os.environ, {"PANSHI_PROBE": "from-os"}, clear=False):
            self.assertEqual("from-dotenv", dotenv.env("PANSHI_PROBE"))

    def test_os_env_used_when_dotenv_has_no_such_key(self) -> None:
        """两处 `.env` 都没有该键时退到系统环境变量
        """
        self._env_file("PANSHI_OTHER=x\n")
        self._home_env_file("PANSHI_ANOTHER=y\n")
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

    def test_values_expand_both_forms(self) -> None:
        """`${NAME}` 与 `$NAME` 两种写法都换成引用到的取值"""
        self._env_file("PANSHI_BASE=/srv/data\nPANSHI_BRACED=${PANSHI_BASE}/a\nPANSHI_BARE=$PANSHI_BASE/b\n")
        self.assertEqual("/srv/data/a", dotenv.env("PANSHI_BRACED"))
        self.assertEqual("/srv/data/b", dotenv.env("PANSHI_BARE"))

    def test_expansion_uses_the_merged_table(self) -> None:
        """展开取合并表: 主目录那份的值引用到的键被项目根盖过时, 用的是项目根的值
        """
        self._env_file("PANSHI_BASE=/project\n")
        self._home_env_file("PANSHI_BASE=/home\nPANSHI_PROBE=${PANSHI_BASE}/panshi\n")
        self.assertEqual("/project/panshi", dotenv.env("PANSHI_PROBE"))

    def test_expansion_is_recursive(self) -> None:
        """引用套引用: 逐层展开到底"""
        self._env_file("PANSHI_C=leaf\nPANSHI_B=${PANSHI_C}\nPANSHI_A=${PANSHI_B}\n")
        self.assertEqual("leaf", dotenv.env("PANSHI_A"))

    def test_expansion_falls_back_to_os_env(self) -> None:
        """合并表里没有的引用退到系统环境变量
        """
        self._env_file("PANSHI_PROBE=${PANSHI_OS_PROBE}/x\n")
        with patch.dict(os.environ, {"PANSHI_OS_PROBE": "/from-os"}, clear=False):
            self.assertEqual("/from-os/x", dotenv.env("PANSHI_PROBE"))

    def test_undefined_reference_is_kept(self) -> None:
        """引用在两边都查不到时原样保留, 不吃成空串"""
        self._env_file("PANSHI_PROBE=${PANSHI_MISSING}/x\n")
        self.assertEqual("${PANSHI_MISSING}/x", dotenv.env("PANSHI_PROBE"))

    def test_circular_reference_is_kept(self) -> None:
        """引用成环时环上各键停在字面量, 不递归到底也不抛错
        """
        self._env_file("PANSHI_A=${PANSHI_B}\nPANSHI_B=${PANSHI_A}\n")
        self.assertEqual("${PANSHI_B}", dotenv.env("PANSHI_A"))
        self.assertEqual("${PANSHI_A}", dotenv.env("PANSHI_B"))

    def test_double_dollar_is_literal(self) -> None:
        """`$$` 展开成字面 `$`, 后面的名字不再当引用"""
        self._env_file("PANSHI_PROBE=$${PANSHI_OTHER}\n")
        self.assertEqual("${PANSHI_OTHER}", dotenv.env("PANSHI_PROBE"))

    def test_project_root_wins_per_key(self) -> None:
        """两份 `.env` 逐键合并: 同名键取项目根, 只有主目录有的键取主目录
        """
        self._env_file("PANSHI_PROBE=from-root\nPANSHI_ONLY_ROOT=root\n")
        self._home_env_file("PANSHI_PROBE=from-home\nPANSHI_ONLY_HOME=home\n")
        self.assertEqual("from-root", dotenv.env("PANSHI_PROBE"))
        self.assertEqual("root", dotenv.env("PANSHI_ONLY_ROOT"))
        self.assertEqual("home", dotenv.env("PANSHI_ONLY_HOME"))

    def test_home_dotenv_used_when_project_root_has_none(self) -> None:
        """项目根没有 `.env` 时, 主目录那份就是全部依据
        """
        self._home_env_file("PANSHI_PROBE=from-home\n")
        self.assertEqual("from-home", dotenv.env("PANSHI_PROBE"))

    def test_home_only_when_project_root_is_unknown(self) -> None:
        """定位不到项目根时只读主目录, 不拿工作目录附近的 `.env` 顶替
        """
        self._home_env_file("PANSHI_PROBE=from-home\n")
        with patch.object(dotenv, "_project_root", return_value=None):
            self.assertEqual("from-home", dotenv.env("PANSHI_PROBE"))

    def test_project_root_is_located_upwards_from_cwd(self) -> None:
        """起点在深目录时, 按项目根标记向上定位, 取项目根那份 `.env`
        """
        self._env_file("PANSHI_PROBE=root\n")
        nested = self.root / "a" / "b"
        nested.mkdir(parents=True)
        self._home_env_file("PANSHI_PROBE=home\n")
        with patch.object(dotenv, "_starts", return_value=[nested]):
            self.assertEqual("root", dotenv.env("PANSHI_PROBE"))

    def test_values_are_cached_in_process(self) -> None:
        """首次取值读盘并缓存, 之后只查表 —— 进程内改 `.env` 不再重新读取
        """
        self._env_file("PANSHI_PROBE=first\n")
        self.assertEqual("first", dotenv.env("PANSHI_PROBE"))
        self._env_file("PANSHI_PROBE=second\n")
        with patch.object(dotenv, "_parse", wraps=dotenv._parse) as parsed:
            self.assertEqual("first", dotenv.env("PANSHI_PROBE"))
            self.assertEqual(0, parsed.call_count)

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
