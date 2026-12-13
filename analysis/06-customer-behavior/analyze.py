"""Hotel booking cancellations: tests, regression, machine learning, uncertainty.

Data: Antonio, Almeida & Nunes (2019), "Hotel booking demand datasets",
Data in Brief 22. 119,390 bookings at two hotels in Portugal, arrivals
Jul 2015 - Aug 2017 (tidytuesday copy, 2020-02-11).

Run:  ..\\..\\.venv\\Scripts\\python.exe analyze.py
Writes results/*.csv and results/summary.json
"""
import json
import warnings

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score

warnings.filterwarnings("ignore")
RNG = np.random.default_rng(611)
OUT = "results/"
SPLIT = pd.Timestamp("2017-01-01")          # train: arrivals before, test: 2017

# ---------------------------------------------------------------- load
d = pd.read_csv("data/raw/hotels.csv")
d["children"] = d.children.fillna(0)
d["date"] = pd.to_datetime(d.arrival_date_year.astype(str) + "-" + d.arrival_date_month
                           + "-" + d.arrival_date_day_of_month.astype(str))
# rows that are the same booking for several rooms (same hotel, date, lead time,
# agent, price ...). 91% of these groups cancel all together or not at all, so
# a group, not a row, is the independent unit.
KEY = ["hotel", "date", "lead_time", "agent", "company", "market_segment", "deposit_type",
       "adr", "customer_type", "stays_in_week_nights", "stays_in_weekend_nights"]
d["grp"] = d.groupby(KEY, dropna=False).ngroup()
y = d.is_canceled

# ---------------------------------------------------------------- features
# known when the booking is made. Left out on purpose (filled in or changed
# later, so they leak the answer): country, assigned_room_type,
# booking_changes, required_car_parking_spaces, reservation_status(_date).
LEAKY = ["country", "assigned_room_type", "booking_changes", "required_car_parking_spaces"]
top_agents = d.agent.value_counts().index[:25]
f = pd.DataFrame({
    "hotel": d.hotel,
    "lead_time": d.lead_time,
    "month": d.date.dt.month,
    "weekday": d.date.dt.weekday,
    "weekend_nights": d.stays_in_weekend_nights,
    "week_nights": d.stays_in_week_nights,
    "adults": d.adults,
    "children": d.children + d.babies,
    "meal": d.meal.replace("Undefined", "SC"),
    "market_segment": d.market_segment,
    "channel": d.distribution_channel,
    "repeated_guest": d.is_repeated_guest,
    "prev_cancel": d.previous_cancellations,
    "prev_stays": d.previous_bookings_not_canceled,
    "room_type": d.reserved_room_type,
    "deposit": d.deposit_type,
    "agent": d.agent.where(d.agent.isin(top_agents), -1).fillna(0).astype(int).astype(str),
    "company": d.company.notna().astype(int),
    "waiting_days": d.days_in_waiting_list,
    "customer_type": d.customer_type,
    "price": d.adr.clip(0, 600),
    "special_requests": d.total_of_special_requests,
})
CAT = ["hotel", "meal", "market_segment", "channel", "room_type", "deposit", "agent", "customer_type"]
for c in CAT:
    f[c] = f[c].astype("category")
leak = f.copy()
leak["country"] = d.country.where(d.country.isin(d.country.value_counts().index[:30]), "Other").fillna("Other").astype("category")
leak["room_changed"] = (d.reserved_room_type != d.assigned_room_type).astype(int)
leak["booking_changes"] = d.booking_changes
leak["parking"] = d.required_car_parking_spaces

train, test = d.date < SPLIT, d.date >= SPLIT


# ---------------------------------------------------------------- helpers
def cluster_rate(mask):
    """Rate with a standard error that counts each group once (cluster-robust)."""
    yy, gg = y[mask].to_numpy(), d.grp[mask].to_numpy()
    n = len(yy); p = yy.mean()
    s = pd.Series(yy - p).groupby(gg).sum().to_numpy()
    C = len(s)
    se = np.sqrt((s ** 2).sum() * C / (C - 1)) / n
    naive = np.sqrt(p * (1 - p) / n)
    return n, p, se, naive


