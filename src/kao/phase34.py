"""Module 8b - Phase 3 (+KLON-04) and Phase 4 (Plot F sweep).

Minimum grid cap for a given site load L(t) (MW; divide by power factor for MVA):
  no storage : cap = max L
  battery    : smallest cap with  sum (L - cap)+  <=  RTE * sum (cap - L)+     (unlimited size, cyclic year)
  generators : smallest cap with  (hours with L > cap) <= 500  and  max L - cap <= installed MWe
               (counterfactual peak-shaving; existing 60.4 MWe only - KLON-04 sets are not in the permit)
These are exact for the stated assumptions (see sweeps.py); LP solves are used only for
costs and battery sizes at a chosen cap.
"""
from __future__ import annotations
import warnings; warnings.filterwarnings("ignore")

import numpy as np
import pandas as pd
from scipy.optimize import brentq

from kao.cooling import CoolingModel, cooling_types, pue_summary
from kao.load_it import it_profile, PHASES
from kao.network import Case, solve
from kao.register import Register
from kao.weather import load_clean

REG = Register(); PF = REG.get("power_factor")
W = load_clean(); W25 = W[W.index.year == 2025]
_CALIB = it_profile()["total"]
_CM = {}


def cooling_model(case="base"):
    if case not in _CM:
        _CM[case] = CoolingModel(W, case=case, calib_load=_CALIB)
    return _CM[case]


def site_load(phase=3, u=None, pue_case="base", klon04_cooling="hybrid", plotf_mw=0.0, klon04_case="base"):
    halls = PHASES[phase] if plotf_mw > 0 or phase < 4 else PHASES[3]
    it = it_profile(halls=halls, u_override=u, plotf_mw=plotf_mw, klon04_case=klon04_case)
    site = cooling_model(pue_case).site_power(it, W25, types=cooling_types(klon04_cooling))
    return site


def min_cap_none(L):
    return float(L.max())


def min_cap_bess(L, rte=None):
    rte = REG.get("bess_rte_ac") if rte is None else rte
    x = L.to_numpy()
    f = lambda c: rte * np.clip(c - x, 0, None).sum() - np.clip(x - c, 0, None).sum()
    return float(brentq(f, x.mean(), x.max(), xtol=1e-6))


def min_cap_gens(L, p_gen=None, hours=None):
    p_gen = sum(REG.get("gen_installed_mwe").values()) if p_gen is None else p_gen
    hours = int(REG.get("gen_emergency_hours_cap") if hours is None else hours)
    x = np.sort(L.to_numpy())[::-1]
    return float(max(x[hours], x[0] - p_gen))


def caps_row(L):
    return {"peak_MW": L.max(), "mean_MW": L.mean(),
            "MVA_no_storage": min_cap_none(L) / PF, "MVA_with_battery": min_cap_bess(L) / PF,
            "MVA_with_gens_500h": min_cap_gens(L) / PF}


def phase3_table():
    rows = []
    for cool in ("air", "hybrid", "mostly_liquid"):
        for pue in ("low", "base", "high"):
            for u in (None, 1.0):
                site = site_load(3, u, pue, cool)
                L = site[("campus", "total")]
                ps = pue_summary(site)
                rows.append({"KLON04_cooling": cool, "PUE_case": pue, "U": 0.9 if u is None else u,
                             "IT_peak_MW": site[("campus", "it")].max(),
                             "KLON04_annual_PUE": ps.loc["KLON04", "annual_PUE"],
                             "campus_annual_PUE": ps.loc["campus", "annual_PUE"], **caps_row(L)})
    return pd.DataFrame(rows)


def plotf_sweep(added=range(0, 80, 5), pue="base", cool="hybrid", u=None):
    rows = []
    for mw in added:
        L = site_load(4 if mw > 0 else 3, u, pue, cool, plotf_mw=float(mw))[("campus", "total")]
        rows.append({"PlotF_added_IT_MW": mw, **caps_row(L)})
    return pd.DataFrame(rows)


def thresholds_at_cap(cap_mva, pue="base", cool="hybrid", u=None, step=0.5, max_mw=79.0):
    """Added Plot F IT (MW) at which each option stops being enough at a FIXED grid cap."""
    cap = cap_mva * PF
    out = {"none": None, "battery": None, "gens_500h": None}
    for mw in np.arange(0, max_mw + step, step):
        L = site_load(4 if mw > 0 else 3, u, pue, cool, plotf_mw=float(mw))[("campus", "total")]
        ok = {"none": L.max() <= cap, "battery": min_cap_bess(L) <= cap, "gens_500h": min_cap_gens(L) <= cap}
        for k, v in ok.items():
            if out[k] is None and not v:
                out[k] = float(mw - step)
        if all(v is not None for v in out.values()):
            break
    return out


def battery_curve_at_cap(cap_mva, added, pue="base", cool="hybrid", u=None):
    rows = []
    for mw in added:
        L = site_load(4 if mw > 0 else 3, u, pue, cool, plotf_mw=float(mw))[("campus", "total")]
        r = solve(L, Case(cap_mva=cap_mva))
        rows.append({"PlotF_added_IT_MW": mw, "feasible": r.feasible, "bess_MWh": r.bess_mwh_nameplate,
                     "bess_MW_needed": r.bess_mw_used})
    return pd.DataFrame(rows)
