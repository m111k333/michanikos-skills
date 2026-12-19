"""Accent-insensitive Greek/English search over Michanikos KB SQLite FTS5 index."""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
import unicodedata
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

DEFAULT_KB_DIR = Path.home() / "michanikos-kb"


_LATIN_TO_GREEK_ARTICLE = str.maketrans("ABEZHIKMNOPTX", "ΑΒΕΖΗΙΚΜΝΟΠΤΧ")


def normalize_article_num(num: str) -> str:
    """Normalize article numbers (trim, uppercase, map Latin lookalikes to Greek)."""
    return num.strip().upper().translate(_LATIN_TO_GREEK_ARTICLE)


def fold_text(text: str) -> str:
    """Lowercase, strip combining diacritics (Greek tonos), and normalize final sigma."""
    decomposed = unicodedata.normalize("NFD", text.lower())
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return stripped.replace("ς", "σ")


def tokenize_query(query: str) -> list[str]:
    return [tok for tok in re.findall(r"[\w]+", fold_text(query), re.UNICODE) if tok]


def _stem(token: str) -> str:
    return token[:-2] if len(token) >= 6 else token


def build_fts_expr(tokens: list[str], op: str = "AND", prefix: bool = False) -> str:
    parts = [
        f'"{_stem(t)}"*' if (prefix and len(t) >= 4) else f'"{t}"'
        for t in tokens
    ]
    return f" {op} ".join(parts)


def extract_relevant_excerpt(body: str, tokens: list[str], max_chars: int) -> str:
    """Return a window of paragraphs centered on the strongest query match."""
    if len(body) <= max_chars or not tokens:
        return body[:max_chars] + ("…" if len(body) > max_chars else "")
    paras = [p for p in body.split("\n\n") if p.strip()]
    if len(paras) <= 1:
        paras = [p for p in body.split("\n") if p.strip()]
    if len(paras) <= 1:
        return body[:max_chars] + "…"
    stems = list(dict.fromkeys(_stem(t) for t in tokens))
    scores = [
        sum(1 for s in stems if s in fold_text(p))
        for p in paras
    ]
    best = max(range(len(paras)), key=lambda i: scores[i])
    if scores[best] == 0:
        return body[:max_chars] + "…"
    lo = hi = best
    length = len(paras[best])
    while True:
        expanded = False
        if lo > 0 and length + len(paras[lo - 1]) + 2 <= max_chars:
            lo -= 1
            length += len(paras[lo]) + 2
            expanded = True
        if hi < len(paras) - 1 and length + len(paras[hi + 1]) + 2 <= max_chars:
            hi += 1
            length += len(paras[hi]) + 2
            expanded = True
        if not expanded:
            break
    sep = "\n\n" if "\n\n" in body else "\n"
    chunk = sep.join(paras[lo : hi + 1])
    if len(chunk) > max_chars:
        chunk = chunk[:max_chars]
    prefix = "…\n" if lo > 0 else ""
    suffix = "\n…" if hi < len(paras) - 1 else ""
    return f"{prefix}{chunk}{suffix}"


