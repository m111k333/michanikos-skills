"""Deterministic Greek architect-engineer calculators for Michanikos skill suite."""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import math
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


def emit(payload: dict[str, Any], as_json: bool) -> None:
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    print(f"=== {payload['calculator']} ===")
    print(f"Legal basis: {payload['legal_basis']}")
    print("Inputs:")
    for k, v in payload["inputs"].items():
        print(f"  - {k}: {v}")
    print("Results:")
    for k, v in payload["results"].items():
        print(f"  - {k}: {v}")
    if payload.get("notes"):
        print("Notes:")
        for note in payload["notes"]:
            print(f"  * {note}")


def require_positive(name: str, value: float) -> None:
    if value <= 0:
        raise ValueError(f"{name} must be > 0 (got {value})")


def require_non_negative(name: str, value: float) -> None:
    if value < 0:
        raise ValueError(f"{name} must be >= 0 (got {value})")


def cmd_nok(args: argparse.Namespace) -> dict[str, Any]:
    require_positive("plot_area", args.plot_area)
    require_positive("sd", args.sd)
    require_positive("coverage_pct", args.coverage_pct)
    if args.coverage_pct > 100.0:
        raise ValueError(f"coverage_pct must be <= 100 (got {args.coverage_pct})")
    require_positive("height", args.height)
    if args.proposed_building is not None:
        require_non_negative("proposed_building", args.proposed_building)
    if args.proposed_coverage is not None:
        require_non_negative("proposed_coverage", args.proposed_coverage)
    if args.proposed_planted is not None:
        require_non_negative("proposed_planted", args.proposed_planted)

    max_building = round(args.plot_area * args.sd, 2)
    max_coverage = round(args.plot_area * (args.coverage_pct / 100.0), 2)
    mandatory_uncovered = round(max(0.0, args.plot_area - max_coverage), 2)
    min_planted = round(mandatory_uncovered * (2.0 / 3.0), 2)
    dist_D = round(3.0 + 0.10 * args.height, 2)
    dist_d = round(2.50 + 0.05 * args.height, 2)

    results: dict[str, Any] = {
        "max_building_sqm": max_building,
        "max_coverage_sqm": max_coverage,
        "mandatory_uncovered_sqm": mandatory_uncovered,
        "min_planted_sqm": min_planted,
        "D_meters": dist_D,
        "d_meters": dist_d,
    }
    if args.proposed_building is not None:
        results["check_building"] = "PASS" if args.proposed_building <= max_building else "FAIL"
    if args.proposed_coverage is not None:
        results["check_coverage"] = "PASS" if args.proposed_coverage <= max_coverage else "FAIL"
    if args.proposed_planted is not None:
        results["check_planted"] = "PASS" if args.proposed_planted >= min_planted else "FAIL"

    return {
        "calculator": "NOK Building Envelope & Ratios",
        "legal_basis": "Ν. 4067/2012 (ΝΟΚ) — Άρθρα 3 (Δ, δ), 11 (ΣΔ), 12 (Κάλυψη), 17 (Φύτευση 2/3)",
        "inputs": {
            "plot_area_sqm": args.plot_area,
            "sd": args.sd,
            "coverage_pct": args.coverage_pct,
            "height_m": args.height,
            "proposed_building_sqm": args.proposed_building,
            "proposed_coverage_sqm": args.proposed_coverage,
            "proposed_planted_sqm": args.proposed_planted,
        },
        "results": results,
        "notes": [
            "Ελέγχετε πάντα τους τοπικούς όρους δόμησης (ΓΠΣ/ΤΠΣ/Ρυμοτομικό) και την επιρροή των αποφάσεων ΣτΕ στα κίνητρα ΝΟΚ.",
        ],
    }


def paravolo_amount(area: float, category: int) -> float:
    if category in (1, 3):
        return 250.0
    if area <= 100:
        return 250.0
    if area <= 500:
        return 500.0
    if area <= 2000:
        return 1000.0
    if area <= 5000:
        return 2000.0
    return 4000.0


