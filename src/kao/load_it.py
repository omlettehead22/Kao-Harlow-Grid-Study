"""Module 3 - synthetic hourly IT load per hall.

Nothing here is measured Kao data: there is no public hall-level load profile.
The profile is built from labelled ASSUMED parameters in the register, so every
number can be traced and swept in the tornado.

Model (per hall h, hour t):

    P_IT(h, t) = U_h * Nameplate_h * s_h(t)

  U_h          utilisation from the ramp scenario, defined as PEAK draw / nameplate
               (the grid cap is about peaks, so the peak is what we pin down)
  s_h(t)       shape in [0, 1], normalised so its annual maximum is exactly 1
  s_h(t)     ~ mix_enterprise * E(t) + mix_training * T(t) + mix_inference * I(t)

Components (each has maximum 1):
  E(t) enterprise: near-flat, small daily swing       1 - a_E * (1 - d(t))
  I(t) inference : follows users through the day     1 - a_I * (1 - d(t) * w(t))
  T(t) training  : average of N independent jobs; each job is a two-state
                   Markov chain (busy = 1, idle = idle_frac)
  d(t) = 0.5 * (1 + cos(2*pi*(hour_local - peak_hour)/24))   in [0, 1]
  w(t) = 1 on weekdays, weekend_factor at weekends

Markov chain in plain terms: each hour a busy job stops with probability
1/mean_run_h, and an idle job restarts with probability 1/mean_gap_h. Its long-run
busy share is run/(run + gap), e.g. 72/(72+2) = 97%.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from kao.register import Register

HALLS = {"KLON01": "it_klon01_mw", "KLON02": "it_klon02_mw", "KLON03": "it_klon03_mw",
         "KLON04": "it_klon04_mw", "PLOTF": None}        # Plot F nameplate is a sweep input (plotf_mw)
PHASES = {1: ("KLON01", "KLON02"), 2: ("KLON01", "KLON02", "KLON03"),
          3: ("KLON01", "KLON02", "KLON03", "KLON04"), 4: ("KLON01", "KLON02", "KLON03", "KLON04", "PLOTF")}


def hourly_index(year: int = 2025) -> pd.DatetimeIndex:
    return pd.date_range(f"{year}-01-01", f"{year}-12-31 23:00", freq="h", tz="UTC")


def diurnal(idx: pd.DatetimeIndex, peak_hour_local: float) -> np.ndarray:
    h = idx.tz_convert("Europe/London").hour.to_numpy()
    return 0.5 * (1 + np.cos(2 * np.pi * (h - peak_hour_local) / 24))


def weekend_mask(idx: pd.DatetimeIndex) -> np.ndarray:
    return idx.tz_convert("Europe/London").dayofweek.to_numpy() >= 5


def training_component(n_hours: int, run_h: float, gap_h: float, idle: float,
                       n_jobs: int, rng: np.random.Generator) -> np.ndarray:
    p_stop, p_start = 1.0 / run_h, 1.0 / gap_h
    busy_share = run_h / (run_h + gap_h)
    out = np.zeros(n_hours)
    for _ in range(int(n_jobs)):
        busy = rng.random() < busy_share               # start in the stationary state
        u = rng.random(n_hours)
        state = np.empty(n_hours, bool)
        for t in range(n_hours):
            busy = (u[t] >= p_stop) if busy else (u[t] < p_start)
            state[t] = busy
        out += np.where(state, 1.0, idle)
    return out / n_jobs


def hall_shape(idx, mix: dict, reg: Register, case: str, rng) -> np.ndarray:
    g = lambda k: reg.get(k, case)
    d = diurnal(idx, g("inference_peak_hour_local"))
    w = np.where(weekend_mask(idx), g("inference_weekend_factor"), 1.0)
    E = 1 - g("enterprise_diurnal_amp") * (1 - d)
    I = 1 - g("inference_diurnal_amp") * (1 - d * w)
    T = training_component(len(idx), g("training_mean_run_h"), g("training_mean_gap_h"),
                           g("training_idle_frac"), g("training_jobs_per_hall"), rng)
    s = mix["enterprise"] * E + mix["training"] * T + mix["inference"] * I
    return s / s.max()


def it_profile(halls=("KLON01", "KLON02", "KLON03"), year: int = 2025, ramp: str = "base",
               ramp_year: int = 3, mix_scenario: str = "base", case: str = "base",
               klon03_case: str = "base", u_override: float | dict | None = None,
               seed: int = 42, reg: Register | None = None, plotf_mw: float = 0.0,
               klon04_case: str = "base") -> pd.DataFrame:
    """Hourly IT power [MW] per hall, columns = hall names, plus 'total'.
    u_override may be a dict {hall: u} (e.g. mature KLON-01/02, ramping KLON-03).

    ramp in {slow, base, fast}; ramp_year in {1, 2, 3}; u_override=1.0 gives the stress run.
    case picks low/base/high for the shape parameters; klon03_case 'high' = 22 MW Nebius reading.
    """
    reg = reg or Register()
    idx = hourly_index(year)
    rng = np.random.default_rng(seed)
    mixes = reg.scenario("workload_mix", mix_scenario)
    u_default = reg.get("utilisation_ramp")[ramp][ramp_year - 1]
    u_of = (lambda h: u_override.get(h, u_default)) if isinstance(u_override, dict) else \
           (lambda h: u_override if u_override is not None else u_default)
    out = {}
    for h in halls:
        u = u_of(h)
        if not 0 < u <= 1:
            raise ValueError("utilisation must be in (0, 1]")
        mix = mixes[h]
        if abs(sum(mix.values()) - 1) > 1e-9:
            raise ValueError(f"{h} workload mix must sum to 1")
        if h == "PLOTF":
            name_mw = plotf_mw
        else:
            name_mw = reg.get(HALLS[h], {"KLON03": klon03_case, "KLON04": klon04_case}.get(h, "base"))
        out[h] = u * name_mw * hall_shape(idx, mix, reg, case, rng)
    df = pd.DataFrame(out, index=idx)
    df["total"] = df.sum(axis=1)
    return df


def summarise(df: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({
        "peak_MW": df.max(), "mean_MW": df.mean(), "min_MW": df.min(),
        "load_factor": df.mean() / df.max(), "energy_GWh": df.sum() / 1e3,
    }).round(3)


if __name__ == "__main__":
    df = it_profile()
    print("Phase 2, base ramp year 3 (U = 0.90 peak), base mix:\n", summarise(df).to_string())
    print("\nDiversity: sum of hall peaks vs campus peak =",
          round(df[["KLON01", "KLON02", "KLON03"]].max().sum(), 2), "vs", round(df["total"].max(), 2), "MW")
