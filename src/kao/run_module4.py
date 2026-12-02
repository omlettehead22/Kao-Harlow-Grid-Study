"""Reproduce the Module 4 numbers and figure: python src/kao/run_module4.py"""
from kao.weather import clean, load_raw
from kao.load_it import it_profile
from kao.cooling import CoolingModel, pue_summary
from kao.plots import cooling_overview

w = clean(load_raw()); it = it_profile(); st = it_profile(u_override=1.0)
w25 = w[w.index.year == 2025]
M = {c: CoolingModel(w, case=c, calib_load=it["total"]) for c in ["low", "base", "high"]}
S = {"base PUE, U=0.90": M["base"].site_power(it, w25), "base PUE, U=1.0": M["base"].site_power(st, w25),
     "high PUE, U=1.0": M["high"].site_power(st, w25)}
G = {"43.5 MVA x 0.95 = 41.3 MW": 43.5 * .95, "30 MVA = 28.5 MW": 30 * .95, "N-1 29 MVA = 27.6 MW": 29 * .95}
cooling_overview(M, 2025, S, G)
for c, m in M.items():
    print(c, "\n", pue_summary(m.site_power(it, w25)).to_string())
for k, d in S.items():
    t = d[("campus", "total")]
    for g, mw in G.items():
        print(f"{k:20s} vs {g:26s}: peak {t.max():5.2f} MW, hours over {int((t > mw).sum()):4d}, "
              f"max excess {max(0, t.max() - mw):5.2f} MW, excess energy {(t - mw).clip(lower=0).sum():8.1f} MWh")
print("IEC supply-air risk hours (2006-2025):", M["base"].supply_air_risk_hours(w))
