# Kao Data Harlow — grid, storage and cooling study

> **Independent study built only on public data. It is not Kao Data's internal design and is not endorsed by Kao Data.**

The question: at the dated 43.5 MVA supply (about 41 MW at 0.95 power factor) and PUE 1.2, the campus can run about 34 MW of IT. Phase 2 (KLON-01/02/03, 35.2 MW IT) is just over that line. What is the least-cost mix of grid capacity, battery, generators and cooling for each build phase?

Tools: Python, PyPSA, Pyomo, HiGHS (GLPK as a fallback).

**Start here: [one-page summary](docs/SUMMARY.md)** · **Full write-up: [research paper (PDF)](paper/main.pdf)** — rebuild with `python paper/make_tables.py && cd paper && latexmk -pdf main.tex` (tables are generated from the result CSVs).

## Status

| # | Module | State |
|---|---|---|
| 1 | Assumption register + economics (CRF) | ✅ done |
| 2 | Weather: load, QC, wet-bulb, design year | ✅ done |
| 3 | IT load profiles (AI training / inference) | ✅ done |
| 4 | Cooling + PUE (piecewise, wet-bulb based) | ✅ done |
| 5 | PyPSA Phase 2 + validation | ✅ done |
| 6 | Scenarios: grid caps, N-1, curtailment, non-firm, cost of delay | ✅ done |
| 7 | Pyomo cross-check + MILP generator constraints | ✅ done |
| 8 | Sub-second AI swing test, Phases 3–4, tornado, which gaps matter, carbon, UKPN evidence | ✅ done |
| 9 | One-page summary ([docs/SUMMARY.md](docs/SUMMARY.md)) | ✅ done |

## Quick start

