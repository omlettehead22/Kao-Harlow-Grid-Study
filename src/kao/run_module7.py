"""Module 7: Pyomo cross-check (LP) and generator unit-commitment MILP.  python src/kao/run_module7.py"""
import sys, warnings, time; warnings.filterwarnings("ignore")
import pandas as pd
sys.path.insert(0, "src/kao")
from run_module5 import phase2_loads
from kao.network import Case, solve as psolve
from kao import pyomo_check as pc

L = phase2_loads()["U=1.0, high PUE"]; CAP = 43.5 * 0.95
rows = []

def run(label, pypsa_case=None, time_limit=600, **kw):
    if pypsa_case is not None:
        t = time.time(); r = psolve(L, pypsa_case); tp = time.time() - t
    m = pc.build_lp(L, CAP, **kw)
    s = pc.summary(m, pc.solve(m, time_limit=time_limit))
    row = {"run": label, **{k: s.get(k) for k in ("objective", "bound", "termination", "seconds", "bess_MWh_nameplate",
                                                    "bess_MW_used", "gen_MWh", "gen_hours", "starts", "max_sets_on", "unserved_MWh")}}
    if pypsa_case is not None:
        row.update(pypsa_objective=r.cost_gbp_yr, pypsa_seconds=tp, pypsa_bess_MWh=r.bess_mwh_nameplate,
                   rel_diff=abs(s["objective"] - r.cost_gbp_yr) / r.cost_gbp_yr)
    rows.append(row); print({k: (round(v, 3) if isinstance(v, float) else v) for k, v in row.items()}, flush=True)

run("A  LP  battery only", Case(cap_mva=43.5), allow_bess=True)
run("B  LP  generators only", Case(cap_mva=43.5, allow_bess=False, gen_peak_shave=True), allow_bess=False, gens="lp")
run("C  LP  battery + generators", Case(cap_mva=43.5, gen_peak_shave=True), allow_bess=True, gens="lp")
run("B' MILP generators only", allow_bess=False, gens="milp")
run("C' MILP battery + generators", allow_bess=True, gens="milp")
pd.DataFrame(rows).to_csv("docs/module7_results.csv", index=False)
