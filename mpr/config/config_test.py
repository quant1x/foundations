# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""`mpr.config` 的离线用例: 配置解析的失败约定与目录派生。"""

import os
import tempfile
import unittest
from unittest import mock

from mpr.config import Quant1XConfig, config, get_quant1x_config_filename, load_config


class LoadConfigTest(unittest.TestCase):
    """`load_config` 的取值与失败约定"""

    def test_values(self) -> None:
        """正常文件的字典原样返回
        """
        with tempfile.TemporaryDirectory() as directory:
            target = os.path.join(directory, 'quant1x.yaml')
            with open(target, 'w', encoding='utf-8', newline='\n') as handle:
                handle.write('basedir: /data\nport: 8080\n')
            self.assertEqual({'basedir': '/data', 'port': 8080}, load_config(target))

    def test_empty(self) -> None:
        """空文件给空字典
        """
        with tempfile.TemporaryDirectory() as directory:
            target = os.path.join(directory, 'empty.yaml')
            with open(target, 'w', encoding='utf-8', newline='\n'):
                pass
            self.assertEqual({}, load_config(target))

    def test_missing(self) -> None:
        """文件不存在转成 ValueError
        """
        with tempfile.TemporaryDirectory() as directory:
            target = os.path.join(directory, 'missing.yaml')
            with self.assertRaises(ValueError) as caught:
                load_config(target)
            self.assertIn('不存在', str(caught.exception))

    def test_syntax(self) -> None:
        """语法错误转成 ValueError 并带上 YAML 前缀
        """
        with tempfile.TemporaryDirectory() as directory:
            target = os.path.join(directory, 'bad.yaml')
            with open(target, 'w', encoding='utf-8', newline='\n') as handle:
                handle.write('a: [1\n')
            with self.assertRaises(ValueError) as caught:
                load_config(target)
            self.assertTrue(str(caught.exception).startswith('YAML格式错误: '))

    def test_read_failure(self) -> None:
        """读取失败(目录当文件)转成 ValueError
        """
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError) as caught:
                load_config(directory)
            self.assertIn('加载配置失败', str(caught.exception))


class FilenameTest(unittest.TestCase):
    """配置文件定位的两条路径"""

    def test_runtime_etc(self) -> None:
        """`~/runtime/etc/quant1x.yaml` 存在时优先用它
        """
        with mock.patch('mpr.config.config.os.path.isfile', return_value=True):
            expected = os.path.expanduser(os.path.join('~', 'runtime', 'etc', 'quant1x.yaml'))
            self.assertEqual(expected, get_quant1x_config_filename())

    def test_home_fallback(self) -> None:
        """前者不存在时退到 `<主目录>/.quant1x/quant1x.yaml`
        """
        with tempfile.TemporaryDirectory() as directory:
            with mock.patch('mpr.config.config.filesystem.homedir', return_value=directory):
                expected = os.path.join(directory, '.quant1x', 'quant1x.yaml')
                self.assertEqual(expected, get_quant1x_config_filename())


class Quant1XConfigTest(unittest.TestCase):
    """单例与目录派生"""

    def test_singleton(self) -> None:
        """两次取用是同一个实例
        """
        self.assertIs(config, Quant1XConfig())

    def test_default_data_path(self) -> None:
        """`basedir` 为空时数据目录落在 `~/.quant1x/data`
        """
        with tempfile.TemporaryDirectory() as directory:
            instance = object.__new__(Quant1XConfig)
            with mock.patch('mpr.config.config.filesystem.homedir', return_value=directory), \
                    mock.patch('mpr.config.config.load_config', return_value={'basedir': ''}):
                instance._initialize()
            root = os.path.join(directory, '.quant1x')
            self.assertEqual(os.path.join(root, 'meta'), instance.meta_path)
            self.assertEqual(os.path.join(root, 'data'), instance.data_path)
            self.assertEqual(os.path.join(root, 'data', 'day'), instance.kline_path)

    def test_basedir(self) -> None:
        """`basedir` 有值时数据目录按它派生
        """
        with tempfile.TemporaryDirectory() as directory:
            instance = object.__new__(Quant1XConfig)
            with mock.patch('mpr.config.config.filesystem.homedir', return_value=directory), \
                    mock.patch('mpr.config.config.load_config', return_value={'basedir': '~/data-q1x'}):
                instance._initialize()
            data = os.path.expanduser('~/data-q1x')
            self.assertEqual(data, instance.data_path)
            self.assertEqual(os.path.join(data, 'day'), instance.kline_path)


if __name__ == '__main__':
    unittest.main()
