# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""`.env` 与系统环境变量的**唯一读取口**（`env` / `read_dotenv`）。

**为什么单独成模块**: `base/filesystem.homedir()` 也要认 `.env`（数据根目录由它推出来），
而 `environment` 本来就依赖 `filesystem` —— 两边都往 `environment` 里塞会成环。这里只依赖
标准库与 `python-dotenv`，谁都能安全引用；`environment` 再把它们重新导出，既有调用方不必改。

**优先级**（与 spec 一致，别在别处另起一套）：

1. `.env` 文件；
2. 系统环境变量；
3. 调用方给的默认值。

`.env` 的搜索顺序: 当前工作目录向上逐级找，其次入口脚本所在目录向上找，最后才是
`dotenv.find_dotenv()` 的兜底。只读，不写 `os.environ`。
"""

import os
import sys


def get_os_env(key: str) -> str:
    """系统环境变量（去首尾空白）；未设置给空串"""
    return os.getenv(key, '').strip()


def read_dotenv(key: str) -> str:
    """
    只读地从项目附近的 .env 文件读取指定的环境变量 `key`(不写入 os.environ).
    搜索顺序: 从当前工作目录开始, 逐级向上查找每一级目录下的 `.env`, 直到根目录；
    如果都找不到, 再使用 dotenv.find_dotenv() 作为最后的回退.
    返回值: 如果找不到或解析失败, 返回空字符串.
    """
    if not key:
        return ''

    def find_env_upwards(start_path) -> 'str | None':
        """从 start_path 开始, 向上逐级查找 `.env` 文件, 找到则返回该文件的绝对路径字符串；找不到返回 None. """
        try:
            from pathlib import Path
            p = Path(start_path)
            for d in [p] + list(p.parents):
                env_file = d / '.env'
                if env_file.is_file():
                    return str(env_file)
        except Exception:
            pass
        return None

    try:
        import dotenv
        from pathlib import Path

        # 按用户要求: 先用 cmd(运行时的 cwd), 然后用 python 后面的脚本文件的绝对路径(sys.argv[0])
        starts = [Path.cwd()]
        try:
            entry = Path(sys.argv[0]).resolve()
            if entry.is_file():
                starts.append(entry.parent)
            else:
                # 回退到本模块文件夹
                starts.append(Path(__file__).absolute().parent)
        except Exception:
            starts.append(Path(__file__).absolute().parent)

        for start in starts:
            env_path = find_env_upwards(start)
            if env_path:
                try:
                    vals = dotenv.dotenv_values(env_path)
                    raw = vals.get(key)
                    if raw:
                        return str(raw).strip().strip('"\'')
                except Exception:
                    # 解析失败则继续到下一个起点或回退策略
                    continue

        # 最后回退到 dotenv.find_dotenv()
        found = dotenv.find_dotenv()
        if found:
            try:
                vals = dotenv.dotenv_values(found)
                raw = vals.get(key)
                if raw:
                    return str(raw).strip().strip('"\'')
            except Exception:
                pass
    except Exception:
        pass
    return ''


def env(key: str, default: str = '') -> str:
    """
    获取环境变量, 优先级: .env 文件 > 系统环境变量 > 默认值(空字符串).
    :param key: 环境变量名
    :param default: 默认值
    """
    key = key.strip()
    # 1. 尝试从开发环境变量文件.env中读取
    try:
        val = read_dotenv(key)
        if val and len(val) > 0:
            return val
    except Exception:
        pass

    # 2. 尝试从系统环境变量中读取
    val = get_os_env(key)
    if val and len(val) > 0:
        return val

    # 3. 回退到默认值
    return default
