param(
  [string]$BackendPython,
  [string]$ModelPython,
  [switch]$CheckOnly,
  [switch]$WithoutModels
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
if (!$BackendPython) { $BackendPython = Join-Path $root 'backend\.venv\Scripts\python.exe' }
if (!$ModelPython) {
  $registeredPython = Join-Path $root '.tmp\model-python.path'
  if (Test-Path -LiteralPath $registeredPython -PathType Leaf) {
    $candidate = (Get-Content -LiteralPath $registeredPython -Raw).Trim()
    if (Test-Path -LiteralPath $candidate -PathType Leaf) { $ModelPython = $candidate }
  }
  if (!$ModelPython) { $ModelPython = Join-Path $root 'ml\.venv\Scripts\python.exe' }
}

function Test-ProjectRuntime($exe,$imports) {
  if (!(Test-Path -LiteralPath $exe)) { throw "Missing Python: $exe" }
  $imports | & $exe -B -
  if ($LASTEXITCODE) { throw "Check Python and installed requirements: $exe" }
}
Push-Location (Join-Path $root backend)
try {
  Test-ProjectRuntime $BackendPython 'from app import create_app,db; from config import Config; Config.AUTO_CREATE_TABLES=False; app=create_app(); ctx=app.app_context();ctx.push(); from sqlalchemy import inspect; s=inspect(db.engine); missing=[t.name for t in db.metadata.sorted_tables if not s.has_table(t.name) or set(t.columns.keys())-set(c["name"] for c in s.get_columns(t.name))]; print("missing schema:",missing);sys_exit=bool(missing);exit(sys_exit)'
  if (!$WithoutModels) {
    Test-ProjectRuntime $ModelPython 'import torch,gensim,jieba,faiss,rank_bm25,sentence_transformers,pymysql,flask'
  }
  $node = (Get-Command node.exe).Source
  if (!(Test-Path -LiteralPath "$root\frontend\node_modules\vite")) {throw 'Run npm ci in frontend'}
  if ($CheckOnly) {
    Write-Output 'Runtime checks passed'
    return
  }
  $ports = @(5000,5173)
  if (!$WithoutModels) { $ports += 5051..5054 }
  foreach ($port in $ports) {
    if (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue) {throw "Port in use: $port"}
  }
  $logs = Join-Path $root '.tmp'
  New-Item -ItemType Directory -Force -Path $logs | Out-Null
  function Start-CommunityProcess($name,$exe,$arguments,$directory) {
    $process = Start-Process -FilePath $exe -ArgumentList $arguments -WorkingDirectory $directory -WindowStyle Hidden -PassThru -RedirectStandardOutput "$logs\$name.out.log" -RedirectStandardError "$logs\$name.err.log"
    Write-Output "$name PID $($process.Id)"
  }
  if (!$WithoutModels) {
    foreach ($part in 'sentiment','topic','reply','search') {
      Start-CommunityProcess $part $ModelPython '-u server.py' "$root\ml\$part"
    }
  }
  Start-CommunityProcess backend $BackendPython '-u -m flask --app run run --no-reload --port 5000' "$root\backend"
  Start-CommunityProcess frontend $node 'node_modules/vite/bin/vite.js --host 127.0.0.1 --strictPort --port 5173' "$root\frontend"
  $deadline = [DateTime]::UtcNow.AddSeconds(45)
  while ([DateTime]::UtcNow -lt $deadline) {
    try {
      $health = Invoke-RestMethod -Uri 'http://127.0.0.1:5173/api/health' -TimeoutSec 2
      if ($health.status -eq 'ok') {
        Write-Output 'Web, API and MySQL ready at http://127.0.0.1:5173'
        return
      }
    } catch {
      Start-Sleep -Milliseconds 500
    }
  }
  throw "Web/API readiness check timed out. See $logs"
} finally {
  Pop-Location
}
