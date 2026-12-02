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
