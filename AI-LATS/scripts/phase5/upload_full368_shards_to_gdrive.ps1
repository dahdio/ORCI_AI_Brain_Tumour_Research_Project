# Upload physically isolated 368-patient CV294 & TEST74_LOCKED .tar shards and manifests to Google Drive
# Automatically retries on shared Google Drive API 1-minute quota bursts (HTTP 403 rateLimitExceeded)
# and skips any file already present on Drive by exact filename.

$ErrorActionPreference = "Continue"
$NNUNET_FOLDER_ID = "1TD4ZO_Bp2Yzfak8TCI4JXux4LeBkLQv6"
$MANIFEST_OUT = "F:\ailats_data\manifests\full368_staging\gdrive_full368_upload_manifest.json"

function Invoke-GDriveRetry {
    param([string[]]$GArgs, [int]$MaxAttempts = 12)
    for ($i = 1; $i -le $MaxAttempts; $i++) {
        $out = & gdrive @GArgs 2>&1 | Out-String
        if ($LASTEXITCODE -eq 0) { return $out }
        if ($out -match "RATE_LIMIT_EXCEEDED|rateLimitExceeded|502|503|unexpected EOF") {
            Write-Host "[Retry $i/$MaxAttempts] Transient Drive quota/network limit; waiting 25s..."
            Start-Sleep -Seconds 25
            continue
        }
        throw "gdrive failed: $out"
    }
    throw "gdrive exhausted $MaxAttempts retries for: $($GArgs -join ' ')"
}

function Ensure-DriveFolder {
    param([string]$ParentId, [string]$FolderName)
    $ls = Invoke-GDriveRetry -GArgs @("readonly", "ls", $ParentId)
    foreach ($line in ($ls -split "`r?`n")) {
        if ($line -match "^([A-Za-z0-9_-]{20,})\s+$([regex]::Escape($FolderName))\s+folder") {
            Write-Host "[EXISTS] Drive folder $FolderName -> $($Matches[1])"
            return $Matches[1]
        }
    }
    $mk = Invoke-GDriveRetry -GArgs @("mutate", "mkdir", $FolderName, "--parent", $ParentId)
    if ($mk -match "([A-Za-z0-9_-]{25,})") {
        Write-Host "[CREATED] Drive folder $FolderName -> $($Matches[1])"
        return $Matches[1]
    }
    throw "Could not parse folder ID from mkdir output: $mk"
}

function Upload-IfMissing {
    param([string]$LocalPath, [string]$ParentId, [string]$StorageKey, [hashtable]$ExistingMap, [hashtable]$IdMap)
    $fname = Split-Path $LocalPath -Leaf
    if ($ExistingMap.ContainsKey($fname)) {
        $IdMap[$StorageKey] = $ExistingMap[$fname]
        Write-Host "[SKIP ALREADY ON DRIVE] $fname -> $($ExistingMap[$fname])"
        return
    }
    Write-Host "[UPLOADING] $fname ($([math]::Round((Get-Item $LocalPath).Length / 1MB, 1)) MB)..."
    $res = Invoke-GDriveRetry -GArgs @("mutate", "upload", $LocalPath, "--parent", $ParentId)
    if ($res -match "([A-Za-z0-9_-]{25,})") {
        $fid = $Matches[1]
        $IdMap[$StorageKey] = $fid
        Write-Host "  [UPLOADED] $fname -> $fid"
    } else {
        Write-Host "  [UPLOADED OK, re-listing ID] $res"
    }
    Start-Sleep -Seconds 5
}

$cvFolderId = Ensure-DriveFolder -ParentId $NNUNET_FOLDER_ID -FolderName "datasets_cv294"
Start-Sleep -Seconds 3
$testFolderId = Ensure-DriveFolder -ParentId $NNUNET_FOLDER_ID -FolderName "held_out_test74_LOCKED"
Start-Sleep -Seconds 3

function Get-ExistingFilesMap {
    param([string]$FolderId)
    $map = @{}
    $ls = Invoke-GDriveRetry -GArgs @("readonly", "ls", $FolderId)
    foreach ($line in ($ls -split "`r?`n")) {
        if ($line -match "^([A-Za-z0-9_-]{20,})\s+(\S+)") {
            $map[$Matches[2]] = $Matches[1]
        }
    }
    return $map
}

$cvExisting = Get-ExistingFilesMap -FolderId $cvFolderId
Start-Sleep -Seconds 3
$testExisting = Get-ExistingFilesMap -FolderId $testFolderId

$idMap = @{}
$cvDir = "F:\ailats_data\nnunet\datasets_cv294"
foreach ($f in (Get-ChildItem $cvDir -File | Sort-Object Name)) {
    Upload-IfMissing -LocalPath $f.FullName -ParentId $cvFolderId -StorageKey "AI-LATS/nnunet/datasets_cv294/$($f.Name)" -ExistingMap $cvExisting -IdMap $idMap
}

$testDir = "F:\ailats_data\nnunet\held_out_test74_LOCKED"
foreach ($f in (Get-ChildItem $testDir -File | Sort-Object Name)) {
    Upload-IfMissing -LocalPath $f.FullName -ParentId $testFolderId -StorageKey "AI-LATS/nnunet/held_out_test74_LOCKED/$($f.Name)" -ExistingMap $testExisting -IdMap $idMap
}

$payload = @{
    datasets_cv294_folder_id = $cvFolderId
    held_out_test74_LOCKED_folder_id = $testFolderId
    files = $idMap
}
$payload | ConvertTo-Json -Depth 4 | Set-Content -Path $MANIFEST_OUT -Encoding UTF8
Write-Host "=== GDRIVE FULL 368 UPLOAD COMPLETE ($($idMap.Count) files) -> $MANIFEST_OUT ==="
