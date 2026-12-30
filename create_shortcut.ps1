$ErrorActionPreference = 'Stop'

# ASCII-only on purpose: this file works in Windows PowerShell 5.1
# regardless of the active Windows system code page.
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$launcher = Join-Path $root 'START_GAME.bat'
$icon = Join-Path $root 'jdh-chess.ico'
$desktop = [Environment]::GetFolderPath('Desktop')
$shortcutPath = Join-Path $desktop 'JDH-Chess.lnk'

if (-not (Test-Path -LiteralPath $launcher -PathType Leaf)) {
    throw "START_GAME.bat was not found in: $root"
}

$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $env:ComSpec
$shortcut.Arguments = '/c ""' + $launcher + '""'
$shortcut.WorkingDirectory = $root
$shortcut.Description = 'JDH-Chess game launcher'
$shortcut.WindowStyle = 1

if (Test-Path -LiteralPath $icon -PathType Leaf) {
    $shortcut.IconLocation = $icon + ',0'
}

$shortcut.Save()
Write-Host ''
Write-Host 'JDH-Chess desktop shortcut created:' -ForegroundColor Green
Write-Host $shortcutPath
