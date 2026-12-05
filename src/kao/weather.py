"""Module 2 - Stansted weather: load, QC, gap-fill, wet-bulb, design-year choice.

Data: Meteostat hourly dumps, station 03683 (Stansted Airport), 2006-2025.
Licence: Meteostat data, CC BY-NC 4.0 (meteostat.net/en/legal). Underlying sources:
NOAA ISD-Lite ('isd_lite'), METAR ('metar'), DWD MOSMIX model ('dwd_mosmix').
Attribution: "Source: Meteostat, NOAA, DWD".

Why wet-bulb?  Kao's halls 1-2 use indirect evaporative cooling (no compressors).
An evaporative cooler can only cool air towards the WET-BULB temperature, so fan
and pump power - and therefore PUE - follow wet-bulb, not dry-bulb.

Psychrometrics: ASHRAE Handbook Fundamentals (2017) ch.1:
  - saturation pressure over water/ice: Hyland-Wexler, eqs (5)-(6)
  - humidity ratio:                     W = 0.621945 pw / (p - pw)        eq (20)
  - wet-bulb from energy balance:       eq (33) (t* >= 0) / (35) (t* < 0)
  - station pressure from altitude:     standard atmosphere, eq (3)
Wet-bulb is found by bisection: the t* at which W(t*) from eq (33) equals the
measured W. Plain terms: the temperature a wet wick settles at when the heat
the air gives it exactly balances the heat carried off by evaporation.
"""
from __future__ import annotations

from pathlib import Path
import glob

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw" / "stansted"
PROC = ROOT / "data" / "processed"
STATION_ELEV_M = 106.0          # Stansted Airport elevation; see register 'weather_station'
MODEL_SOURCES = {"dwd_mosmix"}  # model data substituted for missing observations
MAX_INTERP_GAP_H = 6            # gaps up to this length: linear interpolation


# ---------------- psychrometrics ----------------
def p_ws(t_c):
    """Saturation vapour pressure [Pa], Hyland-Wexler (ASHRAE 2017 eqs 5-6)."""
    t_c = np.asarray(t_c, dtype=float)
    T = t_c + 273.15
    ice = (-5.6745359e3 / T + 6.3925247 - 9.6778430e-3 * T + 6.2215701e-7 * T**2
           + 2.0747825e-9 * T**3 - 9.4840240e-13 * T**4 + 4.1635019 * np.log(T))
    water = (-5.8002206e3 / T + 1.3914993 - 4.8640239e-2 * T + 4.1764768e-5 * T**2
             - 1.4452093e-8 * T**3 + 6.5459673 * np.log(T))
    return np.exp(np.where(t_c < 0, ice, water))


def humidity_ratio(t_c, rh_pct, p_pa):
    pw = np.asarray(rh_pct, float) / 100.0 * p_ws(t_c)
    return 0.621945 * pw / (p_pa - pw)


def station_pressure(elev_m=STATION_ELEV_M, p_msl_pa=101325.0):
    """Standard-atmosphere reduction (ASHRAE eq 3) applied to the MSL pressure."""
    return np.asarray(p_msl_pa, float) * (1 - 2.25577e-5 * elev_m) ** 5.2559


def _w_from_wetbulb(t, tw, p):
    ws = humidity_ratio(tw, 100.0, p)
    above = ((2501 - 2.326 * tw) * ws - 1.006 * (t - tw)) / (2501 + 1.86 * t - 4.186 * tw)
    below = ((2830 - 0.24 * tw) * ws - 1.006 * (t - tw)) / (2830 + 1.86 * t - 2.1 * tw)
    return np.where(tw >= 0, above, below)


def wet_bulb(t_c, rh_pct, p_pa, iters=60):
    """Thermodynamic wet-bulb [degC] by vectorised bisection on ASHRAE eq 33/35."""
    t = np.asarray(t_c, float)
    w = humidity_ratio(t, rh_pct, p_pa)
    lo, hi = t - 50.0, t.copy()           # wet-bulb always <= dry-bulb
    for _ in range(iters):
        mid = 0.5 * (lo + hi)
        too_dry = _w_from_wetbulb(t, mid, p_pa) > w   # W(t*) falls as t* falls
        hi = np.where(too_dry, mid, hi)
        lo = np.where(too_dry, lo, mid)
    return 0.5 * (lo + hi)


# ---------------- loading and QC ----------------
def load_raw(raw_dir: Path = RAW) -> pd.DataFrame:
    files = sorted(glob.glob(str(raw_dir / "03683-*.csv.gz")))
    if not files:
        raise FileNotFoundError(f"No Meteostat files in {raw_dir}")
    df = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    df["time"] = pd.to_datetime(df[["year", "month", "day", "hour"]], utc=True)  # Meteostat = UTC
    return df.set_index("time").sort_index()


