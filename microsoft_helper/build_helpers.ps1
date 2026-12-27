# SPDX-License-Identifier: GPL-3.0-only
$ErrorActionPreference = "Stop"
$project = Join-Path $PSScriptRoot "MicrosoftSaveHelper.csproj"
$root = Split-Path -Parent $PSScriptRoot
$windowsOutput = Join-Path $PSScriptRoot "bin\portable\windows-self-contained"
$linuxOutput = Join-Path $PSScriptRoot "bin\portable\linux"

dotnet publish $project -c Release -r win-x64 --self-contained true -p:PublishSingleFile=true -o $windowsOutput
if ($LASTEXITCODE -ne 0) { throw "Windows Microsoft helper build failed" }
dotnet publish $project -c Release -r linux-x64 --self-contained true -p:PublishSingleFile=true -o $linuxOutput
if ($LASTEXITCODE -ne 0) { throw "Linux Microsoft helper build failed" }

Copy-Item -LiteralPath (Join-Path $windowsOutput "MicrosoftSaveHelper.exe") `
    -Destination (Join-Path $root "libNOM\Windows\MicrosoftSaveHelper.exe") -Force
Copy-Item -LiteralPath (Join-Path $linuxOutput "MicrosoftSaveHelper") `
    -Destination (Join-Path $root "libNOM\Linux\MicrosoftSaveHelper") -Force
Write-Output "Built the self-contained Microsoft save helpers for Windows and Linux x64."
