import numpy as np, pandas as pd
from kao.tornado import gaps_table, add_swings, INPUTS

def test_gap_ranking_infeasible_first_then_normalised_swing():
    base = {"H1_extra_cost_GBPk": 100.0, "H2_max_IT_MW": 30.0, "H3_phase3_MVA": 80.0}
    df = pd.DataFrame([
        {"input": "a", "gap_group": "G1", "H1_extra_cost_GBPk_swing": 50.0, "H2_max_IT_MW_swing": 0.0, "H3_phase3_MVA_swing": 0.0},
        {"input": "b", "gap_group": "G2", "H1_extra_cost_GBPk_swing": np.inf, "H2_max_IT_MW_swing": 1.0, "H3_phase3_MVA_swing": 0.0},
        {"input": "c", "gap_group": "G3", "H1_extra_cost_GBPk_swing": 0.0, "H2_max_IT_MW_swing": 0.0, "H3_phase3_MVA_swing": 40.0},
    ])
    g = gaps_table(df, base)
    assert g.gap_group.iloc[0] == "G2"                     # infeasible endpoint ranks first
    assert set(g.gap_group.iloc[1:]) == {"G1", "G3"}       # each is rank 1 on its own headline
    assert g.loc[g.gap_group == "G3", "H3_phase3_MVA_driver"].iloc[0] == "c"

def test_every_brief_tornado_input_present():
    labels = " ".join(l for l, _, _ in INPUTS).lower()
    for word in ("grid cap", "bess capex", "tariff", "discount", "utilisation", "cooling", "carbon", "degradation", "klon-04"):
        assert word in labels, word


def test_nan_endpoint_is_infinite_swing():
    df = pd.DataFrame([{"input": "x", "gap_group": "G",
                        **{f"{h}_{s}": v for h in ("H1_extra_cost_GBPk", "H2_max_IT_MW", "H3_phase3_MVA")
                           for s, v in (("low", np.nan), ("high", 0.0))}}])
    assert np.isinf(add_swings(df)["H1_extra_cost_GBPk_swing"].iloc[0])