def compare(name, a_lbl, a, b_lbl, b, note=""):
    na, pa, sa, qa = cluster_rate(a)
    nb, pb, sb, qb = cluster_rate(b)
    diff = pa - pb; se = np.hypot(sa, sb)
    z = diff / se
    return dict(test=name, a=a_lbl, n_a=na, rate_a=pa, lo_a=pa - 1.96 * sa, hi_a=pa + 1.96 * sa,
                b=b_lbl, n_b=nb, rate_b=pb, lo_b=pb - 1.96 * sb, hi_b=pb + 1.96 * sb,
                diff=diff, diff_lo=diff - 1.96 * se, diff_hi=diff + 1.96 * se,
                z=z, p=2 * stats.norm.sf(abs(z)), widen=se / np.hypot(qa, qb), note=note)


# ---------------------------------------------------------------- 1. glance
glance = dict(
    bookings=len(d), cancelled=int(y.sum()), rate=y.mean(),
    city_rate=y[d.hotel == "City Hotel"].mean(), resort_rate=y[d.hotel == "Resort Hotel"].mean(),
    first=str(d.date.min().date()), last=str(d.date.max().date()),
    groups=int(d.grp.nunique()), multi_rows=int(d.grp.map(d.grp.value_counts()).gt(1).sum()),
    nonref_n=int((d.deposit_type == "Non Refund").sum()),
    nonref_rate=y[d.deposit_type == "Non Refund"].mean(),
    nodep_rate=y[d.deposit_type == "No Deposit"].mean(),
    no_show=int((d.reservation_status == "No-Show").sum()),
)
mg = d.groupby("grp").is_canceled.agg(["size", "mean"])
mg = mg[mg["size"] > 1]
glance["all_or_nothing"] = ((mg["mean"] == 0) | (mg["mean"] == 1)).mean()
glance["parking_n"] = int((d.required_car_parking_spaces > 0).sum())
glance["parking_cancel"] = int(y[d.required_car_parking_spaces > 0].sum())
glance["prt_rate"] = y[d.country == "PRT"].mean()
glance["other_country_rate"] = y[d.country.notna() & (d.country != "PRT")].mean()

# ---------------------------------------------------------------- 2. hypothesis tests
nd = d.deposit_type == "No Deposit"
lt = d.lead_time
tests = pd.DataFrame([
    compare("Booked far ahead", "6+ months ahead", lt > 180, "Within a week", lt <= 7),
    compare("No special requests", "No requests", d.total_of_special_requests == 0,
            "1 or more", d.total_of_special_requests > 0),
    compare("Cancelled before", "Has cancelled before", d.previous_cancellations > 0,
            "Never cancelled", d.previous_cancellations == 0),
    compare("Group bookings", "Groups segment", d.market_segment == "Groups",
            "Direct", d.market_segment == "Direct"),
    compare("Online travel agents", "Online agents", d.market_segment == "Online TA",
            "Direct", d.market_segment == "Direct"),
    compare("City vs resort", "City hotel", d.hotel == "City Hotel", "Resort hotel", d.hotel == "Resort Hotel"),
    compare("Repeat guests", "First stay", d.is_repeated_guest == 0, "Repeat guest", d.is_repeated_guest == 1),
    compare("Families", "With children", (d.children + d.babies) > 0, "Adults only", (d.children + d.babies) == 0),
    compare("Breakfast only vs room only", "Breakfast", d.meal == "BB", "Room only", d.meal == "SC"),
    compare("Weekend in the stay", "Includes a weekend", d.stays_in_weekend_nights > 0,
            "Weekdays only", d.stays_in_weekend_nights == 0),
])
# Holm correction across the family of tests
order = np.argsort(tests.p.to_numpy()); m = len(tests); adj = np.empty(m); run = 0
for k, i in enumerate(order):
    run = max(run, min(1, (m - k) * tests.p.iloc[i])); adj[i] = run
