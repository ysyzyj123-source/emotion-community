param([switch]$Preview)
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
$spec=@{8080='-u public_web.py';5173='node_modules/vite/bin/vite.js --host 127.0.0.1 --strictPort --port 5173';5000='-u -m flask --app run run --no-reload --port 5000';5051='-u ../lazy_server.py sentiment';5052='-u ../lazy_server.py topic';5053='-u ../lazy_server.py reply';5054='-u ../lazy_server.py search'}
$procs=@{}
foreach($p in Get-CimInstance Win32_Process){$procs[[int]$p.ProcessId]=$p}
foreach($l in Get-NetTCPConnection -LocalAddress 127.0.0.1 -State Listen|Where-Object {$spec.ContainsKey([int]$_.LocalPort)}){
 $port=[int]$l.LocalPort
 $child=$procs[[int]$l.OwningProcess]
 if(!$child.CommandLine -or !$child.CommandLine.EndsWith($spec[$port])){continue}
 if($port -eq 5173){
  if($child.ExecutablePath -ne "$root\.tmp\node.exe"){continue}
 }else{
  $folder=if($port -in 5000,8080){'backend'}else{'ml'}
  $parent=$procs[[int]$child.ParentProcessId]
  if($child.Name -ne 'python.exe' -or $parent.ExecutablePath -ne "$root\$folder\.venv\Scripts\python.exe" -or !$parent.CommandLine.EndsWith($spec[$port])){continue}
 }
 $targets=@($child)
 foreach($proc in $procs.Values){
  if($proc.ParentProcessId -eq $child.ProcessId -and $proc.ExecutablePath -eq $child.ExecutablePath -and $proc.CommandLine -like '*multiprocessing.spawn*--multiprocessing-fork*'){$targets+=$proc}
 }
 foreach($t in $targets){
  $current=Get-CimInstance Win32_Process -Filter "ProcessId=$($t.ProcessId)"
  if($current -and $t.CreationDate -eq $current.CreationDate -and $t.CommandLine -eq $current.CommandLine){
   Write-Output "$port Empathia $($t.ProcessId)"
   if(!$Preview){Stop-Process -Id $t.ProcessId -ErrorAction SilentlyContinue}
  }
 }
}
