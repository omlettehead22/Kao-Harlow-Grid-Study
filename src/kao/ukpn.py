"""UKPN Open Data Portal evidence (LTDS May 2026 + Data Centre Demand Profiles).

Everything here reads the frozen extract in data/raw/ukpn/ (see SOURCE.md).
No numbers are typed in this module; all come from that file.

Three uses:
  1. Circuit-level firm capacity:  S = sqrt(3) * V_LL * I   (balanced 3-phase apparent power)
  2. Upstream headroom at Harlow West Grid (132/33 kV), the substation the campus
     circuits feed from:  headroom = firm - (forecast demand - Kao's share of it)
  3. Validation of our synthetic load shape against the measured UKPN fleet.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

EXTRACT = Path(__file__).resolve().parents[2] / "data/raw/ukpn/ukpn_extract_2026-12-07.json"


def load(path: Path = EXTRACT) -> dict:
    return json.loads(Path(path).read_text())


def circuit_mva(amps: float, kv: float = 33.0) -> float:
    """Three-phase apparent power of one circuit, MVA."""
    return np.sqrt(3) * kv * amps / 1000.0


def campus_circuit_capacity(d: dict | None = None) -> dict:
    """All-in and N-1 MVA of the three 33 kV circuits (identification with Kao is INFERRED)."""
    d = d or load()
    c = d["campus_circuits_33kv"]["circuits"]
    out = {}
    for season in ("summer", "winter"):
        each = sorted(circuit_mva(x[f"rating_a_{season}"]) for x in c)
        out[season] = {"per_circuit": each[0], "all": sum(each), "n_minus_1": sum(each[1:])}
    return out


def harlow_west_headroom(kao_in_forecast_mw: float, season: str = "summer", year: str = "30_31",
                         basis: str = "ltds_3a_observed", d: dict | None = None) -> float:
    """MW Kao could draw at Harlow West without exceeding firm capacity.

    kao_in_forecast_mw: how much of the LTDS forecast is already Kao (unknown; sweep 0..existing draw).
    """
    d = d or load()
    hw = d["harlow_west_grid_33kv"][basis]
    firm = hw[season]["firm_capacity_mw"]
    if year == "25_26":
        dem = hw[season]["max_demand_25_26_mw"]
    elif year == "30_31":
        dem = hw[season]["forecast_30_31_mw"]
    elif basis == "ltds_3a_observed":
        dem = hw[f"forecast_mw_{season}"][year]
    else:
        raise ValueError("intermediate years only published on the observed basis")
    return firm - (dem - kao_in_forecast_mw)


def fleet_sites(d: dict | None = None, active_only: bool = True) -> pd.DataFrame:
    d = d or load()
    p = d["data_centre_demand_profiles"]
    df = pd.DataFrame(p["per_site"], columns=p["per_site_columns"])
    df = df.rename(columns={"voltage(E/H/L)": "voltage", "type(C/E)": "type"})
    if active_only:  # drop empty/decommissioned meters and meters with p99 above capacity (bad denominators)
        df = df[(df["mean"] >= 0.05) & (df["p99"] <= 1.0)]
    return df


def fleet_utilisation_stats(d: dict | None = None) -> dict:
    df = fleet_sites(d)
    return {"n": len(df), "p99_median": df["p99"].median(), "p99_p90": df["p99"].quantile(0.9),
            "p99_max": df["p99"].max()}


def fleet_shapes(d: dict | None = None) -> tuple[pd.Series, pd.Series]:
    """(monthly, hourly) mean normalised fleet shapes; hours are UK local time."""
    d = d or load()
    p = d["data_centre_demand_profiles"]
    m = pd.Series({int(k): v[0] for k, v in p["monthly_norm"].items()}).sort_index()
    h = pd.Series({int(k): v[0] for k, v in p["hourly_norm_local"].items()}).sort_index()
    return m, h


def model_shapes(load_mw: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Same normalisation applied to a modelled site load (UTC index)."""
    loc = load_mw.tz_convert("Europe/London") if load_mw.index.tz is not None \
        else load_mw.tz_localize("UTC").tz_convert("Europe/London")
    mu = loc.mean()
    return (loc.groupby(loc.index.month).mean() / mu, loc.groupby(loc.index.hour).mean() / mu)


def shape_validation(load_mw: pd.Series, d: dict | None = None) -> pd.DataFrame:
    fm, fh = fleet_shapes(d)
    mm, mh = model_shapes(load_mw)
    summer, winter = [6, 7, 8], [12, 1, 2]
    rows = [
        ("Summer/winter ratio (JJA/DJF)", mm[summer].mean() / mm[winter].mean(), fm[summer].mean() / fm[winter].mean()),
        ("Monthly shape correlation", np.corrcoef(mm, fm)[0, 1], 1.0),
        ("Daily swing (max-min of hourly norm)", mh.max() - mh.min(), fh.max() - fh.min()),
        ("Peak hour (local)", float(mh.idxmax()), float(fh.idxmax())),
        ("Hourly shape correlation", np.corrcoef(mh, fh)[0, 1], 1.0),
    ]
    return pd.DataFrame(rows, columns=["metric", "model", "ukpn_fleet"])
