"""Step 2: apply six attribution models and compare the credit each channel gets.

Rule-based models (use data/converter_touchpoints.csv, buyers only):
  first_touch     100% of the credit to the first visit
  last_touch      100% to the visit where the purchase happened
  linear          equal credit to every visit
  time_decay      visits closer to the purchase get more credit
                  (weight halves for every 7 days before the purchase)
  position_based  40% first visit, 40% last visit, 20% shared by the middle
                  (one visit: 100%; two visits: 50/50)

Data-driven model (uses data/paths.csv, buyers AND non-buyers):
  markov          Markov chain that remembers the last 4 steps of a journey.
                  A channel's credit is its "removal effect": how much the
                  overall purchase rate drops if that channel disappears
                  from every journey. (See the order check in __main__ for
                  why a memoryless first-order chain is not used.)

Output: results/attribution_by_model.csv  (credit in purchases and revenue)
"""
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
RESULTS = HERE / "results"
RESULTS.mkdir(exist_ok=True)

HALF_LIFE_DAYS = 7
MARKOV_ORDER = 4
MODELS = ["first_touch", "last_touch", "linear", "time_decay", "position_based", "markov"]


# ---------------------------------------------------------------------------
# Rule-based models
# ---------------------------------------------------------------------------
def position_weight(order: pd.Series, n: pd.Series) -> np.ndarray:
    w = np.where(order == 1, 0.4, np.where(order == n, 0.4, 0.2 / (n - 2).clip(lower=1)))
    w = np.where(n == 1, 1.0, w)
    w = np.where(n == 2, 0.5, w)
    return w


def rule_based(t: pd.DataFrame) -> pd.DataFrame:
    t = t.copy()
    t["first_touch"] = (t.touch_order == 1).astype(float)
    t["last_touch"] = (t.touch_order == t.n_touches).astype(float)
    t["linear"] = 1 / t.n_touches
    decay = 0.5 ** (t.days_before_purchase / HALF_LIFE_DAYS)
    t["time_decay"] = decay / decay.groupby(t.journey_id).transform("sum")
    t["position_based"] = position_weight(t.touch_order, t.n_touches)

    # Every journey must hand out exactly one purchase of credit per model
    sums = t.groupby("journey_id")[MODELS[:-1]].sum()
    assert np.allclose(sums.values, 1), "a model does not distribute exactly 100% per journey"

    journey_revenue = t.groupby("journey_id").revenue.transform("sum")
    rows = []
    for m in MODELS[:-1]:
        g = pd.DataFrame({"channel": t.channel, "purchases": t[m], "revenue": t[m] * journey_revenue})
        g = g.groupby("channel", as_index=False).sum()
        g["model"] = m
        rows.append(g)
    return pd.concat(rows)


# ---------------------------------------------------------------------------
# Markov chain model
# ---------------------------------------------------------------------------
def to_states(channels: list[str], order: int) -> list[tuple]:
    """A state is the last `order` channels seen, so the model remembers
    how the visitor got here (order 1 = only the current channel)."""
    return [tuple(channels[max(0, i - order + 1): i + 1]) for i in range(len(channels))]


def conversion_probability(p: pd.DataFrame, removed: str | None = None, order: int = 1) -> float:
    """Probability that a journey starting at START ends in a purchase.

    Built from every observed step between states. If `removed` is given, any
    step into a state that contains that channel leads to NULL (the journey
    ends without a purchase).
    """
    steps = {}
    for path, journeys, conversions in p[["path", "journeys", "conversions"]].itertuples(index=False):
        states = ["START"] + to_states(path.split(" > "), order)
        # Converted journeys end in CONV, the others in NULL
        for end, count in (("CONV", conversions), ("NULL", journeys - conversions)):
            if count == 0:
                continue
            seq = states + [end]
            for a, b in zip(seq[:-1], seq[1:]):
                steps[(a, b)] = steps.get((a, b), 0) + count

    transient = list({a for a, _ in steps} | ({b for _, b in steps} - {"CONV", "NULL"}))
    idx = {s: i for i, s in enumerate(transient)}
    n = len(transient)
    Q = np.zeros((n, n))   # transient -> transient
    R = np.zeros(n)        # transient -> CONV
    totals = np.zeros(n)
    for (a, b), c in steps.items():
        totals[idx[a]] += c
    for (a, b), c in steps.items():
        if removed is not None and isinstance(b, tuple) and removed in b:
            continue  # redirected to NULL
        if b == "CONV":
            R[idx[a]] += c / totals[idx[a]]
        elif b != "NULL":
            Q[idx[a], idx[b]] += c / totals[idx[a]]

    # Absorption probabilities: x = Q x + R  ->  (I - Q) x = R
    x = np.linalg.solve(np.eye(n) - Q, R)
    return float(x[idx["START"]])


def markov(p: pd.DataFrame, total_purchases: float, total_revenue: float, order: int = 1):
    base = conversion_probability(p, order=order)
    channels = sorted({c for path in p.path for c in path.split(" > ")})
    effect = {c: 1 - conversion_probability(p, removed=c, order=order) / base for c in channels}
    share = pd.Series(effect) / sum(effect.values())
    return pd.DataFrame({
        "channel": share.index,
        "purchases": share.values * total_purchases,
        "revenue": share.values * total_revenue,
        "model": "markov" if order == 1 else f"markov_{order}",
        "removal_effect": [effect[c] for c in share.index],
    }), base


# ---------------------------------------------------------------------------
if __name__ == "__main__":
    t = pd.read_csv(DATA / "converter_touchpoints.csv")
    p = pd.read_csv(DATA / "paths.csv")

    total_purchases = t.journey_id.nunique()
    total_revenue = t.revenue.sum()

    # Markov order check: a first-order chain has no memory and over-credits
    # high-traffic, low-intent channels (Social got credit for 173 purchases
    # while only 83 buyers ever came through it). Credit stabilises as the
    # chain remembers more steps; order 4 is the first that keeps every
    # sizeable channel below the number of buyers who actually touched it.
    touched = t.groupby("channel").journey_id.nunique()
    orders = {"buyers_who_touched": touched}
    for k in (1, 2, 3, 4):
        orders[f"order_{k}"] = markov(p, total_purchases, total_revenue, order=k)[0].set_index("channel").purchases
    pd.DataFrame(orders).round(1).to_csv(RESULTS / "markov_order_comparison.csv", index_label="channel")

    rb = rule_based(t)
    mk, base = markov(p, total_purchases, total_revenue, order=MARKOV_ORDER)
    mk["model"] = "markov"
    res = pd.concat([rb, mk], ignore_index=True)
    res["purchase_share"] = res.purchases / res.groupby("model").purchases.transform("sum")
    res["revenue_share"] = res.revenue / res.groupby("model").revenue.transform("sum")
    res.to_csv(RESULTS / "attribution_by_model.csv", index=False)

    print(f"Buyers: {total_purchases:,}   Revenue: ${total_revenue:,.0f}   "
          f"Overall purchase rate (Markov baseline): {base:.2%}\n")

    order = res[res.model == "last_touch"].sort_values("purchases", ascending=False).channel
    table = res.pivot(index="channel", columns="model", values="purchases").loc[order, MODELS]
    print("Purchases credited to each channel")
    print(table.round(0).astype(int).to_string())

    print("\nChange vs last-touch (purchases)")
    print(table.sub(table.last_touch, axis=0).round(0).astype(int).drop(columns="last_touch").to_string())

    print("\nMarkov removal effect (share of purchases lost if the channel disappeared)")
    print(mk.set_index("channel").removal_effect.loc[order].map("{:.1%}".format).to_string())
