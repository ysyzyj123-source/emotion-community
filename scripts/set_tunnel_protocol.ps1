param([ValidateSet('http2','auto')][string]$Protocol = 'http2')
$ErrorActionPreference = 'Stop'
$serviceName = 'cloudflared'
$key = 'HKLM:\SYSTEM\CurrentControlSet\Services\cloudflared'
$variable = 'TUNNEL_TRANSPORT_PROTOCOL'
$principal = [Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
if (!$principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Host 'Please right-click the CMD file and select Run as administrator.' -ForegroundColor Yellow
    exit 1
}

function Test-CloudflaredReady {
    $processIds = @(Get-Process -Name cloudflared -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Id)
    if (!$processIds.Count) { return $false }
    $ports = @(netstat.exe -ano | Select-String '127\.0\.0\.1:(\d+)\s+\S+\s+LISTENING\s+(\d+)' |
        ForEach-Object {
            if ([int]$_.Matches[0].Groups[2].Value -in $processIds) {
                [int]$_.Matches[0].Groups[1].Value
            }
        } | Select-Object -Unique)
    foreach ($port in $ports) {
        try {
            $r = Invoke-WebRequest -Uri "http://127.0.0.1:$port/ready" -UseBasicParsing -TimeoutSec 2
            if ($r.StatusCode -eq 200) {
                $metrics = (Invoke-WebRequest -Uri "http://127.0.0.1:$port/metrics" -UseBasicParsing -TimeoutSec 2).Content
                if ($metrics -match '(?m)^cloudflared_tunnel_ha_connections\s+(\d+)\s*$') {
                    Write-Host "Active Cloudflare connections: $($Matches[1])"
                }
                if ($Protocol -eq 'http2') {
                    $tcp = @(netstat.exe -ano | Select-String 'TCP\s+\S+\s+\S+:7844\s+ESTABLISHED\s+(\d+)' |
                        Where-Object {[int]$_.Matches[0].Groups[1].Value -in $processIds})
                    if (!$tcp.Count) { return $false }
                }
                return $true
            }
        } catch {}
    }
    return $false
}

function Write-ServiceEnvironment([string[]]$Values, [bool]$Exists) {
    if ($Exists) {
        New-ItemProperty -LiteralPath $key -Name Environment -PropertyType MultiString -Value $Values -Force | Out-Null
    } else {
        Remove-ItemProperty -LiteralPath $key -Name Environment -ErrorAction SilentlyContinue
    }
}

$service = Get-Service -Name $serviceName
$registry = Get-ItemProperty -LiteralPath $key
if ([string]$registry.ImagePath -match '(?i)--protocol(?:[=\s]+)') {
    throw 'The service already specifies a protocol on its command line. Review that configuration first.'
}
$hadEnvironment = $null -ne $registry.PSObject.Properties['Environment']
$previous = @()
if ($hadEnvironment) { $previous = @($registry.Environment) }
$next = @($previous | Where-Object {$_ -notmatch "(?i)^$variable="})
if ($Protocol -eq 'http2') { $next += "$variable=http2" }
try {
    Write-Host "Switching the Cloudflare service transport to $Protocol..."
    Write-ServiceEnvironment $next ($next.Count -gt 0)
    if ($service.Status -eq 'Stopped') { Start-Service -Name $serviceName }
    else { Restart-Service -Name $serviceName }
    $deadline = [DateTime]::UtcNow.AddSeconds(55)
    do {
        if (Test-CloudflaredReady) {
            Write-Host "Tunnel is connected using the requested configuration: $Protocol." -ForegroundColor Green
            Write-Host 'Now test empathia.top with the proxy disabled, preferably from a separate device.'
            exit 0
        }
        Start-Sleep -Seconds 2
    } until ([DateTime]::UtcNow -ge $deadline)
    throw 'The requested transport did not establish a verified tunnel connection.'
} catch {
    Write-Warning "Switch failed: $($_.Exception.Message)"
    Write-Host 'Restoring the original service environment and restarting Cloudflare...'
    Write-ServiceEnvironment $previous $hadEnvironment
    if ((Get-Service -Name $serviceName).Status -eq 'Stopped') { Start-Service -Name $serviceName }
    else { Restart-Service -Name $serviceName }
    exit 1
}
