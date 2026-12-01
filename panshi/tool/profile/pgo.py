# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""PGO 参数生成、profile 合并与构建环境注入.

五门语言的 PGO 入口不同, 这里只负责把差异整理成确定的 env/flags/命令, 不绑定
cargo / cmake / go / zig 的构建语义:

- Rust: `-Cprofile-generate` / `-Cprofile-use`, `llvm-profdata merge`;
- C++ (clang / GCC / MSVC): `-fprofile-generate`/`-fprofile-use` + `llvm-profdata` (clang),
  `-fprofile-generate`/`-fprofile-use` + `gcov-tool` (GCC), `/GL` + `/LTCG:PGI`/`/LTCG:PGO` +
  `pgomgr` (MSVC);
- Go: `go test -cpuprofile` 产生 profile, `-pgo=<file>` 使用;
- Zig: 当前没有 PGO 选项, 显式不支持.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from . import compiler, process
from .errors import ProfileError, UnsupportedError

LANGUAGES = ("rust", "cpp", "go", "java", "zig")
STAGES = ("generate", "use")


@dataclass(frozen=True, slots=True)
class PgoPlan:
    """一次 PGO 阶段的参数集合.

    :param language: `rust` / `cpp` / `go` / `java` / `zig`
    :param stage: `generate` 或 `use`
    :param env: 需要注入的环境变量
    :param cflags: 编译参数, 供显示或 CMake 变量使用
    :param ldflags: 链接参数, 供显示或 CMake 变量使用
    :param commands: 该阶段要执行的建议命令 (如 Go 的 `go test -cpuprofile`)
    :param notes: 面向使用者的前置条件与口径说明
    :param toolchain: C++ 归一后的工具链 (`clang` / `gcc` / `msvc`); 其他语言为空
    """

    language: str
    stage: str
    env: dict[str, str]
    cflags: tuple[str, ...]
    ldflags: tuple[str, ...]
    commands: tuple[tuple[str, ...], ...]
    notes: tuple[str, ...]
    toolchain: str = ""

    def as_dict(self) -> dict[str, object]:
        """转成可 JSON 序列化的字典.

        :return: 字段与构造参数同名
        """
        return {
            "language": self.language,
            "stage": self.stage,
            "env": dict(self.env),
            "cflags": list(self.cflags),
            "ldflags": list(self.ldflags),
            "commands": [list(command) for command in self.commands],
            "notes": list(self.notes),
            "toolchain": self.toolchain,
        }


def _absolute(path: str | os.PathLike[str]) -> str:
    """把路径转成绝对路径字符串.

    :param path: 输入路径
    :return: 绝对路径
    """
    return str(Path(path).resolve())


def _require_use_profile(language: str, path: str | os.PathLike[str]) -> None:
    """校验 use 阶段的 profile 文件存在且非空.

    :param language: 语言名
    :param path: profile 文件
    :raises ProfileError: 文件不存在或为空
    """
    candidate = Path(path)
    if not candidate.is_file():
        raise ProfileError(f"{language}: use 阶段需要已合并的 profile 文件, 但 {path} 不存在")
    if candidate.stat().st_size == 0:
        raise ProfileError(f"{language}: profile 文件为空: {path}")


def _require_generate_target(language: str, path: str | os.PathLike[str]) -> None:
    """校验 generate 阶段的目标类型.

    :param language: 语言名
    :param path: profile 目录 (Rust/C++) 或文件 (Go)
    :raises ProfileError: 目标类型与语言不符
    """
    candidate = Path(path)
    if not candidate.exists():
        return
    if language in {"rust", "cpp"} and not candidate.is_dir():
        raise ProfileError(f"{language}: generate 的 --profile 必须是目录: {path}")
    if language == "go" and candidate.is_dir():
        raise ProfileError(f"go: generate 的 --profile 必须是文件路径: {path}")


def _require_profile_dir(language: str, path: str | os.PathLike[str]) -> None:
    """校验 GCC PGO 的 profile 目录里有 `.gcda`.

    :param language: 语言名
    :param path: profile 目录
    :raises ProfileError: 不是目录或没有 `.gcda`
    """
    candidate = Path(path)
    if not candidate.is_dir():
        raise ProfileError(f"{language}: GCC 的 use 阶段需要 profile 目录, 但 {path} 不是目录")
    if not any(candidate.rglob("*.gcda")):
        raise ProfileError(f"{language}: profile 目录里没有 .gcda: {path}")


