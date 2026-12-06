"""Module 8c: tornado + which-gaps-matter.  python src/kao/run_module8c.py  (~6 min on 2 cores)"""
import warnings; warnings.filterwarnings("ignore")
import pandas as pd
from kao import tornado as t

if __name__ == "__main__":          # required: worker processes are spawned (fork deadlocks with pyarrow threads)
    base, df = t.run()
    df.to_csv("docs/module8c_tornado.csv", index=False)
    pd.Series(base).to_csv("docs/module8c_base.csv")
    g = t.gaps_table(df, base); g.to_csv("docs/module8c_gaps.csv", index=False)
    print(base)
    print(df[["input", "H1_extra_cost_GBPk_low", "H1_extra_cost_GBPk_high", "H2_max_IT_MW_low", "H2_max_IT_MW_high",
              "H3_phase3_MVA_low", "H3_phase3_MVA_high"]].round(2).to_string(index=False))
    print(g.round(2).to_string(index=False))
