#!/usr/bin/env bash
set -euo pipefail

# publish.sh - Publish a Python project to PyPI
#
# Drop it in <repo>/scripts/ and run: bash scripts/publish.sh
#
# Options:
#   --root <dir>      project root (default: the script's own directory if it has
#                     pyproject.toml, otherwise its parent -- so keeping the
#                     script under scripts/ works)
#   --skip-clean      skip cleaning build artifacts (keeps dist/ and repo-root
#                     <project>-<version>/ release residual directories)
#   --no-rich         disable the twine progress bar
#   --allow-existing  allow uploading an already-existing version
#   -h, --help        show this help
#
# Notes: the project name (and therefore the artifact names) comes from
#        pyproject.toml at the resolved root; the directory name is only a
#        fallback. pip is upgraded first, then missing Python dependencies
#        (build, twine) are detected and installed automatically into the
#        interpreter that runs this script (uploads run as "python -m twine",
#        so they use that same interpreter); only Python itself must already be
#        available. Before building and after a successful run it cleans Python
#        build artifacts AND repo-root release residual dirs of the form
#        <project>-<version>/.

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

SKIP_CLEAN=0
NO_RICH=0
ALLOW_EXISTING=0
ROOT=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --root) ROOT="${2:-}"; [[ -n "$ROOT" ]] || { echo "[FAIL] --root needs a directory" >&2; exit 1; }; shift 2 ;;
    --root=*) ROOT="${1#*=}"; shift ;;
    --skip-clean) SKIP_CLEAN=1; shift ;;
    --no-rich) NO_RICH=1; shift ;;
    --allow-existing) ALLOW_EXISTING=1; shift ;;
    -h|--help)
      cat <<'EOF'
Usage: publish.sh [--root <dir>] [--skip-clean] [--no-rich] [--allow-existing]

Publish a Python project to PyPI (sdist + wheel).

Options:
  --root <dir>      project root (default: script dir, else its parent)
  --skip-clean      skip cleaning build artifacts (keeps dist/ and repo-root
                    <project>-<version>/ release residual directories)
  --no-rich         disable the twine progress bar
  --allow-existing  allow uploading an already-existing version
  -h, --help        show this help

pip is upgraded first; missing Python dependencies (build, twine) are then
installed automatically into the interpreter that runs this script.
EOF
      exit 0
      ;;
    *) echo "[WARN] unknown argument: $1" >&2; shift ;;
  esac
done

# -Root wins; otherwise the script's own directory (single-file projects) and
# then its parent (script kept in scripts/) are tried. Failing here is cheap and
# happens before any pip/building work, so a wrong call costs nothing.
resolve_root() {
  local candidate
  if [[ -n "$ROOT" ]]; then
    [[ -f "$ROOT/pyproject.toml" ]] \
      || { echo "[FAIL] no pyproject.toml under --root '$ROOT'" >&2; return 1; }
    (cd -- "$ROOT" && pwd)
    return 0
  fi
  for candidate in "$SCRIPT_DIR" "$(dirname -- "$SCRIPT_DIR")"; do
    if [[ -f "$candidate/pyproject.toml" ]]; then
      (cd -- "$candidate" && pwd)
      return 0
    fi
  done
  echo "[FAIL] cannot locate pyproject.toml (looked in: $SCRIPT_DIR, $(dirname -- "$SCRIPT_DIR")); pass --root <project dir>" >&2
  return 1
}

ROOT_DIR="$(resolve_root)" || exit 1
cd -- "$ROOT_DIR"

# A repo can carry build output directories (build/, dist/, generated trees) and
# the working directory is prepended to sys.path for "-m" / "-c" runs; a local
# build/ would then shadow the installed "build" package and "python -m build"
# fails with "No module named build.__main__". Safe path mode keeps the working
# directory off sys.path for every child interpreter.
export PYTHONSAFEPATH=1

PYTHON="$(command -v python || command -v python3 || command -v py || true)"
[[ -n "$PYTHON" ]] || { echo "[FAIL] python, python3 or py not found (install Python 3.12+ first)" >&2; exit 1; }
echo "[ OK ] Using Python: $PYTHON"
echo "[ OK ] Project root: $ROOT_DIR"

PROJECT_NAME="$($PYTHON -c "import pathlib,tomllib; p=pathlib.Path('pyproject.toml'); print(tomllib.loads(p.read_text(encoding='utf-8'))['project']['name'] if p.exists() else '')")"
if [[ -z "$PROJECT_NAME" ]]; then PROJECT_NAME="$(basename "$PWD")"; fi
[[ -n "$PROJECT_NAME" ]] || { echo "[FAIL] cannot determine project name" >&2; exit 1; }
PYPI_NAME="$(printf '%s' "$PROJECT_NAME" | tr '[:upper:]_' '[:lower:]-' | sed 's/\./-/g')"
echo "[INFO] Project: $PROJECT_NAME"

# Probe by import spec so a distribution whose import name differs from its
# package name (e.g. PyYAML -> yaml) is still detected correctly.
module_present() {
  "$PYTHON" -c "import importlib.util, sys; sys.exit(0 if importlib.util.find_spec('$1') else 1)" >/dev/null 2>&1
}

confirm_pip() {
  if "$PYTHON" -m pip --version >/dev/null 2>&1; then return 0; fi
  echo "[WARN] pip is unavailable; bootstrapping it with ensurepip..." >&2
  "$PYTHON" -m ensurepip --upgrade \
    || { echo "[FAIL] pip is unavailable and the ensurepip bootstrap failed" >&2; exit 1; }
}

