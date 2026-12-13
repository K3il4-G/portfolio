"""Step 3: profitability, the reseller margin bridge, budget variances and
a 6-month forecast. Reads ./data, writes ./results. Only numpy + pandas."""
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
RES = HERE / "results"
RES.mkdir(exist_ok=True)


# ----------------------------------------------------------- profitability
def profitability():
    p = pd.read_csv(DATA / "profitability.csv")
    cols = ["sales", "product_cost", "gross_profit", "freight", "contribution"]
    by_channel = p.groupby("channel")[cols].sum()
    by_cy = p.groupby(["channel", "year"])[cols].sum()
    by_cat = p.groupby(["channel", "category"])[cols + ["sales_below_cost", "loss_on_below_cost_lines"]].sum()
    for d in (by_channel, by_cy, by_cat):
        d["gm_pct"] = d.gross_profit / d.sales
        d["cm_pct"] = d.contribution / d.sales
    tot = by_channel[cols].sum()
    summary = {
        "sales": tot.sales, "gross_profit": tot.gross_profit, "contribution": tot.contribution,
        "reseller_sales_share": by_channel.loc["Reseller", "sales"] / tot.sales,
        "reseller_contribution": by_channel.loc["Reseller", "contribution"],
        "online_contribution": by_channel.loc["Online", "contribution"],
        "reseller_below_cost_share": p[p.channel == "Reseller"].sales_below_cost.sum()
        / by_channel.loc["Reseller", "sales"],
        # profit handed over on lines sold below standard cost (break-even pricing would recover it)
        "reseller_loss_on_below_cost": p[p.channel == "Reseller"].loss_on_below_cost_lines.sum(),
    }
    return summary, by_channel, by_cy, by_cat


def bike_models():
    """Dealer price vs standard cost per reseller bike model (whole period)."""
    m = pd.read_csv(DATA / "reseller_models.csv")
    m = m[m.category == "Bikes"].groupby(["model", "subcategory"])[
        ["units", "sales", "product_cost", "gross_profit"]].sum().reset_index()
    m["price"] = m.sales / m.units
    m["cost"] = m.product_cost / m.units
    m["gm_pct"] = m.gross_profit / m.sales
    return m.sort_values("sales", ascending=False)


# ------------------------------------------------------------- whale curve
def whale():
    r = pd.read_csv(DATA / "reseller_profit.csv")
    n = len(r)
    pos = r[r.contribution > 0]
    peak_i = int(r.cumulative_contribution.idxmax())
    top = r.iloc[: peak_i + 1]
    stats = {
        "resellers": n,
        "profitable": len(pos),
        "losing": int((r.contribution <= 0).sum()),
        "peak_contribution": r.cumulative_contribution.max(),
        "peak_rank": peak_i + 1,
        "final_contribution": r.contribution.sum(),
        "loss_from_losers": r.contribution[r.contribution <= 0].sum(),
        "top20_count": int(round(n * 0.2)),
        "top20_contribution": r.contribution.iloc[: int(round(n * 0.2))].sum(),
        "touring_share_losers": (r.touring_share * r.sales)[r.contribution <= 0].sum()
        / r.sales[r.contribution <= 0].sum(),
        "touring_share_winners": (r.touring_share * r.sales)[r.contribution > 0].sum()
        / r.sales[r.contribution > 0].sum(),
        "bike_share_losers": (r.bike_share * r.sales)[r.contribution <= 0].sum()
        / r.sales[r.contribution <= 0].sum(),
        "bike_share_winners": (r.bike_share * r.sales)[r.contribution > 0].sum()
        / r.sales[r.contribution > 0].sum(),
        "sales_of_losers_share": r.sales[r.contribution <= 0].sum() / r.sales.sum(),
    }
    by_type = r.groupby("business_type")[["sales", "contribution"]].sum()
    by_type["n"] = r.groupby("business_type").size()
    by_type["profitable"] = r[r.contribution > 0].groupby("business_type").size()
    curve = r[["profit_rank", "reseller", "business_type", "sales", "contribution",
               "cumulative_contribution"]].copy()
    curve["share_of_resellers"] = np.arange(1, n + 1) / n
    return stats, by_type, curve


