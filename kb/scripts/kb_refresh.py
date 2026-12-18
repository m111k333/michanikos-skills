"""Refresh Michanikos KB manuals from public Greek legal URLs and local inbox/, then rebuild SQLite FTS5 index."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path
from typing import Any

import httpx
import pymupdf
import yaml
from bs4 import BeautifulSoup
from docx import Document

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

DEFAULT_KB_DIR = Path.home() / "michanikos-kb"
ARTICLE_RE = re.compile(r"^(?:##\s*)?(Άρθρο|Αρθρο|ΑΡΘΡΟ|ΆΡΘΡΟ)\s+(\d+[Α-Ωα-ω]?)(.*)$", re.MULTILINE | re.IGNORECASE)
BLOCK_MARKERS = (
    "cf-browser-verification",
    "challenge-platform",
    "verify you are human",
    "just a moment...",
    "access denied",
    "recaptcha",
    "hcaptcha",
)

SPA_MARKERS = (
    "γίνεται φόρτωση",
    "παρακαλώ περιμένετε",
    "{{",
)


def today_iso() -> str:
    return dt.date.today().isoformat()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def fold_text(text: str) -> str:
    """Lowercase, strip combining diacritics (Greek tonos), and normalize final sigma."""
    decomposed = unicodedata.normalize("NFD", text.lower())
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return stripped.replace("ς", "σ")


def slugify(name: str) -> str:
    stem = Path(name).stem.lower()
    slug = re.sub(r"[^a-z0-9α-ωάέήίόύώϊϋΐΰ]+", "-", stem).strip("-")
    return slug or "document"


def parse_frontmatter(raw: str) -> tuple[dict[str, Any], str]:
    if raw.startswith("---"):
        parts = raw.split("---", 2)
        if len(parts) == 3:
            meta = yaml.safe_load(parts[1]) or {}
            if isinstance(meta, dict):
                return meta, parts[2].lstrip("\r\n")
    return {}, raw


def format_frontmatter(meta: dict[str, Any], body: str) -> str:
    fm = yaml.safe_dump(meta, allow_unicode=True, sort_keys=False).strip()
    return f"---\n{fm}\n---\n\n{body.strip()}\n"


def normalize_articles(text: str) -> str:
    """Promote standalone 'Άρθρο X ...' lines into Markdown '## Άρθρο X ...' headings."""
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    out: list[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped:
            if out and out[-1] != "":
                out.append("")
            continue
        m = re.match(
            r"^(?:##\s*)?(Άρθρο|Αρθρο|ΑΡΘΡΟ|ΆΡΘΡΟ)\s+(\d+[Α-Ωα-ω]?)\s*(?:[-—:.]?\s*(.*))?$",
            stripped,
            re.IGNORECASE,
        )
        if m and len(stripped) <= 180:
            num = m.group(2)
            rest = (m.group(3) or "").strip()
            heading = f"## Άρθρο {num}" + (f" — {rest}" if rest else "")
            if out and out[-1] != "":
                out.append("")
            out.append(heading)
            out.append("")
        else:
            out.append(stripped)
    return "\n".join(out).strip()


def is_blocked_html(status_code: int, html: str) -> bool:
    if status_code in (403, 429, 503):
        return True
    low = html[:8000].lower()
    return any(marker in low for marker in BLOCK_MARKERS)


def extract_html_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "nav", "header", "footer", "aside", "noscript", "form"]):
        tag.decompose()
    main = soup.find("main") or soup.find("article") or soup.find("div", id=re.compile(r"content|main|law", re.I)) or soup.body or soup
    text = main.get_text("\n")
    return normalize_articles(text)


def load_registry(kb_dir: Path) -> dict[str, Any]:
    reg_path = kb_dir / "registry.yaml"
    if not reg_path.exists():
        return {"laws": []}
    data = yaml.safe_load(reg_path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict) or "laws" not in data:
        return {"laws": []}
    return data


def save_registry(kb_dir: Path, registry: dict[str, Any]) -> None:
    reg_path = kb_dir / "registry.yaml"
    reg_path.write_text(
        yaml.safe_dump(registry, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )


def refresh_web_law(client: httpx.Client, kb_dir: Path, entry: dict[str, Any]) -> dict[str, Any]:
    law_id = entry["id"]
    urls = entry.get("urls") or []
    manual_path = kb_dir / "manuals" / f"{law_id}.md"
    result: dict[str, Any] = {"id": law_id, "status": "skipped", "url": None, "reason": ""}

    if not urls:
        result["reason"] = "no urls configured"
        return result

    for url in urls:
        try:
            resp = client.get(url)
        except httpx.HTTPError as exc:
            result["reason"] = f"{url}: {exc}"
            continue

        if is_blocked_html(resp.status_code, resp.text):
            result["status"] = "blocked"
            result["url"] = url
            result["reason"] = f"HTTP {resp.status_code} or bot-protection marker"
            continue

        if resp.status_code != 200:
            result["reason"] = f"{url}: HTTP {resp.status_code}"
            continue

        extracted = extract_html_text(resp.text)
        low_ext = extracted[:4000].lower()
        if any(m in low_ext for m in SPA_MARKERS) or len(re.findall(r"##\s+Άρθρο\s+\d+", extracted)) == 0:
            result["status"] = "blocked"
            result["url"] = url
            result["reason"] = f"{url}: JS-rendered SPA shell or no structured Άρθρο headings found"
            continue

        if len(extracted) < 500:
            result["reason"] = f"{url}: insufficient extracted text ({len(extracted)} chars)"
            continue

        digest = sha256_text(extracted)
        old_sha = entry.get("sha256") or ""
        if manual_path.exists():
            old_meta, _ = parse_frontmatter(manual_path.read_text(encoding="utf-8"))
            old_sha = old_sha or str(old_meta.get("sha256") or "")

        if old_sha and old_sha == digest:
            entry["last_refreshed"] = today_iso()
            result.update({"status": "unchanged", "url": url, "reason": "sha256 match"})
            return result

        meta = {
            "law_id": law_id,
            "title": entry.get("title", law_id),
            "domain": entry.get("domain", "general"),
            "fek": entry.get("fek", ""),
            "source": "web",
            "source_url": url,
            "last_refreshed": today_iso(),
            "sha256": digest,
        }
        manual_path.parent.mkdir(parents=True, exist_ok=True)
        manual_path.write_text(format_frontmatter(meta, extracted), encoding="utf-8")
        entry["last_refreshed"] = meta["last_refreshed"]
        entry["sha256"] = digest
        result.update({"status": "updated", "url": url, "chars": len(extracted)})
        return result

    if result["status"] == "skipped":
        result["status"] = "failed"
    return result


def clean_pdf_text(text: str) -> str:
    """Clean ET PDF whitespace/soft-hyphens and known ToUnicode CMap glitches (Ã→ρ, Ä→ς)."""
    text = text.replace("\xa0", " ").replace("\xad", "")
    has_greek = bool(re.search(r"[\u0370-\u03ff]", text))
    if has_greek and (text.count("Ã") + text.count("Ä") >= 10):
        text = text.replace("Ã", "ρ").replace("Ä", "ς")
    return text


_WIN_OCR_PS1 = r"""
param(
    [Parameter(Mandatory=$true)][string]$ImgDir,
    [Parameter(Mandatory=$true)][string]$OutFile
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime] | Out-Null
[Windows.Storage.FileAccessMode, Windows.Storage, ContentType=WindowsRuntime] | Out-Null
[Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime] | Out-Null
[Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics.Imaging, ContentType=WindowsRuntime] | Out-Null
[Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime] | Out-Null
[Windows.Media.Ocr.OcrResult, Windows.Foundation, ContentType=WindowsRuntime] | Out-Null
[Windows.Globalization.Language, Windows.Globalization, ContentType=WindowsRuntime] | Out-Null
[Windows.Storage.Streams.IRandomAccessStream, Windows.Storage.Streams, ContentType=WindowsRuntime] | Out-Null

