"""Part 2, step 2: measure the awareness channels with every common method and
score each one against the simulation's known truth.

Methods
-------
Attribution (credit splits the opportunities that happened):
  lead_source      the channel of the visit that produced the lead (a B2B CRM default)
  last_touch       the last touch before the opportunity was created
  linear           equal credit to every touch
  markov_clicks    data-driven Markov chain (order 4, from Part 1) on clicks/visits
  markov_views     the same, but an ad impression in the 4 weeks before a visit
                   counts as a touch ("view-through")

Incrementality (estimates what would NOT have happened without the ads):
  holdout          randomized holdout test: exposed vs never-shown accounts
  mmm              marketing mix model: weekly opportunities regressed on
                   adstocked spend + trend + seasonality

Also: leading indicators, i.e. how fast each signal (visits vs opportunities)
shows the LinkedIn effect in the holdout test.

Outputs: results/*.csv
"""
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
RESULTS = HERE / "results"
RESULTS.mkdir(exist_ok=True)

# Reuse the Markov chain implementation from Part 1
_spec = importlib.util.spec_from_file_location(
    "part1", HERE.parent / "01-multitouch-attribution" / "attribution.py")
part1 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(part1)

AWARENESS = {"LinkedIn Ads": ("li", "LinkedIn view"), "Display": ("dp", "Display view")}
Z95 = 1.96


def collapse(seq):
    """Drop consecutive repeats: Email > Email > Email -> Email."""
    return [c for i, c in enumerate(seq) if i == 0 or c != seq[i - 1]]


def journeys(acc: pd.DataFrame, tch: pd.DataFrame, views: bool) -> pd.DataFrame:
    """One path per account: its touches up to the opportunity (or the end)."""
    t = tch.merge(acc[["account_id", "opp_week"]], on="account_id")
    t = t[(t.opp_week < 0) | (t.week <= t.opp_week)].sort_values(["account_id", "week"], kind="stable")
    paths = {}
    for aid, ch, li, dp in t[["account_id", "channel", "li_seen_4w", "dp_seen_4w"]].itertuples(index=False):
        seq = paths.setdefault(aid, [])
        if views:
            if li:
                seq.append("LinkedIn view")
            if dp:
                seq.append("Display view")
        seq.append(ch)
    if views:  # accounts that saw ads but never visited: a journey that went nowhere
        silent = acc[(acc.li_impressions + acc.dp_impressions > 0) & ~acc.account_id.isin(paths.keys())]
        for aid, li, dp in silent[["account_id", "li_impressions", "dp_impressions"]].itertuples(index=False):
            paths[aid] = (["LinkedIn view"] if li else []) + (["Display view"] if dp else [])
    conv = set(acc.loc[acc.opp_week >= 0, "account_id"])
    df = pd.DataFrame({"path": [" > ".join(collapse(s)) for s in paths.values()],
                       "conv": [a in conv for a in paths.keys()]})
    return df.groupby("path").agg(journeys=("conv", "size"), conversions=("conv", "sum")).reset_index()


def attribution(acc, tch) -> pd.DataFrame:
    opp = acc[acc.opp_week >= 0]
    n_opps = len(opp)
    t = tch.merge(opp[["account_id", "opp_week"]], on="account_id")
    t = t[t.week <= t.opp_week].sort_values(["account_id", "week"], kind="stable")
    rows = {
        "lead_source": opp.lead_channel.value_counts(),
        "last_touch": t.groupby("account_id").channel.last().value_counts(),
        "linear": (1 / t.groupby("account_id").channel.transform("size")).groupby(t.channel).sum(),
    }
    for name, views in (("markov_clicks", False), ("markov_views", True)):
        p = journeys(acc, tch, views)
        mk, _ = part1.markov(p, n_opps, 0.0, order=part1.MARKOV_ORDER)
        credit = mk.set_index("channel").purchases
        if views:  # a channel's credit = its clicks + its views
            for ch, (_, view) in AWARENESS.items():
                credit[ch] = credit.get(ch, 0) + credit.get(view, 0)
                credit = credit.drop(view, errors="ignore")
        rows[name] = credit
    out = pd.DataFrame(rows).fillna(0)
    assert np.allclose(out.sum(), n_opps), "every method must hand out exactly the opportunities that happened"
    return out


