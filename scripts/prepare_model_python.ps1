param(
    [Parameter(Mandatory)][string]$Archive
)
$ErrorActionPreference = 'Stop'
$project = Split-Path $PSScriptRoot -Parent
$archivePath = (Resolve-Path -LiteralPath $Archive).Path
$runtime = Join-Path $project ('.tmp\model-python-' + [guid]::NewGuid().ToString('N'))
$packages = Join-Path $project 'ml\.venv\Lib\site-packages'
if (!(Test-Path -LiteralPath $packages -PathType Container)) {
    throw "Existing model packages missing: $packages"
}

Expand-Archive -LiteralPath $archivePath -DestinationPath $runtime
$python = Join-Path $runtime 'python.exe'
$pathConfig = Join-Path $runtime 'python313._pth'
foreach ($file in @($python, $pathConfig, (Join-Path $runtime 'python313.zip'))) {
    if (!(Test-Path -LiteralPath $file -PathType Leaf)) {
        throw 'Use the Windows x64 Python 3.13 embeddable ZIP from python.org.'
    }
}

# Keep normal script-directory imports and use the existing local dependencies.
$lib = Join-Path $runtime 'Lib'
New-Item -ItemType Directory -Path $lib | Out-Null
New-Item -ItemType Junction -Path (Join-Path $lib 'site-packages') -Target $packages | Out-Null
Rename-Item -LiteralPath $pathConfig -NewName 'python313._pth.backup'
& $python -B -X utf8 -c 'import sys, struct; assert sys.version_info[:2] == (3,13) and struct.calcsize("P") == 8; import torch, gensim, faiss, jieba, rank_bm25, sentence_transformers, pymysql, flask; print("PyTorch",torch.__version__,"CUDA",torch.cuda.is_available())'
if ($LASTEXITCODE -ne 0) {
    throw "Model runtime validation failed. Inspect the import error above. Runtime: $runtime"
}

Set-Content -LiteralPath (Join-Path $project '.tmp\model-python.path') -Value $python -Encoding utf8NoBOM
Write-Output "ModelPython: $python"
Write-Output "Run scripts/start_local.ps1 with -ModelPython pointing to this executable."