def _cpp_toolchain(toolchain: str) -> str:
    """把命令行里的 C++ 工具链名归一到 `clang` / `gcc` / `msvc`.

    :param toolchain: 用户给出的工具链名
    :return: 归一后的工具链
    :raises UnsupportedError: 不认识的工具链
    """
    key = toolchain.lower()
    if key in {"clang", "clang++"}:
        return "clang"
    if key in {"gcc", "g++", "mingw", "mingw32", "mingw64"}:
        return "gcc"
    if key in {"msvc", "cl", "cl.exe"}:
        return "msvc"
    raise UnsupportedError(f"C++ PGO 支持 clang / gcc / msvc, 当前 --toolchain={toolchain!r}; clang-cl 未验证")


def _driver_family(command: str) -> str:
    """从构建命令的第一个词猜 C++ 编译器家族.

    :param command: 命令名或路径
    :return: `clang` / `gcc` / `msvc`; 认不出时为空串
    """
    name = Path(command).name.lower()
    if name.endswith("clang") or name.endswith("clang++"):
        return "clang"
    if name.endswith("gcc") or name.endswith("g++"):
        return "gcc"
    if name in {"cl", "cl.exe"}:
        return "msvc"
    return ""


def resolve_toolchain(
    language: str,
    toolchain: str | None,
    *,
    binary: str | os.PathLike[str] | None = None,
    command: Sequence[str] | None = None,
) -> str | None:
    """把 `auto` / 缺省值解析成具体 C++ 工具链.

    优先级: 显式 `--toolchain` > `--binary` 扫描 > 构建命令第一个词 > clang 默认.

    :param language: 语言名
    :param toolchain: 用户给出的工具链, 可为 `auto`
    :param binary: 已知的可执行文件
    :param command: 构建命令
    :return: C++ 工具链; 非 C++ 原样返回
    :raises UnsupportedError: 二进制不是 C++ 编译器
    :raises ProfileError: `auto` 但既没有二进制也没有可识别的命令
    """
    if language != "cpp":
        return toolchain
    requested = (toolchain or "").lower()
    if requested and requested != "auto":
        return _cpp_toolchain(toolchain or "")
    if binary:
        report = compiler.detect(binary)
        if report.family in {"clang", "gcc", "msvc"}:
            return report.family
        raise UnsupportedError(
            f"二进制 {binary} 判定为 {report.family} (置信度 {report.confidence}), "
            "不是可用的 C++ 工具链; 请显式 --toolchain clang/gcc/msvc"
        )
    if command:
        family = _driver_family(command[0])
        if family:
            return family
    if requested == "auto":
        raise ProfileError("--toolchain auto 需要 --binary 或可识别的构建命令 (g++/clang++/cl)")
    return "clang"


