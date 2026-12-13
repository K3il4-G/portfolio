"""Step 2: KPIs, backlog, early warnings, and the heat-season forecast.

Reads ./data (from build_data.py), writes ./results.

  scorecard()  last 12 months (Nov 2020 - Oct 2021) against the 12 before
  backlog()    open requests at each month end, by agency
  warnings()   weekly volume against an expected level; flags and episodes
  heat()       heat requests vs temperature, and the capacity threshold
  forecast()   temperature model, backtest on three winters, 2021-22 plan
"""
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
RES = HERE / "results"
RES.mkdir(exist_ok=True)

AGENCIES = ["NYPD", "HPD", "DOT", "DSNY", "DEP", "DPR", "DOB", "DOHMH"]
NAMES = {"NYPD": "Police", "HPD": "Housing", "DOT": "Transportation", "DSNY": "Sanitation",
         "DEP": "Environmental Protection", "DPR": "Parks", "DOB": "Buildings", "DOHMH": "Health"}
CUR = ("2020-11-01", "2021-10-31")
PREV = ("2019-11-01", "2020-10-31")
CAPACITY = 8000        # weekly heat requests above which speed drops (see heat())
OUTAGE = ("2019-07-01", "2019-08-04")

daily = pd.read_csv(DATA / "daily_agency.csv", parse_dates=["date"])


# ---------------------------------------------------------------- scorecard
def scorecard():
    def period(a, b):
        g = daily[daily["date"].between(a, b)].groupby("agency")[
            ["requests", "within_1d", "within_7d", "closed_valid", "zero_time"]].sum()
        g["on_time_7d"] = g["within_7d"] / g["requests"]
        g["valid_close"] = g["closed_valid"] / g["requests"]
        return g
    c, p = period(*CUR), period(*PREV)
    t = pd.read_csv(DATA / "period_times.csv").pivot(index="agency", columns="period", values="p50_hours")
    s = pd.DataFrame({
        "agency": c.index,
        "requests": c["requests"].to_numpy(),
        "requests_prev": p["requests"].reindex(c.index).to_numpy(),
        "on_time_7d": c["on_time_7d"].to_numpy(),
        "on_time_7d_prev": p["on_time_7d"].reindex(c.index).to_numpy(),
        "median_hours": t["current"].reindex(c.index).to_numpy(),
        "median_hours_prev": t["previous"].reindex(c.index).to_numpy(),
        "valid_close": c["valid_close"].to_numpy(),
        "zero_time_share": (c["zero_time"] / c["requests"]).to_numpy(),
    })
    s["volume_change"] = s["requests"] / s["requests_prev"] - 1
    s["on_time_change_pts"] = (s["on_time_7d"] - s["on_time_7d_prev"]) * 100
    b = backlog_table()
    end, year_ago = b[b["month"] == "2021-10"], b[b["month"] == "2020-10"]
    s = s.merge(end[["agency", "backlog", "aged_backlog"]], on="agency", how="left")
    s = s.merge(year_ago[["agency", "backlog"]].rename(columns={"backlog": "backlog_prev"}), on="agency", how="left")
    s = s[s["agency"].isin(AGENCIES)].copy()
    s["name"] = s["agency"].map(NAMES)
    s = s.sort_values("requests", ascending=False)
    s.to_csv(RES / "scorecard.csv", index=False)
    tot = period(*CUR)[["requests", "within_7d"]].sum()
    totp = period(*PREV)[["requests", "within_7d"]].sum()
    print("Scorecard, last 12 months:")
    print(s[["agency", "requests", "volume_change", "on_time_7d", "on_time_change_pts", "median_hours",
             "valid_close", "backlog", "backlog_prev"]].round(3).to_string(index=False))
    print(f"  All agencies: {tot['requests']:,.0f} requests ({tot['requests'] / totp['requests'] - 1:+.1%}), "
          f"{tot['within_7d'] / tot['requests']:.1%} closed within 7 days (prev {totp['within_7d'] / totp['requests']:.1%})")
    return s


