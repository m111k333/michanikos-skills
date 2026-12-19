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


def fold_text(text: str) -> str:
    """Lowercase, strip combining diacritics (Greek tonos), and normalize final sigma."""
    decomposed = unicodedata.normalize("NFD", text.lower())
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return stripped.replace("ς", "σ")


def tokenize_query(query: str) -> list[str]:
    return [tok for tok in re.findall(r"[\w]+", fold_text(query), re.UNICODE) if tok]


def build_fts_expr(tokens: list[str], op: str = "AND", prefix: bool = False) -> str:
    parts = [f'"{t}"*' if (prefix and len(t) >= 4) else f'"{t}"' for t in tokens]
    return f" {op} ".join(parts)


def run_search(
    kb_dir: Path,
    query: str | None = None,
    law_id: str | None = None,
    article: str | None = None,
    domain: str | None = None,
    limit: int = 8,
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
            params.append(article)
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
                    "snippet(articles, 6, '[', ']', '...', 32) AS snippet "
                    "FROM articles WHERE " + " AND ".join(clauses) + " ORDER BY bm25(articles) LIMIT ?"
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
        for r in rows:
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
    parser.add_argument("--limit", type=int, default=8, help="Maximum results (default: 8).")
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
