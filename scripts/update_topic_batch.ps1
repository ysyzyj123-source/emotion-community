param(
  [Parameter(Mandatory)][string]$Inbox,
  [Parameter(Mandatory)][string]$Holdout,
  [string]$ModelPython,
  [string]$Base
)
$ErrorActionPreference = 'Stop'
$project = Split-Path $PSScriptRoot -Parent
if (!$ModelPython) { $ModelPython = Join-Path $project 'ml\.venv\Scripts\python.exe' }
$inboxPath = (Resolve-Path -LiteralPath $Inbox).Path
$holdoutPath = (Resolve-Path -LiteralPath $Holdout).Path
$updateScript = Join-Path $project 'ml\topic\update_lda.py'
$updateArgs = @($updateScript, $inboxPath, '--holdout', $holdoutPath)
if ($Base) { $updateArgs += @('--base', (Resolve-Path -LiteralPath $Base).Path) }

# A scheduled run and a manual run share the lock.
$lock = $null
try {
  $lockPath = Join-Path $project 'ml\data\models\.topic-update.lock'
  $lock = [IO.File]::Open($lockPath, 'OpenOrCreate', 'ReadWrite', 'None')
  & $ModelPython -B -X utf8 @updateArgs
  if ($LASTEXITCODE -ne 0) { throw "LDA update failed with exit code $LASTEXITCODE" }
} finally {
  if ($lock) { $lock.Dispose() }
}