# ---------------------------------------------------------------- backlog
_backlog = None


def backlog_table():
    """Open requests at each month end. Starts at zero in Jan 2017 (older requests aren't in the data)."""
    global _backlog
    if _backlog is not None:
        return _backlog
    oc = pd.read_csv(DATA / "open_close_months.csv", parse_dates=["open_month", "resolved_month"])
    oc["om"] = oc["open_month"].dt.to_period("M")
    oc["rm"] = oc["resolved_month"].dt.to_period("M")
    rows = []
    for ag, g in oc.groupby("agency"):
        for mo in pd.period_range("2017-01", "2021-10", freq="M"):
            still = g["rm"].isna() | (g["rm"] > mo)
            rows.append((ag, str(mo),
                         int(g.loc[(g["om"] <= mo) & still, "requests"].sum()),
                         int(g.loc[(g["om"] <= mo - 1) & still, "requests"].sum()),   # opened before this month
                         int(g.loc[(g["om"] <= mo - 12) & still, "requests"].sum())))  # open a year or more
    _backlog = pd.DataFrame(rows, columns=["agency", "month", "backlog", "aged_backlog", "open_1y_plus"])
    return _backlog


def backlog():
    b = backlog_table()
    b = b[b["agency"].isin(AGENCIES)]
    b.to_csv(RES / "backlog_monthly.csv", index=False)
    last = b[b["month"] == "2021-10"].set_index("agency")
    first = b[b["month"] == "2018-10"].set_index("agency")
    print("\nBacklog Oct 2018 -> Oct 2021 (and open a year or more):")
    print(pd.DataFrame({"oct18": first["backlog"], "oct21": last["backlog"], "1y_plus": last["open_1y_plus"]}).to_string())
    return b


# ---------------------------------------------------------------- early warnings
EVENTS = [  # checked against the request types in each flagged week (explore9.py, driver())
    ("DPR", "2018-11-12", "2018-11-25", "Snowstorm of 15 Nov 2018: damaged-tree requests up from 451 to 4,145 a week"),
    ("HPD", "2018-12-24", "2019-01-13", "Echo: the same weeks a year earlier were a severe cold snap (frozen pipes)"),
    ("DEP", "2019-01-07", "2019-01-13", "Echo: the same week a year earlier was a severe cold snap (water-system breaks)"),
    ("DPR", "2019-02-25", "2019-03-10", "Echo: the same weeks a year earlier had the March 2018 nor'easters"),
    ("*", "2019-07-01", "2019-08-25", "Data outage, July 2019: requests of four agencies almost disappear from the data for four weeks"),
    ("*", "2020-03-16", "2020-05-17", "COVID-19 lockdown"),
    ("NYPD", "2020-06-08", "2020-07-12", "Summer 2020: illegal fireworks and street-noise complaints (fireworks up from 14 to 10,043 a week)"),
    ("DPR", "2020-08-03", "2020-08-16", "Tropical Storm Isaias, 4 Aug 2020: 31,572 damaged-tree requests in one week"),
    ("DSNY", "2020-12-14", "2020-12-27", "Snowstorm of 16-17 Dec 2020: snow requests"),
    ("DPR", "2021-03-22", "2021-03-28", "Storm damage to trees (damaged-tree and overgrown-branch requests up 4-6x)"),
    ("DSNY", "2021-02-01", "2021-02-07", "Snowstorm of 1-2 Feb 2021: snow requests up from 4 to 3,441 a week"),
    ("NYPD", "2021-05-24", "2021-06-06", "Echo: the same weeks of 2020 were the fireworks surge"),
    ("DEP", "2021-08-30", "2021-09-05", "Remnants of Hurricane Ida, 1 Sep 2021: sewer complaints up from 513 to 6,695 a week"),
    ("DSNY", "2021-08-23", "2021-10-03", "Cleanup after Ida: a new 'Storm' request type, about 3,000 requests"),
    ("DSNY", "2021-10-25", "2021-10-31", "Live alert: 13,860 missed-collection requests in the last week, about 12 times normal"),
]