def cmd_avthaireta(args: argparse.Namespace) -> dict[str, Any]:
    # shortcut: specialized social discounts (πολύτεκνοι/ΑμεΑ, Άρθρο 103) are not auto-applied; verify manually when applicable.
    require_positive("area", args.area)
    require_positive("zone_price", args.zone_price)
    age_factor = args.age_factor if args.age_factor is not None else (0.15 if args.category == 2 else 1.0)
    plan_factor = 1.7 if args.out_of_plan else 1.0
    paravolo = paravolo_amount(args.area, args.category)
    notes = [
        "Επαληθεύστε την Τιμή Ζώνης (ΤΖ), την παλαιότητα και τους συντελεστές Παραρτήματος Α πριν από την υποβολή.",
    ]
    if args.category == 2 and args.age_factor is None:
        notes.append("Κατηγορία 2 (προ 01.01.1983, Άρθρο 96 παρ. β): εφαρμόστηκε αυτόματα συντελεστής παλαιότητας 0,15.")

    if args.category == 1:
        gross_fine = 0.0
        discount_pct = 0
        net_fine = 0.0
        total_payable = paravolo
        notes.append("Κατηγορία 1 (προ 09.06.1975, αποκλειστική χρήση κατοικίας): οριστική εξαίρεση με παράβολο 250 € χωρίς ειδικό πρόστιμο.")
    elif args.category == 3:
        gross_fine = 250.0
        discount_pct = 0
        net_fine = 250.0
        total_payable = 250.0
        notes.append("Κατηγορία 3 (μικρές παραβάσεις): κατ' αποκοπή πρόστιμο 250 €.")
    else:
        factors = (
            age_factor
            * args.use_factor
            * args.permit_factor
            * args.exceed_sd_factor
            * args.exceed_cov_factor
            * args.exceed_height_factor
            * plan_factor
        )
        gross_fine = round(args.area * args.zone_price * 0.15 * factors, 2)
        if args.payment == "lump":
            discount_pct = 20
        elif args.payment == "upfront30":
            discount_pct = 10
        else:
            discount_pct = 0
        net_fine = round(gross_fine * (1.0 - discount_pct / 100.0), 2)
        total_payable = max(paravolo, net_fine)
        if args.area > 5000:
            notes.append("Για τουριστικά/βιομηχανικά κτίρια >5.000 τ.μ. το παράβολο ανέρχεται σε 10.000 €.")
        if args.category == 5:
            notes.append(
                "ΠΡΟΣΟΧΗ: Η υποβολή νέων δηλώσεων Κατηγορίας 5 έχει λήξει στις 30.09.2020 και επιτρέπεται "
                "μόνο σε στενές εξαιρέσεις (πλειστηριασμός, κληρονομιά, φυσικές καταστροφές κ.λπ.) — ελέγξτε την ισχύουσα νομοθεσία."
            )

    return {
        "calculator": "N.4495/2017 Αυθαίρετα Fine Estimator",
        "legal_basis": "Ν. 4495/2017 — Άρθρα 96 (Κατηγορίες 1–5), 100 (Ενιαίο Ειδικό Πρόστιμο) & Παράρτημα Α",
        "inputs": {
            "area_sqm": args.area,
            "zone_price_eur": args.zone_price,
            "category": args.category,
            "in_plan": not args.out_of_plan,
            "plan_factor": plan_factor,
            "age_factor": age_factor,
            "use_factor": args.use_factor,
            "permit_factor": args.permit_factor,
            "exceed_sd_factor": args.exceed_sd_factor,
            "exceed_cov_factor": args.exceed_cov_factor,
            "exceed_height_factor": args.exceed_height_factor,
            "payment": args.payment,
        },
        "results": {
            "paravolo_eur": paravolo,
            "gross_fine_eur": gross_fine,
            "discount_pct": discount_pct,
            "net_fine_eur": net_fine,
            "total_payable_eur": total_payable,
        },
        "notes": notes,
    }