def plan(
    language: str,
    stage: str,
    profile: str | os.PathLike[str],
    *,
    toolchain: str | None = None,
    binary: str | os.PathLike[str] | None = None,
) -> PgoPlan:
    """生成一个 PGO 阶段的参数.

    :param language: `rust` / `cpp` / `go` / `java` / `zig`
    :param stage: `generate` 或 `use`
    :param profile: generate 阶段是 profile 目录/文件, use 阶段是已有的 profile 文件
    :param toolchain: C++ 用 `clang` / `gcc` / `msvc` / `auto`; Java 用 `graal`; `None` 按语言取默认
    :param binary: 已知的可执行文件; `--toolchain auto` 时用它判断 C++ 工具链
    :return: PGO 参数
    :raises UnsupportedError: Zig / 未知 C++ 工具链 / 非 GraalVM 的 Java
    :raises ProfileError: 语言或阶段非法, 或 use 的 profile 不存在/为空
    """
    if language not in LANGUAGES:
        raise ProfileError(f"未知语言: {language!r}")
    if stage not in STAGES:
        raise ProfileError(f"未知 PGO 阶段: {stage!r}")
    target = _absolute(profile)
    if language == "zig":
        raise UnsupportedError("不支持 Zig PGO: Zig 0.17.1 的 build-exe 没有 PGO 选项, 上游未提供")
    if language == "cpp":
        toolchain = resolve_toolchain("cpp", toolchain, binary=binary) or "clang"
    elif toolchain is None or toolchain == "auto":
        toolchain = "graal" if language == "java" else "clang"
    cpp_toolchain = _cpp_toolchain(toolchain) if language == "cpp" else ""
    if stage == "use":
        if language == "cpp" and cpp_toolchain == "gcc":
            _require_profile_dir(language, target)
        else:
            _require_use_profile(language, target)
    elif language != "java" and not (language == "cpp" and cpp_toolchain == "msvc"):
        _require_generate_target(language, target)
    if language == "java":
        if toolchain.lower() not in {"graal", "graalvm", "native-image"}:
            raise UnsupportedError(
                f"Java PGO 只支持 GraalVM Native Image, 当前 --toolchain={toolchain!r}; JVM JIT 没有离线 PGO"
            )
        if stage == "generate":
            return PgoPlan(
                language="java",
                stage=stage,
                env={},
                cflags=("--pgo-instrument",),
                ldflags=(),
                commands=(),
                notes=(
                    "用 native-image 插桩构建; 运行插桩产物后在当前目录生成 default.iprof, "
                    "把它作为 use 阶段的 --profile",
                ),
            )
        flag = f"--pgo={target}"
        return PgoPlan(
            language="java",
            stage=stage,
            env={},
            cflags=(flag,),
            ldflags=(),
            commands=(),
            notes=("GraalVM Native Image 的 PGO profile 是单个 .iprof; 不需要合并",),
        )
    if language == "rust":
        if stage == "generate":
            flag = f"-Cprofile-generate={target}"
            return PgoPlan(
                language="rust",
                stage=stage,
                env={"RUSTFLAGS": flag},
                cflags=(flag,),
                ldflags=(),
                commands=(),
                notes=("generate 与 use 必须使用同一 target 目录; 增量编译会复用旧产物",),
            )
        flag = f"-Cprofile-use={target}"
        correction = "-Cllvm-args=-pgo-warn-missing-function"
        return PgoPlan(
            language="rust",
            stage=stage,
            env={"RUSTFLAGS": f"{flag} {correction}"},
            cflags=(flag, correction),
            ldflags=(),
            commands=(),
            notes=("`llvm-profdata` 优先取 rustc sysroot 自带的那一份, 避免与编译器版本错配",),
        )
    if language == "cpp":
        if cpp_toolchain == "clang":
            if stage == "generate":
                flag = f"-fprofile-generate={target}"
                return PgoPlan(
                    language="cpp",
                    stage=stage,
                    env={"CFLAGS": flag, "CXXFLAGS": flag, "LDFLAGS": flag},
                    cflags=(flag,),
                    ldflags=(flag,),
                    commands=(),
                    notes=(
                        "CMake 需重新 configure, 把 cflags/ldflags 分别传给 CMAKE_CXX_FLAGS 与 CMAKE_EXE_LINKER_FLAGS",
                    ),
                    toolchain="clang",
                )
            flag = f"-fprofile-use={target}"
            return PgoPlan(
                language="cpp",
                stage=stage,
                env={"CFLAGS": flag, "CXXFLAGS": flag},
                cflags=(flag,),
                ldflags=(),
                commands=(),
                notes=("`llvm-profdata` 必须与 clang 同版本; CMake 需重新 configure",),
                toolchain="clang",
            )
        if cpp_toolchain == "gcc":
            if stage == "generate":
                flag = f"-fprofile-generate={target}"
                return PgoPlan(
                    language="cpp",
                    stage=stage,
                    env={"CFLAGS": flag, "CXXFLAGS": flag, "LDFLAGS": flag},
                    cflags=(flag,),
                    ldflags=(flag,),
                    commands=(),
                    notes=(
                        "GCC 的 .gcda 按目标文件名/路径命名; generate 与 use 的 -o 必须一致, "
                        "多个 .gcda 用 gcov-tool merge",
                    ),
                    toolchain="gcc",
                )
            flag = f"-fprofile-use={target}"
            correction = "-fprofile-correction"
            return PgoPlan(
                language="cpp",
                stage=stage,
                env={"CFLAGS": f"{flag} {correction}", "CXXFLAGS": f"{flag} {correction}"},
                cflags=(flag, correction),
                ldflags=(),
                commands=(),
                notes=("GCC 的 -o 必须与 generate 一致; 保留 -Wmissing-profile 可确认 profile 真的用上",),
                toolchain="gcc",
            )
        # MSVC
        if stage == "generate":
            profile = f"/PGD:{target}"
            return PgoPlan(
                language="cpp",
                stage=stage,
                env={"CFLAGS": "/GL", "CXXFLAGS": "/GL", "LDFLAGS": f"/LTCG:PGI {profile}"},
                cflags=("/GL",),
                ldflags=("/LTCG:PGI", profile),
                commands=(),
                notes=("MSVC 需要 /GL 编译 + /LTCG:PGI 链接; 运行插桩产物后得到 .pgc",),
                toolchain="msvc",
            )
        profile = f"/PGD:{target}"
        return PgoPlan(
            language="cpp",
            stage=stage,
            env={"CFLAGS": "/GL", "CXXFLAGS": "/GL", "LDFLAGS": f"/LTCG:PGO {profile}"},
            cflags=("/GL",),
            ldflags=("/LTCG:PGO", profile),
            commands=(),
            notes=("use 阶段用 /LTCG:PGO + /PGD:<pgd>; .pgc 先经 pgomgr /merge 合并",),
            toolchain="msvc",
        )
    # Go
    if stage == "generate":
        command = ("go", "test", "-run=NONE", "-bench=.", f"-cpuprofile={target}", "./...")
        return PgoPlan(
            language="go",
            stage=stage,
            env={},
            cflags=(),
            ldflags=(),
            commands=(command,),
            notes=("profile 由代表性负载产生; 把 ./... 换成实际包, 并确认 -bench 覆盖热路径",),
        )
    flag = f"-pgo={target}"
    return PgoPlan(
        language="go",
        stage=stage,
        env={"GOFLAGS": flag},
        cflags=(flag,),
        ldflags=(),
        commands=(),
        notes=("Go 1.21+ 默认 -pgo=auto; 显式给 -pgo=<file> 可固定 profile",),
    )


