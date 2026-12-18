# Michanikos KB — Local Inbox

Drop your own Greek legal codifications, ministerial decisions (ΥΑ), circulars (εγκύκλιοι), or office reference PDFs here.

Supported formats:
- `.pdf` (parsed via PyMuPDF)
- `.docx` (parsed via python-docx)
- `.md` (UTF-8 Markdown)

After placing files in this folder, run:

```powershell
python C:\Users\mike1\michanikos-kb\scripts\kb_refresh.py --inbox-only
```

Each file is normalized into `manuals\inbox-<slug>.md` (splitting on `Άρθρο <N>` headings where found) and indexed into `index.sqlite` for accent-insensitive Greek search.
