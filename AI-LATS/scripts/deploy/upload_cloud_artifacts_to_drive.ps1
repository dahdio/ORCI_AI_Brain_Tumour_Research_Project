# Resumable, idempotent Google Drive uploader for AI-LATS cloud-viewable artifacts.
# Uploads pilot MRI volumes, reference masks, pilot & Fold 0/1 predictions, Fold 0/1 QA reports,
# and asymmetric phantom files via `gdrive mutate upload`, capturing exact verified Drive file IDs.

$ErrorActionPreference = "Stop"

$RootFolderId = "17RlpTekYOc2phnsZxYaSaegn74xFamfL"
$LocalDriveMirror = "G:\My Drive\AI-LATS"
$CheckpointJsonl = "F:\ailats_data\manifests\gdrive_cloud_upload_checkpoint.jsonl"
$ExistingIndexJson = "F:\ailats_data\manifests\gdrive_raw_index.json"
$FinalIndexJson = "F:\ailats_data\manifests\gdrive_cloud_index.json"

New-Item -ItemType Directory -Force -Path (Split-Path $CheckpointJsonl) | Out-Null

function Invoke-GdriveRetry([string[]]$CmdArgs) {
    for ($attempt = 1; $attempt -le 10; $attempt++) {
        $prevErrPref = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        $out = & gdrive @CmdArgs 2>&1
        $rc = $LASTEXITCODE
        $ErrorActionPreference = $prevErrPref
        $txt = ($out | Out-String).Trim()
        if ($rc -eq 0) {
            return $txt
        }
        if ($txt -match "RATE_LIMIT|rateLimitExceeded|429|Quota exceeded|500|502|503|504|timeout") {
            $sleepSec = [Math]::Min(45, 12 * $attempt)
            Write-Host "[RETRY $attempt/10] Drive rate-limit/transient error; sleeping ${sleepSec}s..."
            Start-Sleep -Seconds $sleepSec
            continue
        }
        throw "gdrive $($CmdArgs -join ' ') failed (rc=$rc): $txt"
    }
    throw "gdrive $($CmdArgs -join ' ') exhausted retries"
}

$FolderCache = @{ "" = $RootFolderId }
$FolderChildrenCache = @{}

function Get-FolderChildren([string]$FolderId) {
    if ($FolderChildrenCache.ContainsKey($FolderId)) {
        return $FolderChildrenCache[$FolderId]
    }
    $raw = Invoke-GdriveRetry @("readonly", "ls", $FolderId, "--json")
    if (-not $raw) {
        $FolderChildrenCache[$FolderId] = @()
        return @()
    }
    $parsed = $raw | ConvertFrom-Json
    $arr = if ($parsed -is [System.Array]) { $parsed } else { @($parsed) }
    $FolderChildrenCache[$FolderId] = $arr
    return $arr
}

function Ensure-DriveFolder([string]$RelDir) {
    $norm = ($RelDir -replace "\\", "/").Trim("/")
    if ($FolderCache.ContainsKey($norm)) {
        return $FolderCache[$norm]
    }
    $parts = $norm -split "/"
    $curPath = ""
    $curId = $RootFolderId
    foreach ($p in $parts) {
        $nextPath = if ($curPath) { "$curPath/$p" } else { $p }
        if ($FolderCache.ContainsKey($nextPath)) {
            $curId = $FolderCache[$nextPath]
            $curPath = $nextPath
            continue
        }
        $children = Get-FolderChildren $curId
        $hit = $children | Where-Object { $_.name -eq $p -and $_.mimeType -eq "application/vnd.google-apps.folder" } | Select-Object -First 1
        if ($hit) {
            $curId = $hit.id
        } else {
            $out = Invoke-GdriveRetry @("mutate", "mkdir", $p, "--parent", $curId)
            if ($out -match "\(ID:\s*([A-Za-z0-9_-]+)\)") {
                $newId = $matches[1]
            } else {
                # Fallback: refresh parent children
                $FolderChildrenCache.Remove($curId)
                $children = Get-FolderChildren $curId
                $hit = $children | Where-Object { $_.name -eq $p -and $_.mimeType -eq "application/vnd.google-apps.folder" } | Select-Object -First 1
                if (-not $hit) { throw "Could not resolve newly created folder $nextPath ($out)" }
                $newId = $hit.id
            }
            $FolderChildrenCache.Remove($curId)
            $curId = $newId
            Write-Host "[MKDIR] AI-LATS/$nextPath -> $curId"
        }
        $FolderCache[$nextPath] = $curId
        $curPath = $nextPath
    }
    return $curId
}

# Load already-uploaded checkpoint entries
$DoneByRel = @{}
if (Test-Path $CheckpointJsonl) {
    foreach ($line in Get-Content $CheckpointJsonl) {
        if ($line.Trim()) {
            $obj = $line | ConvertFrom-Json
            $DoneByRel[$obj.rel] = $obj
        }
    }
    Write-Host "[RESUME] Loaded $($DoneByRel.Count) previously uploaded records from checkpoint"
}

# Build target file list (rel under AI-LATS -> local source path)
$Targets = New-Object System.Collections.ArrayList

