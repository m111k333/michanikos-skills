# Instructions for Antigravity (Auto-Install)

If the user opens this folder (or shares its GitHub URL) and asks you to install **Michanikos**:

1. If you only have a GitHub URL, clone it first:
   ```powershell
   git clone <REPO_URL> "$env:USERPROFILE\michanikos-repo"
   ```
2. Run the idempotent Windows installer from the repository root:
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
   ```
   (This installs Python packages from `requirements.txt`, copies the 5 skills to `%USERPROFILE%\.gemini\config\skills\`, copies the maintained knowledge base manuals to `%USERPROFILE%\michanikos-kb\`, records the repo path in `repo_path.txt`, rebuilds `index.sqlite` atomically, creates a Desktop shortcut `Michanikos Inbox.lnk`, and runs `tests\test_michanikos.py`.)
3. Confirm to the user that:
   - `kb_refresh.py --reindex-only` succeeded and indexed the Greek laws.
   - All unit tests passed (`OK`).
   - All 5 skills are installed and ready: `michanikos`, `michanikos-calc`, `michanikos-docs`, `michanikos-review`, `michanikos-refresh`.
4. If the user asks to **update** Michanikos later, run `git pull --ff-only` in the repo folder (path saved in `%USERPROFILE%\michanikos-kb\repo_path.txt`) and re-run `install.ps1`. Law updates are maintained centrally and pushed to GitHub.