def _rust_llvm_profdata() -> str | None:
    """在 rustc sysroot 下找 llvm-profdata.

    :return: 找到的路径; 找不到返回 `None`
    """
    try:
        rustc = process.require_tool("rustc", "Rust PGO 需要 rustc 与它自带的 llvm-profdata")
        sysroot = Path(process.capture_text([rustc, "--print", "sysroot"]).strip())
        version = process.capture_text([rustc, "-vV"])
    except ProfileError:
        return None
    host = ""
    for line in version.splitlines():
        if line.startswith("host:"):
            host = line.split(":", 1)[1].strip()
            break
    candidates: list[Path] = []
    if host:
        binary = "llvm-profdata.exe" if os.name == "nt" else "llvm-profdata"
        candidates.append(sysroot / "lib" / "rustlib" / host / "bin" / binary)
    candidates.extend(sorted((sysroot / "lib" / "rustlib").glob("*/bin/llvm-profdata*")))
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return None


def resolve_llvm_profdata(language: str, override: str | None = None) -> str:
    """定位 `llvm-profdata`.

    :param language: `rust` / `cpp`
    :param override: 显式指定的路径或命令名; 优先于自动查找
    :return: 可执行文件路径
    :raises MissingToolError: 找不到
    :raises UnsupportedError: Go/Java/Zig 不使用 llvm-profdata
    """
    if override:
        candidate = Path(override)
        if candidate.is_file():
            return str(candidate.resolve())
        return process.require_tool(override)
    if language == "rust":
        found = _rust_llvm_profdata()
        if found:
            return found
        return process.require_tool("llvm-profdata", "rustup 的 llvm-tools 组件提供 llvm-profdata")
    if language == "cpp":
        return process.require_tool("llvm-profdata", "clang 的 PGO 需要同版本 llvm-profdata")
    raise UnsupportedError(f"{language} 不使用 llvm-profdata")


