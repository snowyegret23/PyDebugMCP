[CmdletBinding()]
param(
  [Parameter(Mandatory)]
  [ValidatePattern('^[A-Za-z0-9._-]+$')]
  [string]$Name
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$buildDir = Join-Path $repoRoot "pyinstaller-build"
$distDir = Join-Path $repoRoot "pyinstaller-dist"
$specDir = Join-Path $repoRoot "pyinstaller-spec"

New-Item -ItemType Directory -Force -Path $buildDir | Out-Null
$entry = Join-Path $buildDir "build_entry.py"
@'
from PyDebugMCP.__main__ import main

if __name__ == "__main__":
    main()
'@ | Set-Content -LiteralPath $entry -Encoding utf8

$pythonHome = python -c "import sys; print(sys.base_prefix)"
if ($LASTEXITCODE -ne 0) { throw "Could not resolve the Python installation." }

$argsForPyInstaller = @(
  "--noconfirm", "--clean", "--onefile",
  "--name", $Name,
  "--distpath", $distDir,
  "--workpath", $buildDir,
  "--specpath", $specDir,
  "--paths", $repoRoot
)
# Python 3.15 Windows installs may put the abi3t compatibility DLL outside PATH.
$abi3tDll = Join-Path $pythonHome "abi3t-compat/python3t.dll"
if (Test-Path -LiteralPath $abi3tDll -PathType Leaf) {
  $argsForPyInstaller += @("--add-binary", "$abi3tDll;.")
}
python -m PyInstaller @argsForPyInstaller $entry
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed with exit code $LASTEXITCODE." }

$exe = Join-Path $distDir "$Name.exe"
& $exe --help
if ($LASTEXITCODE -ne 0) { throw "Frozen PyDebugMCP failed its startup check (exit $LASTEXITCODE)." }
