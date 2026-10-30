<#
    publish.ps1 - Publish a Python project to PyPI

    Drop it in <repo>/scripts/ and run:
      powershell -ExecutionPolicy Bypass -File .\scripts\publish.ps1

    Options:
      -Root <dir>      project root (default: the script's own directory if it has
                       pyproject.toml, otherwise its parent — so keeping the script
                       under scripts/ works)
      -SkipClean       skip cleaning build artifacts (keeps dist/ and repo-root
                       <project>-<version>/ release residual directories)
      -NoRich          disable the twine progress bar
      -AllowExisting   allow uploading an already-existing version
      -Help, -h        show this help

    Notes:
      The project name, and therefore the artifact names, come from pyproject.toml
      at the resolved root; the directory name is only a fallback.
      Missing Python dependencies (build for the sdist/wheel, twine for the
      upload) are detected and installed automatically with pip into the
      interpreter that runs this script; pip itself is upgraded first. Only
      Python itself must already be available (python or py, 3.12+). Uploads
      run as 'python -m twine' so they always use that same interpreter.
      Before building and after a successful run it removes Python build
      artifacts AND repo-root release residual directories of the form
      <project>-<version>/ (possibly left by sdist unpacking / compliance
      staging) so they never linger as untracked files in the working tree.
#>
[CmdletBinding()]
param(
    [string]$Root = '',
    [switch]$SkipClean,
    [switch]$NoRich,
    [switch]$AllowExisting,
    [Alias('h')][switch]$Help
)

if ($Help) {
    Write-Host 'publish.ps1 - Publish a Python project to PyPI'
    Write-Host ''
    Write-Host 'Usage: publish.ps1 [-Root <dir>] [-SkipClean] [-NoRich] [-AllowExisting] [-Help|-h]'
    Write-Host '  -Root <dir>     project root (default: script dir, else its parent)'
    Write-Host '  -SkipClean      skip cleaning build artifacts (dist/ and <project>-<version>/'
    Write-Host '                  release residual directories are kept)'
    Write-Host '  -NoRich         disable the twine progress bar'
    Write-Host '  -AllowExisting  allow uploading an already-existing version'
    Write-Host '  -Help, -h       show this help'
    Write-Host ''
    Write-Host 'pip is upgraded first; missing Python dependencies (build, twine)'
    Write-Host 'are then installed automatically with pip into the interpreter that'
    Write-Host 'runs this script.'
    exit 0
}

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$env:PYTHONIOENCODING = 'utf-8'
$env:TWINE_NON_INTERACTIVE = '1'
# A repo can carry build output directories (build/, dist/, generated trees) and
# the working directory is prepended to sys.path for '-m' / '-c' runs; a local
# 'build/' would then shadow the installed 'build' package and
# 'python -m build' fails with "No module named build.__main__; 'build' is a
# package and cannot be directly executed". Safe path mode keeps the working
# directory off sys.path for every child interpreter, so both the dependency
# probe and the build see the real installed distributions.
$env:PYTHONSAFEPATH = '1'

function Write-Info($Message) { Write-Host "[INFO ] $Message" -ForegroundColor Cyan }
function Write-Ok($Message) { Write-Host "[ OK  ] $Message" -ForegroundColor Green }
function Write-Warn($Message) { Write-Host "[WARN ] $Message" -ForegroundColor Yellow }
function Write-Err($Message) { Write-Host "[FAIL ] $Message" -ForegroundColor Red }

function Resolve-ProjectRoot {
    # -Root wins; otherwise the script's own directory (single-file projects) and
    # then its parent (script kept in scripts/) are tried. Failing here is cheap
    # and happens before any pip/building work, so a wrong call costs nothing.
    # -ScriptDir exists so the lookup can be exercised without running a publish.
    param([string]$Explicit, [string]$ScriptDir = $PSScriptRoot)

    if ($Explicit) {
        $Path = (Resolve-Path -LiteralPath $Explicit).Path
        if (-not (Test-Path (Join-Path $Path 'pyproject.toml'))) {
            throw "No pyproject.toml under -Root '$Path'"
        }
        return $Path
    }

    $Candidates = @($ScriptDir, (Split-Path -Path $ScriptDir -Parent))
    foreach ($Candidate in $Candidates) {
        if ($Candidate -and (Test-Path (Join-Path $Candidate 'pyproject.toml'))) {
            return (Resolve-Path -LiteralPath $Candidate).Path
        }
    }
    $Looked = ($Candidates | Where-Object { $_ }) -join ', '
    throw "Cannot locate pyproject.toml (looked in: $Looked); pass -Root <project dir>"
}

try {
    $script:Root = Resolve-ProjectRoot $Root
    Set-Location $script:Root
}
catch {
    Write-Err "Publish failed: $_"
    exit 1
}

function Find-CommandPath($Name) {
    $Command = Get-Command $Name -ErrorAction SilentlyContinue
    if ($Command) { return $Command.Source }
    return $null
}

