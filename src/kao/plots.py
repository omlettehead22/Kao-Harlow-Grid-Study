"""Figures. Each function writes one PNG into docs/."""
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

DOCS = Path(__file__).resolve().parents[2] / "docs"


def weather_overview(w, summ, design_year, base_year=2025, out=DOCS / "fig_weather.png"):
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4))
    yrs = summ.index
    a.plot(yrs, summ["tdb_max"], "o-", color="#c0504d", label="Dry-bulb max")
    a.plot(yrs, summ["twb_max"], "s-", color="#1f6fb2", label="Wet-bulb max")
    a.plot(yrs, summ["twb_0p4pct"], "^--", color="#1f6fb2", alpha=.6, label="Wet-bulb 0.4% exceedance")
    a.axvline(design_year, color="grey", ls=":", lw=1)
    a.text(design_year, a.get_ylim()[1], f" design {design_year}", va="top", fontsize=8, color="grey")
    a.set(xlabel="Year", ylabel="°C", title="Stansted 2006–2025: annual extremes")
    a.legend(fontsize=8, frameon=False)
    a.set_xticks(list(yrs[::3]))
    for y, c in ((base_year, "#444"), (design_year, "#1f6fb2")):
        x = np.sort(w.loc[w.index.year == y, "twb"].to_numpy())[::-1]
        b.plot(np.arange(len(x)), x, color=c, label=f"{y}" + (" (base)" if y == base_year else " (design)"))
    b.set(xlabel="Hours per year exceeded", ylabel="Wet-bulb °C", title="Wet-bulb duration curve", xlim=(0, 1500), ylim=(12, 25))
    b.legend(fontsize=8, frameon=False)
    fig.text(0.01, 0.01, "Source: Meteostat (station 03683), NOAA ISD-Lite, DWD. CC BY-NC 4.0.", fontsize=7, color="grey")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(out, dpi=150); plt.close(fig)
    return out


def it_load_overview(profiles: dict, it_limit_mw: float, out=DOCS / "fig_it_load.png"):
    """profiles: {label: DataFrame from it_profile}; first entry is the base case."""
    base_label, base = next(iter(profiles.items()))
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4))
    wk = base.loc["2025-07-07":"2025-07-13 23:00"]
    a.stackplot(wk.index, wk["KLON01"], wk["KLON02"], wk["KLON03"],
                labels=["KLON-01", "KLON-02", "KLON-03"], colors=["#9dc3e6", "#5b9bd5", "#1f4e79"])
    a.axhline(it_limit_mw, color="#c0504d", ls="--", lw=1)
    a.text(wk.index[0], it_limit_mw + 0.3, f"IT limit {it_limit_mw:.1f} MW (43.5 MVA, pf 0.95, PUE 1.2)", fontsize=7, color="#c0504d")
    a.set(title=f"One July week, {base_label}", ylabel="IT power, MW", ylim=(0, 44))
    a.tick_params(axis="x", labelrotation=30, labelsize=7)
    a.legend(fontsize=7, frameon=True, loc="upper right", ncol=3)
    for (lab, df), c in zip(profiles.items(), ["#1f4e79", "#e69138", "#6aa84f", "#999999", "#c0504d"]):
        x = np.sort(df["total"].to_numpy())[::-1]
        b.plot(np.arange(len(x)), x, color=c, label=lab, lw=1.3)
    b.axhline(it_limit_mw, color="#c0504d", ls="--", lw=1)
    b.set(title="Phase 2 IT load duration curve", xlabel="Hours per year exceeded", ylabel="IT power, MW", ylim=(15, 42))
    b.legend(fontsize=7, frameon=False, loc="lower left")
    fig.text(0.01, 0.01, "Synthetic profiles from ASSUMED parameters (config/assumptions.yaml). Not measured Kao data.", fontsize=7, color="grey")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(out, dpi=150); plt.close(fig)
    return out


