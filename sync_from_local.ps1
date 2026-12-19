$ErrorActionPreference = 'Stop'
$RepoRoot = $PSScriptRoot
$SkillsSrc = Join-Path $env:USERPROFILE '.gemini\config\skills'
$KbSrc = Join-Path $env:USERPROFILE 'michanikos-kb'

$SkillsDst = Join-Path $RepoRoot 'skills'
$KbDst = Join-Path $RepoRoot 'kb'

Write-Host '=== Syncing local Michanikos skills & KB into repo ===' -ForegroundColor Cyan

# Clean and copy skills (exclude private maintainer skill)
if (Test-Path -LiteralPath $SkillsDst) {
    Remove-Item -LiteralPath $SkillsDst -Recurse -Force
}
New-Item -ItemType Directory -Force -Path $SkillsDst | Out-Null
Get-ChildItem -LiteralPath $SkillsSrc -Directory -Filter 'michanikos*' | Where-Object {
    $_.Name -ne 'michanikos-publish'
} | ForEach-Object {
    Copy-Item -LiteralPath $_.FullName -Destination (Join-Path $SkillsDst $_.Name) -Recurse -Force
    Write-Host "  synced skill: $($_.Name)"
}

# Clean and copy KB (excluding generated index, logs, catalog state, raw inbox PDFs, and caches)
if (Test-Path -LiteralPath $KbDst) {
    Remove-Item -LiteralPath $KbDst -Recurse -Force
}
New-Item -ItemType Directory -Force -Path $KbDst | Out-Null
Get-ChildItem -LiteralPath $KbSrc | Where-Object {
    $_.Name -notin @(
        'index.sqlite',
        'index.sqlite.tmp',
        'refresh_log.json',
        'catalog_snapshot.json',
        'catalog_diff.md',
        'repo_path.txt',
        'python_path.txt',
        'inbox',
        '__pycache__'
    )
} | ForEach-Object {
    Copy-Item -LiteralPath $_.FullName -Destination (Join-Path $KbDst $_.Name) -Recurse -Force
}

# Preserve inbox/README.md only (raw PDFs stay local to maintainer)
$InboxDst = Join-Path $KbDst 'inbox'
New-Item -ItemType Directory -Force -Path $InboxDst | Out-Null
$InboxReadme = Join-Path $KbSrc 'inbox\README.md'
if (Test-Path -LiteralPath $InboxReadme) {
    Copy-Item -LiteralPath $InboxReadme -Destination (Join-Path $InboxDst 'README.md') -Force
}

# Remove any nested __pycache__ or *.pyc inside kb
Get-ChildItem -LiteralPath $KbDst -Recurse -Directory -Filter '__pycache__' | Remove-Item -Recurse -Force
Get-ChildItem -LiteralPath $KbDst -Recurse -File -Filter '*.pyc' | Remove-Item -Force

Write-Host 'Sync complete. Run git status / git add / git commit / git push.' -ForegroundColor Green