# ------------------------------------------------- price-volume-mix bridge
def bridge(y0=2012, y1=2013):
    """Reseller gross profit, Jan-Nov y0 -> Jan-Nov y1, by bike/product model.

    volume: total units change at y0's average profit per unit
    mix:    shift between models (at y0 profit per unit)
    price:  change in price per unit, on y1 units
    cost:   change in cost per unit, on y1 units
    new / discontinued: models sold in only one of the two years
    """
    m = pd.read_csv(DATA / "reseller_models.csv")
    a = m[m.year == y0].set_index("model")
    b = m[m.year == y1].set_index("model")
    both = a.index.intersection(b.index)
    a2, b2 = a.loc[both], b.loc[both]
    gpu0 = a2.gross_profit / a2.units
    p0, p1 = a2.sales / a2.units, b2.sales / b2.units
    c0, c1 = a2.product_cost / a2.units, b2.product_cost / b2.units
    Q0, Q1 = a2.units.sum(), b2.units.sum()
    avg_gpu0 = a2.gross_profit.sum() / Q0
    volume = (Q1 - Q0) * avg_gpu0
    mix = (Q1 * (b2.units / Q1 - a2.units / Q0) * gpu0).sum()
    price = (b2.units * (p1 - p0)).sum()
    cost = -(b2.units * (c1 - c0)).sum()
    new = b.loc[b.index.difference(a.index)].gross_profit.sum()
    gone = -a.loc[a.index.difference(b.index)].gross_profit.sum()
    start, end = a.gross_profit.sum(), b.gross_profit.sum()
    steps = pd.Series({"start": start, "volume": volume, "mix": mix, "price": price,
                       "cost": cost, "new_models": new, "discontinued": gone, "end": end})
    assert abs(start + steps[["volume", "mix", "price", "cost", "new_models", "discontinued"]].sum() - end) < 1
    # what drove mix: change in units share by subcategory
    sub = m[m.year.isin([y0, y1])].groupby(["subcategory", "year"]).units.sum().unstack()
    sub = sub.div(sub.sum()).fillna(0)
    det = pd.DataFrame({"units0": a2.units, "units1": b2.units, "price0": p0, "price1": p1,
                        "cost0": c0, "cost1": c1, "gpu0": gpu0,
                        "price_effect": b2.units * (p1 - p0), "cost_effect": -b2.units * (c1 - c0)})
    return steps, sub, det.sort_values("cost_effect")


# ------------------------------------------------------- budget vs actual
PL_ORDER = ["Net sales", "Cost of sales", "Gross margin", "Operating expenses", "Operating profit"]


def budget():
    b = pd.read_csv(DATA / "budget_vs_actual.csv")
    sgn = np.where(b.sign == "-", -1, 1)
    b["actual_s"], b["budget_s"] = b.actual * sgn, b.budget * sgn
    ns = b[b.pl_line == "Net Sales"][["actual_s", "budget_s"]].sum()
    cos = b[b.pl_line == "Total Cost of Sales"][["actual_s", "budget_s"]].sum()
    opx = b[b.pl_line == "Operating Expenses"][["actual_s", "budget_s"]].sum()
    pl = pd.DataFrame({
        "Net sales": ns, "Cost of sales": cos, "Gross margin": ns - cos,
        "Operating expenses": opx, "Operating profit": ns - cos - opx}).T
    pl.columns = ["actual", "budget"]
    pl["variance"] = pl.actual - pl.budget
    pl["variance_pct"] = pl.variance / pl.budget
    # favourable = helps profit
    pl["favourable"] = np.where(pl.index.isin(["Cost of sales", "Operating expenses"]),
                                pl.variance < 0, pl.variance > 0)
    groups = (b[b.pl_line == "Operating Expenses"].groupby("line_group")[["actual", "budget"]].sum()
              .assign(variance=lambda d: d.actual - d.budget,
                      variance_pct=lambda d: (d.actual - d.budget) / d.budget.replace(0, np.nan))
              .sort_values("variance", ascending=False))
    # profit bridge budget -> actual
    gm_rate_b = pl.loc["Gross margin", "budget"] / pl.loc["Net sales", "budget"]
    sales_vol = pl.loc["Net sales", "variance"] * gm_rate_b          # lost margin on lower sales
    margin_rate = pl.loc["Gross margin", "variance"] - sales_vol      # change in margin %
    opex = -pl.loc["Operating expenses", "variance"]
    br = pd.Series({"Budgeted operating profit": pl.loc["Operating profit", "budget"],
                    "Lower sales": sales_vol, "Margin rate": margin_rate,
                    "Operating expenses": opex,
                    "Actual operating profit": pl.loc["Operating profit", "actual"]})
    assert abs(br.iloc[0] + br.iloc[1:4].sum() - br.iloc[4]) < 1
    return pl.loc[PL_ORDER], groups, br


