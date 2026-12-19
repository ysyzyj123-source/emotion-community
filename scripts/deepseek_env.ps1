function Initialize-DeepSeekEnvironment {
    param([Parameter(Mandatory)][string]$EnvFile)

    # Preserve an explicitly supplied process key. The backend and model
    # subprocesses all inherit the same value from the launcher.
    if (![string]::IsNullOrWhiteSpace($env:DEEPSEEK_API_KEY)) { return $true }

    if (Test-Path -LiteralPath $EnvFile -PathType Leaf) {
        foreach ($line in Get-Content -LiteralPath $EnvFile -Encoding UTF8) {
            if ($line -match '^\s*(?:export\s+)?DEEPSEEK_API_KEY\s*=\s*(.*?)\s*$') {
                $value = $Matches[1].Trim()
                if ($value -match '^"([^"]*)"\s*(?:#.*)?$' -or $value -match "^'([^']*)'\s*(?:#.*)?$") {
                    $value = $Matches[1]
                } else {
                    $value = ($value -replace '\s+#.*$', '').Trim()
                }
                $env:DEEPSEEK_API_KEY = $value
            }
        }
    }
    return ![string]::IsNullOrWhiteSpace($env:DEEPSEEK_API_KEY)
}
