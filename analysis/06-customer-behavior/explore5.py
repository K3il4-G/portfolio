import runpy, numpy as np, pandas as pd, sys, io
import statsmodels.api as sm
from sklearn.metrics import roc_auc_score, brier_score_loss
from scipy.special import logit, expit
_o = sys.stdout; sys.stdout = io.StringIO()
ns = runpy.run_path("explore4.py")
sys.stdout = _o
d, y, p, test = ns["d"], ns["y"], ns["p"], ns["test"]
months = pd.period_range("2016-11", "2017-08", freq="M")
for W in (2, 3):
    pc = p.copy()
    for m in months[W - 2 + 0:]:
        if (m - W).start_time < pd.Timestamp("2016-09-01"): continue
        te = ((d.date >= m.start_time) & (d.date < (m + 1).start_time)).to_numpy()
        prev = ((d.date >= (m - W).start_time) & (d.date < m.start_time)).to_numpy()
        x = logit(np.clip(p[prev], 1e-3, 1 - 1e-3))
        r = sm.Logit(y[prev].to_numpy(), sm.add_constant(x)).fit(disp=0)
        pc[te] = expit(r.params[0] + r.params[1] * logit(np.clip(p[te], 1e-3, 1 - 1e-3)))
        if W == 3: print(m, np.round(r.params, 3), round(pc[te].mean(), 3), round(y[te].mean(), 3))
    t = test.to_numpy(); yt = y[test].to_numpy(); q = pc[t]
    print("W", W, roc_auc_score(yt, q), brier_score_loss(yt, q), q.mean())
    print(pd.DataFrame({"p": q, "y": yt, "b": pd.qcut(q, 10, labels=False, duplicates="drop")}).groupby("b").mean().round(3).T)
