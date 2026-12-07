"""Generate LaTeX tables for the paper directly from the result CSVs and the register.

Run from the repo root:  python paper/make_tables.py
Every number in the paper's tables comes from here, so the paper cannot drift from the code.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
DOCS, OUT = ROOT / "docs", ROOT / "paper" / "tables"
OUT.mkdir(exist_ok=True)


def esc(s) -> str:
    s = str(s)
    for a, b in (("\\", r"\textbackslash{}"), ("&", r"\&"), ("%", r"\%"), ("$", r"\$"), ("#", r"\#"),
                 ("_", r"\_"), ("{", r"\{"), ("}", r"\}"), ("~", r"\textasciitilde{}"), ("^", r"\^{}")):
        s = s.replace(a, b)
    return s.replace("->", r"$\rightarrow$").replace("<=", r"$\le$").replace(">=", r"$\ge$")


def f(x, d=1, dash="--"):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return dash
    v = round(float(x), d) + 0.0
    return f"{v:,.{d}f}"


def write(name, body):
    (OUT / f"{name}.tex").write_text(body)
    print("wrote", name)


def tabular(cols, rows, spec):
    head = " & ".join(cols) + r" \\ \midrule"
    lines = "\n".join(" & ".join(r) + r" \\" for r in rows)
    return f"\\begin{{tabular}}{{{spec}}}\n\\toprule\n{head}\n{lines}\n\\bottomrule\n\\end{{tabular}}\n"


# ---- Phase 2 optimisation ---------------------------------------------------------------
p2 = pd.read_csv(DOCS / "module5_phase2_table.csv")
rows = []
for _, r in p2.iterrows():
    feas = bool(r.feasible)
    rows.append([esc(r.load), f(r.cap_MVA), f(r.peak_site_MW),
                 f(r.bess_MWh, 1) if feas else "--", f(r.bess_MW_needed, 2) if feas else "--",
                 f(r.extra_vs_no_cap_GBPk_yr, 0) if feas else r"\textit{infeasible}",
                 f(r.shadow_GBPk_per_MW_yr, 0) if feas else "--",
                 f(r.unserved_MWh / 1000, 1) if not feas else "0"])
write("phase2", tabular(["Load case", "Cap (MVA)", "Peak (MW)", "BESS (MWh)", "BESS (MW)",
                         r"Extra cost (\pounds k/yr)", r"$\lambda_{\text{cap}}$ (\pounds k/MW-yr)",
                         "Deficit (GWh/yr)"], rows, "lrrrrrrr"))

# ---- Maximum supportable IT ---------------------------------------------------------------
mx = pd.read_csv(DOCS / "module5_max_it.csv")
piv = mx.pivot_table(index=["cap_MVA"], columns=["load", "option"], values="IT_max_MW")
rows = []
for cap in sorted(piv.index):
    r = piv.loc[cap]
    rows.append([f(cap)] + [f"{r[('base PUE', o)]:.1f} / {r[('high PUE', o)]:.1f}"
                            for o in ("none", "bess", "gens (<=500 h)")])
write("maxit", tabular(["Cap (MVA)", "No storage", "+ BESS (limit)", r"+ generators ($\le$500 h)"], rows, "rccc"))

# ---- Pyomo cross-check + MILP --------------------------------------------------------------
m7 = pd.read_csv(DOCS / "module7_results.csv")
rows = []
for _, r in m7.iterrows():
    rows.append([esc(r.run), f(r.objective / 1e6, 3), f(r.pypsa_objective / 1e6, 3) if not pd.isna(r.pypsa_objective) else "--",
                 f(r.bess_MWh_nameplate, 1), f(r.gen_MWh, 0), f(r.gen_hours, 0), f(r.unserved_MWh, 0), f(r.seconds, 1)])
write("milp", tabular(["Run", r"Pyomo obj. (\pounds m/yr)", r"PyPSA obj. (\pounds m/yr)", "BESS (MWh)",
                       "Gen. (MWh)", "Gen. hours", "Unserved (MWh)", "Solve (s)"], rows, "lrrrrrrr"))

# ---- Non-firm sweep ---------------------------------------------------------------------------
nf = pd.read_csv(DOCS / "module6_nonfirm_sweep.csv")
base_cost = p2.loc[(p2.load == "U=0.90, base PUE") & (p2.cap_MVA == 43.5), "cost_GBPm_yr"].iloc[0]
rows = []
for (ev, h), g in nf.groupby(["events", "hours"], sort=False):
    b = g[g.option == "bess"].iloc[0]; gg = g[g.option == "bess+gens"].iloc[0]
    hrs = int(b.constrained_h)
    rows.append([f"{ev} $\\times$ {h}", str(hrs), f(b.bess_MWh, 0), f((b.cost_GBPm_yr - base_cost) * 1000, 0),
                 f(gg.gen_MWh, 0), f((gg.cost_GBPm_yr - base_cost) * 1000, 0), r"\checkmark" if hrs <= 500 else r"$\times$"])
write("nonfirm", tabular(["Events $\\times$ h", "Constrained h/yr", "BESS only (MWh)", r"\pounds k/yr",
                          "Generators (MWh)", r"\pounds k/yr", r"$\le$500 h"], rows, "lrrrrrc"))

# ---- Phase 3 ---------------------------------------------------------------------------------
p3 = pd.read_csv(DOCS / "module8b_phase3.csv")
rows = []
for _, r in p3[p3.U == 0.9].iterrows():
    rows.append([esc(r.KLON04_cooling.replace("_", " ")), r.PUE_case, f(r.campus_annual_PUE, 3), f(r.peak_MW),
                 f(r.MVA_no_storage), f(r.MVA_with_battery), f(r.MVA_with_gens_500h)])
write("phase3", tabular(["KLON-04 cooling", "Cooling level", "Campus PUE", "Peak (MW)", "No storage",
                         "+ BESS", r"+ gen. ($\le$500 h)"], rows, "llrrrrr"))

pf = pd.read_csv(DOCS / "module8b_plotf_thresholds.csv")
rows = [[f(r.cap_MVA, 0), f(r.PlotF_max_IT_none), f(r.PlotF_max_IT_battery), f(r.PlotF_max_IT_gens_500h)] for _, r in pf.iterrows()]
write("plotf", tabular(["Grid cap (MVA)", "No storage", "+ BESS", r"+ gen. ($\le$500 h)"], rows, "rrrr"))

# ---- Upstream (UKPN) -------------------------------------------------------------------------
up = pd.read_csv(DOCS / "module8d_upstream.csv")
rows = []
for (ph, u), g in up.groupby(["phase", "U"], sort=False):
    r0, r1 = g.iloc[0], g.iloc[-1]
    rows.append([f"P{ph}", esc(u), f(r0.peak_MW), f(r0.min_supply_with_battery_MW), f(r0["circuits_N-1_summer_MW"]),
                 r"\checkmark" if r0["fits_circuits_N-1"] else r"$\times$",
                 f"{r0.harlow_west_headroom_2030_31_summer_MW:.1f}--{r1.harlow_west_headroom_2030_31_summer_MW:.1f}",
                 {(True, True): r"\checkmark", (False, True): "conditional", (False, False): r"$\times$"}[
                     (bool(r0.fits_harlow_west_firm), bool(r1.fits_harlow_west_firm))]])
write("upstream", tabular(["Phase", "$U$", "Peak (MW)", "Min. supply w/ BESS (MW)", "Circuits N-1 (MW)", "Fits",
                           "Harlow W. headroom (MW)", "Fits"], rows, "llrrrcrc"))

sv = pd.read_csv(DOCS / "module8d_shape_validation.csv")
rows = [[esc(r.metric), f(r.model, 3), f(r.ukpn_fleet, 3)] for _, r in sv.iterrows()]
write("shapes", tabular(["Metric", "Model (P2 base)", "UKPN fleet"], rows, "lrr"))

# ---- Carbon -------------------------------------------------------------------------------------
cs = pd.read_csv(DOCS / "module8d_carbon_sweep.csv")
rows = [[f(r.carbon_price_GBP_t, 0), f(r.bess_MWh, 2), f(r.bess_MW_used, 2), f(r.emissions_tCO2, 0),
         f(r.tCO2_saved_vs_cost_case, 1), f(r.extra_money_GBPk, 1), f(r.abatement_GBP_per_t, 0)] for _, r in cs.iterrows()]
write("carbon", tabular([r"Carbon price (\pounds/t)", "BESS (MWh)", "BESS MW used", r"CO$_2$ (t/yr)",
                         r"Saved (t/yr)", r"Extra cost (\pounds k/yr)", r"\pounds/t abated"], rows, "rrrrrrr"))

# ---- Which gaps matter -------------------------------------------------------------------------------
gp = pd.read_csv(DOCS / "module8c_gaps.csv").sort_values(["best_rank", "rank_sum"])
def sw(x, d):
    return r"$\infty$\,(infeasible)" if x == float("inf") else f(x, d)
rows = [[esc(r.gap_group), sw(r.H1_extra_cost_GBPk_max_swing, 0), sw(r.H2_max_IT_MW_max_swing, 2),
         sw(r.H3_phase3_MVA_max_swing, 1), str(int(r.best_rank)) if r.best_rank < 99 else "--"] for _, r in gp.iterrows()]
write("gaps", tabular(["Gap group", r"H1 swing (\pounds k/yr)", "H2 swing (MW)", "H3 swing (MVA)", "Best rank"], rows, "lrrrc"))

# ---- Assumption register appendix ---------------------------------------------------------------------
reg = yaml.safe_load((ROOT / "config/assumptions.yaml").read_text())


def items(d):
    for k, v in d.items():
        if isinstance(v, dict) and "tag" in v:
            yield k, v
        elif isinstance(v, dict):
            yield from items(v)


def val(v):
    if "value" in v and not isinstance(v["value"], (dict, list)):
        return esc(v["value"])
    if all(k in v for k in ("low", "base", "high")) and not any(isinstance(v[k], (dict, list)) for k in ("low", "base", "high")):
        lo, b, hi = v["low"], v["base"], v["high"]
        return esc(b) if lo == b == hi else f"{esc(lo)} / {esc(b)} / {esc(hi)}"
    if "base" in v and not isinstance(v["base"], (dict, list)):
        return esc(v["base"])
    return r"\textit{structured; see repo}"


def src(v):
    s = str(v.get("source") or v.get("reason") or "")
    s = re.sub(r"https?://(www\.)?([^/\s]+)\S*", r"\2", s)       # keep the domain only; full URLs in the repo
    s = s if len(s) <= 90 else s[:87].rsplit(" ", 1)[0] + "..."
    return esc(s).replace("/", r"/\allowbreak{}").replace(r"\_", r"\_\allowbreak{}")


def unit(v):
    u = str(v.get("unit", ""))
    return " " + esc(u) if u and len(u) <= 14 else ""


rows = [[r"\texttt{" + esc(k).replace(r"\_", r"\_\allowbreak{}") + "}", v["tag"][:4] + ".", val(v).replace("/", r"/\allowbreak{}").replace(r"\_", r"\_\allowbreak{}") + unit(v), src(v)] for k, v in items(reg)]
R = ">{\\raggedright\\arraybackslash}"
body = (f"\\begin{{longtable}}{{{R}p{{0.27\\linewidth}}{R}p{{0.06\\linewidth}}{R}p{{0.24\\linewidth}}{R}p{{0.34\\linewidth}}}}\n"
        "\\caption{Assumption register (\\texttt{config/assumptions.yaml}). Tags: SOUR. = sourced, UNCO. = unconfirmed, "
        "ASSU. = assumed. Values are low / base / high where ranged; units are in the repository where too long to show. Sources are abbreviated to the domain; full links "
        "and reasons are in the repository.}\\label{tab:register}\\\\\n\\toprule\n"
        "Key & Tag & Value & Source / reason \\\\ \\midrule\n\\endfirsthead\n"
        "\\toprule Key & Tag & Value & Source / reason \\\\ \\midrule\n\\endhead\n"
        + "\n".join(" & ".join(r) + r" \\" for r in rows) + "\n\\bottomrule\n\\end{longtable}\n")
write("register", body)
tags = pd.Series([v["tag"] for _, v in items(reg)]).value_counts()
write("register_counts", f"{len(rows)} register items: {tags.get('SOURCED', 0)} SOURCED, "
      f"{tags.get('UNCONFIRMED', 0)} UNCONFIRMED and {tags.get('ASSUMED', 0)} ASSUMED")
