import runpy, numpy as np, pandas as pd, sys, io
from sklearn.metrics import roc_auc_score, brier_score_loss
_o = sys.stdout; sys.stdout = io.StringIO()
ns = runpy.run_path("analyze.py")
sys.stdout = _o
d, f, y, HGB = ns["d"], ns["f"], ns["y"], ns["HistGradientBoostingClassifier"]
test = ns["test"]
p = np.full(len(d), np.nan)
for m in pd.period_range("2017-01", "2017-08", freq="M"):
    start = m.start_time
    tr = d.date < start; te = (d.date >= start) & (d.date < (m + 1).start_time)
    mdl = HGB(learning_rate=0.06, max_iter=500, max_leaf_nodes=31, min_samples_leaf=40, l2_regularization=1.0,
              categorical_features="from_dtype", early_stopping=True, validation_fraction=0.15, random_state=611).fit(f[tr], y[tr])
    p[te.to_numpy()] = mdl.predict_proba(f[te])[:, 1]
    print(m, round(p[te.to_numpy()].mean(), 3), round(y[te].mean(), 3), round(roc_auc_score(y[te], p[te.to_numpy()]), 3))
pt = p[test.to_numpy()]; yt = y[test].to_numpy()
print("WF auc", roc_auc_score(yt, pt), "brier", brier_score_loss(yt, pt), "mean", pt.mean())
b = pd.qcut(pt, 10, labels=False)
print(pd.DataFrame({"p": pt, "y": yt, "b": b}).groupby("b").mean().round(3))
fixed = ns["p_gb"]
for m in pd.period_range("2017-01", "2017-08", freq="M"):
    te = ((d.date >= m.start_time) & (d.date < (m + 1).start_time))[test].to_numpy()
    print(m, "fixed", round(fixed[te].mean(), 3))
