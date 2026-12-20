param([switch]$Preview, [switch]$NoElevation)

$ErrorActionPreference = 'Stop'
$root = [IO.Path]::GetFullPath((Split-Path $PSScriptRoot -Parent))
$pythonPaths = @(
    (Join-Path $root 'backend\.venv\Scripts\python.exe'),
    (Join-Path $root 'ml\.venv\Scripts\python.exe')
)
$runtimeFile = Join-Path $root '.tmp\model-python.path'
if (Test-Path -LiteralPath $runtimeFile -PathType Leaf) {
    $runtime = [IO.Path]::GetFullPath((Get-Content -LiteralPath $runtimeFile -Raw -Encoding UTF8).Trim())
    if ($runtime.StartsWith((Join-Path $root '.tmp\'), [StringComparison]::OrdinalIgnoreCase) -and
        [IO.Path]::GetFileName($runtime) -eq 'python.exe') { $pythonPaths += $runtime }
}

function Get-ListenerIds([int]$Port) {
    @(netstat.exe -ano -p TCP | Select-String "^\s*TCP\s+127\.0\.0\.1:$Port\s+\S+\s+LISTENING\s+(\d+)\s*$" |
        ForEach-Object { [int]$_.Matches[0].Groups[1].Value } | Sort-Object -Unique)
}

function Test-FrontendProcess($Process) {
    # Never terminate an arbitrary Node.js process just because it uses 5173.
    if ($Process.ProcessName -ne 'node') { return $false }
    try {
        $cmd = (Get-CimInstance Win32_Process -Filter "ProcessId=$($Process.Id)" -ErrorAction Stop).CommandLine
        if ($cmd -notmatch 'node_modules[\\/]vite[\\/]bin[\\/]vite\.js\s+--host\s+127\.0\.0\.1\s+--strictPort\s+--port\s+5173') { return $false }
        $page = Invoke-WebRequest 'http://127.0.0.1:5173/' -UseBasicParsing -TimeoutSec 3
        return ($page.Content -match '<title>Empathia' -and $page.Content -match '/src/main\.jsx')
    } catch { return $false }
}

try {
    $ports = [ordered]@{ frontend=5173; public_web=8080; backend=5000; sentiment=5051; topic=5052; reply=5053; search=5054 }
    $targets = @()
    $skipped = @()
    foreach ($label in $ports.Keys) {
        $port = $ports[$label]
        $ids = @(Get-ListenerIds $port)
        if (!$ids.Count) { continue }
        if ($ids.Count -ne 1) { $skipped += "$label ($port): ambiguous listener"; continue }
        $process = Get-Process -Id $ids[0] -ErrorAction SilentlyContinue
        if (!$process) { continue }
        if ($port -eq 5173) { $verified = Test-FrontendProcess $process }
        else { $verified = ($process.Path -in $pythonPaths) }
        if (!$verified) { $skipped += "$label ($port): unverified executable, PID $($process.Id)"; continue }
        $targets += [pscustomobject]@{Label=$label;Port=$port;Id=$process.Id;Started=$process.StartTime;Path=$process.Path;Commit=$process.PrivateMemorySize64}
    }

    foreach ($target in $targets) {
        Write-Host ('{0,-12} PID {1,-7} port {2} commit {3:F2} GiB' -f $target.Label,$target.Id,$target.Port,($target.Commit/1GB))
    }
    foreach ($message in $skipped) { Write-Warning $message }
    $total = ($targets | Measure-Object -Property Commit -Sum).Sum
    Write-Host ('Identified private committed memory: {0:F2} GiB' -f ($total/1GB))
    if ($Preview) { Write-Host 'Preview only. No processes were stopped.'; exit 0 }

    if ($targets.Count) {
        $principal = [Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
        if (!$NoElevation -and !$principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
            # User-initiated shortcut: approve Windows UAC before stopping services.
            Write-Host 'Approve the Windows administrator prompt to stop Empathia.'
            $elevated = Start-Process -FilePath "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" `
                -ArgumentList '-NoLogo','-NoProfile','-ExecutionPolicy','Bypass','-File',('"'+$PSCommandPath+'"') `
                -Verb RunAs -WindowStyle Hidden -Wait -PassThru
            if ($elevated.ExitCode -eq 0) { Write-Host 'Empathia stopped.' -ForegroundColor Green }
            else { Write-Warning 'Some services may remain active. Run the shortcut as administrator for details.' }
            exit $elevated.ExitCode
        }
    }

    $failed = @()
    foreach ($target in $targets) {
        try {
            $process = Get-Process -Id $target.Id -ErrorAction SilentlyContinue
            if (!$process) { continue }
            # Reverify identity to avoid acting on a recycled process ID.
            if ($process.StartTime -ne $target.Started -or $process.Path -ne $target.Path -or
                $target.Id -notin @(Get-ListenerIds $target.Port)) { throw 'Process identity changed' }
            Stop-Process -InputObject $process -ErrorAction Stop
            if (!$process.WaitForExit(10000)) { throw 'Process did not exit' }
            Write-Host "Stopped $($target.Label)" -ForegroundColor Green
        } catch { $failed += "$($target.Label): $($_.Exception.Message)" }
    }
    foreach ($message in $failed) { Write-Warning $message }
    if ($skipped.Count -or $failed.Count) {
        Write-Host 'Some processes were not stopped. If access was denied, run as administrator.' -ForegroundColor Yellow
        exit 1
    }
    Write-Host 'Empathia stopped. MySQL, Redis, Cloudflare and unrelated applications were left running.' -ForegroundColor Green
    exit 0
} catch {
    Write-Host "Stop failed: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