tests["p_holm"] = adj
tests.to_csv(OUT + "tests.csv", index=False)

# continuous: lead time and price, cancelled vs kept (one row per group)
gd = d.drop_duplicates("grp")
cont = []
for col, lbl in [("lead_time", "Days booked ahead"), ("adr", "Price per night (EUR)")]:
    a, b = gd.loc[gd.is_canceled == 1, col], gd.loc[gd.is_canceled == 0, col]
    u = stats.mannwhitneyu(a, b)
    boots = [np.median(RNG.choice(a, len(a))) - np.median(RNG.choice(b, len(b))) for _ in range(500)]
    cont.append(dict(measure=lbl, median_cancelled=np.median(a), median_kept=np.median(b),
                     diff=np.median(a) - np.median(b), lo=np.percentile(boots, 2.5),
                     hi=np.percentile(boots, 97.5), p=u.pvalue,
                     prob_superiority=u.statistic / (len(a) * len(b))))
pd.DataFrame(cont).to_csv(OUT + "tests_continuous.csv", index=False)

# ---------------------------------------------------------------- 3. logistic regression
def design(x):
    X = pd.DataFrame(index=x.index)
    X["City hotel"] = (x.hotel == "City Hotel").astype(float)
    for lo, hi, lbl in [(8, 30, "Lead 8-30 days"), (31, 90, "Lead 1-3 months"),
                        (91, 180, "Lead 3-6 months"), (181, 365, "Lead 6-12 months"),
                        (366, 9999, "Lead over a year")]:
        X[lbl] = x.lead_time.between(lo, hi).astype(float)
    X["Non-refundable deposit"] = (x.deposit == "Non Refund").astype(float)
    X["Refundable deposit"] = (x.deposit == "Refundable").astype(float)
    for seg, lbl in [("Online TA", "Online travel agent"), ("Offline TA/TO", "Offline agent / tour op."),
                     ("Groups", "Groups segment"), ("Corporate", "Corporate")]:
        X[lbl] = (x.market_segment == seg).astype(float)
    X["Transient-party"] = (x.customer_type == "Transient-Party").astype(float)
    X["Contract"] = (x.customer_type == "Contract").astype(float)
    X["Repeat guest"] = x.repeated_guest.astype(float)
    X["Cancelled before"] = (x.prev_cancel > 0).astype(float)
    X["Stayed before"] = (x.prev_stays > 0).astype(float)
    X["1 special request"] = (x.special_requests == 1).astype(float)
    X["2+ special requests"] = (x.special_requests >= 2).astype(float)
    X["Price +EUR 10/night"] = x.price / 10
    X["Nights +1"] = (x.weekend_nights + x.week_nights).clip(0, 21)
    X["Children"] = (x.children > 0).astype(float)
    X["Waiting list"] = (x.waiting_days > 0).astype(float)
    X["Company booking"] = x.company.astype(float)
    for mo, lbl in [((6, 7, 8), "Summer arrival"), ((12, 1, 2), "Winter arrival")]:
        X[lbl] = x.month.isin(mo).astype(float)
    return sm.add_constant(X)


Xall = design(f)
logit_full = sm.Logit(y, Xall).fit(disp=0, cov_type="cluster", cov_kwds={"groups": d.grp})
ci = logit_full.conf_int()
odds = pd.DataFrame({"term": Xall.columns, "or": np.exp(logit_full.params),
                     "lo": np.exp(ci[0]), "hi": np.exp(ci[1]), "p": logit_full.pvalues}).iloc[1:]
naive_full = sm.Logit(y, Xall).fit(disp=0)
odds["widen"] = (logit_full.bse / naive_full.bse).iloc[1:].to_numpy()
odds.to_csv(OUT + "odds_ratios.csv", index=False)

logit = sm.Logit(y[train], Xall[train]).fit(disp=0)
p_log = logit.predict(Xall[test]).to_numpy()


