"""Module 8c - tornado sensitivity and "which gaps matter".

Each input is set to its low and then its high value (everything else at base) and three
headline numbers are recomputed:
  H1  Phase 2 at full nameplate (U = 1.0): extra cost per year to stay under 43.5 MVA,
      versus no cap  [GBP k/yr; LP]. Uncapped cost is exactly tariff x energy (no battery).
  H2  Max IT supportable at 43.5 MVA without storage, Phase 2 hall mix  [MW; closed form]
      -> the hypothesis' own number (34.4 MW claimed).
  H3  Grid MVA Phase 3 needs without storage, U = 0.90, KLON-04 hybrid  [MVA; closed form]
Inputs that are scenario switches (workload mix, KLON-04 cooling, weather year, discount
basis, C-rate) are handled as named alternatives rather than register low/high.
"""
from __future__ import annotations
import copy, warnings; warnings.filterwarnings("ignore")
from concurrent.futures import ProcessPoolExecutor
import multiprocessing as mp

import numpy as np
import pandas as pd

from kao.cooling import CoolingModel, cooling_types
from kao.load_it import it_profile, PHASES
from kao.network import Case, solve
from kao.register import Register
from kao.weather import load_clean

BASE = Register()
W = load_clean()
CALIB = it_profile(reg=BASE)["total"]           # calibration load held fixed at the base profile

# (input label, gap group, how to apply)  kind: reg = register low/high; special = named alternatives
INPUTS = [
    ("Grid cap (43.5 contract / 46.1 MVA circuit N-1)", "Grid supply (MVA, N-1)", ("cap", 43.5, 46.1)),
    ("Power factor",                             "Grid supply (MVA, N-1)",    ("reg", "power_factor")),
    ("IEC cooling level (annual anchor)",        "Cooling COP curves",        ("reg", "iec_annual_cooling_frac")),
    ("Liquid-loop cooling level",                "Cooling COP curves",        ("reg", "dlc_annual_cooling_frac")),
    ("Electrical losses (UPS, distribution)",    "Cooling COP curves",        ("reg", "elec_loss_frac")),
    ("IEC wet-bulb effectiveness",               "Cooling COP curves",        ("reg", "iec_wet_effectiveness")),
    ("IEC dry-mode limit",                       "Cooling COP curves",        ("reg", "iec_dry_limit_tdb_c")),
    ("IEC wet-mode onset",                       "Cooling COP curves",        ("reg", "iec_wet_onset_twb_c")),
    ("IEC peak/dry power ratio",                 "Cooling COP curves",        ("reg", "iec_peak_to_dry_ratio")),
    ("Supply air temperature",                   "Cooling COP curves",        ("reg", "supply_air_c")),
    ("Liquid share of hall-3 heat",              "Cooling COP curves",        ("reg", "dlc_liquid_fraction")),
    ("Liquid-loop peak/min ratio",               "Cooling COP curves",        ("reg", "dlc_peak_to_min_ratio")),
    ("Weather year (2025 base / 2020 design)",   "Cooling COP curves",        ("weather", 2025, 2020)),
    ("AI load growth: utilisation (0.95 / 1.0)", "Hall utilisation ramps",    ("u", 0.95, 1.0)),
    ("KLON-03 size (17.6 / 22 MW Nebius)",       "Hall utilisation ramps",    ("reg", "it_klon03_mw")),
    ("KLON-04 size (30 / 47.8 MW)",              "KLON-04 load & timing",     ("reg", "it_klon04_mw")),
    ("KLON-04 cooling (mostly liquid / air)",    "KLON-04 load & timing",     ("k4cool", "mostly_liquid", "air")),
    ("Workload mix (inference- / training-heavy)", "AI load shape (synthetic)", ("mix", "inference_heavy", "training_heavy")),
    ("Training run length",                      "AI load shape (synthetic)", ("reg", "training_mean_run_h")),
    ("Training gap length",                      "AI load shape (synthetic)", ("reg", "training_mean_gap_h")),
    ("Training idle fraction",                   "AI load shape (synthetic)", ("reg", "training_idle_frac")),
    ("Training jobs per hall",                   "AI load shape (synthetic)", ("reg", "training_jobs_per_hall")),
    ("Inference daily swing",                    "AI load shape (synthetic)", ("reg", "inference_diurnal_amp")),
    ("Inference peak hour",                      "AI load shape (synthetic)", ("reg", "inference_peak_hour_local")),
    ("Inference weekend factor",                 "AI load shape (synthetic)", ("reg", "inference_weekend_factor")),
    ("Enterprise daily swing",                   "AI load shape (synthetic)", ("reg", "enterprise_diurnal_amp")),
    ("BESS capex (£83 / £450 per kWh)",          "Battery data (unrated)",    ("reg", "bess_capex_gbp_per_kwh")),
    ("BESS fixed O&M",                           "Battery data (unrated)",    ("reg", "bess_fom_frac")),
    ("BESS round-trip efficiency",               "Battery data (unrated)",    ("reg", "bess_rte_ac")),
    ("BESS life",                                "Battery data (unrated)",    ("reg", "bess_calendar_life_yr")),
    ("BESS degradation cost",                    "Battery data (unrated)",    ("reg", "bess_degradation_usd_per_mwh")),
    ("BESS depth of discharge",                  "Discount, DoD, C-rate",     ("reg", "bess_dod")),
    ("BESS C-rate (0.25C / 1C max)",             "Discount, DoD, C-rate",     ("crate", "low", "high")),
    ("Discount rate (3% social / 12% private)",  "Discount, DoD, C-rate",     ("disc", 0.03, 0.12)),
    ("Electricity tariff (22.25 / 24.51 p/kWh)", "Market prices",             ("tariff", 22.25, 24.51)),
    ("Grid carbon intensity (126.5 / 176 g/kWh)", "Market prices",            ("none",)),
    ("Diesel/HVO price, generator capex",        "Generator data",            ("none",)),
]


