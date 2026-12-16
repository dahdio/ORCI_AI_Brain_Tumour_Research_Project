# =============================================================================
# AI-LATS Phase 1 — Local Windows Environment Verification Script
# Read-only hardware/service check + isolated Memurai Streams smoke test
# Usage: powershell -ExecutionPolicy Bypass -File .\AI-LATS\scripts\phase1\01_local_env_audit.ps1
# =============================================================================

$ErrorActionPreference = "Continue"

Write-Host "=== 1. HARDWARE & DISK AUDIT ===" -ForegroundColor Cyan
Get-CimInstance Win32_Processor | Select-Object Name, NumberOfCores, NumberOfLogicalProcessors | Format-Table -AutoSize
Get-CimInstance Win32_ComputerSystem | Select-Object @{Name="TotalRAM_GB";Expression={[math]::Round($_.TotalPhysicalMemory/1GB,2)}} | Format-Table -AutoSize
Get-CimInstance Win32_VideoController | Select-Object Name, DriverVersion | Format-Table -AutoSize
Get-PSDrive C, F | Select-Object Name,
    @{Name="UsedGB";Expression={[math]::Round($_.Used/1GB,2)}},
    @{Name="FreeGB";Expression={[math]::Round($_.Free/1GB,2)}} | Format-Table -AutoSize

Write-Host "=== 2. SERVICES & RUNTIMES ===" -ForegroundColor Cyan
Get-Service | Where-Object {$_.Name -match "memurai|postgres|redis"} | Select-Object Name, Status, DisplayName | Format-Table -AutoSize
$pgService = Get-CimInstance Win32_Service -Filter "Name='postgresql-x64-19'"
if ($pgService) { Write-Host "PostgreSQL 19 Service Cmd: $($pgService.PathName)" }
& "C:\Program Files\PostgreSQL\19\bin\psql.exe" --version
& "C:\Program Files\Memurai\memurai.exe" --version
python --version
py -0
node --version
pnpm --version

Write-Host "=== 3. MEMURAI READ/WRITE & REDIS STREAMS TEST ===" -ForegroundColor Cyan
$cli = "C:\Program Files\Memurai\memurai-cli.exe"
if (Test-Path $cli) {
    $streamKey = "ailats:phase1:verify_stream"
    & $cli PING
    & $cli SET ailats:phase1:verify_key "AI-LATS-Connected"
    & $cli GET ailats:phase1:verify_key
    & $cli DEL ailats:phase1:verify_key
    & $cli DEL $streamKey | Out-Null

    $msgId = & $cli XADD $streamKey * job_id "phase1-test-001" status "queued"
    Write-Host "XADD returned ID: $msgId"
    & $cli XGROUP CREATE $streamKey ailats-workers 0 MKSTREAM
    & $cli XREADGROUP GROUP ailats-workers worker-1 COUNT 1 STREAMS $streamKey ">"
    & $cli XPENDING $streamKey ailats-workers
    & $cli XACK $streamKey ailats-workers $msgId
    & $cli XAUTOCLAIM $streamKey ailats-workers worker-1 60000 0-0 COUNT 1
    & $cli DEL $streamKey | Out-Null
    Write-Host "Memurai Streams verification complete and cleaned up." -ForegroundColor Green
} else {
    Write-Warning "memurai-cli.exe not found at $cli"
}