# ---------------------------------------------------------------- 4. gradient boosting
def gbm(X):
    m = HistGradientBoostingClassifier(learning_rate=0.06, max_iter=500, max_leaf_nodes=31,
                                       min_samples_leaf=40, l2_regularization=1.0,
                                       categorical_features="from_dtype", early_stopping=True,
                                       validation_fraction=0.15, random_state=611)
    return m.fit(X[train], y[train])


gb = gbm(f)
p_gb = gb.predict_proba(f[test])[:, 1]
gb_leak = gbm(leak)
p_leak = gb_leak.predict_proba(leak[test])[:, 1]
yt = y[test].to_numpy(); gt = d.grp[test].to_numpy()

# cluster bootstrap of test metrics
ug = np.unique(gt); idx_by = pd.Series(np.arange(len(gt))).groupby(gt).apply(np.array).to_dict()
def boot(fn, reps=300):
    out = []
    for _ in range(reps):
        pick = np.concatenate([idx_by[g] for g in RNG.choice(ug, len(ug))])
        out.append(fn(pick))
    return np.percentile(out, [2.5, 97.5])


metrics = []
for name, p in [("Logistic regression", p_log), ("Gradient boosting", p_gb),
                ("Gradient boosting + leaky fields", p_leak)]:
    lo, hi = boot(lambda i: roc_auc_score(yt[i], p[i]))
    metrics.append(dict(model=name, auc=roc_auc_score(yt, p), auc_lo=lo, auc_hi=hi,
                        brier=brier_score_loss(yt, p), logloss=log_loss(yt, p),
                        mean_pred=p.mean(), actual=yt.mean()))
diff_lo, diff_hi = boot(lambda i: roc_auc_score(yt[i], p_gb[i]) - roc_auc_score(yt[i], p_log[i]))
metrics = pd.DataFrame(metrics)
metrics.to_csv(OUT + "model_metrics.csv", index=False)

# ---------------------------------------------------------------- 4b. in operation
# Cancellations rose in 2017, so a model trained once runs low. In use, it is
# retrained each month on every arrival already known, then recalibrated
# (Platt: slope + intercept) on its own out-of-sample errors of the last 2 months.
p_raw = np.full(len(d), np.nan)
for mo in pd.period_range("2016-01", "2017-08", freq="M"):
    tr = (d.date < mo.start_time).to_numpy()
    te = ((d.date >= mo.start_time) & (d.date < (mo + 1).start_time)).to_numpy()
    m_ = HistGradientBoostingClassifier(learning_rate=0.06, max_iter=500, max_leaf_nodes=31,
                                        min_samples_leaf=40, l2_regularization=1.0,
                                        categorical_features="from_dtype", early_stopping=True,
                                        validation_fraction=0.15, random_state=611).fit(f[tr], y[tr])
    p_raw[te] = m_.predict_proba(f[te])[:, 1]
lg = lambda p: np.log(np.clip(p, 1e-3, 1 - 1e-3) / (1 - np.clip(p, 1e-3, 1 - 1e-3)))
p_all = p_raw.copy(); monthly = []
for mo in pd.period_range("2016-03", "2017-08", freq="M"):
    te = ((d.date >= mo.start_time) & (d.date < (mo + 1).start_time)).to_numpy()
    prev = ((d.date >= (mo - 2).start_time) & (d.date < mo.start_time)).to_numpy()
    for h in ("City Hotel", "Resort Hotel"):          # each hotel on its own
        hh = (d.hotel == h).to_numpy()
        r = sm.Logit(y[prev & hh].to_numpy(), sm.add_constant(lg(p_raw[prev & hh]))).fit(disp=0)
        p_all[te & hh] = 1 / (1 + np.exp(-(r.params[0] + r.params[1] * lg(p_raw[te & hh]))))
    if mo >= pd.Period("2017-01", "M"):
        monthly.append(dict(month=str(mo), bookings=int(te.sum()), actual=y[te].mean(),
                            retrained=p_raw[te].mean(), recalibrated=p_all[te].mean()))
