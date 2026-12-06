import numpy as np, pandas as pd, pytest
from kao import phase34 as p

IDX = pd.date_range("2025-01-01", periods=1000, freq="h", tz="UTC")
L = pd.Series(50 + 10 * np.sin(np.arange(1000) / 24 * 2 * np.pi), IDX)

def test_min_cap_battery_energy_balance():
    c = p.min_cap_bess(L, rte=0.9)
    x = L.to_numpy()
    assert np.clip(x - c, 0, None).sum() == pytest.approx(0.9 * np.clip(c - x, 0, None).sum(), rel=1e-6)
    assert L.mean() < c < L.max()

def test_min_cap_gens_counts_hours():
    c = p.min_cap_gens(L, p_gen=100, hours=50)
    assert (L > c + 1e-9).sum() <= 50 and (L > c - 1e-6).sum() > 50
    assert p.min_cap_gens(L, p_gen=1, hours=999) == pytest.approx(L.max() - 1)   # power-limited branch

def test_phase3_ordering_and_phase2_consistency():
    t = p.phase3_table()
    assert (t.MVA_with_battery < t.MVA_with_gens_500h).all() and (t.MVA_with_gens_500h < t.MVA_no_storage).all()
    s2 = p.site_load(2, 1.0)[("campus", "total")]
    assert s2.max() == pytest.approx(41.888, abs=1e-3)                            # unchanged from Module 4/5
