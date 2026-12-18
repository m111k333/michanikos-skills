"""Automated tests for Michanikos KB scripts (calc.py, kb_refresh.py, kb_search.py)."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import pymupdf

KB_DIR = Path.home() / "michanikos-kb"
SCRIPTS = KB_DIR / "scripts"
CALC = SCRIPTS / "calc.py"
REFRESH = SCRIPTS / "kb_refresh.py"
SEARCH = SCRIPTS / "kb_search.py"


def run_json(cmd: list[str]) -> dict | list:
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", check=True)
    return json.loads(proc.stdout)


class TestCalc(unittest.TestCase):
    def test_nok_envelope_and_checks(self) -> None:
        data = run_json([
            sys.executable, str(CALC), "--json", "nok",
            "--plot-area", "500", "--sd", "0.8", "--coverage-pct", "60", "--height", "12",
            "--proposed-building", "380", "--proposed-coverage", "310", "--proposed-planted", "140",
        ])
        r = data["results"]
        self.assertEqual(r["max_building_sqm"], 400.0)
        self.assertEqual(r["max_coverage_sqm"], 300.0)
        self.assertEqual(r["mandatory_uncovered_sqm"], 200.0)
        self.assertAlmostEqual(r["min_planted_sqm"], 133.33, places=2)
        self.assertEqual(r["D_meters"], 4.2)
        self.assertEqual(r["d_meters"], 3.1)
        self.assertEqual(r["check_building"], "PASS")
        self.assertEqual(r["check_coverage"], "FAIL")
        self.assertEqual(r["check_planted"], "PASS")

    def test_avthaireta_cat1_and_cat4(self) -> None:
        cat1 = run_json([
            sys.executable, str(CALC), "--json", "avthaireta",
            "--area", "80", "--zone-price", "1200", "--category", "1",
        ])
        self.assertEqual(cat1["results"]["paravolo_eur"], 250.0)
        self.assertEqual(cat1["results"]["gross_fine_eur"], 0.0)
        self.assertEqual(cat1["results"]["total_payable_eur"], 250.0)

        cat4 = run_json([
            sys.executable, str(CALC), "--json", "avthaireta",
            "--area", "20", "--zone-price", "1000", "--category", "4",
            "--use-factor", "0.5", "--age-factor", "0.8", "--payment", "lump",
        ])
        # 20 * 1000 * 0.15 * 0.5 * 0.8 = 1200; lump -20% = 960
        self.assertEqual(cat4["results"]["gross_fine_eur"], 1200.0)
        self.assertEqual(cat4["results"]["discount_pct"], 20)
        self.assertEqual(cat4["results"]["net_fine_eur"], 960.0)

    def test_permit_classification_and_escalation(self) -> None:
        art30 = run_json([sys.executable, str(CALC), "--json", "permit", "--work-type", "painting-no-scaffold"])
        self.assertIn("Άρθρο 30", art30["results"]["permit_classification"])

        eedmk = run_json([
            sys.executable, str(CALC), "--json", "permit",
            "--work-type", "interior-layout-change", "--budget", "18000",
        ])
        self.assertIn("ΕΕΔΜΚ", eedmk["results"]["permit_classification"])

        escalated = run_json([
            sys.executable, str(CALC), "--json", "permit",
            "--work-type", "interior-layout-change", "--budget", "30000",
            "--ika-table", "2", "--ika-area", "100",
        ])
        self.assertIn("Άδεια Δόμησης", escalated["results"]["permit_classification"])
        self.assertEqual(escalated["results"]["ika_estimated_workdays"], 45.0)

    def test_parking_and_amea_ramp(self) -> None:
        ok = run_json([
            sys.executable, str(CALC), "--json", "parking-amea",
            "--region", "attica", "--use", "residential", "--area", "250",
            "--ramp-rise", "0.5", "--ramp-run", "10.0", "--ramp-width", "1.5", "--landing-length", "1.6",
        ])
        self.assertEqual(ok["results"]["required_parking_spaces"], 3)
        self.assertEqual(ok["results"]["ramp_slope_pct"], 5.0)
        self.assertTrue(ok["results"]["ramp_slope_check"].startswith("PASS"))
        self.assertTrue(ok["results"]["ramp_width_check"].startswith("PASS"))
        self.assertTrue(ok["results"]["landing_length_check"].startswith("PASS"))

        fail = run_json([
            sys.executable, str(CALC), "--json", "parking-amea",
            "--region", "other", "--use", "retail", "--area", "120",
            "--ramp-rise", "1.0", "--ramp-run", "10.0", "--ramp-width", "1.0", "--landing-length", "1.2",
        ])
        self.assertEqual(fail["results"]["ramp_slope_check"], "FAIL")
        self.assertTrue(fail["results"]["ramp_width_check"].startswith("FAIL"))
        self.assertTrue(fail["results"]["landing_length_check"].startswith("FAIL"))

    def test_tee_fees_and_xml(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            xml_path = Path(tmp) / "project.xml"
            data = run_json([
                sys.executable, str(CALC), "--json", "tee-fees",
                "--area", "200", "--project-title", "Κατοικία", "--kaek", "050010101001",
                "--xml-out", str(xml_path),
            ])
            self.assertTrue(xml_path.exists())
            tree = ET.parse(xml_path)
            root = tree.getroot()
            self.assertEqual(root.tag, "EAdeiesProject")
            self.assertEqual(root.findtext("Title"), "Κατοικία")
            self.assertEqual(root.findtext("KAEK"), "050010101001")
            self.assertGreater(data["results"]["total_statutory_fee_eur"], 0)

    def test_efka_pinakas1_and_levies(self) -> None:
        efka = run_json([
            sys.executable, str(CALC), "--json", "efka-pinakas1",
            "--area", "100", "--usage", "residential", "--daily-cost", "80",
        ])
        er = efka["results"]
        self.assertEqual(er["total_workdays"], 135)
        self.assertEqual(er["sum_phase_workdays"], er["total_workdays"])
        self.assertEqual(sum(p["workdays"] for p in er["phases"]), 135)
        self.assertEqual(er["estimated_total_efka_eur"], 10800.0)

        lev10 = run_json([
            sys.executable, str(CALC), "--json", "levies",
            "--budget", "100000", "--fee", "5000", "--fem-rate", "10",
        ])
        lr = lev10["results"]
        self.assertEqual(lr["fem_eur"], 500.0)
        self.assertEqual(lr["vat_eur"], 1200.0)
        self.assertEqual(lr["fee_gross_eur"], 6200.0)
        self.assertEqual(lr["kh_psifisma_eur"], 200.0)
        self.assertEqual(lr["municipality_eur"], 50.0)

        lev4 = run_json([
            sys.executable, str(CALC), "--json", "levies",
            "--budget", "50000", "--fee", "2000", "--fem-rate", "4", "--no-tee-levy",
        ])
        self.assertEqual(lev4["results"]["fem_eur"], 80.0)
        self.assertEqual(lev4["results"]["tee_levy_eur"], 0.0)

    def test_xiliosta_exact_1000_and_csv(self) -> None:
        units = [
            {"name": "Ι1", "floor": 0, "area": 80, "weight": 1.0},
            {"name": "Α1", "floor": 1, "area": 100, "weight": 1.05},
            {"name": "Β1", "floor": 2, "area": 100, "weight": 1.1},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "xiliosta.csv"
            data = run_json([
                sys.executable, str(CALC), "--json", "xiliosta",
                "--units", json.dumps(units, ensure_ascii=False),
                "--csv-out", str(csv_path),
            ])
            sums = data["results"]["sums"]
            self.assertEqual(sums["pososto_oikopedou"], 1000.0)
            self.assertEqual(sums["koinochrista"], 1000.0)
            self.assertEqual(sums["anelkystiras"], 1000.0)
            self.assertEqual(sums["psifoi"], 1000)
            # Ground floor unit gets 0.0 elevator share
            self.assertEqual(data["results"]["units"][0]["anelkystiras"], 0.0)
            # CSV exists with UTF-8 BOM
            raw_bytes = csv_path.read_bytes()
            self.assertTrue(raw_bytes.startswith(b"\xef\xbb\xbf"))
            self.assertIn("Οριζόντια Ιδιοκτησία", raw_bytes.decode("utf-8-sig"))

    def test_avthaireta_cat5_warning_and_tee_fees_no_tsmede(self) -> None:
        cat5 = run_json([
            sys.executable, str(CALC), "--json", "avthaireta",
            "--area", "30", "--zone-price", "1000", "--category", "5",
        ])
        joined_notes = " ".join(cat5["notes"])
        self.assertIn("30.09.2020", joined_notes)
        self.assertIn("Κατηγορίας 5", joined_notes)

        tee_default = run_json([sys.executable, str(CALC), "--json", "tee-fees", "--area", "150"])
        self.assertEqual(tee_default["results"]["tsmede_emp_3pct_eur"], 0.0)

        tee_legacy = run_json([
            sys.executable, str(CALC), "--json", "tee-fees", "--area", "150", "--include-legacy-tsmede",
        ])
        self.assertGreater(tee_legacy["results"]["tsmede_emp_3pct_eur"], 0.0)


class TestRefreshAndSearch(unittest.TestCase):
    def test_inbox_ingest_md_pdf_and_greek_fts5(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            kb = Path(tmp) / "kb"
            inbox = kb / "inbox"
            manuals = kb / "manuals"
            inbox.mkdir(parents=True)
            manuals.mkdir(parents=True)

            # Synthetic Markdown manual in inbox
            (inbox / "sample_law.md").write_text(
                "Άρθρο 12 — Κάλυψη και Δόμηση\nΗ μέγιστη κάλυψη και η δόμηση ελέγχονται με Ν.4495/2017.\n",
                encoding="utf-8",
            )
            # Synthetic PDF in inbox created with PyMuPDF
            pdf_path = inbox / "avthaireta_note.pdf"
            doc = pymupdf.open()
            page = doc.new_page()
            page.insert_text((72, 72), "Arthro 96 — Avthaireta\nTest PDF content for N.4495/2017 fine rules.")
            doc.save(pdf_path)
            doc.close()

            proc = subprocess.run(
                [sys.executable, str(REFRESH), "--inbox-only", "--kb-dir", str(kb)],
                capture_output=True, text=True, encoding="utf-8", check=True,
            )
            self.assertIn("inbox=2", proc.stdout)
            self.assertTrue((kb / "index.sqlite").exists())
            self.assertTrue((manuals / "inbox-sample-law.md").exists())
            self.assertTrue((manuals / "inbox-avthaireta-note.md").exists())

            # Accent-insensitive Greek search: "δομηση" matches "δόμηση"
            hits = run_json([sys.executable, str(SEARCH), "--kb-dir", str(kb), "--json", "--query", "δομηση"])
            self.assertGreaterEqual(len(hits), 1)
            self.assertEqual(hits[0]["law_id"], "inbox-sample-law")
            self.assertEqual(hits[0]["article_num"], "12")

            # Punctuation-safe query
            hits_p = run_json([sys.executable, str(SEARCH), "--kb-dir", str(kb), "--json", "--query", "Ν.4495/2017"])
            self.assertGreaterEqual(len(hits_p), 1)

            # Exact lookup by law + article
            exact = run_json([
                sys.executable, str(SEARCH), "--kb-dir", str(kb), "--json",
                "--law", "inbox-sample-law", "--article", "12",
            ])
            self.assertEqual(len(exact), 1)
            self.assertIn("κάλυψη", exact[0]["body"])
            self.assertEqual(exact[0]["match_mode"], "EXACT")

            # Prefix search for Greek inflections
            pref = run_json([sys.executable, str(SEARCH), "--kb-dir", str(kb), "--json", "--query", "καλυψ"])
            self.assertGreaterEqual(len(pref), 1)
            self.assertEqual(pref[0]["match_mode"], "PREFIX_AND")

            # Loose multi-word OR fallback reports match_mode="OR"
            loose = run_json([
                sys.executable, str(SEARCH), "--kb-dir", str(kb), "--json",
                "--query", "καλυψη ανυπαρκτηλεξη",
            ])
            self.assertGreaterEqual(len(loose), 1)
            self.assertEqual(loose[0]["match_mode"], "OR")

    def test_clean_pdf_text_cmap_and_spa_guard(self) -> None:
        if str(SCRIPTS) not in sys.path:
            sys.path.insert(0, str(SCRIPTS))
        import kb_refresh

        broken = "ΆÃθÃο 1 ΣκοπόÄ " + ("ÃÄ" * 6)
        cleaned = kb_refresh.clean_pdf_text(broken)
        self.assertNotIn("Ã", cleaned)
        self.assertNotIn("Ä", cleaned)
        self.assertTrue(cleaned.startswith("Άρθρο 1 Σκοπός "))

        self.assertTrue(kb_refresh.is_blocked_html(403, "<html>Forbidden</html>"))
        self.assertTrue(kb_refresh.is_blocked_html(200, "<html>Just a moment... cf-browser-verification</html>"))
        self.assertFalse(kb_refresh.is_blocked_html(200, "<html><body>Άρθρο 1 — Πεδίο</body></html>"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
