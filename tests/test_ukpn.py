import numpy as np
import pandas as pd
from kao import ukpn


def test_circuit_mva_formula():
    # sqrt(3) * 33 kV * 403 A = 23.03 MVA
    assert abs(ukpn.circuit_mva(403) - 23.034) < 0.01


def test_campus_n1_covers_contract():
    c = ukpn.campus_circuit_capacity()
    assert c["summer"]["n_minus_1"] >= 43.5          # the finding the register relies on
    assert c["winter"]["n_minus_1"] > c["summer"]["n_minus_1"]
    assert abs(c["summer"]["all"] - 3 * c["summer"]["per_circuit"]) < 1e-9


def test_headroom_monotone_in_kao_share():
    lo = ukpn.harlow_west_headroom(0.0)
    hi = ukpn.harlow_west_headroom(21.1)
    assert abs((hi - lo) - 21.1) < 1e-9
    assert abs(lo - (86.4 - 49.5)) < 1e-9
    assert ukpn.harlow_west_headroom(0, year="25_26") > lo   # demand grows -> headroom shrinks


def test_fleet_filter_and_shapes():
    s = ukpn.fleet_utilisation_stats()
    assert s["n"] > 50 and 0 < s["p99_median"] < s["p99_p90"] <= s["p99_max"] <= 1.0
    m, h = ukpn.fleet_shapes()
    assert len(m) == 12 and len(h) == 24
    assert abs(m.mean() - 1) < 0.02 and abs(h.mean() - 1) < 0.02


def test_shape_validation_flat_load():
    idx = pd.date_range("2025-01-01", periods=8760, freq="h", tz="UTC")
    v = ukpn.shape_validation(pd.Series(10.0, index=idx))
    r = v.set_index("metric")["model"]
    assert abs(r["Summer/winter ratio (JJA/DJF)"] - 1) < 1e-12
    assert abs(r["Daily swing (max-min of hourly norm)"]) < 1e-12
