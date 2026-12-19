# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

"""trim 用例: 上游读取/校验、裁剪产物、幂等与失败路径（不触网, 不依赖 Node）."""

from __future__ import annotations

import hashlib
import io
import json
import tarfile
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from panshi import __version__

from . import trim
from .trim import BuildResult, TrimError, build_distribution, main

BASE_FILES: dict[str, bytes] = {
    "package.json": json.dumps({"name": "archify", "version": trim.UPSTREAM_VERSION}).encode("utf-8"),
    "renderers/architecture/render-architecture.mjs": b"// architecture renderer\n",
    "renderers/shared/cli.mjs": b"// shared cli\n",
    "renderers/shared/software-notices.mjs": b"// notices loader\n",
    "renderers/shared/generated-validators.mjs": b"// validators\n",
    "renderers/shared/extra.mjs": b"// kept with shared\n",
    "scripts/check-render-output.mjs": b"// checker\n",
    "explainer/check.mjs": b"// explainer checker\n",
    "story/vendor/html-parser.mjs": b"// html parser\n",
    "assets/template.html": b"<!doctype html><html></html>\n",
    "locales/manifest.json": b"{}\n",
    "brand-marks/catalog.json": b"{}\n",
    "LICENSE": b"Apache License 2.0\n",
    "LICENSE-MIT": b"MIT License\n",
    "NOTICE": b"Archify NOTICE\n",
    "THIRD_PARTY_NOTICES.md": b"# third party\n",
    # 应被裁掉的路径
    "SKILL.md": b"skill docs\n",
    "bin/archify.mjs": b"// upstream full cli\n",
    "modules/code-analysis/x.mjs": b"// heavy module\n",
    "examples/web-app.architecture.json": b"{}\n",
    "renderers/workflow/render-workflow.mjs": b"// other type\n",
    "pr/cli.mjs": b"// pr\n",
}


def _write_tree(root: Path, files: dict[str, bytes]) -> None:
    for rel, data in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def _make_repo(root: Path, files: dict[str, bytes] | None = None) -> Path:
    """建一个上游仓库形态的测试源: ``root/archify/...``."""
    _write_tree(root / "archify", dict(BASE_FILES) if files is None else files)
    return root


def _tar_bytes(
    files: dict[str, bytes],
    prefix: str,
    extra: dict[str, bytes | None] | None = None,
) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for rel, data in files.items():
            info = tarfile.TarInfo(prefix + rel)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
        for name, data in (extra or {}).items():
            info = tarfile.TarInfo(name)
            if data is None:
                info.type = tarfile.DIRTYPE
                archive.addfile(info)
            else:
                info.size = len(data)
                archive.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def _snapshot(out: Path) -> dict[str, str]:
    return {
        item.relative_to(out).as_posix(): hashlib.sha256(item.read_bytes()).hexdigest()
        for item in sorted(out.rglob("*"))
        if item.is_file()
    }


