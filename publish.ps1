param(
    [switch]$SkipWeb,
    [switch]$SkipCatalog,
    [switch]$Yes
)

$ErrorActionPreference = 'Stop'
$RepoRoot = $PSScriptRoot
$KbDir = Join-Path $env:USERPROFILE 'michanikos-kb'
$RefreshScript = Join-Path $KbDir 'scripts\kb_refresh.py'
$TestScript = Join-Path $KbDir 'tests\test_michanikos.py'
$SyncScript = Join-Path $RepoRoot 'sync_from_local.ps1'

Write-Host '=== Michanikos Maintainer Publish ===' -ForegroundColor Cyan

# 1. Refresh sources (safe public web + local inbox + MichanikosGPT catalog diff)
$refreshArgs = @($RefreshScript)
if ($SkipWeb) {
    $refreshArgs += '--inbox-only'
} else {
    $refreshArgs += '--all'
    if ($SkipCatalog) {
        $refreshArgs += '--skip-catalog'
    }
}
Write-Host "Step 1/4: Running kb_refresh.py ..." -ForegroundColor Cyan
& python @refreshArgs
if ($LASTEXITCODE -ne 0) {
    throw "kb_refresh.py failed with exit code $LASTEXITCODE"
}

# 2. Run verification & manual-quality tests
Write-Host "Step 2/4: Running verification tests ..." -ForegroundColor Cyan
& python $TestScript
if ($LASTEXITCODE -ne 0) {
    throw "Tests failed with exit code $LASTEXITCODE. Aborting publish."
}

# 3. Sync skills & KB manuals into git repo (excludes raw inbox PDFs and michanikos-publish)
Write-Host "Step 3/4: Syncing local skills & manuals into repo ..." -ForegroundColor Cyan
& powershell -NoProfile -ExecutionPolicy Bypass -File $SyncScript
if ($LASTEXITCODE -ne 0) {
    throw "sync_from_local.ps1 failed with exit code $LASTEXITCODE"
}

# 4. Summary
Write-Host ""
Write-Host "Step 4/4: Summary" -ForegroundColor Cyan
$logPath = Join-Path $KbDir 'refresh_log.json'
if (Test-Path -LiteralPath $logPath) {
    $log = Get-Content -LiteralPath $logPath -Raw | ConvertFrom-Json
    $wUpd = @($log.web.updated).Count
    $wUnch = @($log.web.unchanged).Count
    $wBlk = @($log.web.blocked).Count
    $wFail = @($log.web.failed).Count
    $inbIng = @($log.inbox | Where-Object { $_.status -eq 'ingested' }).Count
    Write-Host ("  KB refresh: web updated={0} unchanged={1} blocked={2} failed={3} | inbox ingested={4} | indexed_sections={5}" -f $wUpd, $wUnch, $wBlk, $wFail, $inbIng, $log.indexed_sections)
    if ($log.catalog) {
        Write-Host ("  MichanikosGPT catalog: status={0} total={1} updated={2} +{3}/-{4}" -f $log.catalog.status, $log.catalog.total, $log.catalog.catalog_updated, $log.catalog.added_count, $log.catalog.removed_count)
    }
}

$diffPath = Join-Path $KbDir 'catalog_diff.md'
if (Test-Path -LiteralPath $diffPath) {
    Write-Host ""
    Write-Host "--- catalog_diff.md (first 40 lines) ---" -ForegroundColor Yellow
    Get-Content -LiteralPath $diffPath -TotalCount 40 | ForEach-Object { Write-Host "  $_" }
}

Write-Host ""
Write-Host "--- git status -sb ---" -ForegroundColor Yellow
git -C $RepoRoot status -sb
Write-Host "--- git diff --stat ---" -ForegroundColor Yellow
git -C $RepoRoot diff --stat

$changes = git -C $RepoRoot status --porcelain
if (-not $changes) {
    Write-Host ""
    Write-Host "No changes to publish." -ForegroundColor Green
    exit 0
}

if (-not $Yes) {
    Write-Host ""
    $reply = Read-Host 'Commit and push these updates to origin/main? (y/N)'
    if ($reply -notin @('y', 'Y', 'yes', 'YES')) {
        Write-Host "Aborted before commit/push. Repo files remain synced locally." -ForegroundColor Yellow
        exit 0
    }
}

$dateStr = Get-Date -Format 'yyyy-MM-dd'
git -C $RepoRoot add -A
if ($LASTEXITCODE -ne 0) { throw "git add failed" }
git -C $RepoRoot commit -m "Update Michanikos KB & skills ($dateStr)"
if ($LASTEXITCODE -ne 0) { throw "git commit failed" }
git -C $RepoRoot push origin main
if ($LASTEXITCODE -ne 0) { throw "git push failed" }

Write-Host ""
Write-Host "Published to origin/main!" -ForegroundColor Green
