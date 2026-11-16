# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""Go 第三方依赖（go-licenses）的许可证扫描与归档.

由 panshi.tool.license_audit 统一调度 (``run(root)``), 等价旧脚本
python/gen_third_party_go.py (仓库根执行):

    python -m panshi.tool.license_audit go          # 从仓库根执行

前置:
  - Go 工具链可用;
  - 若 PATH 中无 go-licenses, 脚本自动执行
    `go install github.com/google/go-licenses@latest` 安装到 GOBIN。

行为:
  1. 以 ``go list -m all`` 收集 go.mod 依赖图中的模块, 过滤掉本地主模块及其
     子路径 (自己的库不在审计范围, 其内部 package 结构问题也不应阻断审计);
  2. 对每个第三方模块执行 ``go-licenses csv <module>/...`` 得到许可证类型;
  3. 执行 ``go-licenses save <module>/... --save_path third_party/licenses/go``
     把每个模块的 LICENSE 文本归档到 third_party/licenses/go/ 下;
  4. 打印 Markdown 组件行(供 THIRD-PARTY-NOTICES.md 引用)。
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

from ..report import Component, Report

GO_LICENSES = "github.com/google/go-licenses@latest"


def _run(cmd: list, cwd: Path | None = None, capture=True) -> subprocess.CompletedProcess:
    """跑一条外部命令, 统一 UTF-8 解码

    :param cmd: 命令与参数
    :param cwd: 工作目录
    :param capture: 是否捕获输出
    :return: 完成的进程(含返回码与输出)
    """
    return subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=capture,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _rmtree_force(target: Path) -> None:
    """递归删除 target; Windows 下先清只读位再删 (go module cache 的
    LICENSE 文件常带只读属性, 归档时沿用, 只读文件无法直接删除)。

    :param target: 待删除的目录
    """
    if not target.exists():
        return
    for p in target.rglob("*"):
        try:
            p.chmod(0o755 if p.is_dir() else 0o644)
        except OSError:
            pass
    shutil.rmtree(target)


