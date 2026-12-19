"""Tiny zero-dependency local browser form for Αίτηση e-Άδειες σε XML.

Binds 127.0.0.1 on a free port, opens in the default browser, saves XML directly
into Downloads (or --out-dir), shows a centered green Downloaded checkmark, and
shuts down automatically after idle timeout.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import sys
import threading
import time
import webbrowser
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


def _slug(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9Α-Ωα-ωάέήίόύώΆΈΉΊΌΎΏ_-]+", "-", value.strip()).strip("-")
    return cleaned[:40] or dt.datetime.now().strftime("%Y%m%d-%H%M%S")


def build_xml_bytes(data: dict[str, Any]) -> bytes:
    root = ET.Element("EAdeiesProject")
    ET.SubElement(root, "GeneratedAt").text = dt.datetime.now().isoformat(timespec="seconds")
    field_map = [
        ("title", "Title"),
        ("permit_type", "PermitType"),
        ("ydom", "YDOM"),
        ("city", "City"),
        ("tk", "TK"),
        ("address", "Address"),
        ("kaek", "KAEK"),
        ("plot_area", "PlotAreaSqm"),
        ("sd", "BuildingFactorSD"),
        ("coverage_pct", "CoveragePct"),
        ("proposed_building", "ProposedBuildingSqm"),
        ("proposed_coverage", "ProposedCoverageSqm"),
        ("floors", "Floors"),
        ("height", "HeightM"),
        ("main_use", "MainUse"),
        ("parking_spaces", "ParkingSpaces"),
        ("amea", "AMEARequired"),
        ("owner", "OwnerName"),
        ("afm", "OwnerAFM"),
        ("share", "OwnershipShare"),
        ("email", "OwnerEmail"),
        ("phone", "OwnerPhone"),
        ("engineer", "EngineerName"),
        ("notes", "Notes"),
    ]
    for key, tag in field_map:
        val = str(data.get(key, "") or "").strip()
        if val:
            ET.SubElement(root, tag).text = val
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def save_xml_file(out_dir: Path, data: dict[str, Any]) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    base_name = _slug(str(data.get("title") or data.get("owner") or data.get("kaek") or ""))
    filename = f"e-adeies-{base_name}.xml"
    out_path = out_dir / filename
    counter = 2
    while out_path.exists():
        out_path = out_dir / f"e-adeies-{base_name}-{counter}.xml"
        counter += 1
    out_path.write_bytes(build_xml_bytes(data))
    return out_path


def render_html(prefills: dict[str, str]) -> str:
    def p(key: str) -> str:
        return html.escape(prefills.get(key, ""), quote=True)

    return f"""<!DOCTYPE html>
