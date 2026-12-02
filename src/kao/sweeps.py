"""Module 5 sweeps: Pareto (grid cap vs annual cost) and maximum IT supportable per cap.

Key simplification (exact here, not an approximation): cooling and losses scale with IT,
and the IT shape is pinned to its peak, so site load at utilisation u is u * L1(t),
where L1 is the site load at u = 1. So:
  * without storage, the max IT is analytic:  u_max = cap / max(L1)
  * with storage or generators, u_max is found by bisection on LP feasibility.
"""
from __future__ import annotations
import warnings; warnings.filterwarnings("ignore")
from concurrent.futures import ProcessPoolExecutor
import pandas as pd

from kao.network import Case, solve
from kao.register import Register

PF = Register().get("power_factor")
PHASE2_IT_MW = 35.2


def _cost(args):
    L, cap, label = args
    r = solve(L, Case(cap_mva=cap))
    return {"load": label, "cap_MVA": cap, "cap_MW": cap * PF, "feasible": r.feasible,
            "cost_GBPm_yr": r.cost_gbp_yr / 1e6 if r.feasible else None,
            "bess_MWh": r.bess_mwh_nameplate, "bess_MW_needed": r.bess_mw_used,
            "shadow_GBPk_per_MW_yr": r.cap_shadow_gbp_per_mw_yr / 1e3 if r.feasible else None}


def pareto(loads: dict, caps, workers=2) -> pd.DataFrame:
    jobs = [(L, c, lab) for lab, L in loads.items() for c in caps]
    with ProcessPoolExecutor(workers) as ex:
        return pd.DataFrame(list(ex.map(_cost, jobs)))


def _max_u(args):
    L1, cap, label, option, tol = args
    cap_mw = cap * PF
    lo = cap_mw / L1.max()                                   # analytic no-storage limit
    if option == "none":
        return {"load": label, "cap_MVA": cap, "option": option, "u_max": lo, "IT_max_MW": lo * PHASE2_IT_MW, "solves": 0}
    case = Case(cap_mva=cap, allow_bess=(option == "bess"), gen_peak_shave=(option == "gens"))
    hi = cap_mw / L1.mean()                                  # energy limit: cannot import more than cap every hour
    if option == "gens":
        hi = (cap_mw + sum(Register().get("gen_installed_mwe").values())) / L1.min()
    k = 0
    while hi - lo > tol:
        mid = 0.5 * (lo + hi); k += 1
        ok = solve(L1 * mid, case).feasible
        lo, hi = (mid, hi) if ok else (lo, mid)
    return {"load": label, "cap_MVA": cap, "option": option, "u_max": lo, "IT_max_MW": lo * PHASE2_IT_MW, "solves": k}


def max_it(loads_u1: dict, caps, options=("none", "bess", "gens"), tol=0.005, workers=2) -> pd.DataFrame:
    jobs = [(L, c, lab, o, tol) for lab, L in loads_u1.items() for c in caps for o in options]
    with ProcessPoolExecutor(workers) as ex:
        return pd.DataFrame(list(ex.map(_max_u, jobs)))


if __name__ == "__main__":
    import sys
    sys.path.insert(0, "src/kao")
    from run_module5 import phase2_loads
    L = phase2_loads()
    loads_u1 = {"base PUE": L["U=1.0, base PUE"], "high PUE": L["U=1.0, high PUE"]}
    caps = [round(40 + 0.5 * i, 1) for i in range(15)]
    p = pareto(loads_u1, caps); p.to_csv("docs/module5_pareto.csv", index=False); print(p.round(3).to_string(index=False))
    m = max_it(loads_u1, [29.0, 30.0, 43.5]); m.to_csv("docs/module5_max_it.csv", index=False); print(m.round(3).to_string(index=False))