WORK_MAP: dict[str, tuple[str, str, bool]] = {
    "painting-no-scaffold": ("Άρθρο 30 (Χωρίς άδεια / ΕΕΔΜΚ)", "Άρθρο 30 Ν.4495/2017", False),
    "interior-repair": ("Άρθρο 30 (Χωρίς άδεια / ΕΕΔΜΚ)", "Άρθρο 30 Ν.4495/2017", False),
    "pergola-small": ("Άρθρο 30 (Χωρίς άδεια / ΕΕΔΜΚ)", "Άρθρο 30 Ν.4495/2017 (≤50 τ.μ.)", False),
    "painting-with-scaffold": ("Άρθρο 29 (ΕΕΔΜΚ)", "Άρθρο 29 παρ. 2 Ν.4495/2017", True),
    "thermal-insulation": ("Άρθρο 29 (ΕΕΔΜΚ)", "Άρθρο 29 παρ. 2 Ν.4495/2017", True),
    "interior-layout-change": ("Άρθρο 29 (ΕΕΔΜΚ)", "Άρθρο 29 παρ. 2 Ν.4495/2017", True),
    "pergola-large": ("Άρθρο 29 (ΕΕΔΜΚ)", "Άρθρο 29 παρ. 2 Ν.4495/2017 (>50 τ.μ.)", True),
    "pool-compact": ("Άρθρο 29 (ΕΕΔΜΚ)", "Άρθρο 29 παρ. 2 Ν.4495/2017 (≤50 τ.μ.)", True),
    "new-building": ("Άδεια Δόμησης (Άρθρο 28)", "Άρθρα 28 & 36 Ν.4495/2017", False),
    "addition": ("Άδεια Δόμησης (Άρθρο 28)", "Άρθρα 28 & 36 Ν.4495/2017", False),
    "structural-change": ("Άδεια Δόμησης (Άρθρο 28)", "Άρθρα 28 & 36 Ν.4495/2017", False),
    "change-of-use": ("Άδεια Δόμησης (Άρθρο 28)", "Άρθρα 28 & 36 Ν.4495/2017", False),
}


def cmd_permit(args: argparse.Namespace) -> dict[str, Any]:
    if args.budget is not None:
        require_non_negative("budget", args.budget)
    if args.ika_area is not None:
        require_positive("ika_area", args.ika_area)
    classification, legal_ref, has_budget_cap = WORK_MAP[args.work_type]
    notes = [
        "Σε παραδοσιακούς οικισμούς, διατηρητέα ή αρχαιολογικές ζώνες ενδέχεται να απαιτείται έγκριση ΣΑ / Εφορείας Αρχαιοτήτων ανεξαρτήτως Άρθρου 30.",
    ]
    if has_budget_cap and args.budget is not None and args.budget > 25000.0:
        classification = "Άδεια Δόμησης (Άρθρο 28) — υπέρβαση πλαφόν €25.000 ΕΕΔΜΚ"
        legal_ref = "Άρθρο 29 παρ. 2 & Άρθρο 28 Ν.4495/2017"
        notes.append("Ο προϋπολογισμός υπερβαίνει το όριο των 25.000 € για ΕΕΔΜΚ — απαιτείται Οικοδομική Άδεια.")

    results: dict[str, Any] = {
        "permit_classification": classification,
        "budget_cap_applies": has_budget_cap,
    }
    if args.ika_table and args.ika_area is not None:
        # Indicative coefficients (ημερομίσθια ανά τ.μ.) — Table 1 reuses EFKA_PINAKAS1_RATES["residential"] for consistency.
        if args.ika_table == "1":
            est_days: int | float = int(math.ceil(args.ika_area * EFKA_PINAKAS1_RATES["residential"]))
        else:
            rate_map = {"2": 0.45, "3": 0.25}
            est_days = round(args.ika_area * rate_map[args.ika_table], 2)
        results["ika_table"] = args.ika_table
        results["ika_estimated_workdays"] = est_days
        notes.append(f"Ενδεικτική εκτίμηση ημερομισθίων e-ΕΦΚΑ/ΙΚΑ (Πίνακας {args.ika_table}) — επιβεβαιώστε τον ακριβή ΚΑΔ/συντελεστή στο e-ΕΦΚΑ.")

    return {
        "calculator": "Permit Type Classifier & ΙΚΑ Estimator",
        "legal_basis": legal_ref,
        "inputs": {
            "work_type": args.work_type,
            "budget_eur": args.budget,
            "ika_table": args.ika_table,
            "ika_area_sqm": args.ika_area,
        },
        "results": results,
        "notes": notes,
    }


