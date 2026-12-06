"""Module 8a - sub-hourly AI load stress test (Part 4 of the brief).

Time step dt = 0.25 s. It must divide the half-period (1.25 s): sampling a 2.5 s square
wave every 1 s aliases (3 highs : 2 lows) and puts a false +20%-of-amplitude bias on the
mean - caught by tests/test_stress.py.

An hourly model averages away the 2.5 s power swings of synchronised AI training. This
module rebuilds the peak hour at 0.25-second resolution and asks: does the battery's POWER
rating (MW), not just its energy, keep the site under the grid cap?

  IT_h(t)   = hourly IT of hall h (step within the hour)
  swing(t)  = (s/2) * sq(t / period) * sum_h mix_training_h * IT_h       sq = +1/-1 square wave
  P_site(t) = sum_h IT_h(t) * (1 + elec) + cooling_h(hour) + swing(t) * (1 + elec)
  Cooling does NOT follow 2.5 s swings (thermal inertia of air and water loops), so it stays hourly.

  restart event: training drops to idle for 60 s, then returns in one step (the brief's
  "6 -> 30 MW in 0.25 s" example). It does not raise the peak above the swing's high side,
  but it sets the largest step change the grid connection sees (MW per second).

Battery MW needed = max_t (P_site(t) - cap). Energy per half-cycle is tiny (MW x 1.25 s),
so the swing is a POWER requirement, met by any battery whose MW rating covers it.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from kao.register import Register


def peak_hour_seconds(site: pd.DataFrame, reg: Register, s: float, period: float,
                      halls=("KLON01", "KLON02", "KLON03"), mix_scenario="base",
                      restart_at_s: float | None = 1800, restart_len_s: float = 60, window_h: int = 1,
                      dt: float = 0.25):
    """Site power at dt-second steps over `window_h` hours centred on the hour of peak site demand."""
    half = period / 2
    if abs(half / dt - round(half / dt)) > 1e-9:
        raise ValueError("dt must divide period/2 exactly, or the square wave aliases")
    tot = site[("campus", "total")]
    i_pk = int(np.argmax(tot.to_numpy()))
    hrs = range(max(0, i_pk - (window_h - 1) // 2), min(len(tot), i_pk + window_h // 2 + 1))
    elec = reg.get("elec_loss_frac")
    mixes = reg.scenario("workload_mix", mix_scenario)
    idle = reg.get("training_idle_frac")
    spp = int(round(3600 / dt))                       # samples per hour
    t = np.arange(len(hrs) * spp) * dt
    hour_of = np.repeat(np.arange(len(hrs)), spp)
    base = np.array([tot.iloc[h] for h in hrs])[hour_of]
    train = np.array([sum(mixes[h]["training"] * site[(h, "it")].iloc[k] for h in halls) for k in hrs])[hour_of]
    sq = np.where((np.floor(t / half + 1e-9) % 2) == 0, 1.0, -1.0)
    swing = 0.5 * s * train * sq * (1 + elec)
    p = base + swing
    if restart_at_s is not None:
        ev = (t >= restart_at_s) & (t < restart_at_s + restart_len_s)
        p = np.where(ev, base - train * (1 - idle) * (1 + elec), p)
    return pd.Series(p, index=t, name="site_MW"), float(train.max())


def swing_table(site: pd.DataFrame, cap_mw: float, reg: Register | None = None,
                swings=(0.0, 0.05, 0.10, 0.125, 0.15, 0.20, 0.30, 0.40), period=None, hourly_bess_mw=0.0):
    reg = reg or Register()
    period = reg.get("ai_swing_period_s") if period is None else period
    rows = []
    for s in swings:
        p, train_mw = peak_hour_seconds(site, reg, s, period)
        need = max(0.0, p.max() - cap_mw)
        e_half = need * period / 2 / 3600            # MWh above cap in one high half-cycle
        rows.append({"swing_frac_training": s, "swing_MW_pk2pk": s * train_mw * (1 + reg.get("elec_loss_frac")),
                     "site_level_swing_pct": 100 * s * train_mw * (1 + reg.get("elec_loss_frac")) / site[("campus", "total")].max(),
                     "peak_MW": p.max(), "bess_MW_needed": need, "hourly_model_bess_MW": hourly_bess_mw,
                     "MWh_per_half_cycle": e_half,
                     "max_step_MW": float(np.abs(np.diff(p.to_numpy())).max())})
    return pd.DataFrame(rows)