def _collect_gcc_dirs(inputs: Sequence[str | os.PathLike[str]]) -> list[Path]:
    """整理 GCC 的 profile 目录: `gcov-tool merge` 接受目录而不是文件.

    :param inputs: 目录或 `.gcda` 文件
    :return: 去重并排序的目录
    :raises ProfileError: 输入不存在或目录里没有 `.gcda`
    """
    directories: list[Path] = []
    for item in inputs:
        path = Path(item)
        if path.is_dir():
            if not any(path.rglob("*.gcda")):
                raise ProfileError(f"GCC profile 目录里没有 .gcda: {item}")
            directories.append(path)
        elif path.is_file() and path.suffix == ".gcda":
            directories.append(path.parent)
        else:
            raise ProfileError(f"GCC profile 输入必须是目录或 .gcda 文件: {item}")
    return sorted(set(directories), key=lambda path: str(path))


def collect_profiles(
    language: str,
    inputs: Sequence[str | os.PathLike[str]],
    *,
    toolchain: str | None = None,
) -> list[Path]:
    """把目录或文件输入展开成 profile 文件列表.

    :param language: `rust` / `cpp` / `go`
    :param inputs: 文件或目录; 目录按语言/工具链匹配扩展名
    :param toolchain: C++ 工具链; `None` 按 clang
    :return: 去重并排序的路径列表; GCC 返回目录, 其余返回文件
    :raises ProfileError: 输入不存在或目录里没有匹配文件
    :raises UnsupportedError: Zig/Java 没有合并流程
    """
    if language in {"zig", "java"}:
        raise UnsupportedError(f"{language} 没有 profile 合并流程")
    if language == "cpp":
        selected = _cpp_toolchain(toolchain or "clang")
        if selected == "gcc":
            return _collect_gcc_dirs(inputs)
        patterns = ("*.pgc",) if selected == "msvc" else ("*.profraw",)
    elif language == "rust":
        patterns = ("*.profraw",)
    else:
        patterns = ("*.pprof", "*.prof", "*.pgo")
    found: list[Path] = []
    for item in inputs:
        path = Path(item)
        if path.is_dir():
            for pattern in patterns:
                found.extend(path.rglob(pattern))
        elif path.is_file():
            found.append(path)
        else:
            raise ProfileError(f"profile 输入不存在: {item}")
    files = sorted({path for path in found if path.is_file()}, key=lambda path: str(path))
    empty = [path for path in files if path.stat().st_size == 0]
    files = [path for path in files if path.stat().st_size > 0]
    if empty and not files:
        raise ProfileError(f"profile 文件为空: {empty[0]}")
    if not files:
        raise ProfileError(f"{language}: 没有找到 profile 文件 ({', '.join(patterns)})")
    return files


def merge_command(
    language: str,
    inputs: Sequence[Path],
    output: str | os.PathLike[str],
    *,
    toolchain: str | None = None,
    llvm_profdata: str | None = None,
) -> list[str]:
    """构造合并 profile 的命令.

    :param language: `rust` / `cpp` / `go`
    :param inputs: 已展开的 profile 文件或目录
    :param output: 合并后的输出文件 (GCC 是目录)
    :param toolchain: C++ 工具链
    :param llvm_profdata: 显式指定的 llvm-profdata
    :return: 命令 argv
    :raises UnsupportedError: Zig/Java 或未知语言
    """
    target = _absolute(output)
    files = [str(path) for path in inputs]
    if language == "cpp":
        selected = _cpp_toolchain(toolchain or "clang")
        if selected == "clang":
            return [resolve_llvm_profdata("cpp", llvm_profdata), "merge", "-o", target, *files]
        if selected == "gcc":
            if len(files) == 1:
                raise ProfileError("GCC 单个 profile 目录无需合并; use 阶段直接把 --profile 指向该目录")
            if len(files) != 2:
                raise ProfileError("gcov-tool 一次只合并两个目录; 多个目录请先两两合并")
            return [process.require_tool("gcov-tool"), "merge", "-o", target, *files]
        return [process.require_tool("pgomgr"), "/merge", target, *files]
    if language == "rust":
        return [resolve_llvm_profdata("rust", llvm_profdata), "merge", "-o", target, *files]
    if language == "go":
        go = process.require_tool("go")
        return [go, "tool", "pprof", "-proto", "-output", target, *files]
    raise UnsupportedError(f"{language} 没有可用的 profile 合并方式")


