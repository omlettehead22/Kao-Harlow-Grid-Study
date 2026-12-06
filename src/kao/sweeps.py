"""Module 5 sweeps: Pareto (grid cap vs annual cost) and maximum IT supportable per cap.

Key simplification (exact here, not an approximation): cooling and losses scale with IT,
and the IT shape is pinned to its peak, so site load at utilisation u is u * L1(t),
where L1 is the site load at u = 1. All three max-IT limits are then closed-form:

  * no storage:  u_max = cap / max(L1)
  * battery (no size limit, cyclic year): serve-able  <=>  energy above the cap <= RTE x
    energy room below it,   sum max(uL1 - cap, 0) <= RTE * sum max(cap - uL1, 0).
    With unlimited power and energy and a repeating year, WHEN the headroom occurs does
    not matter, only how much. Both sides are monotonic in u -> one root (Brent's method).
  * generators only (counterfactual, permit hours counted properly as in the Module 7 MILP):
    serve-able  <=>  hours with uL1 > cap  <=  500  and  max(uL1) - cap <= installed MWe.
    (The 30% minimum load never blocks this: the grid import can back off.)
Earlier versions bisected on LP feasibility (4-5 solves of ~8 s per point); the closed
forms agree within that bisection's tolerance (tests/test_sweeps.py) and take < 1 ms.
"""
from __future__ import annotations
import warnings; warnings.filterwarnings("ignore")
from concurrent.futures import ProcessPoolExecutor
import multiprocessing as mp
import numpy as np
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
    with ProcessPoolExecutor(workers, mp_context=mp.get_context("spawn")) as ex:
        return pd.DataFrame(list(ex.map(_cost, jobs)))


def u_max_none(L1, cap_mw):
    return cap_mw / L1.max()


def u_max_bess(L1, cap_mw, rte):
    from scipy.optimize import brentq
    x = L1.to_numpy()
    f = lambda u: rte * np.clip(cap_mw - u * x, 0, None).sum() - np.clip(u * x - cap_mw, 0, None).sum()
    return brentq(f, cap_mw / x.max(), cap_mw / x.mean(), xtol=1e-9)


def u_max_gens(L1, cap_mw, p_gen, hours_cap):
    """Largest u with (hours above cap) <= hours_cap and (peak excess) <= p_gen."""
    x = np.sort(L1.to_numpy())[::-1]
    u_hours = cap_mw / x[int(hours_cap)] if hours_cap < len(x) else np.inf   # (hours_cap+1)-th highest hour must stay <= cap
    u_power = (cap_mw + p_gen) / x[0]
    return float(min(u_hours, u_power))


def max_it_exact(loads_u1: dict, caps, reg: Register | None = None) -> pd.DataFrame:
    reg = reg or Register()
    rte = reg.get("bess_rte_ac"); p_gen = sum(reg.get("gen_installed_mwe").values())
    hcap = reg.get("gen_emergency_hours_cap")
    rows = []
    for lab, L1 in loads_u1.items():
        for cap in caps:
            c = cap * PF
            for opt, u in (("none", u_max_none(L1, c)), ("bess", u_max_bess(L1, c, rte)),
                           ("gens (<=500 h)", u_max_gens(L1, c, p_gen, hcap))):
                rows.append({"load": lab, "cap_MVA": cap, "option": opt, "u_max": u, "IT_max_MW": u * PHASE2_IT_MW})
    return pd.DataFrame(rows)


def _max_u(args):
    """LP bisection (kept only to verify the closed forms in tests)."""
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
    with ProcessPoolExecutor(workers, mp_context=mp.get_context("spawn")) as ex:
        return pd.DataFrame(list(ex.map(_max_u, jobs)))


if __name__ == "__main__":
    import sys
    sys.path.insert(0, "src/kao")
    from run_module5 import phase2_loads
    L = phase2_loads()
    loads_u1 = {"base PUE": L["U=1.0, base PUE"], "high PUE": L["U=1.0, high PUE"]}
    caps = [round(40 + 0.5 * i, 1) for i in range(15)]
    p = pareto(loads_u1, caps); p.to_csv("docs/module5_pareto.csv", index=False); print(p.round(3).to_string(index=False))
    m = max_it_exact(loads_u1, [29.0, 30.0, 43.5]); m.to_csv("docs/module5_max_it.csv", index=False); print(m.round(3).to_string(index=False))
