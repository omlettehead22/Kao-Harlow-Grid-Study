"""Module 7 - Pyomo cross-check of the PyPSA model, plus a mixed-integer generator model.

PART A  (LP, same maths as PyPSA, written out by hand so every equation is visible)
  sets      t = hours
  vars      g[t] grid import, ch[t] charge, dis[t] discharge, soc[t] usable energy,
            P battery power rating, u[t] unserved, q[t] generator output (counterfactual)
  balance   g + dis - ch + q + u = L                                    each hour
  storage   soc[t] = soc[t-1] + eta*ch[t] - dis[t]/eta                  cyclic: soc[-1] = soc[T-1]
            0 <= soc <= P * H_usable,  ch, dis <= P                     (H_usable = hours x DoD)
  grid      g <= cap * avail[t]
  gens      q <= P_gen,  sum q <= P_gen * 500 h                         (energy proxy, as PyPSA)
  objective sum(tariff*g + degr*dis + fuel*q + penalty*u) + capcost * P
  -> must match PyPSA's objective and battery size within tolerance.

PART B  (MILP, what an LP cannot say about generators)
  per set type k (SDMO, DS2250, DS4000): integer n[k,t] in 0..N_k sets running
            minload_k * Prated_k * n  <=  q[k,t]  <=  Prated_k * n
            fuel  = a_k * n + b_k * q            (straight line through datasheet points)
            s[k,t] >= n[k,t] - n[k,t-1]          (starts; cost per start)
  hours     y[t] binary "any set running";  n[k,t] <= N_k * y[t];  sum y <= 500   (site-wide basis)
  Plain terms: an LP lets a 3.2 MW set run at 0.1 MW for free and lets 25 sets share
  1 MW; the MILP forces whole sets on, at >= 30% load, paying no-load fuel and start costs,
  and counts real running hours against the permit.
"""
from __future__ import annotations

import time
import numpy as np
import pandas as pd
import logging
import pyomo.environ as pyo
from pyomo.contrib.appsi.solvers import Highs

logging.getLogger("pyomo.contrib.appsi.solvers.highs").setLevel(logging.WARNING)

from kao.economics import crf
from kao.network import UNSERVED_PENALTY
from kao.register import Register


def _params(reg: Register, case: str = "base", c_rate_case: str = "high"):
    fx = reg.get("fx_usd_per_gbp")
    hours = 1.0 / reg.get("bess_c_rate", c_rate_case)
    dod = reg.get("bess_dod", case)
    hvo_price = reg.get("diesel_price_gbp_per_l", case) * (1 + reg.get("hvo_price_premium", case))
    hvo_pen = 1 + reg.get("hvo_consumption_penalty", case)
    return dict(
        tariff=reg.get("tariff_xl_p_per_kwh") * 10,
        eta=np.sqrt(reg.get("bess_rte_ac", case)),
        h_usable=hours * dod, dod=dod,
        capcost=reg.get("bess_capex_gbp_per_kwh", case) * 1000 * hours
                * (crf(reg.get("discount_social"), reg.get("bess_calendar_life_yr", case)) + reg.get("bess_fom_frac", case)),
        degr=reg.get("bess_degradation_usd_per_mwh", case) / fx,
        fuel_lp=reg.get("gen_fuel_lph_full_load")["DS2250"] / 1.808 * hvo_pen * hvo_price,   # GBP/MWh, as PyPSA
        hvo_price=hvo_price, hvo_pen=hvo_pen,
        p_gen=sum(reg.get("gen_installed_mwe").values()),
        hours_cap=reg.get("gen_emergency_hours_cap"),
    )


def fuel_lines(reg: Register):
    """Per type: (rated MW, count, no-load l/h a>=0, incremental l/MWh b) by least squares."""
    out = {}
    for k, v in reg.get("gen_fuel_curve_lph").items():
        P = np.array([p[0] for p in v["pts"]]) * v["rated_mwe"]; F = np.array([p[1] for p in v["pts"]])
        b, a = np.polyfit(P, F, 1)
        if a < 0:                          # physically no-load fuel >= 0: refit through origin
            a, b = 0.0, float(P @ F / (P @ P))
        out[k] = dict(rated=v["rated_mwe"], count=v["count"], a=float(a), b=float(b))
    return out


