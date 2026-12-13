import pandas as pd, numpy as np
d = pd.read_csv("data/raw/hotels.csv")
key = ["hotel","arrival_date_year","arrival_date_month","arrival_date_day_of_month","lead_time","agent","company","market_segment","deposit_type","adr","customer_type","stays_in_week_nights","stays_in_weekend_nights"]
d["grp"] = d.groupby(key, dropna=False).ngroup()
g = d.groupby("grp").agg(n=("is_canceled","size"), m=("is_canceled","mean"))
print("exact dup rows", d.duplicated().sum())
print("groups", len(g), "multi-room groups", (g.n>1).sum(), "rows in them", g.n[g.n>1].sum())
mg = g[g.n>1]; print("all-or-nothing share", ((mg.m==0)|(mg.m==1)).mean())
d["date"] = pd.to_datetime(d.arrival_date_year.astype(str)+"-"+d.arrival_date_month+"-"+d.arrival_date_day_of_month.astype(str))
print(d.date.min(), d.date.max())
print(d.groupby(pd.cut(d.lead_time,[-1,7,30,90,180,365,800])).is_canceled.agg(["size","mean"]))
print(d.groupby(d.date.dt.to_period("Q")).is_canceled.agg(["size","mean"]))
nd = d[d.deposit_type=="No Deposit"]
print(nd.groupby("hotel").is_canceled.mean())
print(nd.groupby(nd.country.eq("PRT")).is_canceled.mean())
print(d.agent.value_counts().head(10))
