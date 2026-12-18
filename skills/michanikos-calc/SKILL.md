---
name: michanikos-calc
description: Use when computing NOK building envelopes (ΣΔ, κάλυψη, Δ/δ, φύτευση), N.4495/2017 αυθαίρετα fines/παράβολο, permit classification (Άρθρο 30 vs 29 ΕΕΔΜΚ vs Άδεια), ΙΚΑ Πίνακες 1–3, parking/ΑμεΑ ramps, or TEE statutory fees / e-Άδειες XML.
---

# Michanikos Calc — Deterministic Greek Engineering Calculators

Always run `calc.py` instead of doing mental math.

```powershell
python $HOME\michanikos-kb\scripts\calc.py --json <subcommand> [flags]
```

## Subcommands
- `nok` — `--plot-area`, `--sd`, `--coverage-pct`, `--height`, optional `--proposed-building`, `--proposed-coverage`, `--proposed-planted`.
- `avthaireta` — `--area`, `--zone-price`, `--category` (1–5), `--age-factor`, `--use-factor`, `--permit-factor`, `--exceed-sd-factor`, `--exceed-cov-factor`, `--exceed-height-factor`, `--in-plan` / `--out-of-plan`, `--payment` (`lump` / `upfront30` / `installments`).
- `permit` — `--work-type`, optional `--budget`, `--ika-table` (`1`|`2`|`3`), `--ika-area`.
- `parking-amea` — `--region` (`attica`|`other`), `--use` (`residential`|`office`|`retail`|`assembly`), `--area`, optional `--ramp-rise`, `--ramp-run`, `--ramp-width`, `--landing-length`.
- `tee-fees` — `--area`, optional `--eta`, `--unit-cost`, `--lambda-factor`, `--project-title`, `--owner`, `--kaek`, `--xml-out`.
- `efka-pinakas1` — `--area`, optional `--usage` (`residential`|`commercial`|`industrial`|`basement`), `--rate-per-sqm`, `--daily-cost` (breaks down Πίνακας 1 workdays across 6 construction phases summing exactly to `total_workdays`).
- `levies` — `--budget`, `--fee`, optional `--fem-rate` (`4.0`|`10.0`), `--vat-rate`, `--kh-rate`, `--municipality-rate`, `--tee-rate`, `--no-tee-levy` (itemizes ΦΕΜ, ΦΠΑ, ΚΗ', municipal tax, TEE levy).
- `xiliosta` — `--units` (JSON list) or `--units-file`, optional `--csv-out` (Excel UTF-8-BOM CSV; exact `1000.00‰` for plot/common/elevator shares and `1000` votes).

## Reporting Rules
- Show **inputs**, **legal basis**, **calculated results**, and all **notes** returned by `calc.py`.
- Always flag where local municipality terms (`όροι δόμησης`, `ΓΠΣ/ΤΠΣ`, `Π.Δ.`), ΣτΕ rulings, or current TEE/e-ΕΦΚΑ rates must override defaults.