function Test-PythonModule($Module) {
    # Probe by import spec so a distribution whose import name differs from its
    # package name (e.g. PyYAML -> yaml) is still detected correctly. Runs under
    # PYTHONSAFEPATH so a same-named directory in the repo cannot fake a hit.
    & $script:Python -c "import importlib.util, sys; sys.exit(0 if importlib.util.find_spec('$Module') else 1)" > $null 2>&1
    return ($LASTEXITCODE -eq 0)
}

function Confirm-Pip {
    & $script:Python -m pip --version > $null 2>&1
    if ($LASTEXITCODE -eq 0) { return }
    Write-Warn 'pip is unavailable; bootstrapping it with ensurepip...'
    & $script:Python -m ensurepip --upgrade
    if ($LASTEXITCODE -ne 0) { throw 'pip is unavailable and the ensurepip bootstrap failed' }
}

function Update-Pip {
    # Refresh pip itself first: an outdated pip can fail to resolve or install
    # the build dependencies below. Failure is non-fatal (e.g. offline runs or
    # a locked self-upgrade on Windows) so publishing still gets a chance.
    Confirm-Pip
    Write-Info 'Upgrading pip...'
    $PipArgs = @('-m', 'pip', 'install', '--disable-pip-version-check', '--upgrade', 'pip')
    & $script:Python @PipArgs
    if ($LASTEXITCODE -ne 0) {
        Write-Warn 'Global pip upgrade failed; retrying with --user'
        & $script:Python @PipArgs '--user'
    }
    if ($LASTEXITCODE -ne 0) { Write-Warn 'pip self-upgrade failed; continuing with the existing pip' }
    else { Write-Ok 'pip is up to date' }
}

function Install-PythonPackage($Package) {
    Confirm-Pip
    Write-Info "Installing missing Python dependency: $Package"
    $PipArgs = @('-m', 'pip', 'install', '--disable-pip-version-check')
    & $script:Python @PipArgs $Package
    if ($LASTEXITCODE -ne 0) {
        # A non-virtualenv / system interpreter (or a non-writable site-packages)
        # may reject a global install; fall back to a per-user install.
        Write-Warn "Global install failed; retrying $Package with --user"
        & $script:Python @PipArgs '--user' $Package
    }
    if ($LASTEXITCODE -ne 0) { throw "Failed to install Python dependency: $Package" }
    Write-Ok "Installed Python dependency: $Package"
}

function Confirm-PythonModule($Package, $Module) {
    if (Test-PythonModule $Module) { return }
    Install-PythonPackage $Package
    if (-not (Test-PythonModule $Module)) {
        throw "Python module '$Module' still missing after installing '$Package'"
    }
}

function Invoke-Python {
    param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Arguments)
    & $script:Python @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Python command failed (code=$LASTEXITCODE)" }
}

function Get-ProjectName {
    try {
        $Name = & $script:Python -c "import tomllib; print(tomllib.load(open('pyproject.toml', 'rb'))['project']['name'])"
        if ($LASTEXITCODE -eq 0 -and $Name) { return $Name.Trim() }
    }
    catch { }
    return (Split-Path -Path $script:Root -Leaf)
}

function Clear-ReadOnlyAttrib {
    # Third-party license texts archived from package-manager caches can carry the
    # read-only attribute. setuptools preserves it when copying such files into
    # its sdist staging dir, so shutil.rmtree then fails on Windows (WinError
    # 5/145). Normalize writability across the working tree before building.
    Get-ChildItem -Path $script:Root -Recurse -File -Force -ErrorAction SilentlyContinue |
        Where-Object {
            $_.FullName -notlike "$script:Root\.git*" -and
            ($_.Attributes -band [IO.FileAttributes]::ReadOnly)
        } |
        ForEach-Object { $_.Attributes = $_.Attributes -band (-bnot [IO.FileAttributes]::ReadOnly) }
}

function Remove-ReleaseResidualDirs {
    # Remove repo-root release residual dirs of the form <project>-<version>/
    # (left by sdist unpacking / compliance staging). Only dirs whose name after
    # the "<project>-" prefix starts with a digit are removed, so real source
    # dirs are never touched. The version is derived by setuptools-scm at build
    # time, hence prefix matching instead of hardcoding.
    # The project name may be unavailable yet (e.g. a dependency install failed
    # before it was resolved); the error path must stay non-fatal.
    if (-not $script:ProjectName) { return }
    $Prefix = $script:ProjectName + '-'
    Get-ChildItem -Path $script:Root -Directory -ErrorAction SilentlyContinue |
        Where-Object { $_.Name.StartsWith($Prefix) -and $_.Name.Substring($Prefix.Length) -match '^[0-9]' } |
        ForEach-Object {
            Write-Info "Removing release residual directory: $($_.Name)"
            Remove-Item $_.FullName -Recurse -Force
        }
}