def _infer_merge_toolchain(inputs: Sequence[str | os.PathLike[str]]) -> str | None:
    """按输入内容猜 C++ profile 来自哪套工具链.

    :param inputs: profile 文件或目录
    :return: `clang` / `gcc` / `msvc`; 没有线索时为 `None`
    :raises ProfileError: 同时出现多套工具链的 profile
    """
    families: set[str] = set()
    for item in inputs:
        path = Path(item)
        if path.is_dir():
            if any(path.rglob("*.gcda")):
                families.add("gcc")
            if any(path.rglob("*.pgc")):
                families.add("msvc")
            if any(path.rglob("*.profraw")):
                families.add("clang")
            continue
        suffix = path.suffix.lower()
        if suffix == ".gcda":
            families.add("gcc")
        elif suffix in {".pgc", ".pgd"}:
            families.add("msvc")
        elif suffix in {".profraw", ".profdata"}:
            families.add("clang")
    if len(families) > 1:
        raise ProfileError(f"profile 同时像 {', '.join(sorted(families))} 的产物; 请显式 --toolchain")
    return next(iter(families), None)


def merge(
    language: str,
    inputs: Sequence[str | os.PathLike[str]],
    output: str | os.PathLike[str],
    *,
    toolchain: str | None = None,
    llvm_profdata: str | None = None,
    dry_run: bool = False,
) -> list[str]:
    """合并 profile.

    :param language: `rust` / `cpp` / `go`
    :param inputs: 文件或目录
    :param output: 输出文件; GCC 是输出目录
    :param toolchain: C++ 工具链; `auto` 按输入内容判断
    :param llvm_profdata: 显式指定的 llvm-profdata
    :param dry_run: 只返回命令, 不执行
    :return: 实际或将要执行的命令
    """
    resolved = toolchain
    if language == "cpp" and (toolchain is None or toolchain == "auto"):
        resolved = _infer_merge_toolchain(inputs)
        if resolved is None:
            if toolchain == "auto":
                raise ProfileError("无法从输入判断 C++ 工具链; 请显式 --toolchain clang/gcc/msvc")
            resolved = "clang"
    files = collect_profiles(language, inputs, toolchain=resolved)
    argv = merge_command(language, files, output, toolchain=resolved, llvm_profdata=llvm_profdata)
    if dry_run:
        return argv
    Path(output).parent.mkdir(parents=True, exist_ok=True)
    process.run(argv, check=True)
    if language == "cpp" and _cpp_toolchain(resolved or "clang") == "gcc":
        if not Path(output).is_dir() or not any(Path(output).rglob("*.gcda")):
            raise ProfileError(f"合并后没有生成 .gcda: {output}")
    elif not Path(output).is_file() or Path(output).stat().st_size == 0:
        raise ProfileError(f"合并后没有生成有效 profile: {output}")
    return argv


def _appended(plan_value: PgoPlan) -> dict[str, str]:
    """把 plan 的环境变量追加到当前值后面.

    :param plan_value: PGO 参数
    :return: 追加后的环境变量
    """
    result: dict[str, str] = {}
    for key, value in plan_value.env.items():
        current = os.environ.get(key, "").strip()
        result[key] = f"{current} {value}".strip() if current else value
    return result


def injected(plan_value: PgoPlan, command: Sequence[str]) -> list[str]:
    """把 cflags/ldflags 直接插进构建命令.

    `CFLAGS` 这类环境变量只有 Make/autotools 会读取, 直接调 `clang++` / `native-image` 时不会
    生效; 这时把参数放到命令里. 适用于 C++ 与 Java; Rust/Go 的参数是 env 形式.

    :param plan_value: PGO 参数
    :param command: 原始构建命令
    :return: 插入参数后的命令
    :raises ProfileError: 非 C++/Java 语言或命令为空
    """
    if plan_value.language not in {"cpp", "java"}:
        raise ProfileError("--inject-flags 只适用于 C++/Java 构建命令; Rust/Go 请用 env 注入")
    if not command:
        raise ProfileError("--inject-flags 需要构建命令")
    if plan_value.toolchain == "msvc" and plan_value.ldflags:
        tail = list(command[1:])
        if "/link" not in tail:
            tail.append("/link")
        return [command[0], *plan_value.cflags, *tail, *plan_value.ldflags]
    return [command[0], *plan_value.cflags, *command[1:], *plan_value.ldflags]


