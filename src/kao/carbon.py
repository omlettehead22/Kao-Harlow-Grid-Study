"""Carbon accounting and the carbon-weighted dispatch variant (Part 1 of the brief).

Emissions (location-based, Scope 2):  E = sum_t  grid_import(t) [MWh] x CI(t) [t/MWh]
Carbon-weighted variant: each MWh imported costs  tariff + p_c x CI(t)/1000  (p_c in GBP/tCO2).
With a flat tariff, a battery has NO money reason to move energy in time; a carbon price
gives it one (charge when CI is low, discharge when high). Sweeping p_c traces how much CO2
a battery saves, and at what cost: the battery's abatement cost.
Note: round-trip losses mean shifting energy always imports MORE MWh; it only cuts CO2 when
the CI spread between charge and discharge hours beats the loss (CI_high x eta^2 > CI_low).
"""
from __future__ import annotations
import warnings; warnings.filterwarnings("ignore")
from pathlib import Path

import numpy as np
import pandas as pd

from kao.network import Case, solve
from kao.register import Register

ROOT = Path(__file__).resolve().parents[2]


def load_ci(reg: Register | None = None) -> pd.Series:
    reg = reg or Register()
    df = pd.read_csv(ROOT / reg.get("carbon_hourly_2025"))
    return pd.Series(df["carbon_intensity_g_per_kwh"].to_numpy(float),
                     pd.to_datetime(df["time_utc"], utc=True), name="ci")


def emissions_t(grid_mw: pd.Series | np.ndarray, ci: np.ndarray) -> float:
    return float(np.sum(np.asarray(grid_mw) * np.asarray(ci) / 1000.0))


def carbon_sweep(L: pd.Series, cap_mva, ci: pd.Series, prices=(0, 50, 100, 200, 400), reg=None):
    reg = reg or Register()
    tariff = reg.get("tariff_xl_p_per_kwh") * 10
    ci_v = ci.reindex(L.index).to_numpy()
    rows = []
    for p in prices:
        r = solve(L, Case(cap_mva=cap_mva, carbon_price=p, ci_g_per_kwh=ci_v), reg)
        g = r.network.generators_t.p["grid"].to_numpy()
        e = emissions_t(g, ci_v)
        money = r.cost_gbp_yr - p * e                       # strip the shadow carbon cost back out
        rows.append({"carbon_price_GBP_t": p, "feasible": r.feasible, "bess_MWh": r.bess_mwh_nameplate,
                     "bess_MW_used": r.bess_mw_used, "grid_MWh": g.sum(), "emissions_tCO2": e,
                     "money_cost_GBPm": money / 1e6})
    df = pd.DataFrame(rows)
    b = df.iloc[0]
    df["tCO2_saved_vs_cost_case"] = b.emissions_tCO2 - df.emissions_tCO2
    df["extra_money_GBPk"] = (df.money_cost_GBPm - b.money_cost_GBPm) * 1e3
    df["abatement_GBP_per_t"] = np.where(df.tCO2_saved_vs_cost_case > 1e-6,
                                         df.extra_money_GBPk * 1e3 / df.tCO2_saved_vs_cost_case, np.nan)
    return df
