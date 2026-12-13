import runpy, numpy as np, pandas as pd, sys, io
_o = sys.stdout; sys.stdout = io.StringIO()
ns = runpy.run_path("analyze.py")
sys.stdout = _o
d, y, p_all, p_raw = ns["d"], ns["y"], ns["p_all"], ns["p_raw"]
lg = ns["lg"]
x = d.assign(p=p_all, praw=p_raw, m=d.date.dt.to_period("M"))
x = x[x.date >= "2016-11-01"]
t = x.groupby(["hotel", "m"]).agg(n=("p", "size"), pred=("p", "mean"), act=("is_canceled", "mean")).reset_index()
t["lerr"] = lg(t.act) - lg(t.pred)
print(t.round(3))
print(t.groupby("hotel").lerr.agg(["mean", "std"]))
x["wk"] = x.date.dt.to_period("W")
w = x[x.hotel == "City Hotel"].groupby("wk").agg(pred=("p", "mean"), act=("is_canceled", "mean"))
print("weekly logit err sd", (lg(w.act) - lg(w.pred)).std())
