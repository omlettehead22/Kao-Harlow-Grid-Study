import numpy as np, pandas as pd, pytest
from kao.register import Register
from kao.weather import clean, load_raw
from kao.load_it import it_profile
from kao.cooling import CoolingModel, twb_limit, iec_shape, pue_summary, _align

REG = Register()

@pytest.fixture(scope="module")
def env():
    w = clean(load_raw()); it = it_profile(reg=REG)
    return w, it, w[w.index.year == 2025]

def test_twb_limit_formula():
    # Ts = Tr - eps (Tr - Twb), Tr = Ts + dT  ->  Twb_lim = Ts + dT - dT/eps
    assert twb_limit(24, 12, 0.7) == pytest.approx(24 + 12 - 12 / 0.7)
    assert twb_limit(24, 12, 1.0) == pytest.approx(24)      # perfect exchanger reaches Ts at Twb = Ts

def test_iec_shape_modes():
    s = iec_shape(tdb=[10, 25, 25, 25], twb=[8, 10, 15.5, 30], t_dry=16, twb_on=12, twb_lim=19, ratio=2)
    assert s.tolist() == pytest.approx([1.0, 1.0, 1.5, 2.0])   # dry; wet below onset; halfway; capped

@pytest.mark.parametrize("case", ["low", "base", "high"])
def test_calibration_hits_anchor(env, case):
    w, it, w25 = env
    m = CoolingModel(w, reg=REG, case=case, calib_load=it["total"])
    c = m.specific_cooling(w25)["iec"]
    assert np.average(c, weights=it["total"]) == pytest.approx(REG.get("iec_annual_cooling_frac", case))

def test_energy_balance_and_pue_bounds(env):
    w, it, w25 = env
    m = CoolingModel(w, reg=REG, calib_load=it["total"])
    site = m.site_power(it, w25)
    for h in ("KLON01", "KLON03"):
        assert np.allclose(site[(h, "total")], site[(h, "it")] + site[(h, "cool")] + site[(h, "elec")])
    pue = site[("campus", "total")] / site[("campus", "it")]
    assert (pue > 1).all() and (pue < 1.4).all()
    assert np.allclose(site[("campus", "total")], sum(site[(h, "total")] for h in ("KLON01", "KLON02", "KLON03")))

def test_published_comparison(env):
    """Annual campus PUE in the base case sits inside the published cool-climate IEC band
    (1.06-1.15, unrated) and below Kao's SLA 1.2; the high case reaches the SLA by construction."""
    w, it, w25 = env
    s = {c: pue_summary(CoolingModel(w, reg=REG, case=c, calib_load=it["total"]).site_power(it, w25))
         for c in ("base", "high")}
    assert 1.06 <= s["base"].loc["campus", "annual_PUE"] <= 1.15
    assert s["high"].loc["KLON01", "annual_PUE"] == pytest.approx(1.20, abs=1e-3)

def test_zero_cooling_limit(env):
    """Limiting case requested in the brief: zero cooling -> PUE = 1 + electrical losses."""
    w, it, w25 = env
    r = Register(); 
    for k in ("iec_annual_cooling_frac", "dlc_annual_cooling_frac"):
        r.items[k].update(low=0.0, base=0.0, high=0.0)
    site = CoolingModel(w, reg=r, calib_load=it["total"]).site_power(it, w25)
    assert np.allclose(site[("campus", "total")], site[("campus", "it")] * (1 + REG.get("elec_loss_frac")))

def test_weather_alignment_leap_year(env):
    w, _, w25 = env
    idx = pd.date_range("2024-01-01", "2024-12-31 23:00", freq="h", tz="UTC")
    a = _align(w25, idx)
    assert len(a) == 8784 and a["temp"].loc["2024-02-29 12:00"].squeeze() == w25["temp"].loc["2025-02-28 12:00"].squeeze()
