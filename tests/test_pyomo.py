import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd, pyomo.environ as pyo, pytest
from kao.register import Register
from kao.network import Case, solve as psolve
from kao import pyomo_check as pc

REG = Register(); PF = REG.get("power_factor")
IDX = pd.date_range("2025-07-01", periods=72, freq="h", tz="UTC")

def wave():
    h = IDX.hour.to_numpy(); return pd.Series(10 + 3 * np.sin((h - 9) / 24 * 2 * np.pi), IDX)

@pytest.mark.parametrize("kw,case", [
    (dict(allow_bess=True), dict()),
    (dict(allow_bess=False, gens="lp"), dict(allow_bess=False, gen_peak_shave=True)),
    (dict(allow_bess=True, gens="lp"), dict(gen_peak_shave=True)),
])
def test_lp_matches_pypsa(kw, case):
    L = wave(); cap = 11.5
    r = psolve(L, Case(cap_mva=cap / PF, **case))
    m = pc.build_lp(L, cap, **kw); s = pc.summary(m, pc.solve(m))
    assert s["objective"] == pytest.approx(r.cost_gbp_yr, rel=1e-6)
    if kw.get("allow_bess"):
        assert s["bess_MWh_nameplate"] == pytest.approx(r.bess_mwh_nameplate, rel=1e-4, abs=1e-6)

def test_fuel_lines_fit_datasheets():
    fl = pc.fuel_lines(REG)
    assert fl["DS2250"]["a"] == pytest.approx(23.5, abs=0.2) and fl["DS2250"]["b"] == pytest.approx(247.5, abs=0.2)
    assert all(v["a"] >= 0 for v in fl.values())                       # no negative no-load fuel
    assert sum(v["count"] for v in fl.values()) == 25                   # permit: 25 sets

def test_milp_min_load_and_hours():
    L = wave(); cap = 12.0                                              # small shortfalls (<1 MW) at midday
    m = pc.build_lp(L, cap, allow_bess=False, gens="milp"); s = pc.summary(m, pc.solve(m))
    minload = REG.get("gen_min_load_frac"); fl = pc.fuel_lines(REG)
    for k in m.K:
        for t in m.T:
            n = round(pyo.value(m.n[k, t])); q = pyo.value(m.q[k, t])
            assert q >= minload * fl[k]["rated"] * n - 1e-6 and q <= fl[k]["rated"] * n + 1e-6
    assert s["unserved_MWh"] < 1e-6 and s["gen_hours"] <= REG.get("gen_emergency_hours_cap")

def test_milp_hours_cap_binds():
    L = wave(); cap = 12.0
    r = Register(); r.items["gen_emergency_hours_cap"]["base"] = 2   # only 2 running hours allowed
    m = pc.build_lp(L, cap, reg=r, allow_bess=False, gens="milp"); s = pc.summary(m, pc.solve(m))
    assert s["gen_hours"] <= 2 and s["unserved_MWh"] > 0              # LP energy proxy would have hidden this
