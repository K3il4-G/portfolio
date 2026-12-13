"""Part 2, step 4: bundle the results for the website charts.

Writes assets/data/awareness-part2.js (window.AWARENESS_P2).
Run after simulate.py, measure.py and replicate.py.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

import measure

HERE = Path(__file__).resolve().parent
DATA, RESULTS = HERE / "data", HERE / "results"
OUT = HERE.parents[1] / "assets" / "data" / "awareness-part2.js"

CHANNELS = ["LinkedIn Ads", "Display"]
ATTR_METHODS = ["last_touch", "lead_source", "linear", "markov_clicks", "markov_views"]
METHODS = ATTR_METHODS + ["mmm", "holdout"]
Z80 = 0.84  # 80% power


def r(x, nd=0):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), nd)


def mmm_sensitivity(weekly: pd.DataFrame) -> list[dict]:
    """Best-fitting MMM for different caps on how long an ad's effect can last."""
    y = weekly.opps.to_numpy(float)
    t = weekly.week.to_numpy(float)
    base = np.column_stack([np.ones_like(t), t / 52] +
                           [f(2 * np.pi * k * t / 52) for k in (1, 2) for f in (np.sin, np.cos)])
    li, dp = weekly.li_spend.to_numpy() / 1000, weekly.dp_spend.to_numpy() / 1000
    rows = []
    for cap in (0.7, 0.8, 0.9, 0.95):
        grid = np.round(np.arange(0, cap + 1e-9, 0.05), 2)
        best = None
        for dl in grid:
            for dd in grid:
                X = np.column_stack([base, measure.adstock(li, dl), measure.adstock(dp, dd)])
                b, *_ = np.linalg.lstsq(X, y, rcond=None)
                sse = ((y - X @ b) ** 2).sum()
                if best is None or sse < best[0]:
                    best = (sse, dl, dd, X, b)
        sse, dl, dd, X, b = best
        rows.append({"cap": cap, "li_decay": dl, "dp_decay": dd,
                     "li": r(b[-2] * X[:, -2].sum()), "dp": r(b[-1] * X[:, -1].sum()),
                     "r2": r(1 - sse / ((y - y.mean()) ** 2).sum(), 2)})
    return rows


if __name__ == "__main__":
    acc = pd.read_csv(DATA / "accounts.csv")
    weekly = pd.read_csv(DATA / "weekly.csv")
    truth = pd.read_csv(DATA / "truth.csv").set_index("channel")
    attr = pd.read_csv(RESULTS / "attribution_credit.csv", index_col="channel")
    ho = pd.read_csv(RESULTS / "holdout_test.csv").set_index("channel")
    mm = pd.read_csv(RESULTS / "mmm.csv").set_index("channel")
    score = pd.read_csv(RESULTS / "scorecard.csv").set_index("channel")
    lead = pd.read_csv(RESULTS / "leading_indicator_weekly.csv")
    rep = pd.read_csv(RESULTS / "replications.csv")
    _, timing = measure.leading_indicators(acc, pd.read_csv(DATA / "touches.csv"), weekly)

    n_opps = int((acc.opp_week >= 0).sum())
    first_li_week = int(weekly.loc[weekly.li_spend > 0, "week"].min())

    # Smallest lift a 15% holdout can detect (95% confidence, 80% power)
    mde = {}
    for ch in CHANNELS:
        h = ho.loc[ch]
        p = h.opp_rate_holdout
        se = np.sqrt(p * (1 - p) * (1 / h.exposed_accounts + 1 / h.holdout_accounts))
        true_rate_diff = truth.at[ch, "incremental_opps"] / h.exposed_accounts
        mde[ch] = {"mde_pp": r((measure.Z95 + Z80) * se * 100, 2),
                   "mde_relative": r((measure.Z95 + Z80) * se / p, 3),
                   "true_lift_pp": r(true_rate_diff * 100, 2),
                   "true_lift_relative": r(true_rate_diff / p, 3)}

    channels = []
    for ch in CHANNELS:
        s = score.loc[ch]
        est = {m: {"value": r(s[m])} for m in METHODS}
        for m in ("holdout", "mmm"):
            est[m].update(low=r(s[f"{m}_low"]), high=r(s[f"{m}_high"]))
        channels.append({
            "name": ch,
            "spend": r(truth.at[ch, "spend"]),
            "truth": {"opps": r(truth.at[ch, "incremental_opps"]),
                      "pipeline": r(truth.at[ch, "incremental_pipeline"])},
            "estimates": est,
            "holdout": {k: r(ho.at[ch, k], 4) for k in
                        ["exposed_accounts", "holdout_accounts", "opp_rate_exposed", "opp_rate_holdout",
                         "relative_lift", "incremental_pipeline", "pipeline_ci_low", "pipeline_ci_high"]},
            "mmmDecay": r(mm.at[ch, "decay"], 2),
            "power": mde[ch],
        })

    # Replications: estimate / truth for each world
    replications = []
    for ch in CHANNELS:
        g = rep[rep.channel == ch]
        entry = {"name": ch, "truthMean": r(g.truth.mean()), "methods": {}}
        for m in METHODS:
            ratio = (g[m] / g.truth).to_numpy()
            entry["methods"][m] = {"ratios": [r(v, 3) for v in ratio],
                                   "median": r(np.median(ratio), 2)}
        for m in ("holdout", "mmm"):
            entry["methods"][m]["coverage"] = r(((g[f"{m}_low"] <= g.truth) & (g.truth <= g[f"{m}_high"])).mean(), 2)
            entry["methods"][m]["detected"] = r((g[f"{m}_low"] > 0).mean(), 2)
        replications.append(entry)

    order = attr.sort_values("last_touch", ascending=False).index
    payload = {
        "summary": {
            "accounts": int(len(acc)), "weeks": int(len(weekly)),
            "start": str(weekly.week_start.iloc[0])[:10], "end": str(weekly.week_start.iloc[-1])[:10],
            "opps": n_opps, "pipeline": r(acc.opp_amount.sum()),
            "leads": int((acc.lead_week >= 0).sum()),
            "worlds": int(rep.seed.nunique()),
            "firstLinkedInWeek": first_li_week,
            "weeksToSignal": {k: (None if v is None else v - first_li_week) for k, v in timing.items()},
        },
        "channels": channels,
        "attribution": [{"channel": c, **{m: r(attr.at[c, m]) for m in ATTR_METHODS}} for c in order],
        "weekly": [{"week": int(w.week), "start": str(w.week_start)[:10], "liSpend": r(w.li_spend),
                    "exposed": r(w.visits_per_1k_exposed, 2), "holdout": r(w.visits_per_1k_holdout, 2)}
                   for w in lead.itertuples()],
        "replications": replications,
        "mmmSensitivity": mmm_sensitivity(weekly),
    }
    OUT.write_text("// Generated by analysis/02-awareness-campaigns/export_web_data.py\n"
                   "window.AWARENESS_P2 = " + json.dumps(payload, separators=(",", ":")) + ";\n", encoding="utf-8")
    print(f"Wrote {OUT} ({OUT.stat().st_size / 1024:.1f} KB)")
    print(json.dumps(payload["summary"], indent=1))
    for c in channels:
        print(c["name"], "spend", c["spend"], "truth", c["truth"], "power", c["power"])
    for e in replications:
        print(e["name"], {m: (v["median"], v.get("coverage"), v.get("detected")) for m, v in e["methods"].items()})
    print(payload["mmmSensitivity"])
