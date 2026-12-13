"""Step 4: write the Power BI kit to ./powerbi (CSV tables, DAX measures, theme).

The report itself is built by hand in Power BI Desktop, following powerbi/README.md.
"""
import shutil
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
DATA, RES, OUT = HERE / "data", HERE / "results", HERE / "powerbi"
OUT.mkdir(exist_ok=True)
NAMES = {"NYPD": "Police", "HPD": "Housing", "DOT": "Transportation", "DSNY": "Sanitation",
         "DEP": "Environmental Protection", "DPR": "Parks", "DOB": "Buildings", "DOHMH": "Health", "Other": "Other agencies"}

# Fact: one row per day, agency and request group
d = pd.read_csv(DATA / "daily_agency.csv")
d[["date", "agency", "request_group", "requests", "closed_valid", "within_1d", "within_3d", "within_7d",
   "within_30d", "no_close_time"]].to_csv(OUT / "fact_daily.csv", index=False)

pd.DataFrame({"agency": list(NAMES), "agency_name": list(NAMES.values()),
              "sort_order": range(1, len(NAMES) + 1)}).to_csv(OUT / "dim_agency.csv", index=False)

dates = pd.date_range("2017-01-01", "2022-05-31")
pd.DataFrame({"date": dates.strftime("%Y-%m-%d"), "year": dates.year, "month_start": dates.to_period("M").start_time.strftime("%Y-%m-%d"),
              "month_name": dates.strftime("%b %Y"), "month_number": dates.year * 100 + dates.month,
              "week_ending": (dates + pd.to_timedelta((6 - dates.dayofweek) % 7, unit="D")).strftime("%Y-%m-%d")}
             ).to_csv(OUT / "dim_date.csv", index=False)

b = pd.read_csv(RES / "backlog_monthly.csv")
b["month_start"] = b["month"] + "-01"
b[["agency", "month_start", "backlog", "aged_backlog", "open_1y_plus"]].to_csv(OUT / "backlog_monthly.csv", index=False)

w = pd.read_csv(RES / "warnings_weekly.csv")
w = w[w["week_ending"] >= "2018-01-01"]
w[["agency", "week_ending", "requests", "expected", "lower", "upper", "flag"]].round(0).to_csv(OUT / "alerts_weekly.csv", index=False)
e = pd.read_csv(RES / "warning_episodes.csv")
e["what_happened"] = e["what_happened"].fillna("Not checked")
e[["agency", "name", "start", "end", "weeks", "direction", "change", "driver", "driver_year_before", "driver_now",
   "what_happened"]].to_csv(OUT / "alert_episodes.csv", index=False)

h = pd.read_csv(DATA / "heat_daily.csv")
h = h[(h["date"] >= "2017-01-01") & (h["date"] <= "2021-10-31")]
h[["date", "temp_mean_c", "temp_min_c", "heat_requests", "within_3d"]].to_csv(OUT / "heat_daily.csv", index=False)
f = pd.read_csv(RES / "heat_forecast.csv")
f[["week_ending", "p10", "p50", "p90", "share_above_capacity"]].round(3).to_csv(OUT / "heat_forecast.csv", index=False)

shutil.copy(HERE.parent / "04-financial-performance" / "powerbi" / "theme.json", OUT / "theme.json")
print("Wrote", ", ".join(sorted(p.name for p in OUT.iterdir())))
print(f"Check values: requests {d['requests'].sum():,}; last 12 months "
      f"{d[d['date'] >= '2020-11-01']['requests'].sum():,}; alerts {len(e)}; forecast weekly sum {f['p50'].sum():,.0f}")
