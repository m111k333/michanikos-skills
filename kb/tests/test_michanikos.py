"""Automated tests for Michanikos KB scripts (calc.py, kb_refresh.py, kb_search.py)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import pymupdf

KB_DIR = Path(os.environ.get("MICHANIKOS_KB_DIR", Path(__file__).resolve().parents[1]))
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

        cat3 = run_json([
            sys.executable, str(CALC), "--json", "avthaireta",
            "--area", "150", "--zone-price", "1000", "--category", "3",
        ])
        self.assertEqual(cat3["results"]["paravolo_eur"], 250.0)
        self.assertEqual(cat3["results"]["total_payable_eur"], 250.0)

        zero_park = run_json([
            sys.executable, str(CALC), "--json", "parking-amea",
            "--region", "attica", "--use", "residential", "--area", "0",
        ])
        self.assertEqual(zero_park["results"]["required_parking_spaces"], 0)

        bad_ramp = subprocess.run(
            [
                sys.executable, str(CALC), "--json", "parking-amea",
                "--region", "attica", "--use", "residential", "--area", "100",
                "--ramp-rise", "0.5", "--ramp-run", "0",
            ],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertNotEqual(bad_ramp.returncode, 0)

    def test_audit_fixes_validation_cat2_efka_and_tee_levy(self) -> None:
        # Category 2 auto-applies statutory age_factor=0.15
        cat2 = run_json([
            sys.executable, str(CALC), "--json", "avthaireta",
            "--area", "50", "--zone-price", "1000", "--category", "2",
        ])
        self.assertEqual(cat2["inputs"]["age_factor"], 0.15)
        self.assertEqual(cat2["results"]["gross_fine_eur"], 562.5)

        # permit --ika-table 1 matches efka-pinakas1 residential (1.35, ceil)
        perm_t1 = run_json([
            sys.executable, str(CALC), "--json", "permit",
            "--work-type", "new-building", "--ika-table", "1", "--ika-area", "100",
        ])
        efka_t1 = run_json([
            sys.executable, str(CALC), "--json", "efka-pinakas1",
            "--area", "100", "--usage", "residential",
        ])
        self.assertEqual(perm_t1["results"]["ika_estimated_workdays"], efka_t1["results"]["total_workdays"])
        self.assertEqual(perm_t1["results"]["ika_estimated_workdays"], 135)

        # TEE levy defaults to 0.0 in both tee-fees and levies; opt-in matches 2.048%
        tee_def = run_json([sys.executable, str(CALC), "--json", "tee-fees", "--area", "150"])
        self.assertEqual(tee_def["results"]["tee_2pct_eur"], 0.0)
        tee_opt = run_json([sys.executable, str(CALC), "--json", "tee-fees", "--area", "150", "--include-legacy-tee-levy"])
        self.assertAlmostEqual(
            tee_opt["results"]["tee_2pct_eur"],
            round(tee_opt["results"]["total_statutory_fee_eur"] * 0.02048, 2),
            places=2,
        )
        lev_def = run_json([sys.executable, str(CALC), "--json", "levies", "--budget", "100000", "--fee", "5000"])
        self.assertEqual(lev_def["results"]["tee_levy_eur"], 0.0)
        lev_opt = run_json([
            sys.executable, str(CALC), "--json", "levies", "--budget", "100000", "--fee", "5000", "--tee-rate", "0.02048",
        ])
        self.assertEqual(lev_opt["results"]["tee_levy_eur"], 102.4)

        # Negative plot area rejected
        bad_nok = subprocess.run(
            [sys.executable, str(CALC), "--json", "nok", "--plot-area", "-100", "--sd", "0.8", "--height", "9"],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertNotEqual(bad_nok.returncode, 0)

    def test_eadeies_form_saves_xml_to_downloads(self) -> None:
        import threading
        import urllib.request

        if str(SCRIPTS) not in sys.path:
            sys.path.insert(0, str(SCRIPTS))
        import eadeies_form

        with tempfile.TemporaryDirectory() as tmp:
            server = eadeies_form.create_server(
                out_dir=Path(tmp),
                prefills={"city": "ΘΕΣΣΑΛΟΝΙΚΗ"},
                idle_seconds=0,
            )
            port = server.server_address[1]
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    page = resp.read().decode("utf-8")
                    self.assertIn("Αίτηση e-Άδειες σε XML", page)
                    self.assertIn("ΘΕΣΣΑΛΟΝΙΚΗ", page)

                payload = json.dumps(
                    {
                        "city": "ΘΕΣΣΑΛΟΝΙΚΗ",
                        "tk": "54636",
                        "plot_area": "412,50",
                        "owner": "ΠΑΠΑΔΟΠΟΥΛΟΥ",
                        "share": "100%",
                    },
                    ensure_ascii=False,
                ).encode("utf-8")
                bad_req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/save",
                    data=payload,
                    headers={"Content-Type": "text/plain"},
                    method="POST",
                )
                import urllib.error
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(bad_req, timeout=5)
                self.assertEqual(ctx.exception.code, 415)

                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/save",
                    data=payload,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    result = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(result["ok"])
                saved = Path(result["path"])
                self.assertTrue(saved.exists())
                self.assertEqual(saved.parent.resolve(), Path(tmp).resolve())
                root = ET.parse(saved).getroot()
                self.assertEqual(root.findtext("OwnerName"), "ΠΑΠΑΔΟΠΟΥΛΟΥ")
                self.assertEqual(root.findtext("TK"), "54636")
            finally:
                server.shutdown()
                server.server_close()
                t.join(timeout=5)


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
            (kb / "registry.yaml").write_text(
                "laws:\n- id: inbox-sample-law\n  status_notes: TEST_STATUS_NOTE\n",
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
            self.assertEqual(hits[0]["status_notes"], "TEST_STATUS_NOTE")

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

            # Highlighted snippet comes from indexed search_text (contains [ and ])
            self.assertIn("[", hits[0]["snippet"])
            self.assertIn("]", hits[0]["snippet"])

            # Lettered article lookup normalizes case and Latin lookalikes
            (inbox / "alpha_law.md").write_text(
                "Άρθρο 34Α — Ειδική διάταξη\nΚείμενο για δοκιμή αντιστοίχισης.\n",
                encoding="utf-8",
            )
            subprocess.run(
                [sys.executable, str(REFRESH), "--inbox-only", "--kb-dir", str(kb)],
                capture_output=True, text=True, encoding="utf-8", check=True,
            )
            for art_variant in ("34Α", "34α", "34A", "34a"):
                res = run_json([
                    sys.executable, str(SEARCH), "--kb-dir", str(kb), "--json",
                    "--law", "inbox-alpha-law", "--article", art_variant,
                ])
                self.assertEqual(len(res), 1, f"Failed for variant {art_variant}")

            # Active Code precedence: n5306-2026 outranks older law on identical matching text
            same_text = "Άρθρο 387 — Υπολογισμός προστίμου\nΕιδική διάταξη τακτοποίησης κατοικίας με συντελεστή δεκαπέντε.\n"
            (inbox / "old_law.md").write_text(same_text, encoding="utf-8")
            (inbox / "n5306_2026_test.md").write_text(same_text, encoding="utf-8")
            subprocess.run(
                [sys.executable, str(REFRESH), "--inbox-only", "--kb-dir", str(kb)],
                capture_output=True, text=True, encoding="utf-8", check=True,
            )
            ranked = run_json([
                sys.executable, str(SEARCH), "--kb-dir", str(kb), "--json",
                "--query", "τακτοποίησης κατοικίας δεκαπέντε",
            ])
            self.assertGreaterEqual(len(ranked), 2)
            self.assertIn("n5306-2026", ranked[0]["law_id"])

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

    def test_search_excerpt_and_greek_stemming(self) -> None:
        if str(SCRIPTS) not in sys.path:
            sys.path.insert(0, str(SCRIPTS))
        import kb_search

        self.assertEqual(
            kb_search.build_fts_expr(["διαφορετικο", "συντελεστη"], prefix=True),
            '"διαφορετι"* AND "συντελεσ"*',
        )
        filler = "Γενικό κείμενο παραγράφου χωρίς το ζητούμενο όρο. " * 20
        target = "Σε οικόπεδο με πρόσωπο σε δύο δρόμους με διαφορετικούς συντελεστές δόμησης εφαρμόζεται μέσος όρος."
        long_body = "\n\n".join([filler] * 4 + [target] + [filler] * 2)
        self.assertGreater(len(long_body), 5000)
        excerpt = kb_search.extract_relevant_excerpt(
            long_body,
            kb_search.tokenize_query("οικόπεδο πρόσωπο διαφορετικό συντελεστή"),
            max_chars=1500,
        )
        self.assertIn("διαφορετικούς συντελεστές δόμησης", excerpt)
        self.assertLessEqual(len(excerpt), 1520)

    def test_needs_ocr_detection(self) -> None:
        if str(SCRIPTS) not in sys.path:
            sys.path.insert(0, str(SCRIPTS))
        import kb_refresh

        self.assertTrue(kb_refresh.needs_ocr(""))
        self.assertTrue(kb_refresh.needs_ocr("\x07\x08\x0f\x0c\x13" * 30))
        self.assertTrue(kb_refresh.needs_ocr("ÅÖÇÌÅÑÉÓÔÇÓ" * 20))
        self.assertFalse(
            kb_refresh.needs_ocr(
                "Άρθρο 1 — Σκοπός και πεδίο εφαρμογής του παρόντος νόμου για τη δόμηση και την ασφάλεια των κτιρίων." * 2
            )
        )
        self.assertFalse(
            kb_refresh.needs_ocr(
                "Arthro 96 — Avthaireta. Test PDF content for N.4495/2017 fine rules and permit compliance checks." * 2
            )
        )

    def test_live_manuals_greek_quality(self) -> None:
        import re

        if str(SCRIPTS) not in sys.path:
            sys.path.insert(0, str(SCRIPTS))
        import kb_refresh

        manuals_dir = KB_DIR / "manuals"
        bad: list[str] = []
        for md_path in sorted(manuals_dir.glob("*.md")):
            raw = md_path.read_text(encoding="utf-8")
            _, body = kb_refresh.parse_frontmatter(raw)
            non_ws = re.sub(r"\s+", "", body)
            n = len(non_ws)
            if n == 0:
                bad.append(f"{md_path.name}: empty body")
                continue
            ctrl_ratio = len(re.findall(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", non_ws)) / n
            if ctrl_ratio > 0.01:
                bad.append(f"{md_path.name}: control-char ratio {ctrl_ratio:.3f} > 0.01")
            if n >= 1000:
                greek_ratio = len(re.findall(r"[\u0370-\u03ff]", non_ws)) / n
                if greek_ratio < 0.30:
                    bad.append(f"{md_path.name}: Greek ratio {greek_ratio:.3f} < 0.30")
        self.assertEqual(bad, [], "Corrupt or garbled manuals detected:\n" + "\n".join(bad))

    def test_web_refresh_fallback_and_catalog_diff(self) -> None:
        import httpx

        if str(SCRIPTS) not in sys.path:
            sys.path.insert(0, str(SCRIPTS))
        import kb_refresh

        valid_html = (
            "<html><body><main>"
            "<h1>Νόμος Δοκιμής</h1>"
            "<p>Άρθρο 1 — Πεδίο εφαρμογής</p>"
            + ("Κείμενο δοκιμής για την επαλήθευση της διαδικασίας ανανέωσης από δημόσια πηγή. " * 12)
            + "</main></body></html>"
        )
        cat_html_v1 = (
            "<html><body><p>Ενημέρωση καταλόγου: 10 Δεκεμβρίου 2026</p>"
            "<div id='kodikas'><ul><li>Ν. 4067/2012</li><li>Ν. 4495/2017</li></ul></div>"
            "</body></html>"
        )
        cat_html_v2 = (
            "<html><body><p>Ενημέρωση καταλόγου: 19 Δεκεμβρίου 2026</p>"
            "<div id='kodikas'><ul><li>Ν. 4067/2012</li><li>Ν. 5306/2026</li></ul></div>"
            "</body></html>"
        )

        phase = {"mode": "first"}

        def handler(request: httpx.Request) -> httpx.Response:
            url = str(request.url)
            if url == "https://blocked.example/law":
                return httpx.Response(403, text="Forbidden")
            if url == "https://good.example/law":
                if phase["mode"] == "all_blocked":
                    return httpx.Response(403, text="Forbidden")
                return httpx.Response(200, text=valid_html)
            if url == kb_refresh.CATALOG_URL:
                return httpx.Response(200, text=cat_html_v1 if phase["mode"] == "first" else cat_html_v2)
            return httpx.Response(404, text="Not found")

        with tempfile.TemporaryDirectory() as tmp:
            kb = Path(tmp) / "kb"
            (kb / "manuals").mkdir(parents=True)
            entry = {
                "id": "test-law",
                "title": "Test Law",
                "domain": "core_urban",
                "fek": "ΦΕΚ Α 1/2026",
                "urls": ["https://blocked.example/law", "https://good.example/law"],
            }
            with httpx.Client(transport=httpx.MockTransport(handler)) as client:
                r1 = kb_refresh.refresh_web_law(client, kb, entry)
                self.assertEqual(r1["status"], "updated")
                self.assertEqual(r1["url"], "https://good.example/law")
                manual_path = kb / "manuals" / "test-law.md"
                saved_text = manual_path.read_text(encoding="utf-8")

                r2 = kb_refresh.refresh_web_law(client, kb, entry)
                self.assertEqual(r2["status"], "unchanged")

                phase["mode"] = "all_blocked"
                r3 = kb_refresh.refresh_web_law(client, kb, entry)
                self.assertEqual(r3["status"], "blocked")
                self.assertEqual(manual_path.read_text(encoding="utf-8"), saved_text)

                phase["mode"] = "first"
                c1 = kb_refresh.check_michanikosgpt_catalog(kb, client)
                self.assertEqual(c1["status"], "ok")
                self.assertTrue(c1["initial_snapshot"])
                self.assertEqual(c1["total"], 2)

                phase["mode"] = "second"
                c2 = kb_refresh.check_michanikosgpt_catalog(kb, client)
                self.assertEqual(c2["status"], "ok")
                self.assertEqual(c2["added_count"], 1)
                self.assertEqual(c2["removed_count"], 1)
                diff_text = (kb / "catalog_diff.md").read_text(encoding="utf-8")
                self.assertIn("Ν. 5306/2026", diff_text)
                self.assertIn("Ν. 4495/2017", diff_text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