def _setting(spec, side):
    """Return a dict of settings for side in {'low','high'}."""
    kind = spec[0]
    s = {"reg": {}, "cap": 43.5, "u": 1.0, "weather": 2025, "k4cool": "hybrid", "mix": "base", "crate": "high",
         "overrides": {}}
    v = lambda: spec[1] if side == "low" else spec[2]
    if kind == "reg":
        s["reg"][spec[1]] = BASE.get(spec[1], side)
    elif kind == "cap": s["cap"] = v()
    elif kind == "u": s["u"] = v()
    elif kind == "weather": s["weather"] = v()
    elif kind == "k4cool": s["k4cool"] = v()
    elif kind == "mix": s["mix"] = v()
    elif kind == "crate": s["crate"] = v()
    elif kind == "disc": s["overrides"]["discount_social"] = v()
    elif kind == "tariff": s["overrides"]["tariff_xl_p_per_kwh"] = v()
    return s


def evaluate(s: dict) -> dict:
    reg = copy.deepcopy(BASE)
    for k, val in s["reg"].items():
        reg.items[k]["base"] = val
    for k, val in s["overrides"].items():
        reg.items[k]["base"] = val
    pf = reg.get("power_factor")
    wy = W[W.index.year == s["weather"]]
    cm = CoolingModel(W, reg=reg, calib_load=CALIB)
    # H1, H2: Phase 2 at full nameplate
    it2 = it_profile(u_override=s["u"], mix_scenario=s["mix"], reg=reg)
    L2 = cm.site_power(it2, wy)[("campus", "total")]
    L2_u1 = L2 / s["u"]                                   # site load scales with u (cooling, losses ∝ IT)
    nameplate = it2.drop(columns="total").max().sum() / s["u"]       # peak-pinned: per-hall peak = u x nameplate
    h2 = 43.5 * pf / L2_u1.max() * nameplate                          # no-storage IT limit at 43.5 MVA
    cap_mw = s["cap"] * pf
    if L2.max() <= cap_mw:
        h1, feas = 0.0, True
    else:
        r = solve(L2, Case(cap_mva=s["cap"], c_rate=s["crate"]), reg)
        tariff = reg.get("tariff_xl_p_per_kwh") * 10
        feas = r.feasible
        h1 = (r.cost_gbp_yr - tariff * L2.sum()) / 1e3 if feas else np.nan
    # H3: Phase 3 at U = 0.9
    it3 = it_profile(halls=PHASES[3], mix_scenario=s["mix"], reg=reg)
    L3 = cm.site_power(it3, wy, types=cooling_types(s["k4cool"]))[("campus", "total")]
    return {"H1_extra_cost_GBPk": h1, "H1_feasible": feas, "H2_max_IT_MW": h2, "H3_phase3_MVA": L3.max() / pf}