def cooling_overview(models: dict, weather_year, site_cases: dict, grid_mw: dict, out=DOCS / "fig_cooling.png"):
    """models: {label: CoolingModel}; site_cases: {label: site_power DataFrame}; grid_mw: {label: MW}."""
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4.2))
    twb = np.linspace(-5, 25, 301)
    for (lab, m), c in zip(models.items(), ["#6aa84f", "#1f4e79", "#c0504d"]):
        # wet mode assumed when the matching dry-bulb is above the dry limit; show the wet-mode branch
        from kao.cooling import iec_shape
        y = 1 + m.elec + m.k_iec * iec_shape(np.full_like(twb, 99.0), twb, m.t_dry, m.twb_on, m.twb_lim, m.r_iec)
        a.plot(twb, y, color=c, label=f"IEC hall PUE, {lab}")
        a.axhline(1 + m.elec + m.k_iec, color=c, lw=0.6, ls=":")
    base = list(models.values())[1]
    a.axvline(base.twb_lim, color="grey", ls="--", lw=1)
    a.text(base.twb_lim + 0.2, 1.27, f"wet-bulb limit {base.twb_lim:.1f} °C\n(24 °C supply)", fontsize=7, color="grey")
    a.axhline(1.2, color="black", lw=0.8); a.text(-5, 1.203, "Kao SLA 1.2", fontsize=7)
    a.set(xlabel="Outdoor wet-bulb, °C", ylabel="Hall PUE", title="Halls 1–2 PUE vs wet-bulb (dotted = dry mode)")
    a.legend(fontsize=7, frameon=False, loc="upper left")
    for (lab, df), c in zip(site_cases.items(), ["#1f4e79", "#e69138", "#c0504d", "#999999"]):
        x = np.sort(df[("campus", "total")].to_numpy())[::-1]
        b.plot(np.arange(len(x)), x, color=c, label=lab, lw=1.3)
    for (lab, mw), ls in zip(grid_mw.items(), ["-", "--", ":"]):
        b.axhline(mw, color="black", ls=ls, lw=0.9)
        b.text(8760, mw + 0.2, lab, fontsize=7, ha="right")
    b.set(title=f"Phase 2 site demand, weather {weather_year}", xlabel="Hours per year exceeded", ylabel="Site MW (IT + cooling + losses)", ylim=(25, 50))
    b.legend(fontsize=7, frameon=False, loc="upper right")
    fig.text(0.01, 0.01, "Curve shape from physics + Wei et al. 2024; level anchored to Excool (vendor) and Kao SLA. Not measured Kao data.", fontsize=7, color="grey")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(out, dpi=150); plt.close(fig)
    return out


def pareto_plot(p, out=DOCS / "fig_pareto.png"):
    import pandas as pd
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4))
    for (lab, g), c in zip(p.groupby("load"), ["#1f4e79", "#c0504d"]):
        f = g[g.feasible]
        a.plot(f["cap_MVA"], f["cost_GBPm_yr"], "o-", color=c, label=f"Phase 2, U=1.0, {lab}")
        inf = g[~g.feasible]
        if len(inf):
            a.axvspan(inf["cap_MVA"].min() - .25, inf["cap_MVA"].max() + .25, color=c, alpha=.08)
        b.semilogy(f["cap_MVA"], f["bess_MWh"].clip(lower=0.1), "o-", color=c, label=lab)
    a.axvline(43.5, color="grey", ls=":", lw=1); a.text(43.55, a.get_ylim()[1], " 43.5 MVA", va="top", fontsize=7, color="grey")
    a.set(xlabel="Grid cap, MVA", ylabel="Annualised cost, £m/yr", title="Grid cap vs annual cost (shaded = infeasible)")
    a.legend(fontsize=7, frameon=False)
    b.axvline(43.5, color="grey", ls=":", lw=1)
    b.set(xlabel="Grid cap, MVA", ylabel="Battery, MWh nameplate (log)", title="Battery the optimiser needs")
    b.legend(fontsize=7, frameon=False)
    fig.text(0.01, 0.01, "Cost = flat 22.25 p/kWh energy + annualised battery (£283/kWh base, 3% real, 20 yr). Generators emergency-only.", fontsize=7, color="grey")
    fig.tight_layout(rect=(0, 0.03, 1, 1)); fig.savefig(out, dpi=150); plt.close(fig); return out