def label_event(ag, start, end):
    for a, s, e, text in EVENTS:
        if (a == "*" or a == ag) and pd.Timestamp(s) <= end and pd.Timestamp(e) >= start - pd.Timedelta(days=6):
            return text
    return ""


weekly_types = pd.read_csv(DATA / "weekly_types.csv", parse_dates=["week_ending"])


def driver(ag, start, end, direction):
    """Request type that changed most (in the alert's direction) against the same weeks a year earlier."""
    t = weekly_types[weekly_types["agency"] == ag]
    if ag == "HPD":
        t = t[t["complaint_type"] != "HEAT/HOT WATER"]
    now = t[t["week_ending"].between(start, end)].groupby("complaint_type")["requests"].sum()
    then = t[t["week_ending"].between(start - pd.Timedelta(weeks=52), end - pd.Timedelta(weeks=52))] \
        .groupby("complaint_type")["requests"].sum()
    ch = now.sub(then, fill_value=0) * direction
    k = ch.idxmax()
    if ch[k] <= 0:   # no request type moved in the alert's direction
        return "No single request type", 0, 0
    return k, int(then.get(k, 0)), int(now.get(k, 0))


def warnings(z_limit=4.5):
    """Expected weekly volume = average of the same week one and two years earlier (flagged weeks
    replaced by their expected value), scaled by the median ratio of the last 13 weeks as they
    arrived against the same weeks then.
    Limits: median +/- z_limit robust standard deviations of the agency's past log-ratios (2 years)."""
    d = daily.copy()
    # HPD heat requests follow the weather and are handled by the heat model; watch the rest
    d = d[~((d["agency"] == "HPD") & (d["request_group"] == "Heat/hot water"))]
    w = (d[d["agency"].isin(AGENCIES)].groupby(["agency", pd.Grouper(key="date", freq="W-SUN")])["requests"]
         .sum().reset_index())
    w = w[(w["date"] >= "2017-01-08") & (w["date"] <= "2021-10-31")]
    out, flags = [], []
    for ag, g in w.groupby("agency"):
        s = g.set_index("date")["requests"].astype(float)
        clean = s.copy()
        n = len(s)
        exp, lo, hi, z = (np.full(n, np.nan) for _ in range(4))
        ratios = np.full(n, np.nan)
        for i in range(66, n):
            ks = [k for k in (52, 104) if i - k - 13 >= 0]
            if not ks:
                continue
            base = np.mean([clean.iloc[i - k] for k in ks])
            # recent level: median weekly ratio of what actually arrived over the last 13 weeks against
            # the same weeks then. A lasting change becomes the new normal after ~7 weeks; a short outage
            # can't drag it down.
            past = np.mean([clean.iloc[i - 13 - k:i - k].to_numpy() for k in ks], axis=0)
            lvl = np.median(s.iloc[i - 13:i].to_numpy() / past)
            e = base * lvl
            exp[i] = e
            hist = ratios[max(0, i - 104):i]
            hist = hist[~np.isnan(hist)]
            r = np.log(max(s.iloc[i], 1) / e)
            if len(hist) >= 26:
                med = np.median(hist)
                sd = 1.4826 * np.median(np.abs(hist - med))
                lo[i], hi[i] = e * np.exp(med - z_limit * sd), e * np.exp(med + z_limit * sd)
                z[i] = (r - med) / sd
                if abs(z[i]) > z_limit:
                    clean.iloc[i] = e           # a flagged week never becomes a baseline
                    flags.append((ag, s.index[i], s.iloc[i], e, z[i]))
                    continue
            ratios[i] = r
        out.append(pd.DataFrame({"agency": ag, "week_ending": s.index, "requests": s.to_numpy(),
                                 "expected": exp, "lower": lo, "upper": hi, "z": z}))
    weekly = pd.concat(out)
    weekly["flag"] = weekly["z"].abs() > z_limit
    weekly.to_csv(RES / "warnings_weekly.csv", index=False)

    # Merge flagged weeks of the same agency into episodes (gaps of up to one week)
    f = pd.DataFrame(flags, columns=["agency", "week_ending", "requests", "expected", "z"]).sort_values(["agency", "week_ending"])
    eps = []
    for ag, g in f.groupby("agency"):
        cur = None
        for _, r in g.iterrows():
            if cur and (r["week_ending"] - cur["end"]).days <= 14 and np.sign(r["z"]) == cur["dir"]:
                cur["end"] = r["week_ending"]; cur["weeks"] += 1
                cur["requests"] += r["requests"]; cur["expected"] += r["expected"]
            else:
                if cur:
                    eps.append(cur)
                cur = {"agency": ag, "start": r["week_ending"], "end": r["week_ending"], "weeks": 1,
                       "dir": np.sign(r["z"]), "requests": r["requests"], "expected": r["expected"]}
        eps.append(cur)
    e = pd.DataFrame(eps)
    e["direction"] = np.where(e["dir"] > 0, "Above", "Below")
    e["change"] = e["requests"] / e["expected"] - 1
    e["what_happened"] = [label_event(a, s - pd.Timedelta(days=6), t) for a, s, t in zip(e["agency"], e["start"], e["end"])]
    drv = [driver(a, s, t, d) for a, s, t, d in zip(e["agency"], e["start"], e["end"], e["dir"])]
    e["driver"] = [d[0] for d in drv]
    e["driver_year_before"] = [d[1] for d in drv]
    e["driver_now"] = [d[2] for d in drv]
    e["name"] = e["agency"].map(NAMES)
    e = e.drop(columns="dir").sort_values("start")
    e.to_csv(RES / "warning_episodes.csv", index=False)
    print(f"\nEarly warnings: {len(f)} flagged weeks in {len(e)} episodes "
          f"(out of {weekly['z'].notna().sum():,} agency-weeks checked)")
    print(e[["agency", "start", "end", "weeks", "direction", "change", "driver", "driver_year_before", "driver_now",
             "what_happened"]].round(2).to_string(index=False))
    return weekly, e


