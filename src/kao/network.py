"""Module 5 - PyPSA single-site model: capped grid + battery (+ generators), hourly, one year.

One bus = the campus 33 kV substation. Components:
  Load      'site'      : IT + cooling + electrical losses (Module 4), MW, fixed
  Generator 'grid'      : p_nom = cap_MVA * power_factor (fixed), cost = tariff
  StorageUnit 'bess_Xh' : one per allowed duration X = 1/C-rate; optimiser sizes MW (and so MWh)
  Generator 'gen_exist' : installed standby sets; ONLY in the counterfactual 'peak-shave'
                          case (needs a permit variation), energy limited to 500 h x p_nom
  Generator 'unserved'  : slack with a huge penalty. NOT an economic value of lost load;
                          any non-zero result means "this configuration cannot serve the load".

Objective (annualised, GBP/yr):
  sum_t [tariff * grid(t) + degradation * discharge(t) + fuel * gen(t) + penalty * unserved(t)]
  + sum_x  P_x * (capex_kWh * 1000 * X) * (CRF(r, life) + FOM)

Plain terms: the optimiser buys the smallest battery whose yearly capital charge is
worth more than what it saves, but it MUST keep grid import under the cap every hour.
DoD: only DoD x nameplate energy is usable, so usable hours = X * DoD.
Round-trip efficiency is split equally between charging and discharging (sqrt each way).

Shadow price of the cap: the dual of 'grid(t) <= cap' summed over the year = how much
annual cost would fall with 1 MW more cap (GBP per MW per year).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
import pypsa

from kao.economics import crf
from kao.register import Register

UNSERVED_PENALTY = 1e5   # GBP/MWh, numerical device only (see module docstring)
logging.getLogger("pypsa").setLevel(logging.WARNING)
logging.getLogger("linopy").setLevel(logging.WARNING)
logging.getLogger("pypsa.consistency").setLevel(logging.ERROR)


@dataclass
class Case:
    cap_mva: float | None             # None = no cap (limiting case)
    case: str = "base"                # low/base/high for economics
    discount: str = "social"          # social (3%) or private (register range)
    allow_bess: bool = True
    gen_peak_shave: bool = False      # counterfactual: needs permit variation
    gen_emergency: bool = False       # existing sets may run ONLY in hours where grid_pu < 1 (events)
    grid_pu: np.ndarray | None = None # hourly grid availability as share of cap (curtailment, non-firm)
    carbon_price: float = 0.0         # GBP/tCO2 added to grid imports (carbon-weighted variant)
    ci_g_per_kwh: np.ndarray | None = None   # hourly grid carbon intensity; required if carbon_price > 0
    c_rate: str = "high"              # fastest allowed C-rate (register bess_c_rate). Capex is per kWh
                                      # only (no per-kW data), so the fastest battery is never worse;
                                      # the power actually used is reported as bess_mw_used.
    overrides: dict = field(default_factory=dict)   # register key -> value, for sweeps


def _r(reg: Register, key: str, case: str, overrides: dict):
    return overrides.get(key, reg.get(key, case))


def build(site_mw: pd.Series, c: Case, reg: Register | None = None) -> pypsa.Network:
    reg = reg or Register()
    o, k = c.overrides, c.case
    n = pypsa.Network()
    idx = site_mw.index
    n.set_snapshots(idx.tz_convert("UTC").tz_localize(None) if getattr(idx, "tz", None) is not None else idx)
    n.add("Bus", "site")
    n.add("Load", "site", bus="site", p_set=site_mw.to_numpy())

    pf = _r(reg, "power_factor", "base", o)
    cap_mw = np.inf if c.cap_mva is None else c.cap_mva * pf
    tariff = _r(reg, "tariff_xl_p_per_kwh", "base", o) * 10.0      # p/kWh -> GBP/MWh
    gp = np.ones(len(site_mw)) if c.grid_pu is None else np.asarray(c.grid_pu, float)
    mc_grid = tariff
    if c.carbon_price:
        if c.ci_g_per_kwh is None or len(c.ci_g_per_kwh) != len(site_mw):
            raise ValueError("carbon_price needs an hourly ci_g_per_kwh series of the same length")
        mc_grid = tariff + c.carbon_price * np.asarray(c.ci_g_per_kwh, float) / 1000.0   # g/kWh = kg/MWh -> t/MWh
    n.add("Generator", "grid", bus="site", p_nom=min(cap_mw, 10 * site_mw.max() + 1), marginal_cost=mc_grid,
          p_max_pu=gp)
    n.add("Generator", "unserved", bus="site", p_nom=site_mw.max() * 2, marginal_cost=UNSERVED_PENALTY)

    r = _r(reg, "discount_social", "base", o) if c.discount == "social" else _r(reg, "discount_private", k, o)
    fx = _r(reg, "fx_usd_per_gbp", "base", o)
    if c.allow_bess:
        life = _r(reg, "bess_calendar_life_yr", k, o)
        capex_kwh = _r(reg, "bess_capex_gbp_per_kwh", k, o)
        fom = _r(reg, "bess_fom_frac", k, o)
        eta = np.sqrt(_r(reg, "bess_rte_ac", k, o))
        dod = _r(reg, "bess_dod", k, o)
        degr = _r(reg, "bess_degradation_usd_per_mwh", k, o) / fx
        for cr in (c.c_rate,):
            hours = 1.0 / _r(reg, "bess_c_rate", cr, o)
            n.add("StorageUnit", f"bess_{hours:g}h", bus="site", p_nom_extendable=True,
                  max_hours=hours * dod,                                   # usable energy / power
                  capital_cost=capex_kwh * 1000 * hours * (crf(r, life) + fom),  # per MW, nameplate MWh
                  efficiency_store=eta, efficiency_dispatch=eta,
                  marginal_cost=degr, cyclic_state_of_charge=True)

    if c.gen_peak_shave or c.gen_emergency:
        g = reg.get("gen_installed_mwe")
        p_gen = sum(g.values())
        fuel_l_per_mwh = reg.get("gen_fuel_lph_full_load")["DS2250"] / 1.808   # litres per MWh (permit)
        hvo_l_per_mwh = fuel_l_per_mwh * (1 + _r(reg, "hvo_consumption_penalty", k, o))
        hvo_price = _r(reg, "diesel_price_gbp_per_l", k, o) * (1 + _r(reg, "hvo_price_premium", k, o))
        avail = np.ones(len(site_mw)) if c.gen_peak_shave else (gp < 1 - 1e-9).astype(float)
        n.add("Generator", "gen_exist", bus="site", p_nom=p_gen, p_max_pu=avail,
              marginal_cost=hvo_l_per_mwh * hvo_price,
              e_sum_max=p_gen * _r(reg, "gen_emergency_hours_cap", "base", o))
    return n


@dataclass
class Result:
    status: str
    cost_gbp_yr: float
    bess_mw: float                  # rated power at the fastest allowed C-rate
    bess_mw_used: float             # peak discharge actually dispatched (MW needed)
    bess_mwh_nameplate: float
    bess_options: dict
    grid_mwh: float
    unserved_mwh: float
    gen_mwh: float
    gen_hours: int                  # hours with any generator output (permit: <=500 h/yr, basis UNCONFIRMED)
    cap_shadow_gbp_per_mw_yr: float
    peak_import_mw: float
    network: pypsa.Network

    @property
    def feasible(self) -> bool:
        """False = the cap cannot be met with the options allowed (shadow price then meaningless)."""
        return self.unserved_mwh < 1e-3


def solve(site_mw: pd.Series, c: Case, reg: Register | None = None, solver: str = "highs") -> Result:
    reg = reg or Register()
    n = build(site_mw, c, reg)
    opts = {"output_flag": False, "solver": "ipm", "run_crossover": "on"} if solver == "highs" else {}
    status, cond = n.optimize(solver_name=solver, assign_all_duals=True, solver_options=opts, progress=False)
    if status != "ok":
        raise RuntimeError(f"solver: {status}/{cond}")
    w = n.snapshot_weightings.generators
    su = n.storage_units
    opts = {i: round(float(su.at[i, "p_nom_opt"]), 4) for i in su.index}
    mwh = sum(su.at[i, "p_nom_opt"] * su.at[i, "max_hours"] / reg.get("bess_dod", c.case) for i in su.index)
    gen = n.generators_t.p
    mu = n.generators_t.mu_upper["grid"] if "grid" in n.generators_t.mu_upper else pd.Series(0.0)
    used = float(n.storage_units_t.p.clip(lower=0).max().max()) if len(su) else 0.0   # peak discharge
    return Result(status=cond, cost_gbp_yr=float(n.objective), bess_mw=float(su.p_nom_opt.sum()) if len(su) else 0.0,
                  bess_mw_used=used,
                  bess_mwh_nameplate=float(mwh), bess_options=opts,
                  grid_mwh=float((gen["grid"] * w).sum()), unserved_mwh=float((gen["unserved"] * w).sum()),
                  gen_mwh=float((gen["gen_exist"] * w).sum()) if "gen_exist" in gen else 0.0,
                  gen_hours=int((gen["gen_exist"] > 1e-3).sum()) if "gen_exist" in gen else 0,
                  cap_shadow_gbp_per_mw_yr=float(-mu.sum()), peak_import_mw=float(gen["grid"].max()),
                  network=n)


def check(res: Result, site_mw: pd.Series, tol: float = 1e-4) -> dict:
    """Validation: power balance each hour, SoC bounds, cap respected."""
    n = res.network
    g = n.generators_t.p.sum(axis=1)
    sp = n.storage_units_t.p.sum(axis=1) if len(n.storage_units) else 0.0     # + = discharge
    balance = (g + sp - site_mw.to_numpy()).abs().max()
    soc_ok = True
    for i in n.storage_units.index:
        e_max = n.storage_units.at[i, "p_nom_opt"] * n.storage_units.at[i, "max_hours"]
        s = n.storage_units_t.state_of_charge[i]
        soc_ok &= bool((s >= -tol).all() and (s <= e_max + tol).all())
    lim = n.generators.at["grid", "p_nom"] * n.get_switchable_as_dense("Generator", "p_max_pu")["grid"]
    cap_ok = bool((n.generators_t.p["grid"] <= lim + tol).all())
    return {"max_balance_error_MW": float(balance), "soc_within_bounds": soc_ok, "grid_cap_respected": cap_ok,
            "unserved_MWh": res.unserved_mwh}


def rule_based(site_mw: pd.Series, cap_mw: float, reg: Register | None = None, case: str = "base",
               hours: float | None = None) -> dict:
    """Baseline a planner might use without an optimiser:
    size power = worst excess over cap; energy = worst single-event excess energy, grossed up
    for DoD and discharge efficiency; dispatch greedily (discharge above cap, recharge below it)."""
    reg = reg or Register()
    eta = np.sqrt(reg.get("bess_rte_ac", case)); dod = reg.get("bess_dod", case)
    excess = (site_mw - cap_mw).clip(lower=0)
    if excess.max() <= 0:
        return {"bess_mw": 0.0, "bess_mwh_nameplate": 0.0, "unserved_mwh": 0.0, "cost_gbp_yr": None}
    event = (excess > 0).ne((excess > 0).shift()).cumsum()
    e_need = excess.groupby(event).sum().max() / eta
    p = excess.max()
    e_nom = max(e_need / dod, (p * hours) if hours else 0)
    e_use = e_nom * dod
    soc = e_use
    for _pass in range(2):          # pass 2 starts from pass 1's end state: the year must repeat (cyclic)
        unserved, grid = 0.0, []
        for x, s in zip(excess.to_numpy(), site_mw.to_numpy()):
            if x > 0:
                d = min(x, p, soc * eta); soc -= d / eta; unserved += x - d; grid.append(cap_mw)
            else:
                ch = min(p, cap_mw - s, (e_use - soc) / eta); soc += ch * eta; grid.append(s + ch)
    return {"bess_mw": p, "bess_mwh_nameplate": e_nom, "unserved_mwh": unserved, "grid": pd.Series(grid, site_mw.index)}


def rule_based_cost(rb: dict, reg: Register | None = None, case: str = "base") -> float:
    reg = reg or Register()
    life = reg.get("bess_calendar_life_yr", case)
    capex = rb["bess_mwh_nameplate"] * 1000 * reg.get("bess_capex_gbp_per_kwh", case)
    annual_capex = capex * (crf(reg.get("discount_social"), life) + reg.get("bess_fom_frac", case))
    tariff = reg.get("tariff_xl_p_per_kwh") * 10
    energy = rb["grid"].sum() * tariff if "grid" in rb else 0.0
    return annual_capex + energy + rb["unserved_mwh"] * UNSERVED_PENALTY