def cmd_parking_amea(args: argparse.Namespace) -> dict[str, Any]:
    # Indicative base ratios (m² per required parking space)
    ratios = {
        "attica": {"residential": 100.0, "office": 60.0, "retail": 40.0, "assembly": 35.0},
        "other": {"residential": 150.0, "office": 80.0, "retail": 60.0, "assembly": 50.0},
    }
    divisor = ratios[args.region][args.use]
    required_spaces = 0 if args.area <= 0 else max(1, math.ceil(args.area / divisor))
    results: dict[str, Any] = {
        "area_per_space_sqm": divisor,
        "required_parking_spaces": required_spaces,
    }
    notes = [
        "Επιβεβαιώστε τυχόν ειδικότερα όρια ανά Δήμο/Π.Δ. (Π.Δ. 111/2004 Αττική / Π.Δ. 350/1996 λοιπή Ελλάδα).",
    ]

    if args.ramp_rise is not None and args.ramp_run is not None:
        if args.ramp_run <= 0:
            raise ValueError("ramp_run must be > 0")
        if args.ramp_rise < 0:
            raise ValueError("ramp_rise must be >= 0")
        slope_pct = round((args.ramp_rise / args.ramp_run) * 100.0, 2)
        results["ramp_slope_pct"] = slope_pct
        if slope_pct <= 5.0:
            results["ramp_slope_check"] = "PASS (≤5%)"
        elif slope_pct <= 8.0 and args.ramp_rise <= 0.75:
            results["ramp_slope_check"] = "PASS_CONDITIONAL (≤8% για υψομετρική διαφορά ≤0,75 μ.)"
        else:
            results["ramp_slope_check"] = "FAIL"
    if args.ramp_width is not None:
        results["ramp_width_check"] = "PASS (≥1,20 μ.)" if args.ramp_width >= 1.20 else "FAIL (<1,20 μ.)"
        if 1.20 <= args.ramp_width < 1.50:
            notes.append("Ελάχιστο πλάτος 1,20 μ. καλύπτεται· συνιστάται 1,50 μ. για αμφίδρομη κίνηση/δημόσια κτίρια.")
    if args.landing_length is not None:
        results["landing_length_check"] = "PASS (≥1,50 μ.)" if args.landing_length >= 1.50 else "FAIL (<1,50 μ.)"

    return {
        "calculator": "Parking & ΑμεΑ Quick-Checks",
        "legal_basis": "Π.Δ. 111/2004 (Αττική) / Π.Δ. 350/1996 (λοιπή Ελλάδα) & ΝΟΚ Άρθρο 26 / «Σχεδιάζοντας για Όλους»",
        "inputs": {
            "region": args.region,
            "use": args.use,
            "area_sqm": args.area,
            "ramp_rise_m": args.ramp_rise,
            "ramp_run_m": args.ramp_run,
            "ramp_width_m": args.ramp_width,
            "landing_length_m": args.landing_length,
        },
        "results": results,
        "notes": notes,
    }