# ---------------------------------------------------------------- heat
heat_daily = pd.read_csv(DATA / "heat_daily.csv", parse_dates=["date"])
hd = heat_daily[(heat_daily["date"] >= "2017-01-01") & (heat_daily["date"] <= "2021-10-31")].copy()
hd["heat_requests"] = hd["heat_requests"].fillna(0)
hd["season"] = (hd["date"].dt.year - (hd["date"].dt.month < 10)).map(lambda y: f"{y}-{(y + 1) % 100:02d}")


def heat():
    bins = [-20, -10, -5, 0, 5, 10, 15, 20, 25, 35]
    hd["temp_band"] = pd.cut(hd["temp_mean_c"], bins)
    tb = hd[~hd["date"].between(*OUTAGE)].groupby("temp_band", observed=True)["heat_requests"].agg(["median", "mean", "count"]).reset_index()
    tb["temp_band"] = tb["temp_band"].astype(str)
    tb.to_csv(RES / "heat_by_temperature.csv", index=False)

    w = hd.set_index("date").resample("W-SUN").agg(
        {"heat_requests": "sum", "within_1d": "sum", "within_3d": "sum", "temp_mean_c": "mean", "season": "last"})
    w = w[(w.index >= "2017-01-08") & (w.index <= "2021-10-31")]
    w["on_time_3d"] = w["within_3d"] / w["heat_requests"]
    w.reset_index().rename(columns={"date": "week_ending"}).to_csv(RES / "heat_weekly.csv", index=False)

    # Capacity: within each winter, weeks above CAPACITY against weeks between 2,000 and CAPACITY
    busy = w[w["heat_requests"] > 2000].copy()
    busy["above"] = busy["heat_requests"] > CAPACITY
    cap = busy.groupby(["season", "above"])["on_time_3d"].mean().unstack()
    cnt = busy.groupby(["season", "above"]).size().unstack().fillna(0).astype(int)
    cap = cap.join(cnt, rsuffix="_weeks").dropna()
    cap.columns = ["below", "above", "weeks_below", "weeks_above"]
    cap["drop_pts"] = (cap["below"] - cap["above"]) * 100
    cap.reset_index().to_csv(RES / "heat_capacity.csv", index=False)
    print("\nHeat requests per day by mean temperature (°C):")
    print(tb.round(0).to_string(index=False))
    print(f"\nShare closed within 3 days, weeks below vs above {CAPACITY:,} heat requests:")
    print(cap.round(3).to_string())
    return tb, w, cap


