param(
    [switch]$SkipDesktopShortcut
)

$ErrorActionPreference = 'Stop'
$RepoRoot = $PSScriptRoot
$SkillsTarget = Join-Path $env:USERPROFILE '.gemini\config\skills'
$KbTarget = Join-Path $env:USERPROFILE 'michanikos-kb'

Write-Host '=== Michanikos Installer ===' -ForegroundColor Cyan

# 1. Check Python
$pythonCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $pythonCmd) {
    Write-Host 'Python not found. Attempting installation via winget...' -ForegroundColor Yellow
    $winget = Get-Command winget -ErrorAction SilentlyContinue
    if ($winget) {
        winget install -e --id Python.Python.3.11 --accept-package-agreements --accept-source-agreements
        Write-Host 'Python installed. Please close and reopen this window, then run install.bat again.' -ForegroundColor Yellow
        exit 0
    } else {
        throw 'Python 3.11+ is required. Please install it from https://www.python.org/downloads/ (check "Add Python to PATH") and re-run install.bat.'
    }
}
$pyVer = & python --version 2>&1
Write-Host "Using: $pyVer"

# 2. Install Python dependencies
Write-Host 'Installing Python packages...' -ForegroundColor Cyan
& python -m pip install --quiet -r (Join-Path $RepoRoot 'requirements.txt')
if ($LASTEXITCODE -ne 0) {
    throw "pip install failed with exit code $LASTEXITCODE"
}

# 3. Copy all Michanikos skills
Write-Host "Installing skills to $SkillsTarget ..." -ForegroundColor Cyan
New-Item -ItemType Directory -Force -Path $SkillsTarget | Out-Null
Get-ChildItem -LiteralPath (Join-Path $RepoRoot 'skills') -Directory | ForEach-Object {
    $dest = Join-Path $SkillsTarget $_.Name
    if (Test-Path -LiteralPath $dest) {
        Remove-Item -LiteralPath $dest -Recurse -Force
    }
    Copy-Item -LiteralPath $_.FullName -Destination $dest -Recurse -Force
    Write-Host "  + skill: $($_.Name)"
}

# 4. Sync Knowledge Base (replace manuals/ cleanly to drop removed laws; preserve personal files in inbox\)
Write-Host "Syncing knowledge base to $KbTarget ..." -ForegroundColor Cyan
New-Item -ItemType Directory -Force -Path $KbTarget | Out-Null
$manualsTarget = Join-Path $KbTarget 'manuals'
if (Test-Path -LiteralPath $manualsTarget) {
    Remove-Item -LiteralPath $manualsTarget -Recurse -Force
}
Copy-Item -Path (Join-Path $RepoRoot 'kb\*') -Destination $KbTarget -Recurse -Force
[System.IO.File]::WriteAllText((Join-Path $KbTarget 'repo_path.txt'), $RepoRoot, [System.Text.UTF8Encoding]::new($false))

# 5. Re-ingest any personal inbox\ files and rebuild SQLite FTS5 index atomically
Write-Host 'Rebuilding Greek law search index...' -ForegroundColor Cyan
& python (Join-Path $KbTarget 'scripts\kb_refresh.py') --inbox-only
if ($LASTEXITCODE -ne 0) {
    throw "kb_refresh.py --inbox-only failed with exit code $LASTEXITCODE"
}

# 6. Desktop shortcut to inbox\
if (-not $SkipDesktopShortcut) {
    $desktop = [Environment]::GetFolderPath('Desktop')
    if ($desktop) {
        $lnkPath = Join-Path $desktop 'Michanikos Inbox.lnk'
        $shell = New-Object -ComObject WScript.Shell
        $shortcut = $shell.CreateShortcut($lnkPath)
        $shortcut.TargetPath = (Join-Path $KbTarget 'inbox')
        $shortcut.Description = 'Drop new Greek law PDF/DOCX/MD files here, then run /michanikos-refresh'
        $shortcut.Save()
        Write-Host "Created Desktop shortcut: $lnkPath" -ForegroundColor Green
    }
}

# 7. Run verification tests
Write-Host 'Running verification tests...' -ForegroundColor Cyan
& python (Join-Path $KbTarget 'tests\test_michanikos.py')
if ($LASTEXITCODE -ne 0) {
    throw "Verification tests failed with exit code $LASTEXITCODE"
}

Write-Host ''
Write-Host 'DONE! Michanikos is installed and ready in Antigravity.' -ForegroundColor Green
Write-Host 'ΟΛΟΚΛΗΡΩΘΗΚΕ! Το Michanikos εγκαταστάθηκε και είναι έτοιμο στο Antigravity.' -ForegroundColor Green
Write-Host 'Skills: michanikos, michanikos-calc, michanikos-docs, michanikos-review, michanikos-refresh'
