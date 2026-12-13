"""Sixth look (local data): scorecard, backlog trend, heat vs temperature."""
from pathlib import Path

import numpy as np
import pandas as pd

D = Path(__file__).resolve().parent / "data"
pd.set_option("display.width", 220)
pd.set_option("display.max_columns", 30)

d = pd.read_csv(D / "daily_agency.csv", parse_dates=["date"])
d["month"] = d["date"].dt.to_period("M")
m = d.groupby(["agency", "month"])[["requests", "within_7d", "closed_valid", "no_close_time"]].sum()

# Scorecard: last 12 months vs the 12 before
cur = (d["date"] >= "2020-11-01")
prev = (d["date"] >= "2019-11-01") & (d["date"] < "2020-11-01")
base = (d["date"] >= "2018-11-01") & (d["date"] < "2019-11-01")
def card(mask):
    g = d[mask].groupby("agency")[["requests", "within_7d", "closed_valid"]].sum()
    g["on_time_7d"] = g["within_7d"] / g["requests"]
    g["valid_close"] = g["closed_valid"] / g["requests"]
    return g
s = card(cur).join(card(prev), rsuffix="_prev").join(card(base), rsuffix="_base")
print(s[["requests", "requests_prev", "requests_base", "on_time_7d", "on_time_7d_prev", "on_time_7d_base", "valid_close"]].round(3).sort_values("requests", ascending=False))

# Backlog at month end
oc = pd.read_csv(D / "open_close_months.csv", parse_dates=["open_month", "resolved_month"])
months = pd.period_range("2017-01", "2021-10", freq="M")
rows = []
for ag, g in oc.groupby("agency"):
    om = g["open_month"].dt.to_period("M")
    rm = g["resolved_month"].dt.to_period("M")
    for mo in months:
        opened = om <= mo
        still = rm.isna() | (rm > mo)
        aged = om <= mo - 1
        rows.append((ag, mo, g.loc[opened & still, "requests"].sum(), g.loc[aged & still, "requests"].sum()))
b = pd.DataFrame(rows, columns=["agency", "month", "backlog", "aged_backlog"])
pv = b.pivot(index="month", columns="agency", values="backlog")
print(pv.iloc[::6].to_string())
print(pv.iloc[-1])

# Heat vs temperature
h = pd.read_csv(D / "heat_daily.csv", parse_dates=["date"])
h = h[(h["date"] >= "2017-01-01") & (h["date"] <= "2021-10-31")]
h["season"] = np.where(h["date"].dt.month.isin([10, 11, 12, 1, 2, 3, 4, 5]), "heat season", "summer")
h["tbin"] = pd.cut(h["temp_mean_c"], [-20, -10, -5, 0, 5, 10, 15, 20, 25, 35])
print(h.groupby(["tbin"], observed=True)["heat_requests"].agg(["mean", "median", "count"]).round(0))
print(h.groupby(h["date"].dt.dayofweek)["heat_requests"].mean().round(0))
print(h.nlargest(10, "heat_requests")[["date", "heat_requests", "temp_mean_c", "temp_min_c", "p50_hours"]])
# Speed vs load: weekly
w = h.set_index("date").resample("W-SUN").agg({"heat_requests": "sum", "within_3d": "sum", "temp_mean_c": "mean"})
w["on_time_3d"] = w["within_3d"] / w["heat_requests"]
w = w[w["heat_requests"] > 3000]
print(np.corrcoef(w["heat_requests"], w["on_time_3d"]))
print(w.groupby(pd.qcut(w["heat_requests"], 5))["on_time_3d"].mean().round(3))
