"""Prototype early warnings: weekly volume vs expected (same week last year x recent level)."""
from pathlib import Path

import numpy as np
import pandas as pd

D = Path(__file__).resolve().parent / "data"
pd.set_option("display.width", 220)

d = pd.read_csv(D / "daily_agency.csv", parse_dates=["date"])
w = (d.groupby(["agency", pd.Grouper(key="date", freq="W-SUN")])[["requests", "within_7d"]].sum()
     .reset_index())
w = w[(w["date"] > "2017-01-01") & (w["date"] <= "2021-10-31")]

flags = []
for ag, g in w.groupby("agency"):
    s = g.set_index("date")["requests"].astype(float)
    clean = s.copy()
    exp = pd.Series(np.nan, index=s.index)
    z = pd.Series(np.nan, index=s.index)
    for i, dt in enumerate(s.index):
        if i < 60:
            continue
        ly = clean.shift(52).iloc[i]
        lvl = clean.iloc[i - 8:i].sum() / clean.shift(52).iloc[i - 8:i].sum()
        e = ly * lvl
        exp.iloc[i] = e
        r = np.log(s.iloc[i] / e)
        hist = np.log(s / exp).iloc[60:i].dropna()
        if len(hist) >= 26:
            hist = hist.iloc[-104:]
            mad = 1.4826 * np.median(np.abs(hist - np.median(hist)))
            z.iloc[i] = (r - np.median(hist)) / mad
            if abs(z.iloc[i]) > 3.5:
                flags.append((ag, dt.date(), int(s.iloc[i]), int(e), round(z.iloc[i], 1)))
                clean.iloc[i] = e  # don't let a flagged week become next year's baseline
f = pd.DataFrame(flags, columns=["agency", "week", "actual", "expected", "z"])
print(len(f))
print(f.to_string(index=False))
