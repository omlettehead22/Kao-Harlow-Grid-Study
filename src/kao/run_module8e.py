"""Module 8e: UKPN Open Data evidence - circuit N-1, Harlow West headroom, fleet shape validation."""
import warnings
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from kao import ukpn, phase34 as p

warnings.filterwarnings("ignore")

if __name__ == "__main__":
    d = ukpn.load()
    c = ukpn.campus_circuit_capacity(d)
    pf = 0.95
    rows = []
    for ph, u in ((2, None), (2, 1.0), (3, None), (3, 1.0)):
        L = p.site_load(ph, u)[("campus", "total")]
        need_bess = p.min_cap_bess(L)
        for kao_now in (0.0, 21.1):
            rows.append({"phase": ph, "U": "ramp base" if u is None else u, "peak_MW": L.max(),
                         "min_supply_with_battery_MW": need_bess,
                         "circuits_N-1_summer_MW": c["summer"]["n_minus_1"] * pf,
                         "circuits_all_summer_MW": c["summer"]["all"] * pf,
                         "kao_share_of_LTDS_forecast_MW": kao_now,
                         "harlow_west_headroom_2030_31_summer_MW": ukpn.harlow_west_headroom(kao_now, d=d)})
    up = pd.DataFrame(rows)
    up["fits_circuits_N-1"] = up["min_supply_with_battery_MW"] <= up["circuits_N-1_summer_MW"]
    up["fits_harlow_west_firm"] = up["min_supply_with_battery_MW"] <= up["harlow_west_headroom_2030_31_summer_MW"]
    up.round(2).to_csv("docs/module8d_upstream.csv", index=False)
    print(up.round(1).to_string(index=False))

    Lb = p.site_load(2, None)[("campus", "total")]
    v = ukpn.shape_validation(Lb, d)
    v.round(3).to_csv("docs/module8d_shape_validation.csv", index=False)
    print(v.round(3).to_string(index=False))
    print(ukpn.fleet_utilisation_stats(d))

    fm, fh = ukpn.fleet_shapes(d)
    mm, mh = ukpn.model_shapes(Lb)
    pm = d["data_centre_demand_profiles"]
    lo_m = [pm["monthly_norm"][f"{k:02d}"][1] for k in fm.index]; hi_m = [pm["monthly_norm"][f"{k:02d}"][2] for k in fm.index]
    lo_h = [pm["hourly_norm_local"][f"{k:02d}"][1] for k in fh.index]; hi_h = [pm["hourly_norm_local"][f"{k:02d}"][2] for k in fh.index]
    fig, ax = plt.subplots(1, 2, figsize=(11, 3.8))
    ax[0].fill_between(fm.index, lo_m, hi_m, color="0.85", label="UKPN fleet 10-90th pct")
    ax[0].plot(fm.index, fm, "k-o", ms=3, label="UKPN fleet mean (56 sites)")
    ax[0].plot(mm.index, mm, "C0-s", ms=3, label="This model, Phase 2 base")
    ax[0].set(xlabel="Month", ylabel="Load / annual mean", title="Seasonal shape"); ax[0].legend(fontsize=8)
    ax[1].fill_between(fh.index, lo_h, hi_h, color="0.85")
    ax[1].plot(fh.index, fh, "k-o", ms=3); ax[1].plot(mh.index, mh, "C0-s", ms=3)
    ax[1].set(xlabel="Hour (UK local)", ylabel="Load / mean", title="Daily shape")
    fig.suptitle("Synthetic load vs UKPN Data Centre Demand Profiles (2023-26, anonymised)", fontsize=10)
    fig.tight_layout(); fig.savefig("docs/fig_ukpn_validation.png", dpi=150)