def clean(df: pd.DataFrame) -> pd.DataFrame:
    """Full hourly index, flags, gap-fill. Every filled value is flagged, never hidden."""
    if df.index.duplicated().any():
        raise ValueError("duplicate timestamps")
    years = df.index.year
    full = pd.date_range(f"{years.min()}-01-01", f"{years.max()}-12-31 23:00", freq="h", tz="UTC")
    out = pd.DataFrame(index=full)
    for c in ("temp", "rhum", "pres"):
        out[c] = df[c].reindex(full)
    src = df["temp_source"].reindex(full)
    out["flag"] = np.where(src.isna() | out["temp"].isna() | out["rhum"].isna(), "missing",
                           np.where(src.isin(MODEL_SOURCES), "model", "observed"))

    # gap lengths of missing runs
    miss = out["flag"].eq("missing")
    run_id = (miss != miss.shift()).cumsum()
    run_len = miss.groupby(run_id).transform("sum").where(miss, 0)

    for c in ("temp", "rhum"):
        lin = out[c].interpolate(method="time", limit_area="inside")
        out[c] = out[c].where(~miss, lin.where(run_len <= MAX_INTERP_GAP_H))
        # longer gaps: mean of the same hour on the day before and after (persistence), flagged
        if out[c].isna().any():
            same_hour = (out[c].shift(24) + out[c].shift(-24)) / 2
            out[c] = out[c].fillna(same_hour).ffill().bfill()
    out.loc[miss & (run_len <= MAX_INTERP_GAP_H), "flag"] = "interp"
    out.loc[miss & (run_len > MAX_INTERP_GAP_H), "flag"] = "filled_long"
    out["rhum"] = out["rhum"].clip(1, 100)

    # pressure: Meteostat 'pres' is sea-level (mean 1015 hPa confirms MSL, not station);
    # missing 2006-2015 -> standard atmosphere (effect on wet-bulb ~0.1 degC)
    p_msl = (out["pres"] * 100.0).fillna(101325.0)
    out["p_flag"] = np.where(out["pres"].isna(), "std_atm", "observed")
    out["p_stn_pa"] = station_pressure(STATION_ELEV_M, p_msl)
    out["twb"] = wet_bulb(out["temp"].to_numpy(), out["rhum"].to_numpy(), out["p_stn_pa"].to_numpy())
    return out.drop(columns="pres")


# ---------------- summaries and design year ----------------
def year_summary(w: pd.DataFrame) -> pd.DataFrame:
    g = w.groupby(w.index.year)
    s = pd.DataFrame({
        "hours": g.size(),
        "observed_pct": g["flag"].apply(lambda f: 100 * f.eq("observed").mean()),
        "model_h": g["flag"].apply(lambda f: f.eq("model").sum()),
        "interp_h": g["flag"].apply(lambda f: f.eq("interp").sum()),
        "filled_long_h": g["flag"].apply(lambda f: f.eq("filled_long").sum()),
        "tdb_max": g["temp"].max(),
        "twb_max": g["twb"].max(),
        "twb_0p4pct": g["twb"].quantile(0.996),   # ASHRAE-style 0.4% annual exceedance
        "twb_h_over_18": g["twb"].apply(lambda x: int((x > 18).sum())),
        "twb_h_over_20": g["twb"].apply(lambda x: int((x > 20).sum())),
        "tdb_mean": g["temp"].mean(),
    })
    s.index.name = "year"
    return s.round(2)


def pick_design_year(summary: pd.DataFrame, min_observed_pct: float = 95.0) -> int:
    """Rule (stated, not tuned): highest 0.4% wet-bulb among years with >=95% observed hours;
    ties broken by hours above 20 degC wet-bulb."""
    ok = summary[summary["observed_pct"] >= min_observed_pct]
    return int(ok.sort_values(["twb_0p4pct", "twb_h_over_20"], ascending=False).index[0])


def load_clean(raw_dir: Path = RAW, cache_dir: Path = PROC) -> pd.DataFrame:
    """Cleaned hourly weather, cached as Parquet. The cache is keyed on the raw files'
    names, sizes and modification times, so changing any raw file rebuilds it."""
    files = sorted(glob.glob(str(raw_dir / "03683-*.csv.gz")))
    import hashlib
    key = hashlib.sha1(repr([(Path(f).name, Path(f).stat().st_size, int(Path(f).stat().st_mtime)) for f in files]).encode()).hexdigest()[:12]
    cache = cache_dir / f"stansted_clean_{key}.parquet"
    if cache.exists():
        return pd.read_parquet(cache)
    w = clean(load_raw(raw_dir))
    cache_dir.mkdir(parents=True, exist_ok=True)
    for old in cache_dir.glob("stansted_clean_*.parquet"):
        old.unlink()
    w.to_parquet(cache)
    return w


def build(write: bool = True):
    w = load_clean()
    summ = year_summary(w)
    design = pick_design_year(summ)
    if write:
        PROC.mkdir(parents=True, exist_ok=True)
        w.to_csv(PROC / "stansted_hourly_clean.csv.gz")
        summ.to_csv(PROC / "stansted_year_summary.csv")
    return w, summ, design


if __name__ == "__main__":
    w, summ, design = build()
    print(summ.to_string())
    print(f"\nBase year: 2025 (aligned with 2025 price/carbon inputs). Design year (rule): {design}")
    all_ = w["twb"]
    print(f"20-yr wet-bulb: 0.4% = {all_.quantile(0.996):.2f} C, max = {all_.max():.2f} C")
