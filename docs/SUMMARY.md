# Kao Data Harlow: grid, storage and cooling, a one-page summary

*An independent study built only on public data. It is not Kao Data's internal design. Karthik Rohit Kosuru, December 2026. Code, data and the assumption register: this repository.*

**Question.** Using the dated 43.5 MVA supply, what is the least-cost mix of grid, battery, generators and cooling for each build phase? And does the claim "43.5 MVA × 0.95 / PUE 1.2 ≈ 34.4 MW of IT" hold up?

**Method.**
- A full hourly year (8,760 h), built on 20 years of Stansted weather.
- Wet-bulb-driven cooling, calibrated to published PUE anchors.
- Synthetic AI training and inference load.
- Optimisation with PyPSA, an independent Pyomo cross-check that matches it to the pound, and a generator MILP that counts permit hours.
- A 0.25 s stress test for training power swings.
- Every input is tagged SOURCED, UNCONFIRMED or ASSUMED, and every ASSUMED one is run across its range.

## Answers

| Phase (IT) | Grid need | Least-cost answer |
|---|---|---|
| **Max IT at 43.5 MVA** | – | **34.7 MW** with no storage (range 33.6–37.2). **The 34.4 MW claim holds.** |
| **P2** KLON-01/02/03 (35.2 MW) | 34.4–38.2 MW | At the realistic ramp (U = 0.9): **nothing extra**. At full nameplate: a **~3 MWh battery, £63k/yr**. If cooling performs only at the SLA level: £3.1m/yr with a battery alone, or **£0.70m/yr** with a 24 MWh battery plus generators (needs a permit variation). |
| **P3** + KLON-04 (~71 MW) | **72.5–79 MVA** | **A grid problem, not a storage problem.** It exceeds the campus circuits' N-1 capacity (46 MVA) *and* the room left at Harlow West Grid (37–58 MW in summer 2030/31). No reinforcement is planned there. |
| **P4** Plot F (sweep) | +5.5 MVA per 5 MW of IT | At any cap, storage buys only **7–10 MW** of headroom. All of Plot F needs **~165 MVA**. |

**What the shadow price means.** At full nameplate, one more MW of grid capacity saves Phase 2 **£157k a year**, because it removes the battery. That is roughly the most it is worth paying UKPN for each extra MW per year. If cooling turns out at the SLA level, the figure jumps to **£3.9m per MW-year**. This shows how sharply the value of capacity rises once deficits run for several days.

## Findings that change decisions
1. **Utilisation decides Phase 2, not hardware.** UKPN's measurements from 75 UK data-centre sites show peaks at a median of **35%** of contracted capacity, with none above 75%. Our U = 0.9–1.0 cases are therefore a deliberate stress test.
2. **Peak-hour PUE matters more than annual PUE.** The annual PUE is 1.135, but at the site's peak it is 1.19. Cooling performance is the largest uncertainty in the study (±1.8 MW of supportable IT).
3. **Generators and batteries do different jobs.** Batteries cover short, frequent shoulders. Generators cover deep, rare events, but only within the 500 h permit. If the model ignores the hours limit, it hides permit breaches.
4. **AI swings are a power problem.** At nameplate, 10–15% swings need a **2.6–3.7 MW** battery, 5–6 times the hourly answer. A training restart is about a 13 MW step. This only applies if the cap is metered instantaneously.
5. **Carbon timing is not a business case for a battery.** Even at £400/t, the optimiser adds no storage. Emissions (38–42 kt/yr) follow energy and PUE, not the time of use.

## Gaps that matter, ranked
1. Measured cooling performance, and peak PUE in particular.
2. What Nebius's 22 MW actually is, and the real hall utilisation.
3. KLON-04's size (72.5–92 MVA for Phase 3).
4. Site power factor, and the ratings of the on-campus transformers.

The remaining gaps barely move the headlines: battery cost data, load-shape detail, tariff, discount rate and generator data.

## Validation
- Power balance is zero in every hour.
- PyPSA and Pyomo agree to 0.0%.
- The closed-form limits are pinned to the LP and MILP results by tests.
- The synthetic daily shape correlates at **0.97** with the UKPN fleet.
- There are 77 automated tests.

**Limitations.** Loads are synthetic. The cooling curve shape comes from the literature, not from Kao. Matching the 33 kV circuits to Kao is an inference. Costs are annualised estimates, not quotes.
