import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd, pytest
from kao.register import Register
from kao.network import Case, solve, check, rule_based
from kao.economics import crf

REG = Register()
PF = REG.get("power_factor")
TARIFF = REG.get("tariff_xl_p_per_kwh") * 10      # GBP/MWh
IDX = pd.date_range("2025-07-01", periods=48, freq="h", tz="UTC")

def load(base=10.0, peak=None, hours=()):
    x = np.full(len(IDX), base)
    for h in hours: x[h] = peak
    return pd.Series(x, IDX)

def test_no_cap_limiting_case():
    L = load(10, 14, hours=(12, 13))
    r = solve(L, Case(cap_mva=None))
    assert r.bess_mwh_nameplate == pytest.approx(0, abs=1e-6)
    assert r.cost_gbp_yr == pytest.approx(L.sum() * TARIFF, rel=1e-6)

def test_cap_above_peak_needs_nothing():
    L = load(10, 14, hours=(12,))
    r = solve(L, Case(cap_mva=20 / PF))
    assert r.feasible and r.bess_mwh_nameplate == pytest.approx(0, abs=1e-6)
    assert r.cap_shadow_gbp_per_mw_yr == pytest.approx(0, abs=1e-3)

def test_single_event_battery_size_by_hand():
    # 2 h at 2 MW over the cap -> 4 MWh delivered; nameplate = 4 / (eta * DoD), eta = sqrt(RTE)
    L = load(10, 14, hours=(12, 13))
    r = solve(L, Case(cap_mva=12 / PF))
    eta, dod = np.sqrt(REG.get("bess_rte_ac")), REG.get("bess_dod")
    assert r.feasible
    assert r.bess_mwh_nameplate == pytest.approx(4 / (eta * dod), rel=1e-4)
    assert r.bess_mw_used == pytest.approx(2, rel=1e-4)
    v = check(r, L)
    assert v["max_balance_error_MW"] < 1e-6 and v["soc_within_bounds"] and v["grid_cap_respected"]
    rb = rule_based(L, 12)                                  # simple rule matches on a single event
    assert rb["bess_mwh_nameplate"] == pytest.approx(4 / (eta * dod), rel=1e-6) and rb["unserved_mwh"] < 1e-9

def test_shadow_price_is_battery_capex_per_mw():
    """With a 1 h battery and a 1 h event, 1 more MW of cap avoids 1/(eta*DoD) MWh of battery."""
    L = load(10, 14, hours=(12,))
    r = solve(L, Case(cap_mva=12 / PF))
    eta, dod = np.sqrt(REG.get("bess_rte_ac")), REG.get("bess_dod")
    per_mwh = REG.get("bess_capex_gbp_per_kwh") * 1000 * (crf(REG.get("discount_social"), REG.get("bess_calendar_life_yr")) + REG.get("bess_fom_frac"))
    # snapshot weighting is 1 h, but capex is annual: the shadow price includes it in full
    assert r.cap_shadow_gbp_per_mw_yr == pytest.approx(per_mwh / (eta * dod), rel=0.02)

def test_infeasible_below_mean():
    L = load(10, 14, hours=(12,))
    assert not solve(L, Case(cap_mva=9 / PF)).feasible        # cap below base load: no battery can help
    assert not solve(L, Case(cap_mva=12 / PF, allow_bess=False)).feasible

def test_generator_counterfactual_peak_shaves():
    L = load(10, 14, hours=(12, 13))
    r = solve(L, Case(cap_mva=12 / PF, allow_bess=False, gen_peak_shave=True))
    assert r.feasible and r.gen_mwh == pytest.approx(4, rel=1e-4)