# ---------------------------------------------------------------- forecast
H = 6  # months ahead


def months(start, end):
    return pd.period_range(start, end, freq="M")


def series():
    m = pd.read_csv(DATA / "monthly.csv")
    m["period"] = pd.PeriodIndex(m.year_month.astype(str), freq="M")
    s = m.pivot_table(index="period", columns="channel", values="sales", aggfunc="sum")
    s = s.reindex(months("2011-01", "2013-11")).fillna(0.0)
    g = m.pivot_table(index="period", columns="channel", values="gross_profit", aggfunc="sum")
    g = g.reindex(s.index).fillna(0.0)
    return s, g


def f_seasonal_naive(y, h):
    return np.array([y[len(y) - 12 + (i % 12)] for i in range(h)])


def f_seasonal_growth(y, h):
    growth = y[-12:].sum() / y[-24:-12].sum()
    return f_seasonal_naive(y, h) * growth


def f_trend_season(y, h):
    """log(sales) = level + trend * t + month-of-year effect (least squares)."""
    n = len(y)
    t = np.arange(n)
    month = t % 12
    X = np.column_stack([np.ones(n), t] + [(month == k).astype(float) for k in range(1, 12)])
    beta, *_ = np.linalg.lstsq(X, np.log(np.maximum(y, 1.0)), rcond=None)
    tf = np.arange(n, n + h)
    Xf = np.column_stack([np.ones(h), tf] + [((tf % 12) == k).astype(float) for k in range(1, 12)])
    return np.exp(Xf @ beta)


def f_run_rate(y, h):
    """Average of the last 3 months, carried forward."""
    return np.repeat(y[-3:].mean(), h)


# Each method takes both channels' history (online, reseller) and returns the total
METHODS = {
    "Same month last year": lambda on, rs, h: f_seasonal_naive(on + rs, h),
    "Last year × recent growth": lambda on, rs, h: f_seasonal_growth(on + rs, h),
    "Trend + seasonality": lambda on, rs, h: f_trend_season(on + rs, h),
    "Recent run rate (3 months)": lambda on, rs, h: f_run_rate(on + rs, h),
    "By channel: online run rate + reseller last year × growth":
        lambda on, rs, h: f_run_rate(on, h) + f_seasonal_growth(rs, h),
}


