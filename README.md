# Kao Data Harlow — grid, storage and cooling study

> **Independent study built only on public data. It is not Kao Data's internal design and is not endorsed by Kao Data.**

The question: at the dated 43.5 MVA supply (about 41 MW at 0.95 power factor) and PUE 1.2, the campus can run about 34 MW of IT. Phase 2 (KLON-01/02/03, 35.2 MW IT) is just over that line. What is the least-cost mix of grid capacity, battery, generators and cooling for each build phase?

Tools: Python, PyPSA, Pyomo, HiGHS (GLPK as a fallback). No Modelica or other simulators.

## Status

| # | Module | State |
|---|---|---|
| 1 | Assumption register + economics (CRF) | ✅ done |
| 2 | Weather: load, QC, wet-bulb, design year | ✅ done |
| 3 | IT load profiles (AI training / inference) | ✅ done |
| 4 | Cooling + PUE (piecewise, wet-bulb based) | next |
| 5 | PyPSA Phase 2 + validation | |
| 6 | Scenarios: grid caps, N-1, curtailment, non-firm | |
| 7 | Pyomo cross-check + MILP generator constraints | |
| 8 | 1-minute AI swing test, Phases 3–4, tornado, which gaps matter | |
| 9 | One-page summary | |

## Quick start

```bash
pip install -r requirements.txt
pip install -e .                    # makes `import kao` work
python -m pytest -q                 # all tests
python src/kao/register.py          # print the assumption register
python src/kao/weather.py           # clean weather + year summary -> data/processed/
python src/kao/load_it.py           # Phase 2 synthetic IT load summary
```

## Assumption register

Every model input lives in [`config/assumptions.yaml`](config/assumptions.yaml) and is read through `kao.register.Register`. Each item is tagged **SOURCED**, **UNCONFIRMED** or **ASSUMED**, with a link or a reason. ASSUMED numbers must be low/base/high ranges, never a single hidden value. Items still marked `status: ASK` cannot be used until they are filled.

## Module 2 findings: weather

![Stansted weather](docs/fig_weather.png)

- **Data:** 20 years (2006–2025) of hourly Meteostat data for Stansted Airport (03683). At least 96.9% of hours in every year are observed (NOAA ISD-Lite / METAR). Model-filled hours (DWD MOSMIX): 8 in 20 years. Gaps of 6 h or less are linearly interpolated; 23 h in longer gaps are filled from the same hour on adjacent days. Every filled hour is flagged.
- **Why wet-bulb:** halls 1–2 use indirect evaporative cooling, which cools air only towards the wet-bulb temperature. Wet-bulb is computed from the ASHRAE psychrometric equations, checked against the psychrometric chart (25 °C, 50% RH → 17.9 °C) and against Stull (2011).
- **2022 had the hottest dry-bulb (39 °C) but not the worst wet-bulb.** It was a dry heat. Under the stated rule (highest 0.4% wet-bulb among years with ≥95% observed data), the design year is **2020** (0.4% wet-bulb 20.96 °C). The highest single-hour wet-bulb was 24.2 °C, in 2019.
- **Base year: 2025,** chosen to match the 2025 price and carbon inputs.

## Module 3 findings: IT load (synthetic)

![IT load](docs/fig_it_load.png)

No public hall-level load data exists, so the profiles are **synthetic and every parameter is ASSUMED** (labelled ranges in the register). Each hall mixes three workload types:
- **enterprise:** near-flat
- **inference:** follows users through the day, lower at weekends
- **training:** several jobs, each switching between busy and idle as a two-state Markov chain

Utilisation is defined as **peak draw ÷ nameplate**, because the grid cap is about peaks.

| Phase 2 case | Peak IT (MW) | Mean IT (MW) | Hours over 34.4 MW IT limit |
|---|---|---|---|
| Base ramp, year 3 (U = 0.90) | 31.7 | 30.2 | 0 |
| Stress, U = 1.0 | 35.2 | 33.6 | 2,444 |
| Stress, U = 1.0, KLON-03 = 22 MW (Nebius reading) | 39.6 | 37.8 | 8,688 |

- At PUE 1.2, the base case fits under the dated 43.5 MVA. The hypothesis only breaks when the halls run near nameplate, and it breaks badly if the 22 MW Nebius figure is IT load.
- The halls show **no peak diversity**: all three hit their peak in the same hour. The training jobs are busy about 97% of the time, so they line up with the weekday inference peak. This is conservative for grid sizing.
- PUE is held flat at 1.2 here. Module 4 replaces it with a cooling load that varies hour by hour with wet-bulb.

## Data licence and attribution

Weather data: **Meteostat**, CC BY-NC 4.0 (<https://meteostat.net/en/legal>), from NOAA ISD-Lite and DWD. Used here for non-commercial research. The raw files are in `data/raw/stansted/`, unchanged.

