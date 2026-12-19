param([switch]$ProjectOnly)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$name = 'Empathia ' + [char]0x4e00 + [char]0x952e + [char]0x5173 + [char]0x95ed + '.lnk'
$target = Join-Path $root 'Stop-Empathia.cmd'
$folder = if ($ProjectOnly) { $root } else { [Environment]::GetFolderPath('DesktopDirectory') }
$path = Join-Path $folder $name
$shell = New-Object -ComObject WScript.Shell
if (Test-Path -LiteralPath $path) {
    $existing = $shell.CreateShortcut($path)
    if ($existing.TargetPath -ne $target) { throw 'Different shortcut with the same name exists. Not overwritten.' }
    Write-Host 'Empathia stop shortcut already exists.'
    exit 0
}
$shortcut = $shell.CreateShortcut($path)
$shortcut.TargetPath = $target
$shortcut.WorkingDirectory = $root
$shortcut.Description = 'Stop Empathia web and AI services; do not stop MySQL or other apps.'
$shortcut.IconLocation = "$env:SystemRoot\System32\shell32.dll,27"
$shortcut.Save()
if (!(Test-Path -LiteralPath $path -PathType Leaf)) { throw 'Desktop shortcut was not created.' }
Write-Host "Empathia stop shortcut created: $path"