def forecast():
    s, g = series()
    on, rs = s["Online"].to_numpy(), s["Reseller"].to_numpy()
    total = on + rs
    idx = s.index
    rows, mon = [], {}
    origins = list(range(23, len(total) - H))  # forecasts made at Dec 2012 ... May 2013
    for o in origins:
        for name, f in METHODS.items():
            pred = f(on[: o + 1], rs[: o + 1], H)
            act = total[o + 1: o + 1 + H]
            mon.setdefault(name, []).extend(pred / act - 1)
            rows.append({"origin": str(idx[o]), "method": name,
                         "pred_total": pred.sum(), "actual_total": act.sum(),
                         "pct_err_total": pred.sum() / act.sum() - 1,
                         "mape_monthly": np.mean(np.abs(pred / act - 1))})
    bt = pd.DataFrame(rows)
    score = bt.groupby("method").agg(mean_abs_err_total=("pct_err_total", lambda e: np.mean(np.abs(e))),
                                     bias=("pct_err_total", "mean"),
                                     worst=("pct_err_total", lambda e: e.iloc[int(np.argmax(np.abs(e.to_numpy())))]),
                                     mape_monthly=("mape_monthly", "mean")).sort_values("mean_abs_err_total")
    best = score.index[0]
    errs = bt[bt.method == best].pct_err_total.to_numpy()
    lo_q, hi_q = np.percentile(np.array(mon[best]), [10, 90])

    fut = months("2013-12", "2014-05")
    pred = METHODS[best](on, rs, H)
    # gross profit: forecast sales x each channel's recent gross margin, split by recent channel mix
    last6 = slice(len(idx) - 6, len(idx))
    gm_rate = g.iloc[last6].sum().sum() / s.iloc[last6].sum().sum()
    fc = pd.DataFrame({"period": fut.astype(str), "sales": pred,
                       # actual = point / (1 + error), so the band inverts the error quantiles
                       "low": pred / (1 + hi_q), "high": pred / (1 + lo_q),
                       "gross_profit": pred * gm_rate})
    hist = pd.DataFrame({"period": idx.astype(str), "online": s["Online"].to_numpy(),
                         "reseller": s["Reseller"].to_numpy(), "total": total,
                         "gross_profit": g.sum(axis=1).to_numpy()})
    info = {"method": best, "n_origins": len(origins),
            "total_6m": pred.sum(), "total_6m_low": pred.sum() / (1 + errs.max()),
            "total_6m_high": pred.sum() / (1 + errs.min()),
            "gp_6m": pred.sum() * gm_rate, "gm_rate_recent": gm_rate,
            "band_low_q": lo_q, "band_high_q": hi_q,
            "last12_sales": total[-12:].sum(), "prior12_sales": total[-24:-12].sum()}
    return hist, fc, bt, score, info


if __name__ == "__main__":
    pd.set_option("display.width", 200)
    summ, by_ch, by_cy, by_cat = profitability()
    print("== Profitability ==", {k: round(v, 3) for k, v in summ.items()})
    print(by_ch.round(3).to_string(), "\n", by_cy.round(3).to_string(), "\n", by_cat.round(3).to_string())
    bm = bike_models()
    print("\n== Bike models (reseller) ==\n", bm.round(3).to_string())
    ws, wt, wc = whale()
    print("\n== Whale ==", {k: round(v, 3) for k, v in ws.items()}, "\n", wt.round(0).to_string())
    steps, sub, det = bridge()
    print("\n== Bridge 2012->2013 (Jan-Nov) ==\n", steps.round(0).to_string(), "\n", sub.round(3).to_string())
    print(det.round(1).head(8).to_string())
    pl, grp, br = budget()
    print("\n== Budget vs actual ==\n", pl.round(3).to_string(), "\n", grp.round(3).to_string(), "\n", br.round(0).to_string())
    hist, fc, bt, score, info = forecast()
    print("\n== Forecast ==\n", score.round(3).to_string(), "\n", fc.round(0).to_string(), "\n",
          {k: (round(v, 3) if not isinstance(v, str) else v) for k, v in info.items()})
    print(bt[bt.method == info["method"]].round(3).to_string())

    pd.Series(summ).to_csv(RES / "summary.csv", header=["value"])
    by_cy.to_csv(RES / "profit_by_channel_year.csv")
    by_cat.to_csv(RES / "profit_by_channel_category.csv")
    bm.to_csv(RES / "reseller_bike_models.csv", index=False)
    pd.Series(ws).to_csv(RES / "reseller_whale_summary.csv", header=["value"])
    wc.to_csv(RES / "reseller_whale_curve.csv", index=False)
    steps.to_csv(RES / "margin_bridge_2012_2013.csv", header=["gross_profit"])
    pl.to_csv(RES / "budget_vs_actual_pl.csv")
    grp.to_csv(RES / "budget_vs_actual_opex.csv")
    score.to_csv(RES / "forecast_method_scores.csv")
    bt.to_csv(RES / "forecast_backtest.csv", index=False)
    fc.to_csv(RES / "forecast.csv", index=False)
