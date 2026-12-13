"""Download Chicago food inspections from January 2024 into data/raw (about 55 MB).
Source: City of Chicago open data portal, dataset 4ijn-s7e5 (Food Inspections)."""
import os

from report import fetch

os.makedirs("data/raw", exist_ok=True)
df = fetch("2024-01-01")
df.to_csv("data/raw/inspections_2024_2026.csv", index=False)
print(f"saved {len(df):,} inspections to data/raw/inspections_2024_2026.csv")