def build_lp(L: pd.Series, cap_mw: float, reg: Register | None = None, allow_bess=True,
             gens: str | None = None, avail=None, case="base"):
    """gens: None | 'lp' (PyPSA-equivalent linear) | 'milp' (unit commitment by set type)."""
    reg = reg or Register(); p = _params(reg, case)
    T = range(len(L)); Lv = L.to_numpy(); av = np.ones(len(L)) if avail is None else np.asarray(avail)
    m = pyo.ConcreteModel()
    m.T = pyo.Set(initialize=T, ordered=True)
    m.g = pyo.Var(m.T, bounds=lambda m, t: (0, cap_mw * av[t]))
    m.u = pyo.Var(m.T, within=pyo.NonNegativeReals)
    cost = sum(p["tariff"] * m.g[t] + UNSERVED_PENALTY * m.u[t] for t in T)
    supply = {t: m.g[t] + m.u[t] for t in T}

    if allow_bess:
        m.P = pyo.Var(within=pyo.NonNegativeReals)
        m.ch = pyo.Var(m.T, within=pyo.NonNegativeReals); m.dis = pyo.Var(m.T, within=pyo.NonNegativeReals)
        m.soc = pyo.Var(m.T, within=pyo.NonNegativeReals)
        m.chmax = pyo.Constraint(m.T, rule=lambda m, t: m.ch[t] <= m.P)
        m.dismax = pyo.Constraint(m.T, rule=lambda m, t: m.dis[t] <= m.P)
        m.socmax = pyo.Constraint(m.T, rule=lambda m, t: m.soc[t] <= p["h_usable"] * m.P)
        n = len(L)
        m.socbal = pyo.Constraint(m.T, rule=lambda m, t: m.soc[t] == m.soc[(t - 1) % n] + p["eta"] * m.ch[t] - m.dis[t] / p["eta"])
        cost += p["capcost"] * m.P + sum(p["degr"] * m.dis[t] for t in T)
        supply = {t: supply[t] + m.dis[t] - m.ch[t] for t in T}

    if gens == "lp":
        m.q = pyo.Var(m.T, bounds=(0, p["p_gen"]))
        m.qe = pyo.Constraint(expr=sum(m.q[t] for t in T) <= p["p_gen"] * p["hours_cap"])
        cost += sum(p["fuel_lp"] * m.q[t] for t in T)
        supply = {t: supply[t] + m.q[t] for t in T}
    elif gens == "milp":
        fl = fuel_lines(reg); K = list(fl)
        minload = reg.get("gen_min_load_frac", case); start_cost = reg.get("gen_startup_cost_gbp", case)
        m.K = pyo.Set(initialize=K)
        m.n = pyo.Var(m.K, m.T, within=pyo.NonNegativeIntegers, bounds=lambda m, k, t: (0, fl[k]["count"]))
        m.q = pyo.Var(m.K, m.T, within=pyo.NonNegativeReals)
        m.s = pyo.Var(m.K, m.T, within=pyo.NonNegativeReals)
        m.y = pyo.Var(m.T, within=pyo.Binary)
        m.qmax = pyo.Constraint(m.K, m.T, rule=lambda m, k, t: m.q[k, t] <= fl[k]["rated"] * m.n[k, t])
        m.qmin = pyo.Constraint(m.K, m.T, rule=lambda m, k, t: m.q[k, t] >= minload * fl[k]["rated"] * m.n[k, t])
        n_ = len(L)
        m.start = pyo.Constraint(m.K, m.T, rule=lambda m, k, t: m.s[k, t] >= m.n[k, t] - m.n[k, (t - 1) % n_])
        m.run = pyo.Constraint(m.K, m.T, rule=lambda m, k, t: m.n[k, t] <= fl[k]["count"] * m.y[t])
        m.hours = pyo.Constraint(expr=sum(m.y[t] for t in T) <= p["hours_cap"])
        cost += sum((fl[k]["a"] * m.n[k, t] + fl[k]["b"] * m.q[k, t]) * p["hvo_pen"] * p["hvo_price"]
                    + start_cost * m.s[k, t] for k in K for t in T)
        supply = {t: supply[t] + sum(m.q[k, t] for k in K) for t in T}

    m.bal = pyo.Constraint(m.T, rule=lambda m, t: supply[t] == Lv[t])
    m.obj = pyo.Objective(expr=cost, sense=pyo.minimize)
    return m


def solve(m, time_limit=600, mip_gap=0.005):
    opt = Highs()
    opt.config.time_limit = time_limit
    opt.config.mip_gap = mip_gap
    opt.config.load_solution = False
    opt.config.stream_solver = False
    t0 = time.time()
    res = opt.solve(m)
    dt = time.time() - t0
    ok = res.best_feasible_objective is not None
    if ok:
        res.solution_loader.load_vars()
    return {"seconds": dt, "objective": res.best_feasible_objective, "bound": res.best_objective_bound,
            "termination": str(res.termination_condition).split(".")[-1], "feasible_found": ok}


def summary(m, info):
    out = dict(info)
    if hasattr(m, "P"):
        out["bess_MW"] = pyo.value(m.P)
        out["bess_MWh_nameplate"] = pyo.value(m.P) / Register().get("bess_c_rate", "high")   # P x hours
        out["bess_MW_used"] = max(pyo.value(m.dis[t]) for t in m.T)
    out["unserved_MWh"] = sum(pyo.value(m.u[t]) for t in m.T)
    if hasattr(m, "n"):
        q = {t: sum(pyo.value(m.q[k, t]) for k in m.K) for t in m.T}
        out["gen_MWh"] = sum(q.values())
        out["gen_hours"] = int(sum(1 for t in m.T if pyo.value(m.y[t]) > 0.5))
        out["starts"] = round(sum(pyo.value(m.s[k, t]) for k in m.K for t in m.T))
        out["max_sets_on"] = int(max(sum(round(pyo.value(m.n[k, t])) for k in m.K) for t in m.T))
    elif hasattr(m, "q"):
        out["gen_MWh"] = sum(pyo.value(m.q[t]) for t in m.T)
        out["gen_hours"] = int(sum(1 for t in m.T if pyo.value(m.q[t]) > 1e-3))
    return out