$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]

function Await-Op($WinRtTask, $ResultType) {
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    return $netTask.Result
}

$lang = [Windows.Globalization.Language]::new('el')
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($lang)
if (-not $engine) {
    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
}
if (-not $engine) {
    throw 'Could not initialize Windows OCR engine for Greek (el).'
}

$files = Get-ChildItem -LiteralPath $ImgDir -Filter 'page_*.png' | Sort-Object Name
$sb = New-Object System.Text.StringBuilder
foreach ($f in $files) {
    $storageFile = Await-Op ([Windows.Storage.StorageFile]::GetFileFromPathAsync($f.FullName)) ([Windows.Storage.StorageFile])
    $stream = Await-Op ($storageFile.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
    try {
        $decoder = Await-Op ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
        $bitmap = Await-Op ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
        try {
            $result = Await-Op ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
            if ($result -and $result.Lines) {
                foreach ($line in $result.Lines) {
                    [void]$sb.AppendLine($line.Text)
                }
            }
            [void]$sb.AppendLine('')
        } finally {
            $bitmap.Dispose()
        }
    } finally {
        $stream.Dispose()
    }
}
[System.IO.File]::WriteAllText($OutFile, $sb.ToString(), [System.Text.UTF8Encoding]::new($false))
"""


def ocr_pdf_windows(path: Path, dpi: int = 180) -> str:
    """Render PDF pages to PNG and run built-in Windows Greek OCR (zero external deps)."""
    with tempfile.TemporaryDirectory(prefix="michanikos_ocr_") as tmp:
        tmp_dir = Path(tmp)
        doc = pymupdf.open(path)
        try:
            for idx, page in enumerate(doc, start=1):
                pix = page.get_pixmap(dpi=dpi)
                pix.save(str(tmp_dir / f"page_{idx:04d}.png"))
        finally:
            doc.close()

        ps1_path = tmp_dir / "run_ocr.ps1"
        out_path = tmp_dir / "ocr_output.txt"
        ps1_path.write_text(_WIN_OCR_PS1, encoding="utf-8")

        proc = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(ps1_path),
                "-ImgDir",
                str(tmp_dir),
                "-OutFile",
                str(out_path),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=600,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"Windows OCR failed (exit {proc.returncode}): {proc.stderr.strip() or proc.stdout.strip()}")
        return out_path.read_text(encoding="utf-8")


def extract_inbox_file(path: Path) -> tuple[str, str]:
    ext = path.suffix.lower()
    if ext == ".pdf":
        doc = pymupdf.open(path)
        try:
            pages = [page.get_text("text") for page in doc]
        finally:
            doc.close()
        raw = "\n\n".join(pages)
        source_kind = "inbox"
        if len(raw.strip()) < 100:
            raw = ocr_pdf_windows(path)
            source_kind = "inbox-ocr"
        return clean_pdf_text(raw), source_kind
    if ext == ".docx":
        doc = Document(str(path))
        parts = [p.text for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells)
                if row_text.strip():
                    parts.append(row_text)
        return "\n".join(parts), "inbox"
    return path.read_text(encoding="utf-8"), "inbox"


def ingest_inbox(kb_dir: Path) -> list[dict[str, Any]]:
    inbox_dir = kb_dir / "inbox"
    manuals_dir = kb_dir / "manuals"
    manuals_dir.mkdir(parents=True, exist_ok=True)
    if not inbox_dir.exists():
        return []

    results: list[dict[str, Any]] = []
    for path in sorted(inbox_dir.iterdir()):
        if not path.is_file():
            continue
        if path.name.lower() == "readme.md":
            continue
        if path.suffix.lower() not in (".pdf", ".docx", ".md"):
            continue

        slug = slugify(path.name)
        law_id = f"inbox-{slug}"
        out_path = manuals_dir / f"{law_id}.md"
        raw_sha = hashlib.sha256(path.read_bytes()).hexdigest()

        if out_path.exists():
            old_meta, _ = parse_frontmatter(out_path.read_text(encoding="utf-8"))
            if old_meta.get("source_file_sha256") == raw_sha:
                results.append({"file": path.name, "law_id": law_id, "status": "unchanged"})
                continue

        try:
            raw_text, source_kind = extract_inbox_file(path)
        except Exception as exc:
            results.append({"file": path.name, "status": "failed", "reason": str(exc)})
            continue

        normalized = normalize_articles(raw_text)
        if not normalized.strip():
            results.append({"file": path.name, "status": "skipped", "reason": "empty text"})
            continue

        digest = sha256_text(normalized)

        if out_path.exists():
            old_meta, _ = parse_frontmatter(out_path.read_text(encoding="utf-8"))
            if old_meta.get("sha256") == digest:
                results.append({"file": path.name, "law_id": law_id, "status": "unchanged"})
                continue

        meta = {
            "law_id": law_id,
            "title": path.stem,
            "domain": "inbox",
            "fek": "local",
            "source": source_kind,
            "source_file": path.name,
            "source_file_sha256": raw_sha,
            "last_refreshed": today_iso(),
            "sha256": digest,
        }
        out_path.write_text(format_frontmatter(meta, normalized), encoding="utf-8")
        results.append({"file": path.name, "law_id": law_id, "status": "ingested", "chars": len(normalized)})
    return results


def split_sections(body: str) -> list[tuple[str, str, str]]:
    """Split Markdown body by '## ' headings into (article_num, heading, section_body)."""
    matches = list(re.finditer(r"^##\s+(.+)$", body, re.MULTILINE))
    if not matches:
        return [("0", "Full Text", body.strip())]

    sections: list[tuple[str, str, str]] = []
    preamble = body[: matches[0].start()].strip()
    if preamble:
        sections.append(("0", "Overview", preamble))

    for idx, m in enumerate(matches):
        heading = m.group(1).strip()
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(body)
        sec_body = body[start:end].strip()
        art_m = re.search(r"Άρθρο\s+(\d+[Α-Ωα-ω]?)", heading, re.IGNORECASE)
        article_num = art_m.group(1) if art_m else str(idx + 1)
        sections.append((article_num, heading, sec_body))
    return sections


def rebuild_index(kb_dir: Path) -> int:
    manuals_dir = kb_dir / "manuals"
    db_path = kb_dir / "index.sqlite"
    tmp_path = kb_dir / "index.sqlite.tmp"
    manuals_dir.mkdir(parents=True, exist_ok=True)
    if tmp_path.exists():
        tmp_path.unlink()

    conn = sqlite3.connect(str(tmp_path))
    indexed = 0
    try:
        conn.execute("DROP TABLE IF EXISTS articles")
        conn.execute(
            """
            CREATE VIRTUAL TABLE articles USING fts5(
                law_id,
                title,
                fek,
                domain,
                article_num,
                heading,
                body,
                last_refreshed,
                source,
                search_text,
                tokenize='unicode61 remove_diacritics 2'
            )
            """
        )
        rows: list[tuple[str, str, str, str, str, str, str, str, str, str]] = []
        for md_path in sorted(manuals_dir.glob("*.md")):
            raw = md_path.read_text(encoding="utf-8")
            meta, body = parse_frontmatter(raw)
            law_id = str(meta.get("law_id") or md_path.stem)
            title = str(meta.get("title") or law_id)
            fek = str(meta.get("fek") or "")
            domain = str(meta.get("domain") or "general")
            last_refreshed = str(meta.get("last_refreshed") or today_iso())
            source = str(meta.get("source") or "manual")

            for article_num, heading, sec_body in split_sections(body):
                if not sec_body and not heading:
                    continue
                folded = fold_text(f"{law_id} {title} {fek} {heading} {sec_body}")
                rows.append((law_id, title, fek, domain, article_num, heading, sec_body, last_refreshed, source, folded))

        conn.executemany(
            """
            INSERT INTO articles (
                law_id, title, fek, domain, article_num, heading, body, last_refreshed, source, search_text
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        conn.commit()
        indexed = len(rows)
    finally:
        conn.close()
    os.replace(tmp_path, db_path)
    return indexed


def main() -> int:
    parser = argparse.ArgumentParser(description="Refresh Michanikos KB manuals and rebuild SQLite FTS5 index.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--all", action="store_true", help="Refresh web sources, ingest inbox/, and reindex.")
    mode.add_argument("--law", type=str, help="Refresh a single law id from registry.yaml and reindex.")
    mode.add_argument("--inbox-only", action="store_true", help="Ingest inbox/ files and reindex only.")
    mode.add_argument("--reindex-only", action="store_true", help="Rebuild index.sqlite from manuals/ only.")
    parser.add_argument("--kb-dir", type=Path, default=DEFAULT_KB_DIR, help="Path to michanikos-kb directory.")
    args = parser.parse_args()

    kb_dir: Path = args.kb_dir
    do_web = not args.inbox_only and not args.reindex_only
    do_inbox = not args.reindex_only and not args.law

    web_results: list[dict[str, Any]] = []
    inbox_results: list[dict[str, Any]] = []

    if do_web:
        registry = load_registry(kb_dir)
        laws = registry.get("laws") or []
        targets = [l for l in laws if l.get("id") == args.law] if args.law else laws
        if args.law and not targets:
            print(f"ERROR: law id '{args.law}' not found in registry.yaml", file=sys.stderr)
            return 2
        with httpx.Client(
            timeout=15.0,
            follow_redirects=True,
            headers={"User-Agent": "MichanikosKB/1.0 (Greek Architect-Engineer Reference Sync)"},
        ) as client:
            for entry in targets:
                web_results.append(refresh_web_law(client, kb_dir, entry))
        save_registry(kb_dir, registry)

    if do_inbox:
        inbox_results = ingest_inbox(kb_dir)

    indexed = rebuild_index(kb_dir)

    summary = {
        "timestamp": dt.datetime.now().isoformat(timespec="seconds"),
        "web": {
            "updated": [r for r in web_results if r["status"] == "updated"],
            "unchanged": [r for r in web_results if r["status"] == "unchanged"],
            "blocked": [r for r in web_results if r["status"] == "blocked"],
            "failed": [r for r in web_results if r["status"] == "failed"],
        },
        "inbox": inbox_results,
        "indexed_sections": indexed,
    }
    log_path = kb_dir / "refresh_log.json"
    log_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print(
        f"Refresh complete | web updated={len(summary['web']['updated'])} "
        f"unchanged={len(summary['web']['unchanged'])} "
        f"blocked={len(summary['web']['blocked'])} "
        f"failed={len(summary['web']['failed'])} | "
        f"inbox={len(inbox_results)} | indexed_sections={indexed}"
    )
    for r in summary["web"]["blocked"]:
        print(f"  BLOCKED: {r['id']} ({r['url']}) — {r['reason']}. Existing manual preserved.")
    for r in summary["web"]["failed"]:
        print(f"  FAILED:  {r['id']} — {r['reason']}. Existing manual preserved.")
    for r in inbox_results:
        print(f"  INBOX:   {r['file']} -> {r['status']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
