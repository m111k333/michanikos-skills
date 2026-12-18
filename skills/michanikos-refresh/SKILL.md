---
name: michanikos-refresh
description: Use when the user asks to refresh, update, sync, re-index, or ingest new Greek law manuals, PDFs, DOCX files, or ministerial decisions into the Michanikos knowledge base.
---

# Michanikos Refresh — Sync & Ingest Greek Law Manuals

Updates `$HOME\michanikos-kb\manuals\` and rebuilds the Greek-accent-insensitive SQLite FTS5 index (`index.sqlite`).

## Commands
- Full refresh (web sources + `inbox/` + reindex):
  ```powershell
  python $HOME\michanikos-kb\scripts\kb_refresh.py --all
  ```
- Single law:
  ```powershell
  python $HOME\michanikos-kb\scripts\kb_refresh.py --law <law_id>
  ```
- Local `inbox/` PDFs/DOCX/MD only:
  ```powershell
  python $HOME\michanikos-kb\scripts\kb_refresh.py --inbox-only
  ```
- Rebuild search index only:
  ```powershell
  python $HOME\michanikos-kb\scripts\kb_refresh.py --reindex-only
  ```

## Reporting Rules
- Read `$HOME\michanikos-kb\refresh_log.json` after running and report counts for: **updated**, **unchanged**, **blocked**, **failed**, **inbox ingested**, and **indexed_sections**.
- If a public Greek legal site returns `blocked` (HTTP 403/Cloudflare/anti-bot), do **not** attempt to bypass it. Tell the user the existing manual was preserved untouched, and suggest dropping the official PDF/DOCX into `$HOME\michanikos-kb\inbox\` and running `--inbox-only`.
