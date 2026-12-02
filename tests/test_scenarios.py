import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd, pytest
from kao.register import Register
from kao.network import Case, solve, check
from kao import scenarios as sc

REG = Register(); PF = REG.get("power_factor")
IDX = pd.date_range("2025-07-01", periods=24 * 10, freq="h", tz="UTC")

def daily_load(peak_day=3):
    h = IDX.hour.to_numpy()
    x = 10 + 2 * np.sin((h - 9) / 24 * 2 * np.pi)
    x[IDX.day == 1 + peak_day] += 1.0
    return pd.Series(x, IDX)

def test_peak_window_centred_and_clipped():
    L = daily_load(); m = sc.peak_window(L, 4)
    assert m.sum() == 4 and m[int(np.argmax(L.to_numpy()))]
    assert sc.peak_window(L, 6, start=IDX[-2]).sum() == 6          # clipped at the end

def test_event_mask_count_and_no_overlap():
    L = daily_load(); m = sc.event_mask(L, 3, 6)
    runs = np.diff(np.r_[0, m.astype(int), 0]); assert (runs == 1).sum() == 3 and m.sum() == 18

def test_curtailment_respected_and_battery_by_hand():
    L = pd.Series(10.0, IDX); X, N = 0.5, 3
    out, pu = sc.curtailment(L, cap_mva=12 / PF, X=X, N=N, options=("bess",))
    # import limit 6 MW for 3 h against 10 MW demand -> 12 MWh delivered -> nameplate 12/(eta*DoD)
    eta, dod = np.sqrt(REG.get("bess_rte_ac")), REG.get("bess_dod")
    assert out[0]["bess_MWh"] == pytest.approx(12 / (eta * dod), rel=1e-3)
    r = solve(L, Case(cap_mva=12 / PF, grid_pu=pu)); assert check(r, L)["grid_cap_respected"]

def test_emergency_generators_only_in_events():
    L = pd.Series(10.0, IDX)
    out, pu = sc.curtailment(L, cap_mva=12 / PF, X=0.5, N=3, options=("bess+gens",))
    r = solve(L, Case(cap_mva=12 / PF, grid_pu=pu, allow_bess=False, gen_emergency=True))
    g = r.network.generators_t.p["gen_exist"].to_numpy()
    assert (g[pu == 1] < 1e-6).all() and g[pu < 1].sum() == pytest.approx(12, rel=1e-4)
    assert r.gen_hours == 3 and out[0]["gen_within_500h"]
