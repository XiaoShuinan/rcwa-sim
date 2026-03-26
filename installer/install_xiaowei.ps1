Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$packageRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$payloadZip = Join-Path $packageRoot "Xiaowei_Portable.zip"
if (-not (Test-Path -LiteralPath $payloadZip)) {
    throw "Missing installer payload: $payloadZip"
}

$installRoot = Join-Path $env:LOCALAPPDATA "Programs"
$installDir = Join-Path $installRoot "KnowpticsMeta"
$startMenuDir = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\晓微 (KnowpticsMeta)"
$desktopShortcut = Join-Path ([Environment]::GetFolderPath("Desktop")) "晓微 (KnowpticsMeta).lnk"
$appShortcut = Join-Path $startMenuDir "晓微 (KnowpticsMeta).lnk"
$uninstallShortcut = Join-Path $startMenuDir "卸载 晓微 (KnowpticsMeta).lnk"

$running = Get-Process -Name "Xiaowei" -ErrorAction SilentlyContinue
if ($running) {
    throw "Xiaowei is running. Please close it before installation."
}

New-Item -ItemType Directory -Force -Path $installRoot | Out-Null
if (Test-Path -LiteralPath $installDir) {
    Remove-Item -LiteralPath $installDir -Recurse -Force
}

$stagingDir = Join-Path $env:TEMP ("XiaoweiInstall_" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Force -Path $stagingDir | Out-Null
try {
    Expand-Archive -LiteralPath $payloadZip -DestinationPath $stagingDir -Force
    $expandedDir = Join-Path $stagingDir "Xiaowei"
    if (-not (Test-Path -LiteralPath $expandedDir)) {
        throw "Payload extraction failed: Xiaowei folder not found."
    }
    Copy-Item -LiteralPath $expandedDir -Destination $installRoot -Recurse -Force
}
finally {
    if (Test-Path -LiteralPath $stagingDir) {
        Remove-Item -LiteralPath $stagingDir -Recurse -Force
    }
}

$uninstallScript = @"
Set-StrictMode -Version Latest
\$ErrorActionPreference = 'Stop'
\$installDir = Join-Path \$env:LOCALAPPDATA 'Programs\KnowpticsMeta'
\$startMenuDir = Join-Path \$env:APPDATA 'Microsoft\Windows\Start Menu\Programs\晓微 (KnowpticsMeta)'
\$desktopShortcut = Join-Path ([Environment]::GetFolderPath('Desktop')) '晓微 (KnowpticsMeta).lnk'
\$appShortcut = Join-Path \$startMenuDir '晓微 (KnowpticsMeta).lnk'
\$uninstallShortcut = Join-Path \$startMenuDir '卸载 晓微 (KnowpticsMeta).lnk'
\$running = Get-Process -Name 'Xiaowei' -ErrorAction SilentlyContinue
if (\$running) {
    throw 'Xiaowei is running. Please close it before uninstall.'
}
if (Test-Path -LiteralPath \$desktopShortcut) { Remove-Item -LiteralPath \$desktopShortcut -Force }
if (Test-Path -LiteralPath \$appShortcut) { Remove-Item -LiteralPath \$appShortcut -Force }
if (Test-Path -LiteralPath \$uninstallShortcut) { Remove-Item -LiteralPath \$uninstallShortcut -Force }
if (Test-Path -LiteralPath \$startMenuDir) { Remove-Item -LiteralPath \$startMenuDir -Recurse -Force }
if (Test-Path -LiteralPath \$installDir) { Remove-Item -LiteralPath \$installDir -Recurse -Force }
"@
Set-Content -LiteralPath (Join-Path $installDir "uninstall_xiaowei.ps1") -Value $uninstallScript -Encoding UTF8

New-Item -ItemType Directory -Force -Path $startMenuDir | Out-Null
$shell = New-Object -ComObject WScript.Shell

$shortcut = $shell.CreateShortcut($desktopShortcut)
$shortcut.TargetPath = Join-Path $installDir "Xiaowei.exe"
$shortcut.WorkingDirectory = $installDir
$shortcut.IconLocation = Join-Path $installDir "Xiaowei.exe"
$shortcut.Save()

$shortcut = $shell.CreateShortcut($appShortcut)
$shortcut.TargetPath = Join-Path $installDir "Xiaowei.exe"
$shortcut.WorkingDirectory = $installDir
$shortcut.IconLocation = Join-Path $installDir "Xiaowei.exe"
$shortcut.Save()

$shortcut = $shell.CreateShortcut($uninstallShortcut)
$shortcut.TargetPath = (Get-Command powershell.exe).Source
$shortcut.Arguments = "-ExecutionPolicy Bypass -NoProfile -File `"$installDir\uninstall_xiaowei.ps1`""
$shortcut.WorkingDirectory = $installDir
$shortcut.IconLocation = Join-Path $installDir "Xiaowei.exe"
$shortcut.Save()

Start-Process -FilePath (Join-Path $installDir "Xiaowei.exe")