def run_search(
    kb_dir: Path,
    query: str | None = None,
    law_id: str | None = None,
    article: str | None = None,
    domain: str | None = None,
    limit: int = 5,
    body_chars: int = 2500,
) -> list[dict[str, Any]]:
    db_path = kb_dir / "index.sqlite"
    if not db_path.exists():
        raise FileNotFoundError(f"Index not found at {db_path}. Run kb_refresh.py --reindex-only first.")

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        where: list[str] = []
        params: list[Any] = []
        if law_id:
            where.append("law_id = ?")
            params.append(law_id)
        if article:
            where.append("article_num = ?")
            params.append(normalize_article_num(article))
        if domain:
            where.append("domain = ?")
            params.append(domain)

        tokens = tokenize_query(query) if query else []
        rows: list[sqlite3.Row] = []
        match_mode = "EXACT"

        if tokens:
            stages: list[tuple[str, bool, str]] = [
                ("AND", False, "AND"),
                ("AND", True, "PREFIX_AND"),
            ]
            if len(tokens) > 1:
                stages.append(("OR", True, "OR"))
            for op, prefix, label in stages:
                fts_expr = build_fts_expr(tokens, op=op, prefix=prefix)
                clauses = ["articles MATCH ?"] + where
                sql = (
                    "SELECT law_id, title, fek, domain, article_num, heading, body, last_refreshed, source, status_notes, "
                    "snippet(articles, 9, '[', ']', '...', 32) AS snippet "
                    "FROM articles WHERE " + " AND ".join(clauses) +
                    " ORDER BY CASE WHEN law_id LIKE '%n5306-2026%' THEN bm25(articles) * 1.25 ELSE bm25(articles) END LIMIT ?"
                )
                rows = conn.execute(sql, [fts_expr, *params, limit]).fetchall()
                if rows:
                    match_mode = label
                    break
        else:
            clause_sql = (" WHERE " + " AND ".join(where)) if where else ""
            sql = (
                "SELECT law_id, title, fek, domain, article_num, heading, body, last_refreshed, source, status_notes, "
                "substr(body, 1, 240) AS snippet "
                f"FROM articles{clause_sql} ORDER BY law_id, CAST(article_num AS INTEGER), article_num LIMIT ?"
            )
            rows = conn.execute(sql, [*params, limit]).fetchall()

        results: list[dict[str, Any]] = []
        for idx, r in enumerate(rows):
            item: dict[str, Any] = {
                "law_id": r["law_id"],
                "title": r["title"],
                "fek": r["fek"],
                "domain": r["domain"],
                "article_num": r["article_num"],
                "heading": r["heading"],
                "last_refreshed": r["last_refreshed"],
                "source": r["source"],
                "status_notes": r["status_notes"],
                "match_mode": match_mode,
                "snippet": r["snippet"],
            }
            if article or not query:
                item["body"] = r["body"]
            elif idx < 3 and body_chars > 0:
                item["body"] = extract_relevant_excerpt(r["body"] or "", tokens, body_chars)
            results.append(item)
        return results
    finally:
        conn.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Search Michanikos KB Greek law manuals.")
    parser.add_argument("--query", "-q", type=str, default=None, help="Free-text Greek or English query.")
    parser.add_argument("--law", type=str, default=None, help="Filter by law_id (e.g. nok-4067-2012).")
    parser.add_argument("--article", type=str, default=None, help="Filter by article number (e.g. 29).")
    parser.add_argument("--domain", type=str, default=None, help="Filter by domain.")
    parser.add_argument("--limit", type=int, default=5, help="Maximum results (default: 5).")
    parser.add_argument("--body-chars", type=int, default=2500, help="Max body chars included for top 3 query hits (default: 2500; 0 to disable).")
    parser.add_argument("--json", action="store_true", help="Output JSON.")
    parser.add_argument("--kb-dir", type=Path, default=DEFAULT_KB_DIR, help="Path to michanikos-kb directory.")
    args = parser.parse_args()

    try:
        results = run_search(
            kb_dir=args.kb_dir,
            query=args.query,
            law_id=args.law,
            article=args.article,
            domain=args.domain,
            limit=args.limit,
            body_chars=args.body_chars,
        )
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return 0

    if not results:
        print("No matching articles found in local KB.")
        return 0

    for i, r in enumerate(results, 1):
        print(
            f"{i}. [{r['law_id']}] {r['heading']} | {r['fek']} | "
            f"source={r['source']} | match={r['match_mode']} | refreshed={r['last_refreshed']}"
        )
        print(f"   {r.get('body') if args.article else r['snippet']}")
        if r.get("status_notes"):
            print(f"   NOTE: {r['status_notes']}")
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