# ---------------------------------------------------------------- forecast
KNOTS = [-5, 0, 5, 10, 15, 20]
HEAT_MONTHS = [10, 11, 12, 1, 2, 3, 4, 5]


def thanksgiving(year):
    nov1 = pd.Timestamp(year=year, month=11, day=1)
    return nov1 + pd.Timedelta(days=(3 - nov1.dayofweek) % 7 + 21)


def design(dates, temp):
    dates = pd.DatetimeIndex(dates)
    t = np.asarray(temp, dtype=float)
    t3 = pd.Series(t).rolling(3, min_periods=1).mean().to_numpy()
    cols = [np.ones(len(t)), t, t3] + [np.maximum(0, k - t) for k in KNOTS]
    cols += [(dates.dayofweek == k).astype(float) for k in range(1, 7)]
    cols += [(dates.month == m).astype(float) for m in HEAT_MONTHS]
    tg = {thanksgiving(y) for y in range(2016, 2023)}
    hol = [(d in tg) or (d.month, d.day) in {(12, 24), (12, 25), (12, 31), (1, 1)} for d in dates]
    cols.append(np.array(hol, dtype=float))
    return np.column_stack(cols)


class HeatModel:
    """log(1 + daily heat requests) ~ temperature (piecewise linear, 3-day average), weekday, month, holidays.
    The season's level is set by the last full season: actual / model total."""

    def fit(self, df):
        df = df[~df["date"].between(*OUTAGE)]
        X = design(df["date"], df["temp_mean_c"])
        y = np.log1p(df["heat_requests"].to_numpy())
        self.beta, *_ = np.linalg.lstsq(X, y, rcond=None)
        self.smear = np.mean(np.exp(y - X @ self.beta))
        return self

    def raw(self, dates, temp):
        return np.exp(design(dates, temp) @ self.beta) * self.smear - 1

    def set_level(self, df):
        self.level = df["heat_requests"].sum() / self.raw(df["date"], df["temp_mean_c"]).sum()
        return self

    def predict(self, dates, temp):
        return np.clip(self.raw(dates, temp) * self.level, 0, None)


weather = pd.read_csv(DATA / "weather_history.csv", parse_dates=["date"])
weather["season_start"] = (weather["date"].dt.year - (weather["date"].dt.month < 10)).astype(int)
weather["day"] = (weather["date"] - pd.to_datetime(weather["season_start"].astype(str) + "-10-01")).dt.days


def weather_scenarios(start, before):
    """Temperatures of every past winter (Oct-May, starting before `before`) laid on the target season's days.
    A few days earlier keeps the 3-day average right on the first day."""
    out = {}
    for y, g in weather[weather["season_start"] < before].groupby("season_start"):
        g = g.set_index("day")["temp_mean_c"]
        if g.index.min() > 0 or g.index.max() < 242:
            continue
        out[y] = g
    return out


def season_window(year, first="10-01"):
    start = pd.Timestamp(f"{year}-{first}")
    return start, pd.Timestamp(f"{year + 1}-05-31")


