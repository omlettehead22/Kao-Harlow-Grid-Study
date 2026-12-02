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