```bash
pip install -r requirements.txt
pip install -e .                    # makes `import kao` work
python -m pytest -q                 # all tests
python src/kao/register.py          # print the assumption register
python src/kao/weather.py           # clean weather + year summary -> data/processed/
python src/kao/load_it.py           # Phase 2 synthetic IT load summary
python src/kao/run_module4.py       # cooling, PUE, site demand vs grid caps
python src/kao/run_module5.py       # Phase 2 optimisation table + validation (~1 min)
python src/kao/sweeps.py            # Pareto (15 caps x 2 cases, ~3 min on 2 cores) + exact max-IT (<1 s)
python src/kao/run_module6.py --X 0.5 --N 4 --events 4 --hours 12 --delay 3   # every knob adjustable
python src/kao/run_module7.py       # Pyomo cross-check + generator MILP (~1 min)
python src/kao/run_module8a.py      # sub-second AI swing stress test (~20 s)
python src/kao/run_module8c.py      # tornado + which-gaps-matter (~7 min on 2 cores)
python src/kao/run_module8e.py       # UKPN evidence: circuit N-1, Harlow West headroom, shape validation (~1 min)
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

## Module 4 findings: cooling and PUE

![Cooling](docs/fig_cooling.png)

No cooling curve for Kao's halls is published, so the model separates **shape** from **level**:
- **Shape:** how the equipment works. Halls 1–2 use indirect evaporative cooling with no compressors: fans only when dry-bulb is at or below 16 °C, then fan and spray power rise with wet-bulb up to the exchanger limit (Wei et al. 2024, *Buildings* 14:3623). Hall 3 sends ~75% of its heat to direct-to-chip liquid (Vertiv/NVIDIA) and the rest to air.
- **Level:** calibrated so the base-year annual mean hits three published anchors.
  - Low: Excool vendor pPUE 1.025 for London.
  - Base: Excool "indirect adiabatic PUE 1.15".
  - High: Kao SLA 1.2.
- **What the model predicts** (not calibrated): the hourly swing, the **peak-hour PUE** (what the grid cap sees) and the design-year behaviour.

Electrical losses (UPS, distribution, lighting) are 2% / 5.5% / 7% of IT. The 2% is from Zhang, Masanet & Wang; the 7% from an AI data-centre grid review. Both are on arXiv and linked in the register.

| Case (2025 weather, U = 0.90) | Annual campus PUE | Campus PUE at site peak | Site peak (MW) |
|---|---|---|---|
| Low | 1.039 | 1.053 | 33.4 |
| Base | 1.135 | 1.190 | 37.7 |
| High | 1.189 | 1.268 | 40.2 |

**Comparison with published values.** The base annual PUE of 1.135 lies inside the published cool-climate IEC band (1.06–1.15, unrated) and below Kao's SLA of 1.2. The high case meets the SLA for halls 1–2 by construction.

**What it means for the grid cap (Phase 2):**
- **At 43.5 MVA (41.3 MW):**
  - Base case at U = 0.90: fits.
  - Base case at U = 1.0: over in 122 h by up to 0.56 MW (30 MWh/yr). This is a battery-sized problem.
  - High case at U = 1.0: over in 1,646 h by up to 3.3 MW (1.6 GWh/yr).
- **At 30 MVA or N-1 (29 MVA)** (29 MVA retired as the N-1 case in 8e; kept as a stress case): Phase 2 is over the cap in **all 8,760 hours**, by 9–17 MW. That is a grid-upgrade problem, which no battery solves. Settling the true firm capacity is therefore the most important open question so far.
- **Peak PUE matters more than annual PUE.** At 1.19 (base), the hypothesis's flat 1.2 is close for peaks but overstates annual energy.
- **No compressors means a thermal risk.** Supply air cannot be held at 24 °C in about 86 h/yr (1,730 h in 20 years). It exceeds the ASHRAE recommended 27 °C in 65 h over 20 years and never exceeds the allowable 32 °C.
- **Design year.** Peak PUE is the same in 2020 and 2025, because the curve saturates at the wet-bulb limit in both years. The hotter year adds hours at peak but does not raise the peak itself.

## Module 5 findings: PyPSA Phase 2 optimisation

The model is a single-bus PyPSA network: a capped grid import (cap MVA × pf at the flat tariff), a battery that the optimiser sizes, and fixed site demand from Module 4. Generators are **emergency-only** in the base case, as the permit requires. A counterfactual lets the existing sets peak-shave, labelled **needs a permit variation**. Cost is annualised: energy, battery capex × CRF (3% real, 20 yr) plus fixed O&M, and degradation. An unserved-energy slack carries a penalty that is a numerical device only. Any non-zero value is reported as **infeasible**, never priced.

**Validation, every run:** power balance error 0 MW in every hour, state of charge within bounds, cap respected. The limiting cases (no cap, cap above peak, single event sized by hand, shadow price equal to avoided battery capex) all pass in `tests/test_network.py`.

| Phase 2 case @ 43.5 MVA (41.3 MW) | Battery (MWh) | Battery MW needed | Extra cost vs no cap (£k/yr) | Cap shadow price (£k per MW-yr) | Rule-based battery |
|---|---|---|---|---|---|
| U = 0.90, base PUE | 0 | 0 | 0 | 0 | 0 |
| U = 1.0, base PUE | 2.8 | 0.56 | 63 | 157 | 2.8 MWh: same answer |
| U = 1.0, high PUE | **141** | 3.3 | **3,131** | **3,945** | 39 MWh: **fails** (180 MWh unserved) |

At **30 MVA and N-1 (29 MVA)** every Phase 2 case is **infeasible**. No battery size works, because site demand exceeds the cap in every hour and the battery never gets to recharge.

![Pareto](docs/fig_pareto.png)
![Dispatch](docs/fig_dispatch_week.png)

**Maximum IT supportable (Phase 2 hall mix)**, exact closed forms (see `sweeps.py`):

| Grid cap | No storage, base / high PUE | + battery (feasibility limit) | + existing generators (counterfactual, ≤500 running h/yr) |
|---|---|---|---|
| N-1 29 MVA | 23.2 / 21.7 MW | 25.4 / 24.2 MW | 24.0 / 22.7 MW |
| 30 MVA | 23.9 / 22.5 MW | 26.3 / 25.1 MW | 24.8 / 23.5 MW |
| 43.5 MVA | **34.7** / 32.6 MW | 38.1 / 36.4 MW | 36.0 / 34.1 MW |

The battery limits are feasibility edges (unlimited size), not economic optima; cost rises sharply towards them (see Pareto). *Corrected 5 Dec:* the generator column first used the LP energy proxy (≤ 500 h × MW). That allowed thin output over >500 h and overstated the limit at 43.5 MVA as 41.3 MW. It now counts running hours, consistent with the Module 7 MILP.

**What this says about the hypothesis:**
- The hypothesis holds: at 43.5 MVA, about 34.7 MW of IT fits without storage, against the 34.4 MW you estimated.
- Phase 2 at full nameplate is just over the line. With base cooling, a **~3 MWh battery** fixes it for about £63k/yr.
- If cooling performs like the high case (Kao's SLA as an annual figure), the hot-week deficit becomes **multi-day**. The battery has to grow to 141 MWh, and the marginal MW of grid is worth about **£3.9m/yr**. ~~Peak-shaving with the existing generators would be cheaper (£78.4m vs £81.0m/yr total) but needs a permit change.~~ **Corrected in Module 7:** the LP's energy proxy let the generators run 1,646 h. With true running hours (≤500 h, site-wide), generators alone cannot cover this case; battery + generators can (£78.56m/yr).
- A simple rule-based battery sizing (largest single event) is fine when events are isolated but **under-sizes by 3.6×** when they run back to back. That is the case for optimisation.
- The 43.5 MVA vs 29–30 MVA question still dominates everything else. *Resolved in 8e:* UKPN circuit ratings give 46.1 MVA at N-1, so 43.5 MVA is firm at circuit level (match to Kao inferred).

## Module 6 findings: connection scenarios

All knobs are adjustable (`run_module6.py --X --N --cap --events --hours --delay`). Defaults are ASSUMED and listed in the register. Phase 2 load is U = 0.90 with base PUE unless stated.

**1. Curtailment (import cut to X × cap for N hours, centred on the peak hour)**

![Curtailment](docs/fig_curtailment.png)

- The battery's **power** is set by X alone: 17 MW at X = 50% and 38 MW at X = 0. Its **energy** grows in line with N: 79 MWh for the default 50% / 4 h event, and about 1 GWh for a 24 h full cut.
- The existing standby sets ride through the default event for a net extra £23k/yr (68 MWh of fuel, less the grid energy it replaces). **Whether a DNO-instructed curtailment counts as "emergency" under the permit is UNCONFIRMED.**

**2. Non-firm / N-1 connection (43.5 MVA normally, 29 MVA firm during events)**

*Update (8e): UKPN data puts circuit N-1 at 46.1 MVA, so this is now a stress case for Phase 2. The method applies directly to Phase 3, where the grid really is short.*

| Events × hours (on the worst days) | Constrained h/yr | Battery only | Generators | Generator hours vs 500 h/yr permit |
|---|---|---|---|---|
| 1 × 4 | 4 | 47 MWh | 40 MWh | ✓ |
| 4 × 12 (default) | 48 | 134 MWh, +£2.9m/yr | 445 MWh, +£0.15m/yr | ✓ |
| 12 × 12 | 144 | 134 MWh | 1,328 MWh | ✓ |
| 4 × 48 | 192 | 458 MWh, +£10m/yr | 1,514 MWh, +£0.5m/yr | ✓ |
| 12 × 48 | 576 | 872 MWh, +£19m/yr | 4,410 MWh | **✗ 576 h** (if the cap is site-wide; basis UNCONFIRMED) |

A circuit outage is exactly what standby generators are for. So **even if only 29 MVA is firm, Phase 2 fits on a non-firm 43.5 MVA connection backed by the existing generators**, as long as constrained hours stay under the permit limit. A battery alone is the wrong tool for N-1 events.

**3. Ramped connection and cost of delay (firm 29 → 43.5 MVA after 3 years; KLON-03 ramps 0.5 → 0.75 → 0.9)** *(stress case after 8e)*

![Cost of delay](docs/fig_cost_of_delay.png)

- **Wait** (energise only what fits under the firm cap): **135 GWh of IT service forgone** over 3 years.
- **Bridge** (non-firm 43.5 MVA now, generators cover the events): **£269k extra** over 3 years.
- **Break-even: £2 per MWh of IT.** Bridging pays if one MWh of delivered IT service is worth more than £2 to the operator. This is our own model; no external revenue or NPV figures are used.
- **Caveats:** this assumes UKPN would offer a non-firm 43.5 MVA connection and that the generators may run in N-1 events. The battery is re-sized each year in the bridge case. "Wait" scales the whole campus pro rata, a simplification.

## Module 7 findings: Pyomo cross-check and generator MILP

![MILP](docs/fig_milp.png)

**Cross-check.** The same Phase 2 problem is written out by hand in Pyomo (balance, state of charge, cap, battery sizing, generators) and solved with HiGHS. Case: U = 1.0, high PUE, 43.5 MVA.

| Run | PyPSA objective (£/yr) | Pyomo objective (£/yr) | Relative difference | Battery (MWh) PyPSA / Pyomo |
|---|---|---|---|---|
| A: battery only | 80,995,663 | 80,995,663 | 0.0 | 141.182 / 141.182 |
| B: generators only (LP) | 78,381,345 | 78,381,345 | 0.0 | – |
| C: battery + generators (LP) | 78,321,519 | 78,321,519 | 0.0 | 6.219 / 6.219 |

**Mixed-integer generator model.** Integer sets of each installed type: 3 SDMO X2200C, 11 MTU DS2250, 11 DS4000.
- Fuel: straight lines through the datasheets filed with the EA permit. DS2250: 23.5 l/h no-load + 247.5 l/MWh.
- Minimum load: 30% per running set (Caterpillar guidance; high case 50%).
- Start cost: £50 per start (ASSUMED, range £0–200).
- Running hours: a true count, ≤ 500 h/yr site-wide.

| Run | Battery (MWh) | Generator MWh | Generator hours | Extra vs no cap | Solve time |
|---|---|---|---|---|---|
| B LP: generators only | – | 1,562 | **1,646 ✗** | £0.52m | 1 s |
| C LP: battery + generators | 6.2 | 907 | **605 ✗** | £0.46m | 8 s |
| B′ MILP: generators only | – | 1,066 | 500 | **infeasible**: 496 MWh unserved | 24 s |
| C′ MILP: battery + generators | **24.3** | 355 | 251 ✓ | **£0.70m** | 19 s |

- **The LP energy proxy (≤ 500 h × MW) hides permit breaches.** It spreads output thinly over many hours. Once running hours are counted properly, generators alone cannot cover the high-PUE hot weeks.
- **The right answer is a mix:** a 24 MWh battery handles the many small evening shoulders, and the generators handle the deepest few hundred hours. That costs £0.70m/yr extra, against £3.13m/yr for a battery alone (still a counterfactual needing a permit variation).
- **Solve-time effect:** the MILP takes 2–3× the LP time (19–24 s vs 1–8 s) and closes to within the 0.5% gap. This is tractable for a full year at hourly resolution.
- **Module 6 check:** the N-1 results there already count real generator hours (`gen_hours`), but they do not enforce minimum load. That has a small effect, because outage events need several MW.

## Module 8 findings

### 8a: Sub-second AI swing stress test

![AI swing](docs/fig_ai_swing.png)

The peak hour is rebuilt at **0.25 s steps**. Training IT swings as a 2.5 s square wave, and one training restart is added (drop to idle for 60 s, then a step back up). Cooling stays hourly because of thermal inertia. A 1 s step would alias the 2.5 s wave (3 highs : 2 lows); a test now catches that.

- Training is ~40% of Phase 2 IT in the base mix, so the brief's **10–15% site-level swing** means 25–38% of training power.
- **At U = 0.90:** even a 16% site-level swing peaks at 40.7 MW, under the 41.3 MW cap.
- **At U = 1.0 (nameplate):** the battery needs **2.6–3.7 MW** for 10–15% swings, against 0.56 MW from the hourly model (5–6×). The hourly-sized 2.84 MWh battery at 1C covers swings up to about 11% site-level; at 0.5C, only about 4%.
- **It's a power requirement, not an energy one:** about 1 kWh above the cap per half-cycle. A training restart is the largest single step the connection sees, about **13 MW in one step**.
- **Assumptions:** the cap is enforced instantaneously (if the DNO meters on 30-min averages, the swings disappear), and all halls swing in phase. Both are ASSUMED and conservative.

### 8b: Phase 3 (KLON-04) and Plot F

![Phase 3 and Plot F](docs/fig_phase34.png)

- **Phase 3** (71.2 MW IT, U = 0.90, KLON-04 hybrid, base cooling) needs **79.1 MVA without storage**, 1.8× the dated 43.5 MVA. A battery lowers the minimum to 72.5 MVA; the existing generators (≤ 500 h) to 76.4 MVA.
- **KLON-04 cooling choice** moves the requirement by ~2.9 MVA: 81.5 (air) / 79.1 (hybrid) / 78.6 (mostly liquid). The cooling performance case moves it by ±5–6 MVA. Cooling *performance* matters more than cooling *type*.
- **Plot F:** each 5 MW of added IT needs about **5.5 MVA** more. On-site options stop being enough at these points:

| Grid cap (hypothetical upgrade) | Plot F IT that fits: no storage / + battery / + generators (≤ 500 h) |
|---|---|
| 80 MVA | +0.5 / +7 / +3 MW |
| 90 MVA | +10 / +17 / +12.5 MW |
| 100 MVA | +19 / +27 / +22 MW |
| 120 MVA | +37 / +47 / +41 MW |
| 150 MVA | +64.5 / +76.5 / +69 MW |

- At a fixed 80 MVA, the battery grows from 40 MWh (+5 MW) to 188 MWh (+6 MW) to 1.4 GWh (+7 MW). **Storage buys about 7–10 MW of headroom at any cap; beyond that it's a grid question.** The full 79 MW of Plot F potential needs about **165 MVA** without storage.

### 8c: Tornado and which gaps matter

![Tornado](docs/fig_tornado.png)

| Rank | Known gap | Biggest effect: H1 Phase 2 extra cost at 43.5 MVA (base £63k/yr) | H2 Max IT at 43.5 MVA (base 34.7 MW) | H3 Phase 3 MVA (base 79.1) |
|---|---|---|---|---|
| 2 | **Grid supply (MVA, N-1, pf)** | £0 at 46.1 MVA (circuit N-1); pf 0.92 → £396k | ±1.1 MW (pf) | ±2.5 MVA (pf) |
| 1 | **Cooling performance** | £0–421k (IEC level) | **33.6–37.2 MW** | 75.4–80.9 |
| 1 | **Hall loads (KLON-03 22 MW, utilisation)** | **infeasible** at 22 MW | +0.1 MW | +4.8 MVA |
| 1 | **KLON-04 size** (30 / 47.8 MW) | – | – | **72.5–92.0 MVA** |
| 4 | Battery data (re-sourced Dec 2026: BNEF, PNNL, NREL ATB, DESNZ) | £19–100k (capex £83–450/kWh) | – | – |
| 4 | AI load shape (synthetic) | £48–87k (workload mix) | ±0.04 MW | ±0.1 MVA |
| 5 | Discount, DoD, C-rate | £63–117k (12% private) | – | – |
| 7 | Market prices | ~0 | – | – |
| – | Generator data, carbon intensity | no effect on these headlines | – | – |

- **The hypothesis survives all ranges.** No storage, the max IT at 43.5 MVA is **33.6–37.2 MW** against the claimed 34.4 MW. The whole spread comes from cooling level, power factor and electrical losses.
- **The four gaps worth chasing:**
  1. power factor and on-campus transformer ratings (circuit N-1 is now answered from UKPN data; see 8e)
  2. measured cooling performance (PUE at peak)
  3. what Nebius's 22 MW actually is
  4. KLON-04's real size
- **Gaps that barely matter** for these headlines: battery data quality, AI load-shape details, tariff, discount rate, generator fuel/capex.
- **Carbon intensity** has no effect on cost here; see 8d for the hourly carbon analysis.

### 8d: Hourly grid carbon and the carbon-weighted variant

**Data:** NESO *Historic generation mix and carbon intensity* (half-hourly `CARBON_INTENSITY`, 2009 to date, NESO Open Data Licence). Averaged to UTC hours for 2025; provenance and checksums are in `data/raw/carbon/SOURCE.md`. The **2025 mean is 126.9 g/kWh**, matching the brief's 126–127.

| Phase 2 | Grid energy | CO₂, flat 126.9 g/kWh | CO₂, hourly NESO | Load-weighted CI |
|---|---|---|---|---|
| U = 0.90 | 300.7 GWh | 38,162 t | 38,205 t | 127.0 g/kWh |
| U = 1.0 | 334.1 GWh | 42,402 t | 42,450 t | 127.0 g/kWh |

**Carbon-weighted dispatch** (shadow carbon price added to imports; Phase 2, U = 1.0, 43.5 MVA):

| Carbon price (£/t, ASSUMED) | Battery (MWh) | CO₂ saved (t/yr) | Extra money cost | Abatement cost |
|---|---|---|---|---|
| 0–100 | 2.84 | 0–2.5 | ~£0 | – |
| 200 | 2.84 | 15.5 | £2.2k | £139/t |
| 400 | 2.84 | 39.1 | £9.1k | £233/t |

- A near-flat data-centre load sees the average grid: hourly accounting moves annual CO₂ by **0.1%**.
- **Carbon arbitrage is not a reason to build a battery here.** Even at £400/t the optimiser adds no storage beyond what the grid cap needs. The existing battery saves < 0.1% of emissions, because round-trip losses eat most of the within-day CI spread.
- **The carbon levers are energy, not timing:** PUE (cooling) and the grid's own intensity. 2024 averaged 124.0 g/kWh; 2026 so far 147.0; the Electricity Maps basis gives 176 (+39%).

### 8e: UKPN Open Data (LTDS May 2026 and data-centre demand profiles)

Retrieved 7 Dec 2026 from the UKPN Open Data Portal (signed-in API). Frozen extract and provenance: `data/raw/ukpn/`. Code: `src/kao/ukpn.py`, `src/kao/run_module8e.py`.

**Campus circuits (SOURCED ratings; the match to Kao is INFERRED).** LTDS Table 1 lists three 33 kV circuits from "EPN 0236" to Harlow West Grid, 5.0 km each, rated 403 A summer / 445 A winter. Count, voltage and length match the brief's three circuits.

| | Summer | Winter |
|---|---|---|
| One circuit (√3 × 33 kV × I) | 23.0 MVA | 25.4 MVA |
| All three | 69.1 MVA | 76.3 MVA |
| **N-1 (two circuits)** | **46.1 MVA** | **50.9 MVA** |

- **N-1 at circuit level covers the 43.5 MVA contract.** The earlier ASSUMED "N-1 = 29 MVA" (two-thirds of 43.5) is retired. The 29 MVA results in Modules 5–6 stay in the repo as a stress case only.
- UKPN's own *Data Centres by Local Authority* lists **43.5 MVA operational** in Harlow, matching Kao's figure, and **168.2 MVA in the pipeline**.
- Still unknown: the on-campus 33/11 kV transformer ratings, which could bind before the circuits do.

**Harlow West Grid, the upstream substation (SOURCED, LTDS Tables 2a/3a).** The 2014 RDP13 picture (2 × 90 MVA) is superseded.

| Harlow West 33 kV | Summer | Winter |
|---|---|---|
| Grid transformers | 3 × 90 MVA | 3 × 117 MVA |
| Firm capacity | 86.4 MW | 109.7 MW |
| Max demand 2025/26 | 42.2 MW | 51.6 MW |
| Forecast 2030/31 | 49.5 MW | 59.1 MW |

- **No Harlow West reinforcement** is in UKPN's infrastructure-projects list. There is also 16 MW of other demand at budget-estimate stage at Harlow West, plus 100 MW at Epping and 50 MW at Welwyn.
- We don't know how much of the forecast is already Kao. So headroom for Kao in summer 2030/31 is **36.9 MW** (none of it is Kao) to **58.0 MW** (all of Phase 1's 21.1 MW is already in it).

| Case (min supply with battery) | Circuits N-1 (43.8 MW) | Harlow West headroom (36.9–58.0 MW) |
|---|---|---|
| Phase 2, ramp base (34.4 MW) | fits | fits |
| Phase 2, U = 1.0 (38.2 MW) | fits | fits only if Kao's draw is already in the forecast |
| Phase 3 (68.9–76.5 MW) | **does not fit** | **does not fit** |

**Phase 3 is a substation problem, not a campus-connection problem.** It needs more circuits *and* either a fourth Harlow West transformer or a new 132 kV supply. That is a multi-year UKPN project with none currently planned. This makes the Module 6 cost-of-delay results the relevant ones for KLON-04.

**Fleet evidence (UKPN *Data Centre Demand Profiles*, ~96 anonymised sites, half-hourly from Jan 2023, CC BY 4.0).** Utilisation is import ÷ the meter's maximum import capacity.
- **Peak utilisation.** Over 75 active sites, p99 utilisation has a median of **0.35** and a 90th percentile of 0.58. **No site exceeds 0.75.** The fastest-growing extra-high-voltage site went from 0.26 to 0.45 mean in three years.
- **What that means for our ramps.** Our U = 0.9–1.0 cases mean Phase 2 at 0.91–1.01 of the 43.5 MVA contract, above every observed UK site. **The ramps are a conservative stress case for a legacy colocation campus.** AI training halls may behave differently: the fleet is mostly pre-2025 colocation.

![UKPN validation](docs/fig_ukpn_validation.png)

| Shape check (Phase 2 base vs 56 active EHV/HV sites) | Model | UKPN fleet |
|---|---|---|
| Summer/winter (JJA/DJF) | 1.021 | 1.050 |
| Daily swing (hourly max − min, normalised) | 0.082 | 0.064 |
| Peak hour (UK local) | 14:00 | 13:00 |
| Hourly shape correlation | 0.97 | – |
| Monthly shape correlation | 0.63 | – |

- **The daily shape matches well.** The model's swing is a little larger, which is conservative for peak sizing.
- **The fleet's seasonal uplift is bigger (+5% vs +2%), but partly an artefact.** The fleet has an autumn dip (Oct–Dec 0.94–0.97) that cooling doesn't explain. Sites ramp up over time, and December has one less year of data (2026 isn't complete), so the growth trend pulls late-year months down. **Treat +5% as an upper bound on the weather effect.** It is still inside the range our cooling tornado already covers (IEC level high case).

## Performance notes (audit, 5 Dec)

| Step | Before | After | How |
|---|---|---|---|
| Weather load + clean + wet-bulb (20 yr) | 7.3 s every script run | 0.05 s | Parquet cache keyed on raw-file names, sizes and mtimes; test checks cache = fresh pipeline |
| Max IT with battery / generators | 4–5 LP solves × ~8 s per point (bisection) | < 1 ms per point | Exact closed forms; tests pin them to the LP and MILP they replace |
| One hourly-year LP (43,800 rows) | 7–11 s | unchanged | HiGHS accounts for ~6 s. Simplex, IPM, IPM without crossover, PDLP and direct vs LP-file transfer were all benchmarked; none is consistently faster. This is near the floor for the formulation |
| Pyomo build (LP / MILP) | 0.5 s / 1.6 s | unchanged | Not a bottleneck |
| Parallel sweeps | **deadlocked** after the Parquet cache was added (forked workers inherit pyarrow thread state) | runs | Process pools now use the `spawn` start method; entry scripts have `if __name__ == "__main__"` guards |

## Input sources (Dec 2026 update)

Inputs that previously cited only the case-study brief were traced to primary sources where possible (full links in `config/assumptions.yaml`):
- **Battery:** capex range £83–450/kWh (BNEF 2025 turnkey survey; UK installer range), fixed O&M 0.43–4% (PNNL 2022; NREL ATB 2025), round-trip efficiency low 0.85 (DESNZ 2025 fleet average), cycle life (PNNL 2022). Base values unchanged; base efficiency and life sit at the optimistic end of these sources.
- **Discount rate:** 3% is the current Green Book rate (HM Treasury 2026 review).
- **HVO:** 1.5–5% more fuel by volume (Caterpillar test; Cummins FAQ).
- **Campus:** 150 MW IT potential (Kao Data); 43.5 MVA from Harlow West over three 33 kV circuits (DCD; Baxtel).
- **Still from the brief only:** the extra-large-band tariff value (the DESNZ spreadsheet could not be downloaded here), the 10–15 MW per 100 MW AI swing figure, battery degradation cost and the 30 MVA early report.

## Data licence and attribution

UKPN data: UK Power Networks Open Data Portal (LTDS May 2026 tables; Data Centres by Local Authority; Data Centre Demand Profiles), licence as listed per dataset on the portal (CC BY 4.0 for the demand profiles). Sites in the demand profiles are anonymised by UKPN; this study makes no attempt to identify them.

Weather data: **Meteostat**, CC BY-NC 4.0 (<https://meteostat.net/en/legal>), from NOAA ISD-Lite and DWD. Used here for non-commercial research. The raw files are in `data/raw/stansted/`, unchanged.

