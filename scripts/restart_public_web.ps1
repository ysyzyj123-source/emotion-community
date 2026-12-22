$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
try {
    $listenerIds = @(netstat.exe -ano | Select-String '127\.0\.0\.1:8080\s+\S+\s+LISTENING\s+(\d+)' |
        ForEach-Object {[int]$_.Matches[0].Groups[1].Value} | Select-Object -Unique)
    if ($listenerIds.Count -gt 0) {
        if ($listenerIds.Count -ne 1) { throw 'Cannot uniquely identify the website service.' }
        $page = Invoke-WebRequest -Uri 'http://127.0.0.1:8080/' -UseBasicParsing -TimeoutSec 5
        $health = Invoke-RestMethod -Uri 'http://127.0.0.1:8080/api/health' -TimeoutSec 5
        if ($health.status -ne 'ok' -or $page.Content -notmatch '<title>Empathia') { throw 'Unexpected website on port 8080.' }
        $expected = @(Join-Path $root 'backend\.venv\Scripts\python.exe')
        $modelPath = Join-Path $root '.tmp\model-python.path'
        if (Test-Path -LiteralPath $modelPath) { $expected += (Get-Content -LiteralPath $modelPath -Raw -Encoding UTF8).Trim() }
        $web = Get-Process -Id $listenerIds[0]
        # Python 3.13 venv launchers re-exec the base interpreter as a child;
        # the listener can therefore report the base python path. Accept it only
        # when its command line proves it is this project's public_web process.
        $webCmd = (Get-CimInstance Win32_Process -Filter "ProcessId=$($web.Id)" -ErrorAction SilentlyContinue).CommandLine
        $venvPython = Join-Path $root 'backend\.venv\Scripts\python.exe'
        $isVenvChild = $webCmd -and ($webCmd -like "*$venvPython*") -and ($webCmd -like '*public_web.py*')
        if ($web.Path -notin $expected -and -not $isVenvChild) { throw 'Unexpected process executable; refusing to stop it.' }
        Write-Host 'Restarting the Empathia website (AI models will be reused)...'
        Stop-Process -InputObject $web -ErrorAction Stop
        if (!$web.WaitForExit(10000)) { throw 'Previous website did not exit.' }
    }
    & (Join-Path $PSScriptRoot 'launch_desktop.ps1') -PublicWeb
} catch {
    Write-Host "Website restart failed: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
