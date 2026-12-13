"""Part 2, step 3: is any single result luck? Re-run the whole world with 20
different random seeds and measure each one with every method.

A good method is centred on the truth (unbiased) and its 95% range contains
the truth about 95% of the time. One run cannot show that; twenty can.

Output: results/replications.csv (one row per world x channel)
"""
from pathlib import Path

import numpy as np
import pandas as pd

import measure
import simulate as sim

RESULTS = Path(__file__).resolve().parent / "results"
N_WORLDS = 20


def one_world(seed: int) -> list[dict]:
    rng = np.random.default_rng(seed)
    acc = sim.make_accounts(rng)
    plan = sim.spend_plan(rng)
    actual, touches, weekly = sim.simulate(acc, plan, record=True, seed=seed)
    truth = {
        "LinkedIn Ads": (actual.opp_week >= 0).sum() - (sim.simulate(acc, plan, li_on=False, seed=seed).opp_week >= 0).sum(),
        "Display": (actual.opp_week >= 0).sum() - (sim.simulate(acc, plan, dp_on=False, seed=seed).opp_week >= 0).sum(),
    }
    accounts = acc.drop(columns=["size_idx", "reach_weight"]).merge(actual, on="account_id")
    weekly = plan.merge(weekly, on="week")

    attr = measure.attribution(accounts, touches)
    ho = measure.holdout(accounts).set_index("channel")
    mm, _, _ = measure.mmm(weekly)
    mm = mm.set_index("channel")
    rows = []
    for ch in measure.AWARENESS:
        rows.append({
            "seed": seed, "channel": ch, "truth": truth[ch],
            "spend": plan[f"{measure.AWARENESS[ch][0]}_spend"].sum(),
            **{m: attr.at[ch, m] if ch in attr.index else 0.0 for m in attr.columns},
            "holdout": ho.at[ch, "incremental_opps"],
            "holdout_low": ho.at[ch, "opps_ci_low"], "holdout_high": ho.at[ch, "opps_ci_high"],
            "mmm": mm.at[ch, "incremental_opps"],
            "mmm_low": mm.at[ch, "opps_ci_low"], "mmm_high": mm.at[ch, "opps_ci_high"],
        })
    return rows


if __name__ == "__main__":
    rows = []
    for i in range(N_WORLDS):
        seed = 1000 + i
        rows += one_world(seed)
        print(f"world {i + 1}/{N_WORLDS} done", flush=True)
    rep = pd.DataFrame(rows)
    rep.to_csv(RESULTS / "replications.csv", index=False)

    methods = ["lead_source", "last_touch", "linear", "markov_clicks", "markov_views", "holdout", "mmm"]
    for ch, g in rep.groupby("channel"):
        ratio = g[methods].div(g.truth, axis=0)
        print(f"\n{ch}: truth mean {g.truth.mean():.0f}")
        print("  estimate / truth (median, min-max):")
        for m in methods:
            print(f"   {m:14s} {ratio[m].median():5.2f}  ({ratio[m].min():.2f}-{ratio[m].max():.2f})")
        for m in ("holdout", "mmm"):
            cover = ((g[f"{m}_low"] <= g.truth) & (g.truth <= g[f"{m}_high"])).mean()
            sig = (g[f"{m}_low"] > 0).mean()
            print(f"   {m}: 95% range contains truth in {cover:.0%} of worlds; detects a positive effect in {sig:.0%}")
