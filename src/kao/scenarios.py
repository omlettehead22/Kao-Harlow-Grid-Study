"""Module 6 - connection scenarios: curtailment, non-firm (N-1) connection, ramped connection
and cost of delay. Every knob is a function argument; defaults come from the register.

1. CURTAILMENT  import limited to X * cap for N hours (centred on the peak-demand hour unless
   `start` is given). Options: battery only, or battery + standby generators (whether a
   DNO instruction counts as 'emergency' under the permit is UNCONFIRMED, so both are shown).

2. NON-FIRM / N-1  normal cap = `nonfirm_mva`, but in K events of D hours only `firm_mva`
   is available (one circuit out). Events go on the K highest-demand days (worst case).
   A circuit outage is what standby generators are for, so 'battery + generators' is the
   realistic option here; 'battery only' shows what storage alone would need.

3. RAMPED CONNECTION + COST OF DELAY  firm cap rises from `firm_mva` to `final_mva` after
   `delay_yr` years. Compare, year by year:
     WAIT   : energise only the IT the firm cap supports with no storage -> IT forgone (MWh)
     BRIDGE : energise the full plan now on a non-firm connection; battery (+ generators)
              cover the constraint events -> bridging cost (GBP/yr)
   Cost of delay (our own model, no external revenue figures):
     forgone IT energy (MWh)  and  break-even value = bridging cost / forgone IT MWh.
   Plain terms: "bridging pays if one MWh of IT service is worth more than GBP X to the operator".
"""
from __future__ import annotations
import warnings; warnings.filterwarnings("ignore")

import numpy as np
import pandas as pd

from kao.network import Case, solve
from kao.register import Register

REG = Register()


