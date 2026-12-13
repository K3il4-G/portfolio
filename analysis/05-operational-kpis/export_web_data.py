"""Step 3: write assets/data/ops.js (window.OPS) for the project page charts."""
import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
RES, DATA = HERE / "results", HERE / "data"
OUT = HERE.parents[1] / "assets" / "data" / "ops.js"


def r(x, n=0):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return None
    return round(float(x), n) if n else int(round(float(x)))


sc = pd.read_csv(RES / "scorecard.csv")
scorecard = [{
    "agency": a.agency, "name": a.name, "requests": r(a.requests), "requestsPrev": r(a.requests_prev),
    "onTime": r(a.on_time_7d, 4), "onTimePrev": r(a.on_time_7d_prev, 4), "medianHours": r(a.median_hours, 2),
    "validClose": r(a.valid_close, 4), "backlog": r(a.backlog), "backlogPrev": r(a.backlog_prev),
    "openYearPlus": None,
} for a in sc.itertuples()]

bl = pd.read_csv(RES / "backlog_monthly.csv")
oy = bl[bl["month"] == "2021-10"].set_index("agency")["open_1y_plus"]
for row in scorecard:
    row["openYearPlus"] = r(oy[row["agency"]])
bl = bl[bl["month"] >= "2018-01"]
backlog = {"months": sorted(bl["month"].unique().tolist()),
           "series": {a: g.sort_values("month")["backlog"].astype(int).tolist() for a, g in bl.groupby("agency")}}

ww = pd.read_csv(RES / "warnings_weekly.csv", parse_dates=["week_ending"])
ww = ww[ww["week_ending"] >= "2018-01-01"]
weeks = sorted(ww["week_ending"].dt.strftime("%Y-%m-%d").unique().tolist())
warn = {}
for a, g in ww.groupby("agency"):
    g = g.set_index(g["week_ending"].dt.strftime("%Y-%m-%d")).reindex(weeks)
    warn[a] = {"actual": [r(v) for v in g["requests"]], "expected": [r(v) for v in g["expected"]],
               "lower": [r(v) for v in g["lower"]], "upper": [r(v) for v in g["upper"]],
               "flag": [bool(v) if v == v else False for v in g["flag"]]}

ep = pd.read_csv(RES / "warning_episodes.csv", parse_dates=["start", "end"])
episodes = [{
    "agency": e.agency, "name": e.name,
    "start": (e.start - pd.Timedelta(days=6)).strftime("%Y-%m-%d"), "end": e.end.strftime("%Y-%m-%d"),
    "weeks": int(e.weeks), "direction": e.direction, "change": r(e.change, 3),
    "driver": e.driver, "before": int(e.driver_year_before), "now": int(e.driver_now),
    "what": e.what_happened if isinstance(e.what_happened, str) else "",
} for e in ep.itertuples()]

hd = pd.read_csv(DATA / "heat_daily.csv", parse_dates=["date"])
hd = hd[(hd["date"] >= "2017-01-01") & (hd["date"] <= "2021-10-31") & ~hd["date"].between("2019-07-01", "2019-08-04")]
heat_points = [[d.strftime("%Y-%m-%d"), r(t, 1), r(n)] for d, t, n in zip(hd["date"], hd["temp_mean_c"], hd["heat_requests"].fillna(0))]
tb = pd.read_csv(RES / "heat_by_temperature.csv")

cap = pd.read_csv(RES / "heat_capacity.csv")
capacity = [{"season": c.season, "below": r(c.below, 4), "above": r(c.above, 4),
             "weeksBelow": int(c.weeks_below), "weeksAbove": int(c.weeks_above)} for c in cap.itertuples()]

bt = pd.read_csv(RES / "heat_backtest.csv")
rc = pd.read_csv(RES / "heat_range_check.csv")
backtest = [{"season": b.season, "method": b.method, "totalError": r(b.season_total_error, 4),
             "weeklyError": r(b.weekly_error, 4), "peaksCaught": r(b.peak_weeks_caught), "peaksActual": r(b.peak_weeks_actual)}
            for b in bt.itertuples()]
range_check = [{"season": c.season, "weeks": int(c.weeks), "insideWeather": r(c.inside_weather_only_range, 4),
                "insideFull": r(c.inside_full_range, 4), "peaksActual": int(c.peak_weeks_actual),
                "peaksPlanned": r(c.peak_weeks_planned_p50), "peaksP10": r(c.peak_weeks_planned_p10),
                "peaksP90": r(c.peak_weeks_planned_p90)} for c in rc.itertuples()]

fc = pd.read_csv(RES / "heat_forecast.csv", parse_dates=["week_ending"])
hw = pd.read_csv(RES / "heat_weekly.csv", parse_dates=["week_ending"]).set_index("week_ending")["heat_requests"]
last = [r(hw.get(d - pd.Timedelta(weeks=52))) for d in fc["week_ending"]]   # same week a year earlier
forecast = {"weeks": fc["week_ending"].dt.strftime("%Y-%m-%d").tolist(),
            "p10": [r(v) for v in fc["p10"]], "p50": [r(v) for v in fc["p50"]], "p90": [r(v) for v in fc["p90"]],
            "shareAbove": [r(v, 3) for v in fc["share_above_capacity"]], "lastYear": last}
summary = pd.read_csv(RES / "heat_forecast_summary.csv", index_col=0)["value"].to_dict()

tot = pd.read_csv(DATA / "daily_agency.csv", parse_dates=["date"])
cur = tot[tot["date"] >= "2020-11-01"]
prev = tot[tot["date"].between("2019-11-01", "2020-10-31")]
facts = {
    "requests": int(tot["requests"].sum()),
    "requestsCur": int(cur["requests"].sum()), "requestsPrev": int(prev["requests"].sum()),
    "onTimeCur": r(cur["within_7d"].sum() / cur["requests"].sum(), 4),
    "onTimePrev": r(prev["within_7d"].sum() / prev["requests"].sum(), 4),
    "capacity": 8000,
    "alertWeeks": int(ww["flag"].sum()), "alertEpisodes": len(episodes), "agencyWeeks": int(ww["z"].notna().sum()),
    "forecast": {k: r(v, 3) for k, v in summary.items()},
}

payload = {"scorecard": scorecard, "backlog": backlog, "warnings": {"weeks": weeks, "series": warn},
           "episodes": episodes, "heatPoints": heat_points,
           "heatBands": tb.round(1).to_dict("records"), "capacity": capacity, "backtest": backtest,
           "rangeCheck": range_check, "forecast": forecast, "facts": facts}
OUT.write_text("// Generated by analysis/05-operational-kpis/export_web_data.py\nwindow.OPS = "
               + json.dumps(payload, separators=(",", ":"), ensure_ascii=True) + ";\n", encoding="utf-8")
print(f"Wrote {OUT} ({OUT.stat().st_size / 1024:.0f} KB)")
print(json.dumps(facts, indent=1))