p_op = p_all[test.to_numpy()]
monthly = pd.DataFrame(monthly)
tmon = d.date[test].dt.to_period("M").astype(str).to_numpy()
monthly["trained_once"] = [p_gb[tmon == mo].mean() for mo in monthly.month]
monthly.to_csv(OUT + "monthly_level.csv", index=False)
lo, hi = boot(lambda i: roc_auc_score(yt[i], p_op[i]))
metrics = pd.concat([metrics, pd.DataFrame([dict(
    model="Gradient boosting, retrained monthly + recalibrated", auc=roc_auc_score(yt, p_op),
    auc_lo=lo, auc_hi=hi, brier=brier_score_loss(yt, p_op), logloss=log_loss(yt, p_op),
    mean_pred=p_op.mean(), actual=yt.mean())])], ignore_index=True)
metrics.to_csv(OUT + "model_metrics.csv", index=False)

pi = permutation_importance(gb, f[test], yt, scoring="roc_auc", n_repeats=4, random_state=611)
imp = pd.DataFrame({"feature": f.columns, "drop_auc": pi.importances_mean, "sd": pi.importances_std})
imp.sort_values("drop_auc", ascending=False).to_csv(OUT + "importance.csv", index=False)

# ---------------------------------------------------------------- 5. calibration
cal = []
for name, p in [("Logistic regression", p_log), ("Trained once", p_gb),
                ("Retrained + recalibrated", p_op)]:
    bins = pd.qcut(p, 10, labels=False, duplicates="drop")
    for b in range(bins.max() + 1):
        s = bins == b
        cal.append(dict(model=name, decile=b + 1, n=s.sum(), predicted=p[s].mean(), actual=yt[s].mean()))
pd.DataFrame(cal).to_csv(OUT + "calibration.csv", index=False)

# ---------------------------------------------------------------- 6. where to focus
# bookings without a deposit: the ones a hotel can still act on (ask for a
# deposit, send a reminder, offer a change instead of a cancellation)
tnd = (d.deposit_type[test] == "No Deposit").to_numpy()
cap = []
for name, p in [("Gradient boosting", p_op), ("Logistic regression", p_log)]:
    pp, yy = p[tnd], yt[tnd]
    o = np.argsort(-pp); cy = np.cumsum(yy[o]) / yy.sum()
    for share in np.arange(0, 1.0001, 0.05):
        k = int(round(share * len(o)))
        cap.append(dict(model=name, contacted=share, captured=cy[k - 1] if k else 0.0,
                        precision=yy[o][:k].mean() if k else np.nan))
cap = pd.DataFrame(cap)
cap.to_csv(OUT + "capture.csv", index=False)
focus = dict(n_nodep_test=int(tnd.sum()), cancels_nodep_test=int(yt[tnd].sum()),
             rate_nodep_test=yt[tnd].mean())
for s in (0.1, 0.2, 0.3):
    r = cap[(cap.model == "Gradient boosting") & np.isclose(cap.contacted, s)].iloc[0]
    focus[f"top{int(s*100)}_captured"] = r.captured; focus[f"top{int(s*100)}_precision"] = r.precision

# risk bands for the page
bands = pd.cut(p_op,[0, .1, .3, .5, .7, 1.0001], labels=["Under 10%", "10-30%", "30-50%", "50-70%", "70% +"])
rb = pd.DataFrame({"band": bands, "y": yt, "nd": tnd}).groupby("band", observed=False).agg(
    bookings=("y", "size"), actual=("y", "mean"), no_deposit=("nd", "mean"))
rb["share"] = rb.bookings / rb.bookings.sum()
rb.reset_index().to_csv(OUT + "risk_bands.csv", index=False)