def build(
    language: str,
    stage: str,
    profile: str | os.PathLike[str],
    command: Sequence[str],
    *,
    toolchain: str | None = None,
    binary: str | os.PathLike[str] | None = None,
    dry_run: bool = False,
    inject_flags: bool = False,
) -> PgoPlan:
    """在 PGO 环境下执行构建命令.

    :param language: `rust` / `cpp` / `go` / `java`
    :param stage: `generate` 或 `use`
    :param profile: generate 目录/文件或 use 的 profile 文件
    :param command: 构建命令
    :param toolchain: C++ 用 `clang` / `gcc` / `msvc` / `auto`; Java 用 `graal`
    :param binary: 已知的可执行文件; `auto` 时用它判断 C++ 工具链
    :param dry_run: 只生成参数, 不执行
    :param inject_flags: 把 C++/Java 参数直接插进命令
    :return: 本次使用的 PGO 参数
    :raises UnsupportedError: Go 的 generate 阶段或 Zig
    :raises ProfileError: 构建命令为空、参数注入语言不符或退出码非零
    """
    if not command:
        raise ProfileError("缺少构建命令; 用 `--` 分隔 CLI 参数与构建命令")
    if language == "go" and stage == "generate":
        raise UnsupportedError(
            "Go 的 PGO profile 由 `go test -cpuprofile` 产生, 没有可注入的 generate 构建参数; 用 `pgo plan` 查看命令"
        )
    resolved = toolchain
    if language == "cpp" and (toolchain is None or toolchain == "auto"):
        resolved = resolve_toolchain("cpp", toolchain, binary=binary, command=command)
    plan_value = plan(language, stage, profile, toolchain=resolved, binary=binary)
    # Java 没有环境变量入口, 参数只能插进 native-image 命令.
    if inject_flags or language == "java":
        effective = injected(plan_value, command)
    else:
        effective = list(command)
    if dry_run:
        return plan_value
    completed = process.run(effective, extra_env=_appended(plan_value), check=False)
    if completed.returncode != 0:
        raise ProfileError(f"构建命令退出码 {completed.returncode}: {' '.join(effective)}")
    return plan_value


def format_plan(plan_value: PgoPlan, fmt: str = "text") -> str:
    """把 PGO 参数格式化成 CLI 输出.

    :param plan_value: PGO 参数
    :param fmt: `text` / `json` / `env` / `flags`
    :return: 输出文本
    :raises ProfileError: 未知格式
    """
    if fmt == "json":
        return json.dumps(plan_value.as_dict(), ensure_ascii=False, indent=2)
    if fmt == "flags":
        return " ".join(dict.fromkeys((*plan_value.cflags, *plan_value.ldflags)))
    if fmt == "env":
        return "\n".join(f"{key}={value}" for key, value in plan_value.env.items())
    if fmt != "text":
        raise ProfileError(f"未知输出格式: {fmt!r}")
    lines = [f"language: {plan_value.language}", f"stage: {plan_value.stage}"]
    if plan_value.env:
        lines.append("env:")
        lines.extend(f"  {key}={value}" for key, value in plan_value.env.items())
    if plan_value.cflags:
        lines.append("cflags: " + " ".join(plan_value.cflags))
    if plan_value.ldflags:
        lines.append("ldflags: " + " ".join(plan_value.ldflags))
    if plan_value.commands:
        lines.append("commands:")
        lines.extend("  " + " ".join(command) for command in plan_value.commands)
    if plan_value.notes:
        lines.append("notes:")
        lines.extend(f"  {note}" for note in plan_value.notes)
    return "\n".join(lines)