def cmd_tee_fees(args: argparse.Namespace) -> dict[str, Any]:
    require_positive("area", args.area)
    require_positive("eta", args.eta)
    require_positive("lambda_factor", args.lambda_factor)
    if args.unit_cost is not None:
        require_positive("unit_cost", args.unit_cost)
    unit_cost = args.unit_cost if args.unit_cost is not None else round(args.eta * 2.5, 2)
    conventional_budget = round(args.area * unit_cost, 2)
    # Indicative simplified estimate (not a full Π.Δ. 696/1974 multi-discipline calculation)
    study_fee = round(conventional_budget * 0.045 * (args.lambda_factor / 0.23253), 2)
    supervision_fee = round(study_fee * 0.60, 2)
    total_statutory_fee = round(study_fee + supervision_fee, 2)
    tsmede_emp = round(total_statutory_fee * 0.03, 2) if args.include_legacy_tsmede else 0.0
    tee_fee = round(total_statutory_fee * 0.02048, 2) if args.include_legacy_tee_levy else 0.0
    fem_10 = round(total_statutory_fee * 0.10, 2)

    results: dict[str, Any] = {
        "conventional_budget_eur": conventional_budget,
        "study_fee_eur": study_fee,
        "supervision_fee_eur": supervision_fee,
        "total_statutory_fee_eur": total_statutory_fee,
        "tsmede_emp_3pct_eur": tsmede_emp,
        "tee_2pct_eur": tee_fee,
        "fem_10pct_eur": fem_10,
    }

    if args.xml_out:
        root = ET.Element("EAdeiesProject")
        ET.SubElement(root, "GeneratedAt").text = dt.datetime.now().isoformat(timespec="seconds")
        ET.SubElement(root, "Title").text = args.project_title
        ET.SubElement(root, "Owner").text = args.owner
        ET.SubElement(root, "KAEK").text = args.kaek
        ET.SubElement(root, "AreaSqm").text = str(args.area)
        ET.SubElement(root, "ConventionalBudgetEUR").text = str(conventional_budget)
        ET.SubElement(root, "TotalStatutoryFeeEUR").text = str(total_statutory_fee)
        ET.SubElement(root, "TSMEDE_EMP_EUR").text = str(tsmede_emp)
        ET.SubElement(root, "TEE_EUR").text = str(tee_fee)
        ET.SubElement(root, "FEM_EUR").text = str(fem_10)
        out_path = Path(args.xml_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        ET.ElementTree(root).write(out_path, encoding="utf-8", xml_declaration=True)
        results["xml_out"] = str(out_path)

    return {
        "calculator": "TEE Statutory Fees & e-Άδειες XML Helper",
        "legal_basis": "Π.Δ. 696/1974 (ΦΕΚ Α 301/1974) & Ν. 3919/2011 (ΦΕΚ Α 32/2011)",
        "inputs": {
            "area_sqm": args.area,
            "eta": args.eta,
            "unit_cost_eur": unit_cost,
            "lambda_factor": args.lambda_factor,
            "project_title": args.project_title,
            "owner": args.owner,
            "kaek": args.kaek,
        },
        "results": results,
        "notes": [
            "Απλοποιημένη ενδεικτική εκτίμηση (όχι πλήρης υπολογισμός Π.Δ. 696/1974 ανά ειδικότητα) — επαληθεύστε τις τελικές τιμές λ, ΕΤΑ και εισφορές στο σύστημα αμοιβών ΤΕΕ πριν από την υποβολή.",
            "Η εισφορά ΤΣΜΕΔΕ/ΕΜΠ καταργήθηκε (Ν.4387/2016) και η υποχρεωτική εισφορά ΤΕΕ 2% σε ιδιωτικά έργα καταργήθηκε (Ν.4393/2016) — προεπιλογή 0,00 € (χρησιμοποιήστε --include-legacy-tsmede / --include-legacy-tee-levy μόνο για ιστορικούς υπολογισμούς).",
            "Το αρχείο --xml-out είναι τοπική σύνοψη μεταδεδομένων έργου (όχι XSD αρχείο εισαγωγής στο portal e-Άδειες).",
        ],
    }


EFKA_PINAKAS1_RATES: dict[str, float] = {
    "residential": 1.35,
    "commercial": 1.25,
    "industrial": 0.80,
    "basement": 0.75,
}

EFKA_PINAKAS1_PHASES: list[tuple[str, float]] = [
    ("Εκσκαφές & Οικοδομικός Σκελετός (Φέρων Οργανισμός)", 0.32),
    ("Τοιχοποιίες", 0.18),
    ("Επιχρίσματα (Σοβάδες)", 0.18),
    ("Δάπεδα & Επενδύσεις", 0.14),
    ("Χρωματισμοί", 0.10),
    ("Λοιπές Οικοδομικές Εργασίες", 0.08),
]


def allocate_largest_remainder(weights: list[float], total_units: int) -> list[int]:
    """Distribute integer units across weights using largest-remainder rounding so sum == total_units."""
    total_w = sum(weights)
    if total_w <= 0 or total_units <= 0:
        return [0] * len(weights)
    exact = [w * total_units / total_w for w in weights]
    floors = [int(math.floor(x)) for x in exact]
    remainder = total_units - sum(floors)
    order = sorted(range(len(weights)), key=lambda i: (exact[i] - floors[i], -i), reverse=True)
    for i in order[:remainder]:
        floors[i] += 1
    return floors


def cmd_efka_pinakas1(args: argparse.Namespace) -> dict[str, Any]:
    require_positive("area", args.area)
    require_non_negative("daily_cost", args.daily_cost)
    if args.rate_per_sqm is not None:
        require_positive("rate_per_sqm", args.rate_per_sqm)
    rate = args.rate_per_sqm if args.rate_per_sqm is not None else EFKA_PINAKAS1_RATES[args.usage]
    total_workdays = int(math.ceil(args.area * rate))
    phase_weights = [pct for _, pct in EFKA_PINAKAS1_PHASES]
    phase_days = allocate_largest_remainder(phase_weights, total_workdays)
    phases = [
        {
            "phase": name,
            "pct": round(pct * 100, 2),
            "workdays": days,
            "estimated_cost_eur": round(days * args.daily_cost, 2),
        }
        for (name, pct), days in zip(EFKA_PINAKAS1_PHASES, phase_days)
    ]
    total_eur = round(total_workdays * args.daily_cost, 2)
    return {
        "calculator": "e-ΕΦΚΑ (πρ. ΙΚΑ) Πίνακας 1 ανά Φάση Εργασιών",
        "legal_basis": "Κανονισμός Ασφάλισης ΙΚΑ — Άρθρο 38, Πίνακας 1 (Νέες οικοδομικές εργασίες)",
        "inputs": {
            "area_sqm": args.area,
            "usage": args.usage,
            "rate_per_sqm": rate,
            "daily_cost_eur": args.daily_cost,
        },
        "results": {
            "total_workdays": total_workdays,
            "sum_phase_workdays": sum(phase_days),
            "estimated_total_efka_eur": total_eur,
            "phases": phases,
        },
        "notes": [
            "Ενδεικτική κατανομή ημερομισθίων — επαληθεύστε την ισχύουσα ασφαλιστική κλάση και το ποσοστό εισφορών οικοδομοτεχνικών στο e-ΕΦΚΑ πριν από την απογραφή έργου.",
        ],
    }


def cmd_levies(args: argparse.Namespace) -> dict[str, Any]:
    require_non_negative("budget", args.budget)
    require_non_negative("fee", args.fee)
    fem_eur = round(args.fee * (args.fem_rate / 100.0), 2)
    vat_eur = round(args.fee * (args.vat_rate / 100.0), 2)
    fee_gross_eur = round(args.fee + vat_eur, 2)
    kh_eur = round(args.budget * args.kh_rate, 2)
    municipality_eur = round(args.budget * args.municipality_rate, 2)
    tee_rate = 0.0 if args.no_tee_levy else args.tee_rate
    tee_levy_eur = round(args.fee * tee_rate, 2)
    total_owner_levies = round(kh_eur + municipality_eur + tee_levy_eur, 2)
    return {
        "calculator": "Εισφορές & Κρατήσεις Οικοδομικής Άδειας",
        "legal_basis": "ΦΕΜ (Ν.4172/2013 Άρθρο 69), ΚΗ' Ψήφισμα, Ν.4387/2016 (κατάργηση ΤΣΜΕΔΕ/ΕΜΠ υπέρ μηχανικών)",
        "inputs": {
            "budget_eur": args.budget,
            "fee_eur": args.fee,
            "fem_rate_pct": args.fem_rate,
            "vat_rate_pct": args.vat_rate,
            "kh_rate": args.kh_rate,
            "municipality_rate": args.municipality_rate,
            "tee_rate": tee_rate,
        },
        "results": {
            "fem_eur": fem_eur,
            "vat_eur": vat_eur,
            "fee_gross_eur": fee_gross_eur,
            "kh_psifisma_eur": kh_eur,
            "municipality_eur": municipality_eur,
            "tee_levy_eur": tee_levy_eur,
            "total_owner_levies_eur": total_owner_levies,
        },
        "notes": [
            "Η εισφορά ΤΣΜΕΔΕ/ΕΜΠ καταργήθηκε (Ν.4387/2016) και η εισφορά ΤΕΕ προεπιλέγεται 0,00 € (Ν.4393/2016) — ορίστε --tee-rate αν απαιτείται ρητά. Επιβεβαιώστε τα ακριβή ποσά ΚΗ' Ψηφίσματος και Δημοτικού Φόρου στην ΥΔΟΜ / e-Άδειες.",
            "ΦΕΜ: 10% για μελέτες/επιβλέψεις, 4% για τοπογραφικά.",
        ],
    }


def cmd_xiliosta(args: argparse.Namespace) -> dict[str, Any]:
    if args.units_file:
        raw = Path(args.units_file).read_text(encoding="utf-8-sig")
    else:
        raw = args.units
    units = json.loads(raw)
    if not isinstance(units, list) or not units:
        raise ValueError("units must be a non-empty JSON list of unit objects")
    for idx, u in enumerate(units):
        require_positive(f"units[{idx}].area", float(u["area"]))
        require_non_negative(f"units[{idx}].weight", float(u.get("weight", 1.0)))

    oik_weights = [float(u["area"]) * float(u.get("weight", 1.0)) for u in units]
    koin_weights = [float(u.get("koinochrista_weight", u["area"])) for u in units]
    elev_weights = [float(u["area"]) if int(u.get("floor", 0)) != 0 else 0.0 for u in units]

    # Use integer hundredths of permille (100000 = 1000.00‰) for exact 1000.00 sum.
    oik_vals = [v / 100.0 for v in allocate_largest_remainder(oik_weights, 100000)]
    koin_vals = [v / 100.0 for v in allocate_largest_remainder(koin_weights, 100000)]
    if sum(elev_weights) > 0:
        elev_vals = [v / 100.0 for v in allocate_largest_remainder(elev_weights, 100000)]
    else:
        elev_vals = [0.0] * len(units)
    psifoi_vals = allocate_largest_remainder(oik_weights, 1000)

    table: list[dict[str, Any]] = []
    for idx, u in enumerate(units):
        table.append(
            {
                "name": str(u.get("name", f"U{idx + 1}")),
                "floor": int(u.get("floor", 0)),
                "area_sqm": round(float(u["area"]), 2),
                "weight": round(float(u.get("weight", 1.0)), 4),
                "pososto_oikopedou": oik_vals[idx],
                "koinochrista": koin_vals[idx],
                "anelkystiras": elev_vals[idx],
                "psifoi": psifoi_vals[idx],
            }
        )

    results: dict[str, Any] = {
        "units": table,
        "sums": {
            "area_sqm": round(sum(r["area_sqm"] for r in table), 2),
            "pososto_oikopedou": round(sum(r["pososto_oikopedou"] for r in table), 2),
            "koinochrista": round(sum(r["koinochrista"] for r in table), 2),
            "anelkystiras": round(sum(r["anelkystiras"] for r in table), 2),
            "psifoi": sum(r["psifoi"] for r in table),
        },
    }

    if args.csv_out:
        out_path = Path(args.csv_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with out_path.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f, delimiter=";")
            writer.writerow(
                [
                    "Οριζόντια Ιδιοκτησία",
                    "Όροφος",
                    "Εμβαδόν (τ.μ.)",
                    "Συντελεστής Βαρύτητας",
                    "Ποσοστό Οικοπέδου (‰)",
                    "Κοινόχρηστα (‰)",
                    "Ανελκυστήρας (‰)",
                    "Ψήφοι",
                ]
            )
            for r in table:
                writer.writerow(
                    [
                        r["name"],
                        r["floor"],
                        r["area_sqm"],
                        r["weight"],
                        r["pososto_oikopedou"],
                        r["koinochrista"],
                        r["anelkystiras"],
                        r["psifoi"],
                    ]
                )
            writer.writerow(
                [
                    "ΣΥΝΟΛΟ",
                    "",
                    results["sums"]["area_sqm"],
                    "",
                    results["sums"]["pososto_oikopedou"],
                    results["sums"]["koinochrista"],
                    results["sums"]["anelkystiras"],
                    results["sums"]["psifoi"],
                ]
            )
        results["csv_out"] = str(out_path)

    return {
        "calculator": "Πίνακας Χιλιοστών Οριζόντιας Ιδιοκτησίας",
        "legal_basis": "Ν. 3741/1929 & Ν.Δ. 1024/1971 (Σύσταση Οριζόντιας Ιδιοκτησίας)",
        "inputs": {
            "unit_count": len(units),
            "csv_out": args.csv_out,
        },
        "results": results,
        "notes": [
            "Τα χιλιοστά στρογγυλοποιούνται με μέθοδο μέγιστου υπολοίπου ώστε τα αθροίσματα να είναι ακριβώς 1000.00‰ (και 1000 ψήφοι).",
            "Για το ισόγειο (floor=0) ο ανελκυστήρας υπολογίζεται 0.00‰ — προσαρμόστε αν ο κανονισμός πολυκατοικίας ορίζει διαφορετικά.",
        ],
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Deterministic Greek architect-engineer calculators.")
    parser.add_argument("--json", action="store_true", help="Output JSON.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_nok = sub.add_parser("nok", help="NOK building envelope, D/d distances, and planted area.")
    p_nok.add_argument("--plot-area", type=float, required=True)
    p_nok.add_argument("--sd", type=float, required=True)
    p_nok.add_argument("--coverage-pct", type=float, default=60.0)
    p_nok.add_argument("--height", type=float, required=True)
    p_nok.add_argument("--proposed-building", type=float, default=None)
    p_nok.add_argument("--proposed-coverage", type=float, default=None)
    p_nok.add_argument("--proposed-planted", type=float, default=None)
    p_nok.set_defaults(func=cmd_nok)

    p_av = sub.add_parser("avthaireta", help="N.4495/2017 unauthorized building fine estimator.")
    p_av.add_argument("--area", type=float, required=True)
    p_av.add_argument("--zone-price", type=float, required=True)
    p_av.add_argument("--category", type=int, choices=[1, 2, 3, 4, 5], required=True)
    p_av.add_argument("--age-factor", type=float, default=None)
    p_av.add_argument("--use-factor", type=float, default=0.5)
    p_av.add_argument("--permit-factor", type=float, default=1.0)
    p_av.add_argument("--exceed-sd-factor", type=float, default=1.0)
    p_av.add_argument("--exceed-cov-factor", type=float, default=1.0)
    p_av.add_argument("--exceed-height-factor", type=float, default=1.0)
    plan_grp = p_av.add_mutually_exclusive_group()
    plan_grp.add_argument("--in-plan", action="store_true")
    plan_grp.add_argument("--out-of-plan", action="store_true")
    p_av.add_argument("--payment", choices=["lump", "upfront30", "installments"], default="installments")
    p_av.set_defaults(func=cmd_avthaireta)

    p_perm = sub.add_parser("permit", help="Permit classifier (Art. 30 vs 29 ΕΕΔΜΚ vs Άδεια) + ΙΚΑ estimate.")
    p_perm.add_argument("--work-type", choices=sorted(WORK_MAP.keys()), required=True)
    p_perm.add_argument("--budget", type=float, default=None)
    p_perm.add_argument("--ika-table", choices=["1", "2", "3"], default=None)
    p_perm.add_argument("--ika-area", type=float, default=None)
    p_perm.set_defaults(func=cmd_permit)

    p_pa = sub.add_parser("parking-amea", help="Parking spaces & ΑμεΑ ramp compliance check.")
    p_pa.add_argument("--region", choices=["attica", "other"], default="attica")
    p_pa.add_argument("--use", choices=["residential", "office", "retail", "assembly"], default="residential")
    p_pa.add_argument("--area", type=float, required=True)
    p_pa.add_argument("--ramp-rise", type=float, default=None)
    p_pa.add_argument("--ramp-run", type=float, default=None)
    p_pa.add_argument("--ramp-width", type=float, default=None)
    p_pa.add_argument("--landing-length", type=float, default=None)
    p_pa.set_defaults(func=cmd_parking_amea)

    p_tee = sub.add_parser("tee-fees", help="TEE statutory fees & e-Άδειες XML metadata exporter.")
    p_tee.add_argument("--area", type=float, required=True)
    p_tee.add_argument("--eta", type=float, default=45.0)
    p_tee.add_argument("--unit-cost", type=float, default=None)
    p_tee.add_argument("--lambda-factor", type=float, default=0.23253)
    p_tee.add_argument("--project-title", type=str, default="Έργο")
    p_tee.add_argument("--owner", type=str, default="")
    p_tee.add_argument("--kaek", type=str, default="")
    p_tee.add_argument("--xml-out", type=str, default=None)
    p_tee.add_argument("--include-legacy-tsmede", action="store_true", help="Include abolished 3%% TSMEDE/EMP levy for legacy comparisons.")
    p_tee.add_argument("--include-legacy-tee-levy", action="store_true", help="Include legacy 2.048%% TEE levy for historical comparisons.")
    p_tee.set_defaults(func=cmd_tee_fees)

    p_efka = sub.add_parser("efka-pinakas1", help="e-ΕΦΚΑ (πρ. ΙΚΑ) Table 1 workdays breakdown by phase.")
    p_efka.add_argument("--area", type=float, required=True)
    p_efka.add_argument("--usage", choices=sorted(EFKA_PINAKAS1_RATES.keys()), default="residential")
    p_efka.add_argument("--rate-per-sqm", type=float, default=None)
    p_efka.add_argument("--daily-cost", type=float, default=75.0)
    p_efka.set_defaults(func=cmd_efka_pinakas1)

    p_lev = sub.add_parser("levies", help="Building permit levies (ΦΕΜ, VAT, ΚΗ', municipality, TEE).")
    p_lev.add_argument("--budget", type=float, required=True)
    p_lev.add_argument("--fee", type=float, required=True)
    p_lev.add_argument("--fem-rate", type=float, choices=[4.0, 10.0], default=10.0)
    p_lev.add_argument("--vat-rate", type=float, default=24.0)
    p_lev.add_argument("--kh-rate", type=float, default=0.002)
    p_lev.add_argument("--municipality-rate", type=float, default=0.0005)
    p_lev.add_argument("--tee-rate", type=float, default=0.0)
    p_lev.add_argument("--no-tee-levy", action="store_true")
    p_lev.set_defaults(func=cmd_levies)

    p_xil = sub.add_parser("xiliosta", help="Horizontal ownership share table (Πίνακας Χιλιοστών).")
    xil_grp = p_xil.add_mutually_exclusive_group(required=True)
    xil_grp.add_argument("--units", type=str, help="JSON list of units.")
    xil_grp.add_argument("--units-file", type=str, help="Path to JSON file containing units list.")
    p_xil.add_argument("--csv-out", type=str, default=None)
    p_xil.set_defaults(func=cmd_xiliosta)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    payload = args.func(args)
    emit(payload, as_json=args.json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
