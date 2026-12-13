import runpy, numpy as np, pandas as pd, sys, io
from sklearn.metrics import roc_auc_score, brier_score_loss
from scipy.special import logit, expit
_o = sys.stdout; sys.stdout = io.StringIO()
ns = runpy.run_path("analyze.py")
sys.stdout = _o
d, f, y, HGB = ns["d"], ns["f"], ns["y"], ns["HistGradientBoostingClassifier"]
test = ns["test"]
p = np.full(len(d), np.nan)
months = pd.period_range("2016-09", "2017-08", freq="M")
for m in months:
    tr = d.date < m.start_time; te = ((d.date >= m.start_time) & (d.date < (m + 1).start_time)).to_numpy()
    mdl = HGB(learning_rate=0.06, max_iter=500, max_leaf_nodes=31, min_samples_leaf=40, l2_regularization=1.0,
              categorical_features="from_dtype", early_stopping=True, validation_fraction=0.15, random_state=611).fit(f[tr], y[tr])
    p[te] = mdl.predict_proba(f[te])[:, 1]
pc = p.copy()
eps = 1e-4
for m in months[2:]:
    te = ((d.date >= m.start_time) & (d.date < (m + 1).start_time)).to_numpy()
    prev = ((d.date >= (m - 2).start_time) & (d.date < m.start_time)).to_numpy()
    # offset solving mean(expit(logit(p)+a)) = actual on previous 2 months
    lp = logit(np.clip(p[prev], eps, 1 - eps)); target = y[prev].mean()
    lo, hi = -2, 2
    for _ in range(50):
        a = (lo + hi) / 2
        if expit(lp + a).mean() < target: lo = a
        else: hi = a
    pc[te] = expit(logit(np.clip(p[te], eps, 1 - eps)) + a)
    print(m, "offset", round(a, 3), "raw", round(p[te].mean(), 3), "corr", round(pc[te].mean(), 3), "actual", round(y[te].mean(), 3))
t = test.to_numpy(); yt = y[test].to_numpy()
for nm, q in [("raw", p[t]), ("corr", pc[t])]:
    print(nm, roc_auc_score(yt, q), brier_score_loss(yt, q), q.mean())
    print(pd.DataFrame({"p": q, "y": yt, "b": pd.qcut(q, 10, labels=False, duplicates="drop")}).groupby("b").mean().round(3).T)
