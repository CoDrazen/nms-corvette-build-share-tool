param(
    [string]$ReleaseDir = "C:\NMS-App-Release\NMS-CBST"
)

$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$entryScript = Join-Path $repoRoot "ship_viewer.py"
$iconPath = Join-Path $repoRoot "icons\nms-app-icon-galaxy-nobg-256.ico"
$libnomExe = Join-Path $repoRoot "libNOM\Windows\libNOM.io.cli.exe"
$microsoftHelper = Join-Path $repoRoot "libNOM\Windows\MicrosoftSaveHelper.exe"
$workRoot = Join-Path $repoRoot "build\pyinstaller"
$specRoot = Join-Path $repoRoot "build\spec"

if (-not (Test-Path -LiteralPath $entryScript)) {
    throw "Entry script not found: $entryScript"
}

if (-not (Test-Path -LiteralPath $iconPath)) {
    throw "Icon not found: $iconPath"
}

if (-not (Test-Path -LiteralPath $libnomExe)) {
    throw "libNOM executable not found: $libnomExe"
}
if (-not (Test-Path -LiteralPath $microsoftHelper)) {
    throw "Microsoft save helper not found: $microsoftHelper"
}

New-Item -ItemType Directory -Force -Path $ReleaseDir | Out-Null
New-Item -ItemType Directory -Force -Path $workRoot | Out-Null
New-Item -ItemType Directory -Force -Path $specRoot | Out-Null

$entrySource = Get-Content -LiteralPath $entryScript -Raw
if ($entrySource -notmatch '(?m)^APP_VERSION\s*=\s*"([0-9A-Za-z][0-9A-Za-z.+-]*)"\s*$') {
    throw "Could not read a valid APP_VERSION from $entryScript"
}
$exeName = "NMS-CBST_v$($Matches[1])-windows-x86_64"

$pyInstallerArgs = @(
    "-m", "PyInstaller",
    "--noconfirm",
    "--onefile",
    "--windowed",
    "--name", $exeName,
    "--icon", $iconPath,
    "--add-data", "$iconPath;icons",
    "--add-binary", "$libnomExe;libNOM\Windows",
    "--add-binary", "$microsoftHelper;libNOM\Windows",
    "--distpath", $ReleaseDir,
    "--workpath", $workRoot,
    "--specpath", $specRoot,
    $entryScript
)

& py -3 @pyInstallerArgs
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller failed with exit code $LASTEXITCODE"
}

$exePath = Join-Path $ReleaseDir "$exeName.exe"
if (-not (Test-Path -LiteralPath $exePath)) {
    throw "Expected EXE was not created: $exePath"
}

Write-Output "Built release EXE:"
Write-Output $exePath