def scenario_weeks(model, dates, scen, start_year):
    day = (dates - pd.Timestamp(f"{start_year}-10-01")).days
    sims = {}
    for y, temps in scen.items():
        t = temps.reindex(day).interpolate().to_numpy()
        sims[y] = pd.Series(model.predict(dates, t), index=dates).resample("W-SUN").sum()
    return pd.DataFrame(sims)


RNG = np.random.default_rng(311)


def plan_band(scen, factors, draws=200):
    """Weekly range from weather scenarios x the model's own weekly errors, and the number of
    weeks above CAPACITY per simulated winter (weather scenario + randomly drawn errors)."""
    vals = scen.to_numpy()[:, :, None] * factors[None, None, :]          # week x scenario x error
    flat = vals.reshape(len(scen), -1)
    band = pd.DataFrame({"p10": np.quantile(flat, 0.1, axis=1), "p50": np.quantile(flat, 0.5, axis=1),
                         "p90": np.quantile(flat, 0.9, axis=1)}, index=scen.index)
    sims = scen.to_numpy()[:, :, None] * RNG.choice(factors, size=(len(scen), scen.shape[1], draws))
    peaks = (sims > CAPACITY).sum(axis=0).ravel()
    band["share_above_capacity"] = (sims > CAPACITY).mean(axis=(1, 2))
    return band, peaks