class BuildDistributionTest(unittest.TestCase):
    """**用例**: 目录/归档/缓存来源都能裁出完整独立工具, 并校验裁剪边界."""

    def test_directory_source_builds_trimmed_tree(self):
        """**用例**: 只保留清单内文件与许可证, 生成入口/元数据/来源记录."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = _make_repo(root / "upstream")
            out = root / "dist"
            result = build_distribution(out, source=source)

            self.assertIsInstance(result, BuildResult)
            self.assertEqual(result.out, out)
            self.assertEqual(result.upstream_version, trim.UPSTREAM_VERSION)
            self.assertEqual(result.files, sum(1 for p in out.rglob("*") if p.is_file()))
            self.assertEqual(result.bytes, sum(p.stat().st_size for p in out.rglob("*") if p.is_file()))

            launcher = trim.LAUNCHER_SOURCE.read_text(encoding="utf-8")
            self.assertEqual((out / "bin/archify.mjs").read_text(encoding="utf-8"), launcher)
            for rel in (
                "renderers/architecture/render-architecture.mjs",
                "renderers/shared/extra.mjs",
                "scripts/check-render-output.mjs",
                "explainer/check.mjs",
                "story/vendor/html-parser.mjs",
                "assets/template.html",
                "locales/manifest.json",
                "brand-marks/catalog.json",
                *trim.LICENSE_FILES,
            ):
                self.assertEqual((out / rel).read_bytes(), BASE_FILES[rel], rel)
            for rel in (
                "SKILL.md",
                "modules/code-analysis/x.mjs",
                "examples/web-app.architecture.json",
                "renderers/workflow/render-workflow.mjs",
                "pr/cli.mjs",
            ):
                self.assertFalse((out / rel).exists(), rel)

            package = json.loads((out / "package.json").read_text(encoding="utf-8"))
            self.assertEqual(package["name"], trim.PACKAGE_NAME)
            self.assertEqual(package["version"], trim.UPSTREAM_VERSION)
            self.assertEqual(package["type"], "module")
            self.assertEqual(package["bin"], {"archify": "./bin/archify.mjs"})
            self.assertEqual(package["license"], "Apache-2.0")

            upstream = json.loads((out / "UPSTREAM.json").read_text(encoding="utf-8"))
            self.assertEqual(upstream["upstream"]["commit"], trim.UPSTREAM_COMMIT)
            self.assertEqual(upstream["upstream"]["archive_sha256"], trim.UPSTREAM_ARCHIVE_SHA256)
            self.assertEqual(upstream["keep"], list(trim.KEEP_PATHS))
            self.assertEqual(upstream["license_files"], list(trim.LICENSE_FILES))

            readme = (out / "README.md").read_text(encoding="utf-8")
            self.assertIn(trim.UPSTREAM_COMMIT, readme)
            self.assertIn("Apache-2.0", readme)

    def test_skill_directory_layout_is_accepted(self):
        """**用例**: `--source` 直接给技能目录（含 package.json）也行."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = _make_repo(root / "upstream")
            out = root / "dist"
            build_distribution(out, source=source / "archify")
            self.assertTrue((out / "bin/archify.mjs").is_file())

    def test_same_input_rebuild_is_idempotent(self):
        """**用例**: 同一输入重复构建产物逐字节一致且无暂存残留."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = _make_repo(root / "upstream")
            out = root / "dist"
            first = build_distribution(out, source=source)
            before = _snapshot(out)
            second = build_distribution(out, source=source)
            self.assertEqual(_snapshot(out), before)
            self.assertEqual(first, second)
            leftovers = [p.name for p in root.iterdir() if p.name.startswith(f".{out.name}.staging-")]
            self.assertEqual(leftovers, [])

    def test_tarball_source_with_github_prefix(self):
        """**用例**: GitHub 归档形态 `archify-<sha>/archify/...` 可直接构建."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "upstream.tar.gz"
            archive.write_bytes(_tar_bytes(BASE_FILES, f"archify-{trim.UPSTREAM_COMMIT}/archify/"))
            out = root / "dist"
            build_distribution(out, source=archive)
            self.assertTrue((out / "renderers/architecture/render-architecture.mjs").is_file())

    def test_tarball_root_layout_is_accepted(self):
        """**用例**: 归档根直接是技能目录（package.json 在根）也支持."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "flat.tar.gz"
            archive.write_bytes(_tar_bytes(BASE_FILES, ""))
            out = root / "dist"
            build_distribution(out, source=archive)
            self.assertTrue((out / "bin/archify.mjs").is_file())

    def test_cache_hit_with_locked_sha(self):
        """**用例**: 缓存归档 sha256 与锁定一致时无需下载."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache = root / "upstream-cache"
            cache.mkdir()
            payload = _tar_bytes(BASE_FILES, "archify-x/archify/")
            digest = hashlib.sha256(payload).hexdigest()
            trim._archive_cache_path(cache).write_bytes(payload)
            out = root / "dist"
            with mock.patch.object(trim, "UPSTREAM_ARCHIVE_SHA256", digest):
                with mock.patch.object(trim.urllib.request, "urlopen") as urlopen:
                    result = build_distribution(out, cache_dir=cache)
            urlopen.assert_not_called()
            self.assertEqual(result.upstream_version, trim.UPSTREAM_VERSION)

    def test_download_verifies_and_writes_cache(self):
        """**用例**: 缓存未命中时下载、按 sha256 校验并落缓存."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache = root / "upstream-cache"
            payload = _tar_bytes(BASE_FILES, "archify-x/archify/")
            digest = hashlib.sha256(payload).hexdigest()
            out = root / "dist"
            with mock.patch.object(trim, "UPSTREAM_ARCHIVE_SHA256", digest):
                with mock.patch.object(trim.urllib.request, "urlopen", return_value=io.BytesIO(payload)):
                    build_distribution(out, cache_dir=cache)
            self.assertEqual(trim._archive_cache_path(cache).read_bytes(), payload)

    def test_cached_archive_sha_mismatch_fails(self):
        """**用例**: 缓存归档被替换时报 sha256 不符且不覆盖."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache = root / "upstream-cache"
            cache.mkdir()
            trim._archive_cache_path(cache).write_bytes(b"corrupted")
            with self.assertRaises(TrimError) as caught:
                build_distribution(root / "dist", cache_dir=cache)
            self.assertIn("缓存归档 sha256 不符", str(caught.exception))
            self.assertEqual(trim._archive_cache_path(cache).read_bytes(), b"corrupted")

    def test_download_sha_mismatch_does_not_cache(self):
        """**用例**: 下载内容与锁定 sha256 不符时拒绝并留下空缓存."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache = root / "upstream-cache"
            payload = _tar_bytes(BASE_FILES, "archify-x/archify/")
            with mock.patch.object(trim, "UPSTREAM_ARCHIVE_SHA256", "0" * 64):
                with mock.patch.object(trim.urllib.request, "urlopen", return_value=io.BytesIO(payload)):
                    with self.assertRaises(TrimError) as caught:
                        build_distribution(root / "dist", cache_dir=cache)
            self.assertIn("sha256 不符", str(caught.exception))
            self.assertFalse(trim._archive_cache_path(cache).exists())

    def test_download_network_failure_suggests_source(self):
        """**用例**: 下载失败时报错并提示 `--source` 离线构建."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with mock.patch.object(trim.urllib.request, "urlopen", side_effect=OSError("offline")):
                with self.assertRaises(TrimError) as caught:
                    build_distribution(root / "dist", cache_dir=root / "cache")
            message = str(caught.exception)
            self.assertIn("--source", message)
            self.assertIn("下载上游归档失败", message)