def dispatch_week(res, site_mw, cap_mw, title, out):
    n = res.network
    g = n.generators_t.p
    s = n.storage_units_t.p.sum(axis=1) if len(n.storage_units) else 0 * g["grid"]
    soc = n.storage_units_t.state_of_charge.sum(axis=1) if len(n.storage_units) else 0 * g["grid"]
    dis = s.clip(lower=0)
    start = dis.rolling(168).sum().idxmax() - np.timedelta64(167, "h") if dis.sum() > 0 else g.index[0]
    sl = slice(start, start + np.timedelta64(167, "h"))
    fig, (a, b) = plt.subplots(2, 1, figsize=(11, 5), sharex=True, gridspec_kw={"height_ratios": [3, 1.3]})
    x = g.loc[sl].index
    a.plot(x, site_mw.to_numpy()[n.snapshots.get_indexer(x)], color="black", lw=1, label="Site demand")
    a.fill_between(x, 0, g.loc[sl, "grid"], color="#9dc3e6", label="Grid import")
    a.fill_between(x, g.loc[sl, "grid"], g.loc[sl, "grid"] + dis.loc[sl], color="#e69138", label="Battery discharge")
    if "gen_exist" in g:
        a.fill_between(x, g.loc[sl, "grid"] + dis.loc[sl], g.loc[sl, "grid"] + dis.loc[sl] + g.loc[sl, "gen_exist"], color="#c0504d", label="Generators")
    a.axhline(cap_mw, color="#c0504d", ls="--", lw=1, label=f"Grid cap {cap_mw:.1f} MW")
    a.set(ylabel="MW", title=title, ylim=(max(0, site_mw.min() - 5), site_mw.max() + 3)); a.legend(fontsize=7, frameon=False, ncol=5, loc="lower left")
    b.plot(x, soc.loc[sl], color="#e69138"); b.set(ylabel="Battery MWh")
    b.tick_params(axis="x", labelrotation=20, labelsize=7)
    fig.tight_layout(); fig.savefig(out, dpi=150); plt.close(fig); return out


def curtailment_figure(grid_df, res_b, res_g, site_mw, cap_mw, mask, out=DOCS / "fig_curtailment.png"):
    fig = plt.figure(figsize=(11, 4.2)); gs = fig.add_gridspec(1, 2, width_ratios=[1, 1.4])
    a = fig.add_subplot(gs[0]); b = fig.add_subplot(gs[1])
    pv = grid_df.pivot(index="X", columns="N", values="bess_MWh")
    im = a.imshow(np.log10(pv.to_numpy()), cmap="Oranges", aspect="auto")
    for i in range(pv.shape[0]):
        for j in range(pv.shape[1]):
            a.text(j, i, f"{pv.iat[i, j]:.0f}", ha="center", va="center", fontsize=8)
    a.set_xticks(range(pv.shape[1]), [str(c) for c in pv.columns]); a.set_yticks(range(pv.shape[0]), [f"{x:.0%}" for x in pv.index])
    a.set(xlabel="Event length N, h", ylabel="Import allowed X (share of cap)", title="Battery-only MWh to ride through")
    idx = np.flatnonzero(mask); sl = slice(max(0, idx[0] - 12), min(len(site_mw), idx[-1] + 13))
    x = site_mw.index[sl]
    b.plot(x, site_mw.iloc[sl], color="black", lw=1.2, label="Site demand")
    lim = cap_mw * np.where(mask, grid_df.attrs.get("X", 0.5), 1.0)
    b.step(x, lim[sl], where="mid", color="#c0504d", ls="--", label="Import limit")
    gb = res_b.network.storage_units_t.p.sum(axis=1).clip(lower=0).to_numpy()[sl]
    gg = res_g.network.generators_t.p["gen_exist"].to_numpy()[sl]
    b.fill_between(x, lim[sl], lim[sl] + gb, color="#e69138", alpha=.7, step="mid", label="Battery (battery-only option)")
    b.plot(x, lim[sl] + gg, color="#1f4e79", lw=1, ls=":", label="Generators (gens option)")
    b.set(ylabel="MW", title="Default event: 50% import for 4 h at the peak hour", ylim=(0, site_mw.max() * 1.15))
    b.legend(fontsize=7, frameon=False, loc="lower left"); b.tick_params(axis="x", labelrotation=20, labelsize=7)
    fig.tight_layout(); fig.savefig(out, dpi=150); plt.close(fig); return out