function Add-Tree([string]$RelSubtree, [string]$LocalDir) {
    if (-not (Test-Path $LocalDir)) {
        Write-Host "[WARN] Local dir missing: $LocalDir"
        return
    }
    $baseLen = (Resolve-Path $LocalDir).Path.Length
    Get-ChildItem -Path $LocalDir -Recurse -File | Sort-Object FullName | ForEach-Object {
        $sub = $_.FullName.Substring($baseLen).TrimStart("\", "/") -replace "\\", "/"
        $rel = "$RelSubtree/$sub"
        [void]$Targets.Add([PSCustomObject]@{
            rel = $rel
            localPath = $_.FullName
            name = $_.Name
            size = $_.Length
        })
    }
}

# 1. Pilot 10 cases: 50 MRI volumes + reference masks
Add-Tree "datasets/UCSF-PDGM/raw" "F:\ailats_data\AI-LATS\datasets\UCSF-PDGM\raw"
# 2. Pilot 4 predicted masks (E01 + E02)
Add-Tree "predictions" "F:\ailats_data\AI-LATS\predictions"
# 3. Fold 0 & Fold 1 QA reports, metrics, manifests, and all 118 validation predictions (skip top-level Fold 1 duplicate NIfTIs)
Add-Tree "nnunet/validation/E01_Fold0_epoch250" "G:\My Drive\AI-LATS\nnunet\validation\E01_Fold0_epoch250"
Add-Tree "nnunet/validation/E01_Fold1_epoch250" "G:\My Drive\AI-LATS\nnunet\validation\E01_Fold1_epoch250"
$Targets = [System.Collections.ArrayList]@($Targets | Where-Object {
    -not ($_.rel -match "^nnunet/validation/E01_Fold1_epoch250/UCSF-PDGM-\d+\.nii\.gz$")
})

Write-Host "=== Total cloud-viewable target files: $($Targets.Count) ==="

$uploaded = 0
$skipped = 0
$idx = 0

foreach ($t in $Targets) {
    $idx++
    if ($DoneByRel.ContainsKey($t.rel) -and [int64]$DoneByRel[$t.rel].size -eq [int64]$t.size) {
        $skipped++
        continue
    }
    $relDir = ($t.rel -replace "/[^/]+$", "")
    $parentId = Ensure-DriveFolder $relDir
    $children = Get-FolderChildren $parentId
    $existing = $children | Where-Object { $_.name -eq $t.name -and $_.mimeType -ne "application/vnd.google-apps.folder" } | Select-Object -First 1

    if ($existing -and [int64]$existing.size -eq [int64]$t.size) {
        $rec = [PSCustomObject]@{
            rel = $t.rel
            id = $existing.id
            name = $t.name
            mimeType = $existing.mimeType
            size = "$($t.size)"
        }
        $DoneByRel[$t.rel] = $rec
        ($rec | ConvertTo-Json -Compress) | Add-Content -Path $CheckpointJsonl -Encoding UTF8
        $skipped++
        continue
    }

    $rawUp = Invoke-GdriveRetry @("mutate", "upload", $t.localPath, "--parent", $parentId, "--json")
    $fileId = $null
    $mime = "application/octet-stream"
    if ($rawUp.Trim().StartsWith("{")) {
        $upObj = $rawUp | ConvertFrom-Json
        $fileId = $upObj.id
        if ($upObj.mimeType) { $mime = $upObj.mimeType }
    } elseif ($rawUp -match "\(ID:\s*([A-Za-z0-9_-]+)\)" -or $rawUp -match "id[\s:=]+([A-Za-z0-9_-]{15,})") {
        $fileId = $matches[1]
    }
    if (-not $fileId) {
        throw "Failed to parse Drive file ID from upload output for $($t.rel): $rawUp"
    }

    $rec = [PSCustomObject]@{
        rel = $t.rel
        id = $fileId
        name = $t.name
        mimeType = $mime
        size = "$($t.size)"
    }
    $DoneByRel[$t.rel] = $rec
    ($rec | ConvertTo-Json -Compress) | Add-Content -Path $CheckpointJsonl -Encoding UTF8
    $uploaded++
    if (($uploaded % 10) -eq 0 -or $uploaded -le 5) {
        Write-Host "[$idx/$($Targets.Count)] Uploaded $($t.rel) -> $fileId (uploaded=$uploaded, skipped=$skipped)"
    }
}

# Merge previously indexed manifests/reports + newly uploaded files into FinalIndexJson
$Merged = @{}
if (Test-Path $ExistingIndexJson) {
    $prev = Get-Content $ExistingIndexJson -Raw | ConvertFrom-Json
    if ($prev -isnot [System.Array]) { $prev = @($prev) }
    foreach ($p in $prev) { $Merged[$p.rel] = $p }
}
foreach ($k in $DoneByRel.Keys) { $Merged[$k] = $DoneByRel[$k] }

$MergedList = $Merged.Values | Sort-Object rel
$MergedList | ConvertTo-Json -Depth 4 | Set-Content -Path $FinalIndexJson -Encoding UTF8
Write-Host "=== UPLOAD COMPLETE: uploaded=$uploaded, skipped=$skipped, total_indexed=$($MergedList.Count) -> $FinalIndexJson ==="
