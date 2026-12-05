import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd, pytest
from kao.register import Register
from kao.network import Case, solve
from kao.sweeps import u_max_none, u_max_bess, u_max_gens
from kao import pyomo_check as pc

REG = Register(); PF = REG.get("power_factor")
IDX = pd.date_range("2025-07-01", periods=96, freq="h", tz="UTC")
L1 = pd.Series(10 + 3 * np.sin((IDX.hour.to_numpy() - 9) / 24 * 2 * np.pi) + np.linspace(0, 1, 96), IDX)
CAP = 11.0

def test_no_storage_limit():
    assert u_max_none(L1, CAP) * L1.max() == pytest.approx(CAP)

def test_battery_closed_form_matches_lp():
    u = u_max_bess(L1, CAP, REG.get("bess_rte_ac"))
    assert solve(L1 * (u - 1e-3), Case(cap_mva=CAP / PF)).feasible
    assert not solve(L1 * (u + 1e-3), Case(cap_mva=CAP / PF)).feasible

def test_generator_hours_closed_form_matches_milp():
    r = Register(); r.items["gen_emergency_hours_cap"]["base"] = 12
    u = u_max_gens(L1, CAP, p_gen=60.0, hours_cap=12)
    for du, ok in ((-1e-3, True), (1e-3, False)):
        m = pc.build_lp(L1 * (u + du), CAP, reg=r, allow_bess=False, gens="milp")
        s = pc.summary(m, pc.solve(m))
        assert (s["unserved_MWh"] < 1e-6) is ok
