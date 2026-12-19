$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$shortcutName = 'Empathia ' + [char]0x516c + [char]0x7f51 + [char]0x542f + [char]0x52a8 + '.lnk'
$source = Join-Path $root $shortcutName
$desktop = [Environment]::GetFolderPath('DesktopDirectory')
$destination = Join-Path $desktop $shortcutName
if (!(Test-Path -LiteralPath $source -PathType Leaf)) {
    throw "Cannot find the prepared shortcut: $source"
}
if (Test-Path -LiteralPath $destination) {
    $check = (New-Object -ComObject WScript.Shell).CreateShortcut($destination)
    if ($check.TargetPath -eq (Join-Path $root 'Start-Empathia-Web.cmd')) {
        Write-Host 'The Empathia desktop shortcut already exists.'
        exit 0
    }
    throw 'A shortcut with the same name already exists. It was not overwritten.'
}
Copy-Item -LiteralPath $source -Destination $destination
if (!(Test-Path -LiteralPath $destination -PathType Leaf)) {
    throw 'Desktop shortcut was not created.'
}
Write-Host 'Empathia desktop shortcut created successfully.'
