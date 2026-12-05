import numpy as np, pandas as pd, pytest
from kao.weather import p_ws, wet_bulb, station_pressure, clean, load_raw, year_summary, pick_design_year

P0 = 101325.0

def test_saturation_pressure_matches_ashrae_table():
    # ASHRAE Fundamentals 2017 Table 3: 20 C -> 2.3389 kPa; 0.01 C -> 0.6117; -10 C (ice) -> 0.2599
    assert p_ws(20.0) == pytest.approx(2338.8, abs=1.0)
    assert p_ws(0.01) == pytest.approx(611.66, abs=0.5)
    assert p_ws(-10.0) == pytest.approx(259.9, abs=0.5)

def test_wet_bulb_reference_points():
    tw = wet_bulb(np.array([25.0]), np.array([50.0]), np.array([P0]))[0]
    assert tw == pytest.approx(17.9, abs=0.15)          # psychrometric chart
    # independent check: Stull (2011) empirical fit, stated accuracy about +-1 C
    T, RH = 25.0, 50.0
    stull = (T*np.arctan(0.151977*(RH+8.313659)**0.5) + np.arctan(T+RH) - np.arctan(RH-1.676331)
             + 0.00391838*RH**1.5*np.arctan(0.023101*RH) - 4.686035)
    assert abs(tw - stull) < 1.0

def test_wet_bulb_limits():
    t = np.array([-5.0, 10.0, 30.0])
    assert np.allclose(wet_bulb(t, np.full(3, 100.0), np.full(3, P0)), t, atol=0.02)  # saturated: Tw = T
    assert np.all(wet_bulb(t, np.full(3, 30.0), np.full(3, P0)) < t)                   # dry: Tw < T

def test_station_pressure():
    assert station_pressure(0.0) == pytest.approx(P0)
    assert station_pressure(106.0) == pytest.approx(100058, abs=5)

def test_clean_flags_and_fills_gaps():
    idx = pd.date_range("2020-01-01", periods=48, freq="h", tz="UTC")
    raw = pd.DataFrame({"temp": np.linspace(0, 10, 48), "rhum": 80.0, "pres": 1013.0,
                        "temp_source": "isd_lite"}, index=idx)
    raw = raw.drop(idx[10:13])           # 3-hour gap -> interpolated
    raw.loc[idx[20], "temp_source"] = "dwd_mosmix"
    w = clean(raw)
    assert w.loc[idx[10:13], "flag"].eq("interp").all()
    assert w.loc[idx[20], "flag"] == "model"
    assert w[["temp", "rhum", "twb"]].notna().all().all()

@pytest.fixture(scope="module")
def real():
    w = clean(load_raw()); return w, year_summary(w)       # full pipeline from the raw files

def test_real_data_complete(real):
    w, s = real
    assert len(w) == 20 * 8760 + 5 * 24                   # 2006-2025, five leap years
    assert (s["observed_pct"] > 96).all()
    assert w["twb"].le(w["temp"] + 1e-6).all()

def test_design_year_rule(real):
    _, s = real
    assert pick_design_year(s) == 2020
    assert s.loc[2022, "tdb_max"] == s["tdb_max"].max()   # hottest dry-bulb year ...
    assert pick_design_year(s) != 2022                     # ... is not the worst wet-bulb year

def test_cache_equals_fresh_pipeline(real):
    from kao.weather import load_clean
    pd.testing.assert_frame_equal(load_clean(), real[0], check_freq=False)