def holdout(acc: pd.DataFrame) -> pd.DataFrame:
    """Difference in opportunity rate and pipeline per account, exposed vs holdout,
    scaled to the exposed accounts. 95% CI from the normal approximation."""
    rows = []
    for ch, (key, _) in AWARENESS.items():
        hold = acc[f"{key}_holdout"]
        e, h = acc[~hold], acc[hold]
        ne, nh = len(e), len(h)
        re, rh = (e.opp_week >= 0).mean(), (h.opp_week >= 0).mean()
        se = np.sqrt(re * (1 - re) / ne + rh * (1 - rh) / nh)
        pe, ph = e.opp_amount.mean(), h.opp_amount.mean()
        se_p = np.sqrt(e.opp_amount.var() / ne + h.opp_amount.var() / nh)
        rows.append({
            "channel": ch, "exposed_accounts": ne, "holdout_accounts": nh,
            "opp_rate_exposed": re, "opp_rate_holdout": rh,
            "relative_lift": re / rh - 1,
            "incremental_opps": (re - rh) * ne,
            "opps_ci_low": (re - rh - Z95 * se) * ne, "opps_ci_high": (re - rh + Z95 * se) * ne,
            "incremental_pipeline": (pe - ph) * ne,
            "pipeline_ci_low": (pe - ph - Z95 * se_p) * ne, "pipeline_ci_high": (pe - ph + Z95 * se_p) * ne,
        })
    return pd.DataFrame(rows)


def adstock(x: np.ndarray, decay: float) -> np.ndarray:
    out = np.zeros_like(x, dtype=float)
    for i, v in enumerate(x):
        out[i] = v + (decay * out[i - 1] if i else 0)
    return out


def mmm(weekly: pd.DataFrame):
    """OLS of weekly opportunities on adstocked spend (per $1,000), linear trend
    and two yearly Fourier terms. Decay rates picked by grid search (lowest error)."""
    y = weekly.opps.to_numpy(float)
    t = weekly.week.to_numpy(float)
    base = np.column_stack([np.ones_like(t), t / 52] +
                           [f(2 * np.pi * k * t / 52) for k in (1, 2) for f in (np.sin, np.cos)])
    li, dp = weekly.li_spend.to_numpy() / 1000, weekly.dp_spend.to_numpy() / 1000
    grid = np.round(np.arange(0, 0.96, 0.05), 2)
    best = None
    for dl in grid:
        for dd in grid:
            X = np.column_stack([base, adstock(li, dl), adstock(dp, dd)])
            beta, *_ = np.linalg.lstsq(X, y, rcond=None)
            sse = ((y - X @ beta) ** 2).sum()
            if best is None or sse < best[0]:
                best = (sse, dl, dd, X, beta)
    sse, dl, dd, X, beta = best
    n, k = X.shape
    sigma2 = sse / (n - k)
    cov = sigma2 * np.linalg.inv(X.T @ X)
    rows = []
    for j, (ch, decay) in zip((k - 2, k - 1), (("LinkedIn Ads", dl), ("Display", dd))):
        total_x = X[:, j].sum()
        rows.append({"channel": ch, "decay": decay, "coef_per_1k": beta[j],
                     "incremental_opps": beta[j] * total_x,
                     "opps_ci_low": (beta[j] - Z95 * np.sqrt(cov[j, j])) * total_x,
                     "opps_ci_high": (beta[j] + Z95 * np.sqrt(cov[j, j])) * total_x})
    r2 = 1 - sse / ((y - y.mean()) ** 2).sum()
    fit = pd.DataFrame({"week": weekly.week, "actual": y, "fitted": X @ beta})
    return pd.DataFrame(rows), r2, fit