def delay_figure(df, summary, out=DOCS / "fig_cost_of_delay.png"):
    fig, a = plt.subplots(figsize=(8, 3.8)); a2 = a.twinx()
    a.bar(df["year"] - 0.2, df["wait_IT_forgone_MWh"] / 1e3, width=0.4, color="#9dc3e6", label="WAIT: IT forgone (GWh)")
    a2.bar(df["year"] + 0.2, df["bridge_cost_GBPk"].fillna(0), width=0.4, color="#e69138", label="BRIDGE: extra cost (£k)")
    a.set(xlabel="Year", ylabel="IT forgone, GWh", title=f"Firm 29 → 43.5 MVA after {summary['delay_yr']} yr: wait vs bridge "
          f"(break-even £{summary['break_even_GBP_per_IT_MWh']:.1f}/IT MWh)")
    a2.set_ylabel("Bridging cost, £k/yr")
    h1, l1 = a.get_legend_handles_labels(); h2, l2 = a2.get_legend_handles_labels()
    a.legend(h1 + h2, l1 + l2, fontsize=7, frameon=False, loc="upper right")
    fig.text(0.01, 0.01, "Bridge = non-firm 43.5 MVA; standby generators cover N-1 events (4 x 12 h/yr, ASSUMED).", fontsize=7, color="grey")
    fig.tight_layout(rect=(0, 0.03, 1, 1)); fig.savefig(out, dpi=150); plt.close(fig); return out


def milp_figure(df, no_cap_cost, out=DOCS / "fig_milp.png"):
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4))
    labs = [r[2:].strip() for r in df["run"]]
    kinds = ["MILP" if "MILP" in r else "LP" for r in df["run"]]
    feas = df["unserved_MWh"].fillna(0) < 1e-3
    extra = (df["objective"] - no_cap_cost) / 1e6
    cols = ["#c0504d" if not f else ("#1f4e79" if k == "MILP" else "#9dc3e6") for f, k in zip(feas, kinds)]
    y = np.arange(len(df))[::-1]
    a.barh(y, np.where(feas, extra, 0), color=cols)
    for yi, f, e, k, sec in zip(y, feas, extra, kinds, df["seconds"]):
        a.text(0.05 if not f else e + 0.05, yi, ("INFEASIBLE (unserved load)" if not f else f"£{e:.2f}m") + f"  [{k}, {sec:.0f} s]",
               va="center", fontsize=7)
    a.set_yticks(y, [f"{r[:2].strip()}  {l}" for r, l in zip(df["run"], labs)], fontsize=8)
    a.set(xlabel="Extra annual cost vs no grid cap, £m/yr", title="Phase 2, U=1.0, high PUE, 43.5 MVA", xlim=(0, 4.2))
    gh = df["gen_hours"].fillna(0)
    b.barh(y, gh, color=["#c0504d" if h > 500 else "#6aa84f" for h in gh])
    b.axvline(500, color="black", ls="--", lw=1); b.text(505, y.max() + 0.3, "permit 500 h/yr (site-wide basis)", fontsize=7)
    b.set_yticks(y, [r[:2].strip() for r in df["run"]]); b.set(xlabel="Generator running hours", title="LP energy proxy vs true running hours")
    fig.text(0.01, 0.01, "Generators = counterfactual peak-shaving (needs permit variation). MILP: 30% min load, start cost, datasheet fuel lines, integer sets.", fontsize=7, color="grey")
    fig.tight_layout(rect=(0, 0.03, 1, 1)); fig.savefig(out, dpi=150); plt.close(fig); return out


