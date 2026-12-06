"""Module 4 - cooling electrical load and PUE, hour by hour.

    P_cool(t) = Q_heat(t) * c(t)          c = 1/COP, in kW electric per kW heat
    PUE(t)    = 1 + elec_loss + c_hall(t)
    P_site(t) = IT(t) * PUE(t)

All IT electricity ends up as heat, so Q_heat = IT power.

No cooling curve for Kao's halls is published. So:
  * SHAPE comes from how the equipment works (and its breakpoints from papers),
  * LEVEL is calibrated so the base-year (2025) annual mean hits a published anchor
    (low / base / high, see register 'iec_annual_cooling_frac').
The model then PREDICTS what is not calibrated: the hour-by-hour swing, the
peak PUE (what the grid cap sees), and the PUE in the hotter design year.

Halls 1-2: indirect evaporative cooling (IEC), no compressors (Kao: 100% free cooling).
  dry mode  (Tdb <= T_dry):    sprays off, fans only            c = k
  wet mode:                    sprays on; fans speed up as wet-bulb rises
                               c = k * [1 + (R-1) * clip((Twb - Twb_on)/(Twb_lim - Twb_on), 0, 1)]
  above Twb_lim:               fans maxed; with no compressors the SUPPLY AIR
                               TEMPERATURE rises instead (a thermal risk, counted, not hidden)
  Twb_lim from the heat-exchanger effectiveness eps, supply Ts and air rise dT:
      Ts = Tr - eps*(Tr - Twb),  Tr = Ts + dT   =>   Twb_lim = Ts + dT - dT/eps
Hall 3: hybrid. A share f_liq of the heat goes to direct-to-chip liquid, rejected by
  dry coolers whose fans ramp with dry-bulb; the rest goes through the IEC curve.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from kao.register import Register

COOLING_TYPE = {"KLON01": "iec", "KLON02": "iec", "KLON03": "hybrid", "KLON04": "hybrid", "PLOTF": "hybrid"}
ALIASES = {"air": "iec"}


def cooling_types(klon04: str = "hybrid", plotf: str = "hybrid") -> dict:
    t = dict(COOLING_TYPE); t["KLON04"] = ALIASES.get(klon04, klon04); t["PLOTF"] = ALIASES.get(plotf, plotf)
    return t


def twb_limit(ts: float, dt: float, eps: float) -> float:
    """Highest wet-bulb at which the IEC can still deliver supply air at ts."""
    return ts + dt - dt / eps


def iec_shape(tdb, twb, t_dry, twb_on, twb_lim, ratio) -> np.ndarray:
    tdb, twb = np.asarray(tdb, float), np.asarray(twb, float)
    x = np.clip((twb - twb_on) / (twb_lim - twb_on), 0.0, 1.0)
    wet = 1.0 + (ratio - 1.0) * x
    return np.where(tdb <= t_dry, 1.0, wet)


def dlc_shape(tdb, t_lo, t_hi, ratio) -> np.ndarray:
    x = np.clip((np.asarray(tdb, float) - t_lo) / (t_hi - t_lo), 0.0, 1.0)
    return 1.0 + (ratio - 1.0) * x


class CoolingModel:
    """Calibrated cooling model. case = low/base/high for the LEVEL anchors;
    shape_case = low/base/high for the curve-shape parameters."""

    def __init__(self, weather: pd.DataFrame, reg: Register | None = None,
                 case: str = "base", shape_case: str = "base",
                 calib_year: int = 2025, calib_load: pd.Series | None = None):
        self.reg = reg = reg or Register()
        g = lambda k, c=shape_case: reg.get(k, c)
        self.elec = reg.get("elec_loss_frac", case)
        self.ts, self.dt = g("supply_air_c"), reg.get("air_delta_t_k")
        self.eps = g("iec_wet_effectiveness")
        self.twb_lim = twb_limit(self.ts, self.dt, self.eps)
        self.t_dry, self.twb_on, self.r_iec = g("iec_dry_limit_tdb_c"), g("iec_wet_onset_twb_c"), g("iec_peak_to_dry_ratio")
        ramp = reg.get("dlc_ramp_tdb_c")
        self.t_lo, self.t_hi, self.r_dlc = ramp["lo"], ramp["hi"], g("dlc_peak_to_min_ratio")
        self.f_liq = g("dlc_liquid_fraction")
        self.f_mostly = g("mostly_liquid_fraction")
        if not self.twb_on < self.twb_lim:
            raise ValueError("wet-mode onset must be below the wet-bulb limit")

        # ---- calibrate k so the heat-weighted annual mean in calib_year hits the anchor ----
        w = weather.loc[weather.index.year == calib_year]
        q = (calib_load.reindex(w.index).to_numpy() if calib_load is not None else np.ones(len(w)))
        s_iec = self._iec_shape(w)
        s_dlc = dlc_shape(w["temp"], self.t_lo, self.t_hi, self.r_dlc)
        self.k_iec = reg.get("iec_annual_cooling_frac", case) / np.average(s_iec, weights=q)
        self.k_dlc = reg.get("dlc_annual_cooling_frac", case) / np.average(s_dlc, weights=q)

    def _iec_shape(self, w):
        return iec_shape(w["temp"], w["twb"], self.t_dry, self.twb_on, self.twb_lim, self.r_iec)

    def specific_cooling(self, weather: pd.DataFrame) -> pd.DataFrame:
        """c(t) [kW_e per kW_IT] per cooling type."""
        c_iec = self.k_iec * self._iec_shape(weather)
        c_dlc = self.k_dlc * dlc_shape(weather["temp"], self.t_lo, self.t_hi, self.r_dlc)
        return pd.DataFrame({"iec": c_iec,
                             "hybrid": self.f_liq * c_dlc + (1 - self.f_liq) * c_iec,
                             "mostly_liquid": self.f_mostly * c_dlc + (1 - self.f_mostly) * c_iec,
                             "liquid_only": c_dlc}, index=weather.index)

    def site_power(self, it: pd.DataFrame, weather: pd.DataFrame, types=COOLING_TYPE) -> pd.DataFrame:
        """Hourly MW: IT, cooling, electrical losses and total per hall, plus campus totals.
        Weather is matched to the IT index by month-day-hour, so any weather year can drive any load year."""
        wx = _align(weather, it.index)
        c = self.specific_cooling(wx)
        out = {}
        for h, typ in types.items():
            if h not in it:
                continue
            out[(h, "it")] = it[h]
            out[(h, "cool")] = it[h] * c[typ].to_numpy()
            out[(h, "elec")] = it[h] * self.elec
            out[(h, "total")] = out[(h, "it")] + out[(h, "cool")] + out[(h, "elec")]
        df = pd.DataFrame(out, index=it.index)
        for part in ("it", "cool", "elec", "total"):
            df[("campus", part)] = df.xs(part, axis=1, level=1).sum(axis=1)
        df[("campus", "twb")] = wx["twb"].to_numpy()
        df[("campus", "tdb")] = wx["temp"].to_numpy()
        return df

    def supply_air_risk_hours(self, weather: pd.DataFrame) -> dict:
        """Hours when IEC cannot hold supply air at the design / recommended / allowable limit.
        Needs no load: it is a property of the climate and the heat exchanger."""
        twb = weather["twb"]
        lim = {f"supply>{t}C": twb_limit(t, self.dt, self.eps) for t in (self.ts, 27, 32)}
        return {k: int((twb > v).sum()) for k, v in lim.items()} | {"per_years": round(len(twb) / 8760, 1)}


def _align(weather: pd.DataFrame, idx: pd.DatetimeIndex) -> pd.DataFrame:
    """Weather for the same month/day/hour as idx (Feb 29 falls back to Feb 28)."""
    if weather.index.equals(idx):
        return weather
    yr = weather.index.year[0]
    if (weather.index.year != yr).any():
        raise ValueError("pass a single weather year")
    key = idx.strftime("%m-%d %H")
    key = key.where(~key.str.startswith("02-29"), key.str.replace("02-29", "02-28"))
    wk = weather.copy(); wk.index = weather.index.strftime("%m-%d %H")
    wk = wk[~wk.index.duplicated()]
    return wk.loc[key].set_axis(idx)


def pue_summary(site: pd.DataFrame) -> pd.DataFrame:
    rows = {}
    for h in site.columns.get_level_values(0).unique():
        it, tot = site[(h, "it")], site[(h, "total")]
        p = tot / it
        rows[h] = {"annual_PUE": tot.sum() / it.sum(), "peak_hour_PUE": p.max(),
                   "PUE_at_site_peak": (tot / it).loc[tot.idxmax()], "site_peak_MW": tot.max(),
                   "IT_peak_MW": it.max()}
    return pd.DataFrame(rows).T.round(4)
