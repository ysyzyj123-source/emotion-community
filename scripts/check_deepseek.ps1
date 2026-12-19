param([ValidateRange(1,120)][int]$TimeoutSec = 30)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
. (Join-Path $PSScriptRoot 'deepseek_env.ps1')
if (!(Initialize-DeepSeekEnvironment (Join-Path $root 'backend\.env'))) {
    Write-Output 'DeepSeek: NOT CONFIGURED (DEEPSEEK_API_KEY is missing).'
    exit 2
}

# A small, synthetic request tests authentication, billing, availability and
# generation without sending any real community content or printing secrets.
$payload = @{
    model = 'deepseek-flash'
    thinking = @{type = 'disabled'}
    messages = @(@{role = 'user'; content = 'Reply with OK.'})
    max_tokens = 8
    temperature = 0
    stream = $false
} | ConvertTo-Json -Depth 5 -Compress
$timer = [Diagnostics.Stopwatch]::StartNew()
try {
    $response = Invoke-RestMethod -Uri 'https://api.deepseek.com/chat/completions' `
        -Method Post -Headers @{Authorization = "Bearer $env:DEEPSEEK_API_KEY"} `
        -ContentType 'application/json' -Body $payload -TimeoutSec $TimeoutSec
    if (!$response.choices -or [string]::IsNullOrWhiteSpace($response.choices[0].message.content)) {
        Write-Output 'DeepSeek: FAILED (no completion content).'
        exit 1
    }
    Write-Output "DeepSeek: CONNECTED (deepseek-flash, HTTP 200, completion received, $($timer.ElapsedMilliseconds) ms)."
    exit 0
} catch {
    if ($_.Exception.Response) {
        $status = [int]$_.Exception.Response.StatusCode
        $reason = switch ($status) {
            401 { 'invalid API key' }
            402 { 'insufficient balance' }
            403 { 'access denied' }
            429 { 'rate limited' }
            default { 'API request rejected' }
        }
        Write-Output "DeepSeek: FAILED (HTTP $status, $reason)."
    } else {
        Write-Output 'DeepSeek: FAILED (network, TLS or timeout error).'
    }
    exit 1
}
