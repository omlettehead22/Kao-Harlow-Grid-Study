"""Module 5: Phase 2 optimisation table, validation, rule-based baseline.  python src/kao/run_module5.py"""
import warnings; warnings.filterwarnings("ignore")
import pandas as pd
from kao.weather import clean, load_raw
from kao.load_it import it_profile
from kao.cooling import CoolingModel
from kao.network import Case, solve, check, rule_based, rule_based_cost
from kao.register import Register

REG = Register()
PF = REG.get("power_factor")


def phase2_loads(year=2025):
    w = clean(load_raw()); wy = w[w.index.year == year]
    it90, it100 = it_profile(), it_profile(u_override=1.0)
    m = {c: CoolingModel(w, case=c, calib_load=it90["total"]) for c in ("base", "high")}
    return {"U=0.90, base PUE": m["base"].site_power(it90, wy)[("campus", "total")],
            "U=1.0, base PUE": m["base"].site_power(it100, wy)[("campus", "total")],
            "U=1.0, high PUE": m["high"].site_power(it100, wy)[("campus", "total")]}


def table(loads, caps=(43.5, 30.0, 29.0)):
    rows = []
    for ln, L in loads.items():
        r0 = solve(L, Case(cap_mva=None))                      # limiting case: no cap
        for cap in caps:
            r = solve(L, Case(cap_mva=cap)); v = check(r, L)
            rb = rule_based(L, cap * PF)
            rows.append({"load": ln, "cap_MVA": cap, "cap_MW": round(cap * PF, 2), "feasible": r.feasible,
                         "peak_site_MW": round(L.max(), 2),
                         "bess_MWh": round(r.bess_mwh_nameplate, 2), "bess_MW_needed": round(r.bess_mw_used, 2),
                         "cost_GBPm_yr": round(r.cost_gbp_yr / 1e6, 3) if r.feasible else None,
                         "extra_vs_no_cap_GBPk_yr": round((r.cost_gbp_yr - r0.cost_gbp_yr) / 1e3, 1) if r.feasible else None,
                         "shadow_GBPk_per_MW_yr": round(r.cap_shadow_gbp_per_mw_yr / 1e3, 1) if r.feasible else None,
                         "unserved_MWh": round(r.unserved_mwh, 1),
                         "rule_bess_MWh": round(rb["bess_mwh_nameplate"], 2),
                         "rule_unserved_MWh": round(rb["unserved_mwh"], 1),
                         "rule_extra_GBPk_yr": (round((rule_based_cost(rb) - r0.cost_gbp_yr) / 1e3, 1)
                                                if rb["unserved_mwh"] < 1e-3 and "grid" in rb else None),
                         "balance_err_MW": v["max_balance_error_MW"], "soc_ok": v["soc_within_bounds"],
                         "cap_ok": v["grid_cap_respected"]})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    loads = phase2_loads()
    df = table(loads)
    pd.set_option("display.width", 250)
    print(df.to_string(index=False))
    df.to_csv("docs/module5_phase2_table.csv", index=False)


def figures():
    from kao.plots import pareto_plot, dispatch_week
    pareto_plot(pd.read_csv("docs/module5_pareto.csv"))
    L = phase2_loads()["U=1.0, high PUE"]
    r = solve(L, Case(cap_mva=43.5))
    dispatch_week(r, L, 43.5 * PF, "Busiest battery week: Phase 2, U=1.0, high PUE, 43.5 MVA (optimised)", "docs/fig_dispatch_week.png")
    rg = solve(L, Case(cap_mva=43.5, allow_bess=False, gen_peak_shave=True))
    dispatch_week(rg, L, 43.5 * PF, "Same case, generators peak-shaving instead (NEEDS PERMIT VARIATION)", "docs/fig_dispatch_week_gens.png")
    return r, rg