# Refresh pip itself first: an outdated pip can fail to resolve or install the
# build dependencies below. A failed self-upgrade is non-fatal (offline runs,
# externally managed environments) so publishing still gets a chance.
update_pip() {
  confirm_pip
  echo "[INFO] Upgrading pip..."
  local args=(-m pip install --disable-pip-version-check --upgrade pip)
  if "$PYTHON" "${args[@]}"; then echo "[ OK ] pip is up to date"; return 0; fi
  echo "[WARN] global pip upgrade failed; retrying with --user" >&2
  if "$PYTHON" "${args[@]}" --user; then echo "[ OK ] pip is up to date"; return 0; fi
  echo "[WARN] pip self-upgrade failed; continuing with the existing pip" >&2
}

install_python_package() {
  local package="$1"
  confirm_pip
  echo "[INFO] Installing missing Python dependency: $package"
  local args=(-m pip install --disable-pip-version-check "$package")
  if "$PYTHON" "${args[@]}"; then echo "[ OK ] Installed Python dependency: $package"; return 0; fi
  # A non-virtualenv / system interpreter (or a non-writable site-packages)
  # may reject a global install; fall back to a per-user install.
  echo "[WARN] global install failed; retrying $package with --user" >&2
  if "$PYTHON" "${args[@]}" --user; then echo "[ OK ] Installed Python dependency: $package"; return 0; fi
  echo "[FAIL] failed to install Python dependency: $package" >&2
  exit 1
}

confirm_python_module() {
  local package="$1" module="$2"
  if module_present "$module"; then return 0; fi
  install_python_package "$package"
  module_present "$module" \
    || { echo "[FAIL] Python module '$module' still missing after installing '$package'" >&2; exit 1; }
}

update_pip
confirm_python_module build build
confirm_python_module twine twine

clean_python_artifacts() {
  # build/ may also be another tool's output tree; only remove the children
  # setuptools creates, never the directory itself.
  rm -rf dist .eggs build/lib build/bdist.win-amd64 build/bdist.linux-x86_64 build/bdist.macosx-*
  find . -maxdepth 1 -type d -name '*.egg-info' -exec rm -rf {} +
  # Remove repo-root release residual dirs of the form <project>-<version>/
  # (from sdist unpacking / compliance staging). Only remove those whose version
  # segment starts with a digit, so source dirs are untouched.
  find . -maxdepth 1 -type d -name "$PROJECT_NAME-*" | while IFS= read -r d; do
    ver="${d#./$PROJECT_NAME-}"
    case "$ver" in
      [0-9]*)
        echo "[INFO] Removing release residual directory: ${d#./}"
        rm -rf "$d"
        ;;
    esac
  done
}

clear_readonly() {
  # Third-party license texts archived from package-manager caches can be
  # read-only. setuptools preserves the attribute when copying them into its
  # sdist staging dir, so its cleanup (shutil.rmtree) then fails on Windows.
  # Normalize writability before building.
  find . -path ./.git -prune -o -type f ! -perm -u+w -print0 |
    xargs -0 -r chmod u+w --
}

if [[ "$SKIP_CLEAN" -eq 0 ]]; then clean_python_artifacts; fi
clear_readonly

echo "[INFO] Building sdist + wheel..."
"$PYTHON" -m build --sdist --wheel
echo "[ OK ] Build done"

SOURCE_ARTIFACT="$(find dist -maxdepth 1 -type f -name "$PROJECT_NAME-*.tar.gz" -print -quit)"
[[ -n "$SOURCE_ARTIFACT" ]] || { echo "[FAIL] cannot determine version" >&2; exit 1; }
VERSION="$(basename "$SOURCE_ARTIFACT" | sed "s/^$(printf '%s' "$PROJECT_NAME" | sed 's/[.[\*^$(){}+?\\|]/\\&/g')-//; s/\.tar\.gz$//")"
echo "[INFO] Version: $VERSION"

# Verify that a wheel was produced alongside the sdist.
WHEEL_ARTIFACT="$(find dist -maxdepth 1 -type f -name "$PROJECT_NAME-*.whl" -print -quit)"
[[ -n "$WHEEL_ARTIFACT" ]] || { echo "[FAIL] build did not produce a wheel under dist" >&2; exit 1; }
echo "[ OK ] Artifacts built: $(basename "$SOURCE_ARTIFACT"), $(basename "$WHEEL_ARTIFACT")"

if command -v curl >/dev/null && curl -fsS --connect-timeout 5 "https://pypi.org/pypi/$PYPI_NAME/json" 2>/dev/null | grep -q "\"$VERSION\""; then
  if [[ "$ALLOW_EXISTING" -eq 0 ]]; then
    echo "[FAIL] version $VERSION already exists on PyPI" >&2
    exit 2
  fi
  echo "[WARN] version $VERSION exists; continuing due to --allow-existing"
fi

export PYTHONIOENCODING=utf-8
export TWINE_NON_INTERACTIVE=1
if [[ "$NO_RICH" -eq 1 ]]; then export TWINE_DISABLE_PROGRESS_BAR=1; fi
echo "[INFO] Uploading to PyPI..."
"$PYTHON" -m twine upload "$SOURCE_ARTIFACT" "$WHEEL_ARTIFACT"
echo "[ OK ] Upload done"

if [[ "$SKIP_CLEAN" -eq 0 ]]; then
  clean_python_artifacts
  echo "[ OK ] Python artifacts cleaned; other build trees preserved"
fi
