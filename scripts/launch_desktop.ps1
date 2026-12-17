param([switch]$NoBrowser, [switch]$NoElevation)

$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$address = 'http://127.0.0.1:5173'
$logs = Join-Path $root '.tmp'

function Test-LocalPort([int]$Port) {
    $socket = New-Object Net.Sockets.TcpClient
    try {
        $pending = $socket.BeginConnect('127.0.0.1', $Port, $null, $null)
        if (!$pending.AsyncWaitHandle.WaitOne(500)) { return $false }
        $socket.EndConnect($pending)
        return $true
    } catch {
        return $false
    } finally {
        $socket.Dispose()
    }
}

function Ensure-Database($Python) {
    $settings = & $Python -B -c 'from config import Config; import json; print(json.dumps([Config.MYSQL_HOST, Config.MYSQL_PORT]))'
    if ($LASTEXITCODE) { throw 'Cannot read MySQL configuration. Check backend\.env.' }
    $dbHost, $dbPort = ConvertFrom-Json -InputObject ($settings -join "`n")
    if ($dbHost -notin @('localhost', '127.0.0.1', '::1') -or (Test-LocalPort $dbPort)) { return }

    $service = Get-Service -Name MySQL -ErrorAction SilentlyContinue
    if (!$service) { throw "MySQL is unavailable on port $dbPort and the MySQL Windows service was not found." }
    if ($service.Status -eq 'Stopped') {
        Write-Host 'Starting the MySQL Windows service...'
        try {
            Start-Service -InputObject $service -ErrorAction Stop
        } catch {
            if ($NoElevation) { throw 'MySQL is stopped and this account cannot start the service.' }
            Write-Host 'Approve the Windows prompt to start MySQL.'
            $start = Start-Process -FilePath "$env:SystemRoot\System32\sc.exe" -ArgumentList 'start', 'MySQL' -Verb RunAs -Wait -PassThru
            if ($start.ExitCode -ne 0 -and $start.ExitCode -ne 1056) {
                throw "Windows could not start MySQL (service error $($start.ExitCode))."
            }
        }
    }
    $deadline = [DateTime]::UtcNow.AddSeconds(25)
    while (!(Test-LocalPort $dbPort)) {
        if ([DateTime]::UtcNow -ge $deadline) { throw "MySQL did not open port $dbPort." }
        Start-Sleep -Milliseconds 400
    }
}

try {
    Set-Location -LiteralPath $root
    Write-Host 'Starting Empathia...'
    $env:PYTHONUTF8 = '1'
    $env:SENTIMENT_CANDIDATE = ''
    $env:REPLY_CANDIDATE = ''
    $env:SEARCH_RANKER = 'hybrid'
    $env:DEEPSEEK_API_KEY = ''
    $env:NO_PROXY = (@($env:NO_PROXY, '127.0.0.1', 'localhost') | Where-Object { $_ }) -join ','
    $cache = Join-Path $root 'ml\data\models\hf_cache'
    $snapshots = Join-Path $cache 'models--shibing624--text2vec-base-chinese\snapshots'
    $snapshot = Get-ChildItem -LiteralPath $snapshots -Directory -ErrorAction SilentlyContinue |
        Where-Object {
            (Test-Path -LiteralPath (Join-Path $_.FullName 'config.json')) -and
            (Test-Path -LiteralPath (Join-Path $_.FullName 'model.safetensors'))
        } | Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if ($snapshot) {
        $env:HF_HUB_CACHE = $cache
        $env:HF_HUB_OFFLINE = '1'
        $env:TEXT2VEC_MODEL_PATH = $snapshot.FullName
    }

    $backend = Join-Path $root 'backend\.venv\Scripts\python.exe'
    $model = Join-Path $root 'ml\.venv\Scripts\python.exe'
    $registration = Join-Path $logs 'model-python.path'
    if (Test-Path -LiteralPath $registration) {
        $registered = (Get-Content -LiteralPath $registration -Raw -Encoding UTF8).Trim()
        if (Test-Path -LiteralPath $registered -PathType Leaf) { $model = $registered }
    }
    if (Test-Path -LiteralPath $backend) {
        $probe = Start-Process -FilePath $backend -ArgumentList '-B -c "import flask_sqlalchemy"' -Wait -PassThru -WindowStyle Hidden
    }
    if (!$probe -or $probe.ExitCode -ne 0) {
        $backend = $model
        $packages = Join-Path $root 'backend\.venv\Lib\site-packages'
        $env:PYTHONPATH = (@($packages, $env:PYTHONPATH) | Where-Object { $_ }) -join ';'
    }

    if (!(Get-Command node.exe -ErrorAction SilentlyContinue)) {
        $drive = [IO.Path]::GetPathRoot($root)
        if (Test-Path -LiteralPath (Join-Path $drive 'node.exe')) {
            $env:Path = "$drive;$env:Path"
        } else {
            throw 'Node.js was not found. Install Node.js and reopen the launcher.'
        }
    }

    if (!(Test-LocalPort 5173)) {
        Push-Location (Join-Path $root 'backend')
        try { Ensure-Database $backend } finally { Pop-Location }
        & (Join-Path $PSScriptRoot 'start_local.ps1') -BackendPython $backend -ModelPython $model
    }
    $health = Invoke-RestMethod -Uri "$address/api/health" -TimeoutSec 5
    if ($health.status -ne 'ok') { throw 'The local web service did not pass the Empathia health check.' }

    Write-Host 'Checking the four model services...'
    $check = Join-Path $PSScriptRoot 'check_model_services.py'
    $deadline = [DateTime]::UtcNow.AddSeconds(90)
    $ready = $false
    do {
        $result = & $model -B $check --timeout 5 --frozen
        $ready = $LASTEXITCODE -eq 0
        if (!$ready) { Start-Sleep -Seconds 2 }
    } until ($ready -or [DateTime]::UtcNow -ge $deadline)
    if (!$ready) {
        $result | Write-Host
        throw 'A model service did not become ready.'
    }

    Write-Host "Empathia is ready at $address"
    if (!$NoBrowser) { Start-Process $address }
    exit 0
} catch {
    Write-Host "Empathia could not start. $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "Service logs: $logs"
    exit 1
}