def leading_indicators(acc, tch, weekly):
    """Weekly organic visits per 1,000 accounts, LinkedIn-exposed vs holdout, and
    the first week from which each cumulative signal stays significant."""
    li_hold = acc.set_index("account_id").li_holdout
    n_e, n_h = (~li_hold).sum(), li_hold.sum()
    series = pd.DataFrame({
        "week": weekly.week, "week_start": weekly.week_start, "li_spend": weekly.li_spend,
        "visits_per_1k_exposed": weekly.visits_li_exposed / n_e * 1000,
        "visits_per_1k_holdout": weekly.visits_li_holdout / n_h * 1000,
    })

    organic = tch[~tch.channel.isin(["LinkedIn Ads", "Display", "Email", "Webinar"])]
    first_visit = organic.groupby("account_id").week.min()
    opp_week = acc.set_index("account_id").opp_week.replace(-1, np.nan)

    def first_significant(event_week: pd.Series) -> int | None:
        ev = event_week.reindex(acc.account_id)
        hold = li_hold.reindex(acc.account_id).to_numpy()
        zs = []
        for w in range(N_WEEKS):
            hit = (ev <= w).to_numpy()
            pe, ph = hit[~hold].mean(), hit[hold].mean()
            se = np.sqrt(pe * (1 - pe) / n_e + ph * (1 - ph) / n_h) or np.inf
            zs.append((pe - ph) / se)
        zs = np.array(zs)
        for w in range(N_WEEKS):
            if (zs[w:] > Z95).all():
                return w
        return None

    N_WEEKS = len(weekly)
    timing = {"visits": first_significant(first_visit), "opportunities": first_significant(opp_week)}
    return series, timing


if __name__ == "__main__":
    acc = pd.read_csv(DATA / "accounts.csv")
    tch = pd.read_csv(DATA / "touches.csv")
    weekly = pd.read_csv(DATA / "weekly.csv")
    truth = pd.read_csv(DATA / "truth.csv").set_index("channel")

    attr = attribution(acc, tch)
    attr.round(1).to_csv(RESULTS / "attribution_credit.csv", index_label="channel")
    ho = holdout(acc)
    ho.to_csv(RESULTS / "holdout_test.csv", index=False)
    mm, r2, fit = mmm(weekly)
    mm.to_csv(RESULTS / "mmm.csv", index=False)
    fit.to_csv(RESULTS / "mmm_fit.csv", index=False)
    series, timing = leading_indicators(acc, tch, weekly)
    series.to_csv(RESULTS / "leading_indicator_weekly.csv", index=False)

    # Scorecard: every method's estimate for the awareness channels vs the truth
    rows = []
    for ch in AWARENESS:
        r = {"channel": ch, "truth": truth.at[ch, "incremental_opps"]}
        for m in attr.columns:
            r[m] = attr.at[ch, m] if ch in attr.index else 0.0
        h = ho.set_index("channel").loc[ch]
        r.update(holdout=h.incremental_opps, holdout_low=h.opps_ci_low, holdout_high=h.opps_ci_high)
        mrow = mm.set_index("channel").loc[ch]
        r.update(mmm=mrow.incremental_opps, mmm_low=mrow.opps_ci_low, mmm_high=mrow.opps_ci_high)
        rows.append(r)
    score = pd.DataFrame(rows)
    score.round(1).to_csv(RESULTS / "scorecard.csv", index=False)

    pd.set_option("display.width", 200)
    print(f"Opportunities: {(acc.opp_week >= 0).sum():,}\n")
    print("ATTRIBUTION CREDIT (opportunities)\n", attr.round(0).astype(int).sort_values("last_touch", ascending=False).to_string())
    print("\nHOLDOUT TEST\n", ho.round(3).to_string(index=False))
    print(f"\nMMM (R2 = {r2:.2f})\n", mm.round(3).to_string(index=False))
    print("\nSCORECARD vs TRUTH\n", score.round(0).to_string(index=False))
    print("\nFirst week the LinkedIn effect is significant (and stays so):", timing)