class UpstreamValidationTest(unittest.TestCase):
    """**用例**: 来源与内容的校验失败路径."""

    def test_missing_source_fails(self):
        """**用例**: `--source` 路径不存在."""
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(TrimError) as caught:
                build_distribution(Path(tmp) / "dist", source=Path(tmp) / "absent")
            self.assertIn("本地上游源不存在", str(caught.exception))

    def test_unknown_source_layout_fails(self):
        """**用例**: 源目录既没有 ``archify/package.json`` 也没有 ``package.json``."""
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(TrimError) as caught:
                build_distribution(Path(tmp) / "dist", source=tmp)
            self.assertIn("缺少 archify/package.json 或 package.json", str(caught.exception))

    def test_version_mismatch_fails(self):
        """**用例**: 上游 package.json 版本与锁定不符即阻断."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = dict(BASE_FILES)
            files["package.json"] = b'{"name": "archify", "version": "9.9.9"}'
            source = _make_repo(root / "upstream", files)
            with self.assertRaises(TrimError) as caught:
                build_distribution(root / "dist", source=source)
            self.assertIn("上游版本不符", str(caught.exception))

    def test_invalid_package_json_fails(self):
        """**用例**: 上游 package.json 不是合法 JSON."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = dict(BASE_FILES)
            files["package.json"] = b"{bad"
            source = _make_repo(root / "upstream", files)
            with self.assertRaises(TrimError) as caught:
                build_distribution(root / "dist", source=source)
            self.assertIn("无法解析", str(caught.exception))

    def test_missing_required_file_fails(self):
        """**用例**: 缺少必需文件或某个保留目录为空时报缺口路径."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = {k: v for k, v in BASE_FILES.items() if k != "assets/template.html"}
            files.pop("brand-marks/catalog.json")
            source = _make_repo(root / "upstream", files)
            with self.assertRaises(TrimError) as caught:
                build_distribution(root / "dist", source=source)
            message = str(caught.exception)
            self.assertIn("assets/template.html", message)
            self.assertIn("brand-marks", message)

    def test_bad_archive_fails(self):
        """**用例**: 本地归档不是 tar.gz."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "bad.tar.gz"
            archive.write_bytes(b"not a tarball")
            with self.assertRaises(TrimError) as caught:
                build_distribution(root / "dist", source=archive)
            self.assertIn("不是有效的 tar.gz", str(caught.exception))

    def test_archive_missing_package_json_fails(self):
        """**用例**: 归档里没有 ``archify/package.json``."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "missing-pkg.tar.gz"
            archive.write_bytes(_tar_bytes({"README.md": b"x"}, "archify-deadbeef/archify/"))
            with self.assertRaises(TrimError) as caught:
                build_distribution(root / "dist", source=archive)
            self.assertIn("缺少 archify/package.json", str(caught.exception))

    def test_archive_skips_entries_outside_prefix(self):
        """**用例**: 归档里的目录项、保留目录之外的其它兄弟目录不进入产物."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "mixed.tar.gz"
            payload = _tar_bytes(
                BASE_FILES,
                "archify-x/archify/",
                extra={"archify-pr/SKILL.md": b"other skill\n", "empty-dir": None},
            )
            archive.write_bytes(payload)
            out = root / "dist"
            build_distribution(out, source=archive)
            self.assertFalse((out / "archify-pr").exists())
            self.assertFalse((out / "SKILL.md").exists())

    def test_archive_unsafe_path_fails(self):
        """**用例**: 归档含 `..` 成员路径时拒绝解包."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "evil.tar.gz"
            archive.write_bytes(_tar_bytes({"../evil.txt": b"x"}, "archify-x/archify/"))
            with self.assertRaises(TrimError) as caught:
                build_distribution(root / "dist", source=archive)
            self.assertIn("不安全路径", str(caught.exception))

    def test_missing_launcher_template_fails(self):
        """**用例**: 安装包漏带 launcher.mjs 时明确报错."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = _make_repo(root / "upstream")
            with mock.patch.object(trim, "LAUNCHER_SOURCE", root / "absent.mjs"):
                with self.assertRaises(TrimError) as caught:
                    build_distribution(root / "dist", source=source)
            self.assertIn("缺少薄入口模板", str(caught.exception))


