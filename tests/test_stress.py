import numpy as np, pandas as pd, pytest
from kao.register import Register
from kao.weather import load_clean
from kao.load_it import it_profile
from kao.cooling import CoolingModel
from kao.stress_subhourly import peak_hour_seconds, swing_table

R = Register()

@pytest.fixture(scope="module")
def site():
    w = load_clean(); it = it_profile(u_override=1.0)
    return CoolingModel(w, calib_load=it_profile()["total"]).site_power(it, w[w.index.year == 2025])

def test_swing_is_energy_neutral(site):
    p0, _ = peak_hour_seconds(site, R, 0.0, 2.5, restart_at_s=None)
    p1, _ = peak_hour_seconds(site, R, 0.2, 2.5, restart_at_s=None)
    assert p1.mean() == pytest.approx(p0.mean(), rel=1e-9)            # swings average out over the hour
    assert p0.max() == pytest.approx(site[("campus", "total")].max())   # no swing = hourly peak

def test_battery_mw_linear_in_swing(site):
    cap = 43.5 * R.get("power_factor")
    t = swing_table(site, cap, R, swings=(0.0, 0.1, 0.2))
    _, train = peak_hour_seconds(site, R, 0.0, 2.5)
    slope = 0.5 * train * (1 + R.get("elec_loss_frac"))
    assert np.diff(t["bess_MW_needed"]) == pytest.approx([0.1 * slope] * 2, rel=1e-6)
    assert t["MWh_per_half_cycle"].max() < 0.01                         # a power problem, not an energy one
