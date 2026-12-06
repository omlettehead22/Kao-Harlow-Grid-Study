"""Module 8a: 1-second AI swing stress test.  python src/kao/run_module8a.py"""
import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from kao.weather import load_clean
from kao.load_it import it_profile
from kao.cooling import CoolingModel
from kao.network import Case, solve
from kao.stress_subhourly import swing_table, peak_hour_seconds
from kao.register import Register
from kao.plots import swing_figure

R = Register(); W = load_clean(); W25 = W[W.index.year == 2025]; IT90 = it_profile()
CM = CoolingModel(W, calib_load=IT90["total"]); CAP = 43.5 * R.get("power_factor")
swings = tuple(np.round(np.arange(0, 0.45, 0.05), 3))
out = []
for lab, u in (("U=0.90", None), ("U=1.0", 1.0)):
    site = CM.site_power(it_profile(u_override=u) if u else IT90, W25)
    r = solve(site[("campus", "total")], Case(cap_mva=43.5))
    df = swing_table(site, CAP, R, swings=swings, hourly_bess_mw=r.bess_mw_used).assign(case=lab, hourly_bess_MWh=r.bess_mwh_nameplate)
    out.append(df)
    if u == 1.0:
        s12 = 0.12 / df["site_level_swing_pct"].iloc[1] * 100 * swings[1]        # training swing giving ~12% site-level
        trace, _ = peak_hour_seconds(site, R, s12, R.get("ai_swing_period_s"))
        swing_figure(trace, CAP, df, r.bess_mwh_nameplate)
res = pd.concat(out); res.to_csv("docs/module8a_ai_swing.csv", index=False)
print(res.round(3).to_string(index=False))