<html lang="el">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Αίτηση e-Άδειες σε XML</title>
  <style>
    :root {{
      --bg: #0f1115;
      --card: #161920;
      --input: #0d1016;
      --border: #2a303c;
      --text: #eef1f6;
      --muted: #8b94a5;
      --accent: #3b82f6;
      --success: #22c55e;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0; padding: 28px 16px;
      background: var(--bg); color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      display: flex; justify-content: center;
    }}
    .wrap {{ width: 100%; max-width: 720px; }}
    .hdr {{ display: flex; align-items: center; gap: 12px; margin-bottom: 18px; }}
    .badge {{
      width: 40px; height: 40px; border-radius: 10px;
      background: #1b283d; color: #7cb3ff;
      display: grid; place-items: center; font-weight: 700; font-size: 15px;
    }}
    h1 {{ margin: 0; font-size: 20px; }}
    .sub {{ margin: 2px 0 0; color: var(--muted); font-size: 13px; }}
    .card {{
      background: var(--card); border: 1px solid var(--border);
      border-radius: 14px; padding: 22px;
    }}
    .steps {{
      display: grid; grid-template-columns: repeat(3, 1fr);
      gap: 8px; margin-bottom: 22px; position: relative;
    }}
    .step {{
      background: none; border: none; color: var(--muted);
      cursor: pointer; text-align: center; padding: 6px 4px; font-size: 12px;
    }}
    .dot {{
      width: 26px; height: 26px; border-radius: 999px; margin: 0 auto 6px;
      border: 2px solid var(--border); display: grid; place-items: center;
      font-size: 12px; font-weight: 700; background: var(--bg); color: var(--muted);
    }}
    .step.active {{ color: var(--text); font-weight: 600; }}
    .step.active .dot {{ border-color: var(--accent); background: #172542; color: #93c5fd; }}
    .step.done .dot {{ border-color: var(--success); background: #102a1a; color: var(--success); }}
    .pane {{ display: none; }}
    .pane.active {{ display: block; }}
    .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }}
    .span2 {{ grid-column: 1 / -1; }}
    label {{
      display: block; font-size: 12px; color: var(--muted); margin-bottom: 6px;
    }}
    input, select, textarea {{
      width: 100%; background: var(--input); color: var(--text);
      border: 1px solid var(--border); border-radius: 10px;
      padding: 10px 12px; font-size: 14px; outline: none;
    }}
    input:focus, select:focus, textarea:focus {{ border-color: var(--accent); }}
    textarea {{ min-height: 70px; resize: vertical; }}
    .actions {{
      display: flex; justify-content: space-between; align-items: center;
      margin-top: 22px; padding-top: 16px; border-top: 1px solid var(--border);
      gap: 10px;
    }}
    .btn {{
      border: 1px solid var(--border); background: #1f2430; color: var(--text);
      padding: 10px 16px; border-radius: 10px; cursor: pointer; font-size: 14px; font-weight: 600;
    }}
    .btn-primary {{ background: var(--accent); border-color: var(--accent); color: #fff; }}
    .btn-save {{ background: var(--success); border-color: var(--success); color: #052e16; }}
    .btn:disabled {{ opacity: 0.4; cursor: default; }}
    .note {{ margin-top: 12px; font-size: 12px; color: var(--muted); text-align: center; }}
    .err {{ color: #f87171; font-size: 13px; margin-top: 10px; min-height: 18px; }}
    .overlay {{
      position: fixed; inset: 0; background: rgba(0, 0, 0, 0.72);
      display: none; place-items: center; z-index: 50; padding: 16px;
    }}
    .overlay.show {{ display: grid; }}
    .modal {{
      background: var(--card); border: 1px solid var(--success);
      border-radius: 16px; padding: 28px 34px; text-align: center; max-width: 420px; width: 100%;
    }}
    .check {{
      width: 68px; height: 68px; border-radius: 999px;
      background: rgba(34, 197, 94, 0.14); border: 2px solid var(--success);
      color: var(--success); font-size: 36px; display: grid; place-items: center;
      margin: 0 auto 14px;
    }}
    .modal h2 {{ margin: 0 0 6px; font-size: 22px; color: var(--success); }}
    .modal p {{ margin: 4px 0; color: var(--muted); font-size: 13px; word-break: break-all; }}
    @media (max-width: 560px) {{ .grid {{ grid-template-columns: 1fr; }} }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="hdr">
      <div class="badge">&lt;/&gt;</div>
      <div>
        <h1>Αίτηση e-Άδειες σε XML</h1>
        <p class="sub">Τοπική σύνοψη μεταδεδομένων — αποθηκεύεται απευθείας στον φάκελο Downloads</p>
      </div>
    </div>

    <form id="f" class="card">
      <div class="steps">
        <button type="button" class="step active" data-step="0"><span class="dot">1</span>Βασικά Στοιχεία</button>
        <button type="button" class="step" data-step="1"><span class="dot">2</span>Δόμηση / Χρήσεις / Στάθμευση</button>
        <button type="button" class="step" data-step="2"><span class="dot">3</span>Στοιχεία κυρίου του έργου</button>
      </div>

      <div class="pane active" data-pane="0">
        <div class="grid">
          <div class="span2">
            <label for="title">Τίτλος Έργου</label>
            <input id="title" name="title" value="{p('title')}" placeholder="π.χ. Ανέγερση διώροφης κατοικίας">
          </div>
          <div>
            <label for="permit_type">Είδος Πράξης</label>
            <select id="permit_type" name="permit_type">
              <option>Οικοδομική Άδεια Κατ. 3</option>
              <option>Οικοδομική Άδεια Κατ. 2</option>
              <option>Οικοδομική Άδεια Κατ. 1</option>
              <option>ΕΕΔΜΚ</option>
              <option>Αναθεώρηση</option>
              <option>Ενημέρωση</option>
            </select>
          </div>
          <div>
            <label for="ydom">ΥΔΟΜ</label>
            <input id="ydom" name="ydom" placeholder="π.χ. ΥΔΟΜ Δήμου Θεσσαλονίκης">
          </div>
          <div>
            <label for="city">Πόλη / Οικισμός</label>
            <input id="city" name="city" value="{p('city')}" placeholder="ΘΕΣΣΑΛΟΝΙΚΗ">
          </div>
          <div>
            <label for="tk">ΤΚ</label>
            <input id="tk" name="tk" value="{p('tk')}" placeholder="54636">
          </div>
          <div>
            <label for="address">Διεύθυνση</label>
            <input id="address" name="address" placeholder="Οδός & αριθμός">
          </div>
          <div>
            <label for="kaek">ΚΑΕΚ</label>
            <input id="kaek" name="kaek" value="{p('kaek')}" placeholder="050010101001">
          </div>
        </div>
      </div>

      <div class="pane" data-pane="1">
        <div class="grid">
          <div>
            <label for="plot_area">Εμβαδόν οικοπέδου (m²)</label>
            <input id="plot_area" name="plot_area" value="{p('plot_area')}" placeholder="412,50">
          </div>
          <div>
            <label for="sd">Συντ. Δόμησης (Σ.Δ.)</label>
            <input id="sd" name="sd" placeholder="0.80">
          </div>
          <div>
            <label for="coverage_pct">Ποσοστό Κάλυψης (%)</label>
            <input id="coverage_pct" name="coverage_pct" placeholder="60">
          </div>
          <div>
            <label for="proposed_building">Πραγμ. Δόμηση (m²)</label>
            <input id="proposed_building" name="proposed_building" placeholder="0.00">
          </div>
          <div>
            <label for="proposed_coverage">Πραγμ. Κάλυψη (m²)</label>
            <input id="proposed_coverage" name="proposed_coverage" placeholder="0.00">
          </div>
          <div>
            <label for="floors">Αριθμός Ορόφων</label>
            <input id="floors" name="floors" placeholder="2">
          </div>
          <div>
            <label for="height">Μέγ. Ύψος (m)</label>
            <input id="height" name="height" placeholder="7.50">
          </div>
          <div>
            <label for="parking_spaces">Θέσεις Στάθμευσης</label>
            <input id="parking_spaces" name="parking_spaces" placeholder="1">
          </div>
          <div>
            <label for="main_use">Κύρια Χρήση</label>
            <select id="main_use" name="main_use">
              <option>Κατοικία</option>
              <option>Γραφεία</option>
              <option>Εμπορικό</option>
              <option>Τουριστικό</option>
              <option>Βιομηχανικό / Αποθήκη</option>
            </select>
          </div>
          <div>
            <label for="amea">Απαίτηση ΑμεΑ</label>
            <select id="amea" name="amea">
              <option>Όχι</option>
              <option>Ναι</option>
            </select>
          </div>
        </div>
      </div>

      <div class="pane" data-pane="2">
        <div class="grid">
          <div>
            <label for="owner">Επώνυμο / Επωνυμία</label>
            <input id="owner" name="owner" value="{p('owner')}" placeholder="ΠΑΠΑΔΟΠΟΥΛΟΥ">
          </div>
          <div>
            <label for="share">Ποσοστό (%)</label>
            <input id="share" name="share" placeholder="100%">
          </div>
          <div>
            <label for="afm">ΑΦΜ</label>
            <input id="afm" name="afm" placeholder="9 ψηφία">
          </div>
          <div>
            <label for="phone">Τηλέφωνο</label>
            <input id="phone" name="phone" placeholder="69...">
          </div>
          <div>
            <label for="email">Email</label>
            <input id="email" name="email" type="email" placeholder="owner@example.gr">
          </div>
          <div>
            <label for="engineer">Διαχειριστής Μηχανικός ΤΕΕ</label>
            <input id="engineer" name="engineer" placeholder="Ονοματεπώνυμο / ΑΜ ΤΕΕ">
          </div>
          <div class="span2">
            <label for="notes">Παρατηρήσεις</label>
            <textarea id="notes" name="notes" placeholder="Προαιρετικές σημειώσεις..."></textarea>
          </div>
        </div>
      </div>

      <div id="err" class="err"></div>
      <div class="actions">
        <button type="button" id="prev" class="btn" disabled>← Προηγούμενο</button>
        <div style="display:flex; gap:10px;">
          <button type="button" id="next" class="btn btn-primary">Επόμενο →</button>
          <button type="submit" id="save" class="btn btn-save">Λήψη .xml</button>
        </div>
      </div>
    </form>
    <p class="note">Τοπική σύνοψη μεταδεδομένων (όχι XSD αρχείο απευθείας εισαγωγής στο portal e-Άδειες). Απαιτείται έλεγχος μηχανικού ΤΕΕ.</p>
  </div>

  <div id="overlay" class="overlay" title="Κλικ για κλείσιμο">
    <div class="modal">
      <div class="check">✓</div>
      <h2>Downloaded</h2>
      <p id="savedFile" style="color:var(--text); font-weight:600;"></p>
      <p id="savedPath"></p>
    </div>
  </div>

  <script>
    let cur = 0;
    const steps = [...document.querySelectorAll('.step')];
    const panes = [...document.querySelectorAll('.pane')];
    const prev = document.getElementById('prev');
    const next = document.getElementById('next');
    const err = document.getElementById('err');
    const overlay = document.getElementById('overlay');

    function show(i) {{
      cur = Math.max(0, Math.min(2, i));
      steps.forEach((s, idx) => {{
        s.classList.toggle('active', idx === cur);
        s.classList.toggle('done', idx < cur);
      }});
      panes.forEach((p, idx) => p.classList.toggle('active', idx === cur));
      prev.disabled = cur === 0;
      next.style.display = cur === 2 ? 'none' : 'inline-block';
    }}
    steps.forEach(s => s.addEventListener('click', () => show(Number(s.dataset.step))));
    prev.addEventListener('click', () => show(cur - 1));
    next.addEventListener('click', () => show(cur + 1));
    overlay.addEventListener('click', () => overlay.classList.remove('show'));

    document.getElementById('f').addEventListener('submit', async (e) => {{
      e.preventDefault();
      err.textContent = '';
      const payload = Object.fromEntries(new FormData(e.target).entries());
      try {{
        const res = await fetch('/save', {{
          method: 'POST',
          headers: {{ 'Content-Type': 'application/json' }},
          body: JSON.stringify(payload),
        }});
        const out = await res.json();
        if (!res.ok || !out.ok) {{
          throw new Error(out.error || 'Αποτυχία αποθήκευσης');
        }}
        document.getElementById('savedFile').textContent = out.filename;
        document.getElementById('savedPath').textContent = out.path;
        overlay.classList.add('show');
        setTimeout(() => overlay.classList.remove('show'), 3200);
      }} catch (ex) {{
        err.textContent = ex.message;
      }}
    }});
  </script>
</body>
</html>
"""


def create_server(
    out_dir: Path,
    prefills: dict[str, str] | None = None,
    idle_seconds: float = 600.0,
) -> ThreadingHTTPServer:
    prefill_data = prefills or {}
    html_bytes = render_html(prefill_data).encode("utf-8")
    last_activity = [time.monotonic()]

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def do_GET(self) -> None:  # noqa: N802
            last_activity[0] = time.monotonic()
            if self.path not in ("/", "/index.html"):
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html_bytes)))
            self.end_headers()
            self.wfile.write(html_bytes)

        def do_POST(self) -> None:  # noqa: N802
            last_activity[0] = time.monotonic()
            if self.path != "/save":
                self.send_response(404)
                self.end_headers()
                return
            origin = self.headers.get("Origin", "")
            if origin and not origin.startswith(("http://127.0.0.1:", "http://localhost:")):
                self.send_response(403)
                self.end_headers()
                return
            if not self.headers.get("Content-Type", "").lower().startswith("application/json"):
                self.send_response(415)
                self.end_headers()
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length)
                data = json.loads(raw.decode("utf-8"))
                if not isinstance(data, dict):
                    raise ValueError("Invalid JSON object")
                out_path = save_xml_file(out_dir, data)
                body = json.dumps(
                    {"ok": True, "filename": out_path.name, "path": str(out_path)},
                    ensure_ascii=False,
                ).encode("utf-8")
                self.send_response(200)
            except Exception as exc:
                body = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                self.send_response(400)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True

    if idle_seconds > 0:
        def watchdog() -> None:
            while time.monotonic() - last_activity[0] < idle_seconds:
                time.sleep(min(2.0, idle_seconds))
            server.shutdown()

        threading.Thread(target=watchdog, daemon=True).start()

    return server


def main() -> int:
    parser = argparse.ArgumentParser(description="Local browser form for e-Adeies XML saved directly to Downloads.")
    parser.add_argument("--title", default="")
    parser.add_argument("--city", default="")
    parser.add_argument("--tk", default="")
    parser.add_argument("--plot-area", default="")
    parser.add_argument("--owner", default="")
    parser.add_argument("--kaek", default="")
    parser.add_argument("--out-dir", type=Path, default=Path.home() / "Downloads")
    parser.add_argument("--idle-seconds", type=float, default=600.0)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    prefills = {
        "title": args.title,
        "city": args.city,
        "tk": args.tk,
        "plot_area": args.plot_area,
        "owner": args.owner,
        "kaek": args.kaek,
    }
    server = create_server(args.out_dir, prefills=prefills, idle_seconds=args.idle_seconds)
    port = server.server_address[1]
    url = f"http://127.0.0.1:{port}/"
    print(f"e-Adeies XML form ready at {url} -> saving to {args.out_dir}", flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