def swing_figure(trace, cap_mw, table, hourly_mwh, c_rates=(1.0, 0.5), out=DOCS / "fig_ai_swing.png"):
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4))
    x = trace.index.to_numpy(); sl = (x >= 1770) & (x < 1900)
    a.step(x[sl], trace.to_numpy()[sl], where="post", color="black", lw=0.8, label="Site power, 0.25 s steps")
    a.axhline(cap_mw, color="#c0504d", ls="--", lw=1, label=f"Grid cap {cap_mw:.1f} MW")
    a.fill_between(x[sl], cap_mw, trace.to_numpy()[sl], where=trace.to_numpy()[sl] > cap_mw, color="#e69138", label="Battery must discharge")
    a.set(xlabel="Seconds into peak hour", ylabel="MW", title="Peak hour at 0.25 s: 12% site-level swing + training restart")
    a.legend(fontsize=7, frameon=False, loc="lower left")
    b.plot(table["site_level_swing_pct"], table["bess_MW_needed"], "o-", color="#1f4e79", label="Battery MW needed (sub-second)")
    b.axhline(table["hourly_model_bess_MW"].iloc[0], color="grey", ls=":", label="Hourly model's peak discharge")
    for c, ls in zip(c_rates, ["--", "-."]):
        b.axhline(hourly_mwh * c, color="#e69138", ls=ls, label=f"Hourly-sized {hourly_mwh:.2f} MWh battery at {c:g}C")
    b.axvspan(10, 15, color="#c0504d", alpha=.08); b.text(12.5, b.get_ylim()[1] * .95, "published\n10–15%", ha="center", va="top", fontsize=7)
    b.set(xlabel="Swing, % of site load (peak to trough)", ylabel="MW", title="Phase 2, U=1.0, 43.5 MVA: power, not energy")
    b.legend(fontsize=7, frameon=False, loc="upper left")
    fig.text(0.01, 0.01, "Swings: square wave, 2.5 s period, symmetric about the hourly mean, all training in phase (ASSUMED). Cap enforced instantaneously (ASSUMED).", fontsize=7, color="grey")
    fig.tight_layout(rect=(0, 0.03, 1, 1)); fig.savefig(out, dpi=150); plt.close(fig); return out


