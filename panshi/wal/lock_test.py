# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""`panshi.wal.lock` 的用例: 共享 / 排它、同进程冲突、跨进程互斥与异常清理。

运行: python -m panshi.wal.lock_test
"""

from pathlib import Path
import shutil
import subprocess
import sys

from panshi.wal.lock import acquire

_failures = []
_ROOT = Path(__file__).resolve().parents[2]

_CHILD = """
import sys
from panshi.wal.lock import acquire

lock = acquire(sys.argv[1])
print("ready", flush=True)
sys.stdin.readline()
lock.release()
"""


def check(name: str, condition: bool, detail: str = "") -> None:
    """记一条断言结果: 通过打印 `ok`, 失败登记并打印失败详情

    :param name: 用例名
    :param condition: 断言结果
    :param detail: 失败时附带的说明
    """
    if condition:
        print(f"ok   {name}")
    else:
        _failures.append(name)
        print(f"FAIL {name}" + (f" | {detail}" if detail else ""))


def expect(name: str, error: type[Exception], func, *args, **kwargs) -> None:
    """断言调用抛出指定异常。

    :param name: 用例名
    :param error: 期望的异常类型
    :param func: 被调用的函数
    :param args: 位置参数
    :param kwargs: 关键字参数
    """
    try:
        func(*args, **kwargs)
    except error:
        check(name, True)
    except Exception as exc:  # noqa: BLE001 - 用例需要报告实际类型
        check(name, False, f"实际抛 {type(exc).__name__}: {exc}")
    else:
        check(name, False, "未抛异常")


def workspace(name: str) -> Path:
    """在仓库 temp/ 下建一个干净的测试目录

    :param name: 子目录名
    :return: 目录路径
    """
    root = _ROOT / "temp" / "wal" / name
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    return root


# ---- 同进程: 排它 / 共享 -------------------------------------------------

root = workspace("lock-process")
path = root / "store.lock"

writer = acquire(path)
check("排它锁可获取", writer.handle is not None)
expect("第二个写者被拒", BlockingIOError, acquire, path)
expect("写者期间读者被拒", BlockingIOError, acquire, path, shared=True)
writer.release()
writer.release()
check("重复释放无副作用", writer.handle is None)

with acquire(path, shared=True) as reader:
    check("读者可获取", reader.handle is not None)
    expect("读者期间写者被拒", BlockingIOError, acquire, path)
    with acquire(path, shared=True) as second:
        check("读者可并存", second.handle is not None)
    check("内层读者已释放", second.handle is None)
check("读者退出后写者可用", acquire(path).release() is None)

# ---- 非同进程: 跨进程互斥 ------------------------------------------------

child = subprocess.Popen(
    [sys.executable, "-c", _CHILD, str(path)],
    cwd=_ROOT,
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    text=True,
)
try:
    assert child.stdout is not None
    line = child.stdout.readline().strip()
    check("子进程持锁", line == "ready", line)
    expect("跨进程写者被拒", BlockingIOError, acquire, path, blocking=False)
    expect("跨进程读者被拒", BlockingIOError, acquire, path, shared=True, blocking=False)
finally:
    if child.stdin is not None and not child.stdin.closed:
        try:
            child.stdin.write("\n")
            child.stdin.flush()
        except OSError:
            pass
        child.stdin.close()
    code = child.wait(timeout=10)
check("子进程正常退出", code == 0, f"退出码 {code}")
check("子进程释放后可获取", acquire(path).release() is None)

# ---- 异常清理 ------------------------------------------------------------

missing = root / "missing" / "store.lock"
expect("目录不存在报错", FileNotFoundError, acquire, missing)
missing.parent.mkdir()
check("失败未占用登记", acquire(missing).release() is None)
expect("锁到目录报错", OSError, acquire, root)

if _failures:
    print(f"\n{len(_failures)} 项失败: {', '.join(_failures)}")
    raise SystemExit(1)
print("\nall checks passed")
