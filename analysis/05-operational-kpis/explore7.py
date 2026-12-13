"""Prototype: heat-request model from temperature, backtest on past winters, capacity threshold."""
from pathlib import Path

import numpy as np
import pandas as pd

D = Path(__file__).resolve().parent / "data"
pd.set_option("display.width", 220)

h = pd.read_csv(D / "heat_daily.csv", parse_dates=["date"])
h = h[(h["date"] >= "2017-01-01") & (h["date"] <= "2021-10-31")].copy()
h["heat_requests"] = h["heat_requests"].fillna(0)


def season_of(dt):
    # heat season label: Oct 2018 - Sep 2019 -> "2018-19"
    y = dt.dt.year - (dt.dt.month < 10)
    return y.astype(str) + "-" + ((y + 1) % 100).astype(str).str.zfill(2)


KNOTS = [-5, 0, 5, 10, 15, 20]


def features(df):
    t = df["temp_mean_c"].to_numpy()
    t2 = df["temp_mean_c"].rolling(3, min_periods=1).mean().to_numpy()  # last 3 days
    X = {"const": np.ones(len(df)), "t": t}
    for k in KNOTS:
        X[f"t_{k}"] = np.maximum(0, k - t)
    X["t3"] = t2
    X["heat_season"] = df["date"].dt.month.isin([10, 11, 12, 1, 2, 3, 4, 5]).astype(float).to_numpy()
    for dw in range(1, 7):
        X[f"dow{dw}"] = (df["date"].dt.dayofweek == dw).astype(float).to_numpy()
    for mo in [10, 11, 12, 1, 2, 3, 4, 5]:
        X[f"m{mo}"] = (df["date"].dt.month == mo).astype(float).to_numpy()
    X["holiday"] = df["date"].dt.strftime("%m-%d").isin(["12-25", "01-01", "11-26", "11-25", "11-24", "11-23", "11-22", "11-28", "11-27"]).astype(float).to_numpy()
    return pd.DataFrame(X)


def fit(df):
    X = features(df).to_numpy()
    y = np.log1p(df["heat_requests"].to_numpy())
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ beta
    smear = np.mean(np.expm1(resid + X @ beta) / np.expm1(X @ beta).clip(1))
    return beta, resid.std(), np.mean(np.exp(resid))


def predict(beta, smear, df):
    return np.exp(features(df).to_numpy() @ beta) * smear - 1


h["season"] = season_of(h["date"])
wx = pd.read_csv(D / "weather_history.csv", parse_dates=["date"])
wx["doy"] = (wx["date"] - pd.to_datetime((wx["date"].dt.year - (wx["date"].dt.month < 10)).astype(str) + "-10-01")).dt.days
norm = wx[wx["date"] < "2018-10-01"].groupby("doy")["temp_mean_c"].mean()

for target in ["2018-19", "2019-20", "2020-21"]:
    start = pd.Timestamp("20" + target[2:4] + "-10-01")
    end = start + pd.DateOffset(months=8) - pd.Timedelta(days=1)  # Oct-May
    train = h[h["date"] < start]
    test = h[(h["date"] >= start) & (h["date"] <= end)].copy()
    beta, sd, smear = fit(train)
    # level: model trained includes no season effect; scale by last season's actual/predicted ratio
    last = train[train["date"] >= start - pd.DateOffset(years=1)]
    ratio = last["heat_requests"].sum() / predict(beta, smear, last).sum()
    test["pred_actual_wx"] = predict(beta, smear, test) * ratio
    tn = test.copy()
    doy = (tn["date"] - start).dt.days
    nm = wx[wx["date"] < start].assign(doy=lambda x: x["doy"]).groupby("doy")["temp_mean_c"].mean()
    tn["temp_mean_c"] = doy.map(nm).to_numpy()
    test["pred_normal_wx"] = predict(beta, smear, tn) * ratio
    # baselines: same dates last season
    prev = h.set_index("date")["heat_requests"]
    test["same_day_last_year"] = (test["date"] - pd.DateOffset(years=1)).map(prev).to_numpy()
    wk = test.set_index("date").resample("W-SUN")[["heat_requests", "pred_actual_wx", "pred_normal_wx", "same_day_last_year"]].sum()
    wk = wk.iloc[1:-1]
    out = {c: (wk[c].sum() / wk["heat_requests"].sum() - 1, (abs(wk[c] - wk["heat_requests"]) / wk["heat_requests"]).mean())
           for c in ["pred_actual_wx", "pred_normal_wx", "same_day_last_year"]}
    print(target, "actual", int(wk["heat_requests"].sum()), "level ratio", round(ratio, 3))
    for k, (tot, mape) in out.items():
        print(f"   {k:20} season total err {tot:+.1%}  weekly MAPE {mape:.1%}")

# Capacity: weekly volume vs closed within 3 days, by season
w = h.set_index("date").resample("W-SUN").agg({"heat_requests": "sum", "within_3d": "sum", "within_1d": "sum", "season": "last"})
w = w[(w["heat_requests"] > 2000)]
w["on_time_3d"] = w["within_3d"] / w["heat_requests"]
w["bin"] = pd.cut(w["heat_requests"], [2000, 4000, 6000, 8000, 10000, 30000])
print(w.pivot_table(index="bin", columns="season", values="on_time_3d", aggfunc="mean", observed=True).round(2))
print(w.pivot_table(index="bin", columns="season", values="on_time_3d", aggfunc="count", observed=True))
