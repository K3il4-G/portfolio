"""Step 2: what buyers' journeys look like, where visits break, and which
first-visit behaviors predict a later purchase.

Reads ./data, writes ./results. Only numpy + pandas.
"""
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
RES = HERE / "results"
RES.mkdir(exist_ok=True)
Z95 = 1.96
STEPS = ["Bounce", "Browse", "Product", "Cart", "Checkout"]


def wilson(k, n, z=Z95):
    """95% Wilson interval for a proportion k/n."""
    k, n = np.asarray(k, float), np.asarray(n, float)
    p = k / n
    d = 1 + z**2 / n
    c = (p + z**2 / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / d
    return c - h, c + h


# ---------------------------------------------------------------- journeys
def journeys():
    b = pd.read_csv(DATA / "buyer_journeys.csv")
    n = len(b)
    later = b[b.visits_to_purchase > 1]
    vis = (b.visits_to_purchase.clip(upper=6).map(lambda v: "6+" if v == 6 else str(v))
           .value_counts().reindex(["1", "2", "3", "4", "5", "6+"]))
    day_lbl = ["Same visit", "Within a day", "2-7 days", "8-30 days", "Over 30 days"]
    first = b.visits_to_purchase == 1
    # first-visit buyers are "Same visit"; returning buyers by days since first visit
    d = np.where(first, "Same visit",
                 pd.cut(b.days_to_purchase, [-0.01, 1, 7, 30, 1000],
                        labels=day_lbl[1:]).astype(str))
    days = pd.Series(d).value_counts().reindex(day_lbl)

    aov = b.groupby(np.where(first, "First visit", "Came back")).order_value.agg(
        ["count", "median", "mean"])
    # bootstrap CI for the difference in median order value
    rng = np.random.default_rng(7)
    a1 = b.order_value[first].to_numpy()
    a2 = b.order_value[~first].to_numpy()
    diffs = [np.median(rng.choice(a2, a2.size)) - np.median(rng.choice(a1, a1.size))
             for _ in range(2000)]

    summary = {
        "buyers": n,
        "first_visit_buyers": int(first.sum()),
        "returning_buyers": int((~first).sum()),
        "share_first_visit": first.mean(),
        "median_days_returning": later.days_to_purchase.median(),
        "p90_days_returning": later.days_to_purchase.quantile(0.9),
        "over_30_days": int((later.days_to_purchase > 30).sum()),
        "share_over_30_of_returning": (later.days_to_purchase > 30).mean(),
        "multi_channel_returning": (later.n_channels > 1).mean(),
        "organic_to_direct": int(((later.first_channel == "Organic Search")
                                  & (later.purchase_channel == "Direct")).sum()),
        "bought_direct_returning": (later.purchase_channel == "Direct").mean(),
        "carted_before_returning": later.carted_before.mean(),
        "us_share_buyers": b.is_us.mean(),
        "median_order_first": aov.loc["First visit", "median"],
        "median_order_returning": aov.loc["Came back", "median"],
        "median_order_diff_low": np.percentile(diffs, 2.5),
        "median_order_diff_high": np.percentile(diffs, 97.5),
    }
    first_step = (later.first_visit_step.map(dict(enumerate(STEPS)))
                  .value_counts().reindex(STEPS).fillna(0).astype(int))
    paths = (later.assign(path=later.first_channel + " → " + later.purchase_channel)
             .path.value_counts().head(8))
    return summary, vis, days, first_step, paths


# ------------------------------------------------------------------ funnel
FSTEPS = ["visits", "viewed_product", "added_to_cart", "checkout", "purchased"]


def funnel():
    f = pd.read_csv(DATA / "funnel.csv")
    tot = f[FSTEPS + ["revenue"]].sum()
    by_dev = f.groupby("device")[FSTEPS + ["revenue"]].sum().reindex(["desktop", "mobile", "tablet"])
    rows = []
    for dev, r in [("All", tot)] + list(by_dev.iterrows()):
        for a, b in zip(FSTEPS[:-1], FSTEPS[1:]):
            lo, hi = wilson(r[b], r[a])
            rows.append({"device": dev, "from": a, "to": b, "n_from": int(r[a]),
                         "n_to": int(r[b]), "rate": r[b] / r[a], "low": lo, "high": hi})
    steps = pd.DataFrame(rows)
    # what-if: mobile carts convert to orders at the desktop rate
    dk, mb = by_dev.loc["desktop"], by_dev.loc["mobile"]
    gap = {
        "mobile_carts": int(mb.added_to_cart),
        "mobile_cart_to_order": mb.purchased / mb.added_to_cart,
        "desktop_cart_to_order": dk.purchased / dk.added_to_cart,
        "mobile_orders": int(mb.purchased),
        "extra_orders_if_desktop_rate": mb.added_to_cart * (dk.purchased / dk.added_to_cart)
        - mb.purchased,
        "mobile_avg_order_value": mb.revenue / mb.purchased,
        "total_revenue": tot.revenue,
    }
    gap["extra_orders_if_desktop_rate"] = float(gap["extra_orders_if_desktop_rate"])
    gap["avg_order_value"] = gap["mobile_avg_order_value"]
    gap["extra_revenue"] = gap["extra_orders_if_desktop_rate"] * gap["avg_order_value"]
    return tot, by_dev, steps, gap


# ------------------------------------------------------------ first visits
def signals(fv):
    rows = []
    base = fv.buyers.sum() / fv.visitors.sum()
    groups = [("What they did", "step", STEPS),
              ("Country", "is_us", [True, False]),
              ("Device", "device", ["desktop", "tablet", "mobile"]),
              ("Used site search", "searched", [True, False]),
              ("Arrived from", "channel", None)]
    for label, col, order in groups:
        g = fv.groupby(col)[["visitors", "buyers"]].sum()
        if order is not None:
            g = g.reindex(order)
        else:
            g = g.sort_values("visitors", ascending=False)
        for k, r in g.iterrows():
            lo, hi = wilson(r.buyers, r.visitors)
            name = {True: "United States", False: "Other countries"}[k] if col == "is_us" else \
                   {True: "Yes", False: "No"}[k] if col == "searched" else str(k)
            rows.append({"group": label, "value": name, "visitors": int(r.visitors),
                         "buyers": int(r.buyers), "rate": r.buyers / r.visitors,
                         "low": lo, "high": hi, "vs_avg": r.buyers / r.visitors / base})
    return pd.DataFrame(rows), base


def design(fv, cols=None):
    X = pd.get_dummies(fv[["step", "pages", "device", "channel"]].astype(str))
    X = X.drop(columns=["step_Bounce", "pages_1", "device_desktop", "channel_Organic Search"])
    X["is_us"] = fv.is_us.astype(float)
    X["searched"] = fv.searched.astype(float)
    X = X.astype(float)
    if cols is not None:
        X = X.reindex(columns=cols, fill_value=0.0)
    X.insert(0, "intercept", 1.0)
    return X


def logit_fit(X, k, n, ridge=1.0, iters=50):
    """Grouped (binomial) logistic regression by Newton steps, light ridge
    penalty on everything but the intercept, so rare groups stay stable."""
    X = X.to_numpy()
    beta = np.zeros(X.shape[1])
    P = np.eye(X.shape[1]) * ridge
    P[0, 0] = 0
    for _ in range(iters):
        p = 1 / (1 + np.exp(-X @ beta))
        g = X.T @ (k - n * p) - P @ beta
        H = X.T @ (X * (n * p * (1 - p))[:, None]) + P
        step = np.linalg.solve(H, g)
        beta += step
        if np.abs(step).max() < 1e-8:
            break
    se = np.sqrt(np.diag(np.linalg.inv(H)))
    return beta, se


def auc(score, pos, neg):
    o = pd.DataFrame({"s": score, "p": pos, "n": neg}).groupby("s")[["p", "n"]].sum()
    o = o.sort_index()
    below = o.n.cumsum() - o.n
    return float((o.p * (below + 0.5 * o.n)).sum() / (o.p.sum() * o.n.sum()))


def gains(score, pos, tot):
    o = (pd.DataFrame({"s": score, "p": pos, "t": tot}).groupby("s")[["p", "t"]].sum()
         .sort_index(ascending=False))
    x = np.r_[0, o.t.cumsum() / o.t.sum()]
    y = np.r_[0, o.p.cumsum() / o.p.sum()]
    return x, y


def at(x, y, share):
    return float(np.interp(share, x, y))


def model(fv):
    tr, te = fv[fv.period == "train"].reset_index(drop=True), fv[fv.period == "test"].reset_index(drop=True)
    Xtr = design(tr)
    beta, se = logit_fit(Xtr, tr.buyers.to_numpy(), tr.visitors.to_numpy())
    Xte = design(te, cols=Xtr.columns[1:])
    p_te = 1 / (1 + np.exp(-Xte.to_numpy() @ beta))
    neg_te = te.visitors - te.buyers
    coef = pd.DataFrame({"feature": Xtr.columns, "coef": beta, "se": se,
                         "odds_ratio": np.exp(beta),
                         "or_low": np.exp(beta - Z95 * se), "or_high": np.exp(beta + Z95 * se)})

    # rule people would use without a model: "anyone who added to cart"
    rule = te.step.isin(["Cart", "Checkout"]).astype(float) * 2 + \
           te.step.eq("Product").astype(float)  # tie-break for the curve only
    xm, ym = gains(p_te, te.buyers, te.visitors)
    xr, yr = gains(rule, te.buyers, te.visitors)
    cart_share = te.visitors[te.step.isin(["Cart", "Checkout"])].sum() / te.visitors.sum()
    cart_capture = te.buyers[te.step.isin(["Cart", "Checkout"])].sum() / te.buyers.sum()

    # calibration: 10 groups of predicted probability (by visitor count)
    o = pd.DataFrame({"p": p_te, "k": te.buyers, "n": te.visitors}).sort_values("p")
    o["bin"] = np.minimum((o.n.cumsum() - o.n / 2) / o.n.sum() * 10, 9.999).astype(int)
    cal = o.groupby("bin").apply(lambda d: pd.Series({
        "visitors": d.n.sum(), "predicted": (d.p * d.n).sum() / d.n.sum(),
        "actual": d.k.sum() / d.n.sum()}), include_groups=False)

    perf = {
        "train_visitors": int(tr.visitors.sum()), "train_buyers": int(tr.buyers.sum()),
        "test_visitors": int(te.visitors.sum()), "test_buyers": int(te.buyers.sum()),
        "auc_model": auc(p_te, te.buyers, neg_te),
        "auc_cart_rule": auc(rule, te.buyers, neg_te),
        "cart_rule_share": cart_share, "cart_rule_capture": cart_capture,
        "model_capture_at_cart_share": at(xm, ym, cart_share),
        "model_capture_5": at(xm, ym, 0.05), "model_capture_10": at(xm, ym, 0.10),
        "model_capture_20": at(xm, ym, 0.20),
        "rule_capture_10": at(xr, yr, 0.10),
        "test_base_rate": te.buyers.sum() / te.visitors.sum(),
        "top5_rate": at(xm, ym, 0.05) * te.buyers.sum() / (0.05 * te.visitors.sum()),
    }
    # Uncertainty from the test sample: resample each group's visitors
    # (Poisson) and buyers (binomial), keep the trained scores fixed.
    rng = np.random.default_rng(11)
    boot = {"m5": [], "m10": [], "auc": [], "rule_at_cart": [], "model_at_cart": []}
    is_cart = te.step.isin(["Cart", "Checkout"]).to_numpy()
    for _ in range(1000):
        n = rng.poisson(te.visitors.to_numpy())
        k = rng.binomial(n, (te.buyers / te.visitors).to_numpy())
        x, y = gains(p_te, k, n)
        sh = n[is_cart].sum() / n.sum()
        boot["m5"].append(at(x, y, 0.05))
        boot["m10"].append(at(x, y, 0.10))
        boot["auc"].append(auc(p_te, k, n - k))
        boot["rule_at_cart"].append(k[is_cart].sum() / k.sum())
        boot["model_at_cart"].append(at(x, y, sh))
    for key, v in boot.items():
        perf[f"{key}_low"], perf[f"{key}_high"] = np.percentile(v, [2.5, 97.5])
    perf["gain_at_cart_low"], perf["gain_at_cart_high"] = np.percentile(
        np.array(boot["model_at_cart"]) - np.array(boot["rule_at_cart"]), [2.5, 97.5])

    curve = pd.DataFrame({"share": np.linspace(0, 1, 101)})
    curve["model"] = np.interp(curve.share, xm, ym)
    curve["cart_rule"] = np.interp(curve.share, xr, yr)
    return coef, perf, curve, cal


if __name__ == "__main__":
    js, vis, days, first_step, paths = journeys()
    print("== Journeys ==")
    for k, v in js.items():
        print(f"  {k:32s} {v:,.3f}" if isinstance(v, float) else f"  {k:32s} {v:,}")
    print(vis.to_string(), "\n", days.to_string(), "\n", first_step.to_string(), "\n", paths.to_string())

    tot, by_dev, steps, gap = funnel()
    print("\n== Funnel ==\n", tot.to_string(), "\n", by_dev.to_string())
    print(steps.round(4).to_string())
    print({k: round(v, 3) for k, v in gap.items()})

    fv = pd.read_csv(DATA / "first_visits.csv")
    sig, base = signals(fv)
    print(f"\n== Signals (base {base:.4%}) ==\n", sig.round(5).to_string())
    coef, perf, curve, cal = model(fv)
    print("\n== Model ==\n", coef.round(3).to_string())
    print({k: round(v, 4) for k, v in perf.items()})
    print(cal.round(5).to_string())

    pd.Series(js).to_csv(RES / "journey_summary.csv", header=["value"])
    pd.DataFrame({"visits": vis.index, "buyers": vis.values}).to_csv(RES / "visits_to_purchase.csv", index=False)
    pd.DataFrame({"timing": days.index, "buyers": days.values}).to_csv(RES / "time_to_purchase.csv", index=False)
    steps.to_csv(RES / "funnel_steps.csv", index=False)
    pd.Series(gap).to_csv(RES / "mobile_gap.csv", header=["value"])
    sig.to_csv(RES / "first_visit_signals.csv", index=False)
    coef.to_csv(RES / "model_coefficients.csv", index=False)
    pd.Series(perf).to_csv(RES / "model_performance.csv", header=["value"])
    curve.to_csv(RES / "gains_curve.csv", index=False)
    cal.to_csv(RES / "calibration.csv")