def run(workers=2) -> tuple[dict, pd.DataFrame]:
    base = evaluate(_setting(("none",), "low"))
    jobs, meta = [], []
    for lab, grp, spec in INPUTS:
        if spec[0] == "none":
            continue
        for side in ("low", "high"):
            jobs.append(_setting(spec, side)); meta.append((lab, grp, side))
    with ProcessPoolExecutor(workers, mp_context=mp.get_context("spawn")) as ex:
        res = list(ex.map(evaluate, jobs))
    rows = {}
    for (lab, grp, side), r in zip(meta, res):
        d = rows.setdefault(lab, {"input": lab, "gap_group": grp})
        for k, v in r.items():
            d[f"{k}_{side}"] = v
    df = pd.DataFrame(rows.values())
    for lab, grp, spec in INPUTS:                          # inputs with no effect on these headlines
        if spec[0] == "none":
            df.loc[len(df)] = {"input": lab, "gap_group": grp,
                               **{f"{k}_{sd}": base[k] for k in base for sd in ("low", "high")}}
    return base, add_swings(df)


HEADS = ("H1_extra_cost_GBPk", "H2_max_IT_MW", "H3_phase3_MVA")


def add_swings(df: pd.DataFrame) -> pd.DataFrame:
    """|high - low|; an infeasible endpoint (NaN) is an unbounded effect -> inf.
    (np.fmax/np.fmin would silently drop the NaN and report 0 - the bug this replaces.)"""
    df = df.copy()
    for h in HEADS:
        lo, hi = df[f"{h}_low"].astype(float), df[f"{h}_high"].astype(float)
        sw = (hi - lo).abs()
        df[f"{h}_swing"] = sw.where(lo.notna() & hi.notna(), np.inf)
    return df


def gaps_table(df: pd.DataFrame, base: dict) -> pd.DataFrame:
    """Rank gap groups within EACH headline by their largest swing (infeasible = largest),
    then order groups by their best rank across headlines, ties broken by the sum of ranks.
    Groups with no effect on any headline go last."""
    rows = []
    for grp, g in df.groupby("gap_group"):
        r = {"gap_group": grp}
        for h in HEADS:
            sw = g[f"{h}_swing"].max()
            r[f"{h}_max_swing"] = sw
            r[f"{h}_driver"] = g.loc[g[f"{h}_swing"].idxmax(), "input"] if sw > 1e-6 else "-"
        rows.append(r)
    t = pd.DataFrame(rows)
    for h in HEADS:
        t[f"{h}_rank"] = t[f"{h}_max_swing"].where(t[f"{h}_max_swing"] > 1e-6).rank(ascending=False, method="min")
    ranks = t[[f"{h}_rank" for h in HEADS]]
    t["best_rank"] = ranks.min(axis=1).fillna(99)
    t["rank_sum"] = ranks.fillna(99).sum(axis=1)
    return t.sort_values(["best_rank", "rank_sum"]).reset_index(drop=True)