def peak_window(L: pd.Series, hours: int, start=None) -> np.ndarray:
    """Boolean mask of `hours` consecutive hours, centred on the peak hour unless `start` given."""
    i0 = (L.index.get_loc(pd.Timestamp(start)) if start is not None
          else int(np.argmax(L.to_numpy())) - hours // 2)
    i0 = int(np.clip(i0, 0, len(L) - hours))
    m = np.zeros(len(L), bool); m[i0:i0 + hours] = True
    return m


def event_mask(L: pd.Series, n_events: int, hours: int, min_gap_days: int = 2) -> np.ndarray:
    """K events of D hours on the highest-demand days (worst case), not overlapping."""
    daily_peak = L.groupby(L.index.date).max().sort_values(ascending=False)
    m, chosen = np.zeros(len(L), bool), []
    for day in daily_peak.index:
        if len(chosen) == n_events:
            break
        if any(abs((pd.Timestamp(day) - pd.Timestamp(c)).days) < max(min_gap_days, hours / 24 + 1) for c in chosen):
            continue
        day_slice = L[L.index.date == day]
        m |= peak_window(L, hours, start=day_slice.idxmax() - pd.Timedelta(hours=hours // 2)) if hours < len(L) else True
        chosen.append(day)
    return m


def _summ(r, label, **kw):
    return {"option": label, "feasible": r.feasible, "bess_MWh": round(r.bess_mwh_nameplate, 2),
            "bess_MW_needed": round(r.bess_mw_used, 2), "gen_MWh": round(r.gen_mwh, 1),
            "gen_hours": r.gen_hours,
            "gen_within_500h": r.gen_hours <= REG.get("gen_emergency_hours_cap"),
            "cost_GBPm_yr": round(r.cost_gbp_yr / 1e6, 3) if r.feasible else None,
            "unserved_MWh": round(r.unserved_mwh, 1), **kw}


def curtailment(L, cap_mva=43.5, X=None, N=None, start=None, options=("bess", "bess+gens")):
    X = REG.get("curtail_import_frac") if X is None else X
    N = int(REG.get("curtail_hours") if N is None else N)
    pu = np.where(peak_window(L, N, start), X, 1.0)
    out = []
    for o in options:
        r = solve(L, Case(cap_mva=cap_mva, grid_pu=pu, gen_emergency=("gens" in o)))
        out.append(_summ(r, o, X=X, N=N, cap_MVA=cap_mva))
    return out, pu


def curtailment_grid(L, cap_mva=43.5, Xs=(0.0, 0.25, 0.5, 0.75), Ns=(1, 2, 4, 8, 24)):
    rows = []
    for X in Xs:
        for N in Ns:
            rows += curtailment(L, cap_mva, X, N, options=("bess",))[0]
    return pd.DataFrame(rows)


def nonfirm(L, firm_mva=29.0, nonfirm_mva=43.5, n_events=None, hours=None,
            options=("bess", "bess+gens")):
    K = int(REG.get("nonfirm_events_per_yr") if n_events is None else n_events)
    D = int(REG.get("nonfirm_event_hours") if hours is None else hours)
    pu = np.where(event_mask(L, K, D), firm_mva / nonfirm_mva, 1.0)
    out = []
    for o in options:
        r = solve(L, Case(cap_mva=nonfirm_mva, grid_pu=pu, gen_emergency=("gens" in o)))
        out.append(_summ(r, o, firm_MVA=firm_mva, nonfirm_MVA=nonfirm_mva, events=K, hours=D,
                         constrained_h=int((pu < 1).sum())))
    return out, pu


def cost_of_delay(load_fn, plan: list[dict], firm_mva=29.0, final_mva=43.5, delay_yr=None,
                  n_events=None, hours=None, pf=None):
    """plan: list of {hall: utilisation} per year. load_fn(u_dict) -> (site_MW, it_MW) Series.

    WAIT  : before reinforcement only IT that fits under firm cap without storage is energised
            (scaled down pro rata).
    BRIDGE: full plan on a non-firm connection (nonfirm cap = final_mva, firm in events).
    """
    pf = REG.get("power_factor") if pf is None else pf
    T = int(REG.get("reinforcement_delay_yr") if delay_yr is None else delay_yr)
    rows = []
    for y, u in enumerate(plan, start=1):
        site, it = load_fn(u)
        if y > T:
            cap = final_mva
            r = solve(site, Case(cap_mva=cap))
            rows.append({"year": y, "firm_MVA": cap, "IT_plan_GWh": it.sum() / 1e3, "wait_IT_forgone_MWh": 0.0,
                         "bridge_feasible": r.feasible, "bridge_bess_MWh": r.bess_mwh_nameplate, "bridge_gen_MWh": 0.0,
                         "bridge_cost_GBPk": 0.0, "base_cost_GBPm": r.cost_gbp_yr / 1e6})
            continue
        scale = min(1.0, firm_mva * pf / site.max())
        forgone = it.sum() * (1 - scale)
        base = solve(site, Case(cap_mva=None))                    # cost of serving the full plan, no cap
        res, _ = nonfirm(site, firm_mva, final_mva, n_events, hours, options=("bess+gens",))
        rb = res[0]
        rows.append({"year": y, "firm_MVA": firm_mva, "IT_plan_GWh": it.sum() / 1e3, "wait_IT_forgone_MWh": forgone,
                     "bridge_feasible": rb["feasible"], "bridge_bess_MWh": rb["bess_MWh"], "bridge_gen_MWh": rb["gen_MWh"],
                     "bridge_cost_GBPk": (rb["cost_GBPm_yr"] - base.cost_gbp_yr / 1e6) * 1e3 if rb["feasible"] else None,
                     "base_cost_GBPm": base.cost_gbp_yr / 1e6})
    df = pd.DataFrame(rows)
    pre = df[df.year <= T]
    tot_forgone = pre["wait_IT_forgone_MWh"].sum()
    tot_bridge = pre["bridge_cost_GBPk"].sum() * 1e3
    summary = {"delay_yr": T, "IT_forgone_if_wait_MWh": tot_forgone,
               "bridging_cost_GBP": tot_bridge,
               "break_even_GBP_per_IT_MWh": (tot_bridge / tot_forgone) if tot_forgone > 0 else None}
    return df, summary