class OutputSafetyTest(unittest.TestCase):
    """**用例**: 输出目录覆盖保护、失败清理与构建结果."""

    def test_non_owned_nonempty_output_refused(self):
        """**用例**: 非空目录不是本工具产物时拒绝覆盖, `--force` 才允许."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = _make_repo(root / "upstream")
            out = root / "dist"
            out.mkdir()
            (out / "keep.txt").write_text("user data", encoding="utf-8")
            with self.assertRaises(TrimError) as caught:
                build_distribution(out, source=source)
            self.assertIn("--force", str(caught.exception))
            self.assertTrue((out / "keep.txt").is_file())

            build_distribution(out, source=source, force=True)
            self.assertFalse((out / "keep.txt").exists())
            self.assertTrue((out / "UPSTREAM.json").is_file())

    def test_file_output_path_refused(self):
        """**用例**: 输出路径已存在且是文件时拒绝."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = _make_repo(root / "upstream")
            out = root / "dist"
            out.write_text("x", encoding="utf-8")
            with self.assertRaises(TrimError) as caught:
                build_distribution(out, source=source, force=True)
            self.assertIn("不是目录", str(caught.exception))

    def test_empty_output_directory_reused(self):
        """**用例**: 空输出目录可直接使用."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = _make_repo(root / "upstream")
            out = root / "dist"
            out.mkdir()
            build_distribution(out, source=source)
            self.assertTrue((out / "bin/archify.mjs").is_file())

    def test_staging_creation_failure_wrapped(self):
        """**用例**: 暂存目录创建失败包装为 TrimError."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = _make_repo(root / "upstream")
            with mock.patch.object(trim.tempfile, "mkdtemp", side_effect=OSError("denied")):
                with self.assertRaises(TrimError) as caught:
                    build_distribution(root / "dist", source=source)
            self.assertIn("无法创建输出暂存目录", str(caught.exception))

    def test_write_failure_cleans_staging(self):
        """**用例**: 写出阶段 OSError 包装为 TrimError 且不留暂存目录."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = _make_repo(root / "upstream")
            with mock.patch.object(trim, "_populate", side_effect=OSError("disk full")):
                with self.assertRaises(TrimError) as caught:
                    build_distribution(root / "dist", source=source)
            self.assertIn("写出产物失败", str(caught.exception))
            self.assertEqual([p.name for p in root.iterdir() if p.name.startswith(".dist.")], [])

    def test_unexpected_error_cleans_staging(self):
        """**用例**: 非 OSError 异常原样抛出并清理暂存目录."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = _make_repo(root / "upstream")
            with mock.patch.object(trim, "_populate", side_effect=RuntimeError("boom")):
                with self.assertRaises(RuntimeError):
                    build_distribution(root / "dist", source=source)
            self.assertEqual([p.name for p in root.iterdir() if p.name.startswith(".dist.")], [])

    def test_load_upstream_requires_cache_dir(self):
        """**用例**: 无 source 且无缓存目录时拒绝."""
        with self.assertRaises(TrimError) as caught:
            trim.load_upstream()
        self.assertIn("缺少归档缓存目录", str(caught.exception))