def _ensure_utf8() -> None:
    """把标准输出与标准错误切到 UTF-8, 免 Windows 控制台中文乱码
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8")
            except ValueError:
                pass


def find_or_install() -> str:
    """定位 go-licenses: PATH → GOBIN / GOPATH/bin → 自动 go install

    :return: 可执行的 go-licenses 路径
    :raises SystemExit: 自动安装失败
    """
    exe = "go-licenses.exe" if os.name == "nt" else "go-licenses"
    which = shutil.which("go-licenses")
    if which:
        return which
    candidates = []
    for env in ("GOBIN", "GOPATH"):
        base = os.environ.get(env)
        if base:
            root = Path(base)
            candidates.append(root / exe)
            if env == "GOPATH":
                candidates.append(root / "bin" / exe)
    for probe in candidates:
        if probe.is_file():
            return str(probe)
    print("[i] 未找到 go-licenses, 正在安装到 GOBIN ...", file=sys.stderr)
    result = _run(["go", "install", GO_LICENSES])
    if result.returncode != 0:
        raise SystemExit(f"go install go-licenses 失败: {result.stderr}")
    for probe in candidates:
        if probe.is_file():
            return str(probe)
    return "go-licenses"


def third_party_modules(root: Path) -> list:
    """go.mod 依赖图中非本地的第三方模块: 返回 [(模块路径, 版本)] (过滤主模块自身及其子路径).

    ``go list -m all`` 只读 go.mod/go.sum, 不解析本地目录 package, 因此本地
    代码结构问题不会干扰审计输入收集; 逐行取模块路径与版本 (主模块行无 version
    版本仅路径)。子路径按主模块前缀一并排除 (本地子包不是独立模块, 不出现于此)。

    :param root: 仓库根目录
    :return: `(模块路径, 版本)` 列表
    :raises SystemExit: `go list` 失败
    """
    result = _run(["go", "list", "-m", "all"], cwd=root)
    if result.returncode != 0:
        raise SystemExit(f"go list -m all 失败: {result.stderr}")
    main = _run(["go", "list", "-m"], cwd=root).stdout.strip()
    mods = []
    for line in result.stdout.splitlines():
        parts = line.split()
        name = parts[0] if parts else ""
        if name and name != main and not name.startswith(main + "/"):
            mods.append((name, parts[1] if len(parts) > 1 else ""))
    return mods


def run(root: Path, report=None) -> int:
    """扫描 Go 依赖: 收集第三方模块、取许可类型、归档 LICENSE 文本

    :param root: 仓库根目录
    :param report: 组件记录与待办的收集器; `None` 表示不收集
    :return: 退出码, 扫描完成为 0
    :raises SystemExit: 工具链缺失或 go-licenses 命令失败
    """
    _ensure_utf8()
    if Report is not None and report is None:
        report = Report()
    tool = find_or_install()

    # 自己的库不在审计范围: 只对第三方模块做 csv/save, 逐模块传 /... 通配,
    # 不遍历 ./... (后者会把本地目录纳入解析, 内部 package 结构问题即误报)
    modules = third_party_modules(root)
    if not modules:
        print("### Go（go-licenses）组件清单\n")
        print("go.mod 无第三方模块依赖, 无需审计。")
        return 0
    pkg_args = [m + "/..." for m, _ in modules]

    csv_result = _run([tool, "csv", *pkg_args], cwd=root)
    if csv_result.returncode != 0:
        raise SystemExit(f"go-licenses csv 失败: {csv_result.stderr}")
    rows = [
        line for line in csv_result.stdout.splitlines() if line.strip()
    ]

    target = root / "third_party" / "licenses" / "go"
    # go-licenses save 要求目标目录不存在/为空, 先整体清空再由其自建
    # (只读文件会阻止直接删除, 见 _rmtree_force)
    _rmtree_force(target)
    save_result = _run([tool, "save", *pkg_args, "--save_path", str(target)], cwd=root)
    if save_result.returncode != 0:
        raise SystemExit(f"go-licenses save 失败: {save_result.stderr}")

    # go-licenses save 沿用 Go module cache 的只读属性; 归档文本经 git 管理
    # 无需只读, 且只读文件会在 Windows 发布时阻塞 setuptools sdist 临时目录
    # 清理(rmtree 删只读文件报 WinError 5), 落盘后统一去除只读位
    for p in target.rglob("*"):
        if p.is_file():
            try:
                p.chmod(0o644)
            except OSError:
                pass

    # 结构化采集: 模块路径 -> 版本 (来自 go list -m), csv 行 -> 许可证类型。
    # csv 会把模块内部自带的多份许可 (如 testify 的 internal/difflib、
    # internal/spew) 也输出为子路径行 —— 它们随模块归档目录结构保留, 由
    # THIRD-PARTY-NOTICES.md 表外注记承担, 不是独立第三方组件, 不采集成组件。
    module_paths = {name for name, _ in modules}
    ver_map = {name: ver for name, ver in modules}
    comps = []
    unknown = []
    for row in rows:
        parts = row.split(",", 2)
        path = parts[0].strip()
        license_type = parts[2].strip() if len(parts) > 2 else ""
        if not path or path not in module_paths:
            continue  # 非独立模块 (本地/内部子路径): 不入组件表
        comp = Component(
            "go", path, ver_map.get(path, ""), license_type, archived=True
        )
        comps.append(comp)
        if report is not None:
            report.add_component(comp)
        if not license_type or license_type.lower() == "unknown":
            unknown.append(row)
            if report is not None:
                report.add_issue(
                    f"go 模块 {path}：go-licenses 未能识别许可类型"
                    f"（csv 值为 {license_type or '空'}，文本已归档），请人工复核后在"
                    f"THIRD-PARTY-NOTICES.md 该行补上准确许可证类型后重跑"
                )

    print("### Go（go-licenses）组件清单\n")
    for row in rows:
        print(f"- {row}")
    saved = sorted(p for p in target.rglob("*") if p.is_file())
    print(f"\n已归档 {len(saved)} 个许可证文件到 third_party/licenses/go/。")

    # csv 中带 Unknown 的说明 go-licenses 未能按白名单识别类型,
    # 但 save 已把模块 LICENSE 文本落盘; 作为提示而非失败
    if unknown:
        print("\n### 未能识别许可类型的条目（已归档文本, 发布前人工复核类型即可）\n")
        for row in unknown:
            print(f"- {row}")
    return 0


if __name__ == "__main__":  # 单独运行: python panshi/tool/license_audit/handlers/go.py
    sys.exit(run(Path.cwd()))
