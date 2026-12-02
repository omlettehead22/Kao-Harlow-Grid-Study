# Kao Data Harlow — grid, storage and cooling study

> **Independent study built only on public data. It is not Kao Data's internal design and is not endorsed by Kao Data.**

The question: at the dated 43.5 MVA supply (about 41 MW at 0.95 power factor) and PUE 1.2, the campus can run about 34 MW of IT. Phase 2 (KLON-01/02/03, 35.2 MW IT) is just over that line. What is the least-cost mix of grid capacity, battery, generators and cooling for each build phase?

Tools: Python, PyPSA, Pyomo, HiGHS (GLPK as a fallback). No Modelica or other simulators.

## Status

| # | Module | State |
|---|---|---|
| 1 | Assumption register + economics (CRF) | ✅ done |
| 2 | Weather: load, QC, wet-bulb, design year | ✅ done |
| 3 | IT load profiles (AI training / inference) | next |
| 4 | Cooling + PUE (piecewise, wet-bulb based) | |
| 5 | PyPSA Phase 2 + validation | |
| 6 | Scenarios: grid caps, N-1, curtailment, non-firm | |
| 7 | Pyomo cross-check + MILP generator constraints | |
| 8 | 1-minute AI swing test, Phases 3–4, tornado, which gaps matter | |
| 9 | One-page summary | |

## Quick start

```bash
pip install -r requirements.txt
python -m pytest -q                 # all tests
python src/kao/register.py          # print the assumption register
python src/kao/weather.py           # clean weather + year summary -> data/processed/
```

## Assumption register

Every model input lives in [`config/assumptions.yaml`](config/assumptions.yaml) and is read through `kao.register.Register`. Each item is tagged **SOURCED**, **UNCONFIRMED** or **ASSUMED**, with a link or a reason. ASSUMED numbers must be low/base/high ranges, never a single hidden value. Items still marked `status: ASK` cannot be used until they are filled.

## Module 2 findings: weather

![Stansted weather](docs/fig_weather.png)

- **Data:** 20 years (2006–2025) of hourly Meteostat data for Stansted Airport (03683). At least 96.9% of hours in every year are observed (NOAA ISD-Lite / METAR). Model-filled hours (DWD MOSMIX): 8 in 20 years. Gaps of 6 h or less are linearly interpolated; 23 h in longer gaps are filled from the same hour on adjacent days. Every filled hour is flagged.
- **Why wet-bulb:** halls 1–2 use indirect evaporative cooling, which cools air only towards the wet-bulb temperature. Wet-bulb is computed from the ASHRAE psychrometric equations, checked against the psychrometric chart (25 °C, 50% RH → 17.9 °C) and against Stull (2011).
- **2022 had the hottest dry-bulb (39 °C) but not the worst wet-bulb.** It was a dry heat. Under the stated rule (highest 0.4% wet-bulb among years with ≥95% observed data), the design year is **2020** (0.4% wet-bulb 20.96 °C). The highest single-hour wet-bulb was 24.2 °C, in 2019.
- **Base year: 2025,** chosen to match the 2025 price and carbon inputs.

## Data licence and attribution

Weather data: **Meteostat**, CC BY-NC 4.0 (<https://meteostat.net/en/legal>), from NOAA ISD-Lite and DWD. Used here for non-commercial research. The raw files are in `data/raw/stansted/`, unchanged.

