---
name: michanikos-refresh
description: Use when the user asks to update, refresh, sync, or re-index the Michanikos Greek building-law knowledge base, or after dropping personal PDFs/DOCX/MD files into Michanikos Inbox.
---

# Michanikos Refresh — Pull Updates & Re-index

Updates your local `$HOME\michanikos-kb\` from the maintained GitHub repository and rebuilds the Greek-accent-insensitive SQLite FTS5 index (`index.sqlite`).

## 1. Pull Latest Maintained Law Updates (Recommended)
1. Read the repository path from `$HOME\michanikos-kb\repo_path.txt`.
2. Pull the latest updates and reinstall (this updates skills + `manuals/` and rebuilds `index.sqlite`, while preserving any personal files in `inbox/`):
   ```powershell
   $repo = (Get-Content -LiteralPath "$env:USERPROFILE\michanikos-kb\repo_path.txt" -Raw).Trim()
   git -C $repo pull --ff-only
   powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\install.ps1"
   ```
3. Confirm to the user that the pull, re-index, and verification tests succeeded.

> If `repo_path.txt` is missing, ask the user where their `michanikos-repo` clone lives or suggest double-clicking `update.bat` inside the repo folder.

## 2. Optional Personal Documents in `inbox/`
If the user dropped personal PDFs, DOCX, or Markdown files into `$HOME\michanikos-kb\inbox\` (Desktop shortcut **Michanikos Inbox**):
```powershell
$py = if (Test-Path "$HOME\michanikos-kb\python_path.txt") { (Get-Content "$HOME\michanikos-kb\python_path.txt" -Raw).Trim() } else { "python" }
& $py $HOME\michanikos-kb\scripts\kb_refresh.py --inbox-only
```
Then read `$HOME\michanikos-kb\refresh_log.json` and report the **inbox ingested** count and **indexed_sections**.

## 3. Rebuild Search Index Only
```powershell
$py = if (Test-Path "$HOME\michanikos-kb\python_path.txt") { (Get-Content "$HOME\michanikos-kb\python_path.txt" -Raw).Trim() } else { "python" }
& $py $HOME\michanikos-kb\scripts\kb_refresh.py --reindex-only
```
