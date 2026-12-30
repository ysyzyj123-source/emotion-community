param([switch]$NoBrowser)
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
$env:Path="$root\.tmp;$env:LOCALAPPDATA\Empathia\node;$env:Path"
$env:HF_HUB_OFFLINE='1'
$env:ML_SERVICE_HOST='127.0.0.1'
$env:AUTO_CREATE_TABLES='0'
$env:FLASK_DEBUG='0'
$env:PYTHONUTF8='1'
foreach($line in Get-Content -LiteralPath "$root\backend\.env.web.local" -Encoding UTF8){
 if($line -match '^(MYSQL_USER|MYSQL_PASSWORD|SECRET_KEY|JWT_SECRET_KEY)=([A-Za-z0-9_-]+)$'){
  [Environment]::SetEnvironmentVariable($Matches[1],$Matches[2],'Process')
 }
}
$lock = New-Object Threading.Mutex($false, 'Local\EmpathiaDesktopStartV2')
try {
    try { $owned = $lock.WaitOne(0) } catch [Threading.AbandonedMutexException] { $owned = $true }
    if (!$owned) { Write-Host 'Empathia is already starting.'; return }
    $launcher = Join-Path $root 'scripts\launch_desktop.ps1'
    $shell = (Get-Process -Id $PID).Path
    & $shell -NoProfile -File $launcher -NoBrowser
    if ($LASTEXITCODE) { throw 'Local startup failed.' }
    & $shell -NoProfile -File $launcher -PublicWeb -NoBrowser
    if ($LASTEXITCODE) { throw 'Public startup failed.' }
    if ((Get-Service Cloudflared).Status -ne 'Running') {
        Start-Service Cloudflared
    }
    if (!$NoBrowser) { Start-Process 'http://127.0.0.1:5173' }
    $health = Invoke-RestMethod 'https://empathia.top/api/health' -TimeoutSec 12 -MaximumRetryCount 2 -RetryIntervalSec 2
    if ($health.status -ne 'ok') { throw 'Public health check failed.' }
    Write-Host 'Ready: http://127.0.0.1:5173 and https://empathia.top'
} catch {
    Write-Warning $_.Exception.Message
    if ($owned) { $lock.ReleaseMutex(); $owned = $false }
    if (!$NoBrowser) { Read-Host 'Press Enter to close' }
    exit 1
} finally {
    if ($owned) { $lock.ReleaseMutex() }
    $lock.Dispose()
}