def forecast():
    rows, weekly_bt, store = [], [], {}
    for year in [2018, 2019, 2020]:
        start, end = season_window(year)
        train = hd[hd["date"] < start]
        test = hd[hd["date"].between(start, end)].copy()
        m = HeatModel().fit(train).set_level(train[train["date"] >= start - pd.DateOffset(years=1)])
        dates = pd.DatetimeIndex(test["date"])
        scen = scenario_weeks(m, dates, weather_scenarios(start, year), year)
        wk = pd.DataFrame({
            "actual": test.set_index("date")["heat_requests"].resample("W-SUN").sum(),
            "with_actual_weather": pd.Series(m.predict(dates, test["temp_mean_c"]), index=dates).resample("W-SUN").sum(),
            "season_plan_p50": scen.median(axis=1),
            "season_plan_p10": scen.quantile(0.1, axis=1),
            "season_plan_p90": scen.quantile(0.9, axis=1),
            "same_day_last_year": pd.Series((dates - pd.DateOffset(years=1)).map(hd.set_index("date")["heat_requests"]).to_numpy(),
                                            index=dates).resample("W-SUN").sum(),
        }).iloc[1:-1]                                   # drop partial first/last weeks
        wk["season"] = f"{year}-{(year + 1) % 100:02d}"
        store[year] = (wk, scen.iloc[1:-1])
        for meth in ["season_plan_p50", "with_actual_weather", "same_day_last_year"]:
            err = wk[meth] / wk["actual"] - 1
            rows.append({"season": wk["season"].iloc[0], "method": meth,
                         "season_total_error": wk[meth].sum() / wk["actual"].sum() - 1,
                         "weekly_error": err.abs().mean(),
                         "peak_weeks_caught": int(((wk[meth] > CAPACITY) & (wk["actual"] > CAPACITY)).sum()),
                         "peak_weeks_actual": int((wk["actual"] > CAPACITY).sum())})

    # Range check, leaving each winter out: weather scenarios x the errors of the other two winters
    factors = {y: (w["actual"] / w["with_actual_weather"]).to_numpy() for y, (w, _) in store.items()}
    cover = []
    for year, (wk, scen) in store.items():
        other = np.concatenate([f for y, f in factors.items() if y != year])
        band, peaks = plan_band(scen, other)
        wk["range_p10"], wk["range_p90"] = band["p10"].to_numpy(), band["p90"].to_numpy()
        weather_only = ((wk["actual"] >= wk["season_plan_p10"]) & (wk["actual"] <= wk["season_plan_p90"])).mean()
        full = ((wk["actual"] >= wk["range_p10"]) & (wk["actual"] <= wk["range_p90"])).mean()
        cover.append({"season": wk["season"].iloc[0], "weeks": len(wk), "inside_weather_only_range": weather_only,
                      "inside_full_range": full, "peak_weeks_actual": int((wk["actual"] > CAPACITY).sum()),
                      "peak_weeks_planned_p50": np.median(peaks),
                      "peak_weeks_planned_p10": np.quantile(peaks, 0.1), "peak_weeks_planned_p90": np.quantile(peaks, 0.9)})
        weekly_bt.append(wk.reset_index().rename(columns={"date": "week_ending"}))
    cover = pd.DataFrame(cover)
    cover.to_csv(RES / "heat_range_check.csv", index=False)
    bt = pd.DataFrame(rows)
    bt.to_csv(RES / "heat_backtest.csv", index=False)
    pd.concat(weekly_bt).to_csv(RES / "heat_backtest_weekly.csv", index=False)
    print("\nHeat forecast backtest (Oct-May seasons):")
    print(bt.round(3).to_string(index=False))
    print("Average weekly error:", bt.groupby("method")["weekly_error"].mean().round(3).to_dict())
    print("Peak weeks caught:", bt.groupby("method")[["peak_weeks_caught", "peak_weeks_actual"]].sum().to_dict("index"))
    print("\nRange check (an 80% range should hold about 80% of weeks):")
    print(cover.round(3).to_string(index=False))

    # 2021-22 plan: train on everything, level from the 2020-21 season, Nov 2021 - May 2022
    m = HeatModel().fit(hd).set_level(hd[hd["date"].between(*season_window(2020))])
    dates = pd.date_range("2021-11-01", "2022-05-29")
    scen = scenario_weeks(m, dates, weather_scenarios(pd.Timestamp("2021-10-01"), 2021), 2021)
    all_f = np.concatenate(list(factors.values()))
    plan, peaks = plan_band(scen, all_f)
    plan["weather_p10"], plan["weather_p90"] = scen.quantile(0.1, axis=1), scen.quantile(0.9, axis=1)
    plan.index.name = "week_ending"
    plan.reset_index().to_csv(RES / "heat_forecast.csv", index=False)
    scen.to_csv(RES / "heat_forecast_scenarios.csv")
    totals = scen.sum()
    last = hd[hd["date"].between("2020-11-01", "2021-05-30")]["heat_requests"].sum()
    hist_peaks = cover.set_index("season")["peak_weeks_actual"].to_dict()
    summ = pd.Series({
        "season_total_p10": totals.quantile(0.1), "season_total_p50": totals.median(),
        "season_total_p90": totals.quantile(0.9), "last_season_same_weeks": last,
        "weeks_above_capacity_p10": np.quantile(peaks, 0.1), "weeks_above_capacity_p50": np.median(peaks),
        "weeks_above_capacity_p90": np.quantile(peaks, 0.9),
        "scenarios": scen.shape[1], "error_weeks": len(all_f), "level": m.level,
        "weekly_error_season_plan": bt[bt["method"] == "season_plan_p50"]["weekly_error"].mean(),
        "weekly_error_with_weather": bt[bt["method"] == "with_actual_weather"]["weekly_error"].mean(),
        "weekly_error_last_year": bt[bt["method"] == "same_day_last_year"]["weekly_error"].mean(),
        **{f"peak_weeks_{k}": v for k, v in hist_peaks.items()},
    })
    summ.to_csv(RES / "heat_forecast_summary.csv", header=["value"])
    print("\n2021-22 heat season plan (Nov-May):")
    print(summ.round(3).to_string())
    print(plan.round(0).to_string())
    return bt, plan, summ


if __name__ == "__main__":
    scorecard()
    backlog()
    warnings()
    heat()
    forecast()