function Remove-PythonArtifacts {
    $Dist = Join-Path $script:Root 'dist'
    $Eggs = Join-Path $script:Root '.eggs'
    if (Test-Path $Dist) { Remove-Item $Dist -Recurse -Force }
    if (Test-Path $Eggs) { Remove-Item $Eggs -Recurse -Force }
    Get-ChildItem -Path $script:Root -Filter '*.egg-info' -Directory -ErrorAction SilentlyContinue |
        ForEach-Object { Remove-Item $_.FullName -Recurse -Force }
    # build/ may also be another tool's output tree; only remove the children
    # setuptools creates, never the directory itself.
    foreach ($Leaf in @('lib', 'bdist.win-amd64', 'bdist.linux-x86_64', 'bdist.macosx-*')) {
        Get-Item (Join-Path $script:Root "build\$Leaf") -ErrorAction SilentlyContinue |
            ForEach-Object { Remove-Item $_.FullName -Recurse -Force }
    }
}

try {
    $script:Python = Find-CommandPath 'python'
    if (-not $script:Python) { $script:Python = Find-CommandPath 'py' }
    if (-not $script:Python) { throw 'Missing Python command: python or py (install Python 3.12+ first)' }
    Write-Ok "Using Python: $script:Python"
    Write-Ok "Project root: $script:Root"

    $script:ProjectName = Get-ProjectName
    if (-not $script:ProjectName) { throw 'Cannot determine project name' }
    $script:PyPiName = ($script:ProjectName.ToLower() -replace '[-_.]+', '-')
    Write-Info "Project: $script:ProjectName"

    # Publishing dependencies are detected first and installed on demand; pip
    # itself is upgraded before that, and the upload is invoked as
    # 'python -m twine' so it always runs on this interpreter, even if its
    # Scripts/ directory is not on PATH.
    Update-Pip
    Confirm-PythonModule 'build' 'build'
    Confirm-PythonModule 'twine' 'twine'

    Write-Info 'Removing old Python artifacts (other build trees preserved)...'
    if (-not $SkipClean) {
        Remove-PythonArtifacts
        Remove-ReleaseResidualDirs
    }
    Write-Ok 'Workspace ready'
    Clear-ReadOnlyAttrib

    Write-Info 'Building sdist + wheel...'
    Invoke-Python -Arguments @('-m', 'build', '--sdist', '--wheel')
    Write-Ok 'Build done'

    $Dist = Join-Path $script:Root 'dist'
    $SourceArtifact = Get-ChildItem $Dist -Filter "$script:ProjectName-*.tar.gz" | Select-Object -First 1
    $ArtifactPattern = '^' + [Regex]::Escape($script:ProjectName) + '-(?<Version>[^-]+)\.tar\.gz$'
    if (-not $SourceArtifact -or $SourceArtifact.Name -notmatch $ArtifactPattern) {
        throw 'Cannot determine version from dist artifacts'
    }
    $Version = $Matches['Version']
    $WheelArtifact = Get-ChildItem $Dist -Filter "$script:ProjectName-*.whl" -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if (-not $WheelArtifact) { throw 'Build did not produce a wheel under dist/' }
    Write-Ok "Artifacts: $($SourceArtifact.Name), $($WheelArtifact.Name)"
    Write-Info "Version: $Version"

    $Existing = $false
    try {
        $Response = Invoke-WebRequest -UseBasicParsing -Uri "https://pypi.org/pypi/$script:PyPiName/json" -TimeoutSec 5
        $Existing = $Response.Content -match ('"' + [Regex]::Escape($Version) + '"')
    }
    catch { Write-Warn 'Skip version existence check (network issue)' }

    if ($Existing -and -not $AllowExisting) {
        throw "Version $Version already exists on PyPI. Use -AllowExisting to continue."
    }
    if ($Existing) { Write-Warn "Version $Version exists; proceeding due to -AllowExisting" }

    if ($NoRich) { $env:TWINE_DISABLE_PROGRESS_BAR = '1' }
    Write-Info 'Uploading to PyPI...'
    & $script:Python -m twine upload $SourceArtifact.FullName $WheelArtifact.FullName
    if ($LASTEXITCODE -ne 0) { throw "Upload failed (code=$LASTEXITCODE)" }
    Write-Ok 'Upload done'

    if (-not $SkipClean) {
        Remove-PythonArtifacts
        Remove-ReleaseResidualDirs
        Write-Ok 'Python artifacts cleaned; other build trees preserved'
    }
}
catch {
    Write-Err "Publish failed: $_"
    if (-not $SkipClean) {
        # On failure only remove repo-root residual dirs; keep dist/ for diagnosis
        # and retry (e.g. with -AllowExisting).
        try { Remove-ReleaseResidualDirs } catch { }
        Write-Info 'Release residual directories cleaned; dist/ preserved for diagnosis'
    }
    exit 1
}
