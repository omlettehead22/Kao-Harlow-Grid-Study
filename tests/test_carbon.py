import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd, pytest
from kao.carbon import load_ci, emissions_t
from kao.network import Case, solve
from kao.register import Register

PF = Register().get("power_factor")

def test_ci_file_integrity():
    ci = load_ci()
    assert len(ci) == 8760 and ci.index[0] == pd.Timestamp("2025-01-01", tz="UTC")
    assert ci.sum() == 1113416 and ci.min() == 22 and ci.max() == 295     # checksums in SOURCE.md
    assert ci.mean() == pytest.approx(127.1, abs=0.05)

def test_emissions_units():
    assert emissions_t(np.full(10, 1.0), np.full(10, 100.0)) == pytest.approx(1.0)   # 10 MWh x 0.1 t/MWh

def test_carbon_price_shifts_battery_only_when_spread_beats_losses():
    idx = pd.date_range("2025-07-01", periods=48, freq="h", tz="UTC")
    L = pd.Series(10.0, idx); L.iloc[[12, 36]] = 12.0
    flat = np.full(48, 150.0)
    base = solve(L, Case(cap_mva=11.5 / PF))
    same = solve(L, Case(cap_mva=11.5 / PF, carbon_price=200, ci_g_per_kwh=flat))
    # with flat CI a carbon price only adds a constant per MWh: identical battery
    assert same.bess_mwh_nameplate == pytest.approx(base.bess_mwh_nameplate, rel=1e-6)
    with pytest.raises(ValueError):
        solve(L, Case(cap_mva=11.5 / PF, carbon_price=50))