# ---------------------------------------------------------------- 7. nightly cancellations
# expected rooms freed per arrival night (city hotel, 2017), with a range.
# A group is simulated as one draw, so whole blocks cancel together.
# The level itself also moves week to week in ways no booking field explains.
# Its size (sd of weekly log-odds errors) is measured on the warm-up weeks
# before the test period only, then added to every simulated night.
wu = ((d.date >= "2016-03-01") & (d.date < SPLIT) & (d.hotel == "City Hotel")).to_numpy()
wk = pd.DataFrame({"w": d.date[wu].dt.to_period("W"), "p": p_all[wu], "y": y[wu]}).groupby("w").mean()
wk = wk.iloc[1:-1]                                   # drop the two part weeks
SIGMA = float((lg(wk.y) - lg(wk.p)).std())
city = (d.hotel[test] == "City Hotel").to_numpy()
tdates = d.date[test].to_numpy()
nights = []
SIMS = 4000
for dt in np.unique(tdates[city]):
    s = city & (tdates == dt)
    p, g = p_op[s], gt[s]
    ug_, inv = np.unique(g, return_inverse=True)
    pg = pd.Series(p).groupby(inv).mean().to_numpy(); ng = np.bincount(inv)
    shift = RNG.normal(0, SIGMA, (SIMS, 1))
    pg_s = 1 / (1 + np.exp(-(lg(pg)[None, :] + shift)))
    full = (RNG.random((SIMS, len(ug_))) < pg_s) @ ng          # groups + level
    grp_only = (RNG.random((SIMS, len(ug_))) < pg) @ ng        # groups only
    indep = (RNG.random((SIMS, len(p))) < p).sum(1)             # every room alone
    nights.append(dict(date=pd.Timestamp(dt).date().isoformat(), arrivals=int(s.sum()),
                       expected=p.sum(), p05=np.percentile(full, 5), p50=np.percentile(full, 50),
                       p95=np.percentile(full, 95), g05=np.percentile(grp_only, 5),
                       g95=np.percentile(grp_only, 95), i05=np.percentile(indep, 5),
                       i95=np.percentile(indep, 95), actual=int(yt[s].sum())))
nights = pd.DataFrame(nights)
nights.to_csv(OUT + "nightly.csv", index=False)
inr = lambda lo, hi: ((nights.actual >= nights[lo]) & (nights.actual <= nights[hi])).mean()
cover = dict(
    nights=len(nights), sigma=SIGMA,
    in_range=inr("p05", "p95"), in_range_groups=inr("g05", "g95"), in_range_indep=inr("i05", "i95"),
    below_safe=(nights.actual < nights.p05).mean(),
    below_safe_groups=(nights.actual < nights.g05).mean(),
    below_safe_indep=(nights.actual < nights.i05).mean(),
    above=(nights.actual > nights.p95).mean(),
    width=(nights.p95 - nights.p05).mean(), width_indep=(nights.i95 - nights.i05).mean(),
    mean_safe=nights.p05.mean(), mean_expected=nights.expected.mean(), mean_actual=nights.actual.mean(),
    mean_arrivals=nights.arrivals.mean(),
    mae=(nights.expected - nights.actual).abs().mean(),
)

# ---------------------------------------------------------------- summary
summary = dict(glance=glance, focus=focus, cover=cover,
               auc_gain=dict(lo=diff_lo, hi=diff_hi),
               n_train=int(train.sum()), n_test=int(test.sum()),
               train_rate=y[train].mean(), test_rate=y[test].mean())
with open(OUT + "summary.json", "w") as fh:
    json.dump(summary, fh, indent=2, default=float)

pd.set_option("display.width", 200); pd.set_option("display.max_columns", 30)
print(json.dumps(summary, indent=1, default=float))
print(tests[["test", "rate_a", "rate_b", "diff", "diff_lo", "diff_hi", "p_holm", "widen"]].round(4))
print(pd.DataFrame(cont).round(3))
print(odds.round(3))
print(metrics.round(4))
print(imp.sort_values("drop_auc", ascending=False).head(12).round(4))
print(pd.DataFrame(cal).pivot(index="decile", columns="model", values=["predicted", "actual"]).round(3))
print(monthly.round(3))
print(rb.round(3))
print(cap[cap.model == "Gradient boosting"].round(3).head(8))
