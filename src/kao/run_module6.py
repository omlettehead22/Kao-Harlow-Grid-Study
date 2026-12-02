"""Module 6: curtailment, non-firm (N-1) connection, ramped connection + cost of delay.
Usage:  python src/kao/run_module6.py [--X 0.5 --N 4 --cap 43.5 --events 4 --hours 12 --delay 3]"""
import argparse, warnings; warnings.filterwarnings("ignore")
import pandas as pd
from kao.weather import clean, load_raw
from kao.load_it import it_profile
from kao.cooling import CoolingModel
from kao.register import Register
from kao import scenarios as sc

REG = Register()
W = clean(load_raw()); W25 = W[W.index.year == 2025]
_IT90 = it_profile()
COOL = CoolingModel(W, case="base", calib_load=_IT90["total"])


def site_load(u):
    it = it_profile(u_override=u)
    s = COOL.site_power(it, W25)
    return s[("campus", "total")], it["total"]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--X", type=float, default=None); ap.add_argument("--N", type=int, default=None)
    ap.add_argument("--cap", type=float, default=43.5)
    ap.add_argument("--events", type=int, default=None); ap.add_argument("--hours", type=int, default=None)
    ap.add_argument("--delay", type=int, default=None); ap.add_argument("--grid", action="store_true", help="run X-N sweep")
    a = ap.parse_args()
    pd.set_option("display.width", 220)
    L90, _ = site_load(0.9)
    L100, _ = site_load(1.0)

    print("== 1. Curtailment (Phase 2, U=0.90, base PUE) ==")
    out, _ = sc.curtailment(L90, a.cap, a.X, a.N); print(pd.DataFrame(out).to_string(index=False))
    if a.grid:
        g = sc.curtailment_grid(L90, a.cap); g.to_csv("docs/module6_curtailment_grid.csv", index=False)
        print(g.pivot(index="X", columns="N", values="bess_MWh").to_string())

    print("\n== 2. Non-firm / N-1 connection: 43.5 MVA normally, 29 MVA firm in events ==")
    for lab, L in (("U=0.90", L90), ("U=1.0", L100)):
        out, _ = sc.nonfirm(L, 29.0, 43.5, a.events, a.hours)
        print(lab); print(pd.DataFrame(out).to_string(index=False))

    print("\n== 3. Ramped connection + cost of delay (firm 29 -> 43.5 MVA) ==")
    ramp = REG.get("utilisation_ramp")["base"]
    plan = [{"KLON01": 0.9, "KLON02": 0.9, "KLON03": u} for u in ramp] + [{"KLON01": 0.9, "KLON02": 0.9, "KLON03": 0.9}] * 2
    df, summ = sc.cost_of_delay(site_load, plan, 29.0, 43.5, a.delay, a.events, a.hours)
    print(df.round(2).to_string(index=False)); print(summ)
    df.to_csv("docs/module6_cost_of_delay.csv", index=False)
