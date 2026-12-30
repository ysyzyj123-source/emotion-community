param(
  [string]$BackendPython,
  [string]$ModelPython,
  [switch]$CheckOnly,
  [switch]$WithoutModels,
  [switch]$PublicWeb
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
. (Join-Path $PSScriptRoot 'deepseek_env.ps1')
if (!(Initialize-DeepSeekEnvironment (Join-Path $root 'backend\.env'))) {
  Write-Warning 'DeepSeek API key is missing; local models will be used without API review.'
}
if (!$BackendPython) { $BackendPython = Join-Path $root 'backend\.venv\Scripts\python.exe' }
if (!$ModelPython) {
  $registeredPython = Join-Path $root '.tmp\model-python.path'
  if (Test-Path -LiteralPath $registeredPython -PathType Leaf) {
    $candidate = (Get-Content -LiteralPath $registeredPython -Raw).Trim()
    if (Test-Path -LiteralPath $candidate -PathType Leaf) { $ModelPython = $candidate }
  }
  if (!$ModelPython) { $ModelPython = Join-Path $root 'ml\.venv\Scripts\python.exe' }
}

function Test-EmpathiaListener([int]$Port) {
  $socket = New-Object Net.Sockets.TcpClient
  try {
    $pending = $socket.BeginConnect('127.0.0.1', $Port, $null, $null)
    if (!$pending.AsyncWaitHandle.WaitOne(500)) { return $false }
    $socket.EndConnect($pending)
    return $true
  } catch { return $false } finally { $socket.Dispose() }
}
function Test-EmpathiaWebReady {
  try {
    $response = Invoke-RestMethod -Uri 'http://127.0.0.1:5173/api/health' -TimeoutSec 3
    return $response.status -eq 'ok'
  } catch { return $false }
}

function Test-ProjectRuntime($exe,$imports) {
  if (!(Test-Path -LiteralPath $exe)) { throw "Missing Python: $exe" }
  $imports | & $exe -B -
  if ($LASTEXITCODE) { throw "Check Python and installed requirements: $exe" }
}
$startedProcesses = [System.Collections.Generic.List[System.Diagnostics.Process]]::new()
Push-Location (Join-Path $root backend)
try {
  $webPort = if ($PublicWeb) { 8080 } else { 5173 }
  if ($PublicWeb) {
    & $BackendPython -B setup_web.py
    if ($LASTEXITCODE) { throw "Local Web credential setup failed." }
    foreach ($line in Get-Content -LiteralPath (Join-Path $root 'backend\.env.web.local') -Encoding UTF8) {
      if ($line -match '^(MYSQL_USER|MYSQL_PASSWORD|SECRET_KEY|JWT_SECRET_KEY)=([A-Za-z0-9_-]+)$') {
        [Environment]::SetEnvironmentVariable($Matches[1],$Matches[2],'Process')
      }
    }
    $env:FLASK_DEBUG = "0"
    $env:AUTO_CREATE_TABLES = "0"
  }
  Write-Host "Checking backend and database schema..."
  Test-ProjectRuntime $BackendPython 'from app import create_app,db; from config import Config; Config.AUTO_CREATE_TABLES=False; app=create_app(); ctx=app.app_context();ctx.push(); from sqlalchemy import inspect; s=inspect(db.engine); missing=[t.name for t in db.metadata.sorted_tables if not s.has_table(t.name) or set(t.columns.keys())-set(c["name"] for c in s.get_columns(t.name))]; print("missing schema:",missing);sys_exit=bool(missing);exit(sys_exit)'
  if ($PublicWeb -and !$CheckOnly) {
    & $BackendPython -B -c "import importlib.util,sys; sys.exit(0 if importlib.util.find_spec('waitress') else 1)"
    if ($LASTEXITCODE -ne 0) {
      Write-Host 'Installing the production web server (Waitress) from PyPI...'
      & $BackendPython -m pip install --retries 1 --timeout 15 -r (Join-Path $root 'backend\requirements-web.txt')
      if ($LASTEXITCODE -ne 0) { throw 'Could not install Waitress. Check Python/pip and your network connection.' }
    }
  }
  if (!$WithoutModels) {
    Write-Host 'Checking AI model dependencies without loading models...'
    Test-ProjectRuntime $ModelPython 'from importlib.util import find_spec; missing=[name for name in ("torch","gensim","jieba","faiss","rank_bm25","sentence_transformers","pymysql","flask") if find_spec(name) is None]; print("missing model dependencies:",missing); exit(bool(missing))'
  }
  $node = (Get-Command node.exe).Source
  if (!(Test-Path -LiteralPath "$root\frontend\node_modules\vite")) {throw 'Run npm ci in frontend'}
  if ($CheckOnly) {
    Write-Output 'Runtime checks passed'
    return
  }
  if ($PublicWeb) {
    Push-Location (Join-Path $root "frontend")
    try {
      # Launch Vite directly so desktop startup does not depend on .cmd resolution.
      if ((Get-Content package.json -Raw | ConvertFrom-Json).scripts.build -eq 'vite build') {
        & $node (Join-Path $PWD 'node_modules\vite\bin\vite.js') build
      } else {
        $npmCli = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'Empathia\node\npm\bin\npm-cli.js'
        if (!(Test-Path -LiteralPath $npmCli)) { throw 'Missing npm CLI for custom build.' }
        & $node $npmCli run build
      }
      if ($LASTEXITCODE -ne 0) { throw "Frontend production build failed." }
    } finally { Pop-Location }
  }
  $existingWebReady = !$PublicWeb -and (Test-EmpathiaWebReady)
  $logs = Join-Path $root '.tmp'
  New-Item -ItemType Directory -Force -Path $logs | Out-Null
  function Start-CommunityProcess($name,$exe,$arguments,$directory,[int]$port) {
    if (Test-EmpathiaListener $port) {
      Write-Host "$name already listening on port $port; reusing it pending readiness checks."
      return
    }
    Write-Host "Starting $name on port $port..."
    $process = Start-Process -FilePath $exe -ArgumentList $arguments -WorkingDirectory $directory -WindowStyle Hidden -PassThru -RedirectStandardOutput "$logs\$name.out.log" -RedirectStandardError "$logs\$name.err.log"
    $startedProcesses.Add($process)
    Write-Output "$name PID $($process.Id)"
    if ($port -in @(5051,5052,5053,5054)) {
      $modelDeadline = [DateTime]::UtcNow.AddSeconds(180)
      while (!(Test-EmpathiaListener $port)) {
        $process.Refresh()
        if ($process.HasExited) { throw "$name exited during startup. See $logs\$name.err.log" }
        if ([DateTime]::UtcNow -ge $modelDeadline) { throw "$name did not open port $port. See $logs\$name.err.log" }
        Start-Sleep -Seconds 1
      }
      Write-Host "$name is listening. Continuing to the next service..."
    }
  }
  if (!$WithoutModels) {
    $campusRelease = Join-Path $root 'ml/data/models/frozen_campus_20261221'
    $v7Release = Join-Path $root 'ml/data/models/frozen_v7_20261221'
    if ((Test-Path $campusRelease) -and (Test-Path $v7Release) -and $env:EMPATHIA_LEGACY_MODELS -ne '1') {
      & $ModelPython (Join-Path $root 'ml/campus/release.py') verify
      if ($LASTEXITCODE -ne 0) { throw 'Campus model integrity check failed' }
      & $ModelPython (Join-Path $root 'ml/sentiment/v7/live.py')
      if ($LASTEXITCODE -ne 0) { throw 'V7 model integrity check failed' }
      $env:EMPATHIA_CAMPUS_RELEASE = $campusRelease
      $env:SENTIMENT_CANDIDATE = 'v7'
      $env:TEXT2VEC_MODEL_PATH = Join-Path $campusRelease 'encoder'
    }
    $modelPorts = [ordered]@{sentiment=5051;topic=5052;reply=5053;search=5054}
    foreach ($part in $modelPorts.Keys) {
      Start-CommunityProcess $part $ModelPython "-u ../lazy_server.py $part" "$root\ml\$part" $modelPorts[$part]
    }
  }
  if ($PublicWeb) {
    Start-CommunityProcess public_web $BackendPython "-u public_web.py" "$root\backend" 8080
  } elseif (!$existingWebReady) {
    Start-CommunityProcess backend $BackendPython '-u -m flask --app run run --no-reload --port 5000' "$root\backend" 5000
    Start-CommunityProcess frontend $node 'node_modules/vite/bin/vite.js --host 127.0.0.1 --strictPort --port 5173' "$root\frontend" 5173
  }
  Write-Host "Waiting for the local Web and API services..."
  $deadline = [DateTime]::UtcNow.AddSeconds(45)
  while ([DateTime]::UtcNow -lt $deadline) {
    try {
      $health = Invoke-RestMethod -Uri "http://127.0.0.1:$webPort/api/health" -TimeoutSec 2
      if ($health.status -eq 'ok') {
        Write-Output "Web, API and MySQL ready at http://127.0.0.1:$webPort"
        return
      }
    } catch {
      Start-Sleep -Milliseconds 500
    }
  }
  throw "Web/API readiness check timed out. See $logs"
} catch {
  foreach ($process in $startedProcesses) {
    try {
      $process.Refresh()
      if (!$process.HasExited) { Stop-Process -InputObject $process -ErrorAction SilentlyContinue }
    } catch {}
  }
  throw
} finally {
  Pop-Location
}