class MainTest(unittest.TestCase):
    """**用例**: CLI 退出码与输出."""

    def test_success_prints_summary(self):
        """**用例**: 构建成功打印 `[OK]` 摘要并返回 0."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = _make_repo(root / "upstream")
            out = root / "dist"
            stdout = io.StringIO()
            with redirect_stdout(stdout):
                code = main(["--source", str(source), "--out", str(out)])
            self.assertEqual(code, 0)
            text = stdout.getvalue()
            self.assertIn(f"[OK] {out}", text)
            self.assertIn(trim.UPSTREAM_VERSION, text)

    def test_failure_returns_1(self):
        """**用例**: 构建失败输出 `[FAIL]` 并返回 1."""
        with tempfile.TemporaryDirectory() as tmp:
            stderr = io.StringIO()
            with redirect_stderr(stderr):
                code = main(["--source", str(Path(tmp) / "missing"), "--out", str(Path(tmp) / "dist")])
            self.assertEqual(code, 1)
            self.assertIn("[FAIL]", stderr.getvalue())

    def test_force_flag_passed(self):
        """**用例**: `--force` 透传给构建, 可覆盖非托管输出目录."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = _make_repo(root / "upstream")
            out = root / "dist"
            out.mkdir()
            (out / "user.txt").write_text("x", encoding="utf-8")
            with redirect_stdout(io.StringIO()):
                code = main(["--source", str(source), "--out", str(out), "--force"])
            self.assertEqual(code, 0)
            self.assertFalse((out / "user.txt").exists())

    def test_version_flag(self):
        """**用例**: `-V` 输出版本号后退出 0."""
        stdout = io.StringIO()
        with redirect_stdout(stdout), self.assertRaises(SystemExit) as caught:
            main(["-V"])
        self.assertEqual(caught.exception.code, 0)
        self.assertIn(f"labs-archify-trim {__version__}", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