def phase34_figure(t3, sweep, thresholds, bcurve, out=DOCS / "fig_phase34.png"):
    fig, (a, b, c) = plt.subplots(1, 3, figsize=(14, 4.2), gridspec_kw={"width_ratios": [1.1, 1.3, 1]})
    d = t3[t3.U == 0.9]
    cools = ["air", "hybrid", "mostly_liquid"]; cases = ["low", "base", "high"]
    xs = np.arange(len(cools)); wdt = 0.26
    for j, (pc, col) in enumerate(zip(cases, ["#9dc3e6", "#1f4e79", "#c0504d"])):
        v = [d[(d.KLON04_cooling == k) & (d.PUE_case == pc)]["MVA_no_storage"].iloc[0] for k in cools]
        vb = [d[(d.KLON04_cooling == k) & (d.PUE_case == pc)]["MVA_with_battery"].iloc[0] for k in cools]
        a.bar(xs + (j - 1) * wdt, v, wdt, color=col, label=f"{pc} cooling case")
        a.scatter(xs + (j - 1) * wdt, vb, color="white", edgecolor="black", zorder=3, s=18, label="with battery (min)" if j == 0 else None)
    a.axhline(43.5, color="black", ls="--", lw=1); a.text(-0.45, 44.5, "dated 43.5 MVA", fontsize=7)
    a.set_xticks(xs, ["air", "hybrid", "mostly liquid"]); a.set(ylabel="Grid MVA needed", title="Phase 3 (71.2 MW IT, U=0.90) by KLON-04 cooling", ylim=(0, 100))
    a.legend(fontsize=7, frameon=False, loc="lower right")
    for col_, lab, ls in (("MVA_no_storage", "no storage", "-"), ("MVA_with_battery", "battery (min)", "--"), ("MVA_with_gens_500h", "generators ≤500 h", ":")):
        b.plot(sweep["PlotF_added_IT_MW"], sweep[col_], ls, color="#1f4e79", label=lab)
    for _, r in thresholds.iterrows():
        b.axhline(r["cap_MVA"], color="grey", lw=0.5)
        b.text(80, r["cap_MVA"] + 0.8, f"{r['cap_MVA']:.0f} MVA: +{r['PlotF_max_IT_none']:.0f} / +{r['PlotF_max_IT_battery']:.0f} / +{r['PlotF_max_IT_gens_500h']:.0f} MW", fontsize=6.5, ha="right")
    b.set(xlabel="Plot F IT added on top of Phase 3, MW", ylabel="Grid MVA needed", title="Plot F sweep (hybrid, base cooling, U=0.90)")
    b.legend(fontsize=7, frameon=False, loc="upper left")
    c.semilogy(bcurve["PlotF_added_IT_MW"], bcurve["bess_MWh"].clip(lower=0.1), "o-", color="#e69138")
    c.set(xlabel="Plot F IT added, MW", ylabel="Battery MWh (log)", title="Battery needed at a fixed 80 MVA")
    c.axvline(thresholds[thresholds.cap_MVA == 80]["PlotF_max_IT_battery"].iloc[0], color="#c0504d", ls="--", lw=1)
    c.text(6.9, 0.15, "feasibility\nedge", fontsize=7, color="#c0504d", ha="right")
    fig.text(0.01, 0.01, "Caps above 43.5 MVA are hypothetical upgrade levels (no published campus supply). Generators: existing 60.4 MWe, counterfactual peak-shaving, real running hours.", fontsize=7, color="grey")
    fig.tight_layout(rect=(0, 0.03, 1, 1)); fig.savefig(out, dpi=150); plt.close(fig); return out


def tornado_figure(df, base, top=14, out=DOCS / "fig_tornado.png"):
    heads = [("H1_extra_cost_GBPk", "H1  Phase 2 at nameplate:\nextra £k/yr to stay under 43.5 MVA"),
             ("H2_max_IT_MW", "H2  Max IT at 43.5 MVA, no storage (MW)\n(hypothesis: 34.4 MW)"),
             ("H3_phase3_MVA", "H3  Phase 3 grid MVA needed, no storage")]
    fig, axes = plt.subplots(1, 3, figsize=(16, 6.2))
    for ax, (h, title) in zip(axes, heads):
        b0 = base[h]
        d = df.copy(); d["sw"] = d[f"{h}_swing"]
        d = d[d["sw"] > 1e-6].sort_values("sw", ascending=True).tail(top)
        y = np.arange(len(d))
        for yi, (_, r) in zip(y, d.iterrows()):
            lo, hi = r[f"{h}_low"], r[f"{h}_high"]
            for v, c in ((lo, "#9dc3e6"), (hi, "#c0504d")):
                if np.isnan(v):
                    ax.text(b0, yi, ("  infeasible at " + ("low" if v is lo else "high") + " ▶"), va="center", fontsize=7, color="#c0504d")
                else:
                    ax.barh(yi, v - b0, left=b0, color=c, height=0.7)
        ax.axvline(b0, color="black", lw=1)
        ax.set_yticks(y, d["input"], fontsize=7)
        ax.set_title(title, fontsize=9)
        ax.tick_params(axis="x", labelsize=7)
    from matplotlib.patches import Patch
    axes[0].legend(handles=[Patch(color="#9dc3e6", label="input at low"), Patch(color="#c0504d", label="input at high")],
                   fontsize=7, frameon=False, loc="lower right")
    fig.text(0.01, 0.01, "One input at a time, others at base. Ranges from config/assumptions.yaml. Zero-effect inputs omitted (listed in the gaps table).", fontsize=7, color="grey")
    fig.tight_layout(rect=(0, 0.03, 1, 1)); fig.savefig(out, dpi=150); plt.close(fig); return out
