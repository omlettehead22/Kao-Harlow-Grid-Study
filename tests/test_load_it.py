import numpy as np, pandas as pd, pytest
from kao.register import Register
from kao.load_it import (it_profile, hall_shape, hourly_index, training_component, summarise)

REG = Register()

@pytest.fixture(scope="module")
def base():
    return it_profile(reg=REG)

def test_index_lengths():
    assert len(hourly_index(2025)) == 8760 and len(hourly_index(2024)) == 8784

def test_peak_pinned_to_utilisation(base):
    u = REG.get("utilisation_ramp")["base"][2]                  # 0.90
    for h, key in [("KLON01", "it_klon01_mw"), ("KLON03", "it_klon03_mw")]:
        assert base[h].max() == pytest.approx(u * REG.get(key))
    assert (base.drop(columns="total") >= 0).all().all()

def test_stress_runs():
    assert it_profile(u_override=1.0, reg=REG)["total"].max() == pytest.approx(35.2)
    assert it_profile(u_override=1.0, klon03_case="high", reg=REG)["total"].max() == pytest.approx(39.6)

def test_seeded_and_reproducible():
    a, b = it_profile(seed=1, reg=REG), it_profile(seed=1, reg=REG)
    c = it_profile(seed=2, reg=REG)
    pd.testing.assert_frame_equal(a, b)
    assert not a["KLON03"].equals(c["KLON03"])

def test_markov_busy_share():
    rng = np.random.default_rng(0)
    x = training_component(200_000, run_h=72, gap_h=2, idle=0.0, n_jobs=1, rng=rng)
    assert x.mean() == pytest.approx(72 / 74, abs=0.01)      # long-run busy share

def test_training_floor():
    idx = hourly_index(2025); rng = np.random.default_rng(0)
    s = hall_shape(idx, {"enterprise": 0, "training": 1, "inference": 0}, REG, "base", rng)
    assert s.min() >= REG.get("training_idle_frac") - 1e-9 and s.max() == pytest.approx(1)

def test_inference_peaks_at_local_hour():
    idx = hourly_index(2025); rng = np.random.default_rng(0)
    s = pd.Series(hall_shape(idx, {"enterprise": 0, "training": 0, "inference": 1}, REG, "base", rng), idx)
    local = s.tz_convert("Europe/London")
    weekday = local[local.index.dayofweek < 5]
    assert weekday.groupby(weekday.index.hour).mean().idxmax() == REG.get("inference_peak_hour_local")

def test_mix_must_sum_to_one():
    bad = Register(); bad.items["workload_mix"]["value"]["base"]["KLON01"]["training"] = 0.9
    with pytest.raises(ValueError):
        it_profile(reg=bad)

def test_summary_consistency(base):
    s = summarise(base)
    assert s.loc["total", "energy_GWh"] == pytest.approx(base["total"].sum() / 1e3, rel=1e-3)
    assert 0 < s.loc["total", "load_factor"] <= 1
